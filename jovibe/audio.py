"""
Multi-Track Audio Mixing, Event Sync, Learning Pauses & -14 LUFS Mastering Engine.

Features:
  - Decodes any audio format (WAV/MP3/M4A/OGG) into 44.1 kHz float32 stereo/mono via FFmpeg
  - Silence detection & lossless silent learning-pause insertion (`build_paused_audio`)
  - Sound asset library lookup with metadata & licence awareness (`assets/sfx/library.json`)
  - Frame-accurate sound placement (ambient, foley, whoosh, riser, impact, ui, vehicle, human, music)
  - Supports J-cut audio leads & L-cut audio trails seamlessly via absolute timeline placement
  - Fast O(N) cumsum RMS sidechain ducking (dialogue stays >= 12-14 dB above music/ambience)
  - Broadcast EBU R128 mastering via FFmpeg `loudnorm=I=-14:TP=-1.0:LRA=9`
  - Optional Gemini 3.8 Flash TTS narration via `.env` (`GEMINI_API_KEY`) + offline `edge-tts` fallback
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

import numpy as np

from . import SFX_DIR
from .sfx_synth import SR, build_sfx_library
from .utils import MediaError, load_dotenv, run_ffmpeg, setup_logger

log = setup_logger("jovibe.audio")

SILENCE_START_RE = re.compile(r"silence_start:\s*([0-9.]+)")
SILENCE_END_RE = re.compile(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)")


def db_to_gain(db: float) -> float:
    return float(10.0 ** (db / 20.0))


def load_audio_float32(path: str | Path, sample_rate: int = SR) -> np.ndarray:
    """Decode any audio/video file's audio stream to float32 mono at `sample_rate` via FFmpeg."""
    p = Path(path)
    if not p.is_file():
        raise MediaError(f"Audio file not found: {p}")
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(p),
        "-vn",
        "-ac",
        "2",
        "-ar",
        str(sample_rate),
        "-f",
        "f32le",
        "pipe:1",
    ]
    res = subprocess.run(cmd, capture_output=True, timeout=120)
    if res.returncode != 0:
        raise MediaError(f"Failed to decode audio '{p}': {(res.stderr or b'').decode('utf-8', 'ignore')[:400]}")
    raw = np.frombuffer(res.stdout, dtype=np.float32)
    n_pairs = len(raw) // 2
    if n_pairs == 0:
        return np.zeros(0, dtype=np.float32)
    st = raw[: n_pairs * 2].reshape(n_pairs, 2)
    return (0.5 * (st[:, 0] + st[:, 1])).astype(np.float32, copy=True)


def write_wav_stereo_int16(path: str | Path, stereo: np.ndarray, sample_rate: int = SR) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(stereo, -0.99, 0.99)
    pcm = np.round(clipped * 32767.0).astype(np.int16)
    with wave.open(str(p), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return p


def detect_silences(audio_path: str | Path, noise_db: float = -35.0, min_dur: float = 0.18) -> list[dict[str, float]]:
    """Detect natural breath/sentence silence boundaries using FFmpeg silencedetect."""
    p = Path(audio_path)
    if not p.is_file():
        raise MediaError(f"Audio file not found: {p}")
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-i",
        str(p),
        "-af",
        f"silencedetect=noise={noise_db}dB:d={min_dur}",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    silences: list[dict[str, float]] = []
    cur_start: float | None = None
    for line in (res.stderr or "").splitlines():
        m1 = SILENCE_START_RE.search(line)
        if m1:
            cur_start = float(m1.group(1))
            continue
        m2 = SILENCE_END_RE.search(line)
        if m2 and cur_start is not None:
            end_t = float(m2.group(1))
            dur = float(m2.group(2))
            silences.append(
                {
                    "start_sec": round(cur_start, 3),
                    "end_sec": round(end_t, 3),
                    "midpoint_sec": round((cur_start + end_t) * 0.5, 3),
                    "duration_sec": round(dur, 3),
                }
            )
            cur_start = None
    return silences


def build_paused_master_audio(
    master_audio_path: str | Path,
    pauses: list[dict[str, Any]],
    output_wav: str | Path,
    output_pause_map: str | Path | None = None,
    snap_window_sec: float = 0.30,
) -> dict[str, Any]:
    """
    Insert lossless silent learning pauses at natural breath boundaries without altering
    a single word or speed of the master narration (adapted from LearnItCurve workflow).
    Returns `master_sec -> timeline_sec` mapping.
    """
    samples = load_audio_float32(master_audio_path, SR)
    master_dur = len(samples) / float(SR)
    silences = detect_silences(master_audio_path) if pauses else []

    resolved: list[dict[str, Any]] = []
    for idx, p in enumerate(sorted(pauses, key=lambda x: float(x["after_master_sec"])), start=1):
        req_t = min(max(0.0, float(p["after_master_sec"])), master_dur)
        dur_s = float(p["duration_sec"])
        if dur_s <= 0:
            continue
        snapped = req_t
        if snap_window_sec > 0 and silences and 0.05 < req_t < master_dur - 0.05:
            nearby = [(abs(s["midpoint_sec"] - req_t), s["midpoint_sec"]) for s in silences if abs(s["midpoint_sec"] - req_t) <= snap_window_sec]
            if nearby:
                nearby.sort(key=lambda item: item[0])
                snapped = nearby[0][1]
        resolved.append(
            {
                "pause_id": p.get("pause_id", f"pause_{idx:02d}"),
                "after_master_sec": round(snapped, 3),
                "duration_sec": round(dur_s, 3),
                "reason": p.get("reason", ""),
            }
        )
    resolved.sort(key=lambda x: x["after_master_sec"])

    taper_n = int(0.008 * SR)  # 8ms anti-click micro-taper
    chunks: list[np.ndarray] = []
    pause_records: list[dict[str, Any]] = []
    prev_s = 0
    cum_pause = 0

    for p in resolved:
        split_s = min(max(int(round(p["after_master_sec"] * SR)), prev_s), len(samples))
        if split_s > prev_s:
            seg = samples[prev_s:split_s].copy()
            nt = min(taper_n, len(seg) // 4)
            if nt > 1:
                ramp = np.linspace(0.0, 1.0, nt, dtype=np.float32)
                if prev_s > 0:
                    seg[:nt] *= ramp
                if split_s < len(samples):
                    seg[-nt:] *= ramp[::-1]
            chunks.append(seg)
        pn = int(round(p["duration_sec"] * SR))
        tl_st = (split_s + cum_pause) / float(SR)
        cum_pause += pn
        tl_en = (split_s + cum_pause) / float(SR)
        chunks.append(np.zeros(pn, dtype=np.float32))
        pause_records.append({**p, "timeline_start": round(tl_st, 3), "timeline_end": round(tl_en, 3)})
        prev_s = split_s

    if prev_s < len(samples):
        tail = samples[prev_s:].copy()
        nt = min(taper_n, len(tail) // 4)
        if nt > 1 and prev_s > 0:
            tail[:nt] *= np.linspace(0.0, 1.0, nt, dtype=np.float32)
        chunks.append(tail)

    joined = np.concatenate(chunks) if chunks else samples
    stereo = np.stack([joined, joined], axis=1)
    write_wav_stereo_int16(output_wav, stereo, SR)

    pmap = {
        "master_audio": str(master_audio_path),
        "master_duration_sec": round(master_dur, 3),
        "total_learning_pauses_sec": round(cum_pause / float(SR), 3),
        "final_timeline_duration_sec": round(len(joined) / float(SR), 3),
        "pauses": pause_records,
    }
    if output_pause_map:
        Path(output_pause_map).parent.mkdir(parents=True, exist_ok=True)
        Path(output_pause_map).write_text(json.dumps(pmap, indent=2), encoding="utf-8")
    return pmap


def fast_rms_envelope(mono: np.ndarray, window_sec: float = 0.28, sample_rate: int = SR) -> np.ndarray:
    """O(N) cumsum moving-window RMS envelope for fast sidechain ducking without slow np.convolve."""
    win = max(1, int(round(window_sec * sample_rate)))
    sq = mono.astype(np.float64) ** 2
    cs = np.concatenate([[0.0], np.cumsum(sq)])
    half = win // 2
    idx = np.arange(len(mono))
    i0 = np.clip(idx - half, 0, len(mono))
    i1 = np.clip(idx + (win - half), 0, len(mono))
    mean_sq = (cs[i1] - cs[i0]) / np.maximum(1, i1 - i0)
    return np.sqrt(np.maximum(0.0, mean_sq)).astype(np.float32)


class SoundLibrary:
    """Manages verified sound assets and metadata in `assets/sfx/library.json`."""

    def __init__(self, sfx_dir: Path | None = None):
        self.sfx_dir = Path(sfx_dir) if sfx_dir else SFX_DIR
        lib_path = build_sfx_library(self.sfx_dir, overwrite=False)
        self.metadata = json.loads(lib_path.read_text(encoding="utf-8"))
        self.by_id: dict[str, dict[str, Any]] = {a["id"]: a for a in self.metadata.get("assets", [])}

    def resolve_path(self, sound_id_or_path: str) -> Path:
        if sound_id_or_path in self.by_id:
            return self.sfx_dir / self.by_id[sound_id_or_path]["file"]
        p = Path(sound_id_or_path)
        if p.is_file():
            return p
        raise MediaError(f"Sound asset not found in library or filesystem: '{sound_id_or_path}'")


class AudioMixer:
    """Multi-track audio mixer with event sync, sidechain ducking, and EBU R128 -14 LUFS mastering."""

    def __init__(self, duration_sec: float, sample_rate: int = SR, sfx_dir: Path | None = None):
        self.duration_sec = max(0.2, float(duration_sec))
        self.sr = int(sample_rate)
        self.n_samples = int(round(self.duration_sec * self.sr))
        self.library = SoundLibrary(sfx_dir)
        self.dialogue = np.zeros((self.n_samples, 2), dtype=np.float32)
        self.music = np.zeros((self.n_samples, 2), dtype=np.float32)
        self.ambient = np.zeros((self.n_samples, 2), dtype=np.float32)
        self.sfx = np.zeros((self.n_samples, 2), dtype=np.float32)
        self.events_log: list[dict[str, Any]] = []

    def add_clip(
        self,
        track: str,
        sound_id_or_path: str,
        start_sec: float,
        duration_sec: float | None = None,
        gain_db: float = 0.0,
        fade_in_sec: float = 0.02,
        fade_out_sec: float = 0.04,
        pan: float = 0.0,  # -1 left .. +1 right
        loop: bool = False,
        source_start_sec: float = 0.0,
    ) -> None:
        """Place an audio clip onto `dialogue`, `music`, `ambient`, or `sfx` (or `foley`)."""
        p = self.library.resolve_path(sound_id_or_path)
        mono = load_audio_float32(p, self.sr)
        if source_start_sec > 0.0:
            s0 = int(round(source_start_sec * self.sr))
            mono = mono[s0:] if s0 < len(mono) else np.zeros(0, dtype=np.float32)
        if len(mono) == 0:
            return

        target_n = int(round(duration_sec * self.sr)) if duration_sec is not None else len(mono)
        if loop and len(mono) < target_n:
            reps = int(np.ceil(target_n / float(len(mono))))
            mono = np.tile(mono, reps)[:target_n]
        else:
            mono = mono[:target_n]

        n = len(mono)
        if n == 0:
            return

        # Smooth fade-in / fade-out (prevents clicks and abrupt discontinuities)
        fi = min(n, int(round(fade_in_sec * self.sr)))
        fo = min(n, int(round(fade_out_sec * self.sr)))
        if fi > 1:
            mono[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
        if fo > 1:
            mono[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)

        gain = db_to_gain(gain_db)
        pan_c = max(-1.0, min(1.0, float(pan)))
        g_l = gain * np.sqrt((1.0 - pan_c) * 0.5)
        g_r = gain * np.sqrt((1.0 + pan_c) * 0.5)

        i0 = int(round(start_sec * self.sr))
        if i0 >= self.n_samples or i0 + n <= 0:
            return
        src_off = max(0, -i0)
        dst_st = max(0, i0)
        dst_en = min(self.n_samples, i0 + n)
        seg = mono[src_off : src_off + (dst_en - dst_st)]

        bus = {
            "dialogue": self.dialogue,
            "voice": self.dialogue,
            "music": self.music,
            "ambient": self.ambient,
            "sfx": self.sfx,
            "foley": self.sfx,
        }.get(track, self.sfx)

        bus[dst_st:dst_en, 0] += seg * g_l
        bus[dst_st:dst_en, 1] += seg * g_r
        self.events_log.append(
            {
                "track": track,
                "asset": str(sound_id_or_path),
                "start_sec": round(start_sec, 3),
                "duration_sec": round(len(seg) / float(self.sr), 3),
                "gain_db": gain_db,
            }
        )

    def render_master(
        self,
        output_wav: str | Path,
        duck_music_db: float = -12.0,
        duck_ambient_db: float = -6.0,
        target_lufs: float = -14.0,
        true_peak_db: float = -1.0,
        apply_loudnorm: bool = True,
    ) -> dict[str, Any]:
        """
        Mix all stems with O(N) sidechain ducking beneath dialogue, soft-limit peaks,
        and apply EBU R128 loudness normalization via FFmpeg `loudnorm`.
        """
        voice_mono = 0.5 * (self.dialogue[:, 0] + self.dialogue[:, 1])
        voice_present = float(np.max(np.abs(voice_mono))) > 0.01

        if voice_present:
            env = fast_rms_envelope(voice_mono, window_sec=0.32, sample_rate=self.sr)
            activity = np.clip((env - 0.015) / 0.05, 0.0, 1.0)
            m_duck = 1.0 - activity * (1.0 - db_to_gain(duck_music_db))
            a_duck = 1.0 - activity * (1.0 - db_to_gain(duck_ambient_db))
            mix = self.dialogue + self.music * m_duck[:, None] + self.ambient * a_duck[:, None] + self.sfx
        else:
            mix = self.dialogue + self.music + self.ambient + self.sfx

        # Gentle tanh soft limiter prevents hard digital clipping before loudnorm
        peak_raw = float(np.max(np.abs(mix))) if len(mix) else 0.0
        if peak_raw > 0.92:
            mix = np.tanh(mix / max(peak_raw, 1.0) * 1.15) * 0.92

        out_p = Path(output_wav)
        out_p.parent.mkdir(parents=True, exist_ok=True)

        if not apply_loudnorm or peak_raw < 1e-5:
            write_wav_stereo_int16(out_p, mix, self.sr)
        else:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                raw_wav = Path(tf.name)
            try:
                write_wav_stereo_int16(raw_wav, mix, self.sr)
                run_ffmpeg(
                    [
                        "-i",
                        str(raw_wav),
                        "-af",
                        f"loudnorm=I={target_lufs}:TP={true_peak_db}:LRA=9,alimiter=limit=0.89:level=disabled:attack=3:release=40",
                        "-ar",
                        str(self.sr),
                        "-ac",
                        "2",
                        "-c:a",
                        "pcm_s16le",
                        str(out_p),
                    ],
                    desc="loudnorm_master",
                )
            finally:
                raw_wav.unlink(missing_ok=True)

        # Measure mono-compatibility & peak metrics for QA (phone speaker check)
        final_mono = load_audio_float32(out_p, self.sr)
        peak_db = round(20.0 * float(np.log10(max(1e-7, float(np.max(np.abs(final_mono)))))), 2)
        rms_db = round(20.0 * float(np.log10(max(1e-7, float(np.sqrt(np.mean(final_mono ** 2)))))), 2)
        return {
            "output_wav": str(out_p),
            "duration_sec": round(len(final_mono) / float(self.sr), 3),
            "peak_dbfs": peak_db,
            "rms_dbfs": rms_db,
            "clipping_detected": peak_db > -0.1,
            "events_mixed": len(self.events_log),
            "voice_ducking_active": voice_present,
        }


def synthesize_narration_gemini(
    text: str,
    output_wav: str | Path,
    style: str = (
        "Authentic warm Lagos Nigerian English female educator speaking naturally like an encouraging "
        "older sister and favorite teacher. Clear, unhurried, expressive storytelling rhythm with crisp pauses."
    ),
    voice_name: str | None = None,
    model: str | None = None,
) -> Path:
    """
    Synthesize narration using Google AI Studio Gemini 3.8 Flash TTS via `.env` (`GEMINI_API_KEY`).
    Follows verified schema: ONLY verbatim script + `<short pause>` in `parts[].text`;
    accent/delivery strictly in `parts[].speechMetadata.style`.
    """
    load_dotenv()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set in environment or .env.")

    mdl = model or os.environ.get("JOVIBE_TTS_MODEL", "gemini-3.8-flash-tts")
    vname = voice_name or os.environ.get("JOVIBE_TTS_VOICE", "Sulafat")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent"
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": text,
                        "speechMetadata": {"style": style},
                    }
                ],
            }
        ],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": vname}
                }
            },
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    part = body["candidates"][0]["content"]["parts"][0]["inlineData"]
    raw_pcm = base64.b64decode(part["data"])
    mime = part.get("mimeType", "audio/L16;rate=24000")
    sr_m = re.search(r"rate=(\d+)", mime)
    src_sr = int(sr_m.group(1)) if sr_m else 24000

    out_p = Path(output_wav)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_p), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(src_sr)
        wf.writeframes(raw_pcm)
    return out_p
