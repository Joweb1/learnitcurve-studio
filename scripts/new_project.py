#!/usr/bin/env python3
"""
Initialize a new LearnItCurve Studio project workspace in Mode A (`content_development`).

Creates standard project directories (including `sources/` for teacher-supplied files and
`revisions/` for immutable approval/content snapshots) and initializes `project_state.json`
without imposing fixed scene counts, mandatory teacher clips, or mandatory cartoon templates.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jovibe.character import DEFAULT_CHARACTERS
from jovibe.project_state import ProjectState

FOLDERS = [
    "sources",
    "revisions",
    "audio",
    "audio/sfx",
    "teacher",
    "animation",
    "characters",
    "images",
    "images/generated",
    "sfx",
    "script",
    "references",
    "output",
    "logs",
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a new LearnItCurve Studio project workspace in Mode A (Content Development).")
    parser.add_argument("project_dir", help="Target directory for the new project")
    parser.add_argument("--title", default="Untitled LearnItCurve Lesson", help="Human-readable lesson title")
    parser.add_argument("--subject", default="", help="Academic subject (e.g. Mathematics, Biology, English)")
    parser.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "1:1"], help="Target aspect ratio")
    parser.add_argument("--preset", default="landscape_1080p", help="Target final export preset (default: landscape_1080p)")
    args = parser.parse_args()

    root = Path(args.project_dir).expanduser().resolve()
    for folder in FOLDERS:
        (root / folder).mkdir(parents=True, exist_ok=True)

    # Save optional reusable character specs (only used if user enables cartoon_2d animation)
    for cid, spec in DEFAULT_CHARACTERS.items():
        (root / "characters" / f"{cid}.json").write_text(json.dumps(spec.to_dict(), indent=2), encoding="utf-8")

    # Initialize persistent Mode A conversational state
    state = ProjectState(
        project_id=root.name,
        title=args.title,
        subject=args.subject,
        mode="content_development",
    )
    state.user_decisions["aspect_ratio"] = args.aspect
    state.user_decisions["preset"] = args.preset
    state_path = state.save(root)

    direction_md = root / "script" / "direction.md"
    if not direction_md.exists():
        direction_md.write_text(
            f"# {args.title}\n\n"
            f"- Subject: {args.subject or '(specify during Mode A content development)'}\n"
            "- Current Mode: Mode A — Content Development\n"
            "- Notes: Place teacher-supplied lesson notes, PDFs, TXT, DOCX, images, audio, or video in `sources/`.\n",
            encoding="utf-8",
        )

    print(
        json.dumps(
            {
                "ok": True,
                "project_id": root.name,
                "project_dir": str(root),
                "mode": state.mode,
                "project_state": str(state_path),
                "sources_dir": str(root / "sources"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
