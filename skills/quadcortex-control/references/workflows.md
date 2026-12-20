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


## Shared Web device session

Start the local backend with `python -m web.backend.server --port 8765` and connect its real-device session. `connect_extended()` and the public `quadcortex.connect()` entry point reuse that connected session through `qc_web_client`. The backend owns USB across client exits and browser-tab closure. Use the explicit Disconnect action to release USB. `connect_extended(direct=True)` is reserved for backend ownership or deliberate direct operation. If no connected real-device backend exists, the default entry point uses direct USB.

The Web interface polls current state approximately one second after each completed refresh. Visible module and parameter changes trigger a 1.4-second glow. Refresh an already-open page once after deploying new frontend assets. Hardware testing verified SDK parameter changes advancing the Web module revision. Visual animation and physical footswitch behavior still require separate checks.

Legacy `qc_device.connection()` callers, including the older rendering workflow, retain their direct USB implementation and do not share this session. They can encounter the existing device lock while the Web backend is connected.
