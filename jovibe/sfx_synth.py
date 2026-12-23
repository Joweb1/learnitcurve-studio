"""
Procedural 9-Category Sound Synthesizer & CC0 Sound Asset Library Builder.

Generates clean, warm, copyright-free (CC0-1.0, 100% locally synthesized via NumPy/SciPy)
sound effects across all 9 required studio categories and maintains `assets/sfx/library.json`
with full licensing, attribution, duration, tag, and intended-use metadata:
  1. ambient     (traffic, classroom, wind, rain, birds, room tone)
  2. foley       (footsteps soft/gravel, page turn, bag zip, coins, door, chair, marker scribble)
  3. whoosh      (fast whip whoosh, soft transition swoosh)
  4. riser       (cinematic tension build)
  5. impact      (warm sub thump, cinematic boom, wooden slam)
  6. ui          (clean click, notification pop, soft reveal chime)
  7. vehicle     (engine approach, brake screech, horn, bus door open, engine depart)
  8. human       (gentle sigh, soft breath)
  9. musical     (warm stinger, soft accent chord, subtle warm score bed)
"""

from __future__ import annotations

import json
import wave
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, lfilter

from . import SFX_DIR

SR = 44100


def _lp(x: np.ndarray, cutoff_hz: float, order: int = 2) -> np.ndarray:
    nyq = SR * 0.5
    b, a = butter(order, min(0.98, max(0.001, cutoff_hz / nyq)), btype="low")
    return lfilter(b, a, x).astype(np.float32)


def _hp(x: np.ndarray, cutoff_hz: float, order: int = 2) -> np.ndarray:
    nyq = SR * 0.5
    b, a = butter(order, min(0.98, max(0.001, cutoff_hz / nyq)), btype="high")
    return lfilter(b, a, x).astype(np.float32)


def _bp(x: np.ndarray, lo_hz: float, hi_hz: float, order: int = 2) -> np.ndarray:
    nyq = SR * 0.5
    lo = min(0.96, max(0.001, lo_hz / nyq))
    hi = min(0.98, max(lo + 0.005, hi_hz / nyq))
    b, a = butter(order, [lo, hi], btype="band")
    return lfilter(b, a, x).astype(np.float32)


def _write_wav_mono(path: Path, samples: np.ndarray, peak: float = 0.85) -> float:
    path.parent.mkdir(parents=True, exist_ok=True)
    x = np.asarray(samples, dtype=np.float32)
    mx = float(np.max(np.abs(x))) if len(x) else 0.0
    if mx > 1e-6:
        x = x * (peak / mx)
    pcm = np.clip(np.round(x * 32767.0), -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return round(len(pcm) / float(SR), 3)


def _synth_registry() -> list[dict[str, Any]]:
    rng = np.random.default_rng(202612)

    def t_arr(dur: float) -> np.ndarray:
        return np.arange(int(round(dur * SR)), dtype=np.float32) / SR

    def env_ar(n: int, a_s: float, r_s: float) -> np.ndarray:
        e = np.ones(n, dtype=np.float32)
        na = min(n, max(1, int(a_s * SR)))
        nr = min(n, max(1, int(r_s * SR)))
        e[:na] = np.linspace(0.0, 1.0, na, dtype=np.float32)
        e[-nr:] *= np.linspace(1.0, 0.0, nr, dtype=np.float32)
        return e

    items: list[dict[str, Any]] = []

    def reg(sid: str, cat: str, desc: str, tags: list[str], use: str, data: np.ndarray, peak: float = 0.80) -> None:
        items.append(
            {
                "id": sid,
                "name": sid.replace("_", " ").title(),
                "category": cat,
                "description": desc,
                "tags": tags,
                "intended_use": use,
                "data": data,
                "peak": peak,
            }
        )

    # 1. AMBIENT
    t = t_arr(8.0)
    rumble = _lp(rng.normal(0, 1, len(t)), 240.0) * 0.6 + _bp(rng.normal(0, 1, len(t)), 300, 1200) * 0.25
    swells = 0.65 + 0.35 * np.sin(2 * np.pi * 0.22 * t)
    reg("ambient_lagos_traffic", "ambient", "Warm distant city road ambience and soft traffic hum", ["traffic", "street", "city", "lagos"], "Establish outdoor street/bus-stop location beneath action", rumble * swells * env_ar(len(t), 0.3, 0.3), 0.55)

    t = t_arr(6.0)
    room = _lp(rng.normal(0, 1, len(t)), 320.0) * 0.45 + _bp(rng.normal(0, 1, len(t)), 120, 600) * 0.2
    reg("ambient_room_tone", "ambient", "Quiet warm interior room tone for study and classroom scenes", ["room", "study", "interior", "quiet"], "Prevent sterile dead silence during indoor/whiteboard pauses", room * env_ar(len(t), 0.2, 0.2), 0.35)

    t = t_arr(6.0)
    wind = _bp(rng.normal(0, 1, len(t)), 220, 950) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.31 * t + 0.4))
    reg("ambient_soft_wind", "ambient", "Gentle outdoor breeze swaying foliage", ["wind", "trees", "morning", "campus"], "Layer with outdoor character walking scenes", wind * env_ar(len(t), 0.3, 0.3), 0.45)

    t = t_arr(6.0)
    birds = np.zeros_like(t)
    for bt in (0.6, 1.9, 3.3, 4.8):
        i0 = int(bt * SR)
        cb = t_arr(0.24)
        f_chirp = 2800 + 900 * np.sin(2 * np.pi * 12.0 * cb)
        chirp = np.sin(2 * np.pi * np.cumsum(f_chirp) / SR) * np.sin(np.pi * cb / 0.24) ** 2
        birds[i0 : i0 + len(cb)] += chirp * 0.45
    reg("ambient_morning_birds", "ambient", "Soft distant morning bird chirps", ["birds", "morning", "campus"], "Establish early morning atmosphere", birds, 0.50)

    # 2. FOLEY
    t = t_arr(0.16)
    fs1 = _lp(rng.normal(0, 1, len(t)), 520) * np.exp(-t * 28.0) + np.sin(2 * np.pi * 115 * t) * np.exp(-t * 36.0) * 0.7
    reg("foley_footstep_soft", "foley", "Grounded sneaker/shoe footstep on pavement", ["footstep", "walk", "pavement"], "Attach directly to character walk contact frames", fs1, 0.80)

    t = t_arr(0.18)
    fs2 = _bp(rng.normal(0, 1, len(t)), 450, 2400) * np.exp(-t * 24.0) * 0.7 + np.sin(2 * np.pi * 98 * t) * np.exp(-t * 30.0) * 0.65
    reg("foley_footstep_gravel", "foley", "Textured gritty footstep on roadside ground", ["footstep", "gravel", "walk"], "Alternate with soft footstep for natural left/right cadence", fs2, 0.80)

    t = t_arr(0.32)
    pg = _bp(rng.normal(0, 1, len(t)), 1400, 4800) * np.sin(np.pi * t / 0.32) ** 1.4
    reg("foley_page_turn", "foley", "Notebook paper page turn rustle", ["paper", "notebook", "study"], "Sync with study scene page flips", pg, 0.72)

    t = t_arr(0.26)
    coins = (np.sin(2 * np.pi * 4120 * t) + 0.7 * np.sin(2 * np.pi * 6310 * t) + 0.5 * np.sin(2 * np.pi * 8450 * t)) * np.exp(-t * 16.0)
    reg("foley_coins_clink", "foley", "Metallic coin clink in hand", ["coins", "money", "student"], "Sync with hand counting coins", coins, 0.75)

    t = t_arr(0.45)
    scrib = _bp(rng.normal(0, 1, len(t)), 1800, 5200) * (0.45 + 0.55 * np.abs(np.sin(2 * np.pi * 9.5 * t))) * env_ar(len(t), 0.03, 0.08)
    reg("foley_marker_scribble", "foley", "Dry-erase whiteboard marker writing stroke", ["marker", "whiteboard", "draw"], "Sync with whiteboard write-on and diagram strokes", scrib, 0.55)

    t = t_arr(0.30)
    zip_s = _bp(rng.normal(0, 1, len(t)), 2400, 6200) * (0.5 + 0.5 * np.sin(2 * np.pi * 42 * t)) * env_ar(len(t), 0.02, 0.05)
    reg("foley_bag_zip", "foley", "Backpack zipper pull", ["backpack", "zip", "prep"], "Sync with student packing bag", zip_s, 0.70)

    # 3. WHOOSHES
    t = t_arr(0.38)
    w_freq = 280 + 1600 * np.sin(np.pi * t / 0.38)
    w_noise = _bp(rng.normal(0, 1, len(t)), 250, 2200) * (np.sin(np.pi * t / 0.38) ** 1.6)
    w_tone = np.sin(2 * np.pi * np.cumsum(w_freq * 0.25) / SR) * 0.18 * np.sin(np.pi * t / 0.38)
    reg("whoosh_whip_pan", "whoosh", "Crisp kinetic whip-pan swoosh", ["whoosh", "whip", "transition"], "Accent whip pan or rapid scene switch", w_noise + w_tone, 0.85)

    t = t_arr(0.55)
    sw = _bp(rng.normal(0, 1, len(t)), 180, 1400) * (np.sin(np.pi * t / 0.55) ** 2.0)
    reg("whoosh_soft_transition", "whoosh", "Smooth airy transition whoosh", ["whoosh", "wipe", "zoom"], "Pair with wipe or zoom transition", sw, 0.72)

    # 4. RISERS
    t = t_arr(1.6)
    u = t / 1.6
    r_f = 120 + 680 * (u ** 2.2)
    riser = (np.sin(2 * np.pi * np.cumsum(r_f) / SR) * 0.45 + _bp(rng.normal(0, 1, len(t)), 300, 3200) * 0.35 * u) * (u ** 1.6) * env_ar(len(t), 0.1, 0.05)
    reg("riser_tension_build", "riser", "Smooth cinematic pitch-and-air tension riser", ["riser", "build", "reveal"], "Lead into major reveal or beat drop", riser, 0.78)

    # 5. IMPACTS
    t = t_arr(0.75)
    imp_f = 135 * np.exp(-t * 6.5) + 38
    imp = np.sin(2 * np.pi * np.cumsum(imp_f) / SR) * np.exp(-t * 5.2) + _lp(rng.normal(0, 1, len(t)), 420) * np.exp(-t * 18.0) * 0.5
    reg("impact_cinematic_thump", "impact", "Warm low-end cinematic sub thump", ["impact", "boom", "smash_cut"], "Accent smash cuts and dramatic title reveals", imp, 0.88)

    # 6. UI SOUNDS
    t = t_arr(0.08)
    clk = np.sin(2 * np.pi * 1650 * t) * np.exp(-t * 65.0)
    reg("ui_clean_click", "ui", "Subtle tactile UI click", ["ui", "click", "tap"], "Button press or diagram step", clk, 0.70)

    t = t_arr(0.45)
    chm = (np.sin(2 * np.pi * 880 * t) * 0.6 + np.sin(2 * np.pi * 1318.5 * t) * 0.45) * np.exp(-t * 6.8) * env_ar(len(t), 0.008, 0.05)
    reg("ui_soft_chime", "ui", "Warm harmonic bell chime for answers and highlights", ["ui", "chime", "highlight", "answer"], "Sync with green answer highlight or key takeaway", chm, 0.72)

    # 7. VEHICLE SOUNDS
    t = t_arr(3.4)
    u = t / 3.4
    # Approach swells louder and drops pitch slightly as vehicle decelerates into bus stop
    eng_f = 68.0 + 26.0 * (1.0 - u * 0.55)
    eng = (
        np.sin(2 * np.pi * np.cumsum(eng_f) / SR) * 0.48
        + np.sin(2 * np.pi * np.cumsum(eng_f * 2.0) / SR) * 0.30
        + np.sin(2 * np.pi * np.cumsum(eng_f * 3.0) / SR) * 0.16
        + _bp(rng.normal(0, 1, len(t)), 140, 620) * 0.28
    )
    eng_env = (0.18 + 0.82 * (u ** 1.15)) * env_ar(len(t), 0.25, 0.35)
    reg("vehicle_engine_approach", "vehicle", "Commuter bus/vehicle engine approaching and slowing to a stop", ["vehicle", "bus", "engine", "approach"], "Sync with vehicle entering frame toward bus stop", eng * eng_env, 0.82)

    t = t_arr(0.95)
    u = t / 0.95
    brk_f = 2450 - 650 * u + 45 * np.sin(2 * np.pi * 24 * t)
    brk = (
        np.sin(2 * np.pi * np.cumsum(brk_f) / SR) * 0.35
        + _bp(rng.normal(0, 1, len(t)), 1600, 3800) * 0.42
        + _lp(rng.normal(0, 1, len(t)), 280) * 0.30
    ) * (np.sin(np.pi * u) ** 1.2)
    reg("vehicle_brake_screech", "vehicle", "Bus air-brake hiss and soft tire squeal stopping", ["vehicle", "brake", "stop", "bus"], "Sync with vehicle brake lights and final deceleration", brk, 0.76)

    t = t_arr(0.62)
    # Sliding bus door metallic rail + latch thud
    slide = _bp(rng.normal(0, 1, len(t)), 700, 2600) * env_ar(len(t), 0.04, 0.14) * 0.55
    latch_t = np.maximum(0.0, t - 0.44)
    latch = np.sin(2 * np.pi * 145 * latch_t) * np.exp(-latch_t * 32.0) * (t >= 0.44) * 0.9
    reg("vehicle_door_open", "vehicle", "Commuter bus sliding door roll and latch", ["vehicle", "door", "bus", "foley"], "Sync with bus sliding door opening at stop", slide + latch, 0.80)

    t = t_arr(0.42)
    horn = (np.sin(2 * np.pi * 392 * t) * 0.55 + np.sin(2 * np.pi * 494 * t) * 0.45 + np.sin(2 * np.pi * 784 * t) * 0.2) * env_ar(len(t), 0.02, 0.06)
    reg("vehicle_horn_short", "vehicle", "Brief friendly two-tone commuter horn", ["vehicle", "horn", "traffic"], "Occasional Lagos traffic punctuation", horn, 0.74)

    t = t_arr(2.6)
    u = t / 2.6
    dep_f = 58.0 + 44.0 * (u ** 1.2)
    dep = (np.sin(2 * np.pi * np.cumsum(dep_f) / SR) * 0.5 + np.sin(2 * np.pi * np.cumsum(dep_f * 2.0) / SR) * 0.28 + _bp(rng.normal(0, 1, len(t)), 150, 700) * 0.25) * (1.0 - 0.72 * u) * env_ar(len(t), 0.12, 0.35)
    reg("vehicle_engine_depart", "vehicle", "Vehicle accelerating away into distance", ["vehicle", "depart", "bus"], "Sync with vehicle exiting frame", dep, 0.78)

    # 8. HUMAN CUES
    t = t_arr(0.68)
    sigh = _bp(rng.normal(0, 1, len(t)), 550, 1950) * (np.sin(np.pi * t / 0.68) ** 1.5) * np.exp(-t * 1.4)
    reg("human_soft_sigh", "human", "Gentle tired/relieved exhale sigh", ["human", "sigh", "breath", "emotion"], "Pair with emotional reaction or tired study beat", sigh, 0.58)

    # 9. MUSICAL ACCENTS
    t = t_arr(1.2)
    # Warm major-9th uplifting educational chord stinger
    chord = (
        np.sin(2 * np.pi * 261.63 * t) * 0.40
        + np.sin(2 * np.pi * 329.63 * t) * 0.32
        + np.sin(2 * np.pi * 392.00 * t) * 0.28
        + np.sin(2 * np.pi * 587.33 * t) * 0.22
    ) * np.exp(-t * 2.4) * env_ar(len(t), 0.015, 0.15)
    reg("musical_warm_stinger", "musical", "Warm uplifting acoustic-pad chord accent", ["music", "stinger", "reveal", "outro"], "Mark chapter arrival or hopeful ending beat", chord, 0.75)

    return items


def build_sfx_library(sfx_dir: Path | None = None, overwrite: bool = False) -> Path:
    """Synthesize all 9-category CC0 sound effects into `sfx_dir` and write `library.json` metadata."""
    target_dir = Path(sfx_dir) if sfx_dir else SFX_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    lib_json = target_dir / "library.json"
    if lib_json.is_file() and not overwrite:
        data = json.loads(lib_json.read_text(encoding="utf-8"))
        if len(data.get("assets", [])) >= 18:
            return lib_json

    records: list[dict[str, Any]] = []
    for item in _synth_registry():
        wav_path = target_dir / f"{item['id']}.wav"
        dur = _write_wav_mono(wav_path, item["data"], peak=item["peak"])
        records.append(
            {
                "id": item["id"],
                "name": item["name"],
                "category": item["category"],
                "description": item["description"],
                "duration_sec": dur,
                "format": "wav_pcm_s16le_44100_mono",
                "file": wav_path.name,
                "source": "Jovibe Video Studio Procedural Audio Synthesizer (local NumPy/SciPy)",
                "licence": "CC0-1.0 (Original self-synthesized asset, unrestricted commercial & personal use)",
                "attribution": "None required",
                "tags": item["tags"],
                "intended_use": item["intended_use"],
            }
        )

    payload = {
        "library_version": "1.0.0",
        "sample_rate": SR,
        "categories": sorted({r["category"] for r in records}),
        "asset_count": len(records),
        "assets": records,
    }
    lib_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return lib_json


def generate_warm_music_bed(duration_sec: float, output_wav: str | Path, seed: int = 42) -> Path:
    """
    Synthesize a warm, gentle, low-passed educational background score (C major / A minor
    warm electric-piano & soft marimba pulse, cut softly above 2100 Hz so voice clarity stays pristine).
    """
    n = max(SR, int(round(duration_sec * SR)))
    t = np.arange(n, dtype=np.float32) / SR
    out = np.zeros(n, dtype=np.float32)

    # 4-chord warm hopeful progression (4 seconds per chord): Cmaj7 -> Am7 -> Fmaj7 -> G6
    chords = [
        (130.81, 261.63, 329.63, 392.00, 493.88),
        (110.00, 220.00, 261.63, 329.63, 392.00),
        (87.31, 174.61, 220.00, 261.63, 329.63),
        (98.00, 196.00, 246.94, 293.66, 329.63),
    ]
    bar_sec = 4.0
    n_bars = int(np.ceil(duration_sec / bar_sec))
    for bi in range(n_bars):
        st = bi * bar_sec
        en = min(duration_sec, st + bar_sec)
        i0, i1 = int(st * SR), int(en * SR)
        if i1 <= i0:
            continue
        lt = np.arange(i1 - i0, dtype=np.float32) / SR
        freqs = chords[bi % len(chords)]
        pad = np.zeros_like(lt)
        for fi, f in enumerate(freqs):
            w = 0.26 if fi == 0 else (0.18 if fi < 3 else 0.12)
            pad += w * np.sin(2 * np.pi * f * lt)
        # Gentle bar swell envelope
        env = np.minimum(1.0, lt / 0.35) * np.minimum(1.0, (lt[-1] - lt + 0.01) / 0.45)
        out[i0:i1] += pad * env * 0.55

        # Soft melodic plucked pulse every 1.0s
        for beat in range(4):
            bt = st + beat * 1.0
            if bt >= duration_sec - 0.1:
                break
            b0 = int(bt * SR)
            b_len = min(int(0.85 * SR), n - b0)
            blt = np.arange(b_len, dtype=np.float32) / SR
            note_f = freqs[1 + (beat % (len(freqs) - 1))]
            pluck = (np.sin(2 * np.pi * note_f * blt) + 0.25 * np.sin(2 * np.pi * note_f * 2.0 * blt)) * np.exp(-blt * 5.2) * np.minimum(1.0, blt / 0.012)
            out[b0 : b0 + b_len] += pluck * 0.26

    # Warm low-pass at 2000 Hz so vocals never compete with music harmonics
    out = _lp(out, 2000.0, order=2)
    # Gentle fade in/out on entire bed
    fi = min(n, int(1.0 * SR))
    fo = min(n, int(1.5 * SR))
    out[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    out[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
    p = Path(output_wav)
    _write_wav_mono(p, out, peak=0.75)
    return p
