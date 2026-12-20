"""Assign native scene bypass through the block's hidden trailing parameter.

Protocol reference: lexasoft123/qc-mcp tests/test_bypass_scenes.py and
src/qc_mcp/transport.py. The index comes from the live preset, not ModelRepo.
"""

import argparse
import json

from qc_catalog import DATA, now, write_json
from qc_device import connection, load_library


def set_scene_bypass(device, row, column, flags):
    """Write eight native bypass flags, verify them, and restore the active scene."""
    if len(flags) != 8 or any(type(flag) is not bool for flag in flags):
        raise ValueError("flags must contain exactly eight booleans, A through H")
    if not 0 <= row < 4 or not 0 <= column < 8:
        raise ValueError("row must be 0..3 and column must be 0..7")
    library = load_library()
    preset = device.read_current_preset()
    model = preset.chains[row].models[column]
    if not model.hash or not model.params:
        raise ValueError("The selected cell has no block parameters")
    index = len(model.params)
    original_scene = device.active_scene()
    original = library.bypass_state(preset, row, column)
    try:
        device.set_param_scene_mode(row, column, index, True)
        assigned = library.bypass_state(device.read_current_preset(), row, column)
        if not assigned.scene_mode:
            raise RuntimeError("Device did not confirm the native bypass scene assignment")
        for scene, bypassed in enumerate(flags):
            device.switch_scene(scene)
            if int(device.active_scene()) != scene:
                raise RuntimeError(f"Device did not confirm scene {scene}")
            device.set_bypass(row, column, bypassed)
        actual = library.bypass_state(device.read_current_preset(), row, column)
        if not actual.scene_mode or tuple(flags) != actual.scenes:
            raise RuntimeError(f"Scene bypass readback differs: {actual}")
        return {"model_id": model.hash, "bypass_param_index": index,
                "scene_mode": actual.scene_mode, "scenes": list(actual.scenes)}
    except Exception:
        restore_bypass(device, row, column, index, original)
        raise
    finally:
        device.switch_scene(original_scene)


def restore_bypass(device, row, column, index, original):
    library = load_library()
    device.set_param_scene_mode(row, column, index, original.scene_mode)
    if original.scene_mode:
        for scene, flag in enumerate(original.scenes):
            device.switch_scene(scene)
            if int(device.active_scene()) != scene:
                raise RuntimeError("Could not confirm scene during restoration")
            device.set_bypass(row, column, flag)
    else:
        device.set_bypass(row, column, original.scenes[0])
    restored = library.bypass_state(device.read_current_preset(), row, column)
    if restored != original:
        raise RuntimeError(f"Bypass restoration differs: {restored}, expected {original}")


def main():
    parser = argparse.ArgumentParser(description="Test native scene bypass and restore the original state")
    parser.add_argument("--row", type=int, required=True, choices=range(1, 5))
    parser.add_argument("--column", type=int, required=True, choices=range(1, 9))
    parser.add_argument("--pattern", default="11011101", help="Eight 0/1 flags. 1 means bypassed.")
    args = parser.parse_args()
    if len(args.pattern) != 8 or set(args.pattern) - {"0", "1"}:
        parser.error("pattern must be eight 0/1 flags")
    row, column = args.row - 1, args.column - 1
    library = load_library()
    with connection() as device:
        preset = device.read_current_preset()
        scene = device.active_scene()
        original = library.bypass_state(preset, row, column)
        index = len(preset.chains[row].models[column].params)
        report = {"tested_at": now(), "coros": device.version().zenos_git_hash,
                  "preset": preset.name, "original_scene": scene.name,
                  "row": row, "column": column, "original": original._asdict()}
        try:
            report["result"] = set_scene_bypass(device, row, column,
                                                [flag == "1" for flag in args.pattern])
            report["passed"] = True
        finally:
            try:
                restore_bypass(device, row, column, index, original)
                device.switch_scene(scene)
                report["restoration_passed"] = device.active_scene() == scene
            finally:
                write_json(DATA / "bypass-probe.json", report)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
