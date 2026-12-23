"""
Storyboard & Shot-Planning Workflow for Jovibe Video Studio.

Enforces disciplined pre-production:
  - Structured shot schema recording all required cinematography, acting, environment,
    transition, and audio metadata
  - Supports all three studio visual modes: `cartoon_2d`, `whiteboard`, `teacher`
    (plus `uploaded_clip` and `still_image`)
  - Generates Google Flow / Veo 10-second teacher-scene production sheets
  - Validates shot completeness and approval gate before final full-res rendering
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .utils import ConfigValidationError

VALID_SCENE_MODES = {"cartoon_2d", "whiteboard", "teacher", "uploaded_clip", "still_image"}
VALID_SHOT_SIZES = {
    "wide",
    "medium",
    "close_up",
    "extreme_close_up",
    "over_the_shoulder",
    "establishing",
    "insert",
    "tracking",
    "static",
}
VALID_TRANSITIONS = {
    "hard_cut",
    "match_cut",
    "cut_on_action",
    "cross_dissolve",
    "fade_to_black",
    "fade_from_black",
    "j_cut",
    "l_cut",
    "whip_pan",
    "wipe",
    "smash_cut",
    "zoom_transition",
    "iris",
}


@dataclass
class ShotPlan:
    shot_id: str
    duration: float
    scene_mode: str = "cartoon_2d"
    location: str = "Lagos Morning Street"
    time_of_day: str = "morning"
    camera_angle: str = "eye_level"
    shot_size: str = "wide"
    character_position: str = "center_left"
    character_action: str = "standing and breathing"
    facial_expression: str = "neutral"
    emotional_intention: str = "establish setting and character mood"
    background_movement: str = "drifting clouds, gently swaying trees"
    props: list[str] = field(default_factory=list)
    lighting: str = "warm natural morning sunlight"
    transition_in: str = "hard_cut"
    transition_out: str = "hard_cut"
    audio_cues: list[dict[str, Any]] = field(default_factory=list)
    dialogue_excerpt: str = ""
    teacher_flow_prompt: str | None = None
    scene_spec: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ShotPlan":
        valid = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**valid)

    def to_dict(self) -> dict[str, Any]:
        return {
            "shot_id": self.shot_id,
            "duration": self.duration,
            "scene_mode": self.scene_mode,
            "location": self.location,
            "time_of_day": self.time_of_day,
            "camera_angle": self.camera_angle,
            "shot_size": self.shot_size,
            "character_position": self.character_position,
            "character_action": self.character_action,
            "facial_expression": self.facial_expression,
            "emotional_intention": self.emotional_intention,
            "background_movement": self.background_movement,
            "props": list(self.props),
            "lighting": self.lighting,
            "transition_in": self.transition_in,
            "transition_out": self.transition_out,
            "audio_cues": list(self.audio_cues),
            "dialogue_excerpt": self.dialogue_excerpt,
            "teacher_flow_prompt": self.teacher_flow_prompt,
            "scene_spec": dict(self.scene_spec),
        }


@dataclass
class Storyboard:
    project_id: str
    title: str
    aspect_ratio: str = "16:9"
    fps: int = 24
    approved: bool = False
    creative_notes: str = ""
    shots: list[ShotPlan] = field(default_factory=list)

    def validate(self, require_approved: bool = False) -> list[str]:
        """Validate storyboard schema, transitions, durations, and approval status."""
        errors: list[str] = []
        if not self.project_id:
            errors.append("Storyboard missing project_id.")
        if not self.shots:
            errors.append("Storyboard has zero shots.")
        if require_approved and not self.approved:
            errors.append("Storyboard has not been approved yet (set approved=true before final full-res render).")

        seen_ids: set[str] = set()
        for idx, sh in enumerate(self.shots):
            if not sh.shot_id:
                errors.append(f"Shot index {idx} missing shot_id.")
            elif sh.shot_id in seen_ids:
                errors.append(f"Duplicate shot_id '{sh.shot_id}'.")
            seen_ids.add(sh.shot_id)

            if sh.duration <= 0.1:
                errors.append(f"Shot '{sh.shot_id}' has invalid duration {sh.duration}s (must be > 0.1s).")
            if sh.scene_mode not in VALID_SCENE_MODES:
                errors.append(f"Shot '{sh.shot_id}' invalid scene_mode '{sh.scene_mode}'.")
            if sh.shot_size not in VALID_SHOT_SIZES:
                errors.append(f"Shot '{sh.shot_id}' invalid shot_size '{sh.shot_size}'.")
            if sh.transition_in not in VALID_TRANSITIONS:
                errors.append(f"Shot '{sh.shot_id}' invalid transition_in '{sh.transition_in}'.")
            if sh.transition_out not in VALID_TRANSITIONS:
                errors.append(f"Shot '{sh.shot_id}' invalid transition_out '{sh.transition_out}'.")
        return errors

    def total_duration(self) -> float:
        return round(sum(s.duration for s in self.shots), 3)

    def teacher_scene_sheet(self) -> list[dict[str, Any]]:
        """Extract all 10-second Teacher scenes for user generation in Google Flow / Veo."""
        out: list[dict[str, Any]] = []
        cursor = 0.0
        for sh in self.shots:
            if sh.scene_mode == "teacher":
                out.append(
                    {
                        "shot_id": sh.shot_id,
                        "timeline_start": round(cursor, 2),
                        "timeline_end": round(cursor + sh.duration, 2),
                        "target_duration_sec": sh.duration,
                        "spoken_lines": sh.dialogue_excerpt,
                        "google_flow_prompt": sh.teacher_flow_prompt
                        or f"Warm, charismatic Nigerian female teacher in a clean bright studio, {sh.shot_size} shot, {sh.lighting}, speaking warmly and gesturing naturally while teaching.",
                        "expected_clip_path": f"teacher/{sh.shot_id}.mp4",
                    }
                )
            cursor += sh.duration
        return out

    def to_markdown(self) -> str:
        """Export a human-readable storyboard table and teacher-clip prompt sheet."""
        lines = [
            f"# Storyboard — {self.title}",
            "",
            f"- **Project ID:** `{self.project_id}`",
            f"- **Format:** `{self.aspect_ratio}` @ `{self.fps} fps`",
            f"- **Total Duration:** `{self.total_duration():.2f}s` across `{len(self.shots)}` shots",
            f"- **Approval Status:** `{'APPROVED' if self.approved else 'DRAFT (Awaiting Approval)'}`",
            "",
            "| Shot | Mode | Dur | Shot Size / Angle | Location & Lighting | Character Action & Emotion | Transitions (In -> Out) |",
            "|---|---|---:|---|---|---|---|",
        ]
        for sh in self.shots:
            lines.append(
                f"| `{sh.shot_id}` | `{sh.scene_mode}` | {sh.duration:.2f}s | {sh.shot_size} / {sh.camera_angle} | "
                f"{sh.location} ({sh.time_of_day}); {sh.lighting} | {sh.character_action} (*{sh.facial_expression}* — {sh.emotional_intention}) | "
                f"`{sh.transition_in}` -> `{sh.transition_out}` |"
            )

        teacher_slots = self.teacher_scene_sheet()
        if teacher_slots:
            lines.extend(["", "## Google Flow / Veo Teacher Scene Sheet (~10s Clips)", ""])
            for ts in teacher_slots:
                lines.extend(
                    [
                        f"### `{ts['shot_id']}` ({ts['timeline_start']:.1f}s – {ts['timeline_end']:.1f}s, {ts['target_duration_sec']:.1f}s)",
                        f"- **Upload clip to:** `{ts['expected_clip_path']}`",
                        f"- **Spoken lines:** \"{ts['spoken_lines']}\"",
                        f"- **Suggested Google Flow Prompt:** {ts['google_flow_prompt']}",
                        "",
                    ]
                )
        return "\n".join(lines) + "\n"

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "project_id": self.project_id,
            "title": self.title,
            "aspect_ratio": self.aspect_ratio,
            "fps": self.fps,
            "approved": self.approved,
            "creative_notes": self.creative_notes,
            "shots": [s.to_dict() for s in self.shots],
        }
        p.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Storyboard":
        p = Path(path)
        if not p.is_file():
            raise ConfigValidationError(f"Storyboard file not found: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        return cls(
            project_id=str(data.get("project_id", p.stem)),
            title=str(data.get("title", p.stem)),
            aspect_ratio=str(data.get("aspect_ratio", "16:9")),
            fps=int(data.get("fps", 24)),
            approved=bool(data.get("approved", False)),
            creative_notes=str(data.get("creative_notes", "")),
            shots=[ShotPlan.from_dict(s) for s in data.get("shots", [])],
        )


# ---------------------------------------------------------------------------
# LearnItCurve Educational Content Standard Validators & Helpers
# ---------------------------------------------------------------------------

import re as _re

SCENE_MARKER_RE = _re.compile(r"^\s*\[SCENE\s+\d+[^\]]*\]\s*$", _re.IGNORECASE | _re.MULTILINE)


def strip_scene_markers(master_narration: str) -> str:
    """Remove inline `[SCENE XX — ...]` production instructions so TTS never speaks them aloud."""
    cleaned = SCENE_MARKER_RE.sub("", master_narration)
    return _re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _normalize_exact_words(text: str) -> list[str]:
    return _re.findall(r"[a-z0-9']+", text.lower())


def verify_teacher_dialogue_parity(
    master_narration: str,
    teacher_scenes: list[dict[str, Any]],
    expected_count: int = 5,
) -> dict[str, Any]:
    """
    Enforce LearnItCurve Standard §7:
      - Exactly 5 teacher scenes by default (unless explicitly overridden)
      - Every teacher scene's Google Flow dialogue MUST match the master narration WORD-FOR-WORD.
    """
    issues: list[str] = []
    if expected_count > 0 and len(teacher_scenes) != expected_count:
        issues.append(f"Expected exactly {expected_count} teacher scenes, found {len(teacher_scenes)}.")

    spoken_master = strip_scene_markers(master_narration)
    master_words = _normalize_exact_words(spoken_master)
    master_joined = " ".join(master_words)

    for idx, ts in enumerate(teacher_scenes, start=1):
        dlg = str(ts.get("dialogue", ts.get("spoken_lines", ""))).strip()
        if not dlg:
            issues.append(f"Teacher clip #{idx} has empty dialogue.")
            continue
        dlg_words = _normalize_exact_words(dlg)
        if not dlg_words:
            issues.append(f"Teacher clip #{idx} has no spoken words.")
            continue
        if " ".join(dlg_words) not in master_joined:
            issues.append(
                f"Teacher clip #{idx} dialogue does NOT match master narration word-for-word: '{dlg[:80]}...'"
            )
        # Practical ~10s check (~28-35 words max for natural 10s classroom pacing)
        if len(dlg_words) > 38:
            issues.append(
                f"Teacher clip #{idx} has {len(dlg_words)} words — likely too long to fit naturally in a 10-second Flow clip."
            )

    return {"ok": len(issues) == 0, "teacher_scene_count": len(teacher_scenes), "issues": issues}


def estimate_lesson_runtime(
    master_narration: str,
    total_pause_sec: float = 0.0,
    wpm: float = 135.0,
    max_minutes: float = 10.0,
) -> dict[str, Any]:
    """Estimate realistic spoken runtime + silent learning pauses separately and enforce the 10-min cap."""
    spoken = strip_scene_markers(master_narration)
    words = _normalize_exact_words(spoken)
    spoken_sec = round((len(words) / max(wpm, 60.0)) * 60.0, 2)
    total_sec = round(spoken_sec + max(0.0, total_pause_sec), 2)
    within_limit = total_sec <= max_minutes * 60.0
    return {
        "word_count": len(words),
        "wpm": wpm,
        "estimated_spoken_sec": spoken_sec,
        "planned_pauses_sec": round(total_pause_sec, 2),
        "estimated_total_sec": total_sec,
        "estimated_total_min": round(total_sec / 60.0, 2),
        "within_10min_limit": within_limit,
    }


def map_master_to_timeline_sec(master_sec: float, pause_map: dict[str, Any]) -> float:
    """Shift a raw master-audio timestamp to exact timeline seconds after silent learning pauses."""
    pauses = pause_map.get("learning_pauses") or pause_map.get("pauses") or []
    offset = 0.0
    for p in pauses:
        if float(p.get("after_master_sec", 0.0)) <= master_sec + 1e-6:
            offset += float(p.get("duration_sec", 0.0))
    return round(master_sec + offset, 3)

