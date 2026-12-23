"""
Automated Unit & Integration Test Suite for Jovibe Video Studio.

Covers:
  - Environment, disk space, presets, palettes, and clear error handling (§16)
  - 12 Animation principles & keyframe interpolation
  - Character rig consistency, walk/footstep event extraction, forced blinks
  - Storyboard schema validation, approval gate, and Google Flow teacher sheet
  - Teacher-clip transcript fuzzy alignment & speed clamping
  - Whiteboard rich math parser & watermark-free rendering
  - All 13 transitions catalog & pairwise xfade assembly
  - Multi-track timeline validation & overlap support
  - 9-category CC0 SFX library, lossless pause splicing, O(N) ducking & -14 LUFS mastering
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jovibe.animation import (
    AnimationTrack,
    anticipation_pulse,
    arc_position,
    natural_blink_factor,
    secondary_lag_sample,
    squash_and_stretch,
)
from jovibe.audio import AudioMixer, build_paused_master_audio, fast_rms_envelope
from jovibe.camera import CameraEngine, CameraMove
from jovibe.character import DEFAULT_CHARACTERS, CharacterRig, CharacterSpec
from jovibe.editor import MultiTrackTimeline, TimelineClip
from jovibe.qa import verify_video_export
from jovibe.render import SceneRenderEngine
from jovibe.sfx_synth import build_sfx_library, generate_warm_music_bed
from jovibe.storyboard import ShotPlan, Storyboard
from jovibe.teacher import match_clip_transcript_to_master
from jovibe.transitions import TRANSITION_CATALOG, get_transition_info
from jovibe.utils import ConfigValidationError, MediaError, check_environment, get_export_preset, get_palette, probe_media
from jovibe.whiteboard import WhiteboardSceneRenderer, parse_rich_math


class TestCoreEnvironmentAndConfig(unittest.TestCase):
    def test_environment_and_presets(self) -> None:
        env = check_environment(require_ffmpeg=True, min_disk_mb=50)
        self.assertTrue(env["ok"])
        self.assertGreaterEqual(len(env["bundled_fonts"]), 4)

        prev = get_export_preset("preview_landscape")
        self.assertTrue(prev["is_preview"])
        self.assertEqual((prev["width"], prev["height"]), (640, 360))

        hd = get_export_preset("landscape_1080p")
        self.assertFalse(hd["is_preview"])
        self.assertEqual((hd["width"], hd["height"]), (1920, 1080))

        vert = get_export_preset("vertical_social")
        self.assertEqual((vert["width"], vert["height"]), (1080, 1920))

        sq = get_export_preset("square_social")
        self.assertEqual((sq["width"], sq["height"]), (1080, 1080))

    def test_invalid_config_errors(self) -> None:
        with self.assertRaises(ConfigValidationError):
            get_export_preset("nonexistent_preset_xyz")
        with self.assertRaises(ConfigValidationError):
            get_palette("nonexistent_palette_xyz")
        with self.assertRaises(MediaError):
            probe_media("/tmp/does_not_exist_jovibe_media_12345.mp4")


class TestAnimationPrinciples(unittest.TestCase):
    def test_keyframes_and_secondary_lag(self) -> None:
        tr = AnimationTrack().add(0.0, 0.0).add(1.0, 100.0, "ease_in_out")
        self.assertAlmostEqual(tr.sample(0.0), 0.0, places=3)
        self.assertAlmostEqual(tr.sample(0.5), 50.0, places=2)
        self.assertAlmostEqual(tr.sample(1.0), 100.0, places=3)
        lagged = secondary_lag_sample(tr, 0.5, lag_sec=0.1)
        self.assertLess(lagged, tr.sample(0.5))

    def test_squash_stretch_arc_anticipation_blink(self) -> None:
        sx, sy = squash_and_stretch(1.25)
        self.assertAlmostEqual(sx * sx * sy, 1.0, places=4)
        ax, ay = arc_position((0, 0), (100, 0), 0.5, arc_height=-40.0)
        self.assertAlmostEqual(ax, 50.0, places=1)
        self.assertLess(ay, -10.0)
        self.assertLess(anticipation_pulse(0.92, 1.0, lead_sec=0.16), 0.0)
        self.assertLess(natural_blink_factor(2.0, forced_blinks=[2.0]), 0.1)


class TestCharacterAndWhiteboard(unittest.TestCase):
    def test_character_rig_walk_and_footsteps(self) -> None:
        spec = DEFAULT_CHARACTERS["tunde_student"]
        rig = CharacterRig(spec)
        actions = [
            {"type": "walk", "start": 0.5, "end": 3.5, "dx": 220, "emotion": "determined"},
            {"type": "react", "start": 3.8, "end": 4.8, "emotion": "happy"},
        ]
        events = rig.extract_footstep_events(actions, "tunde")
        self.assertGreaterEqual(len(events), 6)

        p0 = rig.evaluate_pose(0.6, 200.0, 600.0, actions)
        p1 = rig.evaluate_pose(2.0, 200.0, 600.0, actions)
        self.assertGreater(p1.x, p0.x)
        # Verify forced blink occurs right before emotion transition at t=3.8
        p_blk = rig.evaluate_pose(3.75, 200.0, 600.0, actions)
        self.assertLess(p_blk.eye_open, 0.25)

        img = Image.new("RGBA", (640, 360), (245, 240, 230, 255))
        joints = rig.draw(img, p1, boil_step=0)
        self.assertIn("head", joints)
        self.assertIn("near_hand", joints)

    def test_whiteboard_math_parser_and_render(self) -> None:
        nodes = parse_rich_math("{green:a} = frac({blue:v} - {blue:u}, {orange:t}) + x^2", is_math=True)
        kinds = [n["kind"] for n in nodes]
        self.assertIn("frac", kinds)
        self.assertIn("sup", kinds)

        wb = WhiteboardSceneRenderer(
            {
                "elements": [
                    {"type": "math", "x": 960, "y": 400, "text": "{blue:E} = mc^2", "appear_at": 0.0, "anim_duration": 0.4},
                    {"type": "diagram_cell", "cx": 960, "cy": 640, "rx": 240, "ry": 160, "appear_at": 0.2, "anim_duration": 0.8},
                ]
            }
        )
        frame = wb.render_frame(640, 360, 1.2)
        self.assertEqual(frame.size, (640, 360))
        self.assertEqual(frame.mode, "RGB")


class TestStoryboardTeacherAndTransitions(unittest.TestCase):
    def test_storyboard_validation_and_teacher_sheet(self) -> None:
        sb = Storyboard(
            project_id="unit_test",
            title="Unit Test Story",
            approved=False,
            shots=[
                ShotPlan(shot_id="s1", duration=10.0, scene_mode="teacher", dialogue_excerpt="Hello class!"),
                ShotPlan(shot_id="s2", duration=5.0, scene_mode="cartoon_2d", transition_in="j_cut"),
            ],
        )
        self.assertEqual(sb.validate(require_approved=False), [])
        self.assertGreater(len(sb.validate(require_approved=True)), 0)
        sheet = sb.teacher_scene_sheet()
        self.assertEqual(len(sheet), 1)
        self.assertIn("Google Flow", sb.to_markdown())

    def test_teacher_transcript_fuzzy_matching(self) -> None:
        master_words = [
            {"word": "Welcome", "start": 0.0, "end": 0.5},
            {"word": "back", "start": 0.5, "end": 0.8},
            {"word": "today", "start": 0.8, "end": 1.2},
            {"word": "we", "start": 1.2, "end": 1.4},
            {"word": "explore", "start": 1.4, "end": 2.0},
            {"word": "how", "start": 2.0, "end": 2.3},
            {"word": "cells", "start": 2.3, "end": 2.8},
            {"word": "power", "start": 2.8, "end": 3.3},
            {"word": "every", "start": 3.3, "end": 3.7},
            {"word": "morning", "start": 3.7, "end": 4.3},
        ]
        m = match_clip_transcript_to_master("today we explore how cells power every morning", master_words, clip_duration_sec=3.6)
        self.assertTrue(m["matched"])
        self.assertGreater(m["confidence"], 0.9)
        self.assertAlmostEqual(m["master_start_sec"], 0.8, places=2)
        self.assertTrue(0.85 <= m["recommended_speed"] <= 1.20)

    def test_all_13_transitions_and_timeline(self) -> None:
        self.assertEqual(len(TRANSITION_CATALOG), 13)
        for key in (
            "hard_cut", "match_cut", "cut_on_action", "cross_dissolve", "fade_to_black",
            "fade_from_black", "j_cut", "l_cut", "whip_pan", "wipe", "smash_cut", "zoom_transition", "iris"
        ):
            info = get_transition_info(key)
            self.assertIn("when", info)
            self.assertIn("when_not", info)

        tl = MultiTrackTimeline(project_id="tl_test")
        tl.add_clip(TimelineClip("v1", "video", "a.mp4", 0.0, 5.0))
        tl.add_clip(TimelineClip("a1", "ambient", "amb.wav", 0.0, 6.0))  # intentional L-cut overlap
        self.assertEqual(tl.validate(), [])
        self.assertAlmostEqual(tl.total_duration(), 6.0)


class TestAudioAndMiniEndToEndRender(unittest.TestCase):
    def test_sfx_library_all_9_categories_and_audio_mastering(self) -> None:
        lib_p = build_sfx_library(overwrite=False)
        data = json.loads(lib_p.read_text(encoding="utf-8"))
        self.assertEqual(len(data["categories"]), 9)
        for asset in data["assets"]:
            for req_field in ("name", "category", "description", "duration_sec", "format", "source", "licence", "attribution", "tags", "intended_use"):
                self.assertIn(req_field, asset)

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            bed = generate_warm_music_bed(3.0, td_p / "bed.wav")
            pmap = build_paused_master_audio(
                bed,
                [{"after_master_sec": 1.5, "duration_sec": 0.5, "reason": "unit pause"}],
                td_p / "paused.wav",
            )
            self.assertAlmostEqual(pmap["final_timeline_duration_sec"], 3.5, delta=0.05)

            mixer = AudioMixer(duration_sec=3.0)
            mixer.add_clip("music", str(bed), start_sec=0.0, duration_sec=3.0, gain_db=-12.0)
            mixer.add_clip("foley", "foley_footstep_soft", start_sec=0.5, gain_db=-6.0)
            mixer.add_clip("sfx", "vehicle_brake_screech", start_sec=1.2, gain_db=-8.0)
            stats = mixer.render_master(td_p / "master.wav", apply_loudnorm=True)
            self.assertFalse(stats["clipping_detected"])
            self.assertGreater(stats["duration_sec"], 2.8)

    def test_fast_rms_envelope_speed_and_shape(self) -> None:
        x = np.sin(np.linspace(0, 100, 44100, dtype=np.float32)) * 0.5
        env = fast_rms_envelope(x)
        self.assertEqual(len(env), len(x))
        self.assertGreater(float(np.mean(env)), 0.25)

    def test_mini_scene_render_and_qa_verify(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            eng = SceneRenderEngine(preset_name="preview_landscape", fps_override=12)
            out_v = td_p / "mini.mp4"
            res = eng.render_scene(
                {
                    "scene_id": "mini",
                    "scene_mode": "cartoon_2d",
                    "duration": 1.5,
                    "environment": "lagos_morning_street",
                    "characters": [{"char_id": "tunde_student", "x": 0.4, "ground_y": 0.75, "actions": [{"type": "wave", "start": 0.2, "end": 1.2}]}],
                },
                out_v,
            )
            self.assertEqual(res["frames"], 18)
            qa = verify_video_export(out_v, expected_width=640, expected_height=360, expected_fps=12, require_audio=False)
            self.assertTrue(qa["ok"], f"Mini QA issues: {qa['issues']}")


class TestWebStudioAndInspector(unittest.TestCase):
    def test_web_studio_project_storage_and_mode_detection(self) -> None:
        import subprocess
        sys.path.insert(0, str(ROOT / "studio"))
        import server as studio_srv

        with tempfile.TemporaryDirectory() as td:
            proot = Path(td)
            pdir = studio_srv.ensure_project(proot, "bio-lesson-01", title="Bio Lesson 1", direction="Make a vibrant Lagos morning biology lesson.")
            self.assertTrue((pdir / "script" / "direction.md").is_file())
            self.assertIn("Bio Lesson 1", studio_srv.render_dashboard_html(proot))
            self.assertIn("Creative Direction", studio_srv.render_project_html(proot, "bio-lesson-01"))

            # Empty asset folders -> AUTONOMOUS_FULL_PRODUCTION_MODE
            r1 = subprocess.run([sys.executable, str(ROOT / "scripts" / "inspect_project.py"), str(pdir)], capture_output=True, text=True, check=True)
            d1 = json.loads(r1.stdout)
            self.assertEqual(d1["production_mode"], "AUTONOMOUS_FULL_PRODUCTION_MODE")

            # Add user image -> USER_ASSET_HYBRID_MODE
            Image.new("RGB", (64, 64), (240, 230, 210)).save(pdir / "images" / "cell_ref.png")
            r2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "inspect_project.py"), str(pdir)], capture_output=True, text=True, check=True)
            d2 = json.loads(r2.stdout)
            self.assertEqual(d2["production_mode"], "USER_ASSET_HYBRID_MODE")
            self.assertEqual(d2["detected_user_assets"]["uploaded_image_count"], 1)

    def test_whiteboard_zero_writing_sfx_and_batch_teacher_mapping(self) -> None:
        wb = WhiteboardSceneRenderer(
            {
                "elements": [
                    {"type": "math", "x": 960, "y": 400, "text": "{blue:E} = mc^2", "appear_at": 1.0, "anim_duration": 0.6},
                    {"type": "highlight", "x": 500, "y": 350, "w": 400, "h": 90, "appear_at": 2.0, "anim_duration": 0.4},
                ]
            }
        )
        # Strict user rule: zero marker writing SFX on whiteboard by default
        self.assertEqual(wb.extract_audio_events(), [])

        sys.path.insert(0, str(ROOT / "scripts"))
        import match_teacher_clip as mtc

        master_words = [
            {"word": "welcome", "start": 0.0, "end": 0.5},
            {"word": "students", "start": 0.5, "end": 1.0},
            {"word": "now", "start": 30.0, "end": 30.4},
            {"word": "let", "start": 30.4, "end": 30.7},
            {"word": "us", "start": 30.7, "end": 31.0},
            {"word": "summarize", "start": 31.0, "end": 31.8},
        ]
        # Pass clips out of order -> batch matcher must sort chronologically!
        mapped = mtc.match_batch_teacher_clips(
            [
                {"path": "teacher/flow_b.mp4", "clip_duration_sec": 10.0, "text": "now let us summarize"},
                {"path": "teacher/flow_a.mp4", "clip_duration_sec": 10.0, "text": "welcome students"},
            ],
            master_words,
        )
        self.assertEqual(mapped[0]["teacher_clip"], "teacher/flow_a.mp4")
        self.assertEqual(mapped[1]["teacher_clip"], "teacher/flow_b.mp4")
        self.assertEqual(mapped[0]["suggested_teacher_slot"], "teacher_slot_01")

    def test_learnitcurve_content_standard_validators(self) -> None:
        from jovibe.storyboard import (
            estimate_lesson_runtime,
            map_master_to_timeline_sec,
            strip_scene_markers,
            verify_teacher_dialogue_parity,
        )

        narration = (
            "[SCENE 01 — TEACHER ON CAMERA | INTRO | 10 SECONDS]\n"
            "Welcome to LearnItCurve! Today we master quadratic equations.\n\n"
            "[SCENE 02 — WHITEBOARD ANIMATION | DEFINITION]\n"
            "Notice how every quadratic has an x squared term.\n\n"
            "[SCENE 10 — TEACHER ON CAMERA | PRACTICE | 10 SECONDS]\n"
            "Pause the video now and try solving this WAEC question yourself.\n"
        )
        clean = strip_scene_markers(narration)
        self.assertNotIn("[SCENE 01", clean)
        self.assertIn("Welcome to LearnItCurve!", clean)

        # Exact word-for-word match passes
        ok_res = verify_teacher_dialogue_parity(
            narration,
            [
                {"dialogue": "Welcome to LearnItCurve! Today we master quadratic equations."},
                {"dialogue": "Pause the video now and try solving this WAEC question yourself."},
            ],
            expected_count=2,
        )
        self.assertTrue(ok_res["ok"], ok_res["issues"])

        # Even 1 paraphrased word MUST fail!
        bad_res = verify_teacher_dialogue_parity(
            narration,
            [
                {"dialogue": "Welcome to LearnItCurve! Today we learn quadratic equations."},
                {"dialogue": "Pause the video now and try solving this WAEC question yourself."},
            ],
            expected_count=2,
        )
        self.assertFalse(bad_res["ok"])

        rt = estimate_lesson_runtime(narration, total_pause_sec=15.0)
        self.assertTrue(rt["within_10min_limit"])
        self.assertGreater(rt["estimated_total_sec"], 15.0)

        # Pause map shifting: 2 pauses (1.5s at 10s, 4.0s at 30s) -> master 35s becomes timeline 40.5s
        pmap = {"learning_pauses": [{"after_master_sec": 10.0, "duration_sec": 1.5}, {"after_master_sec": 30.0, "duration_sec": 4.0}]}
        self.assertAlmostEqual(map_master_to_timeline_sec(35.0, pmap), 40.5, places=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
