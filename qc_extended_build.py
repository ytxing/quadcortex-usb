"""Multi-row recipes for the version-aware API; coordinates are zero-based."""

import re
import time

from qc_catalog import DATA, now, write_json
from qc_extended import (cell, encode_value, factory_to_user, parameter_index,
                         require_content, resolve_model, same_value, stored_value)


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be an integer {low}..{high}")
    return value


def prepare(recipe):
    """Resolve all model names and values before clearing the working preset."""
    name = recipe.get("name", "")
    if not isinstance(name, str) or not name.strip() or len(name) > 32:
        raise ValueError("name must contain 1..32 characters")
    labels = [s["name"] if isinstance(s, dict) else s for s in recipe.get("scenes", [])]
    if len(labels) != 8 or any(not isinstance(s, str) or not s.strip() or len(s) > 20 for s in labels):
        raise ValueError("Supply eight scene labels of 1..20 characters")
    blocks = {}
    for entry in recipe["blocks"]:
        row = integer(entry.get("row", 0), 0, 3, "row")
        column = integer(entry["column"], 0, 7, "column")
        if (row, column) in blocks:
            raise ValueError(f"Duplicate cell {(row, column)}")
        asset_type = entry.get("asset")
        asset = None
        if asset_type is not None:
            key = entry.get("key", "")
            label = entry.get("name", "")
            if not isinstance(label, str):
                raise ValueError("Asset name must be a string")
            if asset_type == "capture":
                if not re.fullmatch(r"[a-fA-F0-9]{64}", key):
                    raise ValueError("Capture assets require a 64-character hex key")
                version = entry.get("version", "v1")
                if version not in ("v1", "v2", "1", "2"):
                    raise ValueError("Capture version must be v1 or v2")
                model_id = 14001 if version in ("v2", "2") else 14000
                asset = {"type": "capture", "key": key, "name": label,
                         "version": "v2" if model_id == 14001 else "v1"}
            elif asset_type == "ir":
                if not re.fullmatch(r"CIR_.+", key):
                    raise ValueError("IR assets require a device CIR_ key")
                stereo = entry.get("stereo", False)
                if type(stereo) is not bool:
                    raise ValueError("stereo must be a boolean")
                model_id = 29002 if stereo else 29001
                asset = {"type": "ir", "key": key, "name": label, "stereo": stereo}
            else:
                raise ValueError("asset must be capture or ir")
            if entry.get("params"):
                raise ValueError("Asset blocks do not accept params; use a device model block")
        else:
            model = resolve_model(entry["model"])
            model_id = model["id"]
        params = {}
        for param, value in entry.get("params", {}).items():
            index = parameter_index(model_id, param)
            params[index] = encode_value(model_id, index, value)
        bypass = entry.get("bypass")
        if bypass is not None and (len(bypass) != 8 or any(type(v) is not bool for v in bypass)):
            raise ValueError("bypass must contain eight booleans")
        blocks[row, column] = {"id": model_id, "asset": asset, "params": params, "bypass": bypass}
    scene_params = {}
    for entry in recipe.get("scene_parameters", []):
        row, column = entry.get("row", 0), entry["column"]
        if (row, column) not in blocks:
            raise ValueError("Scene parameter targets an empty cell")
        model_id = blocks[row, column]["id"]
        index = parameter_index(model_id, entry["param"])
        key = row, column, index
        if key in scene_params or len(entry["values"]) != 8:
            raise ValueError("Scene parameters must be unique and contain eight values")
        scene_params[key] = [encode_value(model_id, index, v) for v in entry["values"]]
    # Keep the existing recipe's INPUT_1 / MULTIPLE defaults; explicit routes
    # use the protocol's numeric port IDs, including zero to disable a row.
    from qc_device import load_library
    library = load_library()
    routes = [(int(library.Input[recipe.get("input", "INPUT_1")]),
               int(library.Output[recipe.get("output", "MULTIPLE")]))] + [(0, 0)] * 3
    seen_rows = set()
    for route in recipe.get("routes", []):
        row = integer(route["row"], 0, 3, "route row")
        if row in seen_rows:
            raise ValueError("Duplicate route row")
        seen_rows.add(row)
        routes[row] = (integer(route["input"], 0, 14, "input"),
                       integer(route["output"], 0, 22, "output"))
    splits = {}
    for split in recipe.get("splits", []):
        row = split["row"]
        if type(row) is not int or row not in (0, 2) or row in splits:
            raise ValueError("Splits require unique origin rows 0 or 2")
        start = integer(split["start"], -1, 7, "split start")
        end = integer(split["end"], -1, 7, "split end")
        if start >= 0 and end >= 0 and start > end:
            raise ValueError("Split start must not follow its merge")
        splits[row] = start, end
    return {"name": name, "labels": labels, "blocks": blocks, "scene_params": scene_params,
            "routes": routes, "splits": splits}


def inspect(preset, plan, require_default_scene=True):
    """Compare the recipe's explicit state, including native bypass and routes."""
    problems = []
    actual = {(r, c): m.hash for r, ch in enumerate(preset.chains)
              for c, m in enumerate(ch.models) if m.hash}
    if actual != {key: block["id"] for key, block in plan["blocks"].items()}:
        problems.append("block grid differs")
    if [(ch.in_portid, ch.out_portid) for ch in preset.chains] != plan["routes"]:
        problems.append("routing differs")
    if list(preset.scene_labels) != plan["labels"]:
        problems.append("scene labels differ")
    if require_default_scene and int(preset.default_scene) != 0:
        problems.append("default scene is not A")
    for row, chain in enumerate(preset.chains):
        pairs = [(s.split, s.mix) for s in chain.split_control_points if (s.split, s.mix) != (-1, -1)]
        target = plan["splits"].get(row, (-1, -1))
        if pairs != ([] if target == (-1, -1) else [target]):
            problems.append(f"row {row} split differs")
    for (row, column), block in plan["blocks"].items():
        if actual.get((row, column)) != block["id"]:
            continue
        model = cell(preset, row, column)
        if block["asset"]:
            asset = block["asset"]
            indices = ([(5, asset["key"] + asset["name"])] if asset["type"] == "capture"
                       else [(2, asset["key"]), (22, asset["name"])])
            for index, expected in indices:
                actual_value = stored_value(model.params[index], 0) if index < len(model.params) else None
                if actual_value != expected:
                    problems.append(f"asset reference {(row, column, index)} differs")
        for index, expected in block["params"].items():
            if (row, column, index) in plan["scene_params"]:
                continue
            if index >= len(model.params) or model.params[index].scene_mode or not same_value(
                    stored_value(model.params[index], 0), expected[1]):
                problems.append(f"parameter {(row, column, index)} differs")
        try:
            bypass = preset.bypass[row].colBypass[column]
            flags = [v.bypass for v in bypass.sceneBypass]
            if block["bypass"] is not None:
                valid = bypass.sceneMode and flags == block["bypass"]
            else:
                valid = not bypass.sceneMode and bool(flags) and not any(flags)
            if not valid:
                problems.append(f"bypass {(row, column)} differs")
        except IndexError:
            problems.append(f"bypass {(row, column)} missing")
    for (row, column, index), values in plan["scene_params"].items():
        if actual.get((row, column)) != plan["blocks"][row, column]["id"]:
            continue
        model = cell(preset, row, column)
        if index >= len(model.params):
            problems.append(f"scene parameter {(row, column, index)} missing")
            continue
        param = model.params[index]
        if not param.scene_mode or len(param.param_values) != 8 or not all(
                same_value(stored_value(param, s), v[1]) for s, v in enumerate(values)):
            problems.append(f"scene parameter {(row, column, index)} differs")
    return problems


def build(qc, recipe, position, folder, overwrite=False):
    if type(overwrite) is not bool:
        raise ValueError("overwrite must be a boolean")
    plan = prepare(recipe)
    integer(position, 0, 255, "position")
    # Reuse the backend's destination checks before touching the working grid.
    destination = qc.transport._read_save_folder(folder)[position]
    if destination["is_readonly"] or (destination["name"] or destination["key"]) and not overwrite:
        raise ValueError("Destination is read-only or occupied; choose an empty slot or explicit overwrite")
    asset_blocks = [b["asset"] for b in plan["blocks"].values() if b["asset"]]
    if asset_blocks:
        assets = qc.assets()
        for asset in asset_blocks:
            category = "captures" if asset["type"] == "capture" else "irs"
            matches = [item for folder_entry in assets[category] for item in folder_entry["files"]
                       if item["key"] == asset["key"] and item["name"]]
            if asset["name"]:
                matches = [item for item in matches if item["name"] == asset["name"]]
            elif len({item["name"] for item in matches}) == 1:
                asset["name"] = matches[0]["name"]
            if not matches or len({item["name"] for item in matches}) != 1:
                raise ValueError(f"Device does not contain the requested {asset['type']} asset {asset['key']}")
    original, home = qc.preset(), qc.scene()
    source_pointer = qc.transport.get_setlist_position()
    backup = qc.snapshot()
    save_attempted = False
    try:
        qc.transport.clear_grid()
        for row, (in_port, out_port) in enumerate(plan["routes"]):
            qc.route(row, input=in_port, output=out_port)
        for row, (start, end) in plan["splits"].items():
            qc.split(row, start, end)
        for (row, column), block in plan["blocks"].items():
            asset = block["asset"]
            if asset and asset["type"] == "capture":
                qc.transport.set_capture(row, column, asset["key"], asset["name"], asset["version"])
            elif asset and asset["type"] == "ir":
                qc.transport.set_ir(row, column, asset["key"], asset["name"], asset["stereo"])
            else:
                qc.transport.add_block(block["id"], row=row, column=column)
            qc._wait(lambda p: p.chains[row].models[column].hash == block["id"])
            for index, encoded in block["params"].items():
                qc._write_typed(row, column, index, encoded)
            qc.transport.set_block_bypass(row, column, bypassed=False, shared=True)
            if block["bypass"] is not None:
                qc.bypass(row, column, block["bypass"])
        for (row, column, index), values in plan["scene_params"].items():
            for scene, (kind, value) in enumerate(values):
                explicit = {"float": "raw", "text": "text", "int": "int"}[kind]
                qc.set(row, column, index, {explicit: value}, scene=scene)
        for index, label in enumerate(plan["labels"]):
            qc.transport.set_scene_label(index, label)
        qc._wait(lambda p: not inspect(p, plan, require_default_scene=False))
        qc.transport.confirm_scene(0)
        qc.set_default_scene(0)
        working = qc.preset()
        if problems := inspect(working, plan):
            raise RuntimeError("Recipe changed before saving: " + "; ".join(problems))
        save_attempted = True
        result = qc.transport.save_verified(name=plan["name"], folder_key=folder,
                                             position=position, overwrite=overwrite,
                                             expected_preset=working)
        saved, saved_pointer = qc.transport.recall_verified(folder, position)
        compared = require_content(
            working, saved, saved=True,
            allow_factory_save_metadata=factory_to_user(source_pointer, saved_pointer))
        problems = inspect(saved, plan)
        if saved.name != plan["name"]:
            problems.append("saved name differs")
        if problems:
            raise RuntimeError("Saved recipe failed verification: " + "; ".join(problems))
        report = {"created_at": now(), **result, **compared, "blocks": len(plan["blocks"]),
                  "scene_parameters": len(plan["scene_params"]), "backup": backup,
                  "save_and_recall_verified": True, "problems": problems}
        path = DATA / "builds" / f"extended-{position}-{time.time_ns()}.json"
        write_json(path, report)
        return report
    except Exception as error:
        if not save_attempted:
            try:
                qc.restore_working(original, home)
            except Exception as restore_error:
                raise RuntimeError(f"Build failed: {error}; restore failed: {restore_error}. Backup: {backup}") from error
        raise RuntimeError(f"Build failed: {error}. Save attempted: {save_attempted}. Backup: {backup}") from error
