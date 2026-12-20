"""Local device catalog and direct Quad Cortex control commands."""

import argparse
import json
import sys

from qc_catalog import DATA, ROOT, search_catalog, sync_official, write_json


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1 and sys.argv[1] == "control":
        from qc_control import main as control_main
        control_main(sys.argv[2:])
        return
    parser = argparse.ArgumentParser(description="Quad Cortex catalog and direct USB tone tools")
    parser.add_argument("--offline", action="store_true", help="Use the cached official list")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sync", help="Update official device mappings and change history")
    search = commands.add_parser("search", help="Find model or real device names")
    search.add_argument("query")
    commands.add_parser("status", help="Refresh firmware/model catalog and inspect the current preset")
    commands.add_parser("slots", help="List all occupied user slots")
    commands.add_parser("devices", help="List directly connected physical devices")
    build = commands.add_parser("build", help="Build the saved Can't Stop recipe in an empty user slot")
    build.add_argument("--recipe", default="tones/cant-stop-blackcat.json")
    build.add_argument("--slot", help="An empty slot, for example 5G. Default is first empty.")
    build.add_argument("--overwrite", action="store_true",
                       help="Replace the slot when it already holds this recipe's preset name.")
    args = parser.parse_args()
    if args.command == "devices":
        from qc_extended import backend
        print(json.dumps(backend.list_devices(), ensure_ascii=False, indent=2))
        return
    official = sync_official(offline=args.offline)
    if args.command == "sync":
        return
    if args.command == "search":
        for item in search_catalog(official, args.query):
            print(f"[{item['kind']}] {item['category']} | {item['name']} | {item['based_on']} | {item['added_in_coros']}")
        return
    from qc_device import connection, current_summary, list_slots, load_library, refresh_device
    with connection() as device:
        refresh_device(device, official)
        if args.command == "status":
            summary = current_summary(device)
            write_json(DATA / "current-state.json", summary)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        elif args.command == "slots":
            library = load_library()
            for entry in list_slots(device):
                if entry.name:
                    print(library.position_to_slot(entry.index), entry.name)
        elif args.command == "build":
            from qc_tone import build_tone
            recipe_path = (ROOT / args.recipe).resolve()
            build_tone(device, json.loads(recipe_path.read_text(encoding="utf-8")), args.slot,
                       overwrite=args.overwrite)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        sys.exit(1)


def cli():
    try:
        return main()
    except Exception as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        return 1
