---
name: quadcortex-control
description: Operate, inspect, build, verify, and document Quad Cortex presets through the local Python USB SDK. Use when a task involves direct Cortex control, CorOS preset editing, scene/routing/MIDI/I/O changes, or reconciling the local manual, official device list, on-device ModelRepo, and preset references.
---

# Quad Cortex control

Use this skill as an evidence-led operating guide for the `quadcortex-usb` project in the current workspace. The target workspace contains `qc_extended.py`, `qc_extended_build.py`, `qc_control.py`, `qc_catalog.py`, `data/`, `docs/`, and `tests/`.

Read only the reference needed for the current branch:

- Read `references/groundtruth.md` before making a claim about what the manual, official device list, live device, preset files, or hardware tests establish.
- Read `references/api-reference.md` before choosing a Python or CLI operation. Read `references/device-use-guide.md` when deciding how a guitar or bass device/category, Blend/Mix parameter, amp/cab/drive/EQ/effect should be used.
- Read `references/factory-reference.md` when designing from the device Factory Library. Read `references/bass-factory-reference.md` when the instrument or target is bass. Read `references/preset-reference.md` only when the task explicitly asks for user/imported preset precedent.
- Read `references/workflows.md` before a live edit, build, save, recall, restore, MIDI change, or I/O change.

## Operating sequence

1. Identify the evidence branch: manual requirement, official product/model naming, live device capability, preset precedent, or measured hardware behavior. Do not use one source as a substitute for another.
2. Inspect before editing. Use `qc-control devices`, `qc-control status`, `qc-control params`, `qc-control io_settings`, `qc-control midi_settings`, or `qc-control list_directory` as appropriate. For Python use `with quadcortex.connect() as qc:`.
3. Snapshot the working preset before a live mutation. Confirm the active preset position and scene. For a multi-operation task, keep the original protobuf snapshot and original pointer until final verification.
4. Preflight all model names, parameter names, ranges, scene arrays, route IDs, asset keys, destination slots, and overwrite intent before clearing or writing the grid.
5. Perform the smallest requested mutation. Working-preset edits remain unsaved until `save()` or `build()`; MIDI and I/O settings can be global and immediate.
6. Read back the exact state. A device acknowledgement alone is insufficient: compare the requested parameter, scene, route, bypass, metadata, directory entry, or complete preset content.
7. For `build()`, require live-grid verification, explicit default scene A, verified save, verified recall, and complete saved-preset comparison. A save timestamp that differs from the final directory timestamp is not by itself failure; accept it only after name/key and full recalled protobuf content match. A Factory-pointer working preset saved into a user slot may contain only the recorded CorOS rewrite of `author_name`, `author_id` and cleared `tags`; every other field must still match exactly.
8. Restore the original working preset and scene after a probe or test unless the user explicitly asked to keep the edit. At a Factory pointer, recall and require exact complete content before accepting; conflicting unsaved Factory content is staged with `RecallPreset`, which drops only the preset name. If a restore acknowledgement times out, re-read and compare the complete preset before retrying; never blindly resend a destructive restore.
9. Report evidence, not intent: commands run, device firmware/protocol, changed files, tests, hardware results, restoration result, and remaining limits.

## Hard boundaries

- Coordinates, scene indexes, and preset positions in this SDK are zero-based. The CLI and Python API use the same convention.
- An ambiguous model name is an error. Resolve a numeric model ID from the live ModelRepo or `DeviceCatalog.search()`.
- Use `{"raw": 0..1}` for a wire-normalized value, `{"text": ...}` for an exact string, and `{"int": ...}` for an integer. Display-unit conversion depends on the model catalog and may not represent an audio taper.
- Use exact on-device Capture/IR directory keys. Never invent an asset key or infer a microphone name from a marketing name.
- Tuner writes can leave an invisible engaged tuner state. Read with `tuner()`; use MIDI CC45 for visible open/close. Only call `configure_tuner(..., allow_hidden_engaged_state=True)` when a person can close the tuner on the device.
- Do not claim audio quality from parameter or protobuf readback. Audio rendering and listening are separate tests.
- Do not claim a feature is supported because a protobuf message exists. Cite a live readback, installed backend implementation, manual statement, or measured record.

## Completion criterion

A live control task is complete only when the requested state is read back, any requested save is recalled and compared, the final device position/scene is known, and the report states which evidence source supports each conclusion. A reference-only task is complete when every recommendation points to a concrete preset/manual/device-list/ModelRepo source and labels inference separately from fact.





## Maintenance and build inheritance

Skill references are maintained sources. docs/bass-factory-reference.md and docs/device-use-guide.md are synchronized mirrors. docs/factory-preset-reference.md summarizes references/factory-reference.md. Update corresponding copies together.

Factory structure notes currently lack raw exports and require fresh verification. Snapshot before recall and use restore(snapshot_path) afterward.

build inherits undeclared preset metadata including tempo, volume/pan and preset MIDI Out. Inspect these before construction. Full recall comparison verifies complete constructed state, except that a Factory-pointer save into a user slot may record the narrow CorOS `author_name`/`author_id`/`tags` rewrite while comparing every other field strictly. restore_working is Python-only. restore(path) restores original pointer, unsaved content and scene through Python or CLI. Recall-based restoration at a Factory pointer requires exact content; `RecallPreset` staging of differing unsaved Factory content cannot preserve the preset name.

docs/api-reference.md is a synchronized mirror of references/api-reference.md and supplies portable offline example validation. Update both copies together.
