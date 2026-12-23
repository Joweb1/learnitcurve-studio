"""
Core utilities, environment diagnostics, FFmpeg/ffprobe wrappers, logging,
preset/palette loading, and structured error types for Jovibe Video Studio.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import CONFIG_DIR, FONTS_DIR, STUDIO_ROOT


class JovibeError(Exception):
    """Base error for Jovibe Video Studio."""


class EnvironmentErrorJovibe(JovibeError):
    """Raised when required tools, packages, or disk space are unavailable."""


class ConfigValidationError(JovibeError):
    """Raised when a storyboard, character, or timeline config is invalid."""


class RenderError(JovibeError):
    """Raised when frame generation or FFmpeg encoding fails."""


class MediaError(JovibeError):
    """Raised when an input media asset is missing, unsupported, or corrupted."""


def setup_logger(name: str = "jovibe", log_file: Path | None = None, level: int = logging.INFO) -> logging.Logger:
    """Create or retrieve a structured logger that writes cleanly to stderr and optionally a run log file."""
    logger = logging.getLogger(name)
    logger.setLevel(level)
    if not logger.handlers:
        fmt = logging.Formatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s", datefmt="%H:%M:%S")
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        logger.addHandler(sh)
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        abs_str = str(log_file.resolve())
        existing = [h for h in logger.handlers if isinstance(h, logging.FileHandler) and h.baseFilename == abs_str]
        if not existing:
            fh = logging.FileHandler(abs_str, encoding="utf-8")
            fh.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s"))
            logger.addHandler(fh)
    return logger


def load_dotenv(env_path: Path | None = None) -> dict[str, str]:
    """Lightweight .env loader (no external dependency required). Never prints secret values."""
    loaded: dict[str, str] = {}
    candidates = [env_path] if env_path else [Path.cwd() / ".env", STUDIO_ROOT / ".env"]
    for cand in candidates:
        if cand and cand.is_file():
            for raw_line in cand.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
                    loaded[k] = "<loaded>"
            break
    return loaded


def check_disk_space(path: Path, min_mb: int = 200) -> dict[str, Any]:
    """Verify sufficient free disk space before launching a render."""
    target = path if path.exists() else path.parent
    target.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(str(target))
    free_mb = round(usage.free / (1024 * 1024), 1)
    ok = free_mb >= min_mb
    if not ok:
        raise EnvironmentErrorJovibe(
            f"Insufficient disk space at {target}: {free_mb:.1f} MB free, minimum required {min_mb} MB."
        )
    return {"path": str(target), "free_mb": free_mb, "min_mb": min_mb, "ok": ok}


def check_environment(require_ffmpeg: bool = True, min_disk_mb: int = 200) -> dict[str, Any]:
    """Inspect host OS, architecture, FFmpeg, core Python libs, and optional adapters."""
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    ffmpeg_ver = None
    if ffmpeg_bin:
        try:
            r = subprocess.run([ffmpeg_bin, "-version"], capture_output=True, text=True, timeout=10)
            if r.returncode == 0 and r.stdout:
                ffmpeg_ver = r.stdout.splitlines()[0].strip()
        except Exception:
            ffmpeg_ver = "unknown"

    if require_ffmpeg and (not ffmpeg_bin or not ffprobe_bin):
        raise EnvironmentErrorJovibe(
            "FFmpeg and ffprobe are required on PATH. Install on Ubuntu with: sudo apt-get install -y ffmpeg"
        )

    core_pkgs = ["PIL", "numpy", "scipy"]
    opt_pkgs = ["faster_whisper", "edge_tts", "playwright", "yaml"]
    pkg_status: dict[str, dict[str, Any]] = {}
    missing_core: list[str] = []

    for pkg in core_pkgs + opt_pkgs:
        try:
            mod = __import__(pkg)
            pkg_status[pkg] = {
                "installed": True,
                "version": getattr(mod, "__version__", "installed"),
                "required": pkg in core_pkgs,
            }
        except Exception:
            pkg_status[pkg] = {"installed": False, "version": None, "required": pkg in core_pkgs}
            if pkg in core_pkgs:
                missing_core.append(pkg)

    if missing_core:
        raise EnvironmentErrorJovibe(
            f"Missing required Python packages: {', '.join(missing_core)}. "
            "Install with: pip install pillow numpy scipy"
        )

    disk = check_disk_space(STUDIO_ROOT, min_mb=min_disk_mb)
    fonts = sorted(p.name for p in FONTS_DIR.glob("*.ttf")) if FONTS_DIR.is_dir() else []

    return {
        "ok": True,
        "os": platform.system(),
        "release": platform.release(),
        "arch": platform.machine(),
        "is_arm64": platform.machine().lower() in {"aarch64", "arm64"},
        "is_termux": "com.termux" in os.environ.get("PREFIX", ""),
        "python": platform.python_version(),
        "ffmpeg": {"path": ffmpeg_bin, "version": ffmpeg_ver},
        "ffprobe": {"path": ffprobe_bin},
        "packages": pkg_status,
        "node_available": shutil.which("node") is not None,
        "disk": disk,
        "bundled_fonts": fonts,
    }


def load_export_presets() -> dict[str, Any]:
    path = CONFIG_DIR / "export_presets.json"
    if not path.is_file():
        raise ConfigValidationError(f"Missing export presets config: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def get_export_preset(preset_name: str | None = None) -> dict[str, Any]:
    data = load_export_presets()
    name = (
        preset_name
        or os.environ.get("JOVIBE_DEFAULT_PRESET")
        or data.get("default_preset")
        or data.get("default_dev_preset")
        or "landscape_1080p"
    )
    presets = data.get("presets", {})
    if name not in presets:
        raise ConfigValidationError(
            f"Unknown export preset '{name}'. Available presets: {', '.join(sorted(presets.keys()))}"
        )
    out = dict(presets[name])
    out["name"] = name
    return out


def load_palettes() -> dict[str, dict[str, str]]:
    path = CONFIG_DIR / "palettes.json"
    if not path.is_file():
        raise ConfigValidationError(f"Missing palettes config: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def get_palette(name: str = "warm_earthy") -> dict[str, str]:
    palettes = load_palettes()
    if name not in palettes:
        raise ConfigValidationError(f"Unknown palette '{name}'. Available: {', '.join(sorted(palettes.keys()))}")
    return dict(palettes[name])


def run_ffmpeg(args: list[str], desc: str = "ffmpeg", timeout: int = 300) -> subprocess.CompletedProcess[str]:
    """Execute FFmpeg safely with clear diagnostics on failure."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise EnvironmentErrorJovibe("ffmpeg binary not found on PATH.")
    cmd = [ffmpeg_bin, "-y", "-hide_banner", "-v", "error", *args]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RenderError(f"FFmpeg timed out after {timeout}s during {desc}.") from exc
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip()
        raise RenderError(f"FFmpeg failed during {desc} (exit {res.returncode}): {err[:800]}")
    return res


def probe_media(path: str | Path) -> dict[str, Any]:
    """Inspect a video/audio/image asset with ffprobe and raise MediaError if unreadable/corrupt."""
    p = Path(path)
    if not p.is_file():
        raise MediaError(f"Media file not found: {p}")
    if p.stat().st_size == 0:
        raise MediaError(f"Media file is empty (0 bytes): {p}")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        raise EnvironmentErrorJovibe("ffprobe binary not found on PATH.")
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration,size,bit_rate,format_name:stream=index,codec_type,codec_name,pix_fmt,width,height,r_frame_rate,nb_frames,sample_rate,channels",
        "-of",
        "json",
        str(p),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        raise MediaError(f"Corrupted or unsupported media '{p}': {(res.stderr or '').strip()}")
    try:
        raw = json.loads(res.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise MediaError(f"Invalid ffprobe output for '{p}': {exc}") from exc

    fmt = raw.get("format", {})
    streams = raw.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur_raw = fmt.get("duration")
    info: dict[str, Any] = {
        "path": str(p),
        "size_bytes": p.stat().st_size,
        "format_name": fmt.get("format_name"),
        "duration_sec": round(float(dur_raw), 4) if dur_raw not in (None, "N/A") else None,
        "has_video": v_stream is not None,
        "has_audio": a_stream is not None,
    }
    if v_stream:
        fps_str = v_stream.get("r_frame_rate", "0/1")
        try:
            num, den = fps_str.split("/")
            fps_val = round(float(num) / max(float(den), 1.0), 3)
        except Exception:
            fps_val = 0.0
        info.update(
            {
                "video_codec": v_stream.get("codec_name"),
                "pix_fmt": v_stream.get("pix_fmt"),
                "width": int(v_stream.get("width", 0)),
                "height": int(v_stream.get("height", 0)),
                "fps": fps_val,
                "r_frame_rate": fps_str,
            }
        )
    if a_stream:
        info.update(
            {
                "audio_codec": a_stream.get("codec_name"),
                "sample_rate": int(a_stream.get("sample_rate", 0)),
                "channels": int(a_stream.get("channels", 0)),
            }
        )
    return info


def snap_duration_to_fps(duration_sec: float, fps: int) -> tuple[int, float]:
    """Return (exact_frame_count, snapped_duration_sec) so multi-scene concatenation never drifts."""
    frames = max(1, int(round(duration_sec * fps)))
    return frames, round(frames / float(fps), 6)
