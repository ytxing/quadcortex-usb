# Groundtruth hierarchy

> Version scope and source status were recorded on 2026-12-20; the official plugin pages row was added 2026-12-21, in [the skill-wide version inventory](version-status.md). Apply its update reminder when a relevant version or source changes.

Use the source that answers the question. Keep these layers separate.

| Layer | Local source | Establishes | Does not establish |
|---|---|---|---|
| Product behavior | `docs/quad-cortex-manual-4.2.0.md` | UI meaning, documented ranges, MIDI CC meanings, routing concepts, safety/user steps | That this exact firmware accepts a host write |
| Published catalog | `data/official-devices.json`, refreshed by `qc sync` | Neural DSP published model/plugin/capture names, categories, CorOS listing metadata | The numeric hash, runtime parameters, or availability on this device |
| Official plugin pages | `https://neuraldsp.com/plugins/...`, summarized in `references/plugin-devices-reference.md` (fetched 2026-12-21) | Official plugin taglines, feature descriptions, compatibility statements and published device requirements | Exact live ModelRepo IDs/parameters or whether the user owns/unlocked a plugin |
| Live device catalog | `ModelRepo` loaded by `connect_extended()` and cached in `data/device-models.json` | Current numeric IDs, inherited parameter names/ranges/skews, factory/plugin status, current CorOS | That a parameter sounds right or that every UI workflow is writable |
| Live directory | `qc.list_directory(refresh=True)` / transport `File READ` | Existing preset, Capture, and IR files and their exact keys/names | That a key can be used on another unit or that an asset sounds appropriate |
| Preset precedent | `data/reference-presets/*.json`, backups, build reports | How existing presets actually use blocks, routes, scene modes, bypass, tempo, and default scenes | Official intent, safety, or universal best practice |
| Hardware evidence | `data/hardware-verification/*/report.json`, `data/bypass-probe.json`, fresh readback | What this unit accepted and what was restored at a particular time | Behavior after power cycle, other firmware, audio quality, or other devices |
| Own-DI render measurement | `data/renders-*/`, `data/renders-mayer/`, measurement scripts and `references/tone-tuning-evidence.md` | Measured loudness (LUFS/RMS/peak/clipping/crest) and spectrum (centroid/band shares) of a specific recipe, DI clip, guitar and firmware | Subjective sound quality, listening preference, or a universal loudness target for other guitars/rigs; render evidence covers only the clips actually rendered |
| Cortex Cloud public catalogue | `qc-mcp` `CloudClient` HTTPS search/product details (`cloud.neuraldsp.com`, `cloud-api.neuraldsp.com`) | Public capture/preset names, authors, metadata, download state/history and direct product links | That the item is on the device or usable: web/queue download only marks `marked_as_download`; device-side download via QC/Cortex Control must complete and be verified in the live directory |

## Reconciliation rules

- If the manual says a control exists but a live write has no readback, report “documented, host write unverified.”
- If the live ModelRepo differs from the official list, use the live numeric ID for control and preserve the official name as a published reference.
- If a preset uses a route or model, call it “observed precedent,” not “required.”
- If a build report passes, scope it to that recipe, slot, firmware, and device. Do not generalize to all presets.
- If a saved directory timestamp is newer than the save acknowledgement, compare the recalled full preset. Name/key equality alone is insufficient.
- On CorOS 4.2.0, a Factory-pointer working preset saved into a user slot may rewrite `author_name`/`author_id` and clear `tags`; only that recorded direction and shape is exempt, all other fields stay strict. `RecallPreset` staging of differing unsaved Factory content loses only the preset name.

## Refresh/check commands

```powershell
qc --offline search "Graphic-9"
qc sync
qc-control devices
qc-control status
qc-control list_directory --args '{"refresh":true}'
python -m unittest discover -s tests -v
```

The cached official list currently contains 703 records. The live device used by the project reported CorOS 4.2.0, protocol 4.2, and 651 ModelRepo models in the recorded refresh. Treat those counts as dated observations, not constants.
