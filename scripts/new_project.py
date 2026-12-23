#!/usr/bin/env python3
"""Initialize a new Jovibe Video Studio project workspace with standard folders and starter templates."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jovibe.character import DEFAULT_CHARACTERS
from jovibe.storyboard import ShotPlan, Storyboard

FOLDERS = ["audio", "audio/sfx", "teacher", "animation", "characters", "images", "images/generated", "script", "references", "output", "logs"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a new Jovibe Video Studio project directory.")
    parser.add_argument("project_dir", help="Target directory for the new project")
    parser.add_argument("--title", default="Untitled Jovibe Video", help="Human-readable video title")
    parser.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "1:1"], help="Target aspect ratio")
    parser.add_argument("--fps", type=int, default=24, choices=[15, 24, 30], help="Target frames per second")
    args = parser.parse_args()

    root = Path(args.project_dir).expanduser().resolve()
    for f in FOLDERS:
        (root / f).mkdir(parents=True, exist_ok=True)

    # Save default reusable character model sheets
    for cid, spec in DEFAULT_CHARACTERS.items():
        (root / "characters" / f"{cid}.json").write_text(json.dumps(spec.to_dict(), indent=2), encoding="utf-8")

    # Save starter 3-mode hybrid storyboard
    sb = Storyboard(
        project_id=root.name,
        title=args.title,
        aspect_ratio=args.aspect,
        fps=args.fps,
        approved=False,
        creative_notes="Hybrid 3-mode studio project combining Teacher clip, 2D Hand-Drawn Animation, and Clean Whiteboard.",
        shots=[
            ShotPlan(
                shot_id="shot_01_teacher_hook",
                duration=10.0,
                scene_mode="teacher",
                location="Bright Educator Studio",
                time_of_day="day",
                shot_size="medium",
                character_action="warmly greets learners and frames the core question",
                facial_expression="happy",
                emotional_intention="build immediate warmth and curiosity",
                transition_in="fade_from_black",
                transition_out="j_cut",
                dialogue_excerpt="Welcome! Today let's see how real life connects directly to what we learn in class.",
            ),
            ShotPlan(
                shot_id="shot_02_story_world",
                duration=12.0,
                scene_mode="cartoon_2d",
                location="Lagos Morning Bus Stop",
                time_of_day="morning",
                shot_size="wide",
                character_action="student walks toward bus stop, reacts as yellow Danfo bus brakes and opens door",
                facial_expression="determined",
                emotional_intention="show everyday resilience and visual energy",
                transition_in="j_cut",
                transition_out="whip_pan",
            ),
            ShotPlan(
                shot_id="shot_03_whiteboard_concept",
                duration=12.0,
                scene_mode="whiteboard",
                location="Clean Plain Whiteboard",
                time_of_day="neutral",
                shot_size="static",
                character_action="progressive diagram & handwritten formula breakdown",
                facial_expression="neutral",
                emotional_intention="deliver crystal-clear conceptual mastery without clutter",
                transition_in="whip_pan",
                transition_out="fade_to_black",
            ),
        ],
    )
    sb.save(root / "script" / "storyboard.json")
    (root / "script" / "storyboard.md").write_text(sb.to_markdown(), encoding="utf-8")

    print(json.dumps({"ok": True, "project_dir": str(root), "storyboard": str(root / "script" / "storyboard.json")}, indent=2))


if __name__ == "__main__":
    main()
