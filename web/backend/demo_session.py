"""In-memory Quad Cortex session for the clearly labelled offline demo mode.

Demo mode uses the real catalog metadata and builds the same protobuf shape as
the SDK's ``qc.preset()`` / ``qc.params()`` / ``qc.set()`` / ``qc.bypass()``
methods, but it never imports or touches USB. All edits stay in this object.
"""

from __future__ import annotations

import copy
from typing import Any

from qc_extended import catalog, encode_value, parameter_index, same_value
from qc_mcp import protocol as P

from .normalize import stored_value

SCENE_LABELS = [
    "Clean Canvas",
    "BlackCat Drive",
    "Lead Lift",
    "Ambient Swell",
    "Dry Punch",
    "Solo Boost",
    "Low Gain",
    "Wide Wash",
]
SCENE_COLORS = [
    0xFF7BD88F,
    0xFFFFB454,
    0xFFFF7A59,
    0xFF5FB7FF,
    0xFFE8E1C7,
    0xFFFFD166,
    0xFFB69CFF,
    0xFF58D6D6,
]

# One fully populated grid row, matching the common live shape observed in
# qc.status()/qc_report (rows 2-4 are unrouted and empty).
DEMO_ROW_ZERO = [
    (0, 5005, "VCA Comp (M)"),
    (1, 1, "Myth Drive"),
    (2, 1093, "Brit Plexi 100 Normal"),
    (3, 12006, "412 Brit 60B GB 71 (M)"),
    (4, 6004, "Tape Delay (ST)"),
    (5, 7003, "Flangerish"),
    (6, 4005, "Graphic-9"),
    (7, 8000, "Room"),
]

# Display-unit overrides keyed by (column, param index). MAX 8 scene values
# turn the parameter into a scene-mode parameter in the demo preset.
BASE_FLOAT: dict[tuple[int, int], float] = {
    (0, 0): -38.0, (0, 1): 3.5, (0, 2): 12.0, (0, 3): 320.0, (0, 4): 6.0,
    (1, 1): 5.4, (1, 2): 6.2,
    (2, 0): 5.4, (2, 1): 4.6, (2, 2): 5.0, (2, 3): 5.8, (2, 4): 5.2,
    (3, 3): 5.0, (3, 4): 2.5, (3, 5): 4.2, (3, 16): 80.0, (3, 17): 11000.0, (3, 18): -1.0,
    (4, 2): 28.0, (4, 3): 180.0, (4, 4): 4200.0, (4, 8): 380.0, (4, 9): 18.0,
    (4, 10): 12.0, (4, 11): 35.0, (4, 14): 85.0,
    (5, 0): 55.0, (5, 1): 0.35, (5, 2): 65.0, (5, 3): 22.0, (5, 4): 70.0, (5, 5): 15.0,
    (6, 0): 90.0, (6, 1): 1.0, (6, 2): 1.5, (6, 3): 0.5, (6, 4): -1.0, (6, 5): -1.5,
    (6, 6): 1.8, (6, 7): 2.4, (6, 8): 1.2, (6, 9): 0.8, (6, 10): 9000.0, (6, 12): 1.0,
    (7, 0): 1.4, (7, 1): 18.0, (7, 2): 100.0, (7, 3): 6500.0,
}
SCENE_FLOAT: dict[tuple[int, int], list[float]] = {
    (0, 5): [26.0, 34.0, 42.0, 30.0, 20.0, 46.0, 24.0, 38.0],   # VCA Comp MIX
    (1, 0): [2.8, 5.6, 6.4, 4.8, 3.6, 6.8, 3.2, 5.2],           # Myth Drive GAIN
    (2, 5): [-4.0, -1.5, 0.0, -1.0, -3.0, 1.0, -2.5, -0.5],    # Plexi OUTPUT
    (4, 1): [18.0, 24.0, 30.0, 38.0, 14.0, 34.0, 20.0, 44.0],  # Tape Delay MIX
    (6, 5): [-1.5, 0.0, 1.5, 0.5, -0.5, 2.5, 0.0, 1.0],        # Graphic-9 1kHz
    (7, 4): [16.0, 20.0, 26.0, 40.0, 14.0, 30.0, 18.0, 46.0],  # Room MIX
}
BASE_OPTION: dict[tuple[int, int], int] = {
    (4, 5): 1,   # Tape Delay PING PONG On
    (4, 6): 1,   # Tape Delay SYNC On
}
# Scene-specific bypass flags. Columns without an entry stay active in all scenes.
BYPASS_SCENES: dict[int, list[bool]] = {
    1: [True, False, False, False, True, False, True, True],     # Myth Drive
    4: [True, False, False, False, True, False, True, False],    # Tape Delay
    5: [True, True, True, True, True, True, True, False],        # Flangerish
    7: [True, True, True, False, True, False, True, False],      # Room
}


def _set_proto_value(container: Any, kind: str, value: Any) -> None:
    field = {"float": "float_value", "int": "int_value", "text": "string_value"}[kind]
    setattr(container, field, value)


def _default_stored(model_id: int, index: int, spec: dict[str, Any]) -> tuple[str, Any]:
    param_type = str(spec.get("type") or "").lower()
    default = spec.get("default")
    if param_type == "string":
        return "text", str(default) if default is not None else ""
    if param_type == "int":
        try:
            return "int", int(float(default))
        except (TypeError, ValueError):
            return "int", 0
    if param_type in {"switch", "combobox", "rotaryswitch", "togglebutton", "horizswitch"}:
        steps = [part.strip() for part in str(spec.get("step_names") or "").split(",") if part.strip()]
        if not steps and param_type in {"switch", "togglebutton", "horizswitch"}:
            steps = ["Off", "On"]
        count = max(len(steps), 1)
        try:
            idx = int(float(default))
        except (TypeError, ValueError):
            idx = 0
        idx = min(max(idx, 0), count - 1)
        return "float", (0.0 if count == 1 else idx / (count - 1))
    if param_type in {"meter", "grmeter", "empty"}:
        return "float", 0.64
    # Float-like parameter: store the normalized wire value.
    bounds = catalog.display_range(model_id, index)
    if bounds is None:
        return "float", 0.5
    lo, hi = bounds
    try:
        display = float(default)
    except (TypeError, ValueError):
        display = (lo + hi) / 2.0
    display = min(max(display, lo), hi)
    return "float", float(catalog.to_norm(model_id, index, display))


def _add_parameter(model_proto: Any, model_id: int, index: int, spec: dict[str, Any],
                   scene_values: list[float] | None, option_index: int | None) -> None:
    param = model_proto.params.add(index=index)
    if scene_values is not None:
        param.scene_mode = True
        bounds = catalog.display_range(model_id, index)
        if bounds is None:
            raise RuntimeError(f"Demo parameter {model_id}:{index} has no display range")
        for display in scene_values:
            param.param_values.add().float_value = float(catalog.to_norm(model_id, index, float(display)))
        return
    if option_index is not None:
        kind, value = "float", None
        steps = [part.strip() for part in str(spec.get("step_names") or "").split(",") if part.strip()]
        count = max(len(steps), 2)
        value = 0.0 if count == 1 else min(max(option_index, 0), count - 1) / (count - 1)
    else:
        kind, value = _default_stored(model_id, index, spec)
    for _ in range(8):
        _set_proto_value(param.param_values.add(), kind, value)


def _add_lane_control(chain: Any, field: str, model_id: int,
                      overrides: dict[int, float] | None = None) -> None:
    control = getattr(chain, field).add()
    control.hash = model_id
    metadata = catalog.lookup(model_id)
    if metadata is None:
        return
    overrides = overrides or {}
    for index, spec in enumerate(metadata["params"]):
        if index in overrides:
            param = control.params.add(index=index)
            value = float(catalog.to_norm(model_id, index, float(overrides[index])))
            for _ in range(8):
                param.param_values.add().float_value = value
        else:
            _add_parameter(control, model_id, index, spec, None, None)


def make_demo_preset() -> Any:
    preset = P.message_class("Grid")().preset
    preset.name = "DEMO · BlackCat Studio"
    preset.default_scene = 1
    preset.scene_labels.extend(SCENE_LABELS)
    preset.scene_colors.extend(SCENE_COLORS)

    columns = {column: (model_id, name) for column, model_id, name in DEMO_ROW_ZERO}
    for row in range(4):
        if row == 0:
            chain = preset.chains.add(row=row, in_portid=1, out_portid=19)
        else:
            chain = preset.chains.add(row=row, in_portid=0, out_portid=0)
        # Keep the device shape: every row carries lane controls, but only
        # the routed row's values describe real demo I/O levels.
        if row == 0:
            _add_lane_control(chain, "input_control", 28000, {3: -6.0})
            _add_lane_control(chain, "output_control", 23000, {0: -1.5})
        else:
            _add_lane_control(chain, "input_control", 28000)
            _add_lane_control(chain, "output_control", 23000)
        bypass_row = preset.bypass.add(row=row)
        for column in range(8):
            model = chain.models.add(column=column)
            cell_bypass = bypass_row.colBypass.add(column=column)
            flags = BYPASS_SCENES.get(column) if row == 0 else None
            if flags is not None:
                cell_bypass.sceneMode = True
            for scene in range(8):
                value = bool(flags[scene]) if flags is not None else False
                cell_bypass.sceneBypass.add(bypass=value)
            if row != 0 or column not in columns:
                continue
            model_id = columns[column][0]
            model.hash = model_id
            metadata = catalog.lookup(model_id)
            if metadata is None:
                raise RuntimeError(f"Bundled catalog is missing demo model {model_id}")
            for index, spec in enumerate(metadata["params"]):
                scene_values = SCENE_FLOAT.get((column, index))
                option_index = BASE_OPTION.get((column, index))
                override = BASE_FLOAT.get((column, index))
                if scene_values is None and override is not None and index not in BASE_OPTION:
                    # Materialize a temporary spec default through the same path
                    # as other continuous values to keep skew/units metadata.
                    param = model.params.add(index=index)
                    bounds = catalog.display_range(model_id, index)
                    if bounds is not None:
                        value = float(catalog.to_norm(model_id, index, override))
                    else:
                        value = float(override)
                    for _ in range(8):
                        param.param_values.add().float_value = value
                else:
                    _add_parameter(model, model_id, index, spec, scene_values, option_index)

    tempo = preset.tempoProgramData.add()
    tempo.hash = 25000
    tempo_meta = catalog.lookup(25000)
    if tempo_meta is not None:
        for index, spec in enumerate(tempo_meta["params"]):
            param = tempo.params.add(index=index)
            if index == 0:
                for _ in range(8):
                    param.param_values.add().float_value = 0.4  # 120 BPM
            else:
                kind, value = _default_stored(25000, index, spec)
                for _ in range(8):
                    _set_proto_value(param.param_values.add(), kind, value)
    return preset


class DemoSession:
    """A small, faithful stand-in for ExtendedQuadCortex limited to web needs."""

    mode = "demo"

    def __init__(self) -> None:
        self._preset = make_demo_preset()
        self._scene = 0
        self.position = {
            "folder_key": "demo",
            "position": 7,
            "is_factory": False,
            "is_downloads": False,
            "downloads_key": "",
            "is_plugin": False,
            "plugin_key": "",
        }

    def preset(self) -> Any:
        return self._preset

    def scene(self) -> int:
        return self._scene

    def set_scene(self, scene: int) -> dict[str, int]:
        if type(scene) is not int or not 0 <= scene < 8:
            raise ValueError("scene must be a zero-based index 0..7")
        self._scene = scene
        return {"scene": self._scene}

    def _model(self, row: int, column: int) -> Any:
        if type(row) is not int or type(column) is not int or not (0 <= row < 4 and 0 <= column < 8):
            raise ValueError("Use zero-based row 0..3 and column 0..7")
        model = self._preset.chains[row].models[column]
        if not model.hash:
            raise ValueError(f"No block at ({row}, {column})")
        return model

    def params(self, row: int, column: int) -> dict[str, Any]:
        """Mirror ExtendedQuadCortex.params(), including its stored[0] display."""
        model = self._model(row, column)
        metadata = catalog.lookup(model.hash) or {"params": []}
        result = []
        for index, parameter in enumerate(model.params):
            spec = metadata["params"][index] if index < len(metadata["params"]) else {}
            value = {
                "index": index,
                **spec,
                "scene_mode": parameter.scene_mode,
                "stored": [stored_value(parameter, s) for s in range(8)],
                "runtime_options": list(parameter.dynamic_steps),
            }
            raw = value["stored"][0]
            try:
                if isinstance(raw, (int, float)) and catalog.display_range(model.hash, index) is not None:
                    value["display"] = catalog.to_display(model.hash, index, raw)
            except catalog.ParameterConversionError as error:
                value["conversion_error"] = str(error)
            result.append(value)
        return {
            "model_id": model.hash,
            "name": catalog.name_of(model.hash),
            "bypass_param_index": len(model.params),
            "parameters": result,
        }

    def set(self, row: int, column: int, param: Any, value: Any, scene: int | None = None) -> dict[str, Any]:
        """Mirror ExtendedQuadCortex.set(..., scene=...) for demo data only."""
        model = self._model(row, column)
        index = parameter_index(model.hash, param, len(model.params))
        encoded = encode_value(model.hash, index, value)
        home = self._scene
        target = home if scene is None else scene
        if type(target) is not int or not 0 <= target < 8:
            raise ValueError("scene must be a zero-based index 0..7")
        parameter = model.params[index]
        before = stored_value(parameter, target)
        if scene is not None and not parameter.scene_mode:
            base = parameter.param_values[0]
            which = base.WhichOneof("value")
            base_value = getattr(base, which) if which else None
            parameter.scene_mode = True
            del parameter.param_values[:]
            for _ in range(8):
                new_value = parameter.param_values.add()
                if which:
                    setattr(new_value, which, base_value)
        kind, item = encoded
        _set_proto_value(parameter.param_values[target], kind, item)
        after = stored_value(parameter, target)
        if not same_value(after, item):
            raise RuntimeError("Demo parameter readback did not match the requested edit")
        return {
            "row": row, "column": column, "index": index, "scene": target,
            "before": before, "after": after,
        }

    def bypass(self, row: int, column: int, scenes: list[bool]) -> dict[str, Any]:
        """Mirror ExtendedQuadCortex.bypass(): always eight booleans."""
        if len(scenes) != 8 or any(type(value) is not bool for value in scenes):
            raise ValueError("scenes must contain eight booleans, true means bypassed")
        self._model(row, column)
        cell = self._preset.bypass[row].colBypass[column]
        cell.sceneMode = True
        del cell.sceneBypass[:]
        for flag in scenes:
            cell.sceneBypass.add(bypass=flag)
        return {
            "column": column,
            "sceneMode": True,
            "sceneBypass": [{"bypass": flag} for flag in scenes],
        }

    def close(self) -> None:
        """Nothing to release; the demo state is simply dropped."""
        self._preset = copy.deepcopy(self._preset)
