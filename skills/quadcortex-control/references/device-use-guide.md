# Device use guide: guitar and bass

> Version scope and source status were recorded on 2026-12-20; plugin-device candidate guidance was added 2026-12-21, in [the skill-wide version inventory](version-status.md). Apply its update reminder when a relevant version or source changes.

This guide applies to both guitar and bass. It is not a list of fixed knob presets. Use the Manual for category and routing semantics, the live ModelRepo for exact parameter names/ranges/tooltips, and Factory presets for placement and scene precedent. For plugin devices, read `plugin-devices-reference.md` for official descriptions and published inventory; on-device plugin preset libraries under `/opt/neuraldsp/Plugins/<plugin>/...` provide additional precedent. If the live devices, on-device Captures and plugins have no suitable candidate, search Cortex Cloud read-only and give the user direct product links to download themselves; see the Cloud fallback section in `SKILL.md`.

## The three evidence layers

- **Manual:** explains what an AMP, CAB, OVERDRIVE, COMPRESSOR, EQ, MODULATION, DELAY, REVERB, PITCH, FILTER, WAH, SPLITTER, MIXER and UTILITY category means; it also defines rows, side-chain limits, split/mixer behavior and parameter-editor behavior.
- **Live ModelRepo:** gives the model ID, category, parameter names, ranges, units, steps and skew. Use it for code and numeric conversion.
- **Factory preset:** shows how the device designers actually place the block and use it in scenes. It is a strong precedent for structure, not proof that the same values suit another instrument.

The Manual does not document every model's complete knob recipe. When a device parameter is called `BLEND`, `MIX`, `ROOM MIX`, `DRY/WET`, or `MIX LAW`, read that exact live model metadata and the block's tooltip rather than treating the words as interchangeable.

## Core signal-chain categories

### Input, gate and noise control

Use an input gate only when the instrument, high-gain chain, wah, fuzz or noisy environment needs it. The Manual states that input blocks expose input gate control and gain, and that red I/O blocks indicate clipping. `Adaptive Gate`, `Simple Gate`, `Utility Gate`, and side-chain gate variants have different control surfaces; use the live parameter list.

Factory patterns:

- Bass often uses `Adaptive Gate` or `Low-High Cut` after the amp/cab path when the goal is controlled low-end noise.
- Guitar high-gain chains may place a gate before or after drive depending on whether pickup noise or amp hiss is the problem.

Do not gate by habit. Verify that attack, hold, release and range do not remove pick/finger transients.

### Compressor

Compressor blocks control dynamics before or after gain. The live catalog includes mono, stereo and side-chain compressors, with parameters such as threshold/input, ratio, attack, release, makeup, mix and gain reduction.

Use compressor placement by goal:

- Before the amp: even out picking, tighten bass fundamentals, or push a consistent signal into the amp.
- After the amp/cab: control the complete tone and sustain without changing amp drive as much.
- Side-chain compressor: duck or control one path from an earlier input/block source; Manual limits side-chain devices to two per row pair.
- `MIX` on a compressor is parallel compression: blend compressed and dry signal. It is especially useful when preserving bass attack or guitar pick transients.

Factory bass examples use 1176-style, Opto, VCA and Jewel compressors. Factory guitar examples use VCA/Opto/Jewel and scene-specific compressor changes. Treat `MIX=100` as model-specific full processed path, not a universal target.

### Overdrive, distortion and fuzz

Overdrive devices usually expose drive/gain, tone/EQ and level. Bass overdrives are special because they often expose an explicit parallel clean/dirty control:

| Model | Live model ID | Key parameters |
|---|---:|---|
| `Douglas MT 3K` | 3000 | DRIVE, GROWL, MIDBOOST, TONE, LEVEL, **BLEND** |
| `BDDI` | 3001 | **BLEND**, PRESENCE, DRIVE, LEVEL, TREBLE, BASS |
| `Douglas Vintage MT` | 3006 | DRIVE, ERA, LEVEL, **BLEND** |
| `Exotic Bass Z Boost` | 3007 | GAIN, BASS, TREBLE, VOLUME |

For these bass overdrives, `BLEND` normally controls the clean/processed balance exposed by that model. It is the main way to add grind while retaining low-end fundamentals. Start from the Factory preset's topology, then adjust blend by ear or measurement for the instrument; do not assume a guitar overdrive's level/tone behavior transfers to bass.

Guitar overdrives and fuzzes may have no blend at all. When there is no blend, preserve clean low end by using a parallel row/splitter or a separate clean path. `Fuzz Pi`, `Soviet Fuzz`, `Green 808`, `Brit Governor`, `Myth Drive`, `Rodent Drive` and model-specific plugin drives are controlled by their own parameter sets.

Use native scene bypass for “drive off/on” scenes. Use blend or gain scene parameters when the scene is meant to move continuously from clean to dirty.

### Amplifier

AMP models are organized as Guitar Amplifier and Bass Amplifier in the live catalog. Common parameters are gain/volume, bass, middle, treble, presence, master/output; bass and special amps add channel, shift, ultra, frequency or built-in EQ controls.

Use amp controls in this order:

1. Choose the amp family and channel for the intended role.
2. Set gain/master for the basic distortion and headroom.
3. Set EQ for the instrument and cab.
4. Set output separately from tone so scene level changes do not silently change saturation.
5. Use scene-mode parameters only when the musical change needs a continuous amp change.

Bass-specific examples include Brit Bass 50, CA 400+ Ch1/Ch2, Amped Super Valve, Watt Bass Mod and Bassman-derived amps. Guitar examples include Brit Plexi, Brit 2203, US Twin, US Super Reverb and plugin-specific amps.

### Cabinet and IR

CAB blocks are special full-screen editors in the Manual. The live runtime block commonly exposes two mic slots with bypass, IR selector, level, pan/balance, distance, position, phase, grid mode, HPF, LPF and output volume. Factory cabs frequently expose 22 runtime parameters.

Use a cab after an amp unless the chosen topology intentionally uses a DI/parallel path. Use mic position/distance/HPF/LPF to shape the cab; do not compensate every mismatch with a post-EQ. Use `qc.params()` to inspect runtime parameters and `qc.cab()` for the named mic controls.

Bass Factory examples favor 8x10, Bassman 4x10, 2x10 and modern bass cabs. Guitar Factory examples span 1x10, 1x12, 2x12 and 4x12 families. The correct choice depends on the amp, instrument and monitoring output.

### EQ and filters

Use Graphic-9/Bass Graphic-9 for fixed frequency shaping and Parametric-3/Parametric-8 for frequency, Q, gain and filter-type control. `Bass Graphic-9` includes 32 Hz through 5 kHz bands plus HPF/LPF; the general Graphic-9 has a different band map.

Bass practice:

- Use HPF to remove unusable subsonic energy.
- Control low-mid buildup after choosing amp/cab.
- Use upper-mid/high bands for pick attack and definition.
- Keep a clean path when an overdrive path is heavily filtered.

Guitar practice:

- Use low/high cuts after high-gain amp/cab or wet effects when needed.
- Use parametric cuts to control resonances before increasing presence or treble.

Do not copy EQ numbers between guitar and bass or between different cabs without checking the live model range and the monitoring chain.

### Modulation

Chorus, flanger, phaser, vibe, vibrato and tremolo usually expose `MIX` plus rate/depth/sync/type/output controls. Place modulation after amp/cab for a post-amp studio effect, or before the amp when intentionally changing how the amp reacts.

Factory patterns:

- Guitar: `Strat Ambience`, `Airy Reverbs`, `Swiss Knife` and `Nashville Session` use modulation on dedicated or late paths.
- Bass: `California Bass 400`, `Duff Bass`, `Triple Bass` and `Snakehair Bassmix` use chorus/modulation as a scene or separate path rather than permanently washing the fundamental.

### Delay

Delay models expose `MIX`, delay time or sync note, feedback, filters/tone, modulation and trails. Use delay late in the chain or on a wet row. Use scene bypass or mix changes for dry/lead/ambient roles. A delay `MIX` is wet/dry balance, not the same semantic as a bass overdrive `BLEND`.

### Reverb

Reverb models expose `MIX`, decay, pre-delay, high/low pass or damping, modulation and trails. Use short Room/Spring for space, Plate/Hall for larger tails, and Shimmer/Cave/large halls for intentional ambient scenes. Filter the reverb return to prevent low-frequency mud, especially on bass.

### Pitch, octave and synth

Pitch controls vary. Poly Octaver (18004) uses DRY/OCT/SUB. Wham (18006) has both MIX and BLEND. Plini Octaver uses DI LEVEL/UP/DOWN. Inspect each control separately. Use them before the amp when the amp should distort the generated octave, or after the amp for a cleaner layered effect. Verify tracking on the actual instrument; bass Factory presets often reserve octave for named scenes rather than leaving it permanently enabled.

### Wah and filter

Use Bass Wah/Bass Auto Wah for bass-specific ranges. Guitar Crying Wah/Bad Horse/Petrucci Wah have different ranges and response. Auto-wah devices expose sensitivity/attack/decay; manually controlled wahs expose position/range/Q. Put wah before drive when you want the amp/drive to react to the sweep; place it later for a cleaner filtered effect.

### Splitter, mixer and utility

The Manual defines splitter/mixer paths: Manual UI rows 1/3 are Path A and 2/4 are Path B. SDK coordinates are 0/2 and 1/3 respectively. Splitter types include Balance, A/B and Crossover; mixer controls include path levels, pans, phase and mixer level. Use a splitter for clean/dirty, high/low, dual amp, or wet/dry designs. Use mixer readback to confirm path levels and phase.

Utilities include Gain, Volume, Doubler, Adaptive Gate, Plugin Blend and Transparent Blend. `Plugin Blend` and `Transparent Blend` have explicit `BLEND` and `BLEND LEVEL`; these are routing/utility blends, not overdrive clean/dirty blends. Always use the parameter name and block category to interpret a blend.

## How to choose a device in practice

1. Search the live ModelRepo by category and name, including the user's installed plugin models (non-factory models carrying `plugin_id`/`sku`) alongside Factory models; do not limit the candidate list to built-in Factory devices.
2. Read all parameter names, ranges, units, step names and tooltips.
3. Check the Manual category section for placement/routing semantics.
4. Search the live Factory Library for that factory model, or the read-only plugin preset library under `/opt/neuraldsp/Plugins/<plugin>/...` for a plugin model, and inspect its block order, row, scenes and bypass.
5. Decide whether the desired change is tonal (continuous parameter), structural (row/split/mixer), or stateful (bypass/scene/stomp).
6. Build the smallest test recipe, verify the device readback, and use audio measurement if the decision is about sound rather than storage.

## Block gain staging and toggle consistency

Set each block's own gain/output/mix so bypassing or engaging that block changes the preset output loudness only modestly (aim for roughly 1 LU or less where the block's job allows it). Do not hide a large block-level boost or drop behind the final Graphic-9 OUTPUT, preset Volume, or another master/output trim. A final trim is for small residuals after block gain staging, not for making a quiet Fuzz or a hot Capture usable.

Check toggles **by claim, not by full matrix** (see `references/tone-tuning-evidence.md`): reuse a baseline render for the same scene/conditions, render a block active vs bypassed only where its toggle can plausibly change level or timbre by more than ~1 LU (drives, filter, high-mix wet effects), and bound small-mix effects and utility blocks from their settings or one spot check. A scene-A result applies only to scene A unless block values, routing, controllers and output match: another scene may have different scene-local bypass values, wet mix, nonlinear drive/compressor state or routing. A Stomp footswitch toggles scene-local bypass, so a block whose default bypassed-scene values are usable matters as much as its default state: keep bypassed-scene drive/filter values musical. Measured scene-A examples on the rev 2 John Mayer Universal saved preset (3 s neck DI; not extrapolated to other scenes): John Mayer Universal clean scenes use Tealbreaker GAIN 5.5 / LEVEL 4.6 instead of the lead 6.57 / 6.53, which gives +2.3 LU at scene A (the +5.9 LU figure belongs to an earlier setting); Halfman OD +3.65 LU, Comp bypass −0.78 LU, low-mix Slap/Delay/Hall within ±0.85 LU, Harmonic Tremolo bypass +1.09 LU. Drives may legitimately act as a lead boost when engaged; keep the jump deliberate and record the measured delta.

- When a block's output sounds worse adjusted (for example, changing a Capture's VOLUME changes how hard the following amp is driven, or raising a Fuzz output changes its saturation), leave that tone-defining control at its best-sounding value and place the level correction in the next neutral stage (an amp's OUTPUT before a linear cab/IR, or another transparent post stage), not in the final output trim.
- When clean and lead branches have very different natural loudness, balance the branches at their own amp OUTPUT stages (per scene or per branch) and keep the final Graphic-9 OUTPUT flat; otherwise a Stomp switch or scene change inherits a master trim that only matched the other branch.
- Measured examples from the 2026-12-20 RHCP John Universal analysis: lowering DS2 Capture VOLUME by 6 dB lowered final output only 0.82 LUFS and moved centroid +70 Hz (bypassing Fuzz Pi in Fuzz Lead made it 2.56 dB RMS louder; changing Fuzz VOLUME 6.5 to 4.0 cost 3.94 dB RMS); the cabinets' +6 dB OUTPUT VOLUME changed A/E output by about 5.8-6.0 dB when reset to 0 dB. Correct these at the block stage that owns the gain, not with per-scene final output trims.

## Loudness balance across and within presets

- **Across presets:** judge loudness by own-DI program loudness, defined in this workflow as the arithmetic mean of integrated LUFS across the reported scene × clip samples. Use at least two representative clips and report the sample count; a one-clip result is a scene check, not a program-level claim. Keep a new preset within about ±0.5 LU of the recorded anchor — currently RHCP John Universal (slot 64) at about −26 LUFS on BlackCat DI (bridge `dyn_medium` 5 s: scene A −26.54, E −26.00; neck `dyn_medium` E −25.77; its rev7 report bridge 4 s spans −26.07…−25.53). A new preset 5–6 LU hotter than the anchor makes slot switching jarring; balance it before final save.
- **Within a preset:** allow small deliberate differences by use and weight — clean scenes ≈ −0.5 LU below the preset mean, edge ≈ mean, leads ≈ +0.5…0.7 LU above; total scene spread within about 1.5 LU (RHCP rev 7 ≈ 0.6 LU; John Mayer Universal rev 3 targets: clean −26.5, edge −26.0, leads −25.3, mean −26.0 LUFS). Rev 3 complete 8-scene × 3-clip measured matrix (`data/renders-mayer/rev3-full-matrix/summary.json`): A −26.60, B −26.52, C −26.58, D −25.48, E −25.34, F −25.33, G −25.26, H −26.41 LUFS; preset mean −25.94, spread 1.34 LU; seven scenes within 0.10 LU of target, D +0.52 LU above its −26.0 target (rev 4-untrimmed + trim linear expectation −25.69), 0 clipped across 24 renders.
- **Trim location:** put the master/scene trim on the Row output Lane Output Control `VOLUME` (model 23000 param 0, −40…+12 dB, wire `(dB+40)/52`, unity 0.7692308; scene-mode via public `qc.set_lane_volume_scenes(row, changes, expected=pointer)` — works through direct USB, CLI and the shared Web session allowlist; mutation snapshots/dirty/lock/session are enforced there). It is post-row (after delay/reverb), nominally dB-linear (integrated LUFS only approximately so under gating) and not owned by any Stomp-toggleable block. Do not use Compressor OUTPUT as a trim: its 0–100 display is non-linear (measured ≈0.29 dB per unit near 47 %, ≈0.45 near 11 %, ≈0.75 near 1 %) and bypassing the compressor on a Stomp switch removes the trim (scene A rose +4.5 dB with the comp bypassed in an earlier Mayer revision). Three-In-One/amp OUTPUT also changes compressor drive when moved, so keep source values and trim after the chain.
- **Verify minimally:** one representative clip per scene checks the trim against its target; because a dB trim is only approximately linear in gated LUFS, expect small residuals and spot-check changed/final scenes. A residual beyond roughly 0.5 LU triggers a recheck of trim and conditions, but can be retained when the user accepts the musical trade-off and the decision is recorded. A worst-case strum render bounds headroom only under the dominance conditions above (same input, routing, nonlinear stages, output and controllers); first establish the hottest candidate from DI evidence or comparison renders. Mayer rev 3 three-clip matrix (24 renders) measured max peak −14.06 dBFS and 0 clipped across all eight scenes, and scene A on bridge open-strum max was −13.41 dBFS / 0 clipped while other rev 3 scenes were not rendered on that clip. RHCP rev 7 peaks ≤ −10 dBFS. Where feasible, keep peak ≤ −6 dBFS, meaning at least 6 dB below 0 dBFS.

## Groundtruth boundary

A parameter called `BLEND` is not automatically a universal clean/dirty knob. For bass overdrive models it commonly expresses the intended clean/processed mix; for utility, pitch, modulation, delay, reverb, cab room mix and compressor mix it has a different signal-flow meaning. The live ModelRepo, Manual category semantics and Factory placement together determine how to use it.


## Model-specific blend evidence

| Control | Catalog range | Required interpretation |
|---|---|---|
| Douglas MT 3K / BDDI / Douglas Vintage MT BLEND | 0-10, no unit | Clean/processed balance is a model-use interpretation. Confirm processing and endpoints with the exact tooltip or audio. |
| Compressor MIX | Model-specific, commonly percent | Parallel compression. Inspect exact model endpoints. |
| Delay/reverb/modulation MIX | Model-specific | Effect blend. Inspect MIX LAW when present. |
| PCOM Default Cabsim ROOM MIX | 0-100%, hidden | Room contribution. Hidden catalog presence alone does not prove a visible control or working host write. |
| Plugin Blend / Transparent Blend BLEND | 0-100% | Inspect SOURCE, input selection, BLEND LEVEL and delay together. |
| Wham MIX / BLEND | Both 0-100% | Read both tooltips to establish their individual signal relationships. |

The SDK parser and cached device-models.json omit XML tooltip attributes. Obtain missing tooltips from raw ModelRepo XML or the device/Cortex Control editor. Record the model/control and actual tooltip before claiming exact semantics.

Factory placement descriptions inherit the raw-evidence limitations in the Factory references. Default scenes, topology and bypass require fresh per-slot exports.

## Manual use by task

Read Input/Output for gain, clipping, routing and phantom-power UI behavior. Inspect live IOSettings and implemented SDK fields for host controls. Read Splitter/Mixer for levels, pans, phase, crossover and merging, then inspect recalled lane controls. Side-chain sources must precede the controlled block, with two side-chain devices per row pair.

Combine compressor/cab Manual semantics with model metadata and runtime parameters. For MIDI check USB/channel/Thru and duplicate-PC settings against CC/PC tables. Tuner CC45 controls visible open/close. Tempo GLOBAL/PRESET host write support requires separate verification. Looper X operations require the documented block/state and CC values. Manual descriptions establish UI and MIDI meanings. Host write claims require an implemented operation with its specific readback or hardware record.
