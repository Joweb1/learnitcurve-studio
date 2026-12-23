"""
Persistent Conversational Project State, Revision History & Recovery Engine
for LearnItCurve Studio.

Preserves complete state across multi-turn browser/CLI conversations and interrupted
VPS sessions without ever silently discarding or overwriting approved content:
  - Project identity & active operational mode (content_development | video_planning | video_production)
  - Conversation context & explicit user decisions
  - Original user-supplied source materials (strictly separated from externally researched sources)
  - Approved lesson content & narration (archived to `revisions/` before any modification)
  - Dynamic storyboard, scene specifications, asset requirements & uploaded assets
  - Explicit multi-stage approval gates (content -> storyboard -> assets -> production authorization)
  - Render progress checkpoints (per-scene completion for interrupted render recovery)
  - Internal QA results & final video location
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .utils import ConfigValidationError

VALID_MODES = ("content_development", "video_planning", "video_production")
VALID_NARRATION_MODES = ("uploaded", "gemini_tts")
VALID_PRODUCTION_STATUS = ("idle", "in_progress", "interrupted", "completed", "failed")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ProjectState:
    project_id: str
    title: str
    subject: str = ""
    mode: str = "content_development"
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    revision: int = 1

    # Conversation & Source Separation
    conversation_context: list[dict[str, Any]] = field(default_factory=list)
    source_materials: list[dict[str, Any]] = field(default_factory=list)
    extracted_content: dict[str, Any] = field(default_factory=dict)
    researched_information: list[dict[str, Any]] = field(default_factory=list)
    exam_questions: list[dict[str, Any]] = field(default_factory=list)

    # Approved Content & Storyboard
    approved_content: dict[str, Any] = field(default_factory=dict)
    narration: dict[str, Any] = field(default_factory=lambda: {"source": None, "script": "", "audio_path": None})
    storyboard_path: str | None = None
    scene_spec_path: str | None = None

    # Assets & Optional Decisions
    uploaded_assets: dict[str, list[dict[str, Any]]] = field(
        default_factory=lambda: {"sources": [], "audio": [], "teacher": [], "animation": [], "images": [], "sfx": []}
    )
    asset_requirements: dict[str, Any] = field(
        default_factory=lambda: {
            "narration_mode": None,  # "uploaded" | "gemini_tts"
            "teacher_clips_required": [],
            "supporting_images_required": [],
            "missing_assets": [],
        }
    )
    user_decisions: dict[str, Any] = field(
        default_factory=lambda: {
            "aspect_ratio": "16:9",
            "preset": "landscape_1080p",
            "use_teacher_footage": False,
            "use_supporting_images": False,
            "use_cartoon_animation": False,
            "narration_mode": None,
            "teacher_name": None,
        }
    )

    # Explicit Approval Gates
    approvals: dict[str, Any] = field(
        default_factory=lambda: {
            "content_approved": False,
            "content_approved_at": None,
            "storyboard_approved": False,
            "storyboard_approved_at": None,
            "assets_ready": False,
            "production_authorized": False,
            "production_authorized_at": None,
        }
    )

    # Production Progress, Recovery & QA
    production_status: str = "idle"
    render_progress: dict[str, Any] = field(
        default_factory=lambda: {
            "completed_scenes": [],
            "current_scene": None,
            "work_dir": None,
            "last_error": None,
        }
    )
    qa_results: dict[str, Any] = field(default_factory=dict)
    final_video_path: str | None = None
    revision_log: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "title": self.title,
            "subject": self.subject,
            "mode": self.mode,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "revision": self.revision,
            "conversation_context": copy.deepcopy(self.conversation_context),
            "source_materials": copy.deepcopy(self.source_materials),
            "extracted_content": copy.deepcopy(self.extracted_content),
            "researched_information": copy.deepcopy(self.researched_information),
            "exam_questions": copy.deepcopy(self.exam_questions),
            "approved_content": copy.deepcopy(self.approved_content),
            "narration": copy.deepcopy(self.narration),
            "storyboard_path": self.storyboard_path,
            "scene_spec_path": self.scene_spec_path,
            "uploaded_assets": copy.deepcopy(self.uploaded_assets),
            "asset_requirements": copy.deepcopy(self.asset_requirements),
            "user_decisions": copy.deepcopy(self.user_decisions),
            "approvals": copy.deepcopy(self.approvals),
            "production_status": self.production_status,
            "render_progress": copy.deepcopy(self.render_progress),
            "qa_results": copy.deepcopy(self.qa_results),
            "final_video_path": self.final_video_path,
            "revision_log": copy.deepcopy(self.revision_log),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProjectState":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)

    @classmethod
    def load(cls, project_dir: str | Path) -> "ProjectState":
        p = Path(project_dir) / "project_state.json"
        if not p.is_file():
            raise ConfigValidationError(f"Project state file not found: {p}")
        return cls.from_dict(json.loads(p.read_text(encoding="utf-8")))

    def save(self, project_dir: str | Path, record_revision_reason: str | None = None) -> Path:
        root = Path(project_dir)
        root.mkdir(parents=True, exist_ok=True)
        state_path = root / "project_state.json"

        # Archive prior revision cleanly before overwriting approved content or major transitions
        if record_revision_reason and state_path.is_file():
            rev_dir = root / "revisions"
            rev_dir.mkdir(parents=True, exist_ok=True)
            snap = rev_dir / f"rev_{self.revision:04d}.json"
            snap.write_text(state_path.read_text(encoding="utf-8"), encoding="utf-8")
            self.revision += 1
            self.revision_log.append(
                {
                    "revision": self.revision,
                    "timestamp": _utc_now(),
                    "reason": record_revision_reason,
                    "previous_snapshot": f"revisions/{snap.name}",
                }
            )

        self.updated_at = _utc_now()
        state_path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        return state_path

    # -----------------------------------------------------------------------
    # Explicit Mode & Approval Gate Transitions
    # -----------------------------------------------------------------------

    def approve_content(self, content_payload: dict[str, Any], project_dir: str | Path | None = None) -> None:
        """Record explicit user approval of lesson content (Mode A -> ready for Mode B)."""
        was_approved = bool(self.approvals.get("content_approved"))
        self.approved_content = copy.deepcopy(content_payload)
        self.approvals["content_approved"] = True
        self.approvals["content_approved_at"] = _utc_now()
        # Any new content approval requires re-confirming downstream storyboard/production if already set
        if was_approved:
            self.approvals["storyboard_approved"] = False
            self.approvals["production_authorized"] = False
        if project_dir is not None:
            self.save(project_dir, record_revision_reason="Content approved / updated")

    def enter_video_planning(self, project_dir: str | Path | None = None) -> None:
        """Transition into Mode B (Video Planning) only after content is explicitly approved."""
        if not self.approvals.get("content_approved"):
            raise ConfigValidationError("Cannot enter Mode B (video_planning) before lesson content is approved.")
        self.mode = "video_planning"
        if project_dir is not None:
            self.save(project_dir, record_revision_reason="Entered Mode B: video_planning")

    def approve_storyboard(self, storyboard_path: str, project_dir: str | Path | None = None) -> None:
        """Record explicit user approval of storyboard."""
        if not self.approvals.get("content_approved"):
            raise ConfigValidationError("Cannot approve storyboard before lesson content is approved.")
        self.storyboard_path = storyboard_path
        self.approvals["storyboard_approved"] = True
        self.approvals["storyboard_approved_at"] = _utc_now()
        if project_dir is not None:
            self.save(project_dir, record_revision_reason="Storyboard approved")

    def authorize_production(self, assets_ready: bool = True, project_dir: str | Path | None = None) -> None:
        """Authorize Mode C (Video Production) only when content, storyboard, and assets are ready."""
        missing = self.check_production_readiness(require_authorization=False, override_assets_ready=assets_ready)
        if missing:
            raise ConfigValidationError(f"Cannot authorize production: {'; '.join(missing)}")
        self.approvals["assets_ready"] = bool(assets_ready)
        self.approvals["production_authorized"] = True
        self.approvals["production_authorized_at"] = _utc_now()
        self.mode = "video_production"
        if project_dir is not None:
            self.save(project_dir, record_revision_reason="Production authorized (Mode C)")

    def check_production_readiness(
        self,
        require_authorization: bool = True,
        override_assets_ready: bool | None = None,
    ) -> list[str]:
        """Return list of unsatisfied prerequisites blocking Mode C final video production."""
        issues: list[str] = []
        if not self.approvals.get("content_approved"):
            issues.append("Lesson content has not been approved (Mode A gate).")
        if not self.approvals.get("storyboard_approved"):
            issues.append("Storyboard has not been approved (Mode B gate).")
        a_ready = self.approvals.get("assets_ready") if override_assets_ready is None else override_assets_ready
        if not a_ready:
            missing_list = self.asset_requirements.get("missing_assets") or []
            detail = f" Missing: {', '.join(missing_list)}" if missing_list else ""
            issues.append(f"Required production assets are not marked ready.{detail}")
        if require_authorization and not self.approvals.get("production_authorized"):
            issues.append("Explicit final production authorization has not been granted.")
        return issues

    def record_scene_completed(self, scene_id: str, project_dir: str | Path) -> None:
        """Checkpoint completed scene IDs so interrupted renders recover cleanly."""
        done = self.render_progress.setdefault("completed_scenes", [])
        if scene_id not in done:
            done.append(scene_id)
        self.render_progress["current_scene"] = None
        self.save(project_dir)

    def mark_interrupted(self, scene_id: str | None, error_msg: str, project_dir: str | Path) -> None:
        self.production_status = "interrupted"
        self.render_progress["current_scene"] = scene_id
        self.render_progress["last_error"] = error_msg
        self.save(project_dir, record_revision_reason=f"Production interrupted at {scene_id or 'assembly'}")
