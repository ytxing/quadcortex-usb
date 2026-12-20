# Quad Cortex USB Python SDK

This project provides a Python API and command-line tools for reading and editing a Quad Cortex over direct USB HID. The version-aware extension targets CorOS 4.2.0. Existing recipe building, audio rendering, model catalog snapshots, and verified save/recall tools remain available.

The API distinguishes working-preset edits from device-global settings. Preset edits affect the current working preset until saved. MIDI and I/O settings are global and can persist immediately. A `save` writes the current working preset to a device slot; `build` verifies the live grid, saves to the requested slot, then recalls and verifies it. Device writes are not automatic when entering the context manager.

## Install

Use Python 3.11 or later. From this checkout:

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -e .
```

Install audio rendering support with `python -m pip install -e ".[audio]"` when needed.

Windows needs a working HIDAPI native driver/DLL; Linux/macOS need the platform's HIDAPI access permissions. On Windows, the SDK uses a verified shared HID handle beside Cortex Control when one QC is connected. With multiple QCs connected, close Cortex Control and select a device ID. One local project lock serializes its own sessions, but cannot lock out unrelated applications.

## Python API

```python
from quadcortex import DeviceCatalog, connect, connected_devices

print(connected_devices())
print([m["name"] for m in DeviceCatalog.search("Plexi")])

with connect() as qc:
    print(qc.status())
    print(qc.params(row=0, column=3))
            # Work stays in the active preset until explicitly saved.
    qc.set(row=0, column=3, param="GAIN", value=2.8)
    qc.set_scene(scene=2)
    qc.bypass(row=0, column=4,
              scenes=[True, True, False, True, True, True, False, True])
    # Use an empty slot after checking qc.slots() / the device directory.
    # qc.save(name="My Tone", position=120, folder="/media/p4/Presets/My Presets")
```

`value` is in the model catalog's display units. Use `{"raw": 0.5}` when the device publishes only a normalized wire value, `{"text": "..."}` for an exact string option, or `{"int": 1}` for an integer parameter. Coordinates and scene indexes are zero-based. `DeviceCatalog.model("Graphic-9")` raises on an ambiguous name; use its numeric ID.

The client also exposes `route`, `split`, `cab`, `expression`, `expression_bypass`, `scene_label`, `copy_scene`, `mode`, `tuner`, `configure_tuner`, `tempo_settings`, `tempo_option`, `io_settings`, `io`, `global_eq`, `stomp`, `midi_settings`, `midi_out`, `midi_cc`, `midi_pc`, `looper`, `telemetry`, `assets`, `list_directory`, `snapshot`, `restore`, and `build`. Build recipes can select factory/plugin models and on-device Capture/IR assets by their directory keys; the builder checks that assets exist before it clears the working grid. Tuner preferences are read-only by default because host Tuner writes can leave an invisible tuner session active; an explicit `configure_tuner(..., allow_hidden_engaged_state=True)` also requires closing the tuner on the device. Read each method's docstring and consult `docs/function-coverage-4.2.0.md` for limitations and verification status. Commands that alter global I/O or MIDI configuration are immediate global edits; `save` is unnecessary for those.

## Command line

```powershell
qc-control devices
qc-control models --args '{"query":"Plexi"}'
qc-control status
qc-control params --args '{"row":0,"column":3}'
qc-control set --args '{"row":0,"column":3,"param":"GAIN","value":2.8}'
qc-control midi_address --args '{"slot":"5G","setlist":1,"channel":1,"mini":false}'
qc status --offline
qc --offline search "Graphic-9"
```

`qc-control` takes one JSON object using `--args`; an `@path.json` value reads arguments from a file. `qc` exposes catalog, build and status commands; run `python qc_render.py --help` for the standalone audio renderer. `qc-control devices`, `models`, `convert`, and `midi_address` do not open the USB session.

For example, query block parameters with `qc-control params --args '{"row":0,"column":3}'`; edit a parameter with `qc-control set --args '{"row":0,"column":3,"param":"GAIN","value":2.8}'`; assign a scene bypass with `qc-control bypass --args '{"row":0,"column":5,"scenes":[true,true,false,true,true,true,false,true]}'`. Review any saved recipe and destination slot before calling `build`.

## Verification

The connected CorOS 4.2.0 unit passed a complete 16-case hardware acceptance run and a focused 9-case regression run covering Factory-to-user build saves, exact Factory restoration, and failure-safe cleanup. Thirty-nine offline regression tests pass. See [the hardware verification record](docs/hardware-verification.md) for the exact tested operations, restoration evidence, fixes and untested areas. This establishes USB control/storage behavior; audio quality and power-cycle persistence were not tested.

Run offline checks with `python -m unittest discover -s tests -v`. Unit tests cover validation, model conversion, the 4.2 MIDI field layout, multi-row recipe preflight, live-state comparison, the narrow Factory-to-user metadata exception, Factory-pointer restore, and save/recall failure handling. Fake transport tests do not establish hardware support. The checked-in manual and function coverage record separate the features that were measured on the connected CorOS 4.2.0 unit from features only confirmed by source inspection or offline tests.

`docs/quad-cortex-manual-4.2.0.md` is the local manual copy. The neural DSP official device list is cached at `data/official-devices.json`; refresh with `qc sync`. Refreshing requires network access. This list catalogs published device/model names; it does not replace CorOS ModelRepo metadata supplied by the unit over USB.

## Agent skill

The reviewed skill is included in `skills/quadcortex-control`. Copy this directory to `~/.codex/skills/quadcortex-control` for Codex or `~/.agents/skills/quadcortex-control` for OpenCode. Open the SDK project as the working directory so its Python modules, data and documentation are available.
