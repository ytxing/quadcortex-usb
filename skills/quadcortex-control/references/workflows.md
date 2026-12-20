Evidence status: raw Factory preset exports and the matching structural investigation report are unavailable locally. Directory cache confirms selected names and indices. Structural descriptions below are historical notes requiring fresh per-slot verification.

# Recommended factory preset practice

> Version scope and source status were recorded on 2026-12-20 in [the skill-wide version inventory](version-status.md). Apply its update reminder when a relevant version or source changes.

These are operating recommendations inferred from the connected Factory Library on CorOS 4.2.0. They are useful starting rules, not manufacturer requirements.

## Topology

- Keep row 0 as the main instrument path when the design is a conventional guitar preset.
- Use row 2 for a Multiple output, a parallel amp path, or a dedicated ambience/time-effects path when independent wet/dry control helps.
- Use internal row outputs only when the downstream row is intentionally part of the design. Verify the numeric route IDs from the live ModelRepo/backend before writing them.
- For dual amps and cabs, borrow the structure from `Dual Amps And Cabs`: independent amp/cab paths, explicit split/merge geometry, and scene labels that describe full/half-stack or path selection.
- Keep one final row responsible for the monitor output. Do not leave multiple rows accidentally reaching Multiple.

## Block order

- Put instrument correction or octave/wah before gain when the Factory preset demonstrates that role.
- Put compression/boost/overdrive before the main amp and cab.
- Put modulation, delay, reverb and ambience after the amp/cab or on a dedicated wet row when the scenes need independent control.
- Use EQ/cut blocks where the Factory preset uses them to shape a wet path or tame the final cab; do not copy the values without a target-guitar measurement.
- Use native bypass for discrete state changes. Use scene-mode parameters for continuous changes such as level, mix, gain or delay time.

## Scenes

- Give all eight scenes meaningful labels, even if some start as duplicates. Factory labels describe the musical delta: `Crunch +Dly`, `Solo Boost`, `Clean +808`, `Fullstack`, `Halfstack`.
- Treat the default scene as a recall decision. Inspect the Factory value and choose the new preset's default deliberately; the project builder defaults new recipes to A for deterministic behavior.
- Use a scene parameter when the sound changes continuously across scenes. Use bypass when the block is conceptually on/off.
- When a scene changes topology or path selection, verify routes and split state as well as block bypass.

## Assets and parameters

- Resolve model hashes through the live ModelRepo. Factory names and official device-list names are not numeric IDs.
- A Capture model ID proves only that the block type exists; read the live directory for the Capture key and exact name before loading it.
- Read cabinet runtime parameters from the current preset. Factory cabs commonly expose 22 runtime parameters even when the inherited catalog has fewer named entries.
- Treat Factory raw values as starting points. Recompute display/raw values for the target model, guitar, output, and monitoring chain.

## Verification

- Recall the Factory preset read-only and record its full structure before borrowing anything.
- Build the new recipe in a separate destination slot after checking that the slot is empty or explicit overwrite was requested.
- Verify live state, save once, recall once, and compare the complete saved preset. A Factory-pointer save into a user slot records only the allowed CorOS `author_name`/`author_id`/`tags` rewrite and checks every other field.
- Restore the original working preset and pointer after inspection. At a Factory pointer, recall the stored preset and require exact full content; differing unsaved Factory content is staged via `RecallPreset`, whose only name-loss limitation must be reported. A Factory precedent is useful only if the inspection leaves the user's state unchanged.
## DSP and row policy

Use the available rows and DSP when they improve the sound. Do not simplify a Factory-inspired bass architecture merely because it is large. Before saving, inspect `telemetry("CPULoad")` and `read("CompilerInhibitedModules")`; also check live readback and audio clipping if audio is being tested. Simplify only when the device shows an actual compiler/DSP inhibition, CPU/overload problem, clipping, or unstable readback. “Could use less DSP” is not a failure condition.


Recall changes active working state and can discard unsaved edits. Snapshot first. After inspection use qc.restore(snapshot_path), then compare the original pointer, scene and full unsaved working content. Retain raw recalled protobufs before promoting historical topology, scene or default-scene observations to verified evidence.


## Tone measurement, render selection and loudness policy

Read `references/tone-tuning-evidence.md` before tuning a tone or rendering audio. Name the claim and acceptance condition first; freeze chain, EQ, compression and drive values before any loudness calibration; choose clips by actual instrument/use and report fallbacks; establish the hottest headroom candidate before applying dominance; reuse one render for LUFS, peak, clipping, centroid and band shares; treat source-preset equality as a prediction until final confirmation; cache anchors only when preset, clip content, duration, sample rate, endpoint/path, firmware and measurement implementation match; re-render only changed scenes or unresolved candidates. Own-DI program loudness is the arithmetic mean of integrated LUFS across reported scene × clip samples and needs at least two clips for a preset-level claim (RHCP John Universal ≈ −26 LUFS on BlackCat DI), with deliberate small scene weights inside a preset (clean −0.5 LU, edge ≈ mean, leads +0.5–0.7 LU, total spread ≤ ~1.5 LU; guideline, not universal target). Put scene trims on the Row Lane Output `VOLUME` (scene-mode, nominally dB-linear; LUFS delta is approximate under gating) via public `qc.set_lane_volume_scenes(...)`, not Compressor OUTPUT. On-device plugin preset libraries (`/opt/neuraldsp/Plugins/...`) are read-only precedent for plugin-owned tones and carry their own row-2 output trims.

## Shared Web device session

Start the local backend with `python -m web.backend.server --port 8765` and connect its real-device session. `connect_extended()` and the public `quadcortex.connect()` entry point reuse that connected session through `qc_web_client`. The backend owns USB across client exits and browser-tab closure. Use the explicit Disconnect action to release USB. `connect_extended(direct=True)` is reserved for backend ownership or deliberate direct operation. If no connected real-device backend exists, the default entry point uses direct USB.

Shared-session SDK calls run inside the backend process against the `/api/sdk` allowlist. Public `ExtendedQuadCortex` methods such as `preset()`, `build()`, `restore_working()`, `save()`, `read_save_folder()`, `list_directory()`, and `set_lane_volume_scenes()` work through it; `transport.recall_verified`, `transport.require_setlist_position`, `transport.read_state` and the other allowlisted transport helpers are also explicitly reachable, but there is no public `qc.recall_verified()` proxy on `ExtendedQuadCortex`. Raw pyquadcortex device methods such as `read_preset` and private transport methods such as `transport._read_save_folder` are not exposed; an unknown remote transport attribute raises a clear `AttributeError`. Scripts that call those raw or private methods, or open the device through `qc_device.connection()` like `qc_render.py`, must disconnect Grid Control first and run direct. `set_lane_volume_scenes` is a mutation: the Web backend validates the session, holds its device lock, snapshots before the write and marks the session dirty. Offline tests cover the allowlist and directory guard; the shared-session paths added after the recorded web hardware checks have not had a separate end-to-end hardware acceptance run.

`list_directory(refresh=True)` compares folder/file identities against the cached snapshot (not just entry counts), recovers from a malformed cache by refetching, rejects a malformed device result without overwriting the cache, and confirms missing cached entries with one wider quiet window: a stable smaller/different listing is accepted as a legitimate deletion/replacement, while a richer retry replaces a truncated one. Do not treat a cached directory as proof that a save slot is empty: slot checks and saves use the live verified slot table (`read_save_folder`).

Observed 2026-12-20: after a `list_directory(refresh=True)` call through the backend returned a truncated listing, the backend session remained in `state: connecting` (device null) and blocked both SDK calls and direct USB with the device lock. `POST /api/disconnect` released it; direct USB work then proceeded, and `POST /api/connect {"mode":"device"}` restored the backend session afterwards. Check `/api/session` before long direct runs.

The Web interface polls current state approximately one second after each completed refresh. Visible module and parameter changes trigger a 1.4-second glow. Refresh an already-open page once after deploying new frontend assets. Hardware testing verified SDK parameter changes advancing the Web module revision. Visual animation and physical footswitch behavior still require separate checks.

Legacy `qc_device.connection()` callers, including the older rendering workflow, retain their direct USB implementation and do not share this session. They can encounter the existing device lock while the Web backend is connected.
