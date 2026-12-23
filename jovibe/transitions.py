"""
Scene Transition Engine & Editorial Catalog for Jovibe Video Studio.

Supports all 13 required scene transitions:
  1. hard_cut           8. l_cut
  2. match_cut          9. whip_pan
  3. cut_on_action     10. wipe
  4. cross_dissolve    11. smash_cut
  5. fade_to_black     12. zoom_transition
  6. fade_from_black   13. iris
  7. j_cut

Uses constant-memory pairwise bridge rendering with verified FFmpeg `xfade` filters
so long multi-scene videos never trigger filter_complex OOM crashes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .utils import ConfigValidationError, probe_media, run_ffmpeg


TRANSITION_CATALOG: dict[str, dict[str, Any]] = {
    "hard_cut": {
        "name": "Hard Cut",
        "kind": "cut",
        "default_duration": 0.0,
        "xfade": None,
        "requires_audio": False,
        "requires_motion_match": False,
        "what": "Instantaneous cut from the final frame of Shot A to the first frame of Shot B.",
        "when": "Default editorial cut for 80%+ of scene and shot changes.",
        "why": "Invisible, crisp, maintains narrative momentum without calling attention to editing.",
        "when_not": "Avoid when bridging a long passage of time or soft emotional memory.",
    },
    "match_cut": {
        "name": "Match Cut",
        "kind": "cut",
        "default_duration": 0.0,
        "xfade": None,
        "requires_audio": False,
        "requires_motion_match": True,
        "what": "Hard cut linking two shots with matching composition, shape, or focal position.",
        "when": "Connecting a real-world object (e.g., sun/wheel/lamp) to a whiteboard diagram or new location.",
        "why": "Creates a poetic visual bridge between concepts or story chapters.",
        "when_not": "Do not force a match cut when shapes or focal points do not align.",
    },
    "cut_on_action": {
        "name": "Cut on Action",
        "kind": "cut",
        "default_duration": 0.0,
        "xfade": None,
        "requires_audio": True,
        "requires_motion_match": True,
        "what": "Cuts mid-movement (e.g., mid-step, arm raise, door opening) into a closer or wider angle.",
        "when": "Changing shot size (wide -> medium/close-up) while a character or vehicle is moving.",
        "why": "Human eye follows the continuing motion, making the angle change feel completely seamless.",
        "when_not": "Do not cut on motionless static holds where no physical trajectory carries across.",
    },
    "cross_dissolve": {
        "name": "Cross Dissolve",
        "kind": "xfade",
        "default_duration": 0.55,
        "xfade": "fade",
        "requires_audio": False,
        "requires_motion_match": False,
        "what": "Gradual opacity blend from Shot A into Shot B over 0.4–1.0 seconds.",
        "when": "Passage of time, memories, reflective moments, or gentle entry into a study recap.",
        "why": "Softens temporal leaps and communicates emotional continuity.",
        "when_not": "Never use between every shot or inside fast action dialogue.",
    },
    "fade_to_black": {
        "name": "Fade to Black",
        "kind": "edge_fade",
        "default_duration": 0.6,
        "xfade": "fadeblack",
        "requires_audio": False,
        "requires_motion_match": False,
        "what": "Smoothly darkens Shot A into solid black.",
        "when": "Chapter endings, major emotional beats, or final closing of a video.",
        "why": "Gives the viewer clear visual closure and breathing space.",
        "when_not": "Avoid mid-sentence or between closely linked instructional steps.",
    },
    "fade_from_black": {
        "name": "Fade from Black",
        "kind": "edge_fade",
        "default_duration": 0.5,
        "xfade": None,
        "requires_audio": False,
        "requires_motion_match": False,
        "what": "Smoothly reveals Shot B out of solid black.",
        "when": "Opening shot of the video or start of a new act after a fade to black.",
        "why": "Establishes calm anticipation before action begins.",
        "when_not": "Avoid repeatedly mid-lesson.",
    },
    "j_cut": {
        "name": "J-Cut (Audio Lead)",
        "kind": "audio_lead",
        "default_duration": 0.0,
        "default_audio_lead": 0.85,
        "xfade": None,
        "requires_audio": True,
        "requires_motion_match": False,
        "what": "Audio from Shot B starts 0.5–1.5s BEFORE the picture cuts from Shot A to Shot B.",
        "when": "Introducing a new location (e.g., Lagos street traffic/bus approaching heard over night study room) or teacher voice entering before the visual cut.",
        "why": "Pulls the viewer naturally into the next scene and eliminates jarring audio/video cliffs.",
        "when_not": "Avoid when a shock reveal depends on simultaneous audio + visual impact.",
    },
    "l_cut": {
        "name": "L-Cut (Audio Trail)",
        "kind": "audio_trail",
        "default_duration": 0.0,
        "default_audio_trail": 0.85,
        "xfade": None,
        "requires_audio": True,
        "requires_motion_match": False,
        "what": "Audio from Shot A continues 0.5–1.5s AFTER the picture has cut to Shot B.",
        "when": "Letting a teacher sentence or ambient room tone linger as the viewer absorbs a fresh whiteboard diagram or reaction shot.",
        "why": "Keeps emotional and spoken continuity while visual focus shifts.",
        "when_not": "Avoid if Shot B immediately requires quiet focus for a distinct new speaker.",
    },
    "whip_pan": {
        "name": "Whip Pan",
        "kind": "xfade",
        "default_duration": 0.25,
        "xfade": "smoothleft",
        "requires_audio": True,
        "requires_motion_match": True,
        "what": "Rapid 4–6 frame directional camera sweep from Shot A to Shot B paired with a crisp whoosh.",
        "when": "Energetic motivated jump between locations, time shifts, or switching from animated story world to whiteboard breakdown.",
        "why": "Injects kinetic energy and clearly signals a change of place or mode.",
        "when_not": "Never overuse (>1–2 per minute) or use during quiet, somber moments.",
    },
    "wipe": {
        "name": "Wipe",
        "kind": "xfade",
        "default_duration": 0.35,
        "xfade": "wipeleft",
        "requires_audio": True,
        "requires_motion_match": False,
        "what": "A clean directional edge sweeps Shot B across Shot A (like wiping a whiteboard clean).",
        "when": "Transitioning cleanly between sequential whiteboard topics or before/after comparisons.",
        "why": "Intuitive classroom/storytelling metaphor for clearing the board.",
        "when_not": "Avoid in realistic dramatic scenes where it feels overly stylized.",
    },
    "smash_cut": {
        "name": "Smash Cut",
        "kind": "cut",
        "default_duration": 0.0,
        "xfade": None,
        "requires_audio": True,
        "requires_motion_match": False,
        "what": "Abrupt contrast cut from quiet/calm to loud/energetic (or vice versa), accented with an impact or sudden silence.",
        "when": "Deliberate surprise, comedy, alarm clock waking a sleeping student, or sudden realization.",
        "why": "Heightens emotional contrast and wakes viewer attention.",
        "when_not": "Never use accidentally or in routine instructional transitions.",
    },
    "zoom_transition": {
        "name": "Zoom Transition",
        "kind": "xfade",
        "default_duration": 0.35,
        "xfade": "zoomin",
        "requires_audio": True,
        "requires_motion_match": True,
        "what": "Rapid push-in zoom from Shot A directly into the center of Shot B (e.g., zooming into a student's notebook or a cell).",
        "when": "Diving from a macro real-world scene into a microscopic/whiteboard explanation.",
        "why": "Physically motivates the leap from outer world to inner detail.",
        "when_not": "Avoid when no logical focal object anchors the center zoom.",
    },
    "iris": {
        "name": "Iris / Shape Transition",
        "kind": "xfade",
        "default_duration": 0.45,
        "xfade": "circleopen",
        "requires_audio": False,
        "requires_motion_match": False,
        "what": "Circular aperture opening or closing reveal focused on a key character or prop.",
        "when": "Classic cartoon storytelling bookends, playful spotlights, or vintage story endings.",
        "why": "Evokes warm hand-drawn 2D cartoon heritage and directs the eye to one focal point.",
        "when_not": "Avoid in formal exam-prep math derivations.",
    },
}


def get_transition_info(name: str) -> dict[str, Any]:
    if name not in TRANSITION_CATALOG:
        raise ConfigValidationError(
            f"Unknown transition '{name}'. Supported: {', '.join(sorted(TRANSITION_CATALOG.keys()))}"
        )
    return dict(TRANSITION_CATALOG[name])


def apply_edge_fade(
    input_mp4: str | Path,
    output_mp4: str | Path,
    fade_in_sec: float = 0.0,
    fade_out_sec: float = 0.0,
    fps: int = 24,
    crf: int = 20,
    preset: str = "veryfast",
) -> Path:
    """Apply clean fade-from-black and/or fade-to-black to a video segment."""
    info = probe_media(input_mp4)
    dur = float(info.get("duration_sec") or 0.0)
    filters: list[str] = []
    if fade_in_sec > 0.01:
        filters.append(f"fade=t=in:st=0:d={min(fade_in_sec, dur * 0.45):.3f}")
    if fade_out_sec > 0.01 and dur > 0.1:
        d_out = min(fade_out_sec, dur * 0.45)
        st = max(0.0, dur - d_out)
        filters.append(f"fade=t=out:st={st:.3f}:d={d_out:.3f}")
    out_p = Path(output_mp4)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if not filters:
        run_ffmpeg(["-i", str(input_mp4), "-c", "copy", str(out_p)], desc="copy_no_fade")
        return out_p
    run_ffmpeg(
        [
            "-i",
            str(input_mp4),
            "-an",
            "-vf",
            ",".join(filters),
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
        ],
        desc="apply_edge_fade",
    )
    return out_p


def join_two_clips_xfade(
    clip_a: str | Path,
    clip_b: str | Path,
    output_mp4: str | Path,
    transition_name: str = "cross_dissolve",
    duration: float | None = None,
    fps: int = 24,
    crf: int = 20,
    preset: str = "veryfast",
) -> dict[str, Any]:
    """
    Join two normalized video clips using an FFmpeg `xfade` transition.
    Returns exact output path and resulting duration (dur_a + dur_b - trans_dur).
    """
    tinfo = get_transition_info(transition_name)
    xfade_mode = tinfo.get("xfade")
    t_dur = float(duration if duration is not None else tinfo.get("default_duration", 0.4))

    info_a = probe_media(clip_a)
    info_b = probe_media(clip_b)
    dur_a = float(info_a.get("duration_sec") or 0.0)
    dur_b = float(info_b.get("duration_sec") or 0.0)

    out_p = Path(output_mp4)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    if not xfade_mode or t_dur <= 0.02:
        # Clean hard cut via concat demuxer (zero re-encode!)
        lst = out_p.with_suffix(".concat.txt")
        lst.write_text(f"file '{Path(clip_a).resolve()}'\nfile '{Path(clip_b).resolve()}'\n", encoding="utf-8")
        try:
            run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out_p)], desc="hard_cut_concat")
        finally:
            lst.unlink(missing_ok=True)
        return {"output": str(out_p), "duration_sec": round(dur_a + dur_b, 4), "overlap_sec": 0.0}

    # Clamp transition duration safely below shortest clip
    t_dur = min(t_dur, dur_a * 0.45, dur_b * 0.45)
    offset = max(0.0, dur_a - t_dur)

    fc = (
        f"[0:v]settb=AVTB,fps={fps},format=yuv420p[v0];"
        f"[1:v]settb=AVTB,fps={fps},format=yuv420p[v1];"
        f"[v0][v1]xfade=transition={xfade_mode}:duration={t_dur:.4f}:offset={offset:.4f},format=yuv420p[vout]"
    )
    run_ffmpeg(
        [
            "-i",
            str(clip_a),
            "-i",
            str(clip_b),
            "-filter_complex",
            fc,
            "-map",
            "[vout]",
            "-an",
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
        ],
        desc=f"xfade({transition_name})",
    )
    return {
        "output": str(out_p),
        "duration_sec": round(dur_a + dur_b - t_dur, 4),
        "overlap_sec": round(t_dur, 4),
    }
