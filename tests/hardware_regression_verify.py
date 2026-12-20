"""Targeted live regression checks for the recent Quad Cortex SDK fixes.

The test snapshots the original working preset, pointer, scene, mode and global
settings before mutating anything.  It restores the exact original state after
every case (including after an exception) and only writes to an empty writable
My Presets slot or an existing slot named exactly "SDK Hardware Verify".
"""

import hashlib
import json
import sys
import time
import traceback
from pathlib import Path

from google.protobuf.json_format import ParseDict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qc_catalog import DATA, now, write_json
from qc_extended import USER_FOLDER, connect_extended, plain
from qc_extended_build import inspect, prepare
from qc_mcp.preset import describe_midi_out
from qc_mcp.transfer import _require_content

TEST_NAME = "SDK Hardware Verify"
FACTORY_FOLDER = "/opt/neuraldsp/Factory Library"


def canonical(value):
    """Drop request IDs/transient metadata, keeping all meaningful state."""
    if isinstance(value, dict):
        return {k: canonical(v) for k, v in value.items() if k != "request_id"}
    if isinstance(value, list):
        return [canonical(v) for v in value]
    return value


def mode_state(qc):
    value = qc.mode()
    return {"mode": value.get("mode"),
            "available_modes": value.get("available_modes", {}).get("modes")}


def global_state(qc):
    return {"io_settings": canonical(qc.io_settings()),
            "midi_settings": canonical(qc.midi_settings()),
            "tuner": canonical(qc.tuner())}


def active_midi_slots(description):
    active = []
    groups = [(-1, description.get("on_preset_load", []))]
    groups += [(group["source"], group["messages"])
               for group in description.get("footswitches", []) +
               description.get("expression_pedals", [])]
    for source, entries in groups:
        for slot, message in enumerate(entries):
            if any(message.get(key) for key in ("type", "channel", "param1", "param2", "param3")):
                active.append({"source": source, "slot": slot, "message": message})
    return active


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def verify_original(qc, context):
    """Compare the live unit with the complete pre-mutation snapshot."""
    checks = {}
    errors = []
    result = {"checks": checks}
    original = context["original"]
    try:
        live = qc.preset()
        live_bytes = live.SerializeToString(deterministic=True)
        result["live_name"] = live.name
        result["live_pb_sha256"] = hash_bytes(live_bytes)
        result["live_pb_bytes"] = len(live_bytes)
        checks["preset_exact"] = live == original
        checks["snapshot_pb_equal"] = live_bytes == context["original_pb"]
        if live != original:
            result["diff_fields"] = [
                field.name for field in original.DESCRIPTOR.fields
                if getattr(original, field.name) != getattr(live, field.name)
            ]
            result["live_metadata"] = {
                field: (list(getattr(live, field)) if field == "tags"
                        else str(getattr(live, field)))
                for field in ("name", "date", "hash", "author_name", "author_id", "tags")
            }
        try:
            _require_content(original, live)
            checks["_require_content"] = True
        except Exception as error:
            checks["_require_content"] = False
            result["_require_content_error"] = f"{type(error).__name__}: {error}"
    except Exception as error:
        errors.append({"stage": "preset_read", "error": f"{type(error).__name__}: {error}"})
        checks["preset_exact"] = False
        checks["snapshot_pb_equal"] = False
        checks["_require_content"] = False
    try:
        pointer = qc.transport.require_setlist_position()
        result["pointer"] = pointer
        checks["pointer_exact"] = pointer == context["pointer"]
    except Exception as error:
        errors.append({"stage": "pointer_read", "error": f"{type(error).__name__}: {error}"})
        checks["pointer_exact"] = False
    try:
        scene = qc.scene()
        result["scene"] = scene
        checks["scene_exact"] = scene == context["scene"]
    except Exception as error:
        errors.append({"stage": "scene_read", "error": f"{type(error).__name__}: {error}"})
        checks["scene_exact"] = False
    try:
        mode = mode_state(qc)
        result["mode"] = mode
        checks["mode_exact"] = mode == context["mode"]
    except Exception as error:
        errors.append({"stage": "mode_read", "error": f"{type(error).__name__}: {error}"})
        checks["mode_exact"] = False
    try:
        globals_now = global_state(qc)
        checks["globals_exact"] = globals_now == context["globals"]
        if not checks["globals_exact"]:
            result["globals_mismatch"] = {"expected": context["globals"], "actual": globals_now}
    except Exception as error:
        errors.append({"stage": "globals_read", "error": f"{type(error).__name__}: {error}"})
        checks["globals_exact"] = False
    if errors:
        result["errors"] = errors
    expected_flags = ("preset_exact", "snapshot_pb_equal", "_require_content", "pointer_exact",
                      "scene_exact", "mode_exact", "globals_exact")
    result["ok"] = all(result["checks"].get(flag) is True for flag in expected_flags)
    return result


def quick_original_state(qc, context):
    try:
        return (qc.transport.get_setlist_position() == context["pointer"]
                and qc.scene() == context["scene"]
                and qc.preset() == context["original"])
    except Exception:
        return False


def recall_original_slot(qc, context):
    """Reload the stored original slot, restoring file metadata omitted by UNDO."""
    pointer = context["pointer"]
    _, recalled_pointer = qc.transport.recall_verified(
        pointer["folder_key"], pointer.get("position", 0),
        pointer.get("is_factory", False),
        downloads_key=pointer.get("downloads_key", ""),
        plugin_key=pointer.get("plugin_key", ""))
    if recalled_pointer != pointer:
        raise RuntimeError(f"Recalled pointer differs: {recalled_pointer}")
    if qc.scene() != context["scene"]:
        qc.transport.confirm_scene(context["scene"])


def cleanup_restore(qc, context):
    """Restore original pointer/content/scene; re-read before any retry."""
    errors = []
    if not quick_original_state(qc, context):
        # The original slot is a stored Factory preset whose exact protobuf
        # (including name/date/hash metadata) is restored by recalling it.
        # Staging via RecallPreset UNDO content otherwise leaves name empty.
        try:
            recall_original_slot(qc, context)
        except Exception as error:
            errors.append({"stage": "recall_original_slot",
                           "error": f"{type(error).__name__}: {error}"})
        if not quick_original_state(qc, context):
            try:
                current_pointer = qc.transport.get_setlist_position()
            except Exception as error:
                current_pointer = None
                errors.append({"stage": "pointer_read_for_restore",
                               "error": f"{type(error).__name__}: {error}"})
            try:
                qc.restore_working(
                    context["original"], context["scene"],
                    position=(context["pointer"]
                              if current_pointer != context["pointer"] else None))
            except Exception as error:
                errors.append({"stage": "restore_working",
                               "error": f"{type(error).__name__}: {error}"})
        if not quick_original_state(qc, context):
            try:
                qc.restore(str(context["snapshot_path"]))
            except Exception as error:
                errors.append({"stage": "restore_snapshot_retry",
                               "error": f"{type(error).__name__}: {error}"})
        if not quick_original_state(qc, context):
            try:
                recall_original_slot(qc, context)
            except Exception as error:
                errors.append({"stage": "recall_original_slot_final",
                               "error": f"{type(error).__name__}: {error}"})
    try:
        current_mode = mode_state(qc)
        if current_mode["mode"] != context["mode"]["mode"]:
            qc.mode(mode=context["mode"]["mode"])
        current_mode = mode_state(qc)
        if current_mode["available_modes"] != context["mode"]["available_modes"]:
            qc.mode(cycle=context["mode"]["available_modes"])
    except Exception as error:
        errors.append({"stage": "mode_restore",
                       "error": f"{type(error).__name__}: {error}"})
    return errors


def directory_check(qc, context):
    try:
        files = qc.transport._read_save_folder(USER_FOLDER)
        changes = []
        for index, (before, after) in enumerate(zip(context["directory_before"], files)):
            if index == context["test_slot"]:
                continue
            if before != after:
                changes.append({"position": index, "before": before, "after": after})
        final_entry = files[context["test_slot"]]
        return {
            "other_named_presets_unchanged": not changes,
            "changes_except_test_slot": changes,
            "test_slot_final": final_entry,
            "test_slot_is_readonly": final_entry["is_readonly"],
            "test_slot_name_exact": final_entry["name"] == TEST_NAME,
        }
    except Exception as error:
        return {"other_named_presets_unchanged": False,
                "error": f"{type(error).__name__}: {error}"}


def main():
    run_id = str(time.time_ns())
    folder = DATA / "hardware-verification" / run_id
    folder.mkdir(parents=True, exist_ok=False)
    report_path = folder / "report.json"
    snapshot_path = folder / "original.json"
    report = {
        "run_id": run_id,
        "started": now(),
        "tests": [],
        "restored": False,
        "snapshot": {"path": str(snapshot_path)},
        "report_path": str(report_path),
    }

    def flush():
        write_json(report_path, report)

    flush()
    context = None
    fatal = None

    try:
        with connect_extended() as qc:
            try:
                firmware = {
                    "coros": qc.transport.firmware,
                    "protocol": qc.transport.protocol_version,
                    "protocol_verified": qc.transport.protocol_version_verified,
                    "device_id": qc.transport.device_id,
                }
                report["firmware"] = firmware
                pointer = qc.transport.require_setlist_position()
                scene = qc.scene()
                status = qc.status()
                mode_before = mode_state(qc)
                original = qc.preset()
                original = type(original)()
                # Re-read into an independent copy so later reads cannot alias it.
                original.CopyFrom(qc.preset())
                original_pb = original.SerializeToString(deterministic=True)
                (folder / "original.pb").write_bytes(original_pb)
                snapshot = qc.snapshot(snapshot_path)
                snapshot_data = json.loads(snapshot_path.read_text(encoding="utf-8"))
                snapshot_parsed = ParseDict(snapshot_data["preset"], type(original)())
                pointer_after_snapshot = qc.transport.require_setlist_position()
                scene_after_snapshot = qc.scene()
                pb_after_snapshot = qc.preset().SerializeToString(deterministic=True)
                snapshot_consistent = (
                    snapshot_data["protocol"] == qc.transport.protocol_version
                    and snapshot_data["position"] == pointer
                    and snapshot_data["scene"] == scene
                    and snapshot_parsed == original
                    and pointer_after_snapshot == pointer
                    and scene_after_snapshot == scene
                    and pb_after_snapshot == original_pb
                )
                globals_before = global_state(qc)
                directory_before = qc.transport._read_save_folder(USER_FOLDER)
                existing_slots = [
                    i for i, item in enumerate(directory_before)
                    if item["name"] == TEST_NAME and not item["is_readonly"]
                ]
                if existing_slots:
                    if len(existing_slots) != 1:
                        raise RuntimeError(f"Multiple slots named {TEST_NAME!r}: {existing_slots}")
                    test_slot = existing_slots[0]
                    slot_existed = True
                else:
                    test_slot = next(
                        (i for i, item in reversed(list(enumerate(directory_before)))
                         if not item["name"] and not item["key"] and not item["is_readonly"]),
                        None,
                    )
                    if test_slot is None:
                        raise RuntimeError("No empty writable My Presets slot is available")
                    slot_existed = False

                context = {
                    "original": original,
                    "original_pb": original_pb,
                    "pointer": pointer,
                    "scene": scene,
                    "mode": mode_before,
                    "globals": globals_before,
                    "snapshot_path": snapshot_path,
                    "test_slot": test_slot,
                    "slot_existed": slot_existed,
                    "directory_before": directory_before,
                }
                baseline = {
                    "recorded_at": now(),
                    "firmware": firmware,
                    "status": status,
                    "pointer": pointer,
                    "scene": scene,
                    "mode": mode_before,
                    "globals": globals_before,
                    "snapshot": snapshot,
                    "snapshot_consistent": snapshot_consistent,
                    "original_pb_sha256": hash_bytes(original_pb),
                    "original_pb_bytes": len(original_pb),
                    "test_slot": test_slot,
                    "test_slot_existed": slot_existed,
                    "directory_before": [
                        {k: item.get(k) for k in ("name", "key", "date_ms", "is_readonly")}
                        for item in directory_before
                    ],
                }
                write_json(folder / "baseline.json", baseline)
                report.update({
                    "firmware": firmware,
                    "original_pointer": pointer,
                    "original_scene": scene,
                    "original_mode": mode_before,
                    "original_preset_name": original.name,
                    "original_pb_sha256": hash_bytes(original_pb),
                    "original_pb_bytes": len(original_pb),
                    "snapshot_consistent": snapshot_consistent,
                    "baseline_path": str(folder / "baseline.json"),
                    "test_slot": test_slot,
                    "test_slot_existed_before": slot_existed,
                    "test_slot_name": TEST_NAME,
                    "global_state_before": {
                        "midi_settings": globals_before["midi_settings"],
                        "tuner": globals_before["tuner"],
                    },
                })
                flush()

                preconditions = {
                    "firmware_4_2_0": firmware["coros"] == "4.2.0",
                    "protocol_4_2_verified": firmware["protocol"] == "4.2"
                    and firmware["protocol_verified"] is True,
                    "factory_pointer_slot_38": pointer.get("folder_key") == FACTORY_FOLDER
                    and pointer.get("position") == 38 and pointer.get("is_factory") is True,
                    "preset_swiss_knife": status.get("preset") == "Swiss Knife"
                    and original.name == "Swiss Knife",
                    "scene_0": scene == 0,
                    "snapshot_matches_state": snapshot_consistent,
                }
                report["preconditions"] = preconditions
                if not all(preconditions.values()):
                    raise RuntimeError(f"Unexpected starting state: {preconditions}")

                def record(name, operation):
                    entry = {"name": name, "passed": False}
                    report["tests"].append(entry)
                    flush()
                    try:
                        entry["result"] = operation()
                        entry["passed"] = True
                    except Exception as error:
                        entry["error"] = f"{type(error).__name__}: {error}"
                        entry["traceback"] = traceback.format_exc()
                    try:
                        cleanup_errors = cleanup_restore(qc, context)
                        verification = verify_original(qc, context)
                    except Exception as error:
                        cleanup_errors = [{"stage": "cleanup_exception",
                                           "error": f"{type(error).__name__}: {error}"}]
                        verification = {"ok": False, "error": str(error)}
                    entry["restoration"] = {
                        "ok": verification.get("ok", False),
                        "cleanup_errors": cleanup_errors,
                        "verification": verification,
                    }
                    if not verification.get("ok", False):
                        entry["passed"] = False
                    flush()
                    if not verification.get("ok", False):
                        raise RuntimeError(f"Original state was not restored after {name}")
                    return entry

                def test_build():
                    live_before = qc.preset()
                    if live_before != original:
                        raise AssertionError("Build test did not start from the original preset")
                    midi_description = describe_midi_out(live_before)
                    write_json(folder / "inherited-midi-out.json", midi_description)
                    active_before = active_midi_slots(midi_description)
                    cleared = []
                    if active_before:
                        for source, slot in sorted({(item["source"], item["slot"])
                                                    for item in active_before}):
                            qc.midi_out(source, slot, {"kind": "none"})
                            cleared.append({"source": source, "slot": slot})
                        remaining = active_midi_slots(describe_midi_out(qc.preset()))
                        if remaining:
                            raise RuntimeError(f"Test MIDI Out was not cleared: {remaining}")
                    destination = qc.transport._read_save_folder(USER_FOLDER)[test_slot]
                    if slot_existed:
                        if destination["name"] != TEST_NAME or destination["is_readonly"]:
                            raise RuntimeError(f"Refusing unsafe overwrite of slot {test_slot}: {destination}")
                        overwrite = True
                    else:
                        if destination["name"] or destination["key"] or destination["is_readonly"]:
                            raise RuntimeError(f"Chosen empty slot {test_slot} is not empty/writable")
                        overwrite = False
                    recipe = {
                        "name": TEST_NAME,
                        "scenes": list("ABCDEFGH"),
                        "blocks": [{
                            "row": 2, "column": 0, "model": "Gain",
                            "params": {"LEVEL": {"raw": 0.4}},
                            "bypass": [True, False] * 4,
                        }],
                        "routes": [{"row": row, "input": 0, "output": 0} for row in range(4)],
                        "scene_parameters": [{
                            "row": 2, "column": 0, "param": "PAN",
                            "values": [0, 0.1, 0.2, 0.3, 0, -0.1, -0.2, -0.3],
                        }],
                    }
                    plan = prepare(recipe)
                    try:
                        build_result = qc.build(recipe, test_slot, folder=USER_FOLDER,
                                                overwrite=overwrite)
                    except Exception as error:
                        failure = {"error": f"{type(error).__name__}: {error}"}
                        try:
                            failed_live = qc.preset()
                            failed_pointer = qc.transport.get_setlist_position()
                            (folder / "build-failed-working.pb").write_bytes(
                                failed_live.SerializeToString(deterministic=True))
                            write_json(folder / "build-failed-working.json", plain(failed_live))
                            saved_bp, saved_pointer = qc.transport.recall_verified(
                                USER_FOLDER, test_slot)
                            (folder / "build-failed-saved.pb").write_bytes(
                                saved_bp.SerializeToString(deterministic=True))
                            write_json(folder / "build-failed-saved.json", plain(saved_bp))
                            failure.update({
                                "failed_working_pointer": failed_pointer,
                                "failed_working_name": failed_live.name,
                                "failed_working_metadata": {
                                    field: (list(getattr(failed_live, field))
                                            if field == "tags"
                                            else str(getattr(failed_live, field)))
                                    for field in ("name", "date", "hash", "author_name",
                                                  "author_id", "tags")
                                },
                                "saved_pointer": saved_pointer,
                                "saved_name": saved_bp.name,
                                "saved_metadata": {
                                    field: (list(getattr(saved_bp, field))
                                            if field == "tags"
                                            else str(getattr(saved_bp, field)))
                                    for field in ("name", "date", "hash", "author_name",
                                                  "author_id", "tags")
                                },
                                "failed_working_diff_vs_saved": [
                                    field.name for field in saved_bp.DESCRIPTOR.fields
                                    if getattr(saved_bp, field.name)
                                    != getattr(failed_live, field.name)
                                ],
                            })
                        except Exception as capture_error:
                            failure["capture_error"] = (
                                f"{type(capture_error).__name__}: {capture_error}")
                        write_json(folder / "build-failure-evidence.json", failure)
                        raise
                    live = qc.preset()
                    live_pointer = qc.transport.require_setlist_position()
                    problems = inspect(live, plan)
                    midi_after = describe_midi_out(live)
                    active_after = active_midi_slots(midi_after)
                    outputs = [chain.out_portid for chain in live.chains]
                    if not build_result.get("save_and_recall_verified"):
                        raise AssertionError(f"Build did not verify save/recall: {build_result}")
                    if build_result.get("problems"):
                        raise AssertionError(f"Build reported problems: {build_result['problems']}")
                    allowed = build_result.get("allowed_metadata_changes")
                    if not isinstance(allowed, dict) or set(allowed) != {
                            "author_name", "author_id", "tags"}:
                        raise AssertionError(
                            f"Build did not record the Factory->user metadata changes: {allowed}")
                    if (allowed["author_name"].get("source") != original.author_name
                            or allowed["author_id"].get("source") != original.author_id
                            or allowed["tags"].get("source") != list(original.tags)
                            or not allowed["author_name"].get("saved")
                            or allowed["author_name"]["saved"] == original.author_name
                            or not allowed["author_id"].get("saved")
                            or allowed["author_id"]["saved"] == original.author_id
                            or allowed["tags"].get("saved") != []):
                        raise AssertionError(
                            f"Build recorded unexpected metadata changes: {allowed}")
                    if live_pointer.get("folder_key") != USER_FOLDER or \
                            live_pointer.get("position") != test_slot or \
                            live_pointer.get("is_factory") is not False:
                        raise AssertionError(f"Build recalled an unexpected pointer: {live_pointer}")
                    if live.name != TEST_NAME:
                        raise AssertionError(f"Recalled saved name differs: {live.name!r}")
                    if problems:
                        raise AssertionError(f"Independent recipe inspection failed: {problems}")
                    if any(port != 0 for port in outputs):
                        raise AssertionError(f"Build outputs are not all disabled: {outputs}")
                    if active_after:
                        raise AssertionError(f"Recalled test preset has active MIDI Out: {active_after}")
                    (folder / "build-recalled.pb").write_bytes(live.SerializeToString(deterministic=True))
                    return {
                        "build_result": build_result,
                        "live_pointer": live_pointer,
                        "live_scene": qc.scene(),
                        "outputs": outputs,
                        "inputs": [chain.in_portid for chain in live.chains],
                        "inspect_problems": problems,
                        "inherited_midi_active": active_before,
                        "test_midi_cleared": cleared,
                        "recalled_midi_active": active_after,
                        "recalled_pb_sha256": hash_bytes(live.SerializeToString(deterministic=True)),
                    }

                def test_direct_save():
                    starting_recalled, starting_pointer = qc.transport.recall_verified(
                        USER_FOLDER, test_slot)
                    if starting_pointer.get("folder_key") != USER_FOLDER or \
                            starting_pointer.get("position") != test_slot or \
                            starting_recalled.name != TEST_NAME:
                        raise AssertionError(f"Direct save test did not recall test slot: {starting_pointer}")
                    qc.set(2, 0, "LEVEL", {"raw": 0.37})
                    qc.set(2, 0, "PAN", {"raw": 0.25}, scene=1)
                    qc.scene_label(7, "SDK Save Verify")
                    expected = qc.preset()
                    expected = type(expected)()
                    expected.CopyFrom(qc.preset())
                    expected_pb = expected.SerializeToString(deterministic=True)
                    expected_outputs = [chain.out_portid for chain in expected.chains]
                    if any(port != 0 for port in expected_outputs):
                        raise AssertionError(f"Direct save working outputs enabled: {expected_outputs}")
                    expected_midi = active_midi_slots(describe_midi_out(expected))
                    if expected_midi:
                        raise AssertionError(f"Direct save working preset has MIDI Out: {expected_midi}")
                    destination = qc.transport._read_save_folder(USER_FOLDER)[test_slot]
                    if destination["name"] != TEST_NAME or destination["is_readonly"]:
                        raise RuntimeError(f"Refusing direct save overwrite: {destination}")
                    save_result = qc.save(TEST_NAME, position=test_slot, folder=USER_FOLDER,
                                          overwrite=True)
                    working_after_save = qc.preset()
                    working_equal_after_save = working_after_save == expected
                    # Recall the stored Factory preset as a detour, capture its exact
                    # content, then recall our saved slot and compare the full preset.
                    factory_stored, factory_pointer = qc.transport.recall_verified(
                        original_pointer["folder_key"], original_pointer["position"],
                        original_pointer["is_factory"])
                    (folder / "factory-stored.pb").write_bytes(
                        factory_stored.SerializeToString(deterministic=True))
                    original_differs_from_stored = factory_stored != original
                    differing_fields = sorted(
                        field.name for field in original.DESCRIPTOR.fields
                        if getattr(original, field.name) != getattr(factory_stored, field.name))
                    if factory_pointer != context["pointer"]:
                        raise AssertionError(f"Factory detour pointer differs: {factory_pointer}")
                    recalled_bp, recalled_pointer = qc.transport.recall_verified(
                        USER_FOLDER, test_slot)
                    live_saved = qc.preset()
                    if live_saved != recalled_bp:
                        raise AssertionError("Saved recall readback changed between reads")
                    require_error = None
                    try:
                        _require_content(expected, live_saved, saved=True)
                    except Exception as error:
                        require_error = f"{type(error).__name__}: {error}"
                    normalized = type(live_saved)()
                    normalized.CopyFrom(live_saved)
                    metadata = {}
                    for field in ("name", "date", "hash"):
                        metadata[field] = {
                            "expected": str(getattr(expected, field)),
                            "recalled": str(getattr(live_saved, field)),
                        }
                        normalized.ClearField(field)
                        if expected.HasField(field):
                            setattr(normalized, field, getattr(expected, field))
                    independent_equal = normalized == expected
                    saved_outputs = [chain.out_portid for chain in live_saved.chains]
                    saved_midi = active_midi_slots(describe_midi_out(live_saved))
                    (folder / "direct-save-recalled.pb").write_bytes(
                        live_saved.SerializeToString(deterministic=True))
                    diff_fields = [
                        field.name for field in live_saved.DESCRIPTOR.fields
                        if getattr(expected, field.name) != getattr(live_saved, field.name)
                    ]
                    write_json(folder / "direct-save-comparison.json", {
                        "expected_metadata": {
                            field: (list(getattr(expected, field)) if field == "tags"
                                    else str(getattr(expected, field)))
                            for field in ("name", "date", "hash", "author_name",
                                          "author_id", "tags")
                        },
                        "recalled_metadata": {
                            field: (list(getattr(live_saved, field)) if field == "tags"
                                    else str(getattr(live_saved, field)))
                            for field in ("name", "date", "hash", "author_name",
                                          "author_id", "tags")
                        },
                        "diff_fields_before_normalization": diff_fields,
                        "require_error": require_error,
                        "independent_normalized_equal": independent_equal,
                    })
                    if require_error:
                        raise AssertionError(
                            f"_require_content failed: {require_error}; diff fields: {diff_fields}")
                    if not independent_equal:
                        raise AssertionError(
                            "Independent normalized protobuf comparison failed; "
                            f"diff fields: {diff_fields}")
                    if live_saved.name != TEST_NAME:
                        raise AssertionError(f"Saved preset name differs: {live_saved.name!r}")
                    if any(port != 0 for port in saved_outputs):
                        raise AssertionError(f"Saved outputs enabled: {saved_outputs}")
                    if saved_midi:
                        raise AssertionError(f"Saved MIDI Out active: {saved_midi}")
                    return {
                        "starting_pointer": starting_pointer,
                        "save_result": save_result,
                        "working_equals_expected_after_save": working_equal_after_save,
                        "expected_pb_sha256": hash_bytes(expected_pb),
                        "recalled_pb_sha256": hash_bytes(
                            live_saved.SerializeToString(deterministic=True)),
                        "require_content_saved": True,
                        "independent_normalized_protobuf_equal": independent_equal,
                        "allowed_metadata_differences": metadata,
                        "recalled_pointer": recalled_pointer,
                        "recalled_name": live_saved.name,
                        "outputs": saved_outputs,
                        "midi_active": saved_midi,
                        "factory_detour_pointer": factory_pointer,
                        "factory_stored_equals_original": not original_differs_from_stored,
                        "original_differs_from_stored_factory": original_differs_from_stored,
                        "differing_fields_vs_stored_factory": differing_fields,
                    }

                def test_restore_snapshot_from_saved_pointer():
                    starting_recalled, starting_pointer = qc.transport.recall_verified(
                        USER_FOLDER, test_slot)
                    if starting_pointer.get("position") != test_slot or \
                            starting_recalled.name != TEST_NAME:
                        raise AssertionError("Snapshot restore test did not start from saved test state")
                    restore_result = qc.restore(str(snapshot_path))
                    verification = verify_original(qc, context)
                    if restore_result != {"restored": original.name,
                                          "scene": scene, "saved": False}:
                        raise AssertionError(f"Unexpected restore result: {restore_result}")
                    if not verification["ok"]:
                        raise AssertionError(f"Snapshot restore verification failed: {verification}")
                    return {
                        "starting_pointer": starting_pointer,
                        "restore_result": restore_result,
                        "verification": verification,
                    }

                def test_restore_snapshot_from_same_factory_pointer():
                    qc.scene_label(7, "SDK Snapshot Probe")
                    qc.set_scene(5)
                    before_pointer = qc.transport.require_setlist_position()
                    if before_pointer != pointer or qc.preset() == original:
                        raise AssertionError("Snapshot same-pointer test setup failed")
                    restore_result = qc.restore(str(snapshot_path))
                    verification = verify_original(qc, context)
                    live = qc.preset()
                    write_json(folder / "restore-snapshot-same-pointer.json", {
                        "before_pointer": before_pointer,
                        "restore_result": restore_result,
                        "verification": verification,
                        "live_metadata": verification.get("live_metadata"),
                        "diff_fields": verification.get("diff_fields"),
                    })
                    if restore_result != {"restored": original.name,
                                          "scene": scene, "saved": False}:
                        raise AssertionError(f"Unexpected restore result: {restore_result}")
                    if not verification["ok"]:
                        raise AssertionError(
                            f"Snapshot restore at same Factory pointer failed: {verification}")
                    return {
                        "before_pointer": before_pointer,
                        "restore_result": restore_result,
                        "verification": verification,
                    }

                def test_restore_working_explicit():
                    recalled, starting_pointer = qc.transport.recall_verified(
                        USER_FOLDER, test_slot)
                    qc.set_scene(3)
                    starting_scene = qc.scene()
                    if starting_pointer.get("folder_key") != USER_FOLDER or \
                            starting_pointer.get("position") != test_slot or starting_scene != 3:
                        raise AssertionError("Explicit restore_working test setup failed")
                    qc.restore_working(original, scene, position=pointer)
                    verification = verify_original(qc, context)
                    if not verification["ok"]:
                        raise AssertionError(f"Explicit restore_working failed: {verification}")
                    return {
                        "starting_pointer": starting_pointer,
                        "starting_scene": starting_scene,
                        "target_pointer": pointer,
                        "verification": verification,
                    }

                def test_restore_working_no_position():
                    qc.scene_label(7, "SDK NoPos Probe")
                    qc.set_scene(4)
                    if qc.scene() != 4 or qc.preset() == original:
                        raise AssertionError("No-position restore_working test setup failed")
                    before_pointer = qc.transport.require_setlist_position()
                    qc.restore_working(original, scene)
                    after_pointer = qc.transport.require_setlist_position()
                    verification = verify_original(qc, context)
                    write_json(folder / "restore-working-no-position.json", {
                        "before_pointer": before_pointer,
                        "after_pointer": after_pointer,
                        "verification": verification,
                        "live_metadata": verification.get("live_metadata"),
                        "diff_fields": verification.get("diff_fields"),
                    })
                    if not verification["ok"]:
                        raise AssertionError(f"restore_working without position failed: {verification}")
                    if after_pointer != before_pointer:
                        raise AssertionError("restore_working without position changed the pointer")
                    return {
                        "pointer_before_and_after": before_pointer,
                        "verification": verification,
                    }

                def test_restore_working_unsaved_factory_staging():
                    if qc.transport.require_setlist_position() != pointer or \
                            qc.preset() != original:
                        raise AssertionError(
                            "Unsaved Factory staging test did not start at the original slot")
                    qc.scene_label(7, "SDK Unsaved Factory")
                    unsaved = qc.preset()
                    unsaved = type(unsaved)()
                    unsaved.CopyFrom(qc.preset())
                    qc.scene_label(6, "SDK Current Factory")
                    if qc.preset() == unsaved or unsaved == original:
                        raise AssertionError("Unsaved Factory staging setup failed")
                    qc.restore_working(unsaved, scene)
                    staged = qc.preset()
                    staged_pointer = qc.transport.require_setlist_position()
                    staged_scene = qc.scene()
                    normalized = type(staged)()
                    normalized.CopyFrom(staged)
                    normalized.name = unsaved.name
                    diff_fields = [
                        field.name for field in staged.DESCRIPTOR.fields
                        if getattr(staged, field.name) != getattr(unsaved, field.name)
                    ]
                    write_json(folder / "restore-working-unsaved-factory.json", {
                        "source_name": unsaved.name,
                        "staged_name": staged.name,
                        "staged_scene": staged_scene,
                        "staged_pointer": staged_pointer,
                        "diff_fields_vs_source": diff_fields,
                    })
                    if staged.name != "":
                        raise AssertionError(
                            f"RecallPreset Factory staging unexpectedly kept name: {staged.name!r}")
                    if normalized != unsaved:
                        raise AssertionError(
                            f"RecallPreset Factory staging changed more than name: {diff_fields}")
                    if staged_scene != scene:
                        raise AssertionError(f"Unsaved Factory restore scene differs: {staged_scene}")
                    if staged_pointer != pointer:
                        raise AssertionError(
                            f"Unsaved Factory restore pointer changed: {staged_pointer}")
                    return {
                        "source_name": unsaved.name,
                        "staged_name": staged.name,
                        "staged_scene": staged_scene,
                        "staged_pointer": staged_pointer,
                        "diff_fields_vs_source": diff_fields,
                        "content_equal_after_name_normalization": normalized == unsaved,
                    }

                def test_split_equal_endpoints():
                    deleted = qc.transport.clear_grid()
                    route_results = [qc.route(row, input=0, output=0) for row in range(4)]
                    temp = qc.preset()
                    if any(model.hash for chain in temp.chains for model in chain.models):
                        raise AssertionError("Temporary grid was not empty before split test")
                    outputs_before = [chain.out_portid for chain in temp.chains]
                    if any(port != 0 for port in outputs_before):
                        raise AssertionError(f"Temporary split grid outputs enabled: {outputs_before}")
                    row2_before = temp.chains[2]
                    row2_before_models = [model.hash for model in row2_before.models]
                    row2_before_points = [(point.split, point.mix)
                                          for point in row2_before.split_control_points]
                    split_chain_plain = qc.split(2, 5, 5)
                    live = qc.preset()
                    row2 = live.chains[2]
                    points = [(point.split, point.mix) for point in row2.split_control_points]
                    outputs_after = [chain.out_portid for chain in live.chains]
                    active_points = [point for point in points if point != (-1, -1)]
                    write_json(folder / "split-probe.json", {
                        "returned_chain": split_chain_plain,
                        "row2_after": plain(row2),
                        "all_outputs": outputs_after,
                    })
                    if (5, 5) not in points or active_points != [(5, 5)]:
                        raise AssertionError(f"Split endpoints (5,5) not verified: {points}")
                    if any(port != 0 for port in outputs_after):
                        raise AssertionError(f"Split test enabled outputs: {outputs_after}")
                    if any(model.hash for model in row2.models):
                        raise AssertionError("Split test row2 unexpectedly gained a model")
                    if row2.out_portid != 0:
                        raise AssertionError(f"Unused row2 output changed: {row2.out_portid}")
                    return {
                        "cleared_blocks": deleted,
                        "route_results": route_results,
                        "row2_before_models": row2_before_models,
                        "row2_before_split_points": row2_before_points,
                        "row2_split_points": points,
                        "row2_active_split_points": active_points,
                        "row2_splitter_hashes": [model.hash for model in row2.splitter],
                        "row2_mixer_hashes": [model.hash for model in row2.mixer],
                        "row2_combined_splitter_hashes": [model.hash
                                                          for model in row2.combined_splitter],
                        "row2_models": [model.hash for model in row2.models],
                        "outputs_after": outputs_after,
                    }

                def test_exception_path():
                    qc.scene_label(7, "SDK Exception Probe")
                    qc.set_scene(2)
                    sentinel_caught = False
                    cleanup_errors = None
                    verification = None
                    try:
                        try:
                            raise RuntimeError("intentional sentinel exception")
                        finally:
                            cleanup_errors = cleanup_restore(qc, context)
                            verification = verify_original(qc, context)
                    except RuntimeError as error:
                        if str(error) != "intentional sentinel exception":
                            raise
                        sentinel_caught = True
                    if not sentinel_caught:
                        raise AssertionError("Intentional exception was not observed")
                    if not verification or not verification["ok"]:
                        raise AssertionError(f"Exception-path restoration failed: {verification}")
                    return {
                        "sentinel_raised": True,
                        "sentinel_caught": sentinel_caught,
                        "cleanup_errors": cleanup_errors,
                        "verification": verification,
                    }

                original_pointer = pointer
                record("build_disabled_outputs_save_recall_full_compare", test_build)
                record("direct_save_full_recalled_protobuf_compare", test_direct_save)
                record("restore_snapshot_from_saved_pointer",
                       test_restore_snapshot_from_saved_pointer)
                record("restore_snapshot_at_same_factory_pointer",
                       test_restore_snapshot_from_same_factory_pointer)
                record("restore_working_explicit_factory_pointer", test_restore_working_explicit)
                record("restore_working_without_position_preserves_pointer",
                       test_restore_working_no_position)
                record("restore_working_unsaved_factory_staging_name_only",
                       test_restore_working_unsaved_factory_staging)
                record("split_equal_endpoints_5_5_on_unused_row", test_split_equal_endpoints)
                record("exception_path_restores_original", test_exception_path)
            except Exception as error:
                fatal = {"type": type(error).__name__, "message": str(error),
                         "traceback": traceback.format_exc()}
                report["fatal_error"] = fatal
                flush()
            finally:
                if context is not None:
                    try:
                        cleanup_errors = cleanup_restore(qc, context)
                        verification = verify_original(qc, context)
                        dir_result = directory_check(qc, context)
                        report["restoration"] = {
                            "ok": verification.get("ok", False),
                            "cleanup_errors": cleanup_errors,
                            "verification": verification,
                        }
                        report["directory_check"] = dir_result
                        report["restored"] = bool(verification.get("ok", False))
                        report["completed"] = now()
                        flush()
                    except Exception as error:
                        report["restoration_internal_error"] = traceback.format_exc()
                        report["restored"] = False
                        flush()
    except Exception as error:
        report.setdefault("fatal_error", {
            "type": type(error).__name__, "message": str(error),
            "traceback": traceback.format_exc(),
        })
        flush()

    if context is not None and not report.get("restored", False):
        try:
            with connect_extended() as qc2:
                cleanup_errors = cleanup_restore(qc2, context)
                verification = verify_original(qc2, context)
                dir_result = directory_check(qc2, context)
                report["restoration_reconnect"] = {
                    "cleanup_errors": cleanup_errors,
                    "verification": verification,
                    "directory_check": dir_result,
                }
                report["restoration"] = {
                    "ok": verification.get("ok", False),
                    "cleanup_errors": cleanup_errors,
                    "verification": verification,
                    "via": "reconnect",
                }
                report["directory_check"] = dir_result
                report["restored"] = bool(verification.get("ok", False))
                report["completed"] = now()
                flush()
        except Exception as error:
            report["reconnect_restore_error"] = {
                "type": type(error).__name__, "message": str(error),
                "traceback": traceback.format_exc(),
            }
            flush()

    tests_passed = bool(report["tests"]) and all(item.get("passed") for item in report["tests"])
    dir_ok = (report.get("directory_check", {}).get("other_named_presets_unchanged") is True
              and report.get("directory_check", {}).get("test_slot_is_readonly") is False)
    report["checks"] = {
        "all_tests_passed": tests_passed,
        "restored_exact": report.get("restored") is True,
        "globals_unchanged": report.get("restoration", {}).get("verification", {})
        .get("checks", {}).get("globals_exact") is True,
        "other_named_presets_unchanged": dir_ok,
        "final_require_content": report.get("restoration", {}).get("verification", {})
        .get("checks", {}).get("_require_content") is True,
    }
    report["passed"] = all(report["checks"].values()) and fatal is None
    report["completed"] = now()
    flush()
    print("REPORT", report_path, flush=True)
    print(json.dumps({
        "passed": report["passed"],
        "restored": report["restored"],
        "checks": report["checks"],
        "tests": [{"name": item["name"], "passed": item["passed"],
                   **({"error": item.get("error")} if item.get("error") else {})}
                  for item in report["tests"]],
        "fatal_error": fatal,
    }, indent=2), flush=True)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
