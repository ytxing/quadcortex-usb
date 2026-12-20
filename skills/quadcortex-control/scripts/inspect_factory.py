#!/usr/bin/env python3
"""Read-only summary of selected Quad Cortex Factory Library presets."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from qc_extended import catalog, connect_extended

def summary(preset):
    return {"name": preset.name, "default_scene": int(preset.default_scene),
            "scene_labels": list(preset.scene_labels),
            "routes": [[c.in_portid, c.out_portid] for c in preset.chains],
            "splits": [[[s.split, s.mix] for s in c.split_control_points] for c in preset.chains],
            "blocks": [{"row": row, "column": model.column, "model_id": model.hash,
                        "model": catalog.name_of(model.hash), "runtime_params": len(model.params)}
                       for row, chain in enumerate(preset.chains) for model in chain.models if model.hash],
            "scene_mode_parameters": [{"row": row, "column": model.column, "index": index,
                                       "values": len(parameter.param_values)}
                                      for row, chain in enumerate(preset.chains) for model in chain.models
                                      for index, parameter in enumerate(model.params) if parameter.scene_mode]}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("indices", nargs="*", type=int, default=[0, 24, 31, 33, 34, 36, 37, 38])
    args = parser.parse_args()
    with connect_extended() as qc:
        original, scene = qc.preset(), qc.scene()
        pointer = qc.transport.require_setlist_position()
        try:
            result = []
            for index in args.indices:
                preset, _ = qc.transport.recall_verified("/opt/neuraldsp/Factory Library", index, True)
                result.append({"index": index, **summary(preset)})
            print(json.dumps(result, ensure_ascii=False, indent=2))
        finally:
            qc.transport.recall_verified(pointer["folder_key"], pointer["position"], pointer["is_factory"])
            qc.restore_working(original, scene)

if __name__ == "__main__":
    main()
