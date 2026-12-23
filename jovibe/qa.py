"""
Automated Video Quality Control & Visual Contact-Sheet Generator for Jovibe Video Studio.

Validates:
  - Video codec (H.264), pixel format (yuv420p), exact resolution, aspect ratio, FPS
  - Audio codec (AAC), duration parity between video & audio streams (<= tolerance)
  - Audio peak & RMS sanity (no hard clipping, no accidental total silence)
  - Extracts evenly spaced frames & scene snapshots and stitches a labelled visual QA contact sheet
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from .audio import load_audio_float32
from .drawing import load_font
from .utils import probe_media


def verify_video_export(
    video_path: str | Path,
    expected_width: int | None = None,
    expected_height: int | None = None,
    expected_fps: int | None = None,
    min_duration_sec: float = 0.5,
    max_duration_sec: float | None = 600.0,
    require_audio: bool = True,
) -> dict[str, Any]:
    """Run comprehensive automated stream, codec, dimension, strict <=600s duration, and audio checks."""
    p = Path(video_path)
    issues: list[str] = []
    info = probe_media(p)

    if not info.get("has_video"):
        issues.append("Missing video stream.")
    else:
        if info.get("video_codec") != "h264":
            issues.append(f"Expected h264 video codec, got {info.get('video_codec')}.")
        if info.get("pix_fmt") != "yuv420p":
            issues.append(f"Expected yuv420p pixel format, got {info.get('pix_fmt')}.")
        if expected_width and info.get("width") != expected_width:
            issues.append(f"Expected width {expected_width}, got {info.get('width')}.")
        if expected_height and info.get("height") != expected_height:
            issues.append(f"Expected height {expected_height}, got {info.get('height')}.")
        if expected_fps and abs(float(info.get("fps", 0)) - expected_fps) > 0.5:
            issues.append(f"Expected fps ~{expected_fps}, got {info.get('fps')}.")

    dur = float(info.get("duration_sec") or 0.0)
    if dur < min_duration_sec:
        issues.append(f"Video duration {dur:.2f}s below minimum {min_duration_sec:.2f}s.")
    if max_duration_sec is not None and dur > max_duration_sec + 0.01:
        issues.append(
            f"Rendered video duration ({dur:.2f}s) exceeds strict 10-minute maximum ({max_duration_sec:.0f}s). "
            "Return project for revision or split into subtopics."
        )

    audio_metrics: dict[str, Any] = {}
    if require_audio:
        if not info.get("has_audio"):
            issues.append("Missing audio stream.")
        else:
            if info.get("audio_codec") != "aac":
                issues.append(f"Expected aac audio codec, got {info.get('audio_codec')}.")
            samples = load_audio_float32(p, sample_rate=22050)
            a_dur = len(samples) / 22050.0
            peak = float(np.max(np.abs(samples))) if len(samples) else 0.0
            rms = float(np.sqrt(np.mean(samples ** 2))) if len(samples) else 0.0
            peak_db = round(20.0 * math.log10(max(1e-7, peak)), 2)
            rms_db = round(20.0 * math.log10(max(1e-7, rms)), 2)
            audio_metrics = {
                "audio_duration_sec": round(a_dur, 3),
                "av_delta_sec": round(abs(dur - a_dur), 3),
                "peak_dbfs": peak_db,
                "rms_dbfs": rms_db,
            }
            if abs(dur - a_dur) > 0.6:
                issues.append(f"Audio/video duration mismatch: video={dur:.2f}s vs audio={a_dur:.2f}s.")
            if rms < 1e-4:
                issues.append("Audio stream appears silent (RMS near zero).")
            if peak_db > -0.05:
                issues.append(f"Audio clipping detected (peak {peak_db} dBFS).")

    return {
        "ok": len(issues) == 0,
        "video": str(p),
        "probe": info,
        "audio_metrics": audio_metrics,
        "issues": issues,
    }


def extract_contact_sheet(
    video_path: str | Path,
    output_png: str | Path,
    num_frames: int = 9,
    cols: int = 3,
    tile_width: int = 480,
) -> Path:
    """
    Extract evenly spaced frames straight from the rendered MP4 and stitch a labelled
    visual QA contact sheet so every video is visually verified before delivery.
    """
    info = probe_media(video_path)
    dur = max(0.2, float(info.get("duration_sec") or 1.0))
    w_src = int(info.get("width") or 16)
    h_src = int(info.get("height") or 9)
    tile_h = max(60, int(round(tile_width * (h_src / float(w_src)))))

    out_p = Path(output_png)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_p.parent / f".qa_tmp_{out_p.stem}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    tiles: list[tuple[float, Image.Image]] = []
    try:
        for i in range(num_frames):
            ts = round((i + 0.5) / float(num_frames) * dur, 2)
            ts = min(max(0.05, ts), max(0.05, dur - 0.08))
            jpg = tmp_dir / f"f_{i:02d}.png"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", f"{ts:.2f}", "-i", str(video_path), "-frames:v", "1", str(jpg)],
                check=False,
            )
            if jpg.is_file():
                im = Image.open(jpg).convert("RGB").resize((tile_width, tile_h), Image.Resampling.LANCZOS)
                tiles.append((ts, im))
    finally:
        for f in tmp_dir.glob("*"):
            f.unlink(missing_ok=True)
        tmp_dir.rmdir()

    if not tiles:
        raise RuntimeError(f"Could not extract QA frames from {video_path}")

    rows = math.ceil(len(tiles) / float(cols))
    pad = 16
    hdr = 42
    sheet_w = cols * tile_width + (cols + 1) * pad
    sheet_h = rows * tile_h + (rows + 1) * pad + hdr
    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 28, 36))
    d = ImageDraw.Draw(sheet)
    f_hdr = load_font("clean", 20)
    f_lbl = load_font("clean", 16)
    d.text((pad, 11), f"QA Contact Sheet: {Path(video_path).name} ({w_src}x{h_src}, {dur:.2f}s)", font=f_hdr, fill=(248, 250, 252))

    for idx, (ts, im) in enumerate(tiles):
        r, c = divmod(idx, cols)
        x = pad + c * (tile_width + pad)
        y = hdr + pad + r * (tile_h + pad)
        sheet.paste(im, (x, y))
        d.rectangle((x + 6, y + 6, x + 92, y + 32), fill=(15, 23, 42))
        d.text((x + 12, y + 10), f"t={ts:05.2f}s", font=f_lbl, fill=(253, 224, 71))

    sheet.save(out_p)
    return out_p
