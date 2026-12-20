"""Normalize live SDK objects into the small JSON view model used by the web UI.

The live SDK shapes are authoritative: ``ExtendedQuadCortex.params()`` builds
parameter records from the active preset and ``preset()`` returns a 4x8
protobuf grid. This module only reshapes those records; it never invents
blocks, routing or parameter ranges.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

from qc_extended import catalog

SCENES = "ABCDEFGH"

# Neural Capture block model IDs and the param index that carries the device
# asset reference: a 64-hex content key immediately followed by the capture's
# display name (see qc_mcp.transport.set_capture / CAPTURE_FILE_NAME_PARAM).
CAPTURE_MODEL_IDS = frozenset({14000, 14001})
_CAPTURE_FILE_NAME_PARAM = 5
_CAPTURE_KEY = re.compile(r"[0-9a-fA-F]{64}")
_MAX_CAPTURE_NAME_LENGTH = 80

# Port IDs come from pyquadcortex's Input / Output enums (see
# qc_extended_build.py and qc_device.py). These labels are display names only.
INPUT_PORTS = {
    0: "未指定",
    1: "Input 1",
    2: "Input 2",
    3: "Input 1 + 2",
    4: "Return 1",
    5: "Return 2",
    6: "Return 1 + 2",
    7: "Prev Row",
    8: "USB 5",
    9: "USB 6",
    10: "USB 7",
    11: "USB 8",
    12: "USB 5/6",
    13: "USB 7/8",
    14: "Sidechain Buffer",
}

OUTPUT_PORTS = {
    0: "未指定",
    1: "XLR 1/2",
    2: "Out 3/4",
    3: "Send 1/2",
    4: "XLR 1",
    5: "XLR 2",
    6: "Out 3",
    7: "Out 4",
    8: "Send 1",
    9: "Send 2",
    10: "USB 5",
    11: "USB 6",
    12: "USB 7",
    13: "USB 8",
    14: "USB 5/6",
    15: "USB 7/8",
    16: "Next Row 3",
    17: "Next Row 4",
    18: "Next Row 3/4",
    19: "Multi Out",
    20: "USB 3",
    21: "USB 4",
    22: "USB 3/4",
}

# Output enum values 16/17/18 explicitly feed Grid rows 3/4 (UI rows 3 and 4,
# zero-based indexes 2 and 3). A real preset (RHCP John Universal / "Swiss
# Knife") carries in_portid=0 on such a row while the upstream row has
# out_portid=16, so the incoming feed must be derived from those outputs.
_NEXT_ROW_TARGETS = {16: (2,), 17: (3,), 18: (2, 3)}

# Parameter types are lowercased before matching, so every entry here is too.
_OPTION_TYPES = {"switch", "combobox", "rotaryswitch", "togglebutton", "horizswitch"}
_NUMERIC_TYPES = {"float", "fader", "verticalslider", "floatwithled"}
_INT_TYPES = {"int"}
_READONLY_TYPES = {"meter", "grmeter", "empty"}


def port_name(direction: str, port_id: Any) -> str:
    try:
        value = int(port_id)
    except (TypeError, ValueError):
        return f"Port {port_id}"
    table = INPUT_PORTS if direction == "input" else OUTPUT_PORTS
    return table.get(value, f"Port #{value}")


def stored_value(parameter: Any, scene: int) -> Any:
    """Same access rule as qc_extended.stored_value (scene-mode uses scene)."""
    values = parameter.param_values
    index = scene if parameter.scene_mode else 0
    if len(values) <= index:
        return None
    value = values[index]
    which = value.WhichOneof("value")
    return getattr(value, which) if which else None


def stored_at(stored: list[Any], scene: int, scene_mode: bool) -> Any:
    values = stored if scene_mode else stored[:1]
    if not values:
        return None
    index = min(max(scene, 0), 7) if scene_mode else 0
    return values[index] if index < len(values) else None


def _safe_capture_name(raw: Any) -> str | None:
    """Return the display name from a device capture asset ref, or None.

    The ref is exactly 64 hex chars plus the display name. Reject anything that
    could be a malformed/partial ref or unsafe display text (controls, invisible
    format characters, path-like whitespace, excessive length).
    """
    if not isinstance(raw, str):
        return None
    match = _CAPTURE_KEY.match(raw)
    if match is None:
        return None
    name = raw[match.end():]
    if not name or len(name) > _MAX_CAPTURE_NAME_LENGTH or name != name.strip():
        return None
    for char in name:
        if char == " ":
            continue
        if char.isspace():
            return None
        if unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp", "Zs"}:
            return None
    return name


def _capture_display_name(model: Any, model_id: int, fallback: str) -> str:
    if model_id not in CAPTURE_MODEL_IDS:
        return fallback
    try:
        params = list(getattr(model, "params", []) or [])
    except TypeError:
        return fallback
    param = next((item for item in params
                  if getattr(item, "index", None) == _CAPTURE_FILE_NAME_PARAM), None)
    if param is None and len(params) > _CAPTURE_FILE_NAME_PARAM:
        param = params[_CAPTURE_FILE_NAME_PARAM]
    if param is None:
        return fallback
    values = list(getattr(param, "param_values", []) or [])
    raw_refs: list[str] = []
    for value in values:
        which = getattr(value, "WhichOneof", None)
        if callable(which):
            try:
                if which("value") != "string_value":
                    continue
            except Exception:
                return fallback
        text = getattr(value, "string_value", None)
        if isinstance(text, str) and text:
            raw_refs.append(text)
    if not raw_refs:
        return fallback
    parsed = {_safe_capture_name(ref) for ref in raw_refs}
    if len(parsed) != 1:
        return fallback
    name = next(iter(parsed))
    return name if isinstance(name, str) else fallback


def _split_steps(step_names: Any) -> list[str]:
    if not isinstance(step_names, str):
        return []
    return [part.strip() for part in step_names.split(",") if part.strip()]


def _option_index(raw: Any, count: int) -> int | None:
    if count <= 0 or raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return min(max(raw, 0), count - 1)
    if isinstance(raw, float) and math.isfinite(raw):
        if count == 1:
            return 0
        return min(max(int(round(raw * (count - 1))), 0), count - 1)
    return None


def _text_option_index(raw: Any, options: list[str]) -> int | None:
    if isinstance(raw, str):
        return options.index(raw) if raw in options else None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        candidate = int(round(raw))
        return candidate if 0 <= candidate < len(options) else None
    return None


def _fmt_number(value: float) -> float:
    """Trim float noise from protobuf single-precision values."""
    return float(f"{value:.6g}")


def _slider_step(span: float, kind: str) -> tuple[float, int]:
    if kind == "raw":
        return 0.001, 3
    if kind == "int":
        return 1, 0
    if span <= 2:
        return 0.005, 3
    if span <= 10:
        return 0.05, 2
    if span <= 50:
        return 0.1, 1
    return 1, 0


def _base(index: int, name: str, param_type: str, scene_mode: bool, hidden: bool) -> dict[str, Any]:
    return {
        "id": index,
        "name": name,
        "type": param_type,
        "value_kind": "none",
        "current": None,
        "min": None,
        "max": None,
        "unit": "",
        "options": None,
        "scene_values": [None] * 8,
        "scene_mode": scene_mode,
        "editable": False,
        "readonly_reason": None,
        "hidden": hidden,
        "conversion_error": None,
        "step": None,
        "precision": None,
    }


def _readonly_scene_values(stored: list[Any], scene_mode: bool) -> list[Any]:
    values = []
    for scene in range(8):
        item = stored_at(stored, scene, scene_mode)
        values.append(item if isinstance(item, (int, float, str)) and not isinstance(item, bool) else None)
    return values


def _options_view(index: int, name: str, param_type: str, spec: dict[str, Any],
                  stored: list[Any], scene: int, scene_mode: bool, runtime_options: Any) -> dict[str, Any]:
    text_options: list[str] | None = None
    if param_type == "string":
        if isinstance(runtime_options, list):
            text_options = [str(item) for item in runtime_options
                            if isinstance(item, (str, int, float)) and str(item)]
        labels = text_options or []
    else:
        labels = _split_steps(spec.get("step_names"))
        if not labels and param_type in {"switch", "togglebutton", "horizswitch"}:
            labels = ["Off", "On"]
    count = len(labels)
    if count == 0:
        return _readonly_view(index, name, spec, stored, scene, scene_mode,
                              "设备未提供可选值")
    if text_options is not None:
        scene_values = [_text_option_index(stored_at(stored, s, scene_mode), text_options) for s in range(8)]
        value_kind = "text_option"
    else:
        scene_values = [_option_index(stored_at(stored, s, scene_mode), count) for s in range(8)]
        value_kind = "option"
    view = _base(index, name, "options", scene_mode, bool(spec.get("hidden")))
    view.update({
        "value_kind": value_kind,
        "current": scene_values[scene],
        "min": 0,
        "max": count - 1,
        "options": [{"label": label, "value": i} for i, label in enumerate(labels)],
        "scene_values": scene_values,
        "editable": True,
        "step": 1,
        "precision": 0,
    })
    return view


def _float_view(model_id: int, index: int, name: str, spec: dict[str, Any],
                stored: list[Any], scene: int, scene_mode: bool) -> dict[str, Any]:
    base = _base(index, name, "continuous", scene_mode, bool(spec.get("hidden")))
    unit = spec.get("units") if isinstance(spec.get("units"), str) else ""
    bounds = catalog.display_range(model_id, index)
    conversion_error = None
    if bounds is not None:
        try:
            scene_values = []
            for s in range(8):
                raw = stored_at(stored, s, scene_mode)
                if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                    scene_values.append(_fmt_number(catalog.to_display(model_id, index, raw)))
                else:
                    scene_values.append(None)
            lo, hi = float(bounds[0]), float(bounds[1])
            if not (math.isfinite(lo) and math.isfinite(hi)) or hi < lo:
                raise ValueError("invalid display range")
            step, precision = _slider_step(hi - lo, "display")
            current = scene_values[scene]
            base.update({
                "value_kind": "display",
                "current": current,
                "min": _fmt_number(lo),
                "max": _fmt_number(hi),
                "unit": unit,
                "scene_values": scene_values,
                "editable": current is not None,
                "readonly_reason": None if current is not None else "设备未返回该参数的数值",
                "step": step,
                "precision": precision,
            })
            return base
        except Exception as error:  # ParameterConversionError or malformed metadata
            conversion_error = str(error)

    # No usable display range: expose the normalized wire value 0..1 and do not
    # attach engineering units that would misrepresent it.
    scene_values = []
    for s in range(8):
        raw = stored_at(stored, s, scene_mode)
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            scene_values.append(float(f"{float(raw):.6g}"))
        else:
            scene_values.append(None)
    step, precision = _slider_step(1.0, "raw")
    current = scene_values[scene]
    base.update({
        "value_kind": "raw",
        "current": current,
        "min": 0.0,
        "max": 1.0,
        "unit": "",
        "scene_values": scene_values,
        "editable": current is not None,
        "readonly_reason": None if current is not None else "设备未返回该参数的数值",
        "conversion_error": conversion_error,
        "step": step,
        "precision": precision,
    })
    return base


def _int_view(model_id: int, index: int, name: str, spec: dict[str, Any],
              stored: list[Any], scene: int, scene_mode: bool) -> dict[str, Any]:
    bounds = catalog.display_range(model_id, index)
    if bounds is None:
        try:
            bounds = (float(spec["min"]), float(spec["max"]))
        except (TypeError, ValueError, KeyError):
            bounds = None
    scene_values = []
    for s in range(8):
        raw = stored_at(stored, s, scene_mode)
        scene_values.append(int(round(raw)) if isinstance(raw, (int, float)) and not isinstance(raw, bool) else None)
    base = _base(index, name, "continuous", scene_mode, bool(spec.get("hidden")))
    base["scene_values"] = scene_values
    if bounds is None:
        base.update({
            "type": "readonly",
            "current": scene_values[scene],
            "editable": False,
            "readonly_reason": "设备未提供有效范围",
        })
        return base
    lo, hi = float(bounds[0]), float(bounds[1])
    current = scene_values[scene]
    base.update({
        "value_kind": "int",
        "current": current,
        "min": lo,
        "max": hi,
        "unit": spec.get("units") if isinstance(spec.get("units"), str) else "",
        "editable": current is not None,
        "readonly_reason": None if current is not None else "设备未返回该参数的整数",
        "step": 1,
        "precision": 0,
    })
    return base


def _readonly_view(index: int, name: str, spec: dict[str, Any], stored: list[Any],
                   scene: int, scene_mode: bool, reason: str) -> dict[str, Any]:
    scene_values = _readonly_scene_values(stored, scene_mode)
    base = _base(index, name, "readonly", scene_mode, bool(spec.get("hidden")))
    base.update({
        "current": scene_values[scene],
        "scene_values": scene_values,
        "readonly_reason": reason,
    })
    return base


def normalize_parameter(model_id: int, raw_parameter: dict[str, Any], scene: int) -> dict[str, Any]:
    """Build a ParameterView from one qc.params() parameter record.

    ``raw_parameter["display"]`` is intentionally ignored: the SDK computes it
    from stored[0], so it is wrong for scenes B-H on scene-mode parameters.
    """
    index = int(raw_parameter.get("index", 0))
    # The SDK reports runtime parameter count from the protobuf; some extras
    # (for example the trailing bypass entry) have no catalog definition. Keep
    # them visible under "隐藏参数" as read-only instead of inventing metadata.
    missing_definition = not raw_parameter.get("name") and not raw_parameter.get("type")
    name = str(raw_parameter.get("name") or (
        f"运行时参数 {index}" if missing_definition else f"参数 {index}"))
    spec = {key: raw_parameter.get(key) for key in
            ("type", "min", "max", "units", "skew", "step_names", "hidden")}
    if missing_definition:
        spec["hidden"] = True
    param_type = str(spec.get("type") or "").lower()
    stored = list(raw_parameter.get("stored") or [])
    stored = (stored + [None] * 8)[:8]
    scene_mode = bool(raw_parameter.get("scene_mode"))
    runtime_options = raw_parameter.get("runtime_options")

    if param_type == "string":
        if isinstance(runtime_options, list) and runtime_options:
            return _options_view(index, name, param_type, spec, stored, scene, scene_mode, runtime_options)
        return _readonly_view(index, name, spec, stored, scene, scene_mode,
                              "设备未提供可选值，只读")
    if param_type in _OPTION_TYPES:
        return _options_view(index, name, param_type, spec, stored, scene, scene_mode, runtime_options)
    if param_type in _NUMERIC_TYPES:
        return _float_view(model_id, index, name, spec, stored, scene, scene_mode)
    if param_type in _INT_TYPES:
        return _int_view(model_id, index, name, spec, stored, scene, scene_mode)
    if param_type in _READONLY_TYPES:
        return _readonly_view(index, name, spec, stored, scene, scene_mode,
                              "只读参数（电平表/占位）")
    if missing_definition:
        return _readonly_view(index, name, spec, stored, scene, scene_mode,
                              "设备运行时参数，目录中没有定义，只读")
    return _readonly_view(index, name, spec, stored, scene, scene_mode,
                          "该类型不能在网页中编辑")


def normalize_parameters(params_payload: dict[str, Any], scene: int) -> list[dict[str, Any]]:
    """Normalize qc.params() for one block at the active scene."""
    if type(scene) is not int or not 0 <= scene < 8:
        raise ValueError("scene must be 0..7")
    model_id = int(params_payload.get("model_id") or 0)
    return [normalize_parameter(model_id, raw, scene)
            for raw in params_payload.get("parameters") or []]


def bypass_flags(preset: Any, row: int, column: int) -> tuple[list[bool], bool]:
    try:
        cell = preset.bypass[row].colBypass[column]
    except (IndexError, AttributeError, KeyError):
        return [False] * 8, False
    scene_mode = bool(getattr(cell, "sceneMode", False))
    raw_flags = list(getattr(cell, "sceneBypass", []) or [])
    if scene_mode:
        flags = [bool(getattr(raw_flags[i], "bypass", False)) if i < len(raw_flags) else False
                 for i in range(8)]
    else:
        base = bool(getattr(raw_flags[0], "bypass", False)) if raw_flags else False
        flags = [base] * 8
    return flags, scene_mode


def normalize_position(pointer: Any) -> dict[str, Any] | None:
    if not isinstance(pointer, dict):
        return None
    if pointer.get("position") is None and not pointer.get("folder_key"):
        return None
    return {
        "index": pointer.get("position"),
        "folder_key": pointer.get("folder_key"),
        "is_factory": bool(pointer.get("is_factory")),
        "is_downloads": bool(pointer.get("is_downloads")),
        "is_plugin": bool(pointer.get("is_plugin")),
        "downloads_key": pointer.get("downloads_key") or None,
        "plugin_key": pointer.get("plugin_key") or None,
    }


# Input gate control (28000) and lane output control (23000) live on every
# grid row, including unrouted rows that only carry defaults. Display units
# come from the catalog so the UI never invents a dB scale.
INPUT_CONTROL_MODEL = 28000
OUTPUT_CONTROL_MODEL = 23000
_INPUT_GAIN_INDEX = 3
_INPUT_GATE_BYPASS_INDEX = 1
_INPUT_NOISE_REDUCTION_INDEX = 0
_OUTPUT_VOLUME_INDEX = 0
_OUTPUT_PAN_INDEX = 1
_OUTPUT_MUTE_INDEX = 2
_OUTPUT_SOLO_INDEX = 3
# "Prev Row" / "Sidechain Buffer" inputs and Next Row outputs are internal
# feeds, not ports with an input gain or lane output volume control.
_INTERNAL_INPUT_IDS = frozenset({7, 14})
_INTERNAL_OUTPUT_IDS = frozenset({16, 17, 18})


def _first_control(chain: Any, field: str) -> Any | None:
    items = list(getattr(chain, field, []) or [])
    return items[0] if items else None


def _param_at(control: Any, index: int) -> Any | None:
    params = list(getattr(control, "params", []) or [])
    for parameter in params:
        if getattr(parameter, "index", None) == index:
            return parameter
    return params[index] if 0 <= index < len(params) else None


def _control_model_id(control: Any, fallback: int) -> int:
    value = int(getattr(control, "hash", 0) or 0) or fallback
    return value if catalog.lookup(value) is not None else fallback


def _display_value(model_id: int, index: int, raw: Any) -> float | None:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    try:
        value = float(catalog.to_display(model_id, index, float(raw)))
    except Exception:
        return None
    return round(value, 2) if math.isfinite(value) else None


def _display_bounds(model_id: int, index: int) -> tuple[float | None, float | None]:
    bounds = catalog.display_range(model_id, index)
    if bounds is None:
        return None, None
    return round(float(bounds[0]), 2), round(float(bounds[1]), 2)


def _switch_state(model_id: int, index: int, raw: Any) -> bool | None:
    value = _display_value(model_id, index, raw)
    return None if value is None else value >= 0.5


def normalize_io_levels(preset: Any, scene: int, routing: list[dict[str, Any]]) -> dict[str, Any]:
    """Read the current preset's input gain and lane output controls.

    Only rows that are part of an active signal path are returned: every row
    stores default controls even when unrouted, and those defaults are not
    the preset's real I/O levels. Physical port names make each entry
    self-describing so the UI can pin Input 1/2 and the main output while
    listing any extra ports actually in use.
    """
    inputs: list[dict[str, Any]] = []
    outputs: list[dict[str, Any]] = []
    for row, chain in enumerate(preset.chains):
        route = routing[row]
        if not route.get("active"):
            continue
        input_id = int(route.get("input_id") or 0)
        if input_id > 0 and input_id not in _INTERNAL_INPUT_IDS:
            control = _first_control(chain, "input_control")
            model_id = _control_model_id(control, INPUT_CONTROL_MODEL) if control is not None else INPUT_CONTROL_MODEL
            gain_param = _param_at(control, _INPUT_GAIN_INDEX) if control is not None else None
            bypass_param = _param_at(control, _INPUT_GATE_BYPASS_INDEX) if control is not None else None
            noise_param = _param_at(control, _INPUT_NOISE_REDUCTION_INDEX) if control is not None else None
            gain_raw = stored_value(gain_param, scene) if gain_param is not None else None
            lo, hi = _display_bounds(model_id, _INPUT_GAIN_INDEX)
            inputs.append({
                "row": row,
                "port_id": input_id,
                "port": port_name("input", input_id),
                "gain_db": _display_value(model_id, _INPUT_GAIN_INDEX, gain_raw),
                "gain_min": lo,
                "gain_max": hi,
                "gain_raw": gain_raw if isinstance(gain_raw, (int, float)) and not isinstance(gain_raw, bool) else None,
                "gate_bypass": _switch_state(model_id, _INPUT_GATE_BYPASS_INDEX,
                                             stored_value(bypass_param, scene) if bypass_param is not None else None),
                "noise_reduction": _display_value(model_id, _INPUT_NOISE_REDUCTION_INDEX,
                                                  stored_value(noise_param, scene) if noise_param is not None else None),
            })
        output_id = int(route.get("output_id") or 0)
        if output_id > 0 and output_id not in _INTERNAL_OUTPUT_IDS:
            control = _first_control(chain, "output_control")
            model_id = _control_model_id(control, OUTPUT_CONTROL_MODEL) if control is not None else OUTPUT_CONTROL_MODEL
            def _raw(index: int) -> Any:
                parameter = _param_at(control, index) if control is not None else None
                return stored_value(parameter, scene) if parameter is not None else None
            volume_raw = _raw(_OUTPUT_VOLUME_INDEX)
            lo, hi = _display_bounds(model_id, _OUTPUT_VOLUME_INDEX)
            outputs.append({
                "row": row,
                "port_id": output_id,
                "port": port_name("output", output_id),
                "volume_db": _display_value(model_id, _OUTPUT_VOLUME_INDEX, volume_raw),
                "volume_min": lo,
                "volume_max": hi,
                "volume_raw": volume_raw if isinstance(volume_raw, (int, float)) and not isinstance(volume_raw, bool) else None,
                "pan": _display_value(model_id, _OUTPUT_PAN_INDEX, _raw(_OUTPUT_PAN_INDEX)),
                "mute": _switch_state(model_id, _OUTPUT_MUTE_INDEX, _raw(_OUTPUT_MUTE_INDEX)),
                "solo": _switch_state(model_id, _OUTPUT_SOLO_INDEX, _raw(_OUTPUT_SOLO_INDEX)),
            })
    return {"inputs": inputs, "outputs": outputs}


def _tempo_bpm(preset: Any, scene: int) -> float | None:
    try:
        parameter = preset.tempoProgramData[0].params[0]
        raw = stored_value(parameter, scene)
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return None
        bpm = 40.0 + float(raw) * 200.0
        if not math.isfinite(bpm) or not 40.0 <= bpm <= 240.0:
            return None
        return round(bpm, 1)
    except (IndexError, AttributeError, KeyError):
        return None


def normalize_preset(preset: Any, *, scene: int, position: Any, mode: str) -> dict[str, Any]:
    """Build PresetView from qc.preset(), qc.scene() and the setlist pointer."""
    if type(scene) is not int or not 0 <= scene < 8:
        raise ValueError("scene must be 0..7")
    chains = list(preset.chains)
    if len(chains) != 4 or any(len(chain.models) != 8 for chain in chains):
        raise RuntimeError("设备未返回完整的 4×8 预设")
    if mode not in {"device", "demo"}:
        raise ValueError("mode must be device or demo")

    labels = [str(label) if label is not None else "" for label in list(preset.scene_labels)[:8]]
    labels.extend([""] * (8 - len(labels)))
    colors = [int(color) & 0xFFFFFFFF for color in list(preset.scene_colors)[:8]]
    colors.extend([0] * (8 - len(colors)))

    blocks: list[list[dict[str, Any] | None]] = []
    block_count = 0
    for row, chain in enumerate(chains):
        row_blocks: list[dict[str, Any] | None] = []
        for column, model in enumerate(chain.models):
            model_id = int(getattr(model, "hash", 0) or 0)
            if not model_id:
                row_blocks.append(None)
                continue
            metadata = catalog.lookup(model_id) or {}
            model_name = str(metadata.get("name") or f"Unknown Model #{model_id}")
            model_name = _capture_display_name(model, model_id, model_name)
            flags, scene_mode = bypass_flags(preset, row, column)
            row_blocks.append({
                "row": row,
                "column": column,
                "model": model_name,
                "model_id": model_id,
                "category": str(metadata.get("category") or "未知类别"),
                "category_id": metadata.get("category_id"),
                "based_on": metadata.get("tm") or "",
                "bypass": flags[scene],
                "scene_mode": scene_mode,
                "bypass_scenes": flags,
            })
            block_count += 1
        blocks.append(row_blocks)

    output_ids = [int(getattr(chain, "out_portid", 0) or 0) for chain in chains]
    incoming: list[list[int]] = [[] for _ in range(4)]
    for source, output_id in enumerate(output_ids):
        for target in _NEXT_ROW_TARGETS.get(output_id, ()):
            if target != source and source not in incoming[target]:
                incoming[target].append(source)

    split_points: list[tuple[int | None, int | None]] = []
    for chain in chains:
        split_start = None
        split_end = None
        for point in getattr(chain, "split_control_points", []) or []:
            start, end = int(getattr(point, "split", -1)), int(getattr(point, "mix", -1))
            if start >= 0 or end >= 0:
                split_start, split_end = start, end
                break
        split_points.append((split_start, split_end))

    routing: list[dict[str, Any]] = []
    for row, chain in enumerate(chains):
        input_id = int(getattr(chain, "in_portid", 0) or 0)
        output_id = output_ids[row]
        split_start, split_end = split_points[row]
        # Rows 2 and 4 (indexes 1 and 3) can be split branches of the row above
        # when that row's chain exposes a splitter/mixer point.
        origin_has_split = row in (1, 3) and any(
            value is not None and value >= 0 for value in split_points[row - 1]
        )
        fed = input_id > 0 or bool(incoming[row])
        signal_active = bool(fed and output_id > 0)
        routing.append({
            "row": row,
            "input_id": input_id,
            "input": port_name("input", input_id),
            "output_id": output_id,
            "output": port_name("output", output_id),
            "incoming_from": incoming[row],
            "split_start": split_start,
            "split_end": split_end,
            "split_branch": bool(origin_has_split),
            "has_blocks": any(block is not None for block in blocks[row]),
            "active": signal_active,
        })

    default_scene = int(getattr(preset, "default_scene", 0) or 0)
    if not 0 <= default_scene < 8:
        default_scene = 0
    return {
        "mode": mode,
        "name": str(getattr(preset, "name", "") or "未命名预设"),
        "hash": int(getattr(preset, "hash", 0) or 0) or None,
        "position": normalize_position(position),
        "tempo": _tempo_bpm(preset, scene),
        "scene": scene,
        "default_scene": default_scene,
        "scene_labels": labels,
        "scene_colors": colors,
        "blocks": blocks,
        "routing": routing,
        "io_levels": normalize_io_levels(preset, scene, routing),
        "block_count": block_count,
    }


def catalog_item_summary(model: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": model.get("id"),
        "name": model.get("name") or "",
        "tm": model.get("tm") or "",
        "category": model.get("category") or "",
        "category_id": model.get("category_id"),
        "param_count": len(model.get("params") or []),
    }
