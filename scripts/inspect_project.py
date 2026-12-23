#!/usr/bin/env python3
"""
Conversational Project Discovery, State & Asset Inspector for LearnItCurve Studio.

Works headlessly on any remote VPS or CLI project workspace (no local desktop browser
or local Web Studio required):
  - Loads persistent `project_state.json` (mode, revision, approval gates, user decisions,
    source-vs-research records, render progress, and interrupted-render recovery availability)
  - Inspects teacher-supplied documents in `sources/` (.pdf, .txt, .docx, .md, images, audio, video)
  - Probes all uploaded media in `audio/`, `teacher/`, `animation/`, `images/`, `sfx/`, `references/`, `output/`
  - Reports clear production readiness and missing assets so Antigravity can continue any session seamlessly.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jovibe.project_state import ProjectState
from jovibe.utils import MediaError, probe_media

MEDIA_EXTS = {
    ".mp4",
    ".mov",
    ".m4v",
    ".webm",
    ".mkv",
    ".wav",
    ".mp3",
    ".m4a",
    ".aac",
    ".ogg",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
}
DOC_EXTS = {".pdf", ".txt", ".docx", ".md", ".rtf", ".csv", ".json"}
DEFAULT_PROJECTS_ROOT = Path(os.environ.get("JOVIBE_PROJECTS_ROOT") or (ROOT / "projects"))


def resolve_project(arg: str) -> Path:
    p = Path(arg).expanduser()
    if p.is_dir():
        return p.resolve()
    cand = DEFAULT_PROJECTS_ROOT / arg
    if cand.is_dir():
        return cand.resolve()
    raise FileNotFoundError(f"Project not found at '{arg}' or '{cand}'")


def main() -> None:
    if len(sys.argv) < 2:
        projs = (
            sorted(d.name for d in DEFAULT_PROJECTS_ROOT.iterdir() if d.is_dir() and not d.name.startswith("."))
            if DEFAULT_PROJECTS_ROOT.is_dir()
            else []
        )
        print(json.dumps({"projects_root": str(DEFAULT_PROJECTS_ROOT), "available_projects": projs}, indent=2))
        return

    pdir = resolve_project(sys.argv[1])
    state_p = pdir / "project_state.json"
    state: ProjectState | None = ProjectState.load(pdir) if state_p.is_file() else None

    meta_p = pdir / "project.json"
    meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}
    dir_file = pdir / "script" / "direction.md"
    direction = dir_file.read_text(encoding="utf-8") if dir_file.is_file() else meta.get("creative_direction", "")
    asset_notes = meta.get("assets", {})

    inventory: dict[str, list[dict[str, Any]]] = {}
    for item in sorted(pdir.rglob("*")):
        if not item.is_file():
            continue
        rel = item.relative_to(pdir)
        if any(part.startswith(".") for part in rel.parts) or item.name in {"project.json", "project_state.json"}:
            continue
        top = rel.parts[0] if len(rel.parts) > 1 else "root"
        rel_s = rel.as_posix()
        rec: dict[str, Any] = {
            "relative_path": rel_s,
            "size_bytes": item.stat().st_size,
            "kind": "document" if item.suffix.lower() in DOC_EXTS else ("media" if item.suffix.lower() in MEDIA_EXTS else "other"),
            "user_note": asset_notes.get(rel_s, ""),
        }
        if item.suffix.lower() in MEDIA_EXTS:
            try:
                rec.update(probe_media(item))
            except MediaError as exc:
                rec["probe_error"] = str(exc)
        inventory.setdefault(top, []).append(rec)

    has_sources = len(inventory.get("sources", [])) > 0
    has_audio = len(inventory.get("audio", [])) > 0
    has_teacher = len(inventory.get("teacher", [])) > 0
    has_anim = len(inventory.get("animation", [])) > 0
    has_images = len([i for i in inventory.get("images", []) if not i["relative_path"].startswith("images/generated/")]) > 0
    has_custom_sfx = len(inventory.get("sfx", [])) > 0

    is_hybrid = any([has_audio, has_teacher, has_anim, has_images, has_custom_sfx])
    asset_mode = "USER_ASSET_HYBRID_MODE" if is_hybrid else "AUTONOMOUS_FULL_PRODUCTION_MODE"

    # Check if an interrupted render work directory exists for recovery
    work_dirs = sorted(str(d) for d in (pdir / "output").glob(".work_*") if d.is_dir()) if (pdir / "output").is_dir() else []
    can_resume = bool(
        work_dirs
        or (
            state is not None
            and state.production_status == "interrupted"
            and state.render_progress.get("work_dir")
            and Path(str(state.render_progress["work_dir"])).is_dir()
        )
    )

    operational_mode = state.mode if state else "content_development"
    readiness_blockers = state.check_production_readiness(require_authorization=True) if state else [
        "No project_state.json found yet; initialize Mode A content development state."
    ]

    guidance_parts: list[str] = [f"Active operational mode: {operational_mode}."]
    if has_sources:
        guidance_parts.append("Analyze teacher-supplied files in sources/ first and preserve the teacher's educational meaning.")
    if has_audio:
        guidance_parts.append("Uploaded audio/ detected: treat as authoritative master narration when confirmed.")
    if has_teacher:
        guidance_parts.append("Optional uploaded teacher/ clips detected: match speech to master narration and mute clip audio (-an) in final render.")
    if has_images:
        guidance_parts.append("Uploaded images/ detected: place according to approved storyboard.")
    if not has_images and not has_teacher:
        guidance_parts.append("Whiteboard and procedural drawing engines can handle visuals cleanly without mandatory external images or teacher footage.")
    if can_resume:
        guidance_parts.append("Interrupted render checkpoint detected: resume with scripts/produce_video.py (default --resume enabled).")

    payload: dict[str, Any] = {
        "project_id": pdir.name,
        "project_dir": str(pdir),
        "title": state.title if state else meta.get("title", pdir.name),
        "subject": state.subject if state else "",
        "operational_mode": operational_mode,
        "aspect_ratio": state.user_decisions.get("aspect_ratio", "16:9") if state else meta.get("aspect_ratio", "16:9"),
        "production_mode": asset_mode,
        "creative_direction": direction,
        "state_summary": (
            {
                "revision": state.revision,
                "approvals": state.approvals,
                "user_decisions": state.user_decisions,
                "production_status": state.production_status,
                "render_progress": state.render_progress,
                "source_material_count": len(state.source_materials),
                "researched_source_count": len(state.researched_information),
                "exam_question_count": len(state.exam_questions),
                "missing_assets": state.asset_requirements.get("missing_assets", []),
                "final_video_path": state.final_video_path,
            }
            if state
            else None
        ),
        "production_readiness_blockers": readiness_blockers,
        "can_resume_interrupted_render": can_resume,
        "detected_user_assets": {
            "source_document_count": len(inventory.get("sources", [])),
            "master_audio_count": len(inventory.get("audio", [])),
            "teacher_clip_count": len(inventory.get("teacher", [])),
            "external_animation_count": len(inventory.get("animation", [])),
            "uploaded_image_count": len([i for i in inventory.get("images", []) if not i["relative_path"].startswith("images/generated/")]),
            "custom_sfx_count": len(inventory.get("sfx", [])),
        },
        "guidance": " ".join(guidance_parts),
        "inventory": inventory,
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
