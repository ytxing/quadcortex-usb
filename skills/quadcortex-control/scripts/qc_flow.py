"""Generic Quad Cortex preset workflow for any recipe / slot (CorOS 4.2.0, verified SDK ops).

Subcommands (all take --position/--folder; recipe-driven so no preset is hard-coded):
  build   recipe -> live grid -> post-build capture params -> stomps -> lane trims -> save -> recall -> compare
  render  saved slot -> USB 5/6 loopback own-DI renders -> LUFS/peak/centroid/bands -> restore saved slot
  tune    saved slot -> per-step working-memory edits/flips -> staged render -> restore saved slot
  balance compute/apply Lane Output trims from a render summary (offline)
  verify  saved slot readback: recipe inspect, lane trims, stomps, slot table, final state

Examples:
  python qc_flow.py build  --recipe tones/my-tone.json --position 67 --out-dir data/builds/my-tone
  python qc_flow.py render --position 67 --scenes 0,1,5 --clips BlackCat_neck_dyn_medium.wav --seconds 5 --stage cal
  python qc_flow.py tune   --position 67 --plan plan.json
  python qc_flow.py balance --recipe tones/my-tone.json --summary data/renders/my-tone/cal/summary.json --apply
  python qc_flow.py verify --recipe tones/my-tone.json --position 67
Use run_qc_retry.ps1 at the repo root to retry on device lock / USB re-enumeration.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_FOLDER = "/media/p4/Presets/My Presets"
DEFAULT_OUT_ROOT = ROOT / "data" / "builds"
SCENES = "ABCDEFGH"
USB56_INPUT_ID = 12
USB56_OUTPUT_ID = 14
SR = 48000
DI_DIR = ROOT / "data" / "di-own"


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False,
                                default=lambda o: o.item() if hasattr(o, "item") else str(o)), encoding="utf-8")


def load_recipe(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def connect_ext():
    from qc_extended import connect_extended
    return connect_extended()


def robust_preset(qc):
    """Wrap qc.preset with retry: a live list_directory() can leave the next get_current_preset() reply incomplete."""
    orig = qc.preset

    def _preset(*a, **k):
        last = None
        for _ in range(10):
            try:
                return orig(*a, **k)
            except RuntimeError as exc:
                last = exc
                if "complete 4x8 preset" not in str(exc):
                    raise
                time.sleep(0.8)
        raise last
    qc.preset = _preset


def stage_clone(source):
    temp = type(source)()
    temp.CopyFrom(source)
    temp.chains[0].in_portid = USB56_INPUT_ID
    temp.chains[2].out_portid = USB56_OUTPUT_ID
    return temp


def recall_saved(qc, folder, position, tries=4, delay=1.0):
    """recall_verified with a short retry: the device occasionally misses one recall confirmation."""
    last = None
    for _ in range(tries):
        try:
            return qc.transport.recall_verified(folder, position, False)
        except Exception as exc:  # QCError('device did not confirm recall ...')
            last = exc
            time.sleep(delay)
    raise last


def _slot_table(qc, folder, position):
    slots = qc.transport._read_save_folder(folder)
    idx = sorted({i for i in (position - 2, position - 1, position, position + 1) if 0 <= i < len(slots)})
    return {str(i): {k: slots[i].get(k) for k in ("index", "name", "author", "date_ms")} for i in idx}


def _expected_stomp_assignments(recipe):
    expected = []
    for sw in (recipe.get("stomp_configuration") or {}).get("switches", []):
        for b in (sw.get("blocks") or [{"row": sw["row"], "column": sw["column"]}]):
            expected.append((b["row"], b["column"], sw["footswitch"], 0))
    return sorted(expected)


def _check_lane(working, recipe):
    from pyquadcortex import db_to_lane_level
    lane = recipe.get("lane_output")
    if not lane:
        return {"ok": True, "skipped": True}
    row = int(lane["row"])
    expected_raw = [db_to_lane_level(float(db)) for db in lane["values_db"]]
    prm = working.chains[row].output_control[0].params[0]
    vals = [float(v.float_value) for v in prm.param_values]
    ok = bool(prm.scene_mode) and len(vals) == 8 and all(abs(a - b) <= 1e-4 for a, b in zip(vals, expected_raw))
    return {"ok": ok, "scene_mode": bool(prm.scene_mode),
            "values_db": [round(-40 + 52 * v, 2) for v in vals], "expected_db": lane["values_db"]}


# ---------------------------------------------------------------- build
def cmd_build(args):
    from qc_extended import require_content
    from qc_extended_build import inspect, prepare
    recipe = load_recipe(args.recipe)
    plan = prepare(recipe)
    out = Path(args.out_dir).resolve() if args.out_dir else (DEFAULT_OUT_ROOT / recipe["name"].lower().replace(" ", "-"))
    out.mkdir(parents=True, exist_ok=True)
    folder, position = args.folder, args.position
    rep = {"created_at": now_iso(), "position": position, "folder": folder, "recipe": str(Path(args.recipe).resolve()), "steps": {}}
    with connect_ext() as qc:
        robust_preset(qc)
        st = qc.status()
        before = qc.preset(); before_ptr = qc.transport.get_setlist_position(); before_scene = qc.scene()
        rep["before"] = {"preset": st.get("preset"), "pointer": before_ptr, "scene": before_scene,
                         "snapshot": qc.snapshot(str(out / "before-build-snapshot.json")),
                         "coros": st.get("coros"), "protocol": st.get("protocol")}
        slot = qc.transport._read_save_folder(folder)[position]
        at_dest = before_ptr.get("position") == position and before_ptr.get("folder_key") == folder
        overwrite = at_dest and before.name == recipe["name"]
        if (slot.get("name") or slot.get("key")) and not (overwrite or args.force):
            raise RuntimeError(f"Slot {position} is occupied by {slot.get('name')!r}; pass --force to overwrite")
        if slot.get("is_readonly"):
            raise RuntimeError(f"Slot {position} is read-only")
        rep["destination"] = {"slot_name": slot.get("name"), "overwrite": overwrite, "force": bool(args.force)}
        t0 = time.time()
        build_report = qc.build(recipe, position, folder, overwrite=overwrite or bool(args.force))
        rep["steps"]["build"] = {"seconds": round(time.time() - t0, 1), **build_report}
        print("BUILD OK", json.dumps({k: build_report.get(k) for k in ("name", "position", "save_and_recall_verified", "problems")}, ensure_ascii=False), flush=True)

        # post-build block params (capture/asset blocks do not accept recipe params)
        applied = []
        for spec in recipe.get("post_build_block_params", []):
            res = qc.set(spec["row"], spec["column"], spec["param"], spec["value"])
            applied.append({**spec, "readback": res.get("after")})
            print(f"  block param ({spec['row']},{spec['column']}) {spec['param']} = {spec['value']} -> {res.get('after')}", flush=True)
        rep["steps"]["block_params"] = applied

        # stomps (one footswitch may own several blocks)
        stomps = []
        for sw in (recipe.get("stomp_configuration") or {}).get("switches", []):
            fs = sw["footswitch"]
            blocks = sw.get("blocks") or [{"row": sw["row"], "column": sw["column"]}]
            for b in blocks:
                qc.stomp(b["row"], b["column"], fs, kind="primary", momentary=sw.get("momentary", False))
            qc.stomp_label(fs, sw["label"], single=False)
            qc.stomp_label(fs, sw["label"], single=True)
            stomps.append({"footswitch": fs, "blocks": blocks, "label": sw["label"], "momentary": sw.get("momentary", False)})
        rep["steps"]["stomps"] = stomps

        # scene-mode lane output trims
        lane = recipe.get("lane_output")
        if lane:
            from pyquadcortex import db_to_lane_level
            expected_raw = [db_to_lane_level(float(db)) for db in lane["values_db"]]
            after = qc.transport.set_lane_volume_scenes(
                int(lane["row"]), {s: raw for s, raw in enumerate(expected_raw)},
                expected=qc.transport.require_setlist_position())
            qc.transport.confirm_scene(0)
            rep["steps"]["lane_output"] = {"values_db": lane["values_db"], "readback_raw": [round(x, 6) for x in after]}

        # working verification before final save
        working = qc.preset()
        problems = inspect(working, plan)
        lane_chk = _check_lane(working, recipe)
        if lane and not lane_chk["ok"]:
            problems.append(f"lane output differs: {lane_chk}")
        assigns = sorted((int(a.row), int(a.column), int(a.stomp_index), int(a.type)) for a in working.stomp_mode_assignments)
        if assigns != _expected_stomp_assignments(recipe):
            problems.append("stomp assignments differ")
        labels, single = dict(working.stomp_labels), dict(working.single_stomp_labels)
        for sw in (recipe.get("stomp_configuration") or {}).get("switches", []):
            if labels.get(sw["footswitch"]) != sw["label"] or single.get(sw["footswitch"]) != sw["label"]:
                problems.append(f"stomp label FS{sw['footswitch']} differs")
        if problems:
            raise RuntimeError("Working preset after post-build edits has problems: " + "; ".join(problems))

        # final save, recall, complete comparison
        qc.save(recipe["name"], position=position, folder=folder, overwrite=True)
        saved, saved_ptr = qc.transport.recall_verified(folder, position, False)
        compared = require_content(working, saved, saved=True)
        saved_problems = inspect(saved, plan)
        if saved.name != recipe["name"]:
            saved_problems.append(f"saved name differs: {saved.name!r}")
        if saved_problems:
            raise RuntimeError("Saved preset failed verification: " + "; ".join(saved_problems))
        rep["steps"]["save_recall"] = {"compared": compared, "problems": saved_problems, "pointer": saved_ptr,
                                       "name": saved.name, "date": saved.date, "hash": int(saved.hash)}
        print("SAVED, RECALLED & COMPARED OK", flush=True)

        # telemetry, compiler, slot table
        rep["steps"]["cpuload"] = qc.telemetry("CPULoad", seconds=0.5)[-3:]
        rep["steps"]["compiler_inhibited"] = qc.read("CompilerInhibitedModules")
        rep["steps"]["slots"] = _slot_table(qc, folder, position)
        print("slots:", {k: v["name"] for k, v in rep["steps"]["slots"].items()}, flush=True)

        final = qc.preset()
        rep["final"] = {"name": final.name, "default_scene": int(final.default_scene), "scene_labels": list(final.scene_labels),
                        "scene": qc.scene(), "pointer": qc.transport.get_setlist_position()}
        rep["ok"] = True
        rep["finished_at"] = now_iso()
        write_json(out / "build-report.json", rep)
        print("DONE ok=True ->", out / "build-report.json", flush=True)
        return 0


# ---------------------------------------------------------------- render helpers
def _scene_aggregate(results):
    import numpy as np
    by_clip = {}
    for r in results:
        by_clip.setdefault(r["clip"], {})[r["scene"]] = r
    agg = {}
    for letter in SCENES:
        rows = [by_clip[c][letter] for c in by_clip if letter in by_clip[c]]
        if not rows:
            continue
        lufs = [x["lufs_integrated_mid"] for x in rows if x["lufs_integrated_mid"] is not None]
        agg[letter] = {
            "scene_label": rows[0]["scene_label"], "n": len(rows),
            "mean_lufs": round(float(np.mean(lufs)), 2) if lufs else None,
            "lufs_by_clip": {x["clip"].replace(".wav", "").replace("BlackCat_", ""): x["lufs_integrated_mid"] for x in rows},
            "max_peak_dbfs": round(max(x["stereo_peak_dbfs"] for x in rows), 2),
            "clipped_samples": int(sum(x["clipped_samples_stereo"] for x in rows)),
            "mean_centroid_hz": round(float(np.mean([x["stereo"]["centroid_hz"] for x in rows])), 1),
        }
    return agg


def _render_matrix(qc, labels, clips, seconds, out_dev, in_dev, out_dir, tag, scenes):
    from data.builds import rhcp_balance_render as R
    results = []
    for scene in scenes:
        qc.set_scene(scene)
        time.sleep(0.2)
        for clip_name in clips:
            audio = R.qc_render.read_wav24(DI_DIR / "wav" / clip_name)
            clip = audio[int(R.active_start(clip_name) * SR):]
            label = f"{tag} {clip_name.replace('.wav', '')} {SCENES[scene]} {labels[scene]}"
            rec = R.render_one(qc, clip, clip_name, seconds, out_dev, in_dev, out_dir, scene, label)
            rec["scene_label"] = labels[scene]; rec["tag"] = tag
            results.append(rec)
            s = rec["stereo"]
            print(f"{tag:<16} {SCENES[scene]} {labels[scene]:<20} {clip_name.replace('.wav',''):<32} lufs={str(rec['lufs_integrated_mid']):>7} "
                  f"peak={rec['stereo_peak_dbfs']:>7} clip={rec['clipped_samples_stereo']} centroid={s['centroid_hz']:>7} "
                  f"bands={s.get('lowmid_125_500_pct')}/{s.get('mid_500_2k_pct')}/{s.get('high_2k_8k_pct')}/{s.get('air_8k_20k_pct')}", flush=True)
    return results


def _parse_scenes(text, labels):
    if text.strip().lower() == "all":
        return list(range(8))
    out = []
    for tok in text.split(","):
        tok = tok.strip()
        if not tok:
            continue
        if tok.isdigit():
            out.append(int(tok))
        elif tok.upper() in SCENES and len(tok) == 1:
            out.append(SCENES.index(tok.upper()))
        else:
            if tok not in labels:
                raise ValueError(f"Unknown scene {tok!r}; use indices, A-H or exact label")
            out.append(labels.index(tok))
    return out


# ---------------------------------------------------------------- render
def cmd_render(args):
    from qc_extended import require_content
    from data.builds import rhcp_balance_render as R
    out_dir = (ROOT / args.out_dir / args.stage).resolve() if args.stage else (ROOT / args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_ep = R.find_wasapi_endpoint("5+6", "out"); in_ep = R.find_wasapi_endpoint("5+6", "in")
    clips = [Path(c).name for c in args.clips]
    with connect_ext() as qc:
        # Always render the saved slot content: recall it first (discards unsaved working edits), never a stale/staged clone.
        saved, ptr = recall_saved(qc, args.folder, args.position)
        labels = list(saved.scene_labels)
        scenes = _parse_scenes(args.scenes, labels)
        summary = {"created_at": now_iso(), "preset": saved.name, "position": args.position, "stage": args.stage,
                   "seconds": args.seconds, "clips": clips, "scenes": scenes, "scene_labels": labels}
        try:
            temp = stage_clone(saved)
            qc.restore_working(temp, 0, position=ptr)
            print("staged clone; routes", [[int(c.in_portid), int(c.out_portid)] for c in qc.preset().chains], flush=True)
            results = _render_matrix(qc, labels, clips, args.seconds, out_ep["index"], in_ep["index"], out_dir, args.tag, scenes)
            summary.update({"results": results, "scene_aggregate": _scene_aggregate(results)})
        except Exception:
            print("RENDER ERROR:\n" + traceback.format_exc(), flush=True)
            summary["error"] = traceback.format_exc()
        finally:
            try:
                recalled, rptr = recall_saved(qc, args.folder, args.position)
                qc.set_scene(0)
                compared = require_content(saved, recalled, saved=True)
                summary["restore"] = {"saved_equal": bool(recalled == saved), "compared": compared, "pointer": rptr, "scene": qc.scene()}
            except Exception:
                summary["restore"] = {"error": traceback.format_exc()}
            print("RESTORE:", json.dumps(summary["restore"], ensure_ascii=False)[:300], flush=True)
        write_json(out_dir / "summary.json", summary)
        return 0 if "error" not in summary else 1


# ---------------------------------------------------------------- tune
def cmd_tune(args):
    from qc_extended import require_content
    from data.builds import rhcp_balance_render as R
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8")) if args.plan else args.plan_json
    plan = json.loads(plan) if isinstance(plan, str) else plan
    out_dir = (ROOT / plan.get("out_dir", "data/renders-tune")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    seconds = float(plan.get("seconds", 5.0))
    out_ep = R.find_wasapi_endpoint("5+6", "out"); in_ep = R.find_wasapi_endpoint("5+6", "in")
    rows = []
    with connect_ext() as qc:
        saved, _ = recall_saved(qc, args.folder, args.position)
        labels = list(saved.scene_labels)
        try:
            for i, step in enumerate(plan["steps"]):
                recall_saved(qc, args.folder, args.position)
                scene = int(step["scene"])
                for r, c, param, value in step.get("sets", []):
                    qc.set(r, c, param, value)
                for r, c in step.get("flip", []):
                    bp = qc.preset()
                    flags = [bool(x.bypass) for x in bp.bypass[r].colBypass[c].sceneBypass]
                    flags[scene] = not flags[scene]
                    qc.bypass(r, c, flags)
                temp = stage_clone(qc.preset())
                qc.restore_working(temp, scene, position=qc.transport.get_setlist_position())
                time.sleep(0.25)
                clip_name = step["clip"]
                clip = R.qc_render.read_wav24(DI_DIR / "wav" / clip_name)[int(R.active_start(clip_name) * SR):]
                rec = R.render_one(qc, clip, clip_name, float(step.get("seconds", seconds)), out_ep["index"], in_ep["index"],
                                   out_dir, scene, f"tune{i:02d} {step.get('name', '')} {clip_name.replace('.wav', '')} {scene}")
                s = rec["stereo"]
                row = {"name": step.get("name", ""), "scene": scene, "scene_label": labels[scene], "clip": clip_name,
                       "lufs": rec["lufs_integrated_mid"], "peak": rec["stereo_peak_dbfs"], "clipped": rec["clipped_samples_stereo"],
                       "centroid": s["centroid_hz"],
                       "bands": [s.get("lowmid_125_500_pct"), s.get("mid_500_2k_pct"), s.get("high_2k_8k_pct"), s.get("air_8k_20k_pct")]}
                rows.append(row)
                print(f"{row['name']:<28} {labels[scene]:<20} {clip_name.replace('.wav',''):<30} lufs={row['lufs']:>7} peak={row['peak']:>7} "
                      f"clip={row['clipped']} centroid={row['centroid']:>7} bands={row['bands']}", flush=True)
        except Exception:
            print("TUNE ERROR:\n" + traceback.format_exc(), flush=True); rows.append({"error": traceback.format_exc()})
        finally:
            try:
                recalled, _ = recall_saved(qc, args.folder, args.position)
                qc.set_scene(0)
                compared = require_content(saved, recalled, saved=True)
                print("RESTORE saved slot equal:", recalled == saved, "compared:", compared, flush=True)
            except Exception:
                print("RESTORE ERROR:\n" + traceback.format_exc(), flush=True)
    write_json(out_dir / "summary.json", {"created_at": now_iso(), "steps": rows})
    return 0


# ---------------------------------------------------------------- balance
def cmd_balance(args):
    recipe = load_recipe(args.recipe)
    summary = json.loads(Path(args.summary).read_text(encoding="utf-8"))
    agg = summary.get("scene_aggregate") or {}
    lane = recipe.get("lane_output") or {}
    targets = list(lane.get("targets_mean_lufs") or [])
    if args.targets:
        targets = [float(x) for x in args.targets.split(",")]
    if len(targets) != 8:
        raise SystemExit("Need 8 targets: set recipe.lane_output.targets_mean_lufs or pass --targets A=-26.5,... (8 values)")
    old = list(lane.get("values_db") or [0.0] * 8)
    new = list(old); lines = []
    for i, L in enumerate(SCENES):
        if L not in agg or agg[L].get("mean_lufs") is None:
            lines.append(f"{L} {agg.get(L, {}).get('scene_label', '')}: no renders, unchanged ({old[i]:+.2f} dB)")
            continue
        m = agg[L]["mean_lufs"]; delta = targets[i] - m
        new[i] = round(old[i] + delta, 2)
        lines.append(f"{L} {agg[L].get('scene_label', ''):<20} mean {m:>7.2f} target {targets[i]:>6.2f} delta {delta:+.2f} -> trim {new[i]:+.2f} dB")
    print("\n".join(lines))
    if args.apply:
        recipe.setdefault("lane_output", {})["values_db"] = new
        recipe["lane_output"]["targets_mean_lufs"] = targets
        recipe["lane_output"]["note"] = ("Lane Output trims solved from " + str(Path(args.summary).name) + ": " +
                                         ", ".join(f"{L}={new[i]:+.2f}" for i, L in enumerate(SCENES) if L in agg) +
                                         "; target - measured dB.")
        Path(args.recipe).write_text(json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("applied to", args.recipe, "values_db =", new)
    else:
        print("dry run (pass --apply to write recipe)")
    return 0


# ---------------------------------------------------------------- verify
def cmd_verify(args):
    from qc_extended import require_content
    from qc_extended_build import inspect, prepare
    recipe = load_recipe(args.recipe)
    plan = prepare(recipe)
    rep = {"created_at": now_iso(), "revision": recipe.get("revision")}
    with connect_ext() as qc:
        active = qc.preset()
        saved, rptr = recall_saved(qc, args.folder, args.position)
        rep["recalled"] = {"name": saved.name, "default_scene": int(saved.default_scene), "labels": list(saved.scene_labels), "pointer": rptr}
        rep["recipe_problems"] = inspect(saved, plan)
        rep["active_equals_recalled"] = require_content(active, saved, saved=True) if active.name == saved.name else "active differs"
        rep["lane_output"] = _check_lane(saved, recipe)
        assigns = sorted((int(a.row), int(a.column), int(a.stomp_index), int(a.type)) for a in saved.stomp_mode_assignments)
        rep["stomp_assignments_ok"] = assigns == _expected_stomp_assignments(recipe)
        rep["stomp_labels"] = {str(k): v for k, v in saved.stomp_labels.items()}
        for check in recipe.get("readback_checks", []):  # optional: {"row","column","param","expect":[8 values]}
            info = qc.params(check["row"], check["column"])
            prm = next((p for p in info["parameters"] if p.get("name") == check["param"]), None)
            rep.setdefault("readback_checks", []).append({"name": check["param"], "scene_mode": prm.get("scene_mode") if prm else None,
                                                          "stored": prm.get("stored") if prm else None, "expect": check["expect"]})
        rep["slots"] = _slot_table(qc, args.folder, args.position)
        qc.set_scene(0)
        st = qc.status()
        rep["final_status"] = {"preset": st.get("preset"), "position": st.get("position", {}).get("position"),
                               "scene": st.get("scene"), "coros": st.get("coros"), "protocol": st.get("protocol")}
        rep["ok"] = (not rep["recipe_problems"] and rep["active_equals_recalled"] == {}
                     and rep["lane_output"]["ok"] and rep["stomp_assignments_ok"]
                     and st.get("preset") == recipe["name"] and st.get("position", {}).get("position") == args.position
                     and st.get("scene") == 0)
        print(json.dumps(rep, indent=1, ensure_ascii=False))
    if args.out:
        write_json(Path(args.out), rep)
    return 0 if rep["ok"] else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build")
    b.add_argument("--recipe", required=True); b.add_argument("--position", type=int, required=True)
    b.add_argument("--folder", default=DEFAULT_FOLDER); b.add_argument("--out-dir", default=None)
    b.add_argument("--force", action="store_true", help="overwrite slot occupied by a different preset name")
    b.set_defaults(func=cmd_build)

    r = sub.add_parser("render")
    r.add_argument("--position", type=int, required=True); r.add_argument("--folder", default=DEFAULT_FOLDER)
    r.add_argument("--scenes", default="all", help="all | comma list of indices 0-7, A-H or exact scene labels")
    r.add_argument("--clips", nargs="+", required=True); r.add_argument("--seconds", type=float, default=5.0)
    r.add_argument("--out-dir", default="data/renders"); r.add_argument("--stage", default="")
    r.add_argument("--tag", default="tone")
    r.set_defaults(func=cmd_render)

    t = sub.add_parser("tune")
    t.add_argument("--position", type=int, required=True); t.add_argument("--folder", default=DEFAULT_FOLDER)
    t.add_argument("--plan", default=None, help="JSON file: {out_dir, seconds, steps:[{name,scene,clip,sets:[[r,c,param,value]],flip:[[r,c]]}]}")
    t.add_argument("--plan-json", default=None)
    t.set_defaults(func=cmd_tune)

    bl = sub.add_parser("balance")
    bl.add_argument("--recipe", required=True); bl.add_argument("--summary", required=True)
    bl.add_argument("--targets", default=None, help="8 comma separated LUFS targets (A..H); default from recipe.lane_output.targets_mean_lufs; use --targets=-26.5,... (equals sign) for negative values")
    bl.add_argument("--apply", action="store_true")
    bl.set_defaults(func=cmd_balance)

    v = sub.add_parser("verify")
    v.add_argument("--recipe", required=True); v.add_argument("--position", type=int, required=True)
    v.add_argument("--folder", default=DEFAULT_FOLDER); v.add_argument("--out", default=None)
    v.set_defaults(func=cmd_verify)

    args = ap.parse_args()
    sys.exit(args.func(args) or 0)


if __name__ == "__main__":
    main()
