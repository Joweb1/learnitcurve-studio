#!/usr/bin/env python3
"""
Phase 1 Project Discovery & Asset Inspector for Jovibe Video Studio.

Inspects any project folder (created via Web Studio UI or scripts/new_project.py):
  - Probes all uploaded media in audio/, teacher/, animation/, images/, sfx/, references/, output/
  - Reads user Creative Direction (`script/direction.md` / `project.json`) & per-asset notes
  - Automatically determines operating mode:
      * USER_ASSET_HYBRID_MODE: User uploaded master audio, teacher clips, images, animation clips, or SFX
      * AUTONOMOUS_FULL_PRODUCTION_MODE: No external clips uploaded; AI produces complete video from user direction
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jovibe.utils import MediaError, probe_media

MEDIA_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".wav", ".mp3", ".m4a", ".aac", ".ogg", ".png", ".jpg", ".jpeg", ".webp", ".gif"}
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
        projs = sorted(d.name for d in DEFAULT_PROJECTS_ROOT.iterdir() if d.is_dir() and not d.name.startswith(".")) if DEFAULT_PROJECTS_ROOT.is_dir() else []
        print(json.dumps({"projects_root": str(DEFAULT_PROJECTS_ROOT), "available_projects": projs}, indent=2))
        return

    pdir = resolve_project(sys.argv[1])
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
        if any(part.startswith(".") for part in rel.parts) or item.name == "project.json":
            continue
        top = rel.parts[0] if len(rel.parts) > 1 else "root"
        rel_s = rel.as_posix()
        rec: dict[str, Any] = {"relative_path": rel_s, "size_bytes": item.stat().st_size, "user_note": asset_notes.get(rel_s, "")}
        if item.suffix.lower() in MEDIA_EXTS:
            try:
                rec.update(probe_media(item))
            except MediaError as exc:
                rec["probe_error"] = str(exc)
        inventory.setdefault(top, []).append(rec)

    has_audio = len(inventory.get("audio", [])) > 0
    has_teacher = len(inventory.get("teacher", [])) > 0
    has_anim = len(inventory.get("animation", [])) > 0
    has_images = len([i for i in inventory.get("images", []) if not i["relative_path"].startswith("images/generated/")]) > 0
    has_custom_sfx = len(inventory.get("sfx", [])) > 0

    is_hybrid = any([has_audio, has_teacher, has_anim, has_images, has_custom_sfx])
    mode = "USER_ASSET_HYBRID_MODE" if is_hybrid else "AUTONOMOUS_FULL_PRODUCTION_MODE"

    guidance = (
        "User-uploaded assets detected! Respect all uploaded files and user notes: "
        + ("Use uploaded audio/ as authoritative 1.0x master narration. " if has_audio else "Generate master narration via Gemini 3.8 Flash TTS (.env) or offline TTS. ")
        + ("Extract speech from teacher/ clips to sync timing ONLY, then mute clip audio (-an) in final render. " if has_teacher else "")
        + ("Incorporate uploaded animation/ clips cleanly (mute clip audio -an unless instructed otherwise). " if has_anim else "")
        + ("Use uploaded images/ at the parts specified by user notes. " if has_images else "")
        + "Fill remaining instructional/storytelling segments with expressive 2D cartoon animation and clean watermark-free whiteboard scenes."
        if is_hybrid
        else "No external media uploaded. Run Full Autonomous Production Mode following the user's creative direction: script, voiceover (.env Gemini TTS or offline TTS), 2D cartoon scenes, clean whiteboard diagrams, synced 9-category SFX, and -14 LUFS master."
    )

    print(
        json.dumps(
            {
                "project_id": pdir.name,
                "project_dir": str(pdir),
                "title": meta.get("title", pdir.name),
                "aspect_ratio": meta.get("aspect_ratio", "16:9"),
                "production_mode": mode,
                "creative_direction": direction,
                "detected_user_assets": {
                    "master_audio_count": len(inventory.get("audio", [])),
                    "teacher_clip_count": len(inventory.get("teacher", [])),
                    "external_animation_count": len(inventory.get("animation", [])),
                    "uploaded_image_count": len([i for i in inventory.get("images", []) if not i["relative_path"].startswith("images/generated/")]),
                    "custom_sfx_count": len(inventory.get("sfx", [])),
                },
                "guidance": guidance,
                "inventory": inventory,
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
