# Own DI recording and tone-reference takes

> Version scope and source status were recorded on 2026-12-20 in [the skill-wide version inventory](version-status.md). Apply its update reminder when a relevant version or source changes.

Read this when the user asks to record their own guitar DI / dry (直通) takes, wants a take-by-take guided recording session ("你带着我做", "你要我弹的时候你就说"), wants volume-knob / pickup-state reference takes, or wants tone changes judged against their own playing.

## Guitar check before any tone work

Every tone-design, preset-tuning, rendering, or tone-comparison task starts by asking the user which guitar they are playing (and which pickup position when the choice affects the answer). Check the answer against `rig.json` (`guitars[].name`) and the DI index `data/di-own/analysis.json` (`guitar` field).

- Guitar listed in `rig.json` and present in `data/di-own`: use its recorded DI takes for calibration and comparison.
- Guitar not in `rig.json`, or listed but with no DI takes in `data/di-own`: say it has no recorded DI calibration, and ask whether to record DI takes for it now (same 12-technique session, `references/own-di-recording.md` commands) before tuning tone or comparing tones.
- Add a newly confirmed guitar or pickup state to `rig.json` with the user's confirmation; do not invent pickup specs.

## Evidence status

| Claim | Source |
|---|---|
| USB capture channels 1/2 are `Dry Input 1/2` from analog INPUT 1/2, before the grid; 3/4 are `Wet signal L/R` from analog OUT 1/L, 2/R; 48 kHz fixed, 24-bit | `docs/quad-cortex-manual-4.2.0.md`, section "USB Channels" and "USB Audio Setup" |
| USB 1/2 stays dry while `io_settings().usb_port.dry_wet = 0` (dry/wet swap off) | live `io_settings()` readback, 2026-12-20 |
| Cue beeps played to analog OUT 1/2 (host USB 1/2 playback) do not leak into the DI | measured 2026-12-20: DI input stayed at its noise floor, peak -85.6 dBFS during a beep |
| `qc_record_di.py` captures the WAVs, trims silence, updates the index | exercised in the 2026-12-20 live session, 32 takes in `data/di-own` |
| `qc_render.py --di-dir data/di-own` works end to end | measured 2026-12-20: 7 BlackCat DI clips × 4 gain-stage scenes plus 4 repeat renders, 32 WAVs under `data/renders-own-matrix/`, 0 clipped; repeat scenes matched within 0.5 Hz centroid and 0.01 dB RMS |
| `qc_render.py --restore` restores the preset pointer and content but not the previously active scene | measured 2026-12-20: current preset `RHCP John Universal` at slot 9A was active on scene index 2; after render restore it sat on scene 0, reset with `qc.switch_scene(Scene(2))` |

Dry-vs-wet check (measured 2026-12-20, 8 s simultaneous capture of USB 1/2 and USB 3/4 while strumming with "RHCP John Universal" loaded):

| Metric | USB 1/2 (what we record) | USB 3/4 (through the grid) |
|---|---|---|
| Peak | -19.0 dBFS | -12.9 dBFS |
| RMS | -35.6 dBFS | -25.7 dBFS |
| Crest | 16.6 dB | 12.8 dB |
| Spectral centroid | 534 Hz | 422 Hz |
| 500 Hz–2 kHz share | 34.1% | 6.5% |
| 2–8 kHz share | 2.1% | 4.9% |

If the user doubts the path is DI, repeat this check: capture `Quad Cortex (1+2)` and `Quad Cortex (3+4)` capture endpoints at the same time and compare level and spectrum.

## Windows endpoints (find by name, never by index)

- Capture: WASAPI device named `Quad Cortex (1+2)` with `max_input_channels == 2` (input-only endpoint; the same-named output endpoint has `max_input_channels == 0`).
- Playback (for cue beeps): separate WASAPI device named `Quad Cortex (1+2)` with `max_output_channels >= 2` and `max_input_channels == 0`.
- Device indices change between enumerations. `qc_record_di.py --list` prints current matches; `find_capture_device()` / `find_playback_device()` select by name and host API.
- Recording channel 1 of the capture pair is Dry Input 1 (INPUT 1); channel 2 is Dry Input 2 (INPUT 2, unplugged on this rig).

## Tool: `qc_record_di.py` (repo root)

```powershell
# Interactive session at the keyboard (live meter, 5 s check, 3-2-1 countdown, Enter stops early, r redo, s skip, q quit)
.\.venv\Scripts\python qc_record_di.py --session --guitar BlackCat --pickup neck
.\.venv\Scripts\python qc_record_di.py --session --guitar BlackCat --pickup neck --only palm_mute_chug,harmonics --skip-existing

# Turn-based cue take: three 880 Hz short beeps 1 s apart, then one 1320 Hz long GO beep on the studio monitors
.\.venv\Scripts\python qc_record_di.py --cue --technique dyn_soft --guitar BlackCat --pickup neck

# Custom cue take (volume knob, alternate pickup state, one-off strum test)
.\.venv\Scripts\python qc_record_di.py --cue --name BlackCat_bridge_vol8_dyn_medium --guitar BlackCat --pickup bridge --notes "音量旋钮 8；dyn_medium 同句" --seconds 10

# Free take without cue beeps
.\.venv\Scripts\python qc_record_di.py --name my_riff --guitar BlackCat --pickup neck --notes "E5 riff" --seconds 20 --check 5

# Inspect
.\.venv\Scripts\python qc_record_di.py --list-takes
```

`--cue` timing: 0.4 s lead, 3 beeps 1 s apart, GO at 3.4 s, capture continues `technique seconds + 2 s`, then auto-trim. `--technique` takes the default length from `TECHNIQUES` (10–15 s). `--name` names the file `<name>.wav`; `--technique` names it `<guitar>_<pickup>_<technique>.wav`. A file with the same name is overwritten in `wav/` and replaced (not duplicated) in both indexes.

### Turn-based guided protocol

When the user says "你带着我做" / "你要我弹的时候你就说", do one take per turn:

1. State the physical prerequisites the software cannot read: pickup selector / coil split position, guitar volume and tone knobs (10 unless the take is about another value), INPUT 1, and that the QC input level stays untouched for the whole session. Recall the previous take's state if a knob was changed (after volume 6/8 takes, say the knob is still there).
2. Give the exact thing to play, the duration, and ask the user to reply when ready ("准备好回好"). Reuse the same phrase across `dyn_soft` / `dyn_medium` / `dyn_hard` and across pickups so they compare directly (in the 2026-12-20 session: string 3, frets 7-9-10-9-7).
3. On ready, run the `--cue` command once. The user hears the beeps through the monitors; the agent does not need live terminal access.
4. Report the saved result: kept duration, peak dBFS, RMS dBFS, clipped samples. Interpret: `clipped_samples > 0` → redo, do not keep; peak < -45 dBFS → no signal (INPUT 1, guitar volume, cable); otherwise low/high peak is only an informational hint.
5. After the last take, run `--list-takes` and confirm `analysis.json.summary.count`, `total_duration_s`, and `total_clipped_samples == 0`.

### Physical-state mistakes to catch

- Pickup selector, coil split and guitar knobs are not software-readable. Labels come from the user's setup, so a level that contradicts earlier takes means the physical state was wrong. Measured 2026-12-20: a take labeled `bridge` on open-string max strum measured peak -13.5 dBFS / RMS -28.1 (neck level); after the user actually switched to the bridge pickup, the redo measured -6.5 dBFS / -23.6. Re-record and overwrite instead of explaining the number away.
- Bridge coil split (`bridge_split`) exists on BlackCat. On the same `dyn_medium` phrase: neck peak -25.5 / centroid 401 Hz, full bridge -15.2 / 639 Hz, bridge split -20.4 / 701 Hz. Split is intermediate in level, brighter than both — do not treat split as "sounds like neck".
- Volume-knob reference, same `dyn_medium` phrase: bridge 10/8/6 = peak -15.2 / -20.3 / -30.2 dBFS; neck 10/8/6 = -25.5 / -23.8 / -35.0 dBFS. Neck at 8 matched 10 within playing variation (~1 dB); report that as measured, do not attribute it to the pot taper without more evidence.

## Naming and data layout

- Guided takes: `<guitar>_<pickup>_<technique>.wav`. Pickup tokens: `neck`, `bridge`, `bridge_split` for BlackCat; Strato positions as the user names them (`neck`, `neck_middle`, `middle`, `bridge_middle`, `bridge`).
- Extra references: `<guitar>_<pickup>_vol8_dyn_medium.wav`, `<guitar>_<pickup>_vol6_dyn_medium.wav`, `<guitar>_<pickup>_open_strum_max.wav`; put the variation in `notes`.
- `data/di-own/wav/*.wav`: 48 kHz, 24-bit PCM (`s24le`), mono — same format as `data/tone3000-di/wav`.
- `data/di-own/manifest.json` and `analysis.json`: same layout as `data/tone3000-di` (so `qc_render.py --di-dir data/di-own` accepts them). `analysis.json` entries carry `duration_s`, `peak_dbfs`, `rms_dbfs`, `active_rms_dbfs`, `crest_db`, `dc_offset`, `clipped_samples`, `active_seconds`, `first_active_s`, `last_active_s`, plus `guitar`, `pickup`, `notes`, and for guided takes `technique`, `technique_title`, `targets`, `trim {lead_cut_s, tail_cut_s, raw_duration_s, go_at_s}`, `sha256`.
- `rig.json`: guitars and pickup names. Update `coil_split` when the user confirms a split state.

## Trim and level rules (`qc_record_di.py`)

- Trim uses 20 ms RMS windows: leading cut to 0.25 s before the first window above `max(-52 dBFS, peak_window_dbfs - 42)`; trailing cut to 0.6 s after the last window above `max(-68 dBFS, peak_window_dbfs - 50)`. Decay tails therefore survive down to -68 dBFS (needed for `sustain_decay`).
- Nothing is saved when the loudest window is below -55 dBFS (no-signal guard).
- Level target: peak -12 to -6 dBFS with zero clipped samples. Keep one QC input level for the whole session; when takes sit consistently below target, consistency beats chasing the target. The library compares internally through `active_rms_dbfs` and peak; level-match by RMS before comparing against `data/tone3000-di` (those files sit near -28 dBFS RMS).

## Technique catalog (`TECHNIQUES` in `qc_record_di.py`)

| id | default s | what the user plays | tone decisions it informs |
|---|---|---|---|
| `sustain_decay` | 14 | one single note at medium pick force, then hands off until inaudible | gate THRESHOLD/RELEASE, sustain, compression, delay/reverb tails |
| `dyn_soft` | 10 | 3–5 note single-note phrase, light picking | low-force clean detail, pickup dynamics, noise floor |
| `dyn_medium` | 10 | same phrase, normal force | reference loudness; input gain and compression amount vs soft/hard |
| `dyn_hard` | 10 | same phrase, clearly harder picking | overload boundary, preamp headroom, mush under distortion |
| `clean_arpeggio` | 15 | broken chords / arpeggio (e.g. Em-C-G-D), every note clear | clean clarity, mids/highs, chorus/delay/reverb stacking |
| `open_chords_strum` | 15 | open chords G-C-D-Em, down and up strokes, varied force | mid crowding, low-end mud, breakup on polyphonic input |
| `power_chords` | 12 | low-position E5-G5-A5, medium-heavy full strokes | low-end tightness, cab/low-cut, drive character |
| `palm_mute_chug` | 10 | eighth/sixteenth palm-muted rhythm on low string or E5 | gate speed, palm-mute low-end control, attack tightness |
| `lead_bend_vibrato` | 15 | short lead phrase with half/full-step bends and vibrato | lead mids, sustain, compression, high-end fizz under gain |
| `legato_run` | 10 | hammer-on / pull-off run, no pick per note | compression attack, legato clarity, gain dynamics |
| `harmonics` | 10 | natural harmonics (12/7/5) plus pinch harmonics | high-end extension, harmonic content under gain |
| `funk_staccato` | 10 | short sixteenth-note staccato, clean gaps between notes | gate, transient attack, clean/light-drive grain |

## Using the library for tone work

- Render a recipe through the user's own DI: `python qc_render.py --recipe tones/<recipe>.json --di-dir data/di-own --clips <file>.wav --seconds N --out data/renders-own --restore <current slot>` (`--di-dir` expects a folder with `wav/` and `analysis.json`). Always pass `--restore` with the slot currently loaded (read it from `qc-control status`; the default `5G` is not universal) and re-select the original scene with `qc.switch_scene()` afterwards. Check `qc_render.py`'s preset builder accepts the recipe before a long run: recipes with cab runtime parameters (`HPF`, `LPF`, `OUTPUT VOLUME` on cab blocks) fail `model.parameter()` in `qc_tone._prepare_blocks`; build render-only recipes with catalog parameters only.
- Gain-stage test recipe: `tones/di-render-4gain.json` (serial VCA Comp -> Chief DS1 -> Fuzz Pi -> Brit Plexi 100 Normal -> 412 Brit 60B GB 71 (M) -> Graphic-9; scenes A Glassy Clean, B Edge Breakup, C DS-1 Distortion, D Big Fuzz; E-H repeat A-D as a repeatability control). Tone settings (Plexi BASS 3.0 / MID 5.0 / TREBLE 7.0 / PRESENCE 7.0; Graphic-9 LPF 12 kHz, 2 kHz +2.5, 4 kHz +2.5, 8 kHz +1.5; DS-1 TONE 5.0 / LEVEL 6.5; DS-1 scene Plexi GAIN 2.0 same as clean) and role-based scene levels via Graphic-9 OUTPUT (clean -2.0 dB, edge -5.0 dB, DS-1 -1.0 dB, fuzz -2.0 dB) - not loudness-equalized. Render command: `--recipe tones/di-render-4gain.json --di-dir data/di-own --scenes ABCD --seconds 7`. The 2026-12-20 measurements are archived in `data/renders-own-matrix/summary-v4.json`.
- Measured separation on `BlackCat_bridge_dyn_medium.wav` (scene A/B/C/D): RMS -33.25 / -31.55 / -30.49 / -28.04 dBFS (edge +1.7, DS-1 +2.8, fuzz +5.2 dB over clean); crest 17.1 / 13.5 / 13.9 / 13.1 dB; centroid 820 / 795 / 1577 / 1530 Hz; 2–8 kHz share 8.0 / 10.8 / 37.9 / 39.7 %. Clean vs edge reads as compression (crest down, low-mids up) with little centroid move; distortion and fuzz read as large harmonic rise. Repeat scenes E-H matched A-D in an earlier control run (RMS ≤0.01 dB, centroid ≤0.5 Hz). Pickup and playing dynamics change the scene deltas: on `BlackCat_neck_dyn_medium.wav` fuzz is +10.3 dB over clean, and on `BlackCat_bridge_open_strum_max.wav` clean is 1.8-2.9 dB hotter than the driven scenes, so fixed output trims do not give one hierarchy across all pickups/input levels.
- **Render by claim (see `tone-tuning-evidence.md`)**: name the claim and acceptance condition before rendering. One USB 5/6 render yields LUFS, active RMS, peak, clipping, crest, centroid and band shares together — reuse it for every claim those measurements support. Pick the representative clip by the player's actual tone/genre/instrument (clean single coils → `<guitar>_neck_dyn_medium.wav`; high-gain/lead or bridge humbucker → bridge medium or `<guitar>_bridge_lead_bend_vibrato.wav`; strummed rhythm → open-chord strum; maximum open strum is reserved for the worst-case peak render). If no matching take exists, use the nearest recorded take and state the limitation. Establish the hottest headroom candidate from DI measurements and topology before applying worst-case dominance; otherwise render the competing candidate. Inherit source-preset conclusions as predictions only when input/route/controller/output/render conditions match, and confirm inherited conclusions at final acceptance. Cache anchors with preset identity, clip content, duration, sample rate, endpoint/path, firmware/protocol and measurement implementation; re-render only what changed. Freeze chain/EQ/comp/drive values before loudness calibration.
- **Preset-to-preset loudness**: anchor new presets to own-DI program loudness, defined here as the arithmetic mean of integrated LUFS over the reported scene × clip samples; use at least two clips and report the sample count. RHCP John Universal (slot 64) is about −26 LUFS (2026-12-20: bridge `dyn_medium` 5 s scene A −26.54 / E −26.00, neck `dyn_medium` E −25.77). A single-clip result is a scene check, not a program-level claim. Put scene trims on the Row Lane Output `VOLUME` (nominally dB-linear; integrated LUFS only approximately linear under gating; scene-mode via public `qc.set_lane_volume_scenes`, not Compressor OUTPUT — non-linear taper, and the trim disappears when the comp Stomp switch is bypassed). Typical scene weights: clean −0.5 LU below preset mean, edge ≈ mean, leads +0.5–0.7 LU, spread ≤ ~1.5 LU (guideline; John Mayer 9B rev 3 has a complete 8-scene × 3-clip measured matrix in `data/renders-mayer/rev3-full-matrix/summary.json`: preset mean −25.94 LUFS, spread 1.34 LU, seven scenes within 0.10 LU of target, D +0.52 LU above its −26.0 target, 0 clipped across 24 renders). Details and the John Mayer 9B numbers are in `tone-tuning-evidence.md` and `device-use-guide.md`.
- Block gain staging before final output: reuse a baseline render for the same scene/conditions and check only the Stomp/bypass toggles that can plausibly change level or timbre by more than ~1 LU (drives, filter, high-mix wet effects); small-mix delay/room/slap and utility blocks only need a bound from their settings or one spot check. A scene-A toggle delta does not generalize to another scene with different scene-local block values, nonlinear state, routing or controllers. Set each block's own gain/output/mix so engaging it does not cause a large loudness jump (aim for roughly 1 LU or less where the block allows; drives may act as a bounded lead boost — clean-scene bypassed drive values should be tuned so the jump is deliberate, e.g. Tealbreaker GAIN 5.5 / LEVEL 4.6 → +2.3 LU at scene A instead of +5.9 LU with the earlier setting). Do not compensate a quiet Fuzz or a hot Capture with per-scene Graphic-9 OUTPUT or master trims. If adjusting that block's output hurts tone (e.g. Capture VOLUME changes how hard the amp is driven), fix the level in the next neutral stage (amp OUTPUT before a linear cab/IR) and keep the final output flat. See `device-use-guide.md` section "Block gain staging and toggle consistency".
- Compare like with like: same DI file and duration across two recipe versions; same technique/phrase across pickups and volume settings.
- `analysis.json` carries no spectrum. When making a brightness claim, compute spectral centroid / band shares from the WAV (active region, 4096-point Hann frames) the way the dry-vs-wet check above did, and label it as measured.
- Library snapshot from the 2026-12-20 session: 32 takes, 332.84 s, all BlackCat, zero clipped. Neck and bridge × 12 techniques; `vol8`/`vol6` × `dyn_medium` on neck and bridge; `open_strum_max` on neck, bridge, bridge_split; `bridge_split` × `dyn_medium`. Fender Stratocaster was not recorded. Read `analysis.json` for the current library rather than trusting this snapshot.

## Maintenance

- This file is mirrored in the repo `skills/quadcortex-control/references/own-di-recording.md` and the installed copy `~/.agents/skills/quadcortex-control/references/own-di-recording.md`; update both together.
- `docs/di-recording-plan.md` is the repo-facing plan; keep its command list and technique table consistent with `TECHNIQUES` in `qc_record_di.py`.
