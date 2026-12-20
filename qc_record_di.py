"""Record dry DI guitar takes from Quad Cortex USB Input 1 (48 kHz, 24-bit mono WAV).

Quad Cortex exposes analog INPUT 1/2 as Dry Input 1/2 on the USB capture pair
"Quad Cortex (1+2)" independently of the loaded preset. Takes are stored under
data/di-own/ with the same manifest/analysis layout as data/tone3000-di, so
qc_render.py can audition any tone recipe against them (--di-dir data/di-own).

Single take:
    python qc_record_di.py --name clean_chords --guitar BlackCat --pickup neck
    python qc_record_di.py --check 0 --seconds 15 --name scale_run

Guided session over playing techniques (one guitar + pickup at a time):
    python qc_record_di.py --session --guitar BlackCat --pickup neck
    python qc_record_di.py --session --guitar BlackCat --pickup bridge --only palm_mute_chug,power_chords

List takes / devices:
    python qc_record_di.py --list-takes
    python qc_record_di.py --list
"""

import argparse
import hashlib
import re
import time
import wave
from datetime import datetime
from pathlib import Path

import numpy as np
import sounddevice as sd

from qc_catalog import ROOT, now, read_json, write_json

SR = 48000
DEFAULT_OUT = ROOT / "data" / "di-own"
DEVICE_PAIR = "1+2"
TARGET_PEAK_LOW = -12.0
TARGET_PEAK_HIGH = -6.0

# Each technique targets specific tone decisions; "why" is printed during the session.
TECHNIQUES = [
    {
        "id": "sustain_decay", "seconds": 14,
        "title": "单音长音自然衰减",
        "play": "中力度拨一个单音（如第 3 弦第 7 品或空弦），拨完就别再碰弦，等声音自然衰减到完全听不见。",
        "why": "噪声门 THRESHOLD / RELEASE、延音与压缩、尾音和混响余量。",
    },
    {
        "id": "dyn_soft", "seconds": 10,
        "title": "单音短句：轻力度",
        "play": "弹一句简单的 3-5 个音单音短句（音阶或旋律），整体用轻力度。",
        "why": "低力度下的清音细节、拾音器动态、清音 platform 的底噪。",
    },
    {
        "id": "dyn_medium", "seconds": 10,
        "title": "同一短句：中力度",
        "play": "再弹同一句，中力度（正常演奏力度）。",
        "why": "与轻/重力度对比，确定输入增益和压缩量；作为后续回放的基准响度。",
    },
    {
        "id": "dyn_hard", "seconds": 10,
        "title": "同一短句：重力度",
        "play": "再弹同一句，明显更重地拨弦。",
        "why": "大力度下的过载边界、拾音器峰值、前级余量（听是否糊/是否过载）。",
    },
    {
        "id": "clean_arpeggio", "seconds": 15,
        "title": "清音分解和弦 / 指弹",
        "play": "弹一段分解和弦或轻拨琶音（如 Em - C - G - D 的分解），让每个音都听清。",
        "why": "清音音色的清晰度、中高频、合唱/混响/延迟的尾音与叠加。",
    },
    {
        "id": "open_chords_strum", "seconds": 15,
        "title": "开放和弦扫弦",
        "play": "扫几个开放和弦（如 G - C - D - Em），下扫和上扫都来一点，力度有强有弱。",
        "why": "和弦状态下的中频拥挤、低频浑浊、破音在复音输入下的表现。",
    },
    {
        "id": "power_chords", "seconds": 12,
        "title": "强力和弦",
        "play": "弹 2-3 个低把位强力和弦（如 E5 - G5 - A5），中重力度、完整拨弦。",
        "why": "低频紧实度、箱体/低频切点、过载与前级的失真特性。",
    },
    {
        "id": "palm_mute_chug", "seconds": 10,
        "title": "掌根闷音节奏",
        "play": "掌根轻贴琴桥弹八分或十六分闷音节奏（单音或强力和弦都行）。",
        "why": "噪声门开关速度、闷音的低频控制、瞬态与紧实感。",
    },
    {
        "id": "lead_bend_vibrato", "seconds": 15,
        "title": "主音：推弦 + 揉弦",
        "play": "在第 2-3 弦弹带半音/全音推弦的短句，长音加揉弦。",
        "why": "主音中频、延音、压缩量、失真下的推弦音准与高频毛刺。",
    },
    {
        "id": "legato_run", "seconds": 10,
        "title": "击勾弦连奏",
        "play": "用击弦、勾弦弹一段连奏跑句，不用拨片逐个弹。",
        "why": "压缩起音、连奏的清晰度、增益与动态。",
    },
    {
        "id": "harmonics", "seconds": 10,
        "title": "泛音",
        "play": "弹几个自然泛音（如 12/7/5 品），再弹几个人工泛音（pinch harmonic）。",
        "why": "高频延展、失真下的泛音表现、压缩与激励类效果。",
    },
    {
        "id": "funk_staccato", "seconds": 10,
        "title": "短促切音 / 断奏",
        "play": "弹一段短促的十六分切音/断奏节奏，音与音之间要有干净的停顿。",
        "why": "噪声门、起音瞬态、清音与轻过载的颗粒感。",
    },
]


def find_capture_device(pair=DEVICE_PAIR):
    """Pick the WASAPI capture endpoint whose name carries the requested USB pair."""
    hostapis = sd.query_hostapis()
    candidates = []
    for index, dev in enumerate(sd.query_devices()):
        api = hostapis[dev["hostapi"]]["name"]
        if dev["max_input_channels"] >= 2 and "Quad Cortex" in dev["name"] and f"({pair})" in dev["name"]:
            candidates.append((index, dev, api))
    if not candidates:
        raise RuntimeError(f"No Quad Cortex capture device with pair ({pair}) found; run with --list")
    for index, dev, api in candidates:
        if "WASAPI" in api:
            return index, dev, api
    return candidates[0]


def find_playback_device(pair=DEVICE_PAIR):
    """Pick the WASAPI playback endpoint whose name carries the requested USB pair."""
    hostapis = sd.query_hostapis()
    candidates = []
    for index, dev in enumerate(sd.query_devices()):
        api = hostapis[dev["hostapi"]]["name"]
        if dev["max_output_channels"] >= 2 and "Quad Cortex" in dev["name"] and f"({pair})" in dev["name"]:
            candidates.append((index, dev, api))
    if not candidates:
        raise RuntimeError(f"No Quad Cortex playback device with pair ({pair}) found")
    for index, dev, api in candidates:
        if "WASAPI" in api:
            return index, dev, api
    return candidates[0]


def build_cue(total_seconds, beep_count=3):
    """Timeline: 0.4 s lead-in, short 880 Hz beeps each 1 s, then a longer 1320 Hz GO beep."""
    lead = 0.4
    cue = np.zeros(int(SR * total_seconds), dtype=np.float32)

    def place(start_s, freq, length_s, amp):
        start = int(SR * start_s)
        t = np.arange(int(SR * length_s)) / SR
        tone = amp * np.sin(2 * np.pi * freq * t)
        tone *= np.minimum(1.0, np.arange(len(t)) / (0.005 * SR))
        tone *= np.minimum(1.0, (len(t) - np.arange(len(t))) / (0.008 * SR))
        end = min(len(cue), start + len(tone))
        cue[start:end] += tone[: end - start].astype(np.float32)

    for index in range(beep_count):
        place(lead + index, 880.0, 0.12, 0.06)
    go_at = lead + beep_count
    place(go_at, 1320.0, 0.35, 0.10)
    return cue, go_at


def trim_audio(audio, leading_pad=0.25, trailing_pad=0.6, win_s=0.02):
    """Cut leading/trailing silence using 20 ms RMS windows; keeps quiet decay tails down to -68 dBFS."""
    win = int(SR * win_s)
    count = len(audio) // win
    if count == 0:
        return audio[:0], {"lead_cut_s": 0.0, "tail_cut_s": 0.0}
    frames = audio[: count * win].reshape(count, win).astype(np.float64)
    db = 20.0 * np.log10(np.sqrt(np.mean(frames ** 2, axis=1)) + 1e-12)
    peak_db = float(db.max())
    if peak_db < -55.0:
        return audio[:0], {"lead_cut_s": 0.0, "tail_cut_s": 0.0, "peak_window_dbfs": round(peak_db, 2)}
    lead_thr = max(-52.0, peak_db - 42.0)
    tail_thr = max(-68.0, peak_db - 50.0)
    above = np.where(db > lead_thr)[0]
    first = int(above[0] * win)
    last = int((np.where(db > tail_thr)[0][-1] + 1) * win)
    start = max(0, first - int(leading_pad * SR))
    end = min(len(audio), last + int(trailing_pad * SR))
    return audio[start:end], {
        "lead_cut_s": round(start / SR, 3),
        "tail_cut_s": round((len(audio) - end) / SR, 3),
        "peak_window_dbfs": round(peak_db, 2),
    }


def record_with_cue(in_device, out_device, channel, seconds):
    """Play countdown beeps through the Quad Cortex monitors, record Dry Input, trim silence."""
    lead = 0.4
    beep_count = 3
    go_at = lead + beep_count
    total = go_at + seconds + 2.0
    cue, go_at = build_cue(total, beep_count)
    state = {"pos": 0, "chunks": []}

    def out_cb(outdata, frames, time_info, status):
        start = state["pos"]
        chunk = cue[start:start + frames]
        outdata[:len(chunk), 0] = chunk
        outdata[:len(chunk), 1] = chunk
        if len(chunk) < frames:
            outdata[len(chunk):, :] = 0
        state["pos"] += frames

    def in_cb(indata, frames, time_info, status):
        state["chunks"].append(indata[:, channel].astype(np.float32).copy())

    with sd.InputStream(device=in_device, channels=2, samplerate=SR, dtype="float32",
                        blocksize=512, callback=in_cb):
        with sd.OutputStream(device=out_device, channels=2, samplerate=SR, dtype="float32",
                             blocksize=512, callback=out_cb):
            started = time.monotonic()
            while state["pos"] < len(cue):
                time.sleep(0.02)
                if time.monotonic() - started > total + 5.0:
                    break
            time.sleep(0.1)
    audio = np.concatenate(state["chunks"]) if state["chunks"] else np.zeros(0, dtype=np.float32)
    trimmed, info = trim_audio(audio)
    info["raw_duration_s"] = round(len(audio) / SR, 3)
    info["go_at_s"] = round(go_at, 2)
    return trimmed, info


def dbfs(value):
    return 20.0 * np.log10(max(float(value), 1e-12))


def meter_line(peak, rms):
    level = np.clip((dbfs(peak) + 60.0) / 60.0, 0.0, 1.0)
    bar = "#" * int(level * 24) + "-" * (24 - int(level * 24))
    return f"peak {dbfs(peak):6.1f} dBFS  rms {dbfs(rms):6.1f} dBFS  [{bar}]"


def check_keypress():
    """Return True when Enter was pressed on Windows terminals."""
    try:
        import msvcrt
    except ImportError:
        return False
    while msvcrt.kbhit():
        key = msvcrt.getwch()
        if key in ("\r", "\n"):
            return True
    return False


def record_stream(device, channel, seconds, check_seconds):
    """Live meter, optional level check, countdown, then capture channel 0/1."""
    state = {"recording": False, "chunks": [], "block_peak": 0.0, "block_sq": 0.0, "block_n": 0}

    def callback(indata, frames, time_info, status):
        mono = indata[:, channel].astype(np.float32).copy()
        peak = float(np.max(np.abs(mono))) if len(mono) else 0.0
        sq = float(np.sum(mono.astype(np.float64) ** 2))
        if state["recording"]:
            state["chunks"].append(mono)
        state["block_peak"] = max(state["block_peak"], peak)
        state["block_sq"] += sq
        state["block_n"] += len(mono)

    def drain_meter():
        peak, sq, n = state["block_peak"], state["block_sq"], state["block_n"]
        state["block_peak"], state["block_sq"], state["block_n"] = 0.0, 0.0, 0
        if n == 0:
            return None
        return peak, float(np.sqrt(sq / n))

    with sd.InputStream(device=device, channels=2, samplerate=SR, dtype="float32",
                        blocksize=512, callback=callback):
        if check_seconds > 0:
            print(f"试弹检查 {check_seconds:g} 秒：观察峰值，目标 {TARGET_PEAK_LOW:g} 到 {TARGET_PEAK_HIGH:g} dBFS，")
            print("不能削波；不要在这期间改 Quad Cortex 的输入增益。", flush=True)
            deadline = time.monotonic() + check_seconds
            while time.monotonic() < deadline:
                time.sleep(0.25)
                values = drain_meter()
                if values:
                    print("  " + meter_line(*values), flush=True)
            drain_meter()

        for count in (3, 2, 1):
            print(f"  {count}...", flush=True)
            time.sleep(1.0)
        drain_meter()
        print(f"录音中（{'最长 ' + format(seconds, 'g') + ' 秒，' if seconds > 0 else ''}按 Enter 结束）...", flush=True)
        state["recording"] = True
        started = time.monotonic()
        last_print = 0.0
        interrupted = False
        try:
            while True:
                time.sleep(0.05)
                elapsed = time.monotonic() - started
                if elapsed - last_print >= 0.25:
                    last_print = elapsed
                    values = drain_meter()
                    if values:
                        print(f"  [{elapsed:5.1f}s] " + meter_line(*values), flush=True)
                if check_keypress():
                    break
                if seconds > 0 and elapsed >= seconds:
                    break
        except KeyboardInterrupt:
            interrupted = True
            print("\n已手动停止，保留已录制部分。", flush=True)
        state["recording"] = False
        time.sleep(0.1)
    chunks = state["chunks"]
    audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    return audio, interrupted


def analyze(audio, name, extra=None):
    """Measure levels from normalized float samples (0 dBFS = full-scale)."""
    n = len(audio)
    duration = n / SR
    peak = float(np.max(np.abs(audio))) if n else 0.0
    rms = float(np.sqrt(np.mean(audio.astype(np.float64) ** 2))) if n else 0.0
    clipped = int(np.sum(np.abs(audio) >= 0.999)) if n else 0
    dc = float(np.mean(audio)) if n else 0.0
    win = int(SR * 0.05)
    active = np.zeros(0, dtype=bool)
    active_rms = rms
    if n >= win:
        frames = audio[: n // win * win].reshape(-1, win).astype(np.float64)
        active = np.sqrt(np.mean(frames ** 2, axis=1)) > 10 ** (-60.0 / 20.0)
        if active.any():
            active_rms = float(np.sqrt(np.mean(frames[active] ** 2)))
    first_active = float(np.argmax(active) * win / SR) if active.any() else 0.0
    last_active = float((len(active) - np.argmax(active[::-1])) * win / SR) if active.any() else 0.0
    result = {
        "name": name,
        "sample_rate": SR,
        "bit_depth": 24,
        "channels": 1,
        "duration_s": round(duration, 3),
        "peak_dbfs": round(dbfs(peak), 2),
        "rms_dbfs": round(dbfs(rms), 2),
        "active_rms_dbfs": round(dbfs(active_rms), 2),
        "crest_db": round(dbfs(peak) - dbfs(rms), 2),
        "dc_offset": round(dc, 6),
        "clipped_samples": clipped,
        "active_seconds": round(float(active.sum() * win / SR), 2),
        "first_active_s": round(first_active, 3),
        "last_active_s": round(last_active, 3),
    }
    if extra:
        result.update(extra)
    return result


def write_wav24(path, audio):
    """Write mono 48 kHz 24-bit PCM (s24le), same format as data/tone3000-di/wav."""
    pcm = np.clip(np.round(audio.astype(np.float64) * 8388607.0), -8388608, 8388607).astype("<i4")
    raw = np.ascontiguousarray(pcm.view(np.uint8).reshape(-1, 4)[:, :3])
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(3)
        w.setframerate(SR)
        w.writeframes(raw.tobytes())


def safe_stem(text):
    stem = re.sub(r"[^\w.-]+", "_", text.strip(), flags=re.UNICODE).strip("_")
    return stem or datetime.now().strftime("take_%Y%m%d_%H%M%S")


def update_index(out_dir, entry, analysis_entry):
    manifest_path = out_dir / "manifest.json"
    analysis_path = out_dir / "analysis.json"
    manifest = read_json(manifest_path, {"source": "Own Quad Cortex DI recordings (USB Input 1 dry)", "files": []})
    analysis = read_json(analysis_path, {"note": "Levels measured from normalized float samples; active_* uses 50 ms windows above -60 dBFS RMS.", "files": []})
    manifest["files"] = [f for f in manifest["files"] if f["name"] != entry["name"]] + [entry]
    analysis["files"] = [f for f in analysis["files"] if f["name"] != analysis_entry["name"]] + [analysis_entry]
    for doc in (manifest, analysis):
        files = doc["files"]
        files_analysis = analysis["files"]
        doc["summary"] = {
            "count": len(files),
            "total_duration_s": round(sum(f["duration_s"] for f in files_analysis), 2),
            "sample_rates": sorted({f["sample_rate"] for f in files_analysis}),
            "bit_depths": sorted({f["bit_depth"] for f in files_analysis}),
            "channels": sorted({f["channels"] for f in files_analysis}),
            "total_clipped_samples": int(sum(f["clipped_samples"] for f in files_analysis)),
        }
    write_json(manifest_path, manifest)
    write_json(analysis_path, analysis)


def list_takes(out_dir):
    analysis = read_json(out_dir / "analysis.json", {"files": []})
    if not analysis["files"]:
        print(f"{out_dir} 中还没有录音。")
        return
    for f in analysis["files"]:
        print(f"{f['name']:<40} {f['duration_s']:6.1f}s  peak {f['peak_dbfs']:6.2f}  rms {f['rms_dbfs']:6.2f}  "
              f"active {f['active_seconds']:6.1f}s  clip {f['clipped_samples']}  "
              f"{f.get('guitar', '')} {f.get('pickup', '')} {f.get('notes', '')}")


def save_take(out_dir, name, audio, meta):
    wav_path = out_dir / "wav" / name
    write_wav24(wav_path, audio)
    sha = hashlib.sha256(wav_path.read_bytes()).hexdigest()
    analysis_entry = analyze(audio, name, meta)
    analysis_entry["sha256"] = sha
    entry = {"name": name, "path": f"wav/{name}", "size_bytes": wav_path.stat().st_size, "sha256": sha}
    entry.update(meta)
    update_index(out_dir, entry, analysis_entry)
    return wav_path, analysis_entry


def print_summary(wav_path, entry):
    print(f"已保存 {wav_path}")
    print(f"  时长 {entry['duration_s']}s  峰值 {entry['peak_dbfs']} dBFS  RMS {entry['rms_dbfs']} dBFS  "
          f"有效段 {entry['active_seconds']}s  削波 {entry['clipped_samples']}")
    if entry["clipped_samples"] > 0:
        print("  警告：检测到削波，这段 DI 不能作为基准，重录时收一点输入电平或力度。")
    elif entry["peak_dbfs"] < -45.0:
        print("  警告：几乎没信号。确认吉他插在 INPUT 1，线缆和音量旋钮正常。")
    elif entry["peak_dbfs"] > TARGET_PEAK_HIGH:
        print(f"  提示：峰值高于 {TARGET_PEAK_HIGH:g} dBFS，距离削波较近。")
    elif entry["peak_dbfs"] < TARGET_PEAK_LOW:
        print(f"  提示：峰值低于 {TARGET_PEAK_LOW:g} dBFS；如果之后要和其他素材比较响度，建议略提高输入电平。")


def session_meta(guitar, pickup, tech, channel=1):
    return {
        "guitar": guitar, "pickup": pickup, "notes": tech["play"],
        "technique": tech["id"], "technique_title": tech["title"], "targets": tech["why"],
        "recorded_at": now(), "input": f"INPUT {channel} (USB Dry Input {channel})",
    }


def run_cue(in_device, args, out_dir):
    tech = None
    if args.technique:
        matches = [t for t in TECHNIQUES if t["id"] == args.technique]
        if not matches:
            raise SystemExit(f"Unknown technique id: {args.technique}; known: {', '.join(t['id'] for t in TECHNIQUES)}")
        tech = matches[0]
    seconds = args.seconds if args.seconds is not None else (tech["seconds"] if tech else 20.0)
    out_device, odev, oapi = find_playback_device(args.pair)
    if args.guitar and args.pickup:
        label = f"{args.guitar} / {args.pickup}"
    else:
        label = "未指定吉他和拾音器"
    print(f"提示音输出：#{out_device} {odev['name']} [{oapi}]；录音：{label}", flush=True)
    print("监听里会响三声短提示音（每声间隔 1 秒），第四声长音之后立刻开始弹。", flush=True)
    audio, trim = record_with_cue(in_device, out_device, args.channel - 1, seconds)
    if len(audio) < SR // 10:
        print("没有检测到有效信号（低于 -55 dBFS），未保存。确认吉他插在 INPUT 1、音量旋钮打开，并再试一次。")
        return 1
    if tech:
        stem = "_".join(part for part in (args.guitar or "guitar", args.pickup or "default", tech["id"]))
        name = f"{safe_stem(stem)}.wav"
        meta = session_meta(args.guitar, args.pickup, tech, args.channel)
    else:
        stem = args.name or "_".join(part for part in (args.guitar, args.pickup) if part) or "take"
        base = safe_stem(stem)
        name = base if base.lower().endswith(".wav") else f"{base}.wav"
        meta = {
            "guitar": args.guitar, "pickup": args.pickup, "notes": args.notes,
            "recorded_at": now(), "input": f"INPUT {args.channel} (USB Dry Input {args.channel})",
        }
    meta["trim"] = trim
    meta["truncated"] = False
    wav_path, entry = save_take(out_dir, name, audio, meta)
    print_summary(wav_path, entry)
    print(f"  自动裁剪：前导静音 {trim['lead_cut_s']}s、尾部静音 {trim['tail_cut_s']}s；"
          f"原始 {trim['raw_duration_s']}s -> 保留 {entry['duration_s']}s")
    print(f"  索引已更新：{out_dir / 'manifest.json'}")
    return 0


def run_session(device, args, out_dir):
    techniques = TECHNIQUES
    if args.only:
        wanted = [part.strip() for part in args.only.split(",") if part.strip()]
        known = {t["id"] for t in TECHNIQUES}
        unknown = [w for w in wanted if w not in known]
        if unknown:
            raise SystemExit(f"Unknown technique id(s): {', '.join(unknown)}; known: {', '.join(sorted(known))}")
        techniques = [t for t in TECHNIQUES if t["id"] in wanted]
    if not args.guitar or not args.pickup:
        raise SystemExit("--session 需要同时给出 --guitar 和 --pickup（例如 --guitar BlackCat --pickup neck）")

    print(f"指引录音：{args.guitar} / {args.pickup}，共 {len(techniques)} 项，预计 {sum(t['seconds'] for t in techniques)} 秒弹奏。", flush=True)
    print("全程不要改 Quad Cortex 的输入电平和吉他音量旋钮；每项开始前有 3 秒倒数，弹完可提前按 Enter。", flush=True)
    first_check = args.check
    for position, tech in enumerate(techniques, 1):
        name = f"{safe_stem(args.guitar)}_{safe_stem(args.pickup)}_{tech['id']}.wav"
        existing = read_json(out_dir / "analysis.json", {"files": []})
        if args.skip_existing and any(f["name"] == name for f in existing["files"]):
            print(f"[{position}/{len(techniques)}] 跳过已存在：{name}", flush=True)
            continue
        print(f"\n[{position}/{len(techniques)}] {tech['title']}  ({tech['seconds']} 秒，文件 {name})", flush=True)
        print(f"  怎么弹：{tech['play']}", flush=True)
        print(f"  用来判断：{tech['why']}", flush=True)
        try:
            answer = input("  按 Enter 开始，输入 s 跳过，q 退出：").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n已退出。")
            return 0
        while True:
            if answer == "q":
                print("已退出，已完成的部分都已保存。")
                return 0
            if answer == "s":
                break
            audio, interrupted = record_stream(device, args.channel - 1, tech["seconds"], first_check)
            first_check = 0
            if len(audio) < SR // 10:
                print("  录音太短（不足 0.1 秒），未保存。", flush=True)
                answer = input("  按 Enter 重试，s 跳过，q 退出：").strip().lower()
                continue
            meta = session_meta(args.guitar, args.pickup, tech)
            meta["truncated"] = interrupted
            wav_path, entry = save_take(out_dir, name, audio, meta)
            print_summary(wav_path, entry)
            try:
                answer = input("  按 Enter 继续，输入 r 重录，q 退出：").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print("\n已退出，已完成的部分都已保存。")
                return 0
            if answer == "r":
                continue
            if answer == "q":
                print("已退出，已完成的部分都已保存。")
                return 0
            break
    print(f"\n全部完成。用 `python qc_record_di.py --list-takes` 查看，素材在 {out_dir / 'wav'}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", help="take label used as file name (default: timestamp)")
    parser.add_argument("--guitar", default="", help="e.g. BlackCat or Strat")
    parser.add_argument("--pickup", default="", help="e.g. neck, bridge, neck+middle")
    parser.add_argument("--notes", default="", help="what was played / any setup notes")
    parser.add_argument("--seconds", type=float, default=None, help="max take length (default 20; 0 = until Enter)")
    parser.add_argument("--check", type=float, default=5.0, help="level-check meter seconds before recording; 0 = skip")
    parser.add_argument("--channel", type=int, choices=(1, 2), default=1, help="Dry Input 1 or 2 (INPUT 1/2)")
    parser.add_argument("--pair", default=DEVICE_PAIR, help="USB capture pair (default 1+2)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cue", action="store_true", help="play countdown beeps on the Quad Cortex monitors and auto-trim")
    parser.add_argument("--technique", default="", help="technique id from the built-in list (its prompt and length are used)")
    parser.add_argument("--session", action="store_true", help="guided recording over the built-in technique list")
    parser.add_argument("--only", default="", help="comma-separated technique ids for --session")
    parser.add_argument("--skip-existing", action="store_true", help="session: skip takes already present in the index")
    parser.add_argument("--list", action="store_true", help="list matching audio devices and exit")
    parser.add_argument("--list-takes", action="store_true", help="list recorded takes and exit")
    args = parser.parse_args()

    if args.list:
        hostapis = sd.query_hostapis()
        for index, dev in enumerate(sd.query_devices()):
            if "Quad Cortex" in dev["name"] and dev["max_input_channels"] >= 2:
                print(index, dev["name"], hostapis[dev["hostapi"]]["name"], dev["max_input_channels"])
        return 0
    if args.list_takes:
        list_takes(args.out)
        return 0

    out_dir = args.out.resolve()
    device, dev, api = find_capture_device(args.pair)
    print(f"录音设备 #{device}: {dev['name']} [{api}] 通道 {args.channel} -> {SR} Hz / 24-bit mono WAV", flush=True)
    if args.cue:
        return run_cue(device, args, out_dir)
    if args.session:
        return run_session(device, args, out_dir)

    seconds = args.seconds if args.seconds is not None else 20.0
    audio, interrupted = record_stream(device, args.channel - 1, seconds, args.check)
    if len(audio) < SR // 10:
        print("录音太短（不足 0.1 秒），未保存。")
        return 1
    base = safe_stem(args.name) if args.name else safe_stem(
        "_".join(part for part in (args.guitar, args.pickup) if part) or "take")
    name = base if base.lower().endswith(".wav") else f"{base}.wav"
    meta = {
        "guitar": args.guitar, "pickup": args.pickup, "notes": args.notes,
        "recorded_at": now(), "input": f"INPUT {args.channel} (USB Dry Input {args.channel})",
        "truncated": interrupted,
    }
    wav_path, entry = save_take(out_dir, name, audio, meta)
    print_summary(wav_path, entry)
    print(f"  索引已更新：{out_dir / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
