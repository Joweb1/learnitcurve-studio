"""
Modular Multi-Track Video Editing & Assembly Engine for Jovibe Video Studio.

Supports:
  - Programmatic multi-track project timeline:
      video, animation, image, music, ambient, foley, sfx, dialogue, captions
  - Overlapping tracks with explicit start_time, end_time, duration, position, properties
  - Clip trimming, speed changes, cropping, scaling, color adjustments, text/image overlays
  - Pairwise constant-memory scene concatenation with all 13 transitions (including J/L-cuts)
  - Export presets (preview, 1080p 16:9, 720p low-RAM, 9:16 vertical, 1:1 square)
  - Versioned backups of previous final renders so work is never blindly overwritten
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .transitions import TRANSITION_CATALOG, apply_edge_fade, join_two_clips_xfade
from .utils import ConfigValidationError, MediaError, get_export_preset, probe_media, run_ffmpeg, setup_logger

log = setup_logger("jovibe.editor")

TRACK_NAMES = ("video", "animation", "image", "music", "ambient", "foley", "sfx", "dialogue", "captions")


@dataclass
class TimelineClip:
    clip_id: str
    track: str
    asset_path: str
    start_time: float
    duration: float
    source_start: float = 0.0
    source_end: float | None = None
    speed: float = 1.0
    transition_in: str = "hard_cut"
    transition_in_dur: float | None = None
    transition_out: str = "hard_cut"
    transition_out_dur: float | None = None
    position: tuple[float, float] = (0.0, 0.0)
    volume_db: float = 0.0
    fade_in: float = 0.0
    fade_out: float = 0.0
    properties: dict[str, Any] = field(default_factory=dict)

    @property
    def end_time(self) -> float:
        return round(self.start_time + self.duration, 4)

    def to_dict(self) -> dict[str, Any]:
        return {
            "clip_id": self.clip_id,
            "track": self.track,
            "asset_path": self.asset_path,
            "start_time": round(self.start_time, 4),
            "end_time": self.end_time,
            "duration": round(self.duration, 4),
            "source_start": self.source_start,
            "source_end": self.source_end,
            "speed": self.speed,
            "transition_in": self.transition_in,
            "transition_in_dur": self.transition_in_dur,
            "transition_out": self.transition_out,
            "transition_out_dur": self.transition_out_dur,
            "position": list(self.position),
            "volume_db": self.volume_db,
            "fade_in": self.fade_in,
            "fade_out": self.fade_out,
            "properties": dict(self.properties),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "TimelineClip":
        return cls(
            clip_id=str(d["clip_id"]),
            track=str(d["track"]),
            asset_path=str(d.get("asset_path", "")),
            start_time=float(d["start_time"]),
            duration=float(d["duration"]),
            source_start=float(d.get("source_start", 0.0)),
            source_end=d.get("source_end"),
            speed=float(d.get("speed", 1.0)),
            transition_in=str(d.get("transition_in", "hard_cut")),
            transition_in_dur=d.get("transition_in_dur"),
            transition_out=str(d.get("transition_out", "hard_cut")),
            transition_out_dur=d.get("transition_out_dur"),
            position=tuple(d.get("position", (0.0, 0.0))),
            volume_db=float(d.get("volume_db", 0.0)),
            fade_in=float(d.get("fade_in", 0.0)),
            fade_out=float(d.get("fade_out", 0.0)),
            properties=dict(d.get("properties", {})),
        )


@dataclass
class MultiTrackTimeline:
    """Interactive-ready programmatic multi-track timeline model."""

    project_id: str
    preset_name: str = "preview_landscape"
    clips: list[TimelineClip] = field(default_factory=list)

    def add_clip(self, clip: TimelineClip) -> "MultiTrackTimeline":
        if clip.track not in TRACK_NAMES:
            raise ConfigValidationError(f"Invalid track '{clip.track}'. Valid tracks: {', '.join(TRACK_NAMES)}")
        if clip.duration <= 0:
            raise ConfigValidationError(f"Clip '{clip.clip_id}' must have positive duration (got {clip.duration}).")
        self.clips.append(clip)
        return self

    def get_track(self, track_name: str) -> list[TimelineClip]:
        return sorted([c for c in self.clips if c.track == track_name], key=lambda c: c.start_time)

    def total_duration(self) -> float:
        if not self.clips:
            return 0.0
        return round(max(c.end_time for c in self.clips), 4)

    def validate(self) -> list[str]:
        issues: list[str] = []
        if not self.clips:
            issues.append("Timeline has zero clips.")
        seen: set[str] = set()
        for c in self.clips:
            if c.clip_id in seen:
                issues.append(f"Duplicate clip_id '{c.clip_id}'.")
            seen.add(c.clip_id)
            if c.duration <= 0:
                issues.append(f"Clip '{c.clip_id}' has non-positive duration.")
            if c.start_time < -0.001:
                issues.append(f"Clip '{c.clip_id}' starts at negative time {c.start_time}.")
            if c.transition_in not in TRANSITION_CATALOG:
                issues.append(f"Clip '{c.clip_id}' unknown transition_in '{c.transition_in}'.")
            if c.transition_out not in TRANSITION_CATALOG:
                issues.append(f"Clip '{c.clip_id}' unknown transition_out '{c.transition_out}'.")
        return issues

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "project_id": self.project_id,
            "preset_name": self.preset_name,
            "total_duration_sec": self.total_duration(),
            "tracks": list(TRACK_NAMES),
            "clips": [c.to_dict() for c in self.clips],
        }
        p.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "MultiTrackTimeline":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(
            project_id=str(data.get("project_id", "project")),
            preset_name=str(data.get("preset_name", "preview_landscape")),
            clips=[TimelineClip.from_dict(c) for c in data.get("clips", [])],
        )


class VideoEditor:
    """FFmpeg-backed modular video editor supporting trimming, effects, overlays, transitions & muxing."""

    def __init__(self, preset_name: str | None = None, fps_override: int | None = None):
        self.preset = get_export_preset(preset_name)
        self.width = int(self.preset["width"])
        self.height = int(self.preset["height"])
        self.fps = int(fps_override or self.preset["fps"])
        self.crf = int(self.preset["crf"])
        self.enc_preset = str(self.preset["preset"])
        self.audio_bitrate = str(self.preset.get("audio_bitrate", "192k"))
        self.sample_rate = int(self.preset.get("sample_rate", 48000))

    def trim_and_normalize_clip(
        self,
        input_mp4: str | Path,
        output_mp4: str | Path,
        start_sec: float = 0.0,
        duration_sec: float | None = None,
        speed: float = 1.0,
        crop: tuple[int, int, int, int] | None = None,  # (w, h, x, y)
        brightness: float = 0.0,
        contrast: float = 1.0,
        saturation: float = 1.0,
        mute_audio: bool = True,
    ) -> Path:
        """Trim, retime, crop, color-grade, and normalize any clip to studio stream specs."""
        probe_media(input_mp4)
        out_p = Path(output_mp4)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        vf: list[str] = []
        if abs(speed - 1.0) > 1e-3:
            vf.append(f"setpts=(PTS-STARTPTS)/{speed:.5f}")
        if crop is not None:
            cw, ch, cx, cy = crop
            vf.append(f"crop={cw}:{ch}:{cx}:{cy}")
        vf.extend(
            [
                f"fps={self.fps}",
                f"scale={self.width}:{self.height}:force_original_aspect_ratio=decrease",
                f"pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2:color=#141414",
                "setsar=1",
            ]
        )
        if abs(brightness) > 1e-3 or abs(contrast - 1.0) > 1e-3 or abs(saturation - 1.0) > 1e-3:
            vf.append(f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:saturation={saturation:.3f}")

        args = ["-ss", f"{start_sec:.3f}", "-i", str(input_mp4)]
        if mute_audio:
            args.append("-an")
        if duration_sec is not None:
            args.extend(["-t", f"{duration_sec:.4f}"])
        args.extend(
            [
                "-vf",
                ",".join(vf),
                "-r",
                str(self.fps),
                "-c:v",
                "libx264",
                "-preset",
                self.enc_preset,
                "-crf",
                str(self.crf),
                "-pix_fmt",
                "yuv420p",
                "-threads",
                "2",
                str(out_p),
            ]
        )
        run_ffmpeg(args, desc=f"trim_normalize({Path(input_mp4).name})")
        return out_p

    def overlay_image(
        self,
        base_mp4: str | Path,
        overlay_png: str | Path,
        output_mp4: str | Path,
        x: int = 0,
        y: int = 0,
        start_sec: float = 0.0,
        end_sec: float | None = None,
    ) -> Path:
        """Composite an RGBA image overlay onto a video segment over `[start_sec, end_sec]`."""
        probe_media(base_mp4)
        if not Path(overlay_png).is_file():
            raise MediaError(f"Overlay image not found: {overlay_png}")
        enable = f"gte(t,{start_sec:.3f})" if end_sec is None else f"between(t,{start_sec:.3f},{end_sec:.3f})"
        out_p = Path(output_mp4)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        run_ffmpeg(
            [
                "-i",
                str(base_mp4),
                "-i",
                str(overlay_png),
                "-filter_complex",
                f"[0:v][1:v]overlay={x}:{y}:enable='{enable}',format=yuv420p[vout]",
                "-map",
                "[vout]",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                self.enc_preset,
                "-crf",
                str(self.crf),
                "-pix_fmt",
                "yuv420p",
                "-threads",
                "2",
                str(out_p),
            ],
            desc="overlay_image",
        )
        return out_p

    def assemble_video_sequence(
        self,
        segments: list[dict[str, Any]],
        output_video_only_mp4: str | Path,
        work_dir: Path,
    ) -> dict[str, Any]:
        """
        Assemble an ordered sequence of normalized scene segments with per-boundary transitions
        (`hard_cut`, `cross_dissolve`, `whip_pan`, `wipe`, `zoom_transition`, `iris`, `fade_to_black`,
        `fade_from_black`, `match_cut`, `cut_on_action`, `smash_cut`, `j_cut`, `l_cut`).
        Returns exact visual cut timestamps for audio synchronization!
        """
        if not segments:
            raise ConfigValidationError("Cannot assemble empty segment sequence.")

        work_dir.mkdir(parents=True, exist_ok=True)
        out_p = Path(output_video_only_mp4)
        out_p.parent.mkdir(parents=True, exist_ok=True)

        # Preprocess first/last edge fades cleanly
        prepared: list[dict[str, Any]] = []
        for idx, seg in enumerate(segments):
            p = Path(seg["path"])
            probe_media(p)
            t_in = str(seg.get("transition_in", "hard_cut"))
            t_out = str(seg.get("transition_out", "hard_cut"))
            fi = float(seg.get("transition_in_dur") or 0.5) if (idx == 0 and t_in == "fade_from_black") else 0.0
            fo = float(seg.get("transition_out_dur") or 0.6) if (idx == len(segments) - 1 and t_out == "fade_to_black") else 0.0
            if fi > 0.01 or fo > 0.01:
                faded_p = work_dir / f"edge_{idx:03d}.mp4"
                apply_edge_fade(p, faded_p, fade_in_sec=fi, fade_out_sec=fo, fps=self.fps, crf=self.crf, preset=self.enc_preset)
                p = faded_p
            dur = float(probe_media(p).get("duration_sec") or 0.0)
            prepared.append({**seg, "resolved_path": str(p), "resolved_dur": dur})

        # Fold pairwise cleanly (constant RAM: only 2 clips decoded at any xfade step!)
        cur_path = Path(prepared[0]["resolved_path"])
        timeline_starts: list[dict[str, Any]] = [
            {"scene_id": prepared[0].get("scene_id", "scene_0"), "start_sec": 0.0, "duration_sec": prepared[0]["resolved_dur"]}
        ]
        cur_total_dur = prepared[0]["resolved_dur"]

        for idx in range(1, len(prepared)):
            nxt = prepared[idx]
            trans = str(nxt.get("transition_in", "hard_cut"))
            trans_dur = nxt.get("transition_in_dur")
            step_out = work_dir / f"join_{idx:03d}.mp4"
            res = join_two_clips_xfade(
                cur_path,
                nxt["resolved_path"],
                step_out,
                transition_name=trans,
                duration=trans_dur,
                fps=self.fps,
                crf=self.crf,
                preset=self.enc_preset,
            )
            overlap = float(res["overlap_sec"])
            nxt_start = max(0.0, cur_total_dur - overlap)
            timeline_starts.append(
                {
                    "scene_id": nxt.get("scene_id", f"scene_{idx}"),
                    "start_sec": round(nxt_start, 4),
                    "duration_sec": round(nxt["resolved_dur"], 4),
                    "transition_in": trans,
                    "overlap_sec": overlap,
                }
            )
            cur_path = step_out
            cur_total_dur = float(probe_media(cur_path).get("duration_sec") or res["duration_sec"])

        shutil.copy2(cur_path, out_p)
        return {
            "output": str(out_p),
            "total_duration_sec": round(cur_total_dur, 4),
            "scene_timings": timeline_starts,
        }

    def mux_final_mp4(
        self,
        video_mp4: str | Path,
        audio_wav: str | Path,
        output_mp4: str | Path,
        backup_existing: bool = True,
    ) -> Path:
        """Mux assembled H.264 video with mastered WAV audio into final web-ready MP4 (+faststart)."""
        v_info = probe_media(video_mp4)
        a_info = probe_media(audio_wav)
        if not v_info.get("has_video"):
            raise MediaError(f"Video track missing in {video_mp4}")
        if not a_info.get("has_audio"):
            raise MediaError(f"Audio track missing in {audio_wav}")

        out_p = Path(output_mp4)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        if backup_existing and out_p.is_file() and out_p.stat().st_size > 1024:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup = out_p.with_name(f"{out_p.stem}_prev_{stamp}{out_p.suffix}")
            shutil.copy2(out_p, backup)
            log.info("Backed up previous export to %s", backup.name)

        run_ffmpeg(
            [
                "-i",
                str(video_mp4),
                "-i",
                str(audio_wav),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                self.audio_bitrate,
                "-ar",
                str(self.sample_rate),
                "-shortest",
                "-movflags",
                "+faststart",
                str(out_p),
            ],
            desc=f"mux_final_mp4({out_p.name})",
        )
        return out_p
