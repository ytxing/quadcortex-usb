"""Direct USB access and local snapshots for the connected Quad Cortex."""

import dataclasses
import os
import time
from contextlib import contextmanager

from qc_catalog import DATA, ROOT, digest, match_models, now, read_json, write_json

_dll_directory = None


def load_library():
    global _dll_directory
    if os.name == "nt" and _dll_directory is None:
        native = ROOT / ".venv" / "hidapi-native" / "x64"
        if not native.exists():
            native = ROOT / "quadcortex" / "native"
        if native.exists():
            _dll_directory = os.add_dll_directory(str(native))
    import pyquadcortex
    return pyquadcortex


@contextmanager
def device_lock():
    """Serialize both USB backends against the same physical connection."""
    lock_path = ROOT / ".qc.lock" if (ROOT / "pyproject.toml").exists() else DATA / ".qc.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            if os.fstat(lock.fileno()).st_size == 0:
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as error:
                raise RuntimeError("Another local tool session is using the Quad Cortex") from error
        else:
            import fcntl
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as error:
                raise RuntimeError("Another local tool session is using the Quad Cortex") from error
        try:
            yield
        finally:
            if os.name == "nt":
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


@contextmanager
def connection():
    with device_lock():
        library = load_library()
        with library.connect() as device:
            yield device


def refresh_device(device, official):
    version = device.version()
    models = [dataclasses.asdict(model) | {"is_factory": model.is_factory}
              for model in device.catalog]
    snapshot = {
        "schema_version": 1,
        "checked_at": now(),
        "coros": version.zenos_git_hash,
        "app_firmware": version.app_fw_version,
        "device_name": version.custom_name,
        "models_sha256": digest(models),
        "models": models,
    }
    previous = read_json(DATA / "device-models.json")
    changed = previous is None or (previous["coros"], previous["models_sha256"]) != (
        snapshot["coros"], snapshot["models_sha256"])
    if changed:
        write_json(DATA / "device-history" / f"{snapshot['coros']}-{snapshot['models_sha256'][:12]}.json", snapshot)
    write_json(DATA / "device-models.json", snapshot)
    write_json(DATA / "device-mappings.json", {
        "checked_at": now(), "coros": snapshot["coros"],
        "official_sha256": official["content_sha256"],
        "models": match_models(models, official),
    })
    print(f"USB catalog {'updated' if changed else 'unchanged'} | CorOS {snapshot['coros']} | {len(models)} models", flush=True)
    return snapshot


def current_summary(device):
    library = load_library()
    preset = device.read_current_preset()
    scene = device.active_scene()
    return {
        "preset": preset.name,
        "scene": scene.name,
        "chains": [{"row": row + 1, "input": chain.in_portid, "output": chain.out_portid}
                   for row, chain in enumerate(preset.chains)],
        "blocks": [{"row": block.row + 1, "column": block.column + 1,
                    "model_id": block.model_id, "name": device.catalog[block.model_id].name}
                   for block in library.blocks(preset)],
    }


def list_slots(device):
    library = load_library()
    for attempt in range(3):
        try:
            entries = device.list_presets(library.Setlist.USER, timeout=20, include_empty=True)
        except TimeoutError:
            if attempt == 2:
                raise
            continue
        if len(entries) != 256 or {entry.index for entry in entries} != set(range(256)):
            raise RuntimeError("Could not verify the full user slot map")
        return entries


def save_verified(device, position, name, scene):
    library = load_library()
    actual = device.save_current_preset(library.Setlist.USER, position, name,
                                         instrument=library.Instrument.GUITAR,
                                         default_scene=scene, confirm=True)
    if actual is None:
        raise RuntimeError(f"Save result is uncertain at {library.position_to_slot(position)}. Inspect before retrying.")
    return actual


def snapshot_current(device):
    library = load_library()
    preset = device.read_current_preset()
    scene = device.active_scene()
    folder = DATA / "backups" / time.strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "preset.pb").write_bytes(preset.SerializeToString())
    from google.protobuf.json_format import MessageToDict
    write_json(folder / "preset.json", MessageToDict(preset, preserving_proto_field_name=True))
    metadata = {"created_at": now(), "preset": preset.name, "scene": scene.name,
                "coros": device.version().zenos_git_hash,
                "note": "Binary and JSON are diagnostic snapshots. The device Save As slot is the recallable backup."}
    write_json(folder / "metadata.json", metadata)
    return folder, metadata, scene


def choose_model(catalog, name):
    matches = [model for model in catalog
               if model.name.casefold() == name.casefold() and model.is_factory and not model.superseded]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one current factory model named {name!r}, found {len(matches)}")
    return matches[0]
