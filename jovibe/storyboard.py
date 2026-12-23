"""
Storyboard, Dynamic Shot Planning & LearnItCurve Validation Engine.

Supports the conversational remote LearnItCurve workflow:
  - Dynamic scene counts determined naturally by lesson content (NO fixed ~40 scenes)
  - Optional, dynamic teacher footage (0, 1, 2, 3, ... clips — NO fixed 5-clip mandate)
  - Strict 10-minute (600.0s) maximum duration with NO fixed minimum duration
  - Mandatory verifiable past examination question validation (JAMB first, WAEC second;
    NO automatic NECO fallback, NO fabricated years or question numbers)
  - Readable Markdown storyboard review table mapping exact narration to every scene
  - Word-for-word dialogue parity verification whenever teacher footage is used
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .utils import ConfigValidationError

MAX_VIDEO_DURATION_SEC = 600.0  # Strict 10-minute ceiling; no fixed minimum duration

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
ALLOWED_EXAM_BODIES = {"JAMB", "WAEC"}


@dataclass
class ShotPlan:
    shot_id: str
    duration: float
    scene_mode: str = "whiteboard"
    location: str = "Clean Plain Whiteboard"
    time_of_day: str = "neutral"
    camera_angle: str = "straight_on"
    shot_size: str = "static"
    character_position: str = "none"
    character_action: str = ""
    facial_expression: str = "neutral"
    emotional_intention: str = ""
    background_movement: str = ""
    props: list[str] = field(default_factory=list)
    lighting: str = "even clean illumination"
    transition_in: str = "hard_cut"
    transition_out: str = "hard_cut"
    audio_cues: list[dict[str, Any]] = field(default_factory=list)
    dialogue_excerpt: str = ""
    visual_description: str = ""
    required_assets: list[str] = field(default_factory=list)
    teacher_flow_prompt: str | None = None
    whiteboard_instructions: str = ""
    cartoon_instructions: str = ""
    supporting_image_prompt: str | None = None
    audio_instructions: str = ""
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
            "visual_description": self.visual_description,
            "required_assets": list(self.required_assets),
            "teacher_flow_prompt": self.teacher_flow_prompt,
            "whiteboard_instructions": self.whiteboard_instructions,
            "cartoon_instructions": self.cartoon_instructions,
            "supporting_image_prompt": self.supporting_image_prompt,
            "audio_instructions": self.audio_instructions,
            "scene_spec": dict(self.scene_spec),
        }


@dataclass
class Storyboard:
    project_id: str
    title: str
    aspect_ratio: str = "16:9"
    fps: int = 24
    approved: bool = False
    learning_objectives: list[str] = field(default_factory=list)
    master_narration: str = ""
    creative_notes: str = ""
    exam_questions: list[dict[str, Any]] = field(default_factory=list)
    shots: list[ShotPlan] = field(default_factory=list)

    def total_duration(self) -> float:
        return round(sum(s.duration for s in self.shots), 3)

    def scene_windows(self) -> list[dict[str, Any]]:
        """Compute sequential scene number, start_time, end_time, and duration."""
        windows: list[dict[str, Any]] = []
        cursor = 0.0
        for idx, sh in enumerate(self.shots, start=1):
            st = round(cursor, 2)
            en = round(cursor + sh.duration, 2)
            windows.append({"scene_number": idx, "shot_id": sh.shot_id, "start_sec": st, "end_sec": en, "duration_sec": round(sh.duration, 2)})
            cursor += sh.duration
        return windows

    def validate(
        self,
        require_approved: bool = False,
        max_duration_sec: float = MAX_VIDEO_DURATION_SEC,
        allow_cartoon: bool = True,
    ) -> list[str]:
        """Validate storyboard schema, transitions, dynamic durations (<= 600s), narration consistency & approval."""
        errors: list[str] = []
        if not self.project_id:
            errors.append("Storyboard missing project_id.")
        if not self.shots:
            errors.append("Storyboard has zero shots.")
        if require_approved and not self.approved:
            errors.append("Storyboard has not been approved yet (explicit user approval required before Mode C production).")

        total = self.total_duration()
        if total > max_duration_sec + 1e-6:
            errors.append(
                f"Storyboard total duration ({total:.2f}s) exceeds strict maximum limit of {max_duration_sec:.0f}s (10 minutes). "
                "Recommend splitting the lesson into separate subtopics."
            )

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
            if not allow_cartoon and sh.scene_mode == "cartoon_2d":
                errors.append(f"Shot '{sh.shot_id}' uses 'cartoon_2d' while cartoon animation is disabled for this project.")
            if sh.shot_size not in VALID_SHOT_SIZES:
                errors.append(f"Shot '{sh.shot_id}' invalid shot_size '{sh.shot_size}'.")
            if sh.transition_in not in VALID_TRANSITIONS:
                errors.append(f"Shot '{sh.shot_id}' invalid transition_in '{sh.transition_in}'.")
            if sh.transition_out not in VALID_TRANSITIONS:
                errors.append(f"Shot '{sh.shot_id}' invalid transition_out '{sh.transition_out}'.")

        # Verify scene narration consistency when complete master_narration is provided
        if self.master_narration.strip() and any(sh.dialogue_excerpt.strip() for sh in self.shots):
            master_norm = " ".join(_normalize_exact_words(strip_scene_markers(self.master_narration)))
            for sh in self.shots:
                ex = sh.dialogue_excerpt.strip()
                if ex:
                    ex_norm = " ".join(_normalize_exact_words(ex))
                    if ex_norm and ex_norm not in master_norm:
                        errors.append(
                            f"Shot '{sh.shot_id}' assigned narration does not match master_narration cleanly."
                        )

        return errors

    def teacher_scene_sheet(self) -> list[dict[str, Any]]:
        """Extract all optional Teacher scenes (0..N dynamic count) with timestamps & prompts."""
        out: list[dict[str, Any]] = []
        cursor = 0.0
        for idx, sh in enumerate(self.shots, start=1):
            if sh.scene_mode == "teacher":
                out.append(
                    {
                        "scene_number": idx,
                        "shot_id": sh.shot_id,
                        "timeline_start": round(cursor, 2),
                        "timeline_end": round(cursor + sh.duration, 2),
                        "target_duration_sec": sh.duration,
                        "spoken_lines": sh.dialogue_excerpt,
                        "google_flow_prompt": sh.teacher_flow_prompt or "",
                        "expected_clip_path": f"teacher/{sh.shot_id}.mp4",
                    }
                )
            cursor += sh.duration
        return out

    def to_markdown(self) -> str:
        """Export a clear, human-reviewable storyboard table mapping every scene to its exact narration & assets."""
        lines = [
            f"# Storyboard — {self.title}",
            "",
            f"- **Project ID:** `{self.project_id}`",
            f"- **Format:** `{self.aspect_ratio}` @ `{self.fps} fps`",
            f"- **Estimated Duration:** `{self.total_duration():.2f}s` (`{self.total_duration() / 60.0:.2f} min`, max `10.00 min`) across `{len(self.shots)}` scenes",
            f"- **Approval Status:** `{'APPROVED' if self.approved else 'DRAFT (Awaiting User Approval)'}`",
        ]
        if self.learning_objectives:
            lines.append("- **Learning Objectives:** " + "; ".join(self.learning_objectives))
        lines.extend(
            [
                "",
                "| # | Scene ID | Time (Start–End) | Dur | Mode | Assigned Narration | Visual Description & Instructions | Required Assets | Audio & Transitions |",
                "|---:|---|---|---:|---|---|---|---|---|",
            ]
        )
        cursor = 0.0
        for idx, sh in enumerate(self.shots, start=1):
            st, en = cursor, cursor + sh.duration
            cursor = en
            vis_parts = [p for p in [sh.visual_description, sh.whiteboard_instructions, sh.cartoon_instructions, sh.character_action] if p]
            vis_txt = "; ".join(vis_parts) or sh.location
            assets_txt = ", ".join(sh.required_assets) if sh.required_assets else ("teacher clip" if sh.scene_mode == "teacher" else "built-in renderer")
            aud_txt = sh.audio_instructions or ("Voice only (no music/SFX)" if sh.scene_mode in {"whiteboard", "teacher"} else "Story ambience/SFX")
            nar_txt = sh.dialogue_excerpt.replace("\n", " ").replace("|", "\\|")
            lines.append(
                f"| {idx} | `{sh.shot_id}` | {st:.1f}s–{en:.1f}s | {sh.duration:.1f}s | `{sh.scene_mode}` | "
                f"{nar_txt} | {vis_txt.replace('|', '\\|')} | {assets_txt} | {aud_txt}; `{sh.transition_in}` -> `{sh.transition_out}` |"
            )

        teacher_slots = self.teacher_scene_sheet()
        if teacher_slots:
            lines.extend(["", f"## Optional Teacher Footage Requirements ({len(teacher_slots)} clip(s))", ""])
            for ts in teacher_slots:
                lines.extend(
                    [
                        f"### Scene {ts['scene_number']}: `{ts['shot_id']}` ({ts['timeline_start']:.1f}s–{ts['timeline_end']:.1f}s, {ts['target_duration_sec']:.1f}s)",
                        f"- **Upload clip to:** `{ts['expected_clip_path']}`",
                        f"- **Exact spoken lines:** \"{ts['spoken_lines']}\"",
                        f"- **Google Flow / Footage Prompt:** {ts['google_flow_prompt'] or '(Define with user teacher identity)'}",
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
            "learning_objectives": list(self.learning_objectives),
            "master_narration": self.master_narration,
            "creative_notes": self.creative_notes,
            "exam_questions": list(self.exam_questions),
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
            learning_objectives=list(data.get("learning_objectives", [])),
            master_narration=str(data.get("master_narration", "")),
            creative_notes=str(data.get("creative_notes", "")),
            exam_questions=list(data.get("exam_questions", [])),
            shots=[ShotPlan.from_dict(s) for s in data.get("shots", [])],
        )


# ---------------------------------------------------------------------------
# LearnItCurve Educational Content Validators & Helpers
# ---------------------------------------------------------------------------

SCENE_MARKER_RE = re.compile(r"^\s*\[SCENE\s+\d+[^\]]*\]\s*$", re.IGNORECASE | re.MULTILINE)


def strip_scene_markers(master_narration: str) -> str:
    """Remove inline `[SCENE XX — ...]` production instructions so TTS never speaks them aloud."""
    cleaned = SCENE_MARKER_RE.sub("", master_narration)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _normalize_exact_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def validate_exam_question(question: dict[str, Any]) -> dict[str, Any]:
    """
    Validate a mandatory past examination question:
      - Required priority: JAMB first, WAEC second (NECO is NOT an automatic fallback)
      - Requires exam_body, year, question_number, question_text, verified_answer, explanation
      - Rejects unverified or fabricated entries
    """
    issues: list[str] = []
    body = str(question.get("exam_body", "")).strip().upper()
    if body not in ALLOWED_EXAM_BODIES:
        issues.append(
            f"exam_body must be 'JAMB' (priority 1) or 'WAEC' (priority 2); got '{body or 'missing'}'. "
            "NECO is not an automatic fallback."
        )
    if not question.get("year"):
        issues.append("Missing verified examination year.")
    if not question.get("question_number"):
        issues.append("Missing exact question_number.")
    if not str(question.get("question_text", "")).strip():
        issues.append("Missing question_text.")
    if not str(question.get("verified_answer", "")).strip():
        issues.append("Missing verified_answer.")
    if not str(question.get("explanation", "")).strip():
        issues.append("Missing explanation / worked solution.")
    if not bool(question.get("verified", False)):
        issues.append("Question is not marked verified=true — never present unverified questions as authentic past exams.")
    return {"ok": len(issues) == 0, "exam_body": body, "issues": issues}


def verify_teacher_dialogue_parity(
    master_narration: str,
    teacher_scenes: list[dict[str, Any]],
    expected_count: int | None = None,
) -> dict[str, Any]:
    """
    Verify exact word-for-word parity between optional teacher scenes (0..N dynamic count)
    and the continuous master narration. Does NOT mandate a fixed number of teacher scenes
    unless `expected_count` is explicitly supplied by the caller.
    """
    issues: list[str] = []
    if expected_count is not None and len(teacher_scenes) != expected_count:
        issues.append(f"Expected {expected_count} teacher scenes, found {len(teacher_scenes)}.")

    if not teacher_scenes:
        return {"ok": len(issues) == 0, "teacher_scene_count": 0, "issues": issues}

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

    return {"ok": len(issues) == 0, "teacher_scene_count": len(teacher_scenes), "issues": issues}


def estimate_lesson_runtime(
    master_narration: str,
    total_pause_sec: float = 0.0,
    wpm: float = 135.0,
    max_minutes: float = 10.0,
) -> dict[str, Any]:
    """Estimate realistic spoken runtime + silent learning pauses separately and enforce strict 10-min cap (no fixed min)."""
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
        "max_duration_sec": max_minutes * 60.0,
    }


def map_master_to_timeline_sec(master_sec: float, pause_map: dict[str, Any]) -> float:
    """Shift a raw master-audio timestamp to exact timeline seconds after silent learning pauses."""
    pauses = pause_map.get("learning_pauses") or pause_map.get("pauses") or []
    offset = 0.0
    for p in pauses:
        if float(p.get("after_master_sec", 0.0)) <= master_sec + 1e-6:
            offset += float(p.get("duration_sec", 0.0))
    return round(master_sec + offset, 3)
