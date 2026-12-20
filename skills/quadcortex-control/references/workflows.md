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

## Generic preset workflow tool (`qc_flow.py`) and lean iteration

Checked 2026-12-21 on CorOS 4.2.0 / slot 66 (9C). `qc_flow.py` at the workspace root replaces one-off per-preset scripts; it is recipe- and slot-driven (nothing about a specific preset or slot is hard-coded). Mirrored copies live in `scripts/qc_flow.py` and `scripts/run_qc_retry.ps1` in this skill.

| Subcommand | What it does | Restore / verification |
|---|---|---|
| `build --recipe FILE --position N [--folder F] [--out-dir D] [--force]` | `qc.build()` (live grid, scene params, labels, save, recall, full compare), then `post_build_block_params` (capture/asset block params such as capture `VOLUME`), Stomp assignments/labels (a footswitch may own several blocks via `"blocks"`), scene-mode `lane_output.values_db`, a second save/recall/full compare, short `CPULoad` (0.5 s) + `CompilerInhibitedModules`, live slot table readback. Refuses a slot occupied by another preset name unless `--force`. | Snapshots working preset to `<out-dir>/before-build-snapshot.json`; writes `<out-dir>/build-report.json`. |
| `render --position N --scenes all\|0,1,7\|A,C\|labels --clips ... --seconds S --out-dir D [--stage S] [--tag T]` | Recalls the saved slot first (never renders a stale/staged working clone), stages the USB 5/6 loopback clone, renders one or more clips/scenes, writes LUFS/peak/clipping/centroid/band shares and `summary.json`. | Always recalls saved slot + `require_content` compare in `finally`; retries a missed recall confirmation. |
| `tune --position N --plan plan.json` | Per-step working-memory edits (`sets: [[row,col,param,value],...]`) and scene bypass flips (`flip: [[row,col],...]`), staged render, restores saved slot. | Same restore/compare pattern as `render`. |
| `balance --recipe FILE --summary summary.json [--targets=-26.5,...] [--apply]` | Offline: computes `target − measured` from `scene_aggregate` 3-clip means and current `lane_output.values_db`; only scenes present in the summary change. Without `--targets` uses `recipe.lane_output.targets_mean_lufs`. Negative targets need the equals form. | `--apply` rewrites `lane_output.values_db` and its note; does not bump revision. |
| `verify --recipe FILE --position N [--out FILE]` | Read-only readback: `inspect`, lane trims, Stomp assignments/labels, slot table around the destination, final pointer/scene; optional `readback_checks` dumps scene-mode parameters. | Exits non-zero when checks fail. |

```powershell
python qc_flow.py build  --recipe tones/jonny-universal.json --position 66 --out-dir data/builds/jonny
python qc_flow.py render --position 66 --scenes 6 --clips BlackCat_bridge_dyn_medium.wav --seconds 5 --out-dir data/renders-jonny --stage cal
python qc_flow.py balance --recipe tones/jonny-universal.json --summary data/renders-jonny/cal/summary.json --apply
python qc_flow.py verify --recipe tones/jonny-universal.json --position 66
powershell -File run_qc_retry.ps1 -Log data\builds\run.log -Script qc_flow.py -ScriptArgs "verify --recipe tones/jonny-universal.json --position 66"
```

`run_qc_retry.ps1` (workspace root) wraps any command and retries every 3 s (default 60 attempts) on: another local tool session holding the device lock, missing WASAPI 5+6 endpoints, device not found, CorOS negotiation failure, a missed recall confirmation, an incomplete 4x8 preset read, or a missing model catalog.

Lean iteration rules (frozen design):
- Build once with provisional trims, render only the changed scenes, `balance --apply`, rebuild, then spot-check only the changed scenes (1 clip for an estimate, 3 clips for delivery). Do not rerun a full 8×3 matrix when only Lane Output trims changed; reuse earlier 3-clip means for untouched scenes as the anchor record. Full 24-render matrix only when structure/EQ/drive changes or at delivery.
- Headroom: render `BlackCat_bridge_open_strum_max.wav` only on the highest-risk scenes (heavy/Whammy), not all 8.
- Stomp and Whammy pitch tests are reusable evidence: do not repeat unchanged toggles or the 220 Hz Wham sine check; test only a new/changed switch use.
- No separate verify/digest pass after a `build` report unless a new readback is needed; `build` already records save/recall/compare, Stomp labels, lane values, slots and compiler state.
- A single `render` clip costs ~7 s audio wait (0.2 s scene settle + clip + 0.35 s tail + 0.6 s post guard) plus ~5–8 s session/restore/compare; batching scenes+clips in one `render` call avoids paying connect/recall/compare (and the ~1.7 s asset directory preflight in `build`) per clip.

Observed operational pitfalls (2026-12-21):
- After `list_directory()` (including the capture asset preflight inside `qc.build()`), the next `get_current_preset()` can return an incomplete preset once and raise "Device did not return a complete 4x8 preset". `qc_flow.py build` wraps `qc.preset` with a short retry (`robust_preset`); raw `qc.build()` with asset blocks can fail spuriously at that read.
- Split/merge geometry: with `splits: [{"row": 2, "start": 0, "end": 6}]` the merge column 6 behaves as the mixer column — a delay block placed at row 2 col 6 stayed in the AC30 branch and was muted by the branch Volume on the heavy branch (render identical to dry heavy). Post-merge blocks must sit at col 7 (or move the merge earlier). Row 3 blocks at cols 0–5 belong to the second branch; col 7 is shared after merge.
- A missed recall confirmation ("device did not confirm recall") can occur once after a long staged render; retry once before assuming failure (`recall_saved`).
- `CPULoad` telemetry frequently returns no samples; keep the window short (0.5 s) and rely on `CompilerInhibitedModules` readback.
- `qc.build()` plus post-build edits (capture params, Stomps, Lane Output) currently needs two save/recall/compare cycles; a single-save custom build is possible future work (not implemented in `qc_flow.py`).

Evidence status: `verify` and `render` were smoke-tested through `qc_flow.py` on slot 66 on 2026-12-21 (verify ok; 3 s render restored saved slot equal, scene A); `balance` was tested offline against a real summary; `build` and `tune` reuse SDK calls already exercised by the validated `jonny_build.py` / `jonny_tune.py` scripts but were not separately re-run through `qc_flow.py` on hardware yet.

## Shared Web device session

Start the local backend with `python -m web.backend.server --port 8765` and connect its real-device session. `connect_extended()` and the public `quadcortex.connect()` entry point reuse that connected session through `qc_web_client`. The backend owns USB across client exits and browser-tab closure. Use the explicit Disconnect action to release USB. `connect_extended(direct=True)` is reserved for backend ownership or deliberate direct operation. If no connected real-device backend exists, the default entry point uses direct USB.

Shared-session SDK calls run inside the backend process against the `/api/sdk` allowlist. Public `ExtendedQuadCortex` methods such as `preset()`, `build()`, `restore_working()`, `save()`, `read_save_folder()`, `list_directory()`, and `set_lane_volume_scenes()` work through it; `transport.recall_verified`, `transport.require_setlist_position`, `transport.read_state` and the other allowlisted transport helpers are also explicitly reachable, but there is no public `qc.recall_verified()` proxy on `ExtendedQuadCortex`. Raw pyquadcortex device methods such as `read_preset` and private transport methods such as `transport._read_save_folder` are not exposed; an unknown remote transport attribute raises a clear `AttributeError`. Scripts that call those raw or private methods, or open the device through `qc_device.connection()` like `qc_render.py`, must disconnect Grid Control first and run direct. `set_lane_volume_scenes` is a mutation: the Web backend validates the session, holds its device lock, snapshots before the write and marks the session dirty. Offline tests cover the allowlist and directory guard; the shared-session paths added after the recorded web hardware checks have not had a separate end-to-end hardware acceptance run.

`list_directory(refresh=True)` compares folder/file identities against the cached snapshot (not just entry counts), recovers from a malformed cache by refetching, rejects a malformed device result without overwriting the cache, and confirms missing cached entries with one wider quiet window: a stable smaller/different listing is accepted as a legitimate deletion/replacement, while a richer retry replaces a truncated one. Do not treat a cached directory as proof that a save slot is empty: slot checks and saves use the live verified slot table (`read_save_folder`).

Observed 2026-12-20: after a `list_directory(refresh=True)` call through the backend returned a truncated listing, the backend session remained in `state: connecting` (device null) and blocked both SDK calls and direct USB with the device lock. `POST /api/disconnect` released it; direct USB work then proceeded, and `POST /api/connect {"mode":"device"}` restored the backend session afterwards. Check `/api/session` before long direct runs.

The Web interface polls current state approximately one second after each completed refresh. Visible module and parameter changes trigger a 1.4-second glow. Refresh an already-open page once after deploying new frontend assets. Hardware testing verified SDK parameter changes advancing the Web module revision. Visual animation and physical footswitch behavior still require separate checks.

Legacy `qc_device.connection()` callers, including the older rendering workflow, retain their direct USB implementation and do not share this session. They can encounter the existing device lock while the Web backend is connected.
