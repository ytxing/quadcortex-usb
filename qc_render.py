"""Render DI clips through a tone recipe over the Quad Cortex USB 5/6 loopback.

Builds a temporary copy of the recipe with USB INPUT 5/6 -> USB OUTPUT 5/6 in a free
user slot, renders the requested TONE3000 DI clips through every requested scene on the
actual device, saves WAV files and level/spectrum metrics, then restores the live preset
and deletes the temporary slot.
"""

import argparse
import json
import struct
import time
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

from qc_catalog import DATA, ROOT, now, write_json
from qc_device import connection, current_summary, list_slots, load_library, snapshot_current
from qc_tone import (_prepare_blocks, _scene_names, _write_value, _read_live)

OUT_DEV = 28   # WASAPI Quad Cortex (5+6) playback
IN_DEV = 36    # WASAPI Quad Cortex (5+6) capture
SR = 48000
SCENE_LETTERS = "ABCDEFGH"
DI_DIR = ROOT / "data" / "tone3000-di"
TEST_NAME = "Cant Stop USB Test"


def read_wav24(path):
    with wave.open(str(path), "rb") as w:
        assert w.getnchannels() == 1 and w.getframerate() == SR and w.getsampwidth() == 3, path
        raw = w.readframes(w.getnframes())
    data = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
    value = data[:, 0] | (data[:, 1] << 8) | (data[:, 2] << 16)
    value = np.where(value >= 0x800000, value - 0x1000000, value)
    return (value / 8388608.0).astype(np.float64)


def write_wav16(path, mono, gain=1.0):
    data = np.clip(mono * gain, -1.0, 1.0)
    pcm = (data * 32767.0).astype("<i2")
    stereo = np.repeat(pcm[:, None], 2, axis=1).reshape(-1)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(stereo.tobytes())


def active_start(clip_name):
    analysis = json.loads((DI_DIR / "analysis.json").read_text(encoding="utf-8"))
    for item in analysis["files"]:
        if item["name"] == clip_name:
            return float(item.get("first_active_s", 0.0))
    return 0.0


def render_clip(clip, seconds, tail=0.35, settle=0.25):
    n_lead = int(SR * settle)
    n_clip = min(len(clip), int(SR * seconds))
    wave_out = np.concatenate([np.zeros(n_lead), clip[:n_clip], np.zeros(int(SR * tail))]).astype(np.float32)
    total = len(wave_out)
    stereo = np.stack([wave_out, wave_out], axis=1)
    state = {"out_pos": 0, "recording": False, "in_pos": 0}
    captured = []

    def out_cb(outdata, frames, time_info, status):
        start = state["out_pos"]
        chunk = stereo[start:start + frames]
        outdata[:len(chunk)] = chunk
        if len(chunk) < frames:
            outdata[len(chunk):] = 0
        state["out_pos"] += frames
        state["recording"] = True
        if state["out_pos"] >= n_lead:
            state["started_recording"] = True

    def in_cb(indata, frames, time_info, status):
        if state.get("started_recording"):
            captured.append(indata[:, 0].copy())

    state["started_recording"] = False
    with sd.InputStream(device=IN_DEV, channels=2, samplerate=SR, dtype="float32", blocksize=512, callback=in_cb):
        with sd.OutputStream(device=OUT_DEV, channels=2, samplerate=SR, dtype="float32", blocksize=512, callback=out_cb):
            while state["out_pos"] < total:
                time.sleep(0.02)
            time.sleep(0.15)
    recorded = np.concatenate(captured) if captured else np.zeros(0)
    # drop the lead-in; keep the clip plus tail
    out = recorded[n_lead:n_lead + n_clip + int(SR * tail)] if len(recorded) > n_lead else recorded
    return out.astype(np.float64)


def metrics(signal, label):
    if len(signal) == 0:
        return {"label": label, "error": "no audio captured"}
    peak = float(np.max(np.abs(signal)))
    rms = float(np.sqrt(np.mean(signal ** 2)))
    n = 4096
    hop = 1024
    if len(signal) < n:
        signal = np.pad(signal, (0, n - len(signal)))
    frames = np.lib.stride_tricks.sliding_window_view(signal, n)[::hop]
    window = np.hanning(n)
    spec = np.abs(np.fft.rfft(frames * window, axis=1)) ** 2
    freqs = np.fft.rfftfreq(n, 1 / SR)
    power = spec.sum(axis=0)
    total = float(power.sum()) + 1e-30
    centroid = float((freqs * power).sum() / total)

    def band(f1, f2):
        mask = (freqs >= f1) & (freqs < f2)
        return float(power[mask].sum() / total * 100)

    clipped = int(np.sum(np.abs(signal) >= 0.999))
    return {
        "label": label,
        "samples": int(len(signal)),
        "rms_dbfs": round(20 * np.log10(rms + 1e-12), 2),
        "peak_dbfs": round(20 * np.log10(peak + 1e-12), 2),
        "crest_db": round(20 * np.log10((peak + 1e-12) / (rms + 1e-12)), 2),
        "clipped_samples": clipped,
        "centroid_hz": round(centroid, 1),
        "lowmid_125_500_pct": round(band(125, 500), 1),
        "mid_500_2k_pct": round(band(500, 2000), 1),
        "high_2k_8k_pct": round(band(2000, 8000), 1),
        "air_8k_20k_pct": round(band(8000, 20000), 1),
    }


def build_usb_preset(device, recipe, slot):
    library = load_library()
    scene_names = _scene_names(recipe)
    blocks, scene_params = _prepare_blocks(device, recipe)
    for block in library.blocks(_read_live(device)):
        device.remove_block(block.row, block.column)
    time.sleep(0.8)
    device.set_chain_input(0, int(library.Input.USB_5_6))
    device.set_chain_output(0, int(library.Output.USB_5_6))
    for block in blocks:
        device.set_block(0, block["column"], block["model"])
    for block in blocks:
        for item in block["params"]:
            _write_value(device, 0, block["column"], block["model"], item["spec"], item["prepared"])
    for index, name in enumerate(scene_names):
        device.set_scene_label(index, name)
    for entry in scene_params:
        for index, prepared in enumerate(entry["values"]):
            _write_value(device, 0, entry["column"], entry["model"], entry["spec"], prepared,
                         scene=library.Scene(index), promote=(index == 0))
    from qc_bypass import set_scene_bypass
    for block in blocks:
        if block.get("bypass") is not None:
            set_scene_bypass(device, 0, block["column"], block["bypass"])
    actual = device.save_current_preset(library.Setlist.USER, slot, TEST_NAME,
                                        instrument=library.Instrument.GUITAR,
                                        default_scene=library.Scene.A, confirm=True)
    print(f"Saved render copy as {actual!r} at {library.position_to_slot(slot)}", flush=True)
    device.read_preset(library.Setlist.USER, slot, timeout=60)
    return scene_names


def delete_slot(device, slot, name):
    library = load_library()
    for attempt in range(6):
        try:
            entries = device.list_presets(library.Setlist.USER, timeout=15, include_empty=True)
            if any(e.name == name for e in entries):
                try:
                    device.delete_preset(library.Setlist.USER, name)
                except Exception:
                    pass
            elif len(entries) == 256 or attempt >= 3:
                return True
        except TimeoutError:
            pass
        time.sleep(2.0)
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--recipe", default="tones/cant-stop-blackcat.json")
    parser.add_argument("--slot", default="5H")
    parser.add_argument("--out", default="data/renders")
    parser.add_argument("--clips", nargs="+", default=["Mayer - Guitar.wav"])
    parser.add_argument("--di-dir", default="data/tone3000-di",
                        help="DI library folder with wav/ and analysis.json (e.g. data/di-own)")
    parser.add_argument("--seconds", type=float, default=7.0)
    parser.add_argument("--scenes", default="ABCDEFGH")
    parser.add_argument("--restore", default="5G")
    args = parser.parse_args()
    global DI_DIR
    DI_DIR = (ROOT / args.di_dir).resolve()
    recipe = json.loads((ROOT / args.recipe).read_text(encoding="utf-8"))
    out_dir = (ROOT / args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    with connection() as device:
        library = load_library()
        try:
            entries = list_slots(device)
            slot = library.slot_to_position(args.slot)
            if entries[slot].name == TEST_NAME:
                delete_slot(device, slot, TEST_NAME)
                slot_entries = list_slots(device)
                if not slot_entries[slot].name:
                    entries = slot_entries
            if entries[slot].name:
                raise RuntimeError(f"Slot {args.slot} is occupied by {entries[slot].name!r}")
            folder, metadata, _ = snapshot_current(device)
            print(f"Backed up current preset {metadata['preset']!r} -> {folder.relative_to(ROOT)}", flush=True)
            scene_names = build_usb_preset(device, recipe, slot)
            for clip_name in args.clips:
                clip_path = DI_DIR / "wav" / clip_name
                audio = read_wav24(clip_path)
                start = int(active_start(clip_name) * SR)
                clip = audio[start:]
                stem = clip_name.replace(".wav", "").replace(" ", "_").replace("'", "")
                for letter in args.scenes:
                    index = SCENE_LETTERS.index(letter)
                    device.switch_scene(library.Scene(index))
                    time.sleep(0.5)
                    rendered = render_clip(clip, args.seconds)
                    label = f"{stem} {letter} {scene_names[index]}"
                    m = metrics(rendered, label)
                    wav_path = out_dir / f"{stem}_{letter}_{scene_names[index].replace(' ', '-')}.wav"
                    write_wav16(wav_path, rendered)
                    m["file"] = str(wav_path.relative_to(ROOT))
                    results.append(m)
                    print(f"{label:<34} rms={m.get('rms_dbfs'):>6} peak={m.get('peak_dbfs'):>6} "
                          f"crest={m.get('crest_db'):>5} centroid={m.get('centroid_hz'):>7}Hz "
                          f"clip={m.get('clipped_samples')}", flush=True)
            write_json(out_dir / "summary.json", {"rendered_at": now(), "recipe": recipe.get("name"),
                                                  "revision": recipe.get("revision"), "seconds": args.seconds,
                                                  "results": results})
        except Exception:
            import traceback
            traceback.print_exc()
        finally:
            try:
                device.read_preset(library.Setlist.USER, args.restore, timeout=60)
                print("restored:", device.read_current_preset(timeout=15).name, flush=True)
                write_json(DATA / "current-state.json", current_summary(device))
            except Exception:
                import traceback
                traceback.print_exc()
            deleted = delete_slot(device, slot, TEST_NAME)
            print("temporary slot cleared:", deleted, flush=True)


if __name__ == "__main__":
    main()
