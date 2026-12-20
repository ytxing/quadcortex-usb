# John Mayer Universal rev 3 — complete 8-scene own-DI calibration

Saved slot 65 / 9B (`John Mayer Universal`, rev 3, saved 2026-12-20T15:13:01Z), CorOS 4.2.0 / protocol 4.2, staged unsaved over USB 5/6 loopback. Run: 2026-12-20T15:42–15:44 UTC. Script: `data/builds/mayer_full_matrix.py`. Raw results: `summary.json`, `run.log`, 16 new WAVs under `wav/`.

## What was reused and what was rendered

- Reused: the 8 `BlackCat_neck_dyn_medium.wav` scene renders (5 s) in `data/renders-mayer/rev3-final` (same saved slot 65 preset, clip, duration and USB 5/6 path). Their LUFS/peak/clipping/centroid came from `rev3-final/summary.json`; band shares were recomputed from the archived 16-bit WAVs (LUFS/peak reproduced within 0.02 dB).
- New: 16 renders (5 s each) on the same saved preset staged unsaved — `BlackCat_bridge_dyn_medium.wav` and `BlackCat_neck_lead_bend_vibrato.wav` across scenes A–H. No neck `dyn_medium` render was repeated.
- No preset edit or save was performed.

## Three-clip result (integrated LUFS, 5 s clips)

Targets: clean A/B/C/H −26.5, edge D −26.0, leads E/F/G −25.3 LUFS.

| Scene | Label | neck dyn_medium | bridge dyn_medium | neck lead bend vibrato | 3-clip mean | Target | Delta vs target |
|---|---|---|---|---|---|---|---|
| A | Gravity Clean | −28.98 | −24.62 | −26.19 | **−26.60** | −26.5 | −0.10 |
| B | Slow Dancing | −29.18 | −23.85 | −26.52 | **−26.52** | −26.5 | −0.02 |
| C | Tremolo Clean | −28.09 | −25.11 | −26.53 | **−26.58** | −26.5 | −0.08 |
| D | Edge Breakup | −26.43 | −24.90 | −25.10 | **−25.48** | −26.0 | **+0.52** |
| E | Gravity Lead | −26.28 | −24.41 | −25.32 | **−25.34** | −25.3 | −0.04 |
| F | Gravity OD | −25.55 | −25.08 | −25.36 | **−25.33** | −25.3 | −0.03 |
| G | Belief Lead | −25.22 | −25.14 | −25.43 | **−25.26** | −25.3 | +0.04 |
| H | Ambient Clean | −27.89 | −25.09 | −26.25 | **−26.41** | −26.5 | +0.09 |

Measured preset mean of the eight scene means: **−25.94 LUFS** (target −26.0); scene spread **1.34 LU** (A lowest −26.60, G highest −25.26). Seven scenes are within 0.10 LU of target; D Edge Breakup is **0.52 LU hotter than its −26.0 target** (not re-trimmed in this run).

## Peak, clipping, centroid and bands (all 8 scenes × 3 clips = 24 renders)

- Total clipped samples: **0**; highest peak: **−14.06 dBFS** (scene H, neck lead bend vibrato). Scene-level max peaks: A −15.81, B −14.95, C −16.26, D −17.31, E −17.94, F −18.83, G −19.82, H −14.06 dBFS.
- Per-clip peak/centroid/bands and scene means are in `summary.json` (`scene_matrix`). Scene mean centroids (Hz): A 646.3, B 577.5, C 454.5, D 672.1, E 657.8, F 647.7, G 600.8, H 608.9. Mean band shares (125–500 / 500–2k / 2k–8k / 8k–20k %): A 59.2/34.2/6.3/0.0, B 49.4/48.9/1.7/0.0, C 80.7/16.7/2.3/0.0, D 61.1/31.6/7.2/0.0, E 49.6/45.1/4.7/0.0, F 45.1/50.6/3.6/0.0, G 52.7/44.1/3.0/0.0, H 70.5/23.2/6.2/0.0.

## Scene targets and Lane Output check

- Lane Output (row 2, `VOLUME`, scene-mode = true) read back from the saved preset and again after restore: raw 0.557308 / 0.468846 / 0.595962 / 0.472500 / 0.543269 / 0.493077 / 0.541923 / 0.580769 → **−11.02 / −15.62 / −9.01 / −15.43 / −11.75 / −14.36 / −11.82 / −9.80 dB**, matching `tones/mayer-universal.json` revision 3.
- Measure against the documented targets: A/B/C/E/F/G/H are within 0.10 LU; D is +0.52 LU above its −26.0 target. Note: rev 4-untrimmed D mean −10.26 LUFS plus the −15.43 dB trim gives a linear expectation of −25.69 LUFS (not −26.0); the measured rev 3 D mean is −25.48 LUFS, 0.21 LU above that linear expectation.

## Device state and restore verification

- Web backend `/api/session`: `disconnected` before and after; no Web session used.
- Device at run start was slot 64 `RHCP John Universal` scene A (not slot 65); its working state was snapshotted to `before-original-state-snapshot.json` before any recall. The script then recalled saved slot 65 read-only as the calibration baseline (`before-snapshot.json`).
- End state: recalled saved slot 65 `John Mayer Universal`, **scene A (index 0)**. Complete protobuf comparison passed (`recalled == saved`, `require_content` no differences, SHA-256 `9f224074dc2ef943ef16a18c51e5069ff483dfccb6047d34a2981b9645afe233` before and after), pointer position 65 / `is_plugin` false, scene 0. Slot 64 and 65 directory entries unchanged (`date_ms` unchanged); no save occurred.

## Not measured / limits

- Only scene A was rendered on `BlackCat_bridge_open_strum_max.wav` for the saved rev 3 preset (previous run: −13.41 dBFS peak, 0 clipped); the other seven scenes were not rendered on max-strum in rev 3, so zero clipping on that clip is not asserted for them.
- Stomp toggle deltas remain the rev 2 saved-preset scene-A measurements (not re-measured on rev 3).
- No subjective listening, physical footswitch, expression-pedal, power-cycle or Web write-path checks.
- The documented D −26.0 target is not met (+0.52 LU measured); no preset change was made. Any proposed trim change is a prediction until re-rendered on the saved slot.

User decision after reviewing the measurements: retain the current preset, including scene D at +0.52 LU relative to its original target. No further Lane Output adjustment is requested. Subjective listening remains unverified in this record.

The render script, WAVs, run log, device snapshots and original DI inputs are retained locally. The script depends on local task-specific helpers and is outside the published toolchain. The committed summary preserves the measured results.
