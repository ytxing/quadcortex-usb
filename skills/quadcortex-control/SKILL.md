---
name: quadcortex-control
description: Operate, inspect, build, verify, and document Quad Cortex presets through the local Python USB SDK, and record the user's own dry DI takes for tone work. Use when a task involves direct Cortex control, CorOS preset editing, scene/routing/MIDI/I/O changes, recording own DI / 直通干声 / guided playing takes, or reconciling the local manual, official device list, on-device ModelRepo, and preset references.
---

# Quad Cortex control

Use this skill as an evidence-led operating guide for the `quadcortex-usb` project in the current workspace. The target workspace contains `qc_extended.py`, `qc_extended_build.py`, `qc_flow.py`, `qc_control.py`, `qc_catalog.py`, `run_qc_retry.ps1`, `data/`, `docs/`, and `tests/`.

## Version tracking and update review

The recorded device scope is CorOS **4.2.0**, protocol **4.2**. The local SDK is `quadcortex-usb` **0.1.0** with `pyquadcortex` **0.40.0** and `qc-mcp` **0.6.0**. The skill and reference inventory was checked on **2026-12-21**. Read [references/version-status.md](references/version-status.md) for component versions, source dates, reference coverage and verification limits.

Compare versions encountered during the task with that record. A newly observed CorOS, protocol, Cortex Control, SDK/dependency, manual, ModelRepo, official catalog or Factory Library revision triggers a reminder asking whether the user wants an overall review and update of this skill and its references. Changed reference files, API behavior or evidence can trigger the same reminder when a source has no version number. Explain the observed change and affected sources. A suitable reminder is “发现版本或资料更新，是否对整个 Quad Cortex skill、全部参考资料和验证记录做一次整体审视更新？” Ask once per newly observed change in the current conversation.

The review covers the skill entrypoint, every reference, corresponding `docs/` files, installed skill copies, SDK/API and parameter conversions, catalogs and preset examples, Scene/Stomp and routing behavior, recording/rendering guidance, the web interface and hardware evidence. Preserve source-specific evidence dates and unknowns. Update recorded compatibility after the corresponding review and verification. The reminder requests a review decision and leaves unaffected authorized work available.

Read only the reference needed for the current branch:

- Read `references/groundtruth.md` before making a claim about what the manual, official device list, live device, preset files, or hardware tests establish.
- Read `references/api-reference.md` before choosing a Python or CLI operation. Read `references/device-use-guide.md` when deciding how a guitar or bass device/category, Blend/Mix parameter, amp/cab/drive/EQ/effect should be used. Read `references/plugin-devices-reference.md` when selecting candidate devices/models, or when a task involves plugin devices, official plugin descriptions, or plugin licensing.
- Read `references/factory-reference.md` when designing from the device Factory Library. Read `references/bass-factory-reference.md` when the instrument or target is bass. Read `references/preset-reference.md` only when the task explicitly asks for user/imported preset precedent.
- Read `references/workflows.md` before a live edit, build, save, recall, restore, MIDI change, or I/O change.
- Read `references/tone-tuning-evidence.md` before tone design, preset tuning, audio rendering or tone comparison: evidence-first render selection, anchor cache and preset-to-preset loudness balance.
- Read `references/own-di-recording.md` when recording the user's own guitar DI / dry takes, guiding a take-by-take playing session with cue beeps, or comparing tone changes against `data/di-own`.

## Operating sequence

0. Before any tone design, preset tuning, audio rendering, or tone comparison, ask which guitar (and pickup position if relevant) the user is playing. Check the answer against `rig.json` and the DI index `data/di-own/analysis.json`. If the guitar is not on record there, say so plainly and ask whether to record DI calibration takes for it first (`references/own-di-recording.md`). Record newly confirmed guitars/pickup states in `rig.json`. Then follow `references/tone-tuning-evidence.md`: name the claim and acceptance condition first; freeze chain/EQ/comp/drive values before loudness calibration; choose clips by intended use and report fallbacks; establish the hottest headroom candidate before using dominance; reuse one render for LUFS, peak, clipping, centroid and band shares; treat source-parameter equality as a prediction until final confirmation; reuse cached anchors only when their provenance matches; balance preset-to-preset loudness on own-DI program loudness (arithmetic mean over at least two clips, anchor ≈ −26 LUFS; clean scenes ≈ −0.5 LU, edge ≈ mean, leads ≈ +0.5–0.7 LU, total scene spread ≤ ~1.5 LU) with the Row Lane Output VOLUME scene trim via public `qc.set_lane_volume_scenes`.
1. Identify the evidence branch: manual requirement, official product/model naming, live device capability, preset precedent, or measured hardware behavior. Do not use one source as a substitute for another.
2. Inspect before editing. Use `qc-control devices`, `qc-control status`, `qc-control params`, `qc-control io_settings`, `qc-control midi_settings`, or `qc-control list_directory` as appropriate. For Python use `with quadcortex.connect() as qc:`.
3. Snapshot the working preset before a live mutation. Confirm the active preset position and scene. For a multi-operation task, keep the original protobuf snapshot and original pointer until final verification.
4. Preflight all model names, parameter names, ranges, scene arrays, route IDs, asset keys, destination slots, and overwrite intent before clearing or writing the grid. Build the device candidate list from the live ModelRepo, including the user's installed plugin models (`is_factory: false` models carrying `plugin_id`/`sku`, plus plugin libraries under `/opt/neuraldsp/Plugins/...`) alongside Factory models; do not limit candidates to built-in Factory devices.
5. Perform the smallest requested mutation. Working-preset edits remain unsaved until `save()` or `build()`; MIDI and I/O settings can be global and immediate.
6. Read back the exact state. A device acknowledgement alone is insufficient: compare the requested parameter, scene, route, bypass, metadata, directory entry, or complete preset content.
7. For `build()`, require live-grid verification, explicit default scene A, verified save, verified recall, and complete saved-preset comparison. A save timestamp that differs from the final directory timestamp is not by itself failure; accept it only after name/key and full recalled protobuf content match. A Factory-pointer working preset saved into a user slot may contain only the recorded CorOS rewrite of `author_name`, `author_id` and cleared `tags`; every other field must still match exactly.
8. Restore the original working preset and scene after a probe or test unless the user explicitly asked to keep the edit. At a Factory pointer, recall and require exact complete content before accepting; conflicting unsaved Factory content is staged with `RecallPreset`, which drops only the preset name. If a restore acknowledgement times out, re-read and compare the complete preset before retrying; never blindly resend a destructive restore.
9. Report evidence, not intent: commands run, device firmware/protocol, changed files, tests, hardware results, restoration result, and remaining limits.

For recipe-driven building, own-DI render measurement, tuning, Lane Output balance and readback verification use the generic `qc_flow.py` tool (`build` / `render` / `tune` / `balance` / `verify`) wrapped by `run_qc_retry.ps1` when the device may be busy; see `references/workflows.md` for commands, lean iteration rules (batch renders, calibrate only changed scenes, reuse anchors, no redundant verify passes) and observed pitfalls (asset-preflight preset read retry, post-merge column 7, recall-confirmation retry).

## Hard boundaries

- Coordinates, scene indexes, and preset positions in this SDK are zero-based. The CLI and Python API use the same convention.
- An ambiguous model name is an error. Resolve a numeric model ID from the live ModelRepo or `DeviceCatalog.search()`.
- Use `{"raw": 0..1}` for a wire-normalized value, `{"text": ...}` for an exact string, and `{"int": ...}` for an integer. Display-unit conversion depends on the model catalog and may not represent an audio taper.
- Use exact on-device Capture/IR directory keys. Never invent an asset key or infer a microphone name from a marketing name.
- Tuner writes can leave an invisible engaged tuner state. Read with `tuner()`; use MIDI CC45 for visible open/close. Only call `configure_tuner(..., allow_hidden_engaged_state=True)` when a person can close the tuner on the device.
- Do not claim audio quality from parameter or protobuf readback. Audio rendering and listening are separate tests.
- Do not claim a feature is supported because a protobuf message exists. Cite a live readback, installed backend implementation, manual statement, or measured record.
- Never send raw `CloudProduct`, `ProcessDownloadsQueue`, `CloudLogin` or other unverified protobuf/RemoteControl messages to trigger a device-side cloud download. This is prohibited: raw `CloudProduct`/`ProcessDownloadsQueue` traffic caused the connected QC to drop offline on 2026-12-21. Cloud use is limited to read-only HTTPS search/product details and, when explicitly requested, the account download queue; the user completes the device-side download via Cortex Cloud/Cortex Control or on the QC.

## Completion criterion

A live control task is complete only when the requested state is read back, any requested save is recalled and compared, the final device position/scene is known, and the report states which evidence source supports each conclusion. A reference-only task is complete when every recommendation points to a concrete preset/manual/device-list/ModelRepo source and labels inference separately from fact.





## Cloud fallback when local candidates are insufficient

Search order for tone/device selection: live ModelRepo (Factory + installed plugin models), on-device Captures via `qc.list_directory(refresh=True)`, and on-device plugin preset libraries. If none of those has a suitable device, capture, or plugin, search Cortex Cloud read-only with `qc-mcp cloud search --json --category captures --query "<gear>" --page 0` (or `CloudClient.search(category="captures", query=...)`; use `presets` for presets; add `--username <author>` to filter by author). Read product details before recommending.

Report candidates to the user with name, author, version/instrument/device/gain, download count, and a direct clickable product link:

- Capture: `https://cloud.neuraldsp.com/cloud/neural-capture/view/<productId>`
- Preset: `https://cloud.neuraldsp.com/cloud/preset/view/<productId>`

Tell the user to open the link, sign in to Cortex Cloud, click Download, and then finish the download on the Quad Cortex or in Quad Cortex Control (use `https://cloud.neuraldsp.com/cloud/profile/downloaded-captures` or `https://cloud.neuraldsp.com/cloud/profile/downloaded-presets` to see download history). Web Download only marks the item in the account's download queue (`marked_as_download`); it does not put the item on the device by itself. Do not claim it is usable until the user finishes the device-side download and a live directory readback shows the entry.

What the agent can and cannot refresh:

- Can do: refresh the on-device directory readback with `qc.list_directory(refresh=True)` / `qc-control list_directory --args '{"refresh":true}'` / `qc-mcp search_directory(..., refresh=True)`, verify the new entry, then place a capture (`qc.add_asset`/`add_capture`) or recall a downloaded preset by `downloads_cloud_id`.
- Cannot do through any supported SDK/CLI/qc-mcp operation: trigger the QC-side cloud download or operate the QC Downloads screen. Do not fall back to raw protocol messages. After the user downloads it on the device, refresh the directory to verify.

## Maintenance and build inheritance

Maintain the API map, bass Factory reference and device use guide in `references/`. The corresponding files in `docs/` link here. Offline tests validate CLI examples directly from `references/api-reference.md`. Keep the shorter `docs/factory-preset-reference.md` summary consistent with `references/factory-reference.md`.

Factory structure notes currently lack raw exports and require fresh verification. Snapshot before recall and use restore(snapshot_path) afterward.

build inherits undeclared preset metadata including tempo, volume/pan and preset MIDI Out. Inspect these before construction. Full recall comparison verifies complete constructed state, except that a Factory-pointer save into a user slot may record the narrow CorOS `author_name`/`author_id`/`tags` rewrite while comparing every other field strictly. restore_working is Python-only. restore(path) restores original pointer, unsaved content and scene through Python or CLI. Recall-based restoration at a Factory pointer requires exact content; `RecallPreset` staging of differing unsaved Factory content cannot preserve the preset name.

references/own-di-recording.md is mirrored in the repo skill folder and `~/.agents/skills/quadcortex-control/`; docs/di-recording-plan.md is the repo-facing recording plan. Update mirrors together and keep the technique table consistent with `TECHNIQUES` in `qc_record_di.py`.

references/tone-tuning-evidence.md is the canonical tone-measurement reference; `docs/qc-tone-tuning-flow.md` links to it (following the docs pointer convention). Keep repo `skills/quadcortex-control/`, `~/.agents/skills/quadcortex-control/` and `~/.codex/skills/quadcortex-control/` copies synchronized.


## Virtual Device Presets and performance controls

Read `references/virtual-device-presets.md` when selecting reusable module settings. During tone design, inspect the compatible module's live Factory Virtual Device Presets as candidate starting settings, then tune for the instrument and signal chain. Plugin models currently expose only a single `Neural DSP® Default` entry — query one representative model before iterating all models. On-device plugin preset libraries (`/opt/neuraldsp/Plugins/...`, read-only directory keys) often contain the artist's own presets and are a strong precedent source; see `references/tone-tuning-evidence.md` for their row layout and Lane Output trims.

Every playable tone must have usable Scene and Stomp configurations. Verify switch assignments, readable names, latching/momentary behavior, and useful parameter values when a previously bypassed effect is enabled. Measure toggle loudness/timbre only for switches that can materially change it (drives, filter, high-mix wet effects) against a baseline from the same scene/conditions, not every scene × switch pair; a scene-A delta does not apply to scenes with different block values, nonlinear state, routing or controllers. Keep amp/cab routing coherent in both modes. Verify mode readback and all eight scenes, then save, recall and compare the complete preset. Report physical footswitch and listening checks separately when unavailable.

## Current evidence summary

The recorded CorOS 4.2.0 / protocol 4.2 unit passed the complete 16-case hardware acceptance run and the corrected 9-case regression run. The regression covers full preset save/recall comparison, Factory-pointer snapshot restoration, the explicit Factory restore path, the narrow Factory-to-user metadata rewrite, and the unsaved Factory staging name limitation. Each run restored the original preset, pointer, scene and global state. This supports the tested SDK and CLI operations on that unit and firmware. Host power commands were also verified on that unit on 2026-12-20: `qc.power("reboot")` dropped USB and the unit re-enumerated after about 87 s with the same preset, pointer, scene and `power_option=WAKE_UP`; `qc.power("shutdown")` dropped USB and the unit stayed off (not re-enumerated within 32 s); `qc.power("standby")` kept USB alive, answered reads with `power_option=STANDBY`, and a host `qc.power("wake_up")` write woke it within 0.5 s with the same preset, pointer, scene and `power_option=WAKE_UP`. `power` is local-only and excluded from the Web `/api/sdk` allowlist; after `shutdown` the unit needs its physical power button.

The web console has offline backend, browser and production-build coverage. Hardware checks established device enumeration, readback and SDK changes reflected in the Web session. Web writes have not received a separate end-to-end hardware acceptance run. Do not claim browser writes as hardware verified.

The own-DI collection contains 32 mono 48 kHz / 24-bit takes with no clipped samples. Current render evidence covers the four-scene di-render-4gain recipe across BlackCat neck, bridge, harmonics and maximum open-strum material. The bridge medium-dynamics run measures A/B/C/D RMS of -33.25/-31.55/-30.49/-28.04 dBFS and shows pickup and playing dynamics change the level order. Use the measurements to guide comparisons, not as a universal loudness target.

Preset loudness evidence (2026-12-20, own BlackCat DI, USB 5/6 loopback): RHCP John Universal (slot 64) anchors program loudness at about −26 LUFS (bridge `dyn_medium` 5 s: scene A −26.54, E −26.00; neck `dyn_medium` E −25.77). John Mayer Universal (slot 65 / 9B, rev 3) targets the same standard — three-clip-mean targets clean A/B/C/H −26.5, edge D −26.0, leads E/F/G −25.3 LUFS (target mean −26.0, spread 1.2 LU). Rev 3 now has a complete 8-scene × 3-clip measured matrix (`data/renders-mayer/rev3-full-matrix/summary.json`: 8 neck `dyn_medium` rows reused from `rev3-final` + 16 new bridge `dyn_medium` and neck `lead_bend_vibrato` renders, 5 s): 3-clip means A −26.60, B −26.52, C −26.58, D −25.48, E −25.34, F −25.33, G −25.26, H −26.41 LUFS; preset mean −25.94 LUFS, scene spread 1.34 LU, 0 clipped samples, max peak −14.06 dBFS across the 24 renders. Seven scenes are within 0.10 LU of target; D measured 0.52 LU above its documented −26.0 target (rev 4-untrimmed + trim linear expectation −25.69). Scene A on bridge open-strum max measured peak −13.41 dBFS / 0 clipped; other rev 3 scenes were not rendered on the max-strum clip. Scene-A toggle deltas were measured on the rev 2 saved preset (not re-measured in rev 3 or other scenes). `references/tone-tuning-evidence.md` records the anchors, the render-selection rules and the measured scene-A toggle deltas.

The Virtual Device Preset probe verified two Factory loads, VCA Comp Funk Comp and Brit Plexi Clean, with restoration. Other models, user module-preset save/default/delete, global settings presets and sonic results remain unverified.

Known boundaries remain power-cycle persistence, firmware updates, QC-side Cortex Cloud download/sync (read-only Cloud search and product details work through `qc-mcp 0.6.0`; the user completes the device-side download; raw `CloudProduct`/`ProcessDownloadsQueue`/`CloudLogin` messages are prohibited), full-device backup restore, Capture training, physical pedal calibration, Tuner writes, global I/O writes, external MIDI reception and audio listening evaluation.
