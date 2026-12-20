# SDK API map

> Version scope and source status were recorded on 2026-12-20 in [the skill-wide version inventory](version-status.md). Apply its update reminder when a relevant version or source changes.

## Read-only inspection

```python
from quadcortex import DeviceCatalog, connect, connected_devices

print(connected_devices())
print(DeviceCatalog.search("Plexi"))
with connect() as qc:
    qc.status()
    qc.params(0, 3)
    qc.io_settings()
    qc.midi_settings()
    qc.tempo_settings()
    qc.telemetry("CPULoad", seconds=1)
    qc.list_directory(refresh=True)
    qc.read_save_folder()
```

`DeviceCatalog.model("Graphic-9")` intentionally raises because multiple exact models exist. Use the live numeric ID. `qc.params(row, column)` includes runtime parameter count, scene values, dynamic options, catalog metadata, and display conversion where available. A cabinet can have more runtime parameters than the inherited catalog exposes.

`qc.read_save_folder(folder=...)` reads the live, verified 256-slot table of a writable setlist folder (`/media/p4/Presets/My Presets` by default) without editing or saving the preset. Use it, not the cached directory listing, to check whether a save slot is empty. `qc.list_directory(refresh=True)` recovers from a corrupt cache (malformed JSON or shape) by refetching, rejects a malformed device result without overwriting the cache, and compares folder/file identities (not just entry counts) against the previous cache. If cached entries are missing, it confirms with one wider quiet window; a stable smaller/different listing is accepted as a legitimate deletion or replacement, while a richer retry replaces a truncated one. The first refresh with no valid cached snapshot still relies on the device stream ending after its quiet window.

## Plugin preset precedent and scene-mode lane output

```python
# Plugin presets are read-only directory entries; take the exact key from qc.list_directory().
bp, ptr = qc.transport.recall_verified(
    plugin_key="/opt/neuraldsp/Plugins/Archetype: John Mayer X/John Mayer/Gravity Clean.pb")
# Staging a plugin clone through restore_working rewrites oldest/modified version 3.0.0 -> 4.2.0
# and drops the working name (observed 2026-12-20).
# Scene-mode Row Lane Output VOLUME (model 23000 param 0; wire value = (dB + 40) / 52):
from pyquadcortex import db_to_lane_level
qc.set_lane_volume_scenes(
    2, {scene: db_to_lane_level(db) for scene, db in enumerate(dbs)},
    expected=qc.transport.require_setlist_position())
```

`qc.set_lane_volume_scenes(row, changes, expected=pointer)` is the public `ExtendedQuadCortex` proxy for the transport method. It normalizes decimal JSON scene keys, then delegates to the transport so the transport's range validation, expected-pointer check and all-eight-value readback are preserved (confirmed on slot 65, 2026-12-20). It is available directly, through CLI `qc-control set_lane_volume_scenes`, and through the shared Grid Control Web backend `/api/sdk` allowlist. In the Web backend it is a mutation: the backend takes its device lock, validates the session, requires the pre-write snapshot and marks the session dirty. Raw `transport.set_lane_volume_scenes` is not exposed on `RemoteTransport`; use the public proxy. `qc.build()` does not write Lane Output controls: apply scene trims after build and before the final save. The trim is nominally dB-linear, but integrated LUFS is only approximately linear under gating. `references/tone-tuning-evidence.md` records the loudness anchor and trim placement rules.

## Working preset edits

| Need | Python method | CLI action |
|---|---|---|
| Set one parameter | `qc.set(row, column, param, value, scene=None)` | `set` |
| Native scene bypass | `qc.bypass(row, column, scenes)` | `bypass` |
| Choose/default scene | `set_scene`, `set_default_scene` | same actions |
| Label/color/copy scenes | `scene_label`, `copy_scene` | same actions |
| Route/split | `route`, `split` | same actions |
| Cab mic position/distance/pan | `cab` | `cab` |
| Expression assignment | `expression`, `expression_bypass` | same actions |
| Footswitch | `stomp`, `stomp_label` | same actions |
| Tempo/metronome | `tempo`, `set_tempo_param`, `tempo_option` | same actions |
| Restore/snapshot | `snapshot`, `restore` | same actions |

## Save/build and device assets

`qc.save(name, position, folder, overwrite)` saves the current working preset to a checked destination. `qc.build(recipe, position, folder, overwrite)` preflights the recipe, snapshots the working preset, clears/writes the grid, verifies live state, sets default scene A, saves, recalls, and compares the complete saved preset. Capture and IR recipe blocks use exact directory keys; `build` confirms the asset exists before clearing the grid.

```python
with connect() as qc:
    before = qc.snapshot()
    qc.set(0, 3, "GAIN", 2.8)
    qc.save("My Tone", position=120, folder="/media/p4/Presets/My Presets")
```

## Global or external controls

`io_settings()` reads global I/O settings. `io()` edits them. `midi_settings()` edits global MIDI settings. `midi_out` edits preset MIDI Out configuration and requires preset save for persistence. `midi_cc`, numeric-program `midi_pc`, and `looper` send through the 4.2 MIDI backend and require the current MIDI-over-USB/Thru/channel state to permit the operation. `configure_tuner` has an explicit hidden-state opt-in. Global edits do not need preset save and can affect the player's setup immediately.

## Device power command

`qc.power("shutdown" | "reboot" | "standby" | "wake_up")` (CLI action `power`) sends the protocol's `GeneralSettings.power_option` command through the transport. It is local-only: the Web `/api/sdk` allowlist excludes `power`. Shutdown and reboot are not acknowledged by the device; standby keeps the USB session alive and answers reads with `power_option=STANDBY`, and `wake_up` writes `WAKE_UP` (3) to wake a standby unit.

Verified on the recorded CorOS 4.2.0 unit on 2026-12-20 (direct USB, backend disconnected): `reboot` (value 1) made preset reads fail after 6.4 s and removed the device from USB enumeration; the unit re-enumerated after ~87 s with the same preset, pointer and scene and `power_option=WAKE_UP`. `shutdown` (value 0) also made reads fail and removed the device, and it had not re-enumerated after 32 s (unit observed powered off). `standby` (value 2) read back `power_option=STANDBY` within 0.5 s while status reads still returned the same preset and scene; a host `WAKE_UP` write then returned `power_option=WAKE_UP` within 0.5 s with the same preset, pointer and scene. Save working changes first; after `shutdown` the unit needs its physical power button, and a cold boot can take roughly 30 s to re-enumerate plus negotiation time; after `reboot` allow roughly 1.5 minutes before reconnecting. No shutdown CLI example is included because it would power off a connected unit; use this action only when that is the explicit intent.

## Cloud fallback search (HTTPS, no USB)

When local Factory/plugin devices, on-device Captures, and plugin libraries have no suitable candidate, search Cortex Cloud read-only:

```powershell
qc-mcp cloud search --json --category captures --query "BD-2" --page 0
qc-mcp cloud search --json --category presets --query "clean" --page 0
qc-mcp cloud status --verify --json
```

Python: `CloudClient().search(category="captures", query="BD-2", page=0, size=20)` (allowed filters include `captureVersion`, `deviceType`, `instrumentType`, `minGain`, `maxGain`, `featured`; `scope="downloaded"` lists download history). Report each candidate with name, author, metadata and a direct link:

- Capture: `https://cloud.neuraldsp.com/cloud/neural-capture/view/<productId>`
- Preset: `https://cloud.neuraldsp.com/cloud/preset/view/<productId>`
- Download history pages: `https://cloud.neuraldsp.com/cloud/profile/downloaded-captures`, `https://cloud.neuraldsp.com/cloud/profile/downloaded-presets`

Ask the user to download through Cortex Cloud web and then finish the device-side download on the QC or in Cortex Control. `queue_download` / the web Download icon only set `marked_as_download` on the account; they do not put the item on the device. `qc.list_directory(refresh=True)` / `qc-mcp search_directory(..., refresh=True)` only refresh the USB directory readback after the device sync. No supported operation triggers QC-side cloud download; never send raw `CloudProduct`, `ProcessDownloadsQueue`, or `CloudLogin` messages (they caused the QC to go offline on 2026-12-21).

## CLI argument shape

All `qc-control` operations take one JSON object through `--args` or `--args @file.json`:

```powershell
qc-control params --args '{"row":0,"column":3}'
qc-control set --args '{"row":0,"column":3,"param":"GAIN","value":2.8}'
qc-control midi_pc --args '{"slot":"5G","bank_lsb":1,"channel":1,"mini":false}'
qc-control read_save_folder --args '{"folder":"/media/p4/Presets/My Presets"}'
qc-control set_lane_volume_scenes --args '{"row":2,"changes":{"0":0.557308}}'
```

The `qc` command retains official catalog sync/search, status, slots, and the older single-row recipe builder. Use the version-aware `qc-control build`/Python `qc.build` for new multi-row work.

## Save, restore and build semantics

Both save and build require a JSON boolean for overwrite. Use true only for an explicitly authorized occupied destination.

restore(path) restores the snapshot position, working content including unsaved edits, and scene. It leaves the content unsaved. Older snapshots without a complete position must be inspected and repaired before use. Python restore_working(source, scene, position=None) accepts a protobuf object and keeps the current pointer unless position is supplied. It has no CLI action.

midi_pc(slot="5G", bank_lsb=1) computes an address and returns ordered bytes. To send it, call midi_pc(program=38, bank_msb=0, bank_lsb=1, channel=1). The CLI midi_address action also calculates an address without a hardware session.

build replaces blocks, split geometry, row routing, scene labels and default scene. It starts from the current working preset. Preset tempo, global preset volume/pan, MIDI messages and other undeclared metadata remain inherited. Inspect the source before building, especially preset MIDI Out and tempo. A successful report proves the saved content matches that complete constructed working state. The builder sets default scene A and leaves the saved destination selected. If save has been attempted and verification fails, inspect the destination and working state before taking further action.

Full content comparison normalizes the saved file's own name/date/hash and compares every other protobuf field. A matching directory acknowledgement alone does not establish saved content. On CorOS 4.2.0, saving a working preset from a Factory pointer to a writable user slot rewrites `author_name` and `author_id` to the local user and clears `tags`. The save comparison accepts that exception only when the source is a complete Factory pointer and the recalled destination is a complete non-Factory local pointer in another folder, and only in the observed direction: non-empty author strings replaced by non-empty strings, and non-empty Factory tags cleared. Every other field remains strictly compared. Accepted changes are recorded under `allowed_metadata_changes` when the verified save comparison or build comparison accepts them.

restore_working verifies content, scene and target pointer after every path. With position omitted it preserves the starting pointer. At a Factory pointer, a stored Factory preset that matches the source is recalled and accepted only after exact complete-protobuf comparison; if the source differs from stored content, the unsaved source is preserved through `RecallPreset` staging instead. Downloads/plugin paths use their respective keys and have offline coverage only. restore(path) rejects missing/null position before recall or staging.

A verified stored user-preset recall permits saved-file name/date/hash differences through the saved-content comparison. At a Factory target, recall acceptance requires exact content. Snapshot staging permits name/date normalization while requiring the source hash and all other fields. For unsaved content staged at a Factory pointer, `RecallPreset` cannot preserve the preset name: only `name` is normalized in that verification (date/hash and all other fields stay strict), and the verified save path records the loss as `staged_factory_name_lost` when it restores the Factory working state. Final readback rechecks every other field.
