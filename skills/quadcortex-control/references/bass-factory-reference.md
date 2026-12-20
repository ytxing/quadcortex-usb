Evidence status: raw Factory preset exports and the matching structural investigation report are unavailable locally. Directory cache confirms selected names and indices. Structural descriptions below are historical notes requiring fresh per-slot verification.

# Bass Factory preset reference

> Version scope and source status were recorded on 2026-12-20 in [the skill-wide version inventory](version-status.md). Apply its update reminder when a relevant version or source changes.

This reference uses only the connected device's `/opt/neuraldsp/Factory Library` on CorOS 4.2.0. The directory contains 256 factory files; 26 names contain bass (case-insensitive), and 49 directory records have instrument=2. The selected samples below come from historical survey notes. Their recalled structures and original-state restoration have no retained raw evidence. Reverify each structure before use.

## Representative bass presets

| Index | Factory preset | Historical unverified structure and candidate use |
|---:|---|---|
| 16 | `Bass FlipTop 6464` | Single row to Multiple: Bass Wah, 1176-style compressor, Darkglass-style Vintage Microtubes drive, Eltron 30 Capture, Amped Flip-Top 6464, 8x10 cab, Poly Octaver and Room. Scenes separate `+87 Comp`, `+Comp +VMT`, `+Comp +BassOD`, `FlipTop +Octaver`, and combinations. Useful as a complete clean-to-driven vintage bass foundation. |
| 19 | `Brit Bass 50 Normal` | Bass Wah → VCA Comp → SD1-style drive → Eltron 30 Capture → Brit Bass 50 Normal → 8x10 cab → Eltron 30 Capture → Room. Scenes add Super1 and PSA-style layers. Useful for a compact amp/drive chain with explicit scene additions. |
| 21 | `California Bass 400` | Bass Wah → Opto Comp → Vintage Microtubes → Eltron 30 Capture → CA 400+ Ch1 → 8x10 cab → Dual Chorus → Room. Scenes distinguish clean, compressor, drive, chorus and big overdrive. Useful for a clean/chorused/overdriven bass scene family. |
| 78 | `JayMP Bass` | Row 0 uses Brit Governor, Parametric-8, Brit Bass Normal/Bright; row 2 uses Brit Bass Patch, cab, Digital Delay and Room with split `(4,5)`; row 3 carries a second cab. It has 13 scene-mode parameters and scenes such as `Edge Of Breakup`, `Add Delay`, `Add Gvnr`, and `Patched Med Gain`. Useful for a multi-row bass rig with scene-continuous amp/EQ changes. |
| 193 | `Brut Bass` | Row 0 uses Bass Wah, 1176-style comp, Amped Super Valve, Low-High Cut and Graphic-9; row 1 contains Darkglass-style drive, Low-High Cut and delay. Split `(2,6)` is used on row 0. Scenes are `Solid Drive`, `Subby Lows`, `Compressed Clean`, `Delay Lead`. Useful for separating clean low-end shaping from a dirty/lead path. |
| 204 | `SuperMegaMassiveBass` | Four-row architecture. Rows 0/1/3 carry different compressor, Parametric-3, Darkglass-style drive, amp and cab chains; row 2 carries VCA compression to Multiple. Scene labels select `HI`, `MID`, `LOW`, `ALL low gain`, `ALL high gain`, and pairings. Useful as a frequency-band/amp-voice architecture. Use the full structure when the device accepts it; simplify only if the device reports an actual compiler/DSP failure, clipping, or unstable readback. |
| 220–223 | `Snakehair Bassmix 1–4` | Several bassmix variants use Eltron 30 Capture, 8x10 cab and one or two Parametric-8 blocks, with split/merge around columns 2–5. Variants add Adaptive Gate, SD1-style drive or delay. Useful as a repeatable bass mix template: amp/cab plus explicit corrective EQ and optional gate/drive path. |
| 228 | `The Bass Tolls` | Russian Big Muff-style fuzz → Bass Wah → CA 400+ Ch2 → 8x10 cab → Parametric-8. Scenes `Ride The Light` and `Cliff Solo`. Useful for fuzz bass where the amp/cab and final Parametric-8 remain stable while the scene changes the role. |
| 229 | `Duff Bass` | G800K amp → 8x10 cab → Parametric-8 → VCA Comp, with a separate Dual Chorus row. Scenes `Normal`, `Enhanced`, `Chorus OFF`. Useful for a minimal main chain with a separate chorus path and a deliberately small scene map. |
| 231 | `Triple Bass` | Three bass paths: row 0 uses 1176/Opto compression, Poly Octaver, Amped Super Valve, 8x10 and Parametric-8; row 1 uses compression, SD1-style drive and Parametric-8; row 3 uses compression, Exotic boost, Eltron 30 Capture, Bassman-style 4x10, Low-High Cut, Parametric-8 and Dual Chorus. Useful as a three-voice bass template. Use the available rows when they improve the sound; keep an explicit output plan and simplify only after an actual device capacity or stability failure. |

## Bass-specific practices inferred from Factory Library

- **Start with compression and a stable cab.** Most bass factory chains include an 1176-style, Opto, VCA, or Jewel compressor and a dedicated bass cab such as the 8x10 or Bassman 4x10. This is a recurring factory pattern, not a required signal chain.
- **Keep low-end paths deliberate.** `Brut Bass`, `Snakehair Bassmix`, and `SuperMegaMassiveBass` show explicit Low-High Cut or Parametric-EQ blocks. Use them to control sub/low-mid accumulation after choosing the amp/cab, and measure the actual instrument rather than copying values.
- **Use a parallel dirty path when preserving fundamentals matters.** Darkglass-style drive, fuzz, SD1-style drive and amp/cab variants are placed on separate rows or scene additions in several presets. Preserve a clean/low-end path and blend the driven path only when the monitoring setup supports it.
- **Treat octave and synth-like effects as special paths.** `Bass FlipTop 6464` and `Triple Bass` place Poly Octaver in a structured chain. Check tracking and low-frequency phase in the actual rig before making it a default scene.
- **Use scenes for musical roles.** Factory labels describe the bass change directly: `Subby Lows`, `Compressed Clean`, `Delay Lead`, `Normal`, `Enhanced`, `Chorus OFF`, `ALL low gain`, and `ALL high gain`. Adopt this vocabulary when it matches the player's intent.
- **Do not assume instrument metadata is a control guarantee.** The directory marks most selected bass files as bass instrument, but the live preset protobuf does not expose a universal `instrument` field in the same way. Use the directory record for catalog context and the recalled preset for structure.
- **Bass cab runtime state is large.** The selected bass factory presets commonly expose 22 cab runtime parameters. Use `qc.params()` and `qc.cab()` against the live block; do not infer mic positions from a factory name.
- **Capture references need keys.** Several factory bass presets contain Capture block model `14000` (`Eltron 30`). That is a block type, not a portable Capture file identity. Resolve and validate the exact live directory key before loading it in a new recipe.

## Bass selection procedure

1. Read the Factory Library directory and filter exact names/indices; do not use user/imported JSON as factory evidence.
2. Recall a bass preset read-only inside a snapshot/restore bracket.
3. Parse amp, cab, compressor, drive, EQ, octave, row routes, split points, scene labels, scene-mode parameters and bypass.
4. Borrow one dimension at a time: clean foundation, driven layer, EQ strategy, row topology, or scene vocabulary.
5. Build a new bass recipe with the actual instrument, pickup/output, monitoring, and destination slot specified. Recalculate raw/display values through the live ModelRepo.
6. Verify live state, save/recall if requested, then restore the original preset and compare complete content.

These are Factory Library precedents observed on one CorOS 4.2.0 unit. Use the available rows and DSP when the unit accepts the design; only reduce the structure after an actual compiler/DSP, clipping, or stability failure. They are not claims about ideal bass tone, all firmware versions, or every Quad Cortex model.



Recall changes active working state and can discard unsaved edits. Snapshot first. After inspection use qc.restore(snapshot_path), then compare the original pointer, scene and full unsaved working content. Retain raw recalled protobufs before promoting historical topology, scene or default-scene observations to verified evidence.
