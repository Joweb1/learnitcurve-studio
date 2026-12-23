#!/usr/bin/env python3
"""
Master Production Orchestrator for Jovibe Video Studio.

Given a project spec JSON (scenes + transitions + audio tracks/narration/music):
  1. Validates config, environment, disk space, and approval gate (for final presets)
  2. Renders every scene (`cartoon_2d`, `whiteboard`, `teacher`, `still_image`, `uploaded_clip`)
  3. Assembles scenes cleanly with pairwise transitions (all 13 transition types supported)
  4. Synchronizes all extracted character footsteps, vehicle sounds, whiteboard marker scribbles,
     J-cut/L-cut audio leads/trails, ambient beds, background score, and narration
  5. Masters audio to -14 LUFS / -1 dBTP with O(N) voice sidechain ducking
  6. Muxes final MP4 (+faststart), runs automated QA verification, and generates a QA contact sheet!
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jovibe.audio import AudioMixer
from jovibe.editor import MultiTrackTimeline, TimelineClip, VideoEditor
from jovibe.qa import extract_contact_sheet, verify_video_export
from jovibe.render import SceneRenderEngine
from jovibe.sfx_synth import generate_warm_music_bed
from jovibe.transitions import get_transition_info
from jovibe.utils import ConfigValidationError, check_environment, get_export_preset, setup_logger


def produce_project(
    spec_path: str | Path,
    output_mp4: str | Path,
    preset_name: str | None = None,
    fps_override: int | None = None,
    force_unapproved: bool = False,
    keep_segments: bool = False,
) -> dict[str, Any]:
    spec_p = Path(spec_path).expanduser().resolve()
    spec = json.loads(spec_p.read_text(encoding="utf-8"))
    out_p = Path(output_mp4).expanduser().resolve()
    work_dir = out_p.parent / f".work_{out_p.stem}"
    work_dir.mkdir(parents=True, exist_ok=True)
    log_file = out_p.parent / f"{out_p.stem}_production.log"
    log = setup_logger("jovibe.produce", log_file=log_file)

    preset = get_export_preset(preset_name or spec.get("preset"))
    if not preset.get("is_preview", True) and not spec.get("approved", True) and not force_unapproved:
        raise ConfigValidationError(
            "Project spec has approved=false. Render a preview preset first and approve the storyboard "
            "before final full-resolution rendering (or pass --force-unapproved)."
        )

    check_environment(require_ffmpeg=True, min_disk_mb=150)
    scenes = spec.get("scenes", [])
    if not scenes:
        raise ConfigValidationError("Project spec contains zero scenes.")

    renderer = SceneRenderEngine(preset_name=preset["name"], fps_override=fps_override)
    editor = VideoEditor(preset_name=preset["name"], fps_override=fps_override)

    log.info("Starting render of '%s' (%d scenes) with preset=%s (%dx%d @ %dfps)", spec.get("title", spec_p.stem), len(scenes), preset["name"], renderer.width, renderer.height, renderer.fps)

    # 1. Render individual normalized scene segments
    rendered_segments: list[dict[str, Any]] = []
    qa_snaps = work_dir / "snaps"
    for idx, sc in enumerate(scenes):
        sid = sc.get("scene_id", f"scene_{idx + 1:02d}")
        seg_mp4 = work_dir / f"seg_{idx + 1:02d}_{sid}.mp4"
        log.info("Rendering scene %d/%d: %s (%s, %.2fs)", idx + 1, len(scenes), sid, sc.get("scene_mode", "cartoon_2d"), float(sc.get("duration", 4.0)))
        res = renderer.render_scene(sc, seg_mp4, qa_snapshot_dir=qa_snaps)
        rendered_segments.append(
            {
                "scene_id": sid,
                "path": res["output"],
                "duration_sec": res["duration_sec"],
                "transition_in": sc.get("transition_in", "hard_cut"),
                "transition_in_dur": sc.get("transition_in_dur"),
                "transition_out": sc.get("transition_out", "hard_cut"),
                "transition_out_dur": sc.get("transition_out_dur"),
                "audio_events": res["audio_events"],
                "ambient_bed": sc.get("ambient_bed"),
                "ambient_gain_db": float(sc.get("ambient_gain_db", -17.0)),
                "audio_lead_sec": float(sc.get("audio_lead_sec", 0.0)),
                "audio_trail_sec": float(sc.get("audio_trail_sec", 0.0)),
            }
        )

    # 2. Assemble video track with pairwise transitions
    vid_only = work_dir / "assembled_video.mp4"
    asm = editor.assemble_video_sequence(rendered_segments, vid_only, work_dir / "joins")
    total_dur = float(asm["total_duration_sec"])
    scene_timings = asm["scene_timings"]

    # Record multi-track timeline manifest
    timeline = MultiTrackTimeline(project_id=str(spec.get("project_id", spec_p.stem)), preset_name=preset["name"])

    # 3. Mix synchronized multi-track audio
    mixer = AudioMixer(duration_sec=total_dur)

    # Master narration track (if provided)
    narration_path = spec.get("master_audio")
    if narration_path:
        np_path = Path(narration_path)
        if not np_path.is_absolute():
            np_path = (spec_p.parent / np_path).resolve()
        if np_path.is_file():
            mixer.add_clip("dialogue", str(np_path), start_sec=0.0, duration_sec=total_dur, gain_db=0.0, fade_in_sec=0.03, fade_out_sec=0.08)
            timeline.add_clip(TimelineClip("master_dialogue", "dialogue", str(np_path), 0.0, total_dur))

    # Track scene_mode per rendered segment so audio rules (music ONLY on cartoon_2d) apply accurately
    for seg_meta, sc in zip(rendered_segments, scenes):
        seg_meta["scene_mode"] = str(sc.get("scene_mode", "cartoon_2d"))

    # Optional warm background score — STRICTLY gated to animated story scenes (`cartoon_2d`) by default!
    # Zero background music on `teacher` and `whiteboard` scenes so students stay 100% focused on the lesson.
    music_allowed_modes = set(spec.get("music_scene_modes", ["cartoon_2d"]))
    if spec.get("background_music", False):
        music_cfg = spec.get("background_music")
        if isinstance(music_cfg, str) and Path(music_cfg).is_file():
            music_wav = Path(music_cfg)
            m_gain = float(spec.get("music_gain_db", -16.0))
        else:
            music_wav = work_dir / "warm_score_bed.wav"
            generate_warm_music_bed(total_dur, music_wav)
            m_gain = float(spec.get("music_gain_db", -16.5))

        # Group contiguous allowed scenes (e.g. cartoon_2d story spans) and fade music smoothly in/out
        music_spans: list[list[float]] = []
        for seg_meta, tm in zip(rendered_segments, scene_timings):
            if seg_meta["scene_mode"] in music_allowed_modes:
                st = float(tm["start_sec"])
                en = st + float(tm["duration_sec"])
                if music_spans and abs(st - music_spans[-1][1]) <= 0.15:
                    music_spans[-1][1] = max(music_spans[-1][1], en)
                else:
                    music_spans.append([st, en])

        for sp_i, (sp_st, sp_en) in enumerate(music_spans):
            sp_dur = max(0.2, sp_en - sp_st)
            mixer.add_clip(
                "music",
                str(music_wav),
                start_sec=sp_st,
                duration_sec=sp_dur,
                gain_db=m_gain,
                fade_in_sec=min(0.65, sp_dur * 0.25),
                fade_out_sec=min(0.75, sp_dur * 0.25),
                loop=True,
                source_start_sec=sp_st,
            )
            timeline.add_clip(TimelineClip(f"score_bed_{sp_i}", "music", str(music_wav), sp_st, sp_dur, volume_db=m_gain))

    # Place per-scene ambient beds (supporting J-cut leads & L-cut trails on cartoon_2d) & synced events
    for seg_meta, tm in zip(rendered_segments, scene_timings):
        sc_start = float(tm["start_sec"])
        sc_dur = float(tm["duration_sec"])
        sid = seg_meta["scene_id"]
        smode = seg_meta["scene_mode"]
        t_in = seg_meta["transition_in"]
        t_out = seg_meta["transition_out"]

        timeline.add_clip(
            TimelineClip(
                clip_id=sid,
                track="video",
                asset_path=seg_meta["path"],
                start_time=sc_start,
                duration=sc_dur,
                transition_in=t_in,
                transition_out=t_out,
            )
        )

        # J-cut / L-cut audio overlap calculation (only play ambient beds on cartoon_2d unless explicitly forced)
        lead = seg_meta["audio_lead_sec"] or (0.85 if t_in == "j_cut" else 0.0)
        trail = seg_meta["audio_trail_sec"] or (0.85 if t_out == "l_cut" else 0.0)

        if seg_meta.get("ambient_bed") and smode == "cartoon_2d":
            amb_start = max(0.0, sc_start - lead)
            amb_dur = sc_dur + (sc_start - amb_start) + trail
            mixer.add_clip(
                "ambient",
                seg_meta["ambient_bed"],
                start_sec=amb_start,
                duration_sec=amb_dur,
                gain_db=seg_meta["ambient_gain_db"],
                fade_in_sec=max(0.35, lead * 0.6),
                fade_out_sec=max(0.35, trail * 0.6),
                loop=True,
            )
            timeline.add_clip(TimelineClip(f"{sid}_amb", "ambient", seg_meta["ambient_bed"], amb_start, amb_dur, volume_db=seg_meta["ambient_gain_db"]))

        # Transition audio accents only when entering animated scenes (keep whiteboard/teacher entrances calm & quiet)
        if sc_start > 0.05 and smode == "cartoon_2d":
            if t_in == "whip_pan":
                mixer.add_clip("sfx", "whoosh_whip_pan", start_sec=max(0.0, sc_start - 0.08), gain_db=-10.0)
            elif t_in in {"wipe", "zoom_transition"}:
                mixer.add_clip("sfx", "whoosh_soft_transition", start_sec=max(0.0, sc_start - 0.06), gain_db=-12.0)
            elif t_in == "smash_cut":
                mixer.add_clip("sfx", "impact_cinematic_thump", start_sec=sc_start, gain_db=-7.5)

        # Synchronized character, vehicle, whiteboard & scripted cues
        for ev_i, ev in enumerate(seg_meta.get("audio_events", [])):
            ev_t = sc_start + float(ev.get("time_sec", 0.0))
            sid_sfx = str(ev.get("sound_id", ""))
            if not sid_sfx:
                continue
            track_name = str(ev.get("track", "foley" if sid_sfx.startswith("foley_") else "sfx"))
            mixer.add_clip(
                track_name,
                sid_sfx,
                start_sec=ev_t,
                duration_sec=ev.get("duration_sec"),
                gain_db=float(ev.get("gain_db", -9.0)),
                pan=float(ev.get("pan", 0.0)),
            )
            timeline.add_clip(TimelineClip(f"{sid}_ev{ev_i}", track_name if track_name in {"foley", "sfx", "ambient", "music", "dialogue"} else "sfx", sid_sfx, ev_t, float(ev.get("duration_sec") or 0.4)))

    # Global timeline-level audio cues
    for gi, ev in enumerate(spec.get("global_audio_cues", [])):
        mixer.add_clip(
            str(ev.get("track", "sfx")),
            str(ev["sound_id"]),
            start_sec=float(ev.get("time_sec", 0.0)),
            duration_sec=ev.get("duration_sec"),
            gain_db=float(ev.get("gain_db", -9.0)),
            fade_in_sec=float(ev.get("fade_in", 0.04)),
            fade_out_sec=float(ev.get("fade_out", 0.08)),
            loop=bool(ev.get("loop", False)),
        )

    master_wav = work_dir / "master_mix_final.wav"
    audio_stats = mixer.render_master(master_wav, apply_loudnorm=True)

    # 4. Mux final video + mastered audio
    editor.mux_final_mp4(vid_only, master_wav, out_p, backup_existing=True)

    # Save timeline JSON beside output
    tl_path = out_p.with_suffix(".timeline.json")
    timeline.save(tl_path)

    # 5. Automated QA verification + visual contact sheet
    qa_report = verify_video_export(
        out_p,
        expected_width=renderer.width,
        expected_height=renderer.height,
        expected_fps=renderer.fps,
        require_audio=True,
    )
    sheet_path = out_p.with_name(f"{out_p.stem}_qa_sheet.png")
    extract_contact_sheet(out_p, sheet_path, num_frames=min(9, max(4, len(scenes) * 2)), cols=3)

    if not keep_segments:
        import shutil
        shutil.rmtree(work_dir, ignore_errors=True)

    summary = {
        "ok": qa_report["ok"],
        "output_mp4": str(out_p),
        "timeline_json": str(tl_path),
        "qa_contact_sheet": str(sheet_path),
        "preset": preset["name"],
        "duration_sec": total_dur,
        "audio_master": audio_stats,
        "qa": qa_report,
    }
    log.info("Finished '%s': ok=%s, duration=%.2fs, size=%d bytes", out_p.name, qa_report["ok"], total_dur, out_p.stat().st_size)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Produce a complete Jovibe Video Studio MP4 from a project spec JSON.")
    parser.add_argument("--spec", required=True, help="Path to project spec JSON")
    parser.add_argument("--out", required=True, help="Output MP4 path")
    parser.add_argument("--preset", help="Export preset name (defaults to preview_landscape)")
    parser.add_argument("--fps", type=int, help="Optional FPS override")
    parser.add_argument("--force-unapproved", action="store_true", help="Allow final render even if approved=false")
    parser.add_argument("--keep-work", action="store_true", help="Keep intermediate .work_* directory")
    args = parser.parse_args()

    res = produce_project(
        args.spec,
        args.out,
        preset_name=args.preset,
        fps_override=args.fps,
        force_unapproved=args.force_unapproved,
        keep_segments=args.keep_work,
    )
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
