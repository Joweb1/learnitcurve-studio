"""
Streaming Frame & Scene Render Engine for Jovibe Video Studio.

Renders:
  - `cartoon_2d` scenes (multi-layer parallax background + vehicles + articulated characters
    + camera rig + optional captions + warm paper grain & vignette)
  - `whiteboard` scenes (clean watermark-free plain whiteboard with progressive math/diagrams
    and bit-identical frame caching during stationary holds)
  - `teacher` scenes (normalizes uploaded Google Flow / Veo clips OR renders an expressive
    animated Studio Teacher Presenter frame when building a preview before Flow clips arrive!)
  - `still_image` / `uploaded_clip` scenes

Pipes raw RGB24 frames directly into FFmpeg stdin so RAM stays low (~80–160 MB)
and disk never fills with thousands of uncompressed PNG frames.
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from .camera import CameraEngine, CameraMove
from .character import DEFAULT_CHARACTERS, CharacterRig, CharacterSpec
from .drawing import (
    adjust_color,
    draw_organic_polygon,
    draw_organic_stroke,
    generate_paper_texture,
    hex_to_rgba,
    load_font,
)
from .scene import EnvironmentRenderer, VehicleActor
from .teacher import prepare_teacher_segment
from .utils import RenderError, check_disk_space, get_export_preset, run_ffmpeg, setup_logger, snap_duration_to_fps
from .whiteboard import WhiteboardSceneRenderer

log = setup_logger("jovibe.render")


def draw_caption_overlay(
    img: Image.Image,
    caption_text: str,
    highlight_word_idx: int = -1,
    style: str = "clean_bottom",
) -> Image.Image:
    """
    Draw crisp, readable captions positioned cleanly in the lower safe area
    (well clear of character faces and core diagrams).
    """
    if not caption_text.strip():
        return img
    caption_text = caption_text.replace("→", "->").replace("←", "<-")
    w, h = img.size
    sc = min(w / 1920.0, h / 1080.0)
    fsize = max(16, int(round(40 * sc)))
    font = load_font("clean", fsize)

    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    words = caption_text.strip().split()
    full_bb = font.getbbox(" ".join(words))
    tw = full_bb[2] - full_bb[0]
    th = full_bb[3] - full_bb[1]

    pad_x = int(26 * sc)
    pad_y = int(14 * sc)
    cx = w * 0.5
    cy = h * 0.915
    x0 = cx - tw * 0.5 - pad_x
    y0 = cy - th * 0.5 - pad_y
    x1 = cx + tw * 0.5 + pad_x
    y1 = cy + th * 0.5 + pad_y
    d.rounded_rectangle((x0, y0, x1, y1), radius=int(16 * sc), fill=(20, 24, 33, 205))

    cur_x = cx - tw * 0.5
    space_w = font.getlength(" ")
    for i, wd in enumerate(words):
        col = (253, 224, 71, 255) if i == highlight_word_idx else (248, 250, 252, 255)
        d.text((cur_x, cy), wd, font=font, fill=col, anchor="lm")
        cur_x += font.getlength(wd) + space_w

    base = img.convert("RGBA")
    base.alpha_composite(layer)
    return base.convert("RGB")


def _active_caption_for_time(captions: list[dict[str, Any]], t: float) -> tuple[str, int]:
    """Return (caption_text, active_word_index) for local scene time `t`."""
    for cap in captions:
        st = float(cap.get("start", 0.0))
        en = float(cap.get("end", 0.0))
        if st <= t <= en:
            text = str(cap.get("text", ""))
            words = text.split()
            if not words:
                return "", -1
            u = (t - st) / max(en - st, 1e-4)
            w_idx = min(len(words) - 1, max(0, int(u * len(words))))
            return text, w_idx
    return "", -1


class SceneRenderEngine:
    """Renders any Jovibe scene specification to an H.264 MP4 segment + extracts audio cues."""

    def __init__(self, preset_name: str | None = None, fps_override: int | None = None):
        self.preset = get_export_preset(preset_name)
        self.width = int(self.preset["width"])
        self.height = int(self.preset["height"])
        self.fps = int(fps_override or self.preset["fps"])
        self.supersample = int(self.preset.get("supersample", 1))
        self.crf = int(self.preset.get("crf", 21))
        self.enc_preset = str(self.preset.get("preset", "veryfast"))

    def _open_ffmpeg_pipe(self, output_mp4: Path) -> subprocess.Popen[bytes]:
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{self.width}x{self.height}",
            "-r",
            str(self.fps),
            "-i",
            "pipe:0",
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
            str(output_mp4),
        ]
        return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def _close_ffmpeg_pipe(self, proc: subprocess.Popen[bytes], desc: str) -> None:
        assert proc.stdin is not None
        proc.stdin.close()
        err = ""
        if proc.stderr is not None:
            err = proc.stderr.read().decode("utf-8", "ignore")
            proc.stderr.close()
        rc = proc.wait()
        if rc != 0:
            raise RenderError(f"FFmpeg pipe render failed for {desc} (exit {rc}): {err[:600]}")

    def _resolve_character(self, c_cfg: dict[str, Any]) -> CharacterRig:
        cid = str(c_cfg.get("char_id", "tunde_student"))
        if "spec_file" in c_cfg and Path(c_cfg["spec_file"]).is_file():
            spec = CharacterSpec.load(c_cfg["spec_file"])
        elif cid in DEFAULT_CHARACTERS:
            base_d = DEFAULT_CHARACTERS[cid].to_dict()
            base_d.update({k: v for k, v in c_cfg.items() if k in CharacterSpec.__dataclass_fields__})
            spec = CharacterSpec.from_dict(base_d)
        else:
            spec = CharacterSpec.from_dict(c_cfg)
        return CharacterRig(spec)

    def render_scene(
        self,
        scene_spec: dict[str, Any],
        output_mp4: str | Path,
        qa_snapshot_dir: Path | None = None,
    ) -> dict[str, Any]:
        """
        Render a single scene (`cartoon_2d`, `whiteboard`, `teacher`, `still_image`, `uploaded_clip`)
        to `output_mp4` and return metadata including snapped duration and extracted audio cues.
        """
        out_p = Path(output_mp4)
        check_disk_space(out_p.parent, min_mb=120)
        mode = str(scene_spec.get("scene_mode", "cartoon_2d"))
        req_dur = float(scene_spec.get("duration", 4.0))
        num_frames, snapped_dur = snap_duration_to_fps(req_dur, self.fps)
        scene_id = str(scene_spec.get("scene_id", out_p.stem))
        captions = scene_spec.get("captions", [])

        audio_events: list[dict[str, Any]] = list(scene_spec.get("audio_cues", []))

        # --- Mode: Teacher Clip (uploaded Google Flow / Veo video OR Studio Presenter fallback) ---
        if mode == "teacher":
            clip_path = scene_spec.get("clip_path")
            if clip_path and Path(clip_path).is_file():
                prepare_teacher_segment(
                    clip_path=clip_path,
                    output_mp4=out_p,
                    target_duration=snapped_dur,
                    width=self.width,
                    height=self.height,
                    fps=self.fps,
                    source_start=float(scene_spec.get("source_start", 0.0)),
                    source_end=scene_spec.get("source_end"),
                    speed=scene_spec.get("speed"),
                    mute_audio=bool(scene_spec.get("mute_audio", True)),
                    crf=self.crf,
                    preset=self.enc_preset,
                )
                return {
                    "scene_id": scene_id,
                    "scene_mode": mode,
                    "output": str(out_p),
                    "duration_sec": snapped_dur,
                    "frames": num_frames,
                    "audio_events": audio_events,
                }
            # Fallback when user hasn't uploaded the Google Flow teacher clip yet:
            # Render an expressive animated Teacher Studio Host scene!
            return self._render_studio_teacher_presenter(scene_spec, out_p, num_frames, snapped_dur, captions, qa_snapshot_dir)

        # --- Mode: Uploaded External Video Clip ---
        if mode == "uploaded_clip":
            clip_path = scene_spec.get("clip_path")
            if not clip_path or not Path(clip_path).is_file():
                raise RenderError(f"Scene '{scene_id}' missing uploaded clip_path: {clip_path}")
            prepare_teacher_segment(
                clip_path=clip_path,
                output_mp4=out_p,
                target_duration=snapped_dur,
                width=self.width,
                height=self.height,
                fps=self.fps,
                source_start=float(scene_spec.get("source_start", 0.0)),
                source_end=scene_spec.get("source_end"),
                speed=scene_spec.get("speed", 1.0),
                mute_audio=bool(scene_spec.get("mute_audio", True)),
                crf=self.crf,
                preset=self.enc_preset,
            )
            return {
                "scene_id": scene_id,
                "scene_mode": mode,
                "output": str(out_p),
                "duration_sec": snapped_dur,
                "frames": num_frames,
                "audio_events": audio_events,
            }

        # --- Mode: Still Image (100% Shake-Free, NO zoompan) ---
        if mode == "still_image":
            img_path = scene_spec.get("image_path")
            if not img_path or not Path(img_path).is_file():
                raise RenderError(f"Scene '{scene_id}' missing image_path: {img_path}")
            run_ffmpeg(
                [
                    "-loop",
                    "1",
                    "-framerate",
                    str(self.fps),
                    "-i",
                    str(img_path),
                    "-an",
                    "-vf",
                    f"scale={self.width}:{self.height}:force_original_aspect_ratio=decrease,"
                    f"pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2:color=#FCFBF7,setsar=1",
                    "-t",
                    f"{snapped_dur:.4f}",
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
                ],
                desc=f"still_image({scene_id})",
            )
            return {
                "scene_id": scene_id,
                "scene_mode": mode,
                "output": str(out_p),
                "duration_sec": snapped_dur,
                "frames": num_frames,
                "audio_events": audio_events,
            }

        # --- Mode: Clean Plain Whiteboard ---
        if mode == "whiteboard":
            wb = WhiteboardSceneRenderer(scene_spec)
            audio_events.extend(wb.extract_audio_events())
            # Determine last active animation time so stationary holds cache bit-identical bytes!
            last_anim_end = 0.0
            for el in scene_spec.get("elements", []):
                last_anim_end = max(last_anim_end, float(el.get("appear_at", 0.0)) + float(el.get("anim_duration", 0.55)))
            for cap in captions:
                last_anim_end = max(last_anim_end, float(cap.get("end", 0.0)))

            rw = self.width * self.supersample
            rh = self.height * self.supersample
            proc = self._open_ffmpeg_pipe(out_p)
            cached_hold_bytes: bytes | None = None
            snap_indices = {min(num_frames - 1, 2), num_frames // 2, max(0, num_frames - 3)}

            try:
                assert proc.stdin is not None
                for fi in range(num_frames):
                    t = fi / float(self.fps)
                    if t > last_anim_end + 0.08 and cached_hold_bytes is not None:
                        proc.stdin.write(cached_hold_bytes)
                        continue
                    frame = wb.render_frame(rw, rh, t)
                    if self.supersample > 1:
                        frame = frame.resize((self.width, self.height), Image.Resampling.LANCZOS)
                    cap_txt, w_idx = _active_caption_for_time(captions, t)
                    if cap_txt:
                        frame = draw_caption_overlay(frame, cap_txt, w_idx)
                    if qa_snapshot_dir and fi in snap_indices:
                        qa_snapshot_dir.mkdir(parents=True, exist_ok=True)
                        frame.save(qa_snapshot_dir / f"{scene_id}_f{fi:04d}.png")
                    raw = frame.tobytes()
                    if t > last_anim_end + 0.08:
                        cached_hold_bytes = raw
                    proc.stdin.write(raw)
            finally:
                self._close_ffmpeg_pipe(proc, scene_id)

            return {
                "scene_id": scene_id,
                "scene_mode": mode,
                "output": str(out_p),
                "duration_sec": snapped_dur,
                "frames": num_frames,
                "audio_events": audio_events,
            }

        # --- Mode: Expressive Hand-Drawn 2D Animation (`cartoon_2d`) ---
        env = EnvironmentRenderer(
            env_type=str(scene_spec.get("environment", "lagos_morning_street")),
            palette_name=str(scene_spec.get("palette", "lagos_morning")),
            custom_bg=scene_spec.get("background_image"),
            p5_plate=scene_spec.get("p5_plate"),
        )
        cam = CameraEngine(CameraMove.from_dict(scene_spec.get("camera")))
        boil_cadence = int(scene_spec.get("boil_cadence", 4))

        vehicles = [VehicleActor(v) for v in scene_spec.get("vehicles", [])]
        for v in vehicles:
            audio_events.extend(v.extract_audio_events())

        char_entries: list[tuple[CharacterRig, dict[str, Any]]] = []
        for c_cfg in scene_spec.get("characters", []):
            rig = self._resolve_character(c_cfg)
            char_entries.append((rig, c_cfg))
            audio_events.extend(rig.extract_footstep_events(c_cfg.get("actions", []), char_id=rig.spec.char_id))

        # Work on oversampled canvas only when preview/720p supersampling or steep zoom > 1.15 requires it
        work_scale = 1 if (self.width >= 1920 and cam.z1 <= 1.15) else max(self.supersample, 1 if cam.z1 <= 1.15 else 2)
        rw = min(2200, int(round(self.width * work_scale)))
        rh = min(2200, int(round(self.height * work_scale)))
        sc_h = rh / 1080.0
        sc_x = rw / 1920.0

        # Normalize walk/run dx from virtual 1920px coordinate space so preview & 1080p match identically!
        scaled_char_entries: list[tuple[CharacterRig, dict[str, Any], list[dict[str, Any]]]] = []
        for rig, c_cfg in char_entries:
            scaled_acts = []
            for a in c_cfg.get("actions", []):
                a_copy = dict(a)
                if "dx" in a_copy:
                    a_copy["dx"] = float(a_copy["dx"]) * sc_x
                scaled_acts.append(a_copy)
            scaled_char_entries.append((rig, c_cfg, scaled_acts))

        proc = self._open_ffmpeg_pipe(out_p)
        snap_indices = {min(num_frames - 1, 2), num_frames // 2, max(0, num_frames - 3)}

        try:
            assert proc.stdin is not None
            for fi in range(num_frames):
                t = fi / float(self.fps)
                boil_step = (fi // boil_cadence) if boil_cadence > 0 else 0

                cam_pan_px = (cam.sample(t, snapped_dur)["focus_x"] - 0.5) * rw * 0.25
                canvas = env.render_background(rw, rh, t, camera_x=cam_pan_px, boil_step=boil_step)

                track_norm: tuple[float, float] | None = None

                # Render sidewalk/interior characters first (behind foreground road vehicles!)
                for rig, c_cfg, scaled_acts in scaled_char_entries:
                    bx = float(c_cfg.get("x", 0.35)) * rw
                    gy = float(c_cfg.get("ground_y", 0.75)) * rh
                    c_scale = float(c_cfg.get("scale", 1.0)) * sc_h
                    facing = int(c_cfg.get("facing", 1))
                    cap_txt, _ = _active_caption_for_time(captions, t)
                    sp_e = (0.25 + 0.35 * abs(math.sin(t * 14.0))) if (c_cfg.get("talking", False) and cap_txt) else 0.0
                    pose = rig.evaluate_pose(t, bx, gy, scaled_acts, facing=facing, scale=c_scale, speech_energy=sp_e)
                    joints = rig.draw(canvas, pose, boil_step=boil_step, draw_shadow=not pose.seated)
                    if cam.move.track_target == rig.spec.char_id:
                        track_norm = (joints["head"][0] / rw, (joints["head"][1] + joints["hip"][1]) * 0.5 / rh)

                # Render foreground road vehicles cleanly in front of sidewalk plane
                for v in vehicles:
                    vst = v.draw(canvas, t, env.palette, boil_step=boil_step)
                    if cam.move.track_target == v.vehicle_id:
                        track_norm = (vst["cx"] / rw, (vst["gy"] - 90 * sc_h) / rh)

                # Subtle organic paper grain & warm cinematic vignette
                env.apply_atmosphere(
                    canvas,
                    vignette_strength=float(scene_spec.get("vignette", 0.22)),
                    grain_strength=float(scene_spec.get("paper_grain", 0.035)),
                )

                # Apply smooth camera framing & downsample to exact output resolution
                out_frame = cam.apply(canvas, t, snapped_dur, (self.width, self.height), target_pos_norm=track_norm)

                # Optional synced captions
                cap_txt, w_idx = _active_caption_for_time(captions, t)
                if cap_txt:
                    out_frame = draw_caption_overlay(out_frame, cap_txt, w_idx)

                if qa_snapshot_dir and fi in snap_indices:
                    qa_snapshot_dir.mkdir(parents=True, exist_ok=True)
                    out_frame.save(qa_snapshot_dir / f"{scene_id}_f{fi:04d}.png")

                proc.stdin.write(out_frame.tobytes())
        finally:
            self._close_ffmpeg_pipe(proc, scene_id)

        return {
            "scene_id": scene_id,
            "scene_mode": mode,
            "output": str(out_p),
            "duration_sec": snapped_dur,
            "frames": num_frames,
            "audio_events": audio_events,
        }

    def _render_studio_teacher_presenter(
        self,
        scene_spec: dict[str, Any],
        output_mp4: Path,
        num_frames: int,
        snapped_dur: float,
        captions: list[dict[str, Any]],
        qa_snapshot_dir: Path | None,
    ) -> dict[str, Any]:
        """
        Render a warm, expressive animated Studio Teacher Host scene (used automatically
        when a `teacher` slot is previewed before the user drops in a Google Flow / Veo clip).
        """
        scene_id = str(scene_spec.get("scene_id", output_mp4.stem))
        rig = CharacterRig(DEFAULT_CHARACTERS["ada_teacher"])
        cam = CameraEngine(CameraMove(shot_size="medium", zoom_start=1.02, zoom_end=1.07, focus_x_start=0.5, focus_y_start=0.45, focus_x_end=0.5, focus_y_end=0.44))
        rw, rh = self.width, self.height
        sc = rh / 1080.0
        proc = self._open_ffmpeg_pipe(output_mp4)
        snap_indices = {min(num_frames - 1, 2), num_frames // 2, max(0, num_frames - 3)}

        teacher_actions = scene_spec.get(
            "teacher_actions",
            [
                {"type": "stand", "start": 0.0, "end": snapped_dur, "emotion": "happy"},
                {"type": "wave", "start": 0.4, "end": 2.6, "arm_deg": 112, "elbow_deg": 38, "emotion": "happy"},
                {"type": "head_move", "start": 2.8, "end": 5.5, "tilt": 5.0, "yaw": 0.14, "emotion": "proud"},
                {"type": "point", "start": 5.6, "end": max(6.2, snapped_dur - 0.5), "arm_deg": 78, "elbow_deg": 18, "emotion": "happy"},
            ],
        )

        try:
            assert proc.stdin is not None
            for fi in range(num_frames):
                t = fi / float(self.fps)
                boil = fi // 4
                bg = generate_paper_texture(rw, rh, "#EFE4D4", grain_strength=4.5).convert("RGBA")
                d = ImageDraw.Draw(bg, "RGBA")
                draw_organic_polygon(
                    d,
                    [(rw * 0.07, rh * 0.08), (rw * 0.93, rh * 0.08), (rw * 0.93, rh * 0.74), (rw * 0.07, rh * 0.74)],
                    fill="#F9F4EC",
                    outline="#C9B49A",
                    outline_width=max(2.0, 3.5 * sc),
                    wobble=0.8 * sc,
                    seed_key="t_panel",
                    boil_step=0,
                )
                desk_y = rh * 0.80
                cap_txt, w_idx = _active_caption_for_time(captions, t)
                sp_e = 0.28 + 0.42 * abs(math.sin(t * 15.5) * math.cos(t * 6.3))
                # Seated at studio desk so full upper body, shoulders & expressive waving arms show cleanly!
                pose = rig.evaluate_pose(t, rw * 0.50, desk_y + 20 * sc, teacher_actions, facing=1, scale=2.05 * sc, speech_energy=sp_e)
                pose.seated = True
                pose.head_yaw = 0.05 * math.sin(t * 1.4)
                rig.draw(bg, pose, boil_step=boil, draw_shadow=False)

                d = ImageDraw.Draw(bg, "RGBA")
                draw_organic_polygon(
                    d,
                    [(0, desk_y), (rw, desk_y), (rw, rh), (0, rh)],
                    fill="#6E472D",
                    outline="#241913",
                    outline_width=max(2.0, 3.5 * sc),
                    wobble=0.6 * sc,
                    seed_key="t_desk",
                    boil_step=0,
                )
                t_label = scene_spec.get("presenter_label")
                if t_label:
                    f_lbl = load_font("clean", max(14, int(24 * sc)))
                    lbl_w = f_lbl.getlength(str(t_label))
                    px0, py0 = int(46 * sc), int(38 * sc)
                    px1, py1 = int(px0 + lbl_w + 42 * sc), int(py0 + 48 * sc)
                    d.rounded_rectangle((px0, py0, px1, py1), radius=int(12 * sc), fill=(30, 41, 59, 205))
                    d.text((px0 + int(21 * sc), (py0 + py1) * 0.5), str(t_label), font=f_lbl, fill=(248, 250, 252, 255), anchor="lm")

                out_frame = cam.apply(bg, t, snapped_dur, (self.width, self.height))
                if cap_txt:
                    out_frame = draw_caption_overlay(out_frame, cap_txt, w_idx)
                if qa_snapshot_dir and fi in snap_indices:
                    qa_snapshot_dir.mkdir(parents=True, exist_ok=True)
                    out_frame.save(qa_snapshot_dir / f"{scene_id}_f{fi:04d}.png")
                proc.stdin.write(out_frame.tobytes())
        finally:
            self._close_ffmpeg_pipe(proc, scene_id)

        return {
            "scene_id": scene_id,
            "scene_mode": "teacher",
            "output": str(output_mp4),
            "duration_sec": snapped_dur,
            "frames": num_frames,
            "audio_events": list(scene_spec.get("audio_cues", [])),
        }
