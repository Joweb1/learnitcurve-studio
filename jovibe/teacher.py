"""
Teacher Clip & User Audio Transcription / Alignment Engine for Jovibe Video Studio.

Directly supports the user's hybrid workflow:
  1. Ingests a user-uploaded master audio track (WAV/MP3/M4A), extracts word-level
     timestamps using `faster-whisper` (decoded via FFmpeg to 16 kHz mono float32 PCM
     to avoid PyAV compatibility crashes).
  2. Ingests externally generated ~10-second teacher clips (e.g. from Google Flow / Veo),
     extracts the teacher clip's embedded audio, transcribes what the teacher says,
     and fuzzy-matches it against the master narration word list to locate the exact
     `[timeline_start, timeline_end]` window!
  3. Normalizes the teacher clip with gentle speed adjustment clamped to `0.85x..1.20x`,
     optional end-frame clone hold (`tpad`), aspect-safe scale+pad, and muted source audio (`-an`)
     so the authoritative master narration stays seamless.
"""

from __future__ import annotations

import difflib
import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from .utils import MediaError, probe_media, run_ffmpeg, setup_logger

log = setup_logger("jovibe.teacher")


def decode_audio_16k_mono_float32(media_path: str | Path) -> np.ndarray:
    """
    Decode any audio or video file's audio stream into a 16 kHz mono float32 numpy array
    using FFmpeg directly (bypasses faster-whisper/PyAV `metadata_errors` incompatibilities).
    """
    p = Path(media_path)
    if not p.is_file():
        raise MediaError(f"Audio/video source not found: {p}")
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(p),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "f32le",
        "pipe:1",
    ]
    res = subprocess.run(cmd, capture_output=True, timeout=180)
    if res.returncode != 0 or not res.stdout:
        raise MediaError(f"Failed to extract audio from '{p}': {(res.stderr or b'').decode('utf-8', 'ignore')[:400]}")
    return np.frombuffer(res.stdout, dtype=np.float32).copy()


def transcribe_with_word_timestamps(
    media_path: str | Path,
    model_size: str = "base.en",
    language: str = "en",
) -> dict[str, Any]:
    """
    Extract transcript and word-level timestamps from an audio or video file via faster-whisper.
    Gracefully raises a clear error if faster-whisper is not installed.
    """
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. Install with `pip install faster-whisper` "
            "or pass a precomputed transcript JSON."
        ) from exc

    audio_16k = decode_audio_16k_mono_float32(media_path)
    duration_sec = round(len(audio_16k) / 16000.0, 3)
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio_16k, word_timestamps=True, language=language)

    words: list[dict[str, Any]] = []
    seg_texts: list[str] = []
    for seg in segments:
        seg_texts.append(seg.text.strip())
        if seg.words:
            for w in seg.words:
                tok = w.word.strip()
                if tok:
                    words.append(
                        {
                            "word": tok,
                            "start": round(float(w.start), 3),
                            "end": round(float(w.end), 3),
                        }
                    )
    return {
        "source": str(media_path),
        "duration_sec": duration_sec,
        "text": " ".join(seg_texts).strip(),
        "words": words,
    }


def _norm_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def match_clip_transcript_to_master(
    clip_text: str,
    master_words: list[dict[str, Any]],
    clip_duration_sec: float | None = None,
) -> dict[str, Any]:
    """
    Fuzzy sliding-window alignment matching a teacher clip's spoken transcript against
    the master narration word-timestamp array.
    Returns matched `[master_start_sec, master_end_sec]`, confidence score (`0..1`),
    and recommended speed ratio clamped safely to `[0.85, 1.20]`.
    """
    q_tokens = _norm_tokens(clip_text)
    m_tokens = [_norm_tokens(w.get("word", "")) for w in master_words]
    flat_master: list[tuple[str, float, float]] = []
    for w, toks in zip(master_words, m_tokens):
        for tk in toks:
            flat_master.append((tk, float(w["start"]), float(w["end"])))

    if not q_tokens or not flat_master:
        return {
            "matched": False,
            "confidence": 0.0,
            "master_start_sec": 0.0,
            "master_end_sec": clip_duration_sec or 0.0,
            "recommended_speed": 1.0,
            "matched_excerpt": "",
        }

    q_len = len(q_tokens)
    best_score = -1.0
    best_span = (0, min(len(flat_master), q_len))

    # Search window sizes around query token length (+/- 25%)
    min_w = max(1, int(q_len * 0.75))
    max_w = min(len(flat_master), max(min_w, int(q_len * 1.25) + 1))

    for win_len in range(min_w, max_w + 1):
        for i in range(0, len(flat_master) - win_len + 1):
            cand = [flat_master[j][0] for j in range(i, i + win_len)]
            score = difflib.SequenceMatcher(None, q_tokens, cand).ratio()
            if score > best_score:
                best_score = score
                best_span = (i, i + win_len)

    i0, i1 = best_span
    m_start = flat_master[i0][1]
    m_end = flat_master[i1 - 1][2]
    target_dur = max(0.5, m_end - m_start)
    raw_speed = (clip_duration_sec / target_dur) if (clip_duration_sec and clip_duration_sec > 0.2) else 1.0
    clamped_speed = round(max(0.85, min(1.20, raw_speed)), 4)

    return {
        "matched": best_score >= 0.45,
        "confidence": round(best_score, 4),
        "master_start_sec": round(m_start, 3),
        "master_end_sec": round(m_end, 3),
        "target_duration_sec": round(target_dur, 3),
        "clip_duration_sec": round(clip_duration_sec, 3) if clip_duration_sec else None,
        "recommended_speed": clamped_speed,
        "matched_excerpt": " ".join(flat_master[j][0] for j in range(i0, i1)),
    }


def prepare_teacher_segment(
    clip_path: str | Path,
    output_mp4: str | Path,
    target_duration: float,
    width: int,
    height: int,
    fps: int = 24,
    source_start: float = 0.0,
    source_end: float | None = None,
    speed: float | None = None,
    mute_audio: bool = True,
    pad_color: str = "#FCFBF7",
    crf: int = 20,
    preset: str = "veryfast",
) -> Path:
    """
    Trim, speed-clamp (0.85x..1.20x), scale+pad aspect-safely, clone-hold any trailing pause,
    and normalize an uploaded Teacher clip into a ready-to-concat H.264 segment.
    """
    info = probe_media(clip_path)
    if not info.get("has_video"):
        raise MediaError(f"Teacher clip has no video stream: {clip_path}")
    src_dur = float(info.get("duration_sec") or target_duration)
    s_end = min(src_dur, source_end) if source_end is not None else src_dur
    trim_dur = max(0.2, s_end - source_start)

    if speed is None:
        raw_speed = trim_dur / max(target_duration, 0.2)
        speed = max(0.85, min(1.20, raw_speed))
    else:
        speed = max(0.85, min(1.20, float(speed)))

    effective_dur = trim_dur / speed
    hold_pad = max(0.0, target_duration - effective_dur)

    vf_parts = [
        f"setpts=(PTS-STARTPTS)/{speed:.5f}",
        f"fps={fps}",
        f"scale={width}:{height}:force_original_aspect_ratio=decrease",
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={pad_color}",
    ]
    if hold_pad > 0.02:
        vf_parts.append(f"tpad=stop_mode=clone:stop_duration={hold_pad + 0.25:.3f}")
    vf_parts.append("setsar=1")

    out_p = Path(output_mp4)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    args = [
        "-ss",
        f"{source_start:.3f}",
        "-to",
        f"{s_end:.3f}",
        "-i",
        str(clip_path),
    ]
    if mute_audio:
        args.append("-an")
    args.extend(
        [
            "-vf",
            ",".join(vf_parts),
            "-t",
            f"{target_duration:.4f}",
            "-r",
            str(fps),
            "-c:v",
            "libx264",
            "-preset",
            preset,
            "-crf",
            str(crf),
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "2",
            str(out_p),
        ]
    )
    run_ffmpeg(args, desc=f"prepare_teacher_segment({Path(clip_path).name})")
    return out_p
