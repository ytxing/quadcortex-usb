# John Mayer Universal — 9B (slot 65)

Device: Quad Cortex "BOSS GT2000", CorOS 4.2.0 / protocol 4.2. Active preset: **John Mayer Universal**, position 65 (9B), default scene A, mode Scene, saved & recalled with complete protobuf comparison.

Recipe: `tones/mayer-universal.json` (revision 3). Builder: `data/builds/mayer_recipe.py`, `mayer_build.py`, `mayer_verify.py`.

## Signal chain (12 blocks)

Row 0 (INPUT_1 → NEXT_ROW_3):
`(0,0) Justa Boost` → `(0,1) Antelope Filter` → `(0,2) Halfman OD` → `(0,3) Tealbreaker` → `(0,4) Millipede Delay` → `(0,5) Harmonic Tremolo` → `(0,6) Spring Reverb (M)`

Row 2 (→ MULTIPLE):
`(2,0) Three-In-One` → `(2,1) Plugin Parametric-4` → `(2,2) Compressor (ST)` → `(2,3) Dream Delay (ST)` → `(2,4) Studio Verb Hall`

Always on: Justa Boost (BOOST Off), Spring Reverb, Three-In-One (ROOM SIZE Large), Parametric-4, Compressor.

## Scenes

| Scene | Label | Source of values | Three-In-One SO/HH/S83, GAIN dB | Active extras |
|---|---|---|---|---|
| A | Gravity Clean | John Mayer "Gravity Clean" | 35.55 / 49.46 / 42.93, -5.43 | Trem 15.05 % @ 1.73 Hz, Spring 27.18 %, Hall 17.75 % |
| B | Slow Dancing | John Mayer "Slow Dancing" | 62.89 / 56.19 / 14.61, -3.91 | Spring 30.47 %; Hall bypassed |
| C | Tremolo Clean | John Mayer "Wild Blue" + stored tremolo on | 49.10 / 50.33 / 49.53, -6.38 | Trem 42.69 % @ 1.99 Hz, Spring 14.33 %, Hall 23.62 % |
| D | Edge Breakup | designed; brightness matched to "Edge of Breakup Solo" on BlackCat DI | 55 / 50 / 35, -3.00 | Tealbreaker BB 2.6 / 6.6 / 6.2, Spring 17 %, Hall 10 % |
| E | Gravity Lead | John Mayer "Gravity Lead" | 35.55 / 49.46 / 42.93, -5.43 | Tealbreaker TS 3.9 / 6.4 / 6.53, Trem 15.05, Spring, Hall |
| F | Gravity OD | John Mayer "Gravity OD" | 35.55 / 49.46 / 42.93, -5.43 | Halfman 2.42 / 4.88 / 4.13 + Tealbreaker TS 3.9 / 6.4 / 6.53 |
| G | Belief Lead | John Mayer "Belief-Solo" | 49.56 / 47.64 / 100, +9.02 | Halfman 2.27 / 2.88 / 2.75 + Tealbreaker BB 6.32 / 5.24 / 3.30, Dream Delay 374 ms / MIX 7.73 / ping-pong, Hall 29.4 % |
| H | Ambient Clean | John Mayer "I Don't Trust Myself" blend/EQ + delay/spring/hall | 42.71 / 69.22 / 37.94, -4.87 | Spring 14.33 %, Dream Delay 374 ms / MIX 32 / ping-pong, Hall 24.71 % |

Per-scene EQ (Parametric-4) copies each source preset's curve; D uses the Gravity curve with extra highs. Per-scene Compressor INPUT/OUTPUT copy each source preset. Justa Boost VOLUME follows the source preset (4.15–5.85). Dream Delay runs free-time (SYNC Off) at 374 ms (dotted eighth at 120 BPM).

## Stomp switches (latching, scenes A default values)

Scene A toggles were measured on the rev 2 saved preset (3 s neck DI, baseline −24.96 LUFS; `data/renders-mayer/final/stomp-summary.json`). Rev 3 changes the scene Lane Output trims; these scene-A deltas were not re-measured and are not claims for other scenes.

| FS | Label | Block | Scene A toggle result (3 s neck DI, baseline −24.96 LUFS) |
|---|---|---|---|
| 1 | Comp | (2,2) Compressor | bypass → −0.78 LU |
| 2 | Halfman OD | (0,2) | engage → +3.65 LU |
| 3 | Tealbreaker | (0,3) | engage → +2.29 LU |
| 4 | Slap 52ms | (0,4) Millipede 8.31 % / 52.44 ms | engage → −0.80 LU |
| 5 | Filter | (0,1) Antelope 1.5 / 3.45 / SLOW / LO / UP | engage → +3.67 LU, centroid −159 Hz |
| 6 | Harm Trem | (0,5) | bypass → +1.09 LU |
| 7 | Dream Delay | (2,3) | engage → +0.05 LU |
| 8 | Hall Verb | (2,4) | bypass → −0.03 LU |

## Loudness / headroom (own BlackCat DI, USB 5/6 loopback, saved preset staged unsaved)

**Rev 3 preset-to-preset balance.** RHCP John Universal (slot 64) anchor on the same BlackCat DI: bridge dyn_medium A −26.54 / E −26.00 LUFS, neck dyn_medium E −25.77 LUFS; its rev7 report gives bridge dyn_medium (4 s) −26.07…−25.53 across A–H (mean ≈ −25.9). Rev 2 of this preset was about +6 LU hotter, so the scene Lane Output VOLUME trims were lowered by −6.5 dB (clean), −6.0 dB (edge), −5.3 dB (leads):

Scene loudness trim: row 2 Lane Output VOLUME, scene-mode: **−11.02 / −15.62 / −9.01 / −15.43 / −11.75 / −14.36 / −11.82 / −9.80 dB**.

Three-clip-mean targets: clean A/B/C/H −26.5, edge D −26.0, leads E/F/G −25.3 LUFS → target preset mean −26.0 LUFS, scene spread 1.2 LU (RHCP preset itself spans ≈0.6 LU). Rev 3 is now measured as a complete three-clip matrix in `data/renders-mayer/rev3-full-matrix/summary.json` (8 scenes × neck `dyn_medium`, bridge `dyn_medium`, neck `lead_bend_vibrato`, 5 s; the 8 neck rows are reused from `rev3-final`, plus 16 new renders).

Rev 3 neck `dyn_medium` check (reused in the complete matrix; 5 s; `data/renders-mayer/rev3-final/summary.json`):

| Scene | neck dyn_medium LUFS (expected) | delta | peak dBFS | centroid Hz |
|---|---|---|---|---|
| A | −28.98 (−28.90) | −0.08 | −18.11 | 470.8 |
| B | −29.18 (−29.18) | 0.00 | −17.72 | 459.9 |
| C | −28.09 (−27.97) | −0.12 | −16.26 | 379.7 |
| D | −26.43 (−26.43) | 0.00 | −19.32 | 479.2 |
| E | −26.28 (−26.29) | +0.01 | −18.77 | 503.2 |
| F | −25.55 (−25.59) | +0.04 | −20.31 | 506.7 |
| G | −25.22 (−25.24) | +0.02 | −20.19 | 487.3 |
| H | −27.89 (−28.03) | +0.14 | −17.12 | 458.3 |

Rev 3 complete three-clip calibration (`data/renders-mayer/rev3-full-matrix/summary.json`, saved slot 65 staged unsaved over USB 5/6): three-clip means **A −26.60, B −26.52, C −26.58, D −25.48, E −25.34, F −25.33, G −25.26, H −26.41 LUFS** vs targets A/B/C/H −26.5, D −26.0, E/F/G −25.3; preset mean −25.94 LUFS, scene spread 1.34 LU. Seven scenes are within 0.10 LU; **D is +0.52 LU above its −26.0 target** (rev 4-untrimmed D mean −10.26 + trim −15.43 gives a linear expectation of −25.69; measured −25.48; not re-trimmed). Across all 24 rev 3 renders on the three clips: max peak **−14.06 dBFS** (scene H, neck lead bend vibrato), **0 clipped samples**. Lane Output row 2 scene-mode `VOLUME` read back exactly −11.02 / −15.62 / −9.01 / −15.43 / −11.75 / −14.36 / −11.82 / −9.80 dB; saved slot 65 recalled to scene A with complete protobuf equality; no save occurred. Full per-clip centroid/band shares are in `summary.json` and `README.md`.

Scene A peak check (scene A was the highest-peak scene in the rev 2 max-strum matrix; bridge open-strum max, 5 s): LUFS −20.91, peak **−13.41 dBFS**, 0 clipped samples (rev 2 scene A was −6.87 dBFS). Only this scene/clip was rendered on max-strum in rev 3; other rev 3 scenes were not measured on this clip, so this does not assert zero clipping on every rev 3 scene.

Reference renders of John Mayer's plugin presets with the same BlackCat neck clip (centroid / band shares) matched our scenes: A 474.5 (ours 478.4), B 460.5 (460.4), C 365.3 (369.0), E 504.4 (501.6), F 508.7 (501.7), G 488.7 (489.6), D ref 475.4 (479.4 after tuning), H ref 413.6 (designed H 458–461; no direct preset match).

## Evidence & limits

- Build + stomp + lane output saved and recalled; complete protobuf comparison passed (`final-report.json`). `inspect(saved)` has no problems; default scene A.
- Compiler inhibited modules: none (`global_gate` false, `global_eq` false). CPULoad telemetry returned no broadcast in the 2 s window (not captured).
- Slot 64 "RHCP John Universal" directory entry unchanged (date_ms 1797772970601); 9A untouched.
- Note: at session start the active working preset had unsaved differences vs stored slot 64 (row 0 col 4 Chorus bypass in scene C and tempoProgramData[0] 1.0 vs 0.4); stored slot 64 was intact and the working preset now equals the saved preset at 9B.
- Not verified: subjective listening, physical footswitches, power-cycle persistence, expression pedal, web UI write path.
- MIDI Out/global I/O untouched. Preset tempo inherited 120 BPM. Doubler not included.

User decision after reviewing the measurements: retain the current preset, including scene D at +0.52 LU relative to its original target. No further Lane Output adjustment is requested. Subjective listening remains unverified in this record.
