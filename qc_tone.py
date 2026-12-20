"""Build a tone recipe on the connected Quad Cortex, save it to an empty slot, and verify it."""

import time

from qc_bypass import set_scene_bypass
from qc_catalog import DATA, ROOT, now, write_json
from qc_device import (choose_model, current_summary, list_slots, load_library,
                       save_verified, snapshot_current)

SCENES = 8
COLUMNS = 8
ROWS = 4


def _scene_names(recipe):
    names = [scene["name"] if isinstance(scene, dict) else str(scene) for scene in recipe["scenes"]]
    if len(names) != SCENES or any(not name.strip() or len(name) > 20 for name in names):
        raise ValueError("A recipe needs exactly 8 scene names of 1-20 characters")
    return names


def _prepare_value(spec, value):
    """Return the wire-normalised target for a recipe value.

    Plain numbers are in the parameter's real units, converted with the catalog range.
    ``{"raw": 0..1}`` is written as the wire-normalised value directly, for knobs whose
    firmware taper does not follow the catalog's linear dB scale (the utility Gain LEVEL
    and amp OUTPUT controls measured on CorOS 4.2.0: 0.5 is unity, the taper is nonlinear).
    """
    if isinstance(value, dict):
        if set(value) != {"raw"}:
            raise ValueError(f"{spec.name}: object values must be {{'raw': 0..1}}")
        raw = float(value["raw"])
        if not 0.0 <= raw <= 1.0:
            raise ValueError(f"{spec.name}: raw value {raw} is outside 0..1")
        return {"kind": "raw", "target": raw, "raw": raw}
    real = float(value)
    return {"kind": "real", "target": spec.to_normalized(real), "real": real}


def _prepare_blocks(device, recipe):
    """Resolve recipe models and validate every parameter before touching the device."""
    blocks = []
    for entry in recipe["blocks"]:
        model = choose_model(device.catalog, entry["model"])
        params = []
        for name, value in (entry.get("params") or {}).items():
            spec = model.parameter(name)
            params.append({"spec": spec, "prepared": _prepare_value(spec, value)})
        bypass = entry.get("bypass")
        if bypass is not None:
            if len(bypass) != SCENES or any(type(flag) is not bool for flag in bypass):
                raise ValueError(f"Block {model.name} bypass must be {SCENES} booleans (True = bypassed)")
            bypass = list(bypass)
        blocks.append({"column": int(entry["column"]), "model": model, "params": params, "bypass": bypass})
    columns = [block["column"] for block in blocks]
    if len(set(columns)) != len(columns) or any(not 0 <= column < COLUMNS for column in columns):
        raise ValueError(f"Recipe columns must be unique grid columns 0..{COLUMNS - 1}")
    by_column = {block["column"]: block for block in blocks}
    scene_params = []
    for entry in recipe.get("scene_parameters", []):
        column = int(entry["column"])
        if column not in by_column:
            raise ValueError(f"Scene parameter {entry['param']!r} targets empty column {column}")
        block = by_column[column]
        spec = block["model"].parameter(entry["param"])
        values = [_prepare_value(spec, value) for value in entry["values"]]
        if len(values) != SCENES:
            raise ValueError(f"Scene parameter {spec.name!r} needs {SCENES} values")
        scene_params.append({"column": column, "model": block["model"], "spec": spec, "values": values})
    return blocks, scene_params


def _tolerance(spec):
    return (0.6 / spec.steps if spec.steps else 0.0) + 1e-3


def _close(spec, target, stored):
    return stored is not None and abs(stored - target) <= _tolerance(spec)


def _reported(spec, prepared, stored):
    if stored is None or not isinstance(stored, float):
        return stored
    if prepared["kind"] == "real":
        return round(spec.to_real(stored), 4)
    return round(stored, 6)


def _inspect_preset(library, preset, blocks, scene_params, scene_names, check_default_scene):
    """Compare a live or stored BinaryPreset against the prepared recipe."""
    problems = []
    expected_cells = {(0, block["column"]): block["model"].id for block in blocks}
    actual_cells = {(block.row, block.column): block.model_id for block in library.blocks(preset)}
    if actual_cells != expected_cells:
        problems.append(f"Blocks differ: expected {sorted(expected_cells.items())}, got {sorted(actual_cells.items())}")
    if len(preset.chains) != ROWS:
        problems.append(f"Expected {ROWS} chains, got {len(preset.chains)}")
    else:
        top = preset.chains[0]
        if top.in_portid != int(library.Input.INPUT_1) or top.out_portid != int(library.Output.MULTIPLE):
            problems.append(f"Row 1 routing is in={top.in_portid} out={top.out_portid}, "
                            "expected INPUT_1/MULTIPLE")
        for row in range(1, ROWS):
            chain = preset.chains[row]
            if chain.in_portid or chain.out_portid:
                problems.append(f"Row {row + 1} is routed in={chain.in_portid} out={chain.out_portid}, expected empty")
    if library.splits(preset):
        problems.append(f"Preset still has split paths: {library.splits(preset)}")
    labels = list(preset.scene_labels)
    if labels != scene_names:
        problems.append(f"Scene labels differ: {labels}")
    if check_default_scene and int(preset.default_scene) != 0:
        problems.append(f"Default scene is {preset.default_scene}, expected 0 ({scene_names[0]!r})")

    scene_keys = {(entry["column"], entry["spec"].index) for entry in scene_params}
    detail = []
    for block in blocks:
        model = block["model"]
        bypass = library.bypass_state(preset, 0, block["column"])
        if block["bypass"] is None:
            if bypass.scene_mode or any(bypass.scenes):
                problems.append(f"{model.name} at column {block['column']} has unexpected bypass {bypass}")
        elif not bypass.scene_mode or tuple(bypass.scenes) != tuple(block["bypass"]):
            problems.append(f"{model.name} at column {block['column']} bypass differs: "
                            f"expected scene_mode=True {block['bypass']}, got {bypass}")
        param_details = []
        for item in block["params"]:
            spec, prepared = item["spec"], item["prepared"]
            if (block["column"], spec.index) in scene_keys:
                continue
            state = library.param_state(preset, 0, block["column"], spec.index)
            stored = state.values[0] if state.values else None
            if state.scene_mode or not _close(spec, prepared["target"], stored):
                problems.append(f"{model.name}.{spec.name} at column {block['column']}: expected {prepared}, "
                                f"stored scene_mode={state.scene_mode} values={state.values[:2]}")
            param_details.append({"param": spec.name, "kind": prepared["kind"],
                                  "expected_raw": round(prepared["target"], 5),
                                  "stored": _reported(spec, prepared, stored),
                                  "scene_mode": state.scene_mode})
        detail.append({"column": block["column"], "model_id": model.id, "model": model.name,
                       "bypass_scene_mode": bool(bypass.scene_mode), "bypass": list(bypass.scenes),
                       "params": param_details})

    scene_detail = []
    for entry in scene_params:
        spec = entry["spec"]
        state = library.param_state(preset, 0, entry["column"], spec.index)
        values = list(state.values[:SCENES])
        targets = [item["target"] for item in entry["values"]]
        if len(values) != SCENES or not state.scene_mode or not all(
                _close(spec, target, stored) for target, stored in zip(targets, values)):
            problems.append(f"{entry['model'].name}.{spec.name} scenes at column {entry['column']}: "
                            f"expected targets {targets}, stored scene_mode={state.scene_mode} values={values}")
        scene_detail.append({"column": entry["column"], "model": entry["model"].name, "param": spec.name,
                             "kind": entry["values"][0]["kind"], "scene_mode": bool(state.scene_mode),
                             "expected_raw": [round(target, 5) for target in targets],
                             "stored": [_reported(spec, item, value)
                                        for item, value in zip(entry["values"], values)]})
    return problems, {"blocks": detail, "scene_parameters": scene_detail}


def _write_value(device, row, column, model, spec, prepared, scene=None, promote=True):
    if prepared["kind"] == "raw":
        device.set_param(row=row, column=column, param_index=spec.index, value=prepared["raw"],
                         scene=scene, promote=promote)
    else:
        device.set_param(row=row, column=column, param=spec.name, model=model, real=prepared["real"],
                         scene=scene, promote=promote)


def _read_live(device, timeout=15.0):
    """Read the live grid, retrying the occasional dropped READ push."""
    for attempt in range(3):
        try:
            return device.read_current_preset(timeout=timeout)
        except TimeoutError:
            if attempt == 2:
                raise


def _wait_for_preset(device, check, timeout=15.0, interval=0.5):
    deadline = time.monotonic() + timeout
    while True:
        try:
            preset = _read_live(device)
        except TimeoutError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(interval)
            continue
        problems, report = check(preset)
        if not problems or time.monotonic() >= deadline:
            return preset, problems, report
        time.sleep(interval)


def _choose_slot(library, entries, requested, overwrite=False, expected_name=""):
    occupied = {entry.index: entry.name for entry in entries if entry.name}
    if requested:
        position = library.slot_to_position(requested)
        if position in occupied:
            if not overwrite or occupied[position] != expected_name:
                raise RuntimeError(f"Slot {requested} already holds {occupied[position]!r}; "
                                   "pick an empty slot or pass --overwrite with the same recipe name")
    else:
        position = next((entry.index for entry in entries if not entry.name), None)
        if position is None:
            raise RuntimeError("My Presets has no empty slot")
    return position, library.position_to_slot(position)


def build_tone(device, recipe, slot=None, overwrite=False):
    library = load_library()
    scene_names = _scene_names(recipe)
    blocks, scene_params = _prepare_blocks(device, recipe)
    position, slot_name = _choose_slot(library, list_slots(device), slot, overwrite, recipe["name"])

    for attempt in range(3):
        try:
            folder, metadata, _ = snapshot_current(device)
            break
        except TimeoutError:
            if attempt == 2:
                raise
    print(f"Backed up current preset {metadata['preset']!r} -> {folder.relative_to(ROOT)}", flush=True)

    current = _read_live(device)
    for split in library.splits(current):
        device.clear_split(split.row)
    for block in library.blocks(current):
        device.remove_block(block.row, block.column)
    for assignment in library.stomp_assignments(current):
        device.clear_stomp_assignment(assignment.row, assignment.column)
    _, problems, _ = _wait_for_preset(device, lambda p: (
        ["Grid did not clear"] if library.blocks(p) or library.splits(p) else [], None), timeout=10)
    if problems:
        raise RuntimeError("Could not clear the live grid: " + "; ".join(problems))
    print("Cleared the live grid", flush=True)

    device.set_chain_input(0, int(library.Input.INPUT_1))
    device.set_chain_output(0, int(library.Output.MULTIPLE))

    for block in blocks:
        device.set_block(0, block["column"], block["model"])
        print(f"Placed {block['model'].name} at row 1 column {block['column'] + 1}", flush=True)

    for block in blocks:
        for item in block["params"]:
            _write_value(device, 0, block["column"], block["model"], item["spec"], item["prepared"])

    for index, name in enumerate(scene_names):
        device.set_scene_label(index, name)

    for entry in scene_params:
        for index, prepared in enumerate(entry["values"]):
            _write_value(device, 0, entry["column"], entry["model"], entry["spec"], prepared,
                         scene=library.Scene(index), promote=(index == 0))

    for block in blocks:
        if block["bypass"] is not None:
            set_scene_bypass(device, 0, block["column"], block["bypass"])
            print(f"Assigned scene bypass to {block['model'].name} at column {block['column'] + 1}: "
                  f"{block['bypass']}", flush=True)

    _, problems, live_report = _wait_for_preset(device, lambda p: _inspect_preset(
        library, p, blocks, scene_params, scene_names, check_default_scene=False))
    if problems:
        raise RuntimeError("Live grid does not match the recipe before saving: " + "; ".join(problems))

    actual_name = save_verified(device, position, recipe["name"], library.Scene.A)
    print(f"Saved as {actual_name!r} at {slot_name}", flush=True)

    stored = device.read_preset(library.Setlist.USER, position, timeout=60)
    problems, report = _inspect_preset(library, stored, blocks, scene_params, scene_names,
                                       check_default_scene=True)
    if stored.name != actual_name:
        problems.append(f"Stored name {stored.name!r} differs from the save result {actual_name!r}")
    report.update({
        "built_at": now(),
        "revision": recipe.get("revision"),
        "slot": slot_name,
        "position": position,
        "name": stored.name,
        "default_scene": scene_names[int(stored.default_scene)] if 0 <= int(stored.default_scene) < SCENES
        else int(stored.default_scene),
        "scenes": scene_names,
        "backup_dir": str(folder.relative_to(ROOT)),
        "live_check_before_save": "passed",
        "problems": problems,
    })
    report_path = DATA / "builds" / f"{recipe.get('id', 'tone')}-{slot_name}.json"
    write_json(report_path, report)
    write_json(DATA / "current-state.json", current_summary(device))
    if problems:
        raise RuntimeError(f"Saved preset at {slot_name} failed verification: " + "; ".join(problems))
    print(f"Verified stored preset {stored.name!r} at {slot_name}: {len(blocks)} blocks, "
          f"{len(scene_params)} scene-following parameters, {len(scene_names)} scene labels", flush=True)
    return report
