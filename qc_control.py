"""CLI for the version-aware extension API. JSON coordinates are zero-based."""

import argparse
import json
import sys
from pathlib import Path

from qc_extended import ExtendedQuadCortex, backend, catalog, connect_extended, encode_value

ACTIONS = (
    "status", "params", "set", "bypass", "cab", "route", "split", "presets",
    "load_device_preset", "save_device_preset", "load_settings_preset", "assets",
    "add_asset", "read", "telemetry", "midi_settings", "midi_cc", "looper", "save", "snapshot",
    "build", "restore", "io", "global_eq", "stomp", "midi_out", "undo", "tempo",
    "set_scene", "set_default_scene", "scene_label", "copy_scene", "mode", "expression", "expression_bypass", "stomp_label", "tuner",
    "tempo_settings", "set_tempo_param", "tempo_option", "io_settings",
    "midi_pc", "list_directory", "read_save_folder", "set_lane_volume_scenes", "power",
)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("devices", "models", "convert", "midi_address", *ACTIONS))
    parser.add_argument("--args", default="{}", help="JSON keyword arguments or @path/to/arguments.json")
    parser.add_argument("--device", help="Physical device_id from the devices command")
    args = parser.parse_args(argv)
    if args.action == "devices":
        print(json.dumps(backend.list_devices(), ensure_ascii=False, indent=2))
        return 0
    value = Path(args.args[1:]).read_text(encoding="utf-8") if args.args.startswith("@") else args.args
    kwargs = json.loads(value)
    if not isinstance(kwargs, dict):
        parser.error("--args must be a JSON object")
    if args.action == "convert":
        result = encode_value(**kwargs)
    elif args.action == "midi_address":
        from qc_mcp.midi_guide import address
        result = address(**({"channel": 1, "mini": False} | kwargs))
    elif args.action == "models":
        result = catalog.find(**kwargs)
    else:
        method = getattr(ExtendedQuadCortex, args.action)
        import inspect
        inspect.signature(method).bind(None, **kwargs)
        with connect_extended(args.device) as device:
            result = getattr(device, args.action)(**kwargs)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cli():
    try:
        return main()
    except Exception as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(cli())
