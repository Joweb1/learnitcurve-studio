#!/usr/bin/env python3
"""
Build & run all 5 Jovibe Video Studio Demonstration Projects (Tests A–E):
  - Test A: Character Animation (stand, blink, look around, head move, raise arm, walk, stop, react)
  - Test B: Environment Animation (character + moving Danfo bus + layered parallax Lagos street)
  - Test C: Audio Synchronisation (ambience + footsteps + vehicle approaching + braking + door sound)
  - Test D: Video Editing (multi-scene: hard cut, J-cut sound-led transition, cross dissolve, score, MP4)
  - Test E: 1-Minute Hybrid Studio Showcase (Teacher clip slot + Night Study 2D cartoon + Lagos Street
            2D cartoon with bus + Clean Plain Whiteboard Cell Energy Diagram + Teacher Recap)
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jovibe.storyboard import ShotPlan, Storyboard
from jovibe.utils import probe_media, run_ffmpeg
from scripts.paint_p5brush_plate import generate_procedural_watercolor_plate
from scripts.produce_video import produce_project

EXAMPLES_DIR = ROOT / "examples"
OUT_DIR = EXAMPLES_DIR / "rendered"


async def _synth_edge_tts_segment(text: str, out_mp3: Path, voice: str = "en-NG-EzinneNeural", rate: str = "+2%") -> None:
    import edge_tts

    comm = edge_tts.Communicate(text, voice=voice, rate=rate)
    await comm.save(str(out_mp3))


def build_test_e_narration(audio_dir: Path) -> tuple[Path, list[dict]]:
    """
    Generate timed per-scene Nigerian storytelling voiceover for the 1-minute Hybrid Demo
    so every scene matches its spoken words cleanly!
    """
    audio_dir.mkdir(parents=True, exist_ok=True)
    # 5 segments matching exact 10s + 11s + 14s + 16s + 9s = 60.0s hybrid showcase
    segments = [
        (
            "scene_01_teacher_hook",
            10.0,
            "Hey! Every single morning before sunrise, you wake up, pack your bag, and step out for the day. "
            "But have you ever paused to ask what truly powers every step you take?",
            [
                {"start": 0.4, "end": 3.5, "text": "Every morning before sunrise, you wake up and prepare."},
                {"start": 3.7, "end": 7.0, "text": "You pack your bag and step out to face the day."},
                {"start": 7.2, "end": 9.7, "text": "What truly powers every single step you take?"},
            ],
        ),
        (
            "scene_02_night_study",
            11.0,
            "Meet Tunde. Long after midnight, under a warm study lamp, he is still revising his notes for WAEC. "
            "Even when his eyes feel heavy, his determination keeps him going.",
            [
                {"start": 0.4, "end": 3.8, "text": "Meet Tunde — studying past midnight under a warm lamp."},
                {"start": 4.2, "end": 7.4, "text": "Revising his notes carefully for his upcoming exams."},
                {"start": 7.8, "end": 10.6, "text": "Even when tired, determination keeps him moving forward."},
            ],
        ),
        (
            "scene_03_lagos_bus",
            14.0,
            "By morning, Lagos is already awake. Tunde walks briskly to the bus stop, waves down the yellow Danfo, "
            "and hops aboard. Inside his body, trillions of living cells are working nonstop to power that stride.",
            [
                {"start": 0.5, "end": 4.0, "text": "By morning, Lagos is alive — Tunde walks to the bus stop."},
                {"start": 4.3, "end": 8.4, "text": "The yellow Danfo brakes sharply and slides its door open."},
                {"start": 8.8, "end": 13.5, "text": "Trillions of living cells work nonstop to fuel every stride."},
            ],
        ),
        (
            "scene_04_whiteboard_cell",
            16.0,
            "Let's zoom straight onto our whiteboard. Inside every animal cell sits the nucleus directing operations, "
            "while tiny mitochondria act like power generators — converting glucose and oxygen into A T P energy!",
            [
                {"start": 0.4, "end": 3.6, "text": "Let's zoom onto the whiteboard to see inside a cell."},
                {"start": 4.0, "end": 8.6, "text": "The nucleus directs operations while mitochondria generate power."},
                {"start": 9.2, "end": 15.2, "text": "Glucose + Oxygen → Carbon Dioxide + Water + ATP Energy!"},
            ],
        ),
        (
            "scene_05_teacher_recap",
            9.0,
            "From late-night study to catching the morning bus, biology is happening inside you every second. "
            "Welcome to Jovibe Video Studio — let's build your next lesson!",
            [
                {"start": 0.4, "end": 4.4, "text": "From late-night study to catching the bus, biology powers you."},
                {"start": 4.8, "end": 8.6, "text": "Welcome to Jovibe Video Studio — let's create!"},
            ],
        ),
    ]

    # Synthesize each scene clip and pad/fit cleanly onto the 60s master timeline
    from jovibe.audio import AudioMixer

    master_wav = audio_dir / "test_e_master_voice.wav"
    total_dur = sum(s[1] for s in segments)
    # Note: cross_dissolve (0.5s) and zoom_transition (0.35s) overlap slightly; calculate exact start offsets!
    # Scene transitions:
    #   s1 (0..10) -> j_cut -> s2 (10..21) -> cut_on_action -> s3 (21..35) -> zoom_transition(0.35) -> s4 (34.65..50.65) -> cross_dissolve(0.5) -> s5 (50.15..59.15)
    starts = [0.0, 10.0, 21.0, 34.65, 50.15]
    mixer = AudioMixer(duration_sec=59.2)

    caption_map = []
    for (sid, dur, text, caps), st_t in zip(segments, starts):
        mp3_p = audio_dir / f"{sid}.mp3"
        if not mp3_p.is_file():
            asyncio.run(_synth_edge_tts_segment(text, mp3_p))
        info = probe_media(mp3_p)
        clip_d = float(info.get("duration_sec") or dur)
        # Fit softly if slightly over slot duration (never > 1.12x)
        if clip_d > dur - 0.5:
            sped = audio_dir / f"{sid}_fit.wav"
            spd = min(1.14, clip_d / max(1.0, dur - 0.6))
            run_ffmpeg(["-i", str(mp3_p), "-af", f"atempo={spd:.4f}", "-ar", "44100", "-ac", "1", str(sped)], desc=f"fit_{sid}")
            use_audio = sped
        else:
            use_audio = mp3_p
        mixer.add_clip("dialogue", str(use_audio), start_sec=st_t + 0.25, gain_db=0.0, fade_in_sec=0.02, fade_out_sec=0.05)
        caption_map.append(caps)

    mixer.render_master(master_wav, apply_loudnorm=False)
    return master_wav, caption_map


def create_all_specs() -> dict[str, Path]:
    EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    specs: dict[str, Path] = {}

    # Watercolor plate for whiteboard scenes
    wb_plate = ROOT / "assets" / "brushes" / "cell_watercolor_wash.png"
    generate_procedural_watercolor_plate(wb_plate, width=1920, height=1080, colors=["#BAE6FD", "#DDD6FE", "#FED7AA"], seed=42)

    # -------------------------------------------------------------------------
    # TEST A: Character Animation (stand, blink, look around, head move, raise arm, walk, stop, react)
    # -------------------------------------------------------------------------
    test_a = {
        "project_id": "test_a_character_animation",
        "title": "Test A — Character Articulation & Acting",
        "preset": "preview_landscape",
        "approved": True,
        "background_music": False,
        "scenes": [
            {
                "scene_id": "char_acting_showcase",
                "scene_mode": "cartoon_2d",
                "duration": 10.0,
                "environment": "campus_walkway",
                "palette": "warm_earthy",
                "ambient_bed": "ambient_morning_birds",
                "ambient_gain_db": -16.0,
                "transition_in": "fade_from_black",
                "transition_out": "fade_to_black",
                "camera": {"shot_size": "medium", "zoom_start": 1.04, "zoom_end": 1.12, "focus_x_start": 0.42, "focus_x_end": 0.56, "focus_y_start": 0.54, "focus_y_end": 0.52},
                "characters": [
                    {
                        "char_id": "tunde_student",
                        "x": 0.30,
                        "ground_y": 0.77,
                        "scale": 1.18,
                        "facing": 1,
                        "actions": [
                            {"type": "stand", "start": 0.0, "end": 1.0, "emotion": "neutral"},
                            {"type": "blink", "start": 0.6, "end": 0.75},
                            {"type": "look_around", "start": 1.0, "end": 2.4, "emotion": "focused"},
                            {"type": "head_move", "start": 2.4, "end": 3.5, "tilt": 11.0, "yaw": 0.55, "emotion": "neutral"},
                            {"type": "raise_arm", "start": 3.5, "end": 4.9, "arm_deg": 124, "elbow_deg": 24, "emotion": "happy"},
                            {"type": "walk", "start": 5.0, "end": 7.9, "dx": 420, "step_hz": 1.9, "emotion": "determined"},
                            {"type": "react", "start": 8.1, "end": 9.8, "emotion": "proud"},
                        ],
                    }
                ],
                "captions": [
                    {"start": 0.2, "end": 2.4, "text": "Stand, blink & look around"},
                    {"start": 2.5, "end": 4.9, "text": "Head tilt & arm raise with anticipation"},
                    {"start": 5.0, "end": 7.9, "text": "Grounded walk cycle & secondary backpack motion"},
                    {"start": 8.0, "end": 9.8, "text": "Stop & emotional reaction (proud)"},
                ],
            }
        ],
    }
    p_a = EXAMPLES_DIR / "test_a_character.json"
    p_a.write_text(json.dumps(test_a, indent=2), encoding="utf-8")
    specs["test_a"] = p_a

    # -------------------------------------------------------------------------
    # TEST B: Environment Animation (character + moving vehicle + layered parallax background)
    # -------------------------------------------------------------------------
    test_b = {
        "project_id": "test_b_environment_animation",
        "title": "Test B — Layered Lagos Street & Moving Vehicle",
        "preset": "preview_landscape",
        "approved": True,
        "background_music": False,
        "scenes": [
            {
                "scene_id": "env_lagos_bus_stop",
                "scene_mode": "cartoon_2d",
                "duration": 8.0,
                "environment": "lagos_morning_street",
                "palette": "lagos_morning",
                "ambient_bed": "ambient_lagos_traffic",
                "ambient_gain_db": -15.0,
                "transition_in": "fade_from_black",
                "transition_out": "fade_to_black",
                "camera": {"shot_size": "wide", "zoom_start": 1.0, "zoom_end": 1.09, "focus_x_start": 0.45, "focus_x_end": 0.54},
                "vehicles": [
                    {
                        "id": "danfo_01",
                        "kind": "danfo_bus",
                        "start_x": -0.22,
                        "stop_x": 0.62,
                        "exit_x": 1.35,
                        "ground_y": 0.86,
                        "enter_start": 0.6,
                        "brake_start": 3.4,
                        "stop_time": 4.5,
                        "door_open_time": 5.0,
                        "depart_time": 99.0,
                    }
                ],
                "characters": [
                    {
                        "char_id": "amara_student",
                        "x": 0.28,
                        "ground_y": 0.74,
                        "scale": 1.05,
                        "facing": 1,
                        "actions": [
                            {"type": "stand", "start": 0.0, "end": 1.5, "emotion": "focused"},
                            {"type": "wave", "start": 1.8, "end": 3.8, "arm_deg": 118, "elbow_deg": 34, "emotion": "determined"},
                            {"type": "walk", "start": 4.7, "end": 6.8, "dx": 320, "emotion": "happy"},
                        ],
                    }
                ],
            }
        ],
    }
    p_b = EXAMPLES_DIR / "test_b_environment.json"
    p_b.write_text(json.dumps(test_b, indent=2), encoding="utf-8")
    specs["test_b"] = p_b

    # -------------------------------------------------------------------------
    # TEST C: Audio Synchronisation (ambience + footsteps + vehicle approach + brake + door)
    # -------------------------------------------------------------------------
    test_c = {
        "project_id": "test_c_audio_sync",
        "title": "Test C — Event-Locked Audio Synchronization",
        "preset": "preview_landscape",
        "approved": True,
        "background_music": False,
        "scenes": [
            {
                "scene_id": "audio_sync_bus_arrival",
                "scene_mode": "cartoon_2d",
                "duration": 8.5,
                "environment": "lagos_morning_street",
                "palette": "lagos_morning",
                "ambient_bed": "ambient_lagos_traffic",
                "ambient_gain_db": -16.0,
                "transition_in": "fade_from_black",
                "transition_out": "fade_to_black",
                "camera": {"shot_size": "wide", "zoom_start": 1.0, "zoom_end": 1.06},
                "vehicles": [
                    {
                        "id": "danfo_sync",
                        "kind": "danfo_bus",
                        "start_x": -0.25,
                        "stop_x": 0.64,
                        "ground_y": 0.86,
                        "enter_start": 1.5,
                        "brake_start": 4.2,
                        "stop_time": 5.2,
                        "door_open_time": 5.8,
                        "depart_time": 99.0,
                    }
                ],
                "characters": [
                    {
                        "char_id": "tunde_student",
                        "x": 0.14,
                        "ground_y": 0.74,
                        "scale": 1.05,
                        "facing": 1,
                        "actions": [
                            {"type": "walk", "start": 0.4, "end": 2.9, "dx": 340, "step_hz": 1.9, "emotion": "determined"},
                            {"type": "wave", "start": 3.1, "end": 4.8, "arm_deg": 122, "emotion": "focused"},
                            {"type": "react", "start": 5.8, "end": 7.8, "emotion": "happy"},
                        ],
                    }
                ],
                "captions": [
                    {"start": 0.4, "end": 2.9, "text": "[SFX] Traffic ambience + synced footsteps"},
                    {"start": 3.0, "end": 5.3, "text": "[SFX] Danfo engine approaching & brake screech"},
                    {"start": 5.7, "end": 8.1, "text": "[SFX] Sliding bus door opens cleanly on frame"},
                ],
            }
        ],
    }
    p_c = EXAMPLES_DIR / "test_c_audio_sync.json"
    p_c.write_text(json.dumps(test_c, indent=2), encoding="utf-8")
    specs["test_c"] = p_c

    # -------------------------------------------------------------------------
    # TEST D: Video Editing (multi-scene: hard cut, J-cut sound-led transition, cross dissolve, score)
    # -------------------------------------------------------------------------
    test_d = {
        "project_id": "test_d_video_editing",
        "title": "Test D — Multi-Scene Editing & Transitions",
        "preset": "preview_landscape",
        "approved": True,
        "background_music": True,
        "music_gain_db": -16.0,
        "scenes": [
            {
                "scene_id": "edit_01_night_study",
                "scene_mode": "cartoon_2d",
                "duration": 4.5,
                "environment": "night_study_room",
                "palette": "night_study",
                "ambient_bed": "ambient_room_tone",
                "ambient_gain_db": -19.0,
                "transition_in": "fade_from_black",
                "transition_out": "j_cut",
                "camera": {"shot_size": "medium", "zoom_start": 1.0, "zoom_end": 1.08, "focus_x_start": 0.5, "focus_x_end": 0.5},
                "characters": [
                    {
                        "char_id": "tunde_student",
                        "x": 0.48,
                        "ground_y": 0.69,
                        "scale": 1.48,
                        "facing": 1,
                        "actions": [{"type": "sit_study", "start": 0.0, "end": 4.5, "emotion": "focused"}],
                    }
                ],
                "captions": [{"start": 0.3, "end": 4.2, "text": "Scene 1 -> J-Cut (morning street sound leads in)"}],
            },
            {
                "scene_id": "edit_02_morning_street",
                "scene_mode": "cartoon_2d",
                "duration": 4.5,
                "environment": "lagos_morning_street",
                "palette": "lagos_morning",
                "ambient_bed": "ambient_lagos_traffic",
                "ambient_gain_db": -15.5,
                "transition_in": "j_cut",
                "audio_lead_sec": 1.0,
                "transition_out": "hard_cut",
                "camera": {"shot_size": "wide", "zoom_start": 1.02, "zoom_end": 1.09},
                "characters": [
                    {
                        "char_id": "tunde_student",
                        "x": 0.25,
                        "ground_y": 0.74,
                        "scale": 1.05,
                        "facing": 1,
                        "actions": [{"type": "walk", "start": 0.2, "end": 4.2, "dx": 420, "emotion": "determined"}],
                    }
                ],
                "captions": [{"start": 0.3, "end": 4.2, "text": "Scene 2 -> Hard Cut to clean whiteboard"}],
            },
            {
                "scene_id": "edit_03_whiteboard_math",
                "scene_mode": "whiteboard",
                "duration": 4.5,
                "ambient_bed": "ambient_room_tone",
                "ambient_gain_db": -22.0,
                "transition_in": "hard_cut",
                "transition_out": "cross_dissolve",
                "elements": [
                    {"type": "note", "x": 960, "y": 210, "font_size": 56, "color": "blue", "text": "Change of Subject Recap", "appear_at": 0.1, "anim_duration": 0.55},
                    {"type": "highlight", "x": 620, "y": 440, "w": 680, "h": 170, "fill": "#D1FAE5", "appear_at": 1.4, "anim_duration": 0.4},
                    {"type": "math", "x": 960, "y": 525, "font_size": 76, "text": "{green:a} = frac({blue:v} - {blue:u}, {orange:t})", "appear_at": 1.0, "anim_duration": 0.8},
                ],
                "captions": [{"start": 0.3, "end": 4.2, "text": "Scene 3 -> Cross Dissolve into closing"}],
            },
            {
                "scene_id": "edit_04_closing",
                "scene_mode": "teacher",
                "duration": 3.5,
                "presenter_label": "Ms. Ada — Teacher Scene Slot",
                "transition_in": "cross_dissolve",
                "transition_in_dur": 0.55,
                "transition_out": "fade_to_black",
                "captions": [{"start": 0.3, "end": 3.1, "text": "Scene 4: Cross Dissolve + Fade to Black"}],
            },
        ],
    }
    p_d = EXAMPLES_DIR / "test_d_video_editing.json"
    p_d.write_text(json.dumps(test_d, indent=2), encoding="utf-8")
    specs["test_d"] = p_d

    # -------------------------------------------------------------------------
    # TEST E: 1-Minute 3-Mode Hybrid Studio Showcase (Teacher + 2D Cartoon + Plain Whiteboard)
    # -------------------------------------------------------------------------
    master_voice, cap_map = build_test_e_narration(EXAMPLES_DIR / "test_e_audio")

    # Save formal Storyboard + Google Flow Teacher Scene Sheet for Test E
    sb_e = Storyboard(
        project_id="test_e_hybrid_1min_demo",
        title="How Cells Power Every Lagos Morning (1-Minute Hybrid Studio Demo)",
        aspect_ratio="16:9",
        fps=24,
        approved=True,
        creative_notes="Demonstrates the 3-mode Jovibe studio workflow: Teacher scenes (~10s Google Flow slots), expressive hand-drawn 2D animated story scenes, and clean watermark-free whiteboard diagrams.",
        shots=[
            ShotPlan(
                shot_id="scene_01_teacher_hook",
                duration=10.0,
                scene_mode="teacher",
                location="Bright Educator Studio",
                time_of_day="morning",
                shot_size="medium",
                character_action="warmly greets learners, waves, and frames the driving question",
                facial_expression="happy",
                emotional_intention="immediate personal warmth and curiosity",
                transition_in="fade_from_black",
                transition_out="j_cut",
                dialogue_excerpt="Every single morning before sunrise, you wake up, pack your bag, and step out for the day. What truly powers every step you take?",
                teacher_flow_prompt="Warm charismatic Nigerian female biology teacher in bright modern studio, medium eye-level shot, natural hand gestures, 10 seconds.",
            ),
            ShotPlan(
                shot_id="scene_02_night_study",
                duration=11.0,
                scene_mode="cartoon_2d",
                location="Tunde's Night Study Room",
                time_of_day="night",
                shot_size="medium",
                character_action="Tunde sits at wooden desk writing in notebook under flickering lamp, sighs gently, smiles with quiet determination",
                facial_expression="focused",
                emotional_intention="relatable student perseverance",
                background_movement="twinkling stars through moonlit window, soft flickering lamp glow",
                props=["notebook", "pencil", "desk_lamp", "bookshelf"],
                lighting="warm radial amber lamp light against deep blue night window",
                transition_in="j_cut",
                transition_out="cut_on_action",
            ),
            ShotPlan(
                shot_id="scene_03_lagos_bus",
                duration=14.0,
                scene_mode="cartoon_2d",
                location="Lagos Morning Bus Stop",
                time_of_day="morning",
                shot_size="wide",
                character_action="Tunde walks to bus stop with grounded footsteps and bouncing backpack, waves down yellow Danfo bus which brakes and opens sliding door",
                facial_expression="determined",
                emotional_intention="vibrant everyday energy and momentum",
                background_movement="drifting clouds, gliding birds, swaying trees, approaching yellow Danfo bus",
                props=["backpack", "bus_stop_sign", "danfo_bus"],
                lighting="golden sunrise glow",
                transition_in="cut_on_action",
                transition_out="zoom_transition",
            ),
            ShotPlan(
                shot_id="scene_04_whiteboard_cell",
                duration=16.0,
                scene_mode="whiteboard",
                location="Plain Warm-White Whiteboard",
                time_of_day="neutral",
                shot_size="static",
                character_action="live marker draws animal cell, purple nucleus, orange mitochondria, and handwritten ATP respiration equation",
                facial_expression="neutral",
                emotional_intention="effortless visual clarity without clutter or watermarks",
                background_movement="100% pixel-stationary holds after write-on",
                props=["marker_cursor", "watercolor_wash"],
                lighting="even clean warm paper illumination",
                transition_in="zoom_transition",
                transition_out="cross_dissolve",
            ),
            ShotPlan(
                shot_id="scene_05_teacher_recap",
                duration=9.0,
                scene_mode="teacher",
                location="Bright Educator Studio",
                time_of_day="morning",
                shot_size="medium",
                character_action="Ms. Ada wraps up warmly with encouraging gesture and uplifting stinger",
                facial_expression="proud",
                emotional_intention="inspiring confidence and momentum",
                transition_in="cross_dissolve",
                transition_out="fade_to_black",
                dialogue_excerpt="From late-night study to catching the morning bus, biology is happening inside you every second. Welcome to Jovibe Video Studio!",
                teacher_flow_prompt="Warm Nigerian female educator smiling proudly in studio, encouraging gesture toward camera, warm key light, 9 seconds.",
            ),
        ],
    )
    sb_e.save(EXAMPLES_DIR / "test_e_storyboard.json")
    (EXAMPLES_DIR / "test_e_storyboard.md").write_text(sb_e.to_markdown(), encoding="utf-8")

    test_e = {
        "project_id": "test_e_hybrid_1min_demo",
        "title": "How Cells Power Every Lagos Morning — 1-Min Hybrid Studio Showcase",
        "preset": "landscape_1080p",
        "approved": True,
        "master_audio": str(master_voice),
        "background_music": True,
        "music_gain_db": -16.0,
        "global_audio_cues": [
            {"time_sec": 57.6, "sound_id": "musical_warm_stinger", "gain_db": -10.5, "track": "sfx"}
        ],
        "scenes": [
            {
                "scene_id": "scene_01_teacher_hook",
                "scene_mode": "teacher",
                "duration": 10.0,
                "presenter_label": "Ms. Ada · Teacher Scene Slot (Google Flow Ready)",
                "ambient_bed": "ambient_room_tone",
                "ambient_gain_db": -22.0,
                "transition_in": "fade_from_black",
                "transition_out": "j_cut",
                "captions": cap_map[0],
            },
            {
                "scene_id": "scene_02_night_study",
                "scene_mode": "cartoon_2d",
                "duration": 11.0,
                "environment": "night_study_room",
                "palette": "night_study",
                "ambient_bed": "ambient_room_tone",
                "ambient_gain_db": -20.0,
                "transition_in": "j_cut",
                "audio_lead_sec": 0.7,
                "transition_out": "cut_on_action",
                "camera": {"shot_size": "medium", "zoom_start": 1.00, "zoom_end": 1.12, "focus_x_start": 0.50, "focus_x_end": 0.49, "focus_y_start": 0.52, "focus_y_end": 0.48},
                "audio_cues": [
                    {"time_sec": 2.2, "sound_id": "foley_page_turn", "gain_db": -11.0},
                    {"time_sec": 6.4, "sound_id": "human_soft_sigh", "gain_db": -11.5},
                    {"time_sec": 8.6, "sound_id": "foley_page_turn", "gain_db": -12.0},
                ],
                "characters": [
                    {
                        "char_id": "tunde_student",
                        "x": 0.48,
                        "ground_y": 0.69,
                        "scale": 1.48,
                        "facing": 1,
                        "actions": [
                            {"type": "sit_study", "start": 0.0, "end": 6.0, "holding_pencil": True, "emotion": "focused"},
                            {"type": "sit_study", "start": 6.0, "end": 8.2, "holding_pencil": True, "emotion": "tired"},
                            {"type": "sit_study", "start": 8.2, "end": 11.0, "holding_pencil": True, "emotion": "determined"},
                        ],
                    }
                ],
                "captions": cap_map[1],
            },
            {
                "scene_id": "scene_03_lagos_bus",
                "scene_mode": "cartoon_2d",
                "duration": 14.0,
                "environment": "lagos_morning_street",
                "palette": "lagos_morning",
                "ambient_bed": "ambient_lagos_traffic",
                "ambient_gain_db": -17.5,
                "transition_in": "cut_on_action",
                "transition_out": "zoom_transition",
                "camera": {"shot_size": "wide", "zoom_start": 1.0, "zoom_end": 1.10, "focus_x_start": 0.44, "focus_x_end": 0.54},
                "audio_cues": [
                    {"time_sec": 0.5, "sound_id": "ambient_morning_birds", "duration_sec": 4.5, "gain_db": -18.0, "track": "ambient"},
                    {"time_sec": 5.2, "sound_id": "vehicle_horn_short", "gain_db": -13.0},
                ],
                "vehicles": [
                    {
                        "id": "danfo_morning",
                        "kind": "danfo_bus",
                        "start_x": -0.25,
                        "stop_x": 0.64,
                        "exit_x": 1.35,
                        "ground_y": 0.87,
                        "enter_start": 3.2,
                        "brake_start": 6.5,
                        "stop_time": 7.6,
                        "door_open_time": 8.2,
                        "depart_time": 99.0,
                    }
                ],
                "characters": [
                    {
                        "char_id": "tunde_student",
                        "x": 0.14,
                        "ground_y": 0.74,
                        "scale": 1.05,
                        "facing": 1,
                        "actions": [
                            {"type": "walk", "start": 0.4, "end": 4.2, "dx": 340, "step_hz": 1.9, "emotion": "determined"},
                            {"type": "wave", "start": 4.4, "end": 7.2, "arm_deg": 120, "elbow_deg": 36, "emotion": "focused"},
                            {"type": "react", "start": 8.2, "end": 9.8, "emotion": "happy"},
                            {"type": "walk", "start": 9.9, "end": 13.0, "dx": 360, "step_hz": 2.0, "emotion": "proud"},
                        ],
                    }
                ],
                "captions": cap_map[2],
            },
            {
                "scene_id": "scene_04_whiteboard_cell",
                "scene_mode": "whiteboard",
                "duration": 16.0,
                "p5_plate": str(wb_plate),
                "ambient_bed": "ambient_room_tone",
                "ambient_gain_db": -23.0,
                "transition_in": "zoom_transition",
                "transition_in_dur": 0.35,
                "transition_out": "cross_dissolve",
                "elements": [
                    {"type": "note", "x": 960, "y": 110, "font_size": 60, "color": "ink", "text": "Inside Every Living Cell", "appear_at": 0.2, "anim_duration": 0.7},
                    {"type": "diagram_cell", "cx": 610, "cy": 465, "rx": 310, "ry": 210, "appear_at": 1.2, "anim_duration": 3.2},
                    {"type": "arrow", "x1": 940, "y1": 370, "x2": 665, "y2": 430, "color": "purple", "width": 4.5, "appear_at": 4.4, "anim_duration": 0.55},
                    {"type": "note", "x": 960, "y": 365, "align": "left", "font_size": 44, "color": "purple", "text": "Nucleus: Control Centre", "appear_at": 4.6, "anim_duration": 0.75},
                    {"type": "arrow", "x1": 940, "y1": 525, "x2": 790, "y2": 535, "color": "orange", "width": 4.5, "appear_at": 6.2, "anim_duration": 0.55},
                    {"type": "note", "x": 960, "y": 520, "align": "left", "font_size": 44, "color": "orange", "text": "Mitochondria: Powerhouse", "appear_at": 6.4, "anim_duration": 0.8},
                    {"type": "highlight", "x": 270, "y": 715, "w": 1380, "h": 122, "radius": 22, "fill": "#D1FAE5", "appear_at": 9.3, "anim_duration": 0.55},
                    {"type": "math", "x": 960, "y": 776, "font_size": 56, "text": "{blue:Glucose} + {blue:O_2}  →  CO_2 + H_2O + {green:ATP Energy}", "appear_at": 9.1, "anim_duration": 1.4},
                ],
                "captions": cap_map[3],
            },
            {
                "scene_id": "scene_05_teacher_recap",
                "scene_mode": "teacher",
                "duration": 9.0,
                "presenter_label": "Ms. Ada · Teacher Recap Slot (Google Flow Ready)",
                "ambient_bed": "ambient_room_tone",
                "ambient_gain_db": -22.0,
                "transition_in": "cross_dissolve",
                "transition_in_dur": 0.5,
                "transition_out": "fade_to_black",
                "captions": cap_map[4],
            },
        ],
    }
    p_e = EXAMPLES_DIR / "test_e_hybrid_1min.json"
    p_e.write_text(json.dumps(test_e, indent=2), encoding="utf-8")
    specs["test_e"] = p_e
    return specs


def main() -> None:
    specs = create_all_specs()
    results = {}
    # Render Tests A–D at fast preview_landscape (and 720p lowram for crisp QA)
    for key in ("test_a", "test_b", "test_c", "test_d"):
        out_mp4 = OUT_DIR / f"{key}.mp4"
        print(f"=== RENDERING {key.upper()} -> {out_mp4.name} ===", flush=True)
        results[key] = produce_project(specs[key], out_mp4, preset_name="landscape_720p_lowram", fps_override=24)

    # Render Test E (the 1-minute Hybrid Showcase) in crisp Full HD 1080p!
    # First render preview to honor preview-first workflow, then Full HD 1080p!
    prev_e = OUT_DIR / "test_e_hybrid_1min_preview.mp4"
    print("=== RENDERING TEST E PREVIEW ===", flush=True)
    results["test_e_preview"] = produce_project(specs["test_e"], prev_e, preset_name="preview_landscape")

    final_e = OUT_DIR / "test_e_hybrid_1min_1080p.mp4"
    print("=== RENDERING TEST E FINAL 1080P ===", flush=True)
    results["test_e_1080p"] = produce_project(specs["test_e"], final_e, preset_name="landscape_1080p", fps_override=24)

    summary_p = OUT_DIR / "demo_suite_results.json"
    summary_p.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"=== ALL DEMOS COMPLETE -> {summary_p} ===")
    for k, v in results.items():
        print(f"  {k}: ok={v['ok']}, dur={v['duration_sec']}s, mp4={v['output_mp4']}")


if __name__ == "__main__":
    main()
