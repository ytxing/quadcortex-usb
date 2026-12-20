# Virtual Device Presets

> Version scope and source status were recorded on 2026-12-20 in [the skill-wide version inventory](version-status.md). Apply its update reminder when a relevant version or source changes.

## Purpose and documented scope

The CorOS 4.2.0 manual section Virtual Device Presets describes reusable settings for most virtual devices, Global EQ and I/O Settings. Neural Captures, Input, Output, Splitter and Mixer blocks are unsupported. Factory entries provide candidate settings for a model. Their names describe intended use and require listening in the target chain.

The manual says loading can include parameter values, bypass, scene-assigned values, expression assignments and loaded IRs. Scene assignments remain in place. Sidechain SOURCE/TRIGGER settings remain in place. Global EQ and I/O presets apply immediately to global state. User entries support up to 32 per compatible item and names up to 24 characters.

## SDK workflow

```python
from qc_extended import connect_extended, require_content

with connect_extended() as qc:
    source = qc.preset()
    scene = qc.scene()
    snapshot_path = qc.snapshot()
    entries = qc.presets(1093)
    candidates = [e for e in entries if e['is_factory'] and e['name'] == 'Clean']
    if len(candidates) != 1:
        raise RuntimeError('Inspect the live preset list for this model')
    try:
        qc.load_device_preset(0, 5, candidates[0]['id'])
        loaded = qc.preset()
        parameters = qc.params(0, 5)
        # Compare all scene arrays, bypass, assignments and unaffected blocks.
        # Audition before deciding which settings to keep.
    finally:
        qc.restore_working(source, scene)
        require_content(source, qc.preset())
        assert qc.scene() == scene
```

This example requires model 1093 at row 0 column 5. Inspect the working grid before choosing coordinates. IDs are returned strings and are device observations. `load_device_preset(row, column, preset_id)` checks the entry against the target block's model. Its returned parameter dictionary alone does not verify the complete edit. Inspect every stored scene value because `display` can describe scene zero.

Observed 2026-12-20: all 21 `Archetype: John Mayer X` plugin models (amps, cabs, overdrives, compressor, delays, tremolo, reverbs, filter) return only one factory entry, named `Neural DSP® Default`. Query one representative model before iterating all models; for plugin-owned tone precedent, use the on-device plugin preset library instead (`references/tone-tuning-evidence.md`).

For construction, load the chosen module preset before applying final per-scene values, bypass states and expression settings. Compare all eight scenes afterward. Persist retained changes with the enclosing user preset's save and complete recall comparison. The JSON builder currently has no module-preset loading step. Apply it explicitly before final tuning and retain the resulting values.

`save_device_preset(row, column, name, default=False)` creates a reusable module entry. Setting a default affects later device insertion and parameter reset. Saving, default changes, rename and deletion were outside this probe.

## Hardware evidence

On 2026-12-20, CorOS 4.2.0 / protocol 4.2 accepted two Factory module loads in the RHCP working preset. VCA Comp (M), model 5005, loaded Funk Comp, ID 1409. Brit Plexi 100 Normal, model 1093, loaded Clean, ID 604. Both changed the target block. Clean also changed preset bypass data. Scene-mode values changed at the selected scene while other scene values remained stored. Whole-preset restoration, pointer and active-scene comparison passed. Raw before/after protobuf dictionaries are in `data/builds/virtual-device-preset-probe.json` in the workspace.

These probes establish loading and restoration for those two entries. Other models, module-entry saving, global settings presets and sonic results require their own verification.

## Scene and Stomp checks

Assign explicit footswitch labels and latching behavior. Give bypassed drives a useful LEVEL, chorus a useful MIX, and delay useful MIX and FEEDBACK values so Stomp activation produces the intended sound. Keep the existing scene bypass states. Check that amp switching always leaves the intended amp/cab path active. Avoid treating a successful assignment readback as a physical footswitch press test.

Hardware readback sorted Stomp assignments by grid coordinates during full-preset staging. Compare the assignment tuples by coordinates when diagnosing ordering changes, then use the device-returned order for strict saved-preset comparison. On this preset, individual stomp_label updates timed out while full-preset staging preserved both label maps. Inspect readback before retrying an individual label edit.
