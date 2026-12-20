"""Version-aware direct USB API supplementing the existing pyquadcortex tools.

Uses qc-mcp's transport, inherited ModelRepo metadata and value tapers. All
coordinates and preset positions in this API are zero-based. Edits stay in the
working preset until save() or build(..., position=...) is called.
"""

import math
import json
import hashlib
import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from google.protobuf.json_format import MessageToDict, ParseDict
from qc_mcp import backend, catalog, midi, protocol as P
from qc_mcp.transport import QuadCortex
from qc_mcp.transport import QCError

from qc_catalog import DATA, now, write_json
from qc_device import device_lock

USER_FOLDER = "/media/p4/Presets/My Presets"
_SAVED_METADATA = ("name", "date", "hash")
_STAGED_METADATA = ("name", "date")
_FACTORY_SAVE_METADATA = ("author_name", "author_id", "tags")


def _complete_local_pointer(pointer, is_factory):
    return (
        isinstance(pointer, dict)
        and bool(pointer.get("folder_key"))
        and type(pointer.get("position")) is int
        and 0 <= pointer["position"] < 256
        and pointer.get("is_factory") is is_factory
        and pointer.get("is_downloads") is not True
        and pointer.get("is_plugin") is not True
    )


def factory_to_user(source_pointer, destination_pointer):
    """Identify the observed CorOS Factory working pointer -> user slot save."""
    return (
        _complete_local_pointer(source_pointer, True)
        and _complete_local_pointer(destination_pointer, False)
        and source_pointer["folder_key"] != destination_pointer["folder_key"]
    )


def _copy_with_source_fields(source, actual, fields):
    normalized = type(actual)()
    normalized.CopyFrom(actual)
    for field in fields:
        normalized.ClearField(field)
        if source.HasField(field):
            setattr(normalized, field, getattr(source, field))
    return normalized


def _differing_fields(left, right):
    left_fields = {f.name: value for f, value in left.ListFields()}
    right_fields = {f.name: value for f, value in right.ListFields()}
    return sorted(k for k in left_fields.keys() | right_fields.keys()
                  if left_fields.get(k) != right_fields.get(k))


def _allowed_factory_save_metadata(source, actual):
    """Return recorded Factory->user metadata changes, or None if out of scope.

    CorOS 4.2.0 replaces a Factory preset's author with the local user and drops
    its tags when saving that working preset to a writable user slot. Only that
    exact shape is accepted; every other protobuf field stays strictly equal.
    """
    left, right = type(source)(), type(actual)()
    left.CopyFrom(source)
    right.CopyFrom(actual)
    for field in _SAVED_METADATA + _FACTORY_SAVE_METADATA:
        left.ClearField(field)
        right.ClearField(field)
    if left != right:
        return None
    changes = {}
    for field in _FACTORY_SAVE_METADATA:
        before, after = getattr(source, field), getattr(actual, field)
        if before == after:
            continue
        if field == "tags":
            before, after = list(before), list(after)
            if not before or after:
                return None
            changes[field] = {"source": before, "saved": after}
        else:
            if (not isinstance(before, str) or not before.strip()
                    or not isinstance(after, str) or not after.strip()):
                return None
            changes[field] = {"source": before, "saved": after}
    return changes or None


def require_content(source, actual, *, saved=False, allow_factory_save_metadata=False,
                    staged_factory=False):
    """Verify complete preset content and return any explicitly allowed changes.

    Saved comparisons normalize the file's own name/date/hash. Staged Factory
    comparisons normalize only name, because RecallPreset staging drops it.
    The narrow Factory->user metadata rewrite is accepted only when requested.
    """
    phase = "Saved preset" if saved else "Staged preset"
    if actual is None:
        raise QCError(f"{phase} returned no full preset readback.")
    fields = _SAVED_METADATA if saved else (("name",) if staged_factory else _STAGED_METADATA)
    normalized = _copy_with_source_fields(source, actual, fields)
    if normalized == source:
        if staged_factory and actual.name != source.name:
            return {"staged_factory_name_lost": {"source": source.name,
                                                  "staged": actual.name}}
        return {}
    if saved and allow_factory_save_metadata:
        changes = _allowed_factory_save_metadata(source, actual)
        if changes is not None:
            return {"allowed_metadata_changes": changes}
    changed = _differing_fields(source, normalized)
    raise QCError(f"{phase} differs from source ({', '.join(changed) or 'unknown protobuf fields'}).")


class VerifiedTransport(QuadCortex):
    """Verify firmware's final save timestamp against complete recalled content."""

    def _save_confirmation(self, rid, folder, index, name, timeout_s=6):
        committed = super()._save_confirmation(rid, folder, index, name, timeout_s)
        self._confirmed_commit = (rid, folder, index, name, committed.key, committed.date_ms_since_epoch)
        return committed

    def save_verified(self, name="", folder_key="", position=None, overwrite=False,
                      expected=None, *, expected_preset=None):
        if type(overwrite) is not bool:
            raise ValueError("overwrite must be a boolean")
        source = self.get_current_preset()
        pointer = self.require_setlist_position()
        home = self.read_state("Scene", strict=True).selected_scene
        self._confirmed_commit = None
        try:
            return super().save_verified(name, folder_key, position, overwrite, expected,
                                          expected_preset=expected_preset)
        except QCError as error:
            confirmation = self._confirmed_commit
            if confirmation is None or "could not be verified" not in str(error):
                raise
            _, folder, index, saved_name, key, stamp = confirmation
            record = self._read_save_folder(folder)[index]
            if record["name"] != saved_name or record["key"] != key or record["date_ms"] < stamp:
                raise
            # CorOS 4.2 issues CREATE's timestamp before finalizing the file.
            # A newer directory timestamp is accepted only after recalling this
            # exact slot and comparing the complete saved protobuf with source.
            try:
                recalled, recalled_pointer = self.recall_verified(folder, index)
                if recalled.name != saved_name:
                    raise QCError("Saved preset name differs after recall")
                compared = require_content(
                    source, recalled, saved=True,
                    allow_factory_save_metadata=factory_to_user(pointer, recalled_pointer))
                after = self._read_save_folder(folder)[index]
                if after != record:
                    raise QCError("Saved directory record changed during content verification")
            finally:
                self.recall_verified(pointer["folder_key"], pointer["position"], pointer["is_factory"])
                from qc_mcp.transfer import _stage_preset
                _stage_preset(self, source)
                self.confirm_scene(home)
                staged = require_content(source, self.get_current_preset(),
                                         staged_factory=pointer.get("is_factory") is True)
            result = {"name": saved_name, "position": index, "folder_key": folder,
                      "content_recall_verified": True, "confirmation_date_ms": stamp,
                      "final_date_ms": record["date_ms"]}
            result.update(compared)
            result.update(staged)
            return result


_DIRECTORY_KINDS = ("presets", "irs", "captures")


def _require_directory(directory):
    if not isinstance(directory, dict):
        raise RuntimeError("Device directory readback is not an object")
    for kind in _DIRECTORY_KINDS:
        folders = directory.get(kind)
        if not isinstance(folders, list):
            raise RuntimeError(f"Device directory readback is missing {kind}")
        for folder in folders:
            if (not isinstance(folder, dict) or not isinstance(folder.get("files"), list)
                    or not isinstance(folder.get("key"), str)):
                raise RuntimeError(f"Device directory readback has an incomplete {kind} folder")
            for item in folder["files"]:
                if (not isinstance(item, dict) or not isinstance(item.get("key"), str)
                        or not isinstance(item.get("name"), str)):
                    raise RuntimeError(f"Device directory readback has an incomplete {kind} file")


def _valid_directory(directory):
    try:
        _require_directory(directory)
    except RuntimeError:
        return False
    return True


def _directory_identity(directory):
    folders, entries = set(), set()
    for kind in _DIRECTORY_KINDS:
        for folder in directory[kind]:
            folders.add((kind, folder["key"]))
            for item in folder["files"]:
                entries.add((kind, folder["key"], item.get("index"),
                             item.get("key"), item.get("name")))
    return folders, entries


def _directory_missing(previous, candidate):
    """Count cached folders/files absent from a candidate listing (not just sizes)."""
    old_folders, old_entries = _directory_identity(previous)
    new_folders, new_entries = _directory_identity(candidate)
    return len(old_folders - new_folders) + len(old_entries - new_entries)


def plain(message):
    return MessageToDict(message, preserving_proto_field_name=True)


def finite(value):
    if isinstance(value, bool):
        raise ValueError("Boolean values are not numeric controls")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Parameter values must be finite")
    return number


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be an integer {low}..{high}")
    return value


def cell(preset, row, column):
    if type(row) is not int or type(column) is not int or not (0 <= row < 4 and 0 <= column < 8):
        raise ValueError("Use zero-based row 0..3 and column 0..7")
    model = preset.chains[row].models[column]
    if not model.hash:
        raise ValueError(f"No block at ({row}, {column})")
    return model


def resolve_model(model):
    if type(model) is int:
        result = catalog.lookup(model)
    else:
        hits = [item for item in catalog.find(str(model)) if item["name"].casefold() == str(model).casefold()]
        if len(hits) != 1:
            raise ValueError(f"Model {model!r} has {len(hits)} exact matches. Supply its numeric model ID.")
        result = hits[0]
    if result is None:
        raise ValueError(f"Unknown model {model!r}")
    return result


def parameter_index(model_id, param, runtime_count=None):
    metadata = catalog.lookup(model_id) or {"params": []}
    if type(param) is int or isinstance(param, str) and param.isdecimal():
        index = int(param)
    else:
        hits = [i for i, spec in enumerate(metadata["params"])
                if spec["name"].casefold() == str(param).casefold()]
        if len(hits) != 1:
            raise ValueError(f"Parameter {param!r} has {len(hits)} matches. Use a parameter index.")
        index = hits[0]
    count = len(metadata["params"]) if runtime_count is None else runtime_count
    if not 0 <= index < count:
        raise ValueError(f"Parameter index {index} outside 0..{count - 1}")
    return index


def encode_value(model_id, index, value):
    """Explicit raw/text/int values or display units with the model's actual skew."""
    if isinstance(value, dict):
        if len(value) != 1 or next(iter(value)) not in {"raw", "text", "int"}:
            raise ValueError("Use a number in display units, or exactly one of raw/text/int")
        kind, item = next(iter(value.items()))
        if kind == "text":
            if not isinstance(item, str):
                raise ValueError("text must be a string")
            return kind, item
        if kind == "int":
            if type(item) is not int:
                raise ValueError("int must be an integer")
            return kind, item
        raw = finite(item)
        if not 0 <= raw <= 1:
            raise ValueError("raw must be in 0..1")
        return "float", raw
    value = finite(value)
    bounds = catalog.display_range(model_id, index)
    if bounds is None:
        raise ValueError("Display range is unresolved. Use an explicit raw value.")
    if not bounds[0] <= value <= bounds[1]:
        raise ValueError(f"Display value {value} outside {bounds}")
    return "float", catalog.to_norm(model_id, index, value)


def stored_value(parameter, scene):
    values = parameter.param_values
    index = scene if parameter.scene_mode else 0
    if len(values) <= index:
        return None
    value = values[index]
    which = value.WhichOneof("value")
    return getattr(value, which) if which else None


def same_value(actual, expected):
    if isinstance(expected, float):
        return isinstance(actual, (int, float)) and math.isclose(actual, expected, abs_tol=1e-4)
    return actual == expected


@contextmanager
def connect_extended(device_id=None, *, direct=False):
    """Select a physical unit and negotiate its CorOS protocol generation."""
    if not direct:
        from qc_web_client import connected_backend
        remote = connected_backend(device_id)
        if remote is not None:
            yield remote
            return
    with device_lock():
        devices = backend.list_devices()
        if device_id is None:
            if len(devices) != 1:
                raise RuntimeError("Select device_id from qc_control.py devices")
            device_id = devices[0]["device_id"]
        # Windows can open a non-exclusive HID handle beside Cortex Control;
        # qc-mcp has verified that this receives the device's reports and writes.
        # Its shared mode cannot select among multiple units, so require one exact
        # match before opening and never let the backend pick an arbitrary device.
        shared = os.name == "nt" and len(devices) == 1
        if shared:
            if len(devices) != 1 or devices[0]["device_id"] != device_id:
                raise RuntimeError("Windows shared HID access requires the selected device to be the only connected Quad Cortex")
        transport = VerifiedTransport(session_id=uuid.uuid4().hex,
                               device_id=None if shared else device_id,
                               managed_direct=not shared, share=shared)
        try:
            transport.open()
            repo = transport.read_message("ModelRepo", timeout_ms=15000)
            if repo is None or not repo.model_repo_payload:
                raise RuntimeError("Device did not supply its model catalog")
            catalog.load_from_bytes(repo.model_repo_payload)
            yield ExtendedQuadCortex(transport)
        finally:
            transport.close()


class ExtendedQuadCortex:
    """Verified parameter edits, native bypass, rich catalogs and device operations."""

    def __init__(self, transport):
        self.transport = transport

    def preset(self):
        preset = self.transport.get_current_preset()
        if preset is None or len(preset.chains) != 4 or any(len(chain.models) != 8 for chain in preset.chains):
            raise RuntimeError("Device did not return a complete 4x8 preset")
        return preset

    def scene(self):
        message = self.transport.read_state("Scene", strict=True)
        if message is None or not message.HasField("selected_scene"):
            raise RuntimeError("Cannot read the active scene")
        return int(message.selected_scene)

    def status(self):
        preset = self.preset()
        return {"coros": self.transport.firmware, "protocol": self.transport.protocol_version,
                "protocol_verified": self.transport.protocol_version_verified,
                "device_id": self.transport.device_id, "device_name": self.transport.custom_name,
                "preset": preset.name, "position": self.transport.get_setlist_position(),
                "scene": self.scene(), "blocks": [
                    {"row": row, "column": column, "model_id": model.hash,
                     "name": catalog.name_of(model.hash), "runtime_params": len(model.params)}
                    for row, chain in enumerate(preset.chains) for column, model in enumerate(chain.models)
                    if model.hash]}

    def read(self, message):
        allowed = {"IOSettings", "GeneralSettings", "GlobalEQ", "GlobalTempo", "Looper",
                   "Tuner", "UndoRedo", "License", "PresetDirty", "CompilerInhibitedModules"}
        if message not in allowed:
            raise ValueError(f"Readable states are {sorted(allowed)}")
        value = self.transport.read_state(message, timeout_ms=6000, strict=True)
        if value is None:
            raise RuntimeError(f"No {message} state received")
        return plain(value)

    _POWER_OPTIONS = {"shutdown": "SHUTDOWN", "reboot": "REBOOT", "standby": "STANDBY",
                      "wake_up": "WAKE_UP"}

    def power(self, action):
        """Send the device power command (GeneralSettings.power_option).

        The device treats power_option as a command rather than a setting.
        Standby keeps the USB session alive and wake_up wakes a standby unit;
        shutdown and reboot drop USB without an acknowledgement. Save working
        changes before calling.
        """
        if not isinstance(action, str) or action not in self._POWER_OPTIONS:
            raise ValueError("action must be shutdown, reboot, standby or wake_up")
        cls = P.message_class("GeneralSettings")
        enum = cls.DESCRIPTOR.fields_by_name["power_option"].enum_type
        value = enum.values_by_name[self._POWER_OPTIONS[action]].number
        message = cls(action=P.ACTION["UPDATE"], request_id=self.transport.next_request_id())
        message.power_option = value
        self.transport.send("GeneralSettings", message)
        return {"action": action, "power_option": int(value), "acknowledged": False,
                "scope": "device power command; save working changes first"}

    def set_scene(self, scene):
        if type(scene) is not int or not 0 <= scene < 8:
            raise ValueError("scene must be a zero-based index 0..7")
        self.transport.confirm_scene(scene)
        return {"scene": self.scene()}

    def set_default_scene(self, scene):
        """Set the working preset's recall scene and confirm its grid readback."""
        if type(scene) is not int or not 0 <= scene < 8:
            raise ValueError("scene must be a zero-based index 0..7")
        before = int(self.preset().default_scene)
        if before != scene:
            message = P.message_class("Grid")(action=P.ACTION["UPDATE"],
                                               request_id=self.transport.next_request_id())
            message.preset.default_scene = scene
            self.transport.send("Grid", message)
        actual = self._wait(lambda preset: int(preset.default_scene) == scene)
        return {"before": before, "default_scene": int(actual.default_scene)}

    def scene_label(self, scene, label, color=None):
        if type(scene) is not int or not 0 <= scene < 8 or not isinstance(label, str) or not label.strip() or len(label) > 20:
            raise ValueError("scene must be 0..7 and label must contain 1..20 characters")
        if color is not None and (type(color) is not int or not 0 <= color <= 0xFFFFFFFF):
            raise ValueError("color must be an ARGB integer in 0..0xFFFFFFFF")
        self.transport.set_scene_label(scene, label)
        if color is not None:
            self.transport.set_scene_color(scene, color)
        actual = self._wait(lambda p: scene < len(p.scene_labels) and p.scene_labels[scene] == label
                            and (color is None or scene < len(p.scene_colors)
                                 and p.scene_colors[scene] == color))
        return {"scene": scene, "label": actual.scene_labels[scene], "color": color,
                "readback": True, "persistence": "save the working preset after editing"}

    @staticmethod
    def _scene_state(preset, scene):
        blocks = []
        for row, chain in enumerate(preset.chains):
            for column, model in enumerate(chain.models):
                if model.hash:
                    params = [stored_value(parameter, scene) if parameter.scene_mode else None
                              for parameter in model.params]
                    bypass = preset.bypass[row].colBypass[column]
                    flags = [v.bypass for v in bypass.sceneBypass] if bypass.sceneMode else []
                    blocks.append((row, column, model.hash, params,
                                   flags[scene] if len(flags) > scene else None))
        tempo = [[stored_value(parameter, scene) if parameter.scene_mode else None
                  for parameter in block.params] for block in preset.tempoProgramData]
        return (blocks, tempo,
                preset.scene_labels[scene] if len(preset.scene_labels) > scene else None,
                preset.scene_colors[scene] if len(preset.scene_colors) > scene else None)

    def copy_scene(self, source, target, swap=False):
        """Copy or swap complete scene state and compare the device readback."""
        if type(source) is not int or type(target) is not int or not 0 <= source < 8 or not 0 <= target < 8:
            raise ValueError("source and target must be scene indexes 0..7")
        if type(swap) is not bool:
            raise ValueError("swap must be a boolean")
        before = self.preset()
        expected_target = self._scene_state(before, source)
        expected_source = self._scene_state(before, target) if swap else None
        message = P.message_class("SceneCopy")(action=P.ACTION["UPDATE"],
                                                request_id=self.transport.next_request_id(),
                                                from_index=source, to_index=target, is_swap=swap)
        self.transport.send("SceneCopy", message)
        def matches(preset):
            return self._scene_state(preset, target) == expected_target and (
                not swap or self._scene_state(preset, source) == expected_source)
        self._wait(matches)
        return {"source": source, "target": target, "swap": swap, "readback": True,
                "persistence": "save the working preset after editing"}

    def mode(self, mode=None, cycle=None):
        valid = {"preset": 0, "scene": 1, "stomp": 2, "hybrid": 6}
        if mode is None and cycle is None:
            state = self.transport.read_state("Mode", strict=True)
            if state is None:
                raise RuntimeError("No current Mode state received")
            return plain(state)
        if mode is not None:
            if isinstance(mode, str):
                if mode.casefold() not in valid:
                    raise ValueError(f"mode must be one of {sorted(valid)} or an integer 0..6")
                mode = valid[mode.casefold()]
            if type(mode) is not int or mode not in (0, 1, 2, 6):
                raise ValueError("mode ID must be 0 (preset), 1 (scene), 2 (stomp), or 6 (hybrid)")
            self.transport.set_mode(mode)
            state = self._wait_mode(mode=mode)
        if cycle is not None:
            if not cycle or any(type(item) is not int or item not in (0, 1, 2, 6) for item in cycle):
                raise ValueError("cycle must contain mode IDs from 0, 1, 2, 6")
            self.transport.set_mode_cycle(cycle)
            state = self._wait_mode(cycle=cycle)
        return plain(state)

    def _wait_mode(self, mode=None, cycle=None, timeout=5.0):
        deadline = time.monotonic() + timeout
        while True:
            state = self.transport.read_state("Mode", strict=True)
            if state is not None and (mode is None or state.mode == mode):
                if cycle is None or list(state.available_modes.modes) == list(cycle):
                    return state
            if time.monotonic() >= deadline:
                raise RuntimeError("Mode readback did not match the requested setting")
            time.sleep(0.15)

    def expression(self, row, column, param, pedal=1, minimum=0.0, maximum=1.0):
        cell(self.preset(), row, column)
        if type(pedal) is not int or pedal not in (0, 1, 2):
            raise ValueError("pedal is 0 (clear), 1 (EXP1), or 2 (EXP2)")
        lo, hi = finite(minimum), finite(maximum)
        if not 0 <= lo <= 1 or not 0 <= hi <= 1:
            raise ValueError("expression endpoints must be in normalized range 0..1")
        model = cell(self.preset(), row, column)
        index = parameter_index(model.hash, param, len(model.params))
        before = model.params[index]
        self.transport.assign_expression(row, column, index, pedal, lo, hi)
        after = self._wait(lambda p: cell(p, row, column).params[index].expression == pedal
                           and same_value(cell(p, row, column).params[index].expression_min, lo)
                           and same_value(cell(p, row, column).params[index].expression_max, hi))
        return {"row": row, "column": column, "index": index, "pedal": pedal,
                "before": plain(before), "after": plain(cell(after, row, column).params[index])}

    def tuner(self):
        """Read tuner state; use MIDI CC45 to open or close the visible tuner.

        Direct Tuner UPDATE messages can leave a hidden engaged state until the
        user closes the tuner on the device, so this read method never writes.
        """
        return self.read("Tuner")

    def configure_tuner(self, *, input_port_id=None, frequency=None, mute=None,
                        enable_meter=None, allow_hidden_engaged_state=False):
        """Write tuner preferences only with an explicit hidden-state opt-in.

        A Tuner UPDATE can engage tuning invisibly; the device must then be
        released from its touchscreen tuner view. If mute is true, outputs may
        be silenced while that hidden state is active.
        """
        if allow_hidden_engaged_state is not True:
            raise ValueError("Tuner writes can leave a hidden engaged state; pass "
                             "allow_hidden_engaged_state=True only when you can close the tuner on-device")
        changes = {"input_port_id": input_port_id, "frequency": frequency,
                   "mute": mute, "enable_meter": enable_meter}
        changes = {k: v for k, v in changes.items() if v is not None}
        if not changes:
            return self.read("Tuner")
        valid = {"input_port_id": (int, 0, 14), "frequency": (float, 420.0, 460.0)}
        for key, value in changes.items():
            if key in valid:
                kind, low, high = valid[key]
                if type(value) not in ((int,) if kind is int else (int, float)) or not low <= value <= high:
                    raise ValueError(f"{key} must be in {low}..{high}")
                if key == "input_port_id" and value not in {1, 2, 3, 4, 5, 8, 9}:
                    raise ValueError("Tuner input must be an available mono/pair input or USB 5/6")
            elif type(value) is not bool:
                raise ValueError(f"{key} must be a boolean")
        message = P.message_class("Tuner")(action=P.ACTION["UPDATE"],
                                           request_id=self.transport.next_request_id(), **changes)
        self.transport.send("Tuner", message)
        for _ in range(3):
            raw = self.transport.read_state("Tuner", timeout_ms=2000, strict=True)
            actual = plain(raw) if raw is not None else {}
            if all(actual.get(k) == v for k, v in changes.items()):
                return actual
        raise RuntimeError("Tuner readback differs; inspect current tuner state")

    def tempo_settings(self):
        """Read preset tempo and metronome parameters (a per-preset working edit)."""
        preset = self.preset()
        if not preset.tempoProgramData:
            raise RuntimeError("Current preset has no TempoControl data")
        data = preset.tempoProgramData[0]
        return {"parameters": [{"index": p.index, "metadata": (catalog.lookup(data.hash) or
                    catalog.lookup(25000))["params"][p.index] if p.index < len(catalog.lookup(25000)["params"])
                    else {"name": "unattributed runtime parameter"},
                    "scene_mode": p.scene_mode,
                    "values": [getattr(v, v.WhichOneof("value")) if v.WhichOneof("value") else None
                               for v in p.param_values]} for p in data.params],
                "global_tempo": self.read("GlobalTempo")}

    def set_tempo_param(self, param, value):
        """Set a TempoControl knob in normalized wire units; values are 0..1."""
        meta = catalog.lookup(25000)
        if isinstance(param, bool):
            raise ValueError("TempoControl index must be a name or integer")
        if isinstance(param, str) and not param.isdecimal():
            hits = [i for i, p in enumerate(meta["params"]) if p["name"].casefold() == param.casefold()]
            if len(hits) != 1:
                raise ValueError(f"Unknown or ambiguous TempoControl parameter {param!r}")
            index = hits[0]
        else:
            index = int(param)
        if type(index) is not int or not 0 <= index < len(meta["params"]):
            raise ValueError("TempoControl parameter index must be 0..22")
        raw = finite(value)
        if not 0 <= raw <= 1:
            raise ValueError("TempoControl uses normalized raw values 0..1")
        preset = self.preset()
        if not preset.tempoProgramData:
            raise RuntimeError("Current preset has no TempoControl block")
        message = P.message_class("Grid")(action=P.ACTION["UPDATE"],
                                            request_id=self.transport.next_request_id())
        data = message.preset.tempoProgramData.add()
        data.hash = 25000
        parameter = data.params.add(index=index)
        parameter.param_values.add().float_value = raw
        self.transport.send("Grid", message)
        result = self._wait(lambda p: len(p.tempoProgramData) > 0 and
                            len(p.tempoProgramData[0].params) > index and
                            same_value(stored_value(p.tempoProgramData[0].params[index], 0), raw))
        return {"index": index, "name": meta["params"][index]["name"], "raw": raw,
                "stored": stored_value(result.tempoProgramData[0].params[index], 0),
                "scope": "preset; save to persist"}

    def io_settings(self):
        return self.read("IOSettings")

    def io(self, kind, port, changes):
        if kind not in {"in", "out", "hp", "usb", "exp"} or not changes:
            raise ValueError("kind is in/out/hp/usb/exp; pass at least one field")
        allowed = {"in": {"level", "input_zmode", "input_type", "ground_lift"},
                   "out": {"level", "ground_lift", "mute"},
                   "hp": {"level"}, "usb": {"level", "hp_select", "dry_wet"},
                   "exp": {"level"}}
        if changes.keys() - allowed[kind]:
            raise ValueError(f"Unsupported {kind} fields: {sorted(changes.keys() - allowed[kind])}")
        if kind in ("in", "out"):
            port_id = port
        elif kind == "hp":
            if port != "master":
                raise ValueError("headphone level uses port='master'")
            port_id = None
        elif kind == "usb":
            if port != "usb" and (type(port) is not int or port != 0):
                raise ValueError("USB settings use port='usb' or port=0")
            port_id = 0
        else:
            if type(port) is not int or not 0 <= port <= 1:
                raise ValueError("exp port ID must be 0 or 1; read io_settings() first")
            port_id = port
        for field, value in changes.items():
            if field in {"mute", "ground_lift"}:
                if type(value) is not bool:
                    raise ValueError(f"{field} must be boolean")
            elif not 0 <= finite(value) <= 1:
                raise ValueError(f"{field} must be a normalized raw value 0..1")
        if kind in ("in", "out"):
            integer(port_id, 0, 14 if kind == "in" else 22, f"{kind} port ID")
            for field, value in changes.items():
                wire_value = float(value) if field == "ground_lift" else value
                self.transport.set_io_port(kind, port_id, **{field: wire_value})
        else:
            for field, value in changes.items():
                self._write_io_aux(kind, port_id, field, value)
        wire_changes = {k: (float(v) if k == "ground_lift" else v) for k, v in changes.items()}
        deadline = time.monotonic() + 8
        record = None
        while True:
            raw = self.transport.read_state("IOSettings", timeout_ms=2500, strict=True)
            if raw is None:
                raise RuntimeError("No IOSettings readback received")
            settings = raw.settings
            if kind in ("in", "out"):
                collection = settings.in_port if kind == "in" else settings.out_port
                id_field = "input_port_id" if kind == "in" else "output_port_id"
                record = next((x for x in collection if getattr(x, id_field) == port_id), None)
            elif kind == "exp":
                record = next((x for x in settings.exp_port if x.exp_port_id == port_id), None)
            elif kind == "hp":
                record = settings.hp_port
            else:
                record = settings.usb_port
            if record is not None and all(same_value(getattr(record, k), v)
                                          for k, v in wire_changes.items()):
                return plain(record)
            if time.monotonic() >= deadline:
                raise RuntimeError(f"I/O readback differs after polling: {plain(record) if record else None}; "
                                   "inspect current settings before retrying")
            time.sleep(.25)

    def _write_io_aux(self, kind, port_id, field, value):
        """Set only one auxiliary output field so firmware accepts the update."""
        message = P.message_class("IOSettings")(action=P.ACTION["UPDATE"],
                                                request_id=self.transport.next_request_id())
        settings = message.settings
        if kind == "hp":
            setattr(settings.hp_port, field, value)
        elif kind == "usb":
            setattr(settings.usb_port, field, value)
        else:
            port = settings.exp_port.add(exp_port_id=port_id)
            setattr(port, field, value)
        self.transport.send("IOSettings", message)
        time.sleep(0.2)

    def tempo_option(self, param, option):
        meta = catalog.lookup(25000)
        aliases = {"LED": "LED LIGHT", "PLAYBACK": "START", "SUBDIVISIONS": "NOTELENGTH"}
        if isinstance(param, bool):
            raise ValueError("TempoControl parameter must be a name or integer index")
        if isinstance(param, str) and not param.isdecimal():
            name = aliases.get(param.upper(), param.upper())
            matches = [i for i, spec in enumerate(meta["params"]) if spec["name"].upper() == name]
            if name.startswith("STEPSTATE"):
                try: index = 10 + int(name.removeprefix("STEPSTATE"))
                except ValueError as error: raise ValueError(f"Unknown tempo option {param!r}") from error
            elif len(matches) == 1:
                index = matches[0]
            else:
                raise ValueError(f"Unknown or ambiguous tempo option {param!r}")
        else:
            index = int(param)
        if not 0 <= index < len(meta["params"]):
            raise ValueError("Only named TempoControl parameters can be selected as options")
        step_names = meta["params"][index].get("step_names")
        if not step_names:
            raise ValueError("This TempoControl parameter is continuous; use set_tempo_param")
        count = len(step_names.split(","))
        if type(option) is not int or not 0 <= option < count:
            raise ValueError(f"option must be an integer 0..{count - 1}")
        return self.set_tempo_param(index, 0.0 if count == 1 else option / (count - 1))

    def midi_settings(self, changes=None):
        before = midi.settings(self.transport)
        if changes is None:
            return before
        return midi.update_settings(self.transport, before, changes)

    def midi_cc(self, controller, value, channel=1):
        integer(controller, 0, 127, "controller")
        integer(value, 0, 127, "value")
        integer(channel, 1, 16, "channel")
        return midi.send(self.transport, [(0.0, [0xB0 + channel - 1, controller, value])], channel)

    def midi_pc(self, program=None, channel=1, bank_msb=0, bank_lsb=1, slot=None, mini=False):
        integer(channel, 1, 16, "channel")
        integer(bank_lsb, 0, 12, "bank_lsb")
        if slot is not None:
            if type(mini) is not bool:
                raise ValueError("mini must be a boolean")
            from qc_mcp.midi_guide import address
            return address(slot, bank_lsb, channel, mini)
        integer(program, 0, 127, "program")
        integer(bank_msb, 0, 1, "bank_msb")
        packets = [[0xB0 + channel - 1, 0, bank_msb], [0xB0 + channel - 1, 32, bank_lsb],
                   [0xC0 + channel - 1, program]]
        return midi.send(self.transport, [(0.0, packets[0]), (0.02, packets[1]), (0.04, packets[2])], channel)

    def looper(self, action, channel=1):
        return midi.looper(self.transport, action, channel)

    def list_directory(self, refresh=False):
        device_id = self.transport.device_id
        key = hashlib.sha256(str(device_id).encode()).hexdigest()[:20]
        path = DATA / "directories" / f"{key}.json"
        previous = None
        if path.exists():
            try:
                previous = json.loads(path.read_text(encoding="utf-8"))["directory"]
            except (OSError, ValueError, KeyError, TypeError):
                previous = None
        if not _valid_directory(previous):
            previous = None
        if refresh or previous is None:
            result = self.transport.list_directory()
            _require_directory(result)
            if previous is not None:
                # transport.list_directory ends the File READ stream after a quiet
                # gap, which can truncate a listing. Missing cached identities may
                # also be a legitimate deletion or rename, and equal counts do not
                # prove completeness. Confirm with one wider quiet window; accept a
                # stable result, and keep the richer result if the retry recovers more.
                missing = _directory_missing(previous, result)
                for _ in range(2):
                    if missing == 0:
                        break
                    time.sleep(0.5)
                    retry = self.transport.list_directory(quiet_ms=5000)
                    _require_directory(retry)
                    retry_missing = _directory_missing(previous, retry)
                    if retry_missing < missing:
                        result, missing = retry, retry_missing
                    elif retry_missing == missing:
                        break
            snapshot = {"checked_at": now(), "device_id": device_id, "directory": result}
            write_json(path, snapshot)
            return result
        return previous

    def read_save_folder(self, folder=USER_FOLDER):
        """Read the live verified 256-slot table of a writable setlist folder (read-only)."""
        if not isinstance(folder, str) or not folder:
            raise ValueError("folder must be a non-empty setlist folder key")
        return self.transport._read_save_folder(folder)

    def set_lane_volume_scenes(self, row, changes, *, expected=None):
        """Set scene-mode Row Lane Output VOLUME; transport validates, checks expected and reads back."""
        if isinstance(changes, dict):
            normalized = {}
            for scene, value in changes.items():
                if isinstance(scene, str):
                    try:
                        scene = int(scene)
                    except ValueError:
                        pass
                normalized[scene] = value
            changes = normalized
        return self.transport.set_lane_volume_scenes(row, changes, expected=expected)

    def telemetry(self, message="CPULoad", seconds=1.0):
        if message not in {"CPULoad", "IOMeter", "GridModelMeter"} or not 0 < seconds <= 10:
            raise ValueError("Use CPULoad/IOMeter/GridModelMeter and seconds in (0,10]")
        return [plain(item) for item in self.transport.latest_broadcast(message, hold_s=seconds)]

    def params(self, row, column):
        model = cell(self.preset(), row, column)
        metadata = catalog.lookup(model.hash) or {"params": []}
        result = []
        for index, parameter in enumerate(model.params):
            spec = metadata["params"][index] if index < len(metadata["params"]) else {}
            value = {"index": index, **spec, "scene_mode": parameter.scene_mode,
                     "stored": [stored_value(parameter, scene) for scene in range(8)],
                     "runtime_options": list(parameter.dynamic_steps)}
            raw = value["stored"][0]
            try:
                if isinstance(raw, (float, int)) and catalog.display_range(model.hash, index) is not None:
                    value["display"] = catalog.to_display(model.hash, index, raw)
            except catalog.ParameterConversionError as error:
                value["conversion_error"] = str(error)
            result.append(value)
        return {"model_id": model.hash, "name": catalog.name_of(model.hash),
                "bypass_param_index": len(model.params), "parameters": result}

    def _wait(self, check, timeout=5.0):
        deadline = time.monotonic() + timeout
        while True:
            preset = self.preset()
            if check(preset):
                return preset
            if time.monotonic() >= deadline:
                raise RuntimeError("Device readback did not match the requested edit")
            time.sleep(.1)

    def _write_typed(self, row, column, index, value):
        kind, item = value
        if kind == "float":
            self.transport.set_param(row, column, index, item)
        else:
            self.transport.set_param_typed(row, column, index,
                                           [[None, item if kind == "int" else None,
                                             item if kind == "text" else None]])

    def set(self, row, column, param, value, scene=None):
        model = cell(self.preset(), row, column)
        index = parameter_index(model.hash, param, len(model.params))
        encoded = encode_value(model.hash, index, value)
        home = self.scene()
        target = home if scene is None else scene
        if type(target) is not int or not 0 <= target < 8:
            raise ValueError("scene must be a zero-based index 0..7")
        original = type(model.params[index])()
        original.CopyFrom(model.params[index])
        try:
            if scene is not None and not original.scene_mode:
                self.transport.assign_param_to_scenes(row, column, index)
            if scene is not None:
                self.transport.confirm_scene(scene)
            self._write_typed(row, column, index, encoded)
            result = self._wait(lambda p: cell(p, row, column).hash == model.hash
                                and (scene is None or cell(p, row, column).params[index].scene_mode)
                                and same_value(stored_value(cell(p, row, column).params[index], target), encoded[1]))
            return {"row": row, "column": column, "index": index, "scene": target,
                    "before": stored_value(original, target),
                    "after": stored_value(cell(result, row, column).params[index], target)}
        except Exception:
            self._restore_parameter(row, column, index, original)
            raise
        finally:
            if self.scene() != home:
                self.transport.confirm_scene(home)

    def _restore_parameter(self, row, column, index, parameter):
        if parameter.scene_mode:
            self.transport.assign_param_to_scenes(row, column, index)
            for scene in range(len(parameter.param_values)):
                self.transport.confirm_scene(scene)
                value = parameter.param_values[scene]
                kind = value.WhichOneof("value")
                if kind:
                    self._write_typed(row, column, index,
                                      ({"float_value": "float", "int_value": "int", "string_value": "text"}[kind],
                                       getattr(value, kind)))
        else:
            self.transport.unassign_param_from_scenes(row, column, index)
            value = parameter.param_values[0]
            kind = value.WhichOneof("value")
            if kind:
                self._write_typed(row, column, index,
                                  ({"float_value": "float", "int_value": "int", "string_value": "text"}[kind],
                                   getattr(value, kind)))

    def bypass(self, row, column, scenes):
        if len(scenes) != 8 or any(type(value) is not bool for value in scenes):
            raise ValueError("scenes must contain eight booleans, true means bypassed")
        cell(self.preset(), row, column)
        self.transport.set_block_bypass(row, column, scenes=scenes)
        preset = self._wait(lambda p: p.bypass[row].colBypass[column].sceneMode and
                            [value.bypass for value in p.bypass[row].colBypass[column].sceneBypass] == scenes)
        return plain(preset.bypass[row].colBypass[column])

    def cab(self, row, column, mic, position=None, distance=None, pan=None,
            microphone=None, level_raw=None):
        model = cell(self.preset(), row, column)
        if mic not in (1, 2) or model.hash // 1000 not in (12, 21, 32, 33):
            raise ValueError("Select mic 1 or 2 on a cabinet block")
        base = 8 * (mic - 1)
        changes = {base + 5: position, base + 4: distance, base + 3: pan}
        if microphone is not None:
            # Use an exact IR identifier read from the unit, not an invented microphone label.
            changes[base + 1] = {"text": microphone}
        if level_raw is not None:
            changes[base + 2] = {"raw": level_raw}
        prepared = [(index, value) for index, value in changes.items() if value is not None]
        for index, value in prepared:
            encode_value(model.hash, index, value)
        return [self.set(row, column, index, value) for index, value in prepared]

    def route(self, row, input=None, output=None):
        if type(row) is not int or not 0 <= row < 4 or input is None and output is None:
            raise ValueError("Supply row 0..3 and at least one input/output port ID")
        if input is not None and (type(input) is not int or not 0 <= input <= 14):
            raise ValueError("Invalid input port ID")
        if output is not None and (type(output) is not int or not 0 <= output <= 22):
            raise ValueError("Invalid output port ID")
        self.transport.set_routing(row, input, output)
        preset = self._wait(lambda p: (input is None or p.chains[row].in_portid == input)
                            and (output is None or p.chains[row].out_portid == output))
        return {"row": row, "input": preset.chains[row].in_portid, "output": preset.chains[row].out_portid}

    def split(self, row, start, end):
        if row not in (0, 2) or not (-1 <= start <= 7 and -1 <= end <= 7):
            raise ValueError("Splits originate on row 0 or 2, columns -1..7")
        self.transport.set_split_points(row, start, end)
        preset = self._wait(lambda p: any(s.split == start and s.mix == end
                                          for s in p.chains[row].split_control_points))
        return plain(preset.chains[row])

    def presets(self, model=None):
        model_id = resolve_model(model)["id"] if model is not None else None
        return self.transport.list_model_presets(model_id)

    def load_device_preset(self, row, column, preset_id):
        model = cell(self.preset(), row, column)
        matches = [entry for entry in self.presets(model.hash) if entry["id"] == preset_id]
        if len(matches) != 1:
            raise ValueError("Select preset_id from presets(model)")
        entry = matches[0]
        self.transport.load_model_preset(row, column, model.hash, entry["id"], entry["is_factory"])
        return self.params(row, column)

    def save_device_preset(self, row, column, name, default=False):
        if not name.strip() or len(name) > 24:
            raise ValueError("Device preset names must contain 1..24 characters")
        model = cell(self.preset(), row, column)
        result = self.transport.save_model_preset(row, column, name, model.hash, default)
        if result is None:
            raise RuntimeError("Device preset save was not confirmed. Inspect before retrying.")
        return result

    def load_settings_preset(self, target, preset_id):
        if target not in self.transport.SETTINGS_MODELS:
            raise ValueError("target must be global_eq or io_settings")
        matches = [entry for entry in self.presets(self.transport.SETTINGS_MODELS[target])
                   if entry["id"] == preset_id]
        if len(matches) != 1:
            raise ValueError("Select an existing settings preset ID")
        self.transport.load_settings_preset(target, preset_id, matches[0]["is_factory"])
        return self.read("GlobalEQ" if target == "global_eq" else "IOSettings")

    def assets(self):
        return self.transport.list_directory()

    def add_asset(self, row, column, key, kind="capture"):
        if kind not in {"capture", "ir"}:
            raise ValueError("kind must be capture or ir")
        entries = [item for folder in self.assets()["captures" if kind == "capture" else "irs"]
                   for item in folder["files"] if item["key"] == key and item["name"]]
        if not entries:
            raise ValueError("Asset key was not found on the device")
        entry = next((item for item in entries if item.get("file_version")), entries[0])
        if kind == "capture":
            version = "v2" if entry.get("file_version") == "2" else "v1"
            self.transport.set_capture(row, column, key, entry["name"], version)
        else:
            self.transport.set_ir(row, column, key, entry["name"])
        return self.params(row, column)

    def save(self, name, position=None, folder=USER_FOLDER, overwrite=False):
        if type(overwrite) is not bool:
            raise ValueError("overwrite must be a boolean")
        if position is None:
            current = self.transport.require_setlist_position()
            if current["folder_key"] != folder:
                raise ValueError("An explicit position is required when saving to another folder")
            position = current["position"]
        actual = self.transport.save_verified(name=name, folder_key=folder, position=position,
                                              overwrite=overwrite)
        return actual

    def snapshot(self, path=None):
        path = Path(path) if path else DATA / "snapshots" / f"{time.time_ns()}.json"
        value = {"created_at": now(), "coros": self.transport.firmware,
                 "protocol": self.transport.protocol_version, "position": self.transport.get_setlist_position(),
                 "scene": self.scene(), "preset": plain(self.preset())}
        write_json(path, value)
        return {"path": str(path), "scope": "working preset, not a whole-device backup"}

    def restore(self, path):
        """Restore an exported working preset, preserving strings, scenes and assignments."""
        snapshot = json.loads(Path(path).read_text(encoding="utf-8"))
        if snapshot["protocol"] != self.transport.protocol_version:
            raise ValueError("Snapshot and active device use different protocol generations")
        if not isinstance(snapshot.get("position"), dict):
            raise ValueError("Snapshot has no preset position; restore_working can explicitly preserve the current position")
        source = ParseDict(snapshot["preset"], type(self.preset())())
        # These upstream routines also check referenced Captures/IRs and compare
        # the complete restored content while excluding known volatile meters.
        from qc_mcp.transfer import _require_assets
        _require_assets(self.transport, source)
        self.restore_working(source, snapshot["scene"], position=snapshot["position"])
        return {"restored": source.name, "scene": self.scene(), "saved": False}

    def restore_working(self, source, scene, position=None):
        from qc_mcp.transfer import _stage_preset
        integer(scene, 0, 7, "scene")
        initial = self.transport.get_setlist_position()
        target = initial if position is None else position
        if not isinstance(target, dict):
            raise ValueError("A known preset position is required for restoration")
        if target.get("is_downloads"):
            if not target.get("downloads_key"):
                raise ValueError("Downloads position requires downloads_key")
        elif target.get("is_plugin"):
            if not target.get("plugin_key") or not target.get("folder_key"):
                raise ValueError("Plugin position requires folder_key and plugin_key")
        else:
            if not target.get("folder_key") or type(target.get("is_factory")) is not bool:
                raise ValueError("Snapshot must contain a complete preset position")
            integer(target.get("position"), 0, 255, "position")
        if initial != target:
            self.transport.recall_verified(
                target.get("folder_key", ""), target.get("position", 0), target.get("is_factory", False),
                downloads_key=target.get("downloads_key", ""),
                plugin_key=target.get("plugin_key", ""))
        current = self.preset()
        restored = current == source
        recalled_saved_content = False
        staged_factory = False
        is_factory_target = target.get("is_factory") is True
        if not restored and is_factory_target and initial == target:
            # A Factory working preset can carry unsaved edits. Recall its stored
            # preset and compare exact content before staging anything.
            recalled, _ = self.transport.recall_verified(
                target["folder_key"], target["position"], True)
            restored = recalled == source
        # A stored recall may restore file metadata omitted by a working UNDO.
        # Unsaved source content must still pass complete comparison.
        if not restored and source.name and not any(
                target.get(key) for key in ("is_factory", "is_downloads", "is_plugin")):
            entries = self.transport._read_save_folder(target["folder_key"])
            if entries[target["position"]]["name"] == source.name:
                recalled, _ = self.transport.recall_verified(
                    target["folder_key"], target["position"], target["is_factory"])
                try:
                    require_content(source, recalled, saved=True)
                except QCError:
                    pass
                else:
                    restored = True
                    recalled_saved_content = True
        if not restored:
            _stage_preset(self.transport, source)
            # RecallPreset staging of Factory content cannot preserve its name.
            staged_factory = is_factory_target
        self.transport.confirm_scene(scene)
        require_content(source, self.preset(), saved=recalled_saved_content,
                        staged_factory=staged_factory)
        if self.scene() != scene:
            raise QCError("Restored content but scene differs")
        if self.transport.get_setlist_position() != target:
            raise QCError("Restored content but preset position changed")

    def build(self, recipe, position, folder=USER_FOLDER, overwrite=False):
        """Build a multi-row recipe and verify it after saving and recalling."""
        from qc_extended_build import build
        if isinstance(recipe, str):
            recipe = json.loads(Path(recipe).read_text(encoding="utf-8"))
        return build(self, recipe, position, folder, overwrite)

    def global_eq(self, parameters=None, bypassed=None):
        before, old_bypass = self.transport.read_global_eq()
        if parameters is None and bypassed is None:
            return {"parameters": before, "bypassed": old_bypass}
        converted = []
        for param, value in (parameters or {}).items():
            index = parameter_index(4004, param)
            kind, encoded = encode_value(4004, index, value)
            if kind != "float":
                raise ValueError("Global EQ parameters must be numeric")
            converted.append((index, encoded))
        self.transport.write_global_eq(converted, bypassed)
        after, new_bypass = self.transport.read_global_eq()
        values = dict(after)
        if not all(same_value(values[index], value) for index, value in converted):
            raise RuntimeError("Global EQ parameters failed readback")
        if bypassed is not None and new_bypass != bypassed:
            raise RuntimeError("Global EQ bypass failed readback")
        return {"parameters": after, "bypassed": new_bypass}

    def stomp(self, row, column, footswitch, kind="primary", momentary=None):
        cell(self.preset(), row, column)
        if type(footswitch) is not int or not 0 <= footswitch < 8:
            raise ValueError("footswitch must be an index 0..7")
        self.transport.assign_stomp(row, column, footswitch, kind, momentary)
        preset = self._wait(lambda p: any(a.row == row and a.column == column
                                          and a.stomp_index == footswitch
                                          and a.type == (1 if kind == "secondary" else 0)
                                          for a in p.stomp_mode_assignments))
        return [plain(item) for item in preset.stomp_mode_assignments]

    def stomp_label(self, footswitch, label, single=False):
        if type(footswitch) is not int or not 0 <= footswitch < 8:
            raise ValueError("footswitch must be an index 0..7")
        if not isinstance(label, str) or len(label) > 20:
            raise ValueError("label must be a string of at most 20 characters")
        if type(single) is not bool:
            raise ValueError("single must be a boolean")
        preset = self.preset()
        msg = P.message_class("Grid")(action=P.ACTION["UPDATE"],
                                       request_id=self.transport.next_request_id())
        field = "single_stomp_labels" if single else "stomp_labels"
        getattr(msg.preset, field)[footswitch] = label
        self.transport.send("Grid", msg)
        self._wait(lambda p: getattr(p, field).get(footswitch, "") == label)
        return {"footswitch": footswitch, "label": label, "single": single,
                "persistence": "save the working preset after editing"}

    def expression_bypass(self, row, column, pedal=1, mode=0, invert=False,
                          delay_ms=0, latch_emulation=False):
        preset = self.preset()
        model = cell(preset, row, column)
        if type(pedal) is not int or pedal not in (1, 2) or type(mode) is not int or mode not in (0, 1, 2):
            raise ValueError("pedal is 1/2; mode is 0 stop, 1 switch, or 2 heel-toe")
        if type(invert) is not bool or type(latch_emulation) is not bool or type(delay_ms) is not int or not 0 <= delay_ms <= 5000:
            raise ValueError("invert/latch_emulation are booleans and delay_ms is 0..5000")
        msg = P.message_class("Grid")(action=P.ACTION["UPDATE"],
                                      request_id=self.transport.next_request_id())
        chain = msg.preset.chains.add(row=row)
        edited = chain.models.add(column=column)
        edited.bypass_expression.add(expression=pedal, expression_min=0.0, expression_max=1.0)
        edited.expression_bypass_info.add(type=mode, invert=invert, delay_ms=delay_ms,
                                          latch_emulation=latch_emulation)
        self.transport.send("Grid", msg)
        self._wait(lambda p: list(cell(p, row, column).bypass_expression) == list(edited.bypass_expression)
                   and list(cell(p, row, column).expression_bypass_info) == list(edited.expression_bypass_info))
        return {"row": row, "column": column, "pedal": pedal, "mode": mode,
                "invert": invert, "delay_ms": delay_ms, "latch_emulation": latch_emulation,
                "before": plain(model), "readback": True,
                "persistence": "save the working preset after editing"}

    def midi_out(self, source, slot, message):
        """Edit a 4.2 Preset MIDI Out slot, including CC Relative."""
        midi.require_42(self.transport)
        from qc_mcp.midi import encode_slot
        preset = self.preset()
        from qc_mcp.preset import describe_midi_out
        description = describe_midi_out(preset)
        if type(source) is not int or source not in range(-1, 10) or type(slot) is not int or slot not in range(12):
            raise ValueError("source must be -1 (preset load) or 0..9, slot 0..11")
        target = encode_slot(source, message)
        if source == -1:
            entries = description["on_preset_load"]
        else:
            groups = description.get("footswitches", []) + description.get("expression_pedals", [])
            group = next((item for item in groups if item["source"] == source), None)
            if group is None:
                raise ValueError("The loaded preset does not expose the 4.2 MIDI source layout")
            entries = group["messages"]
        current = entries[slot] if slot < len(entries) else dict(type=0, channel=0, param1=0, param2=0, param3=0)
        return self.transport.edit_midi_slot(preset.name, source, slot, current,
                                             self.transport.get_setlist_position(), message=message)

    def undo(self, redo=False):
        before = self.read("UndoRedo")
        count = before.get("redo_frames" if redo else "undo_frames", 0)
        if count < 1:
            raise ValueError("No redo frames" if redo else "No undo frames")
        message = P.message_class("UndoRedo")(action=P.ACTION["UPDATE"],
                                               request_id=self.transport.next_request_id(),
                                               **{"redo" if redo else "undo": True})
        self.transport.send("UndoRedo", message)
        return self.read("UndoRedo")

    def tempo(self, bpm=None):
        if bpm is None:
            return self.read("GlobalTempo")
        if not 40 <= finite(bpm) <= 240:
            raise ValueError("Tempo must be 40..240 BPM")
        # TempoControl publishes a placeholder range. The established preset
        # tempo mapping is (BPM - 40) / 200, independent of catalog bounds.
        message = P.message_class("Grid")(action=P.ACTION["UPDATE"],
                                           request_id=self.transport.next_request_id())
        parameter = message.preset.tempoProgramData.add().params.add()
        parameter.index = 0
        parameter.param_values.add().float_value = (float(bpm) - 40) / 200
        self.transport.send("Grid", message)
        expected = (float(bpm) - 40) / 200
        preset = self._wait(lambda p: same_value(p.tempoProgramData[0].params[0].param_values[0].float_value,
                                                expected))
        return {"preset_bpm": 40 + preset.tempoProgramData[0].params[0].param_values[0].float_value * 200,
                "scope": "preset. Global/preset mode is preserved."}
