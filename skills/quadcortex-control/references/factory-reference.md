# Factory preset reference

> Version scope and source status were recorded on 2026-12-20 in [the skill-wide version inventory](version-status.md). Apply its update reminder when a relevant version or source changes.

This file uses only the connected device's **Factory Library** as preset precedent. It does not treat `data/reference-presets/*.json` as factory groundtruth. Those files are user/imported/reference exports and remain useful only when a task explicitly asks for non-factory examples.

## How the factory evidence was collected

The device returned one factory folder:

- folder: `/opt/neuraldsp/Factory Library`
- 256 preset files
- CorOS: 4.2.0, protocol 4.2

The inspection code listed the directory, recalled selected factory slots without saving Factory files, parsed the working `BinaryPreset`, recorded rows/routes/split points/blocks/scene labels/default scene/scene-mode parameter count, then recalled the original user preset and compared it. Raw Factory exports and the matching investigation report are unavailable locally. The SDK hardware report does not document this survey. Structural details below are historical notes awaiting fresh per-slot verification. The directory cache confirms selected names and indices only.

## Selected factory presets (historical unverified notes)

| Factory index | Preset | Historical unverified structural notes |
|---:|---|---|
| 0 | `Brit 2203` | Input row 0 feeds internal row 2; row 2 reaches Multiple. The row-0 chain contains Transpose, Crying Wah, Eltron 30 Capture, Brit Governor, Rodent Drive, Brit 2203, Adaptive Gate and a 412 cab. Row 2 contains Doubler, Volume, Circular Delay, Simple Ping Pong Delay, Room and Looper X. Eight named scenes include `British 2203`, `+MX OD +Doubler`, `+Brit Governor`, `+Rodent Drive`, `Dry Double`, `+MX & Dlys`, `Solo Boost`, `Juicy Low Gain`. |
| 24 | `One Amp Does It All` | A multi-row factory template with a core Brit 2203/cab row, a Multiple effects row containing Parametric-3, Dual Chorus, Low-High Cut, delay and Room, and a third row containing an additional amp/cab path. It has 30 scene-mode parameters and labels such as `Slight Crunch`, `Crunch +Dly`, `+Boost +Dly`, `Dry Crunch`, and `+Dly +Chorus`. |
| 31 | `Dual Amps And Cabs` | Two parallel amp/cab paths: Freeman 100 Rhythm + cab and EV101IIIS Blue + cab, both routed to Multiple. The factory preset uses explicit split/merge geometry `(5,5)` on rows 0 and 2 and scene labels `All In`, `Straight Stereo`, `Upper Cabs`, `Lower Cabs`, `FreeBe Fullstack`, `FreeBe Halfstack`, `EV101 Fullstack`, `EV101 Halfstack`. It has no scene-mode parameters, so the variation is structural/routing-oriented. |
| 33 | `Strat Ambience` | A clean/ambient row with compressor, Brit Blues, US Super Reverb, Tape Delay, Modulated, Graphic-9 and a 2x10 cab, plus a second row with another Super Reverb, delay, Hall, Graphic-9 and a 1x12 cab. This is a useful factory example of effect placement and two ambience paths, not a universal Strat recipe. |
| 34 | `Airy Reverbs` | Poly Octaver, US Twin Vibrato, cab, Vintage Chorus, Tape Delay and Hall on the main row; a second row uses Poly Octaver, Tape Delay, Phaser, Cave and Parametric-8. Scene labels include `Big & Long`, `Two Delays`, `Shimmer`, `Shiny Flanger`, `Oct +One Delay`, `Dirty Thoughts`, `Endless`, `Huge Cave`. |
| 36 | `Nashville Session` | A session-style arrangement with wah, boost, compressor, Brit Blues, Capture Eltron 30, cab, Parametric-8 and Opto Comp on row 0; a second amp/cab/Parametric-8 row; and a dedicated modulation/time-effects row with Vintage Chorus, Vibrato, Tremolo, Room, Digital Delay and Tape Delay. It has named scenes `Slight Push`, `Chorus & Vibrato`, `Comp & Boost`, `Overdrive`, `SOLO Low Crunch`, `More Gain`, `More Saturation`, `Solo Gain`. |
| 37 | `Everything I Need` | Two parallel rows each use an octave or gain foundation, amp, Flangerish, Simple Ping Pong Delay, cab and Cave. One path uses EV101IIIS Red; the other Freeman 100 Rhythm. Scene labels distinguish `Heavy Rhythm`, `Crunch Space oct`, `Lead oct`, `Lead Oct Dry`, `Crunch Dry`, `Crunch Wet`, `Lead`, and `Lead Oct More`. |
| 38 | `Swiss Knife` | A broad utility preset: Opto Comp, Myth Drive, Green 808, Brit Governor, Freeman Clean/Rhythm, cab and Digital Delay on row 0; a separate delay row; and a Multiple modulation/ambience row with Tape Delay, Dual Chorus, Phaser, Digital Delay and Hall. Scenes include `Fat Crunch`, `Solo`, `Crunch +808`, `Epic 80's`, `Clean`, `Clean +808`, `Clean +Blues`, `+Comp +Myth`. |

## Factory patterns worth borrowing

- **Row architecture:** factory presets commonly use row 0 as the main input path, row 2 as a Multiple/ambient/parallel path, and internal row outputs (`16–18`) to feed another row. Treat this as a recurring design pattern, not a requirement.
- **Scene intent:** factory labels are concise musical states: clean/crunch/solo, added boost, added delay, octave, chorus, or full/half-stack. Prefer labels that describe the audible change.
- **Scene-mode parameters:** `One Amp Does It All`, `Airy Reverbs`, `Nashville Session`, and `Swiss Knife` use scene-mode parameters; `Dual Amps And Cabs` relies more on topology and cab arrangement. Use scene parameters for continuous changes and native bypass for discrete blocks.
- **Parallel amps:** `Dual Amps And Cabs` is the clearest factory reference for dual amplifier/cab topology. Copy its structural idea only after checking the target row routing and split control points.
- **Effects rows:** `Strat Ambience`, `Nashville Session`, `Airy Reverbs`, and `Swiss Knife` put modulation/delay/reverb on a separate path or late in the chain. This supports independent wet/dry scene states.
- **Factory Capture precedent:** `Brit 2203` and `Nashville Session` use Capture block model `14000` in the live preset. This historical note suggests factory content may reference a Capture model; it does not identify the asset key or authorize inventing one. Read the live directory before loading any Capture.
- **Cabinet evidence:** these factory presets frequently expose 22 runtime cab parameters. Use the live runtime parameter list and `qc.cab()` rather than assuming the inherited ModelRepo list is complete.

## Selection procedure for a new task

1. Read the live Factory Library directory and select a preset by exact factory index/name.
2. Recall it with `recall_verified('/opt/neuraldsp/Factory Library', index, True)` inside a snapshot/restore bracket.
3. Parse rows, route IDs, split points, model IDs resolved through the live ModelRepo, scene labels, default scene, scene-mode parameters, bypass and stomp data.
4. State which part is being borrowed: topology, block order, scene naming, or effect placement.
5. Build a new recipe with explicit target guitar, monitoring, output, and destination slot. Do not copy factory metadata or assume the factory's raw parameter values transfer.
6. Recall the original user preset and compare the full protobuf before ending the inspection.

## Factory versus other references

The manual is the authority for documented UI semantics and MIDI meanings. The official device list is the authority for published names and release metadata. The live Factory Library is the authority for the factory preset structures on this exact device. The live ModelRepo is the authority for numeric model IDs and parameter metadata. A user preset or an audio render is a useful precedent or measurement, never a factory rule.


Recall changes active working state and can discard unsaved edits. Snapshot first. After inspection use qc.restore(snapshot_path), then compare the original pointer, scene and full unsaved working content. Retain raw recalled protobufs before promoting historical topology, scene or default-scene observations to verified evidence.

Directory identity evidence is data/directories/e808732a47f9418ffbbb.json. All structural descriptions above are historical unverified notes pending raw Factory protobuf exports.
