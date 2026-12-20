"""Explicit hardware acceptance run: working edits restored; one empty slot saved."""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qc_extended import connect_extended, plain
from qc_catalog import DATA, now, write_json
from qc_mcp.transfer import _require_content


def main():
    folder = DATA / "hardware-verification" / str(time.time_ns())
    report = {"started": now(), "tests": [], "restored": False}
    with connect_extended() as qc:
        original, scene = qc.preset(), qc.scene()
        pointer = qc.transport.require_setlist_position()
        mode = qc.mode()
        report.update(status=qc.status(), snapshot=qc.snapshot(folder / "original.json"))
        write_json(folder / "report.json", report)

        def run(name, operation):
            only = os.environ.get("QC_VERIFY_ONLY")
            if only and name not in only.split(","):
                return
            print("RUN", name, flush=True)
            try:
                value = operation()
                report["tests"].append({"name": name, "passed": True, "result": value})
                print("PASS", name, flush=True)
            except Exception as error:
                report["tests"].append({"name": name, "passed": False, "error": str(error)})
                print("FAIL", name, str(error), flush=True)
            finally:
                try:
                    qc.restore_working(original, scene)
                except Exception as error:
                    # An acknowledgement can be lost after the restore landed.
                    # Confirm the full content instead of repeating a mutation.
                    _require_content(original, qc.preset())
                    qc.transport.confirm_scene(scene)
                    report.setdefault("restore_ack_errors", []).append(str(error))
                write_json(folder / "report.json", report)

        try:
            run("snapshot_restore", lambda: qc.restore(str(folder / "original.json")))
            run("parameter_display", lambda: qc.set(0, 3, "GAIN", 2.7))
            run("scene_parameter", lambda: qc.set(0, 3, "GAIN", 2.6, scene=2))
            run("native_bypass", lambda: qc.bypass(0, 5, [True, False] * 4))
            run("scene_label_color", lambda: qc.scene_label(7, "SDK verify", 0xFF45F862))
            run("scene_copy", lambda: qc.copy_scene(0, 7))
            run("cab_position", lambda: qc.cab(0, 4, mic=1, position=.35))
            run("expression", lambda: qc.expression(0, 3, "GAIN", pedal=2, minimum=.2, maximum=.8))
            run("expression_bypass", lambda: qc.expression_bypass(0, 5, pedal=2, mode=1, delay_ms=250))
            run("stomp_label", lambda: qc.stomp_label(7, "SDK verify"))
            run("midi_relative_slot", lambda: qc.midi_out(7, 11, {"kind": "cc_relative", "channel": 1, "cc": 22}))
            run("tempo_preset", lambda: qc.tempo(113))
            run("tempo_subdivision", lambda: qc.tempo_option("SUBDIVISIONS", 1))
            run("route_unused_row", lambda: qc.route(2, input=2, output=0))
            run("split_unused_row", lambda: qc.split(2, 1, 6))
            slots = qc.transport._read_save_folder(pointer["folder_key"])
            empty = next((i for i in reversed(range(256)) if not slots[i]["name"] and not slots[i]["key"]
                          and not slots[i]["is_readonly"]), None)
            existing_test = next((i for i in reversed(range(256))
                                  if slots[i]["name"] == "SDK Hardware Verify"), None)
            if existing_test is not None:
                empty = existing_test
            if empty is not None:
                recipe = {"name": "SDK Hardware Verify", "scenes": list("ABCDEFGH"),
                          "blocks": [{"row": 2, "column": 0, "model": "Gain", "params": {"LEVEL": {"raw": .4}},
                                      "bypass": [True, False] * 4}],
                          "routes": [{"row": 0, "input": 0, "output": 0}, {"row": 2, "input": 2, "output": 0}],
                          "scene_parameters": [{"row": 2, "column": 0, "param": "PAN", "values": [0,.1,.2,.3,0,-.1,-.2,-.3]}]}
                report["test_slot"] = empty
                run("multirow_build_save_recall", lambda: qc.build(recipe, empty, pointer["folder_key"],
                                                                   overwrite=existing_test is not None))
        finally:
            current = qc.transport.require_setlist_position()
            if current != pointer:
                qc.transport.recall_verified(pointer["folder_key"], pointer["position"], pointer["is_factory"])
            qc.restore_working(original, scene)
            if qc.mode().get("mode") != mode.get("mode"):
                qc.mode(mode=mode["mode"])
            _require_content(original, qc.preset())
            report["restored"] = qc.scene() == scene and qc.transport.require_setlist_position() == pointer
            report["completed"] = now()
            write_json(folder / "report.json", report)
    print("REPORT", folder / "report.json", flush=True)
    print(json.dumps({"passed": sum(t["passed"] for t in report["tests"]),
                      "total": len(report["tests"]), "restored": report["restored"]}))


if __name__ == "__main__":
    main()
