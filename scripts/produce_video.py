#!/usr/bin/env python3
"""
Master Production Orchestrator for LearnItCurve Studio (Mode C — Video Production).

Given a validated, explicitly approved project spec JSON (scenes + transitions + audio tracks):
  1. Enforces explicit approval gates (NO `--force-unapproved` shortcut and NO mandatory
     low-resolution preview-first step — renders full final resolution directly once approved).
  2. Validates project spec schema, optional feature flags (`use_cartoon_animation`),
     verifiable past exam questions (JAMB -> WAEC), strict <= 600s (10-minute) pre-render duration,
     and presence of all required media assets upfront (never silently inventing missing assets).
  3. Supports interrupted VPS render recovery (`--resume`, enabled by default):
     reuses ffprobe-verified scene segments in `.work_<stem>/` and checkpoints progress
     in `project_state.json`.
  4. Renders every scene (`whiteboard`, `teacher`, `cartoon_2d`, `still_image`, `uploaded_clip`),
     assembles scenes with pairwise transitions, and mixes audio with strict educational focus
     rules (zero writing SFX, zero background music/transition SFX on whiteboard & teacher scenes).
  5. Muxes final MP4 (+faststart) and runs MANDATORY internal QA (`verify_video_export`
     with actual `ffprobe` <= 600s duration verification + visual contact sheet).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jovibe.audio import AudioMixer
from jovibe.editor import MultiTrackTimeline, TimelineClip, VideoEditor
from jovibe.project_state import ProjectState
from jovibe.qa import extract_contact_sheet, verify_video_export
from jovibe.render import SceneRenderEngine
from jovibe.sfx_synth import generate_warm_music_bed
from jovibe.storyboard import MAX_VIDEO_DURATION_SEC, VALID_SCENE_MODES, validate_exam_question
from jovibe.utils import (
    ConfigValidationError,
    MediaError,
    check_environment,
    get_export_preset,
    probe_media,
    setup_logger,
)


def _resolve_asset_path(raw_path: str, spec_dir: Path, project_dir: Path | None = None) -> Path:
    p = Path(raw_path).expanduser()
    if p.is_absolute():
        return p
    cand = (spec_dir / p).resolve()
    if cand.is_file():
        return cand
    if project_dir is not None:
        cand2 = (project_dir / p).resolve()
        if cand2.is_file():
            return cand2
    return cand


def _discover_project_dir(spec: dict[str, Any], spec_p: Path, explicit_project_dir: str | Path | None) -> Path | None:
    if explicit_project_dir is not None:
        return Path(explicit_project_dir).expanduser().resolve()
    if spec.get("project_dir"):
        return Path(str(spec["project_dir"])).expanduser().resolve()
    for cand in (spec_p.parent, spec_p.parent.parent):
        if (cand / "project_state.json").is_file():
            return cand.resolve()
    return None


def validate_production_spec(
    spec: dict[str, Any],
    spec_dir: Path,
    project_dir: Path | None = None,
    max_duration_sec: float = MAX_VIDEO_DURATION_SEC,
) -> list[dict[str, Any]]:
    """
    Validate an approved production spec before any rendering begins.
    Raises ConfigValidationError for schema/policy violations and MediaError for missing assets.
    """
    if not isinstance(spec, dict):
        raise ConfigValidationError("Project spec must be a JSON object.")

    if spec.get("approved") is not True:
        raise ConfigValidationError(
            "Project spec is not approved (`approved` must be explicitly true). "
            "Complete Mode A (Content Approval), Mode B (Storyboard Approval), and explicit "
            "Mode C production authorization before rendering."
        )

    scenes = spec.get("scenes")
    if not isinstance(scenes, list) or len(scenes) == 0:
        raise ConfigValidationError("Project spec contains zero scenes.")

    allow_cartoon = bool(spec.get("use_cartoon_animation", True))
    total_est = 0.0
    missing_assets: list[str] = []

    for idx, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            raise ConfigValidationError(f"Scene index {idx} must be an object.")
        sid = str(sc.get("scene_id") or f"scene_{idx + 1:02d}")
        mode = str(sc.get("scene_mode") or "")
        if mode not in VALID_SCENE_MODES:
            raise ConfigValidationError(
                f"Scene '{sid}' has invalid scene_mode '{mode}'. Valid modes: {', '.join(sorted(VALID_SCENE_MODES))}."
            )
        if not allow_cartoon and mode == "cartoon_2d":
            raise ConfigValidationError(
                f"Scene '{sid}' uses 'cartoon_2d', but `use_cartoon_animation` is false in this project spec."
            )

        try:
            dur = float(sc.get("duration", 0.0))
        except (TypeError, ValueError) as exc:
            raise ConfigValidationError(f"Scene '{sid}' has non-numeric duration: {sc.get('duration')}") from exc
        if dur <= 0.1:
            raise ConfigValidationError(f"Scene '{sid}' has invalid duration {dur}s (must be > 0.1s).")
        total_est += dur

        # Validate required external assets exist (never silently fabricate replacements)
        if mode == "uploaded_clip":
            cpath = sc.get("clip_path")
            if not cpath:
                missing_assets.append(f"scene '{sid}' (uploaded_clip) missing required clip_path")
            else:
                resolved = _resolve_asset_path(str(cpath), spec_dir, project_dir)
                if not resolved.is_file():
                    missing_assets.append(f"scene '{sid}' clip_path not found: {resolved}")
                else:
                    sc["clip_path"] = str(resolved)
        elif mode == "still_image":
            ipath = sc.get("image_path")
            if not ipath:
                missing_assets.append(f"scene '{sid}' (still_image) missing required image_path")
            else:
                resolved = _resolve_asset_path(str(ipath), spec_dir, project_dir)
                if not resolved.is_file():
                    missing_assets.append(f"scene '{sid}' image_path not found: {resolved}")
                else:
                    sc["image_path"] = str(resolved)
        elif mode == "teacher":
            cpath = sc.get("clip_path")
            if cpath:
                resolved = _resolve_asset_path(str(cpath), spec_dir, project_dir)
                if not resolved.is_file():
                    missing_assets.append(f"scene '{sid}' teacher clip_path not found: {resolved}")
                else:
                    sc["clip_path"] = str(resolved)
            elif not sc.get("allow_presenter_fallback", False):
                missing_assets.append(
                    f"scene '{sid}' (teacher) missing uploaded clip_path (upload footage or switch scene to whiteboard/drawing)."
                )

        # Optional image/plate overlays if explicitly referenced
        for opt_key in ("background_image", "p5_plate"):
            if sc.get(opt_key):
                resolved = _resolve_asset_path(str(sc[opt_key]), spec_dir, project_dir)
                if not resolved.is_file():
                    missing_assets.append(f"scene '{sid}' {opt_key} not found: {resolved}")
                else:
                    sc[opt_key] = str(resolved)

    if total_est > max_duration_sec + 1e-6:
        raise ConfigValidationError(
            f"Estimated video duration ({total_est:.2f}s) exceeds strict maximum limit of {max_duration_sec:.0f}s (10 minutes). "
            "Revise the storyboard or split the lesson into separate subtopics."
        )

    # Validate authoritative master audio if specified
    narration_path = spec.get("master_audio")
    if narration_path:
        resolved_audio = _resolve_asset_path(str(narration_path), spec_dir, project_dir)
        if not resolved_audio.is_file():
            missing_assets.append(f"master_audio not found: {resolved_audio}")
        else:
            spec["master_audio"] = str(resolved_audio)

    # Validate custom background music file if path string specified
    music_cfg = spec.get("background_music")
    if isinstance(music_cfg, str) and music_cfg.strip():
        resolved_music = _resolve_asset_path(music_cfg, spec_dir, project_dir)
        if not resolved_music.is_file():
            missing_assets.append(f"background_music file not found: {resolved_music}")
        else:
            spec["background_music"] = str(resolved_music)

    # Validate optional embedded exam questions (JAMB -> WAEC priority; no fabricated entries)
    exam_qs = spec.get("exam_questions")
    if exam_qs is not None:
        if not isinstance(exam_qs, list):
            raise ConfigValidationError("`exam_questions` must be a list of verified question objects.")
        for eq_i, eq in enumerate(exam_qs, start=1):
            v = validate_exam_question(eq if isinstance(eq, dict) else {})
            if not v["ok"]:
                raise ConfigValidationError(f"Invalid exam_questions[{eq_i}]: {'; '.join(v['issues'])}")

    if missing_assets:
        raise MediaError("Missing required production asset(s): " + "; ".join(missing_assets))

    return scenes


def _try_reuse_segment(
    seg_mp4: Path,
    meta_json: Path,
    expected_w: int,
    expected_h: int,
    expected_fps: int,
) -> dict[str, Any] | None:
    """Return cached render metadata if a previously rendered segment passes ffprobe checks."""
    if not seg_mp4.is_file() or not meta_json.is_file():
        return None
    try:
        info = probe_media(seg_mp4)
        if not info.get("has_video"):
            return None
        if info.get("width") != expected_w or info.get("height") != expected_h:
            return None
        if abs(float(info.get("fps", 0.0)) - expected_fps) > 0.5:
            return None
        if float(info.get("duration_sec") or 0.0) <= 0.1:
            return None
        cached = json.loads(meta_json.read_text(encoding="utf-8"))
        cached["output"] = str(seg_mp4)
        cached["duration_sec"] = float(cached.get("duration_sec") or info["duration_sec"])
        return cached
    except Exception:
        return None


def produce_project(
    spec_path: str | Path,
    output_mp4: str | Path,
    preset_name: str | None = None,
    fps_override: int | None = None,
    project_dir: str | Path | None = None,
    max_duration_sec: float = MAX_VIDEO_DURATION_SEC,
    resume: bool = True,
    keep_segments: bool = False,
) -> dict[str, Any]:
    spec_p = Path(spec_path).expanduser().resolve()
    if not spec_p.is_file():
        raise ConfigValidationError(f"Project spec file not found: {spec_p}")
    try:
        spec = json.loads(spec_p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigValidationError(f"Invalid JSON in project spec '{spec_p}': {exc}") from exc

    pdir = _discover_project_dir(spec, spec_p, project_dir)
    state: ProjectState | None = None
    if pdir is not None and (pdir / "project_state.json").is_file():
        state = ProjectState.load(pdir)
        blockers = state.check_production_readiness(require_authorization=True)
        if blockers:
            raise ConfigValidationError(
                "Project state is not authorized for Mode C production: " + "; ".join(blockers)
            )

    scenes = validate_production_spec(spec, spec_p.parent, project_dir=pdir, max_duration_sec=max_duration_sec)
    preset = get_export_preset(preset_name or spec.get("preset"))
    check_environment(require_ffmpeg=True, min_disk_mb=150)

    out_p = Path(output_mp4).expanduser().resolve()
    work_dir = out_p.parent / f".work_{out_p.stem}"
    work_dir.mkdir(parents=True, exist_ok=True)
    log_file = out_p.parent / f"{out_p.stem}_production.log"
    log = setup_logger("jovibe.produce", log_file=log_file)

    renderer = SceneRenderEngine(preset_name=preset["name"], fps_override=fps_override)
    editor = VideoEditor(preset_name=preset["name"], fps_override=fps_override)

    if state is not None and pdir is not None:
        state.production_status = "in_progress"
        state.scene_spec_path = str(spec_p)
        state.render_progress["work_dir"] = str(work_dir)
        state.render_progress["last_error"] = None
        state.save(pdir)

    log.info(
        "Starting Mode C final render of '%s' (%d scenes) with preset=%s (%dx%d @ %dfps, resume=%s)",
        spec.get("title", spec_p.stem),
        len(scenes),
        preset["name"],
        renderer.width,
        renderer.height,
        renderer.fps,
        resume,
    )

    rendered_segments: list[dict[str, Any]] = []
    reused_segments = 0
    qa_snaps = work_dir / "snaps"
    current_sid: str | None = None

    try:
        # 1. Render or resume verified normalized scene segments
        for idx, sc in enumerate(scenes):
            sid = str(sc.get("scene_id", f"scene_{idx + 1:02d}"))
            current_sid = sid
            seg_mp4 = work_dir / f"seg_{idx + 1:02d}_{sid}.mp4"
            meta_json = work_dir / f"seg_{idx + 1:02d}_{sid}.meta.json"

            if state is not None and pdir is not None:
                state.render_progress["current_scene"] = sid
                state.save(pdir)

            res = (
                _try_reuse_segment(seg_mp4, meta_json, renderer.width, renderer.height, renderer.fps)
                if resume
                else None
            )
            if res is not None:
                reused_segments += 1
                log.info("Resuming scene %d/%d: reusing verified segment %s", idx + 1, len(scenes), seg_mp4.name)
            else:
                log.info(
                    "Rendering scene %d/%d: %s (%s, %.2fs)",
                    idx + 1,
                    len(scenes),
                    sid,
                    sc.get("scene_mode", "whiteboard"),
                    float(sc.get("duration", 4.0)),
                )
                res = renderer.render_scene(sc, seg_mp4, qa_snapshot_dir=qa_snaps)
                meta_json.write_text(
                    json.dumps(
                        {
                            "scene_id": sid,
                            "output": res["output"],
                            "duration_sec": res["duration_sec"],
                            "audio_events": res["audio_events"],
                        },
                        indent=2,
                    ),
                    encoding="utf-8",
                )

            if state is not None and pdir is not None:
                state.record_scene_completed(sid, pdir)

            rendered_segments.append(
                {
                    "scene_id": sid,
                    "scene_mode": str(sc.get("scene_mode", "whiteboard")),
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

        current_sid = None

        # 2. Assemble video track with pairwise transitions
        vid_only = work_dir / "assembled_video.mp4"
        asm = editor.assemble_video_sequence(rendered_segments, vid_only, work_dir / "joins")
        total_dur = float(asm["total_duration_sec"])
        scene_timings = asm["scene_timings"]

        # Record multi-track timeline manifest
        timeline = MultiTrackTimeline(project_id=str(spec.get("project_id", spec_p.stem)), preset_name=preset["name"])

        # 3. Mix synchronized multi-track audio
        mixer = AudioMixer(duration_sec=total_dur)

        # Authoritative master narration track (uploaded or generated)
        narration_path = spec.get("master_audio")
        if narration_path:
            np_path = Path(narration_path)
            mixer.add_clip(
                "dialogue",
                str(np_path),
                start_sec=0.0,
                duration_sec=total_dur,
                gain_db=0.0,
                fade_in_sec=0.03,
                fade_out_sec=0.08,
            )
            timeline.add_clip(TimelineClip("master_dialogue", "dialogue", str(np_path), 0.0, total_dur))

        # Background score — STRICTLY gated to animated story scenes (`cartoon_2d`) by default!
        # Zero background music on `teacher` and `whiteboard` scenes so learners stay 100% focused.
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

        # Per-scene ambient beds & synced events (cartoon_2d only for ambient & transition accents)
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
                timeline.add_clip(
                    TimelineClip(f"{sid}_amb", "ambient", seg_meta["ambient_bed"], amb_start, amb_dur, volume_db=seg_meta["ambient_gain_db"])
                )

            if sc_start > 0.05 and smode == "cartoon_2d":
                if t_in == "whip_pan":
                    mixer.add_clip("sfx", "whoosh_whip_pan", start_sec=max(0.0, sc_start - 0.08), gain_db=-10.0)
                elif t_in in {"wipe", "zoom_transition"}:
                    mixer.add_clip("sfx", "whoosh_soft_transition", start_sec=max(0.0, sc_start - 0.06), gain_db=-12.0)
                elif t_in == "smash_cut":
                    mixer.add_clip("sfx", "impact_cinematic_thump", start_sec=sc_start, gain_db=-7.5)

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
                timeline.add_clip(
                    TimelineClip(
                        f"{sid}_ev{ev_i}",
                        track_name if track_name in {"foley", "sfx", "ambient", "music", "dialogue"} else "sfx",
                        sid_sfx,
                        ev_t,
                        float(ev.get("duration_sec") or 0.4),
                    )
                )

        for ev in spec.get("global_audio_cues", []):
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

        # 5. Mandatory internal QA verification (actual ffprobe <= 600s check + audio + codec) & contact sheet
        qa_report = verify_video_export(
            out_p,
            expected_width=renderer.width,
            expected_height=renderer.height,
            expected_fps=renderer.fps,
            max_duration_sec=max_duration_sec,
            require_audio=not bool(spec.get("allow_silent_audio", False)),
        )
        sheet_path = out_p.with_name(f"{out_p.stem}_qa_sheet.png")
        extract_contact_sheet(out_p, sheet_path, num_frames=min(9, max(4, len(scenes) * 2)), cols=3)

        if state is not None and pdir is not None:
            state.qa_results = qa_report
            state.final_video_path = str(out_p)
            state.production_status = "completed" if qa_report["ok"] else "failed"
            state.render_progress["current_scene"] = None
            state.render_progress["last_error"] = None if qa_report["ok"] else "; ".join(qa_report["issues"])
            state.save(
                pdir,
                record_revision_reason="Mode C production completed and passed internal QA"
                if qa_report["ok"]
                else "Mode C internal QA failed — return project for revision",
            )

        if qa_report["ok"] and not keep_segments:
            shutil.rmtree(work_dir, ignore_errors=True)

        actual_dur = float(qa_report.get("probe", {}).get("duration_sec") or total_dur)
        summary = {
            "ok": qa_report["ok"],
            "output_mp4": str(out_p),
            "timeline_json": str(tl_path),
            "qa_contact_sheet": str(sheet_path),
            "preset": preset["name"],
            "duration_sec": actual_dur,
            "max_duration_sec": max_duration_sec,
            "reused_segments": reused_segments,
            "audio_master": audio_stats,
            "qa": qa_report,
        }
        log.info(
            "Finished '%s': ok=%s, duration=%.2fs (max %.0fs), reused=%d, size=%d bytes",
            out_p.name,
            qa_report["ok"],
            actual_dur,
            max_duration_sec,
            reused_segments,
            out_p.stat().st_size,
        )
        return summary
    except Exception as exc:
        log.error("Production interrupted at scene=%s: %s (preserving %s for --resume recovery)", current_sid, exc, work_dir)
        if state is not None and pdir is not None:
            state.mark_interrupted(current_sid, str(exc), pdir)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Mode C Production Orchestrator: render an approved LearnItCurve Studio MP4 with mandatory internal QA."
    )
    parser.add_argument("--spec", required=True, help="Path to validated, approved project spec JSON")
    parser.add_argument("--out", required=True, help="Output MP4 path")
    parser.add_argument("--project-dir", help="Optional project directory containing project_state.json for gate & checkpoint tracking")
    parser.add_argument("--preset", help="Export preset name (defaults to landscape_1080p)")
    parser.add_argument("--fps", type=int, help="Optional FPS override")
    parser.add_argument("--max-duration", type=float, default=MAX_VIDEO_DURATION_SEC, help="Strict max video duration in seconds (default: 600)")
    parser.add_argument("--no-resume", action="store_true", help="Disable reusing verified segments from an interrupted render")
    parser.add_argument("--keep-work", action="store_true", help="Keep intermediate .work_* directory after successful QA")
    args = parser.parse_args()

    res = produce_project(
        args.spec,
        args.out,
        preset_name=args.preset,
        fps_override=args.fps,
        project_dir=args.project_dir,
        max_duration_sec=args.max_duration,
        resume=not args.no_resume,
        keep_segments=args.keep_work,
    )
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
