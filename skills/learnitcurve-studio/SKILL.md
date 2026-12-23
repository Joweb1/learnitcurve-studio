---
name: learnitcurve-studio
description: >-
  Learnitcurve Studio — Complete reusable AI educational video-production and content-development
  skill enforcing the LearnItCurve Content Standard (5-10 min lessons, ~40 scenes, 5 word-for-word
  Google Flow teacher clips, mandatory JAMB/WAEC/NECO past exam question, 11-item review &
  approval gate), clean watermark-free whiteboard math/diagrams with silent learning pauses (zero
  writing SFX or music), selective expressive hand-drawn 2D story animation (with story-only music
  & SFX), local Web Studio asset manager, multi-track FFmpeg editing (13 transitions), and visual QA.
---

# Learnitcurve Studio — AI Video Production & Educational Content Skill

## 1. Purpose & Activation

Activate **Learnitcurve Studio** (`learnitcurve-studio` / `jovibe-video-studio`) whenever the user asks to develop, script, plan, animate, edit, synchronize, score, or render:
- **LearnItCurve Educational Lessons** (5 min preferred, **10 min hard max**, ~40 visual scenes, **exactly 5 × 10-second Google Flow Teacher scenes** with word-for-word master-narration matching, mandatory authentic **JAMB → WAEC → NECO** past exam question, clean watermark-free whiteboard math/diagrams with silent learning pauses, supporting images, and selective 2D animation) — governed by `references/learnitcurve_content_standard.md`.
- **Expressive hand-drawn 2D animated storytelling scenes** (`cartoon_2d`) **when storytelling, real-life scenarios, or character-based illustrations genuinely deepen comprehension — or when explicitly requested by the user** (never routinely on standard math derivations).
- **Personal & hybrid media edits** combining uploaded master audio (ElevenLabs / AI Studio), Google Flow teacher clips, uploaded images, external clips, and custom SFX.

> **Plugin Root & Teacher Identity Note:** When installed as an Antigravity plugin (`plugins/learnitcurve-studio/skills/learnitcurve-studio/SKILL.md`), the studio engine (`scripts/`, `jovibe/`, `studio/`, `references/`, `config/`, `assets/`) resides at the plugin root (`../..`). Always use the **teacher's name supplied by the user for each lesson**—never hardcode or assume a teacher's name.

> **Relationship to `whiteboard-video-studio`:** Existing `whiteboard-video-studio` stays completely untouched. **Learnitcurve Studio** unifies LearnItCurve's content standard, local Web Studio asset manager, teacher-clip sync, pause mapping, plain whiteboard engine, and expressive 2D animation engine under one roof.

---

## 2. User Creative Control, Content Standard Gate & Operating Modes

The user is always the **Creative Director and Final Educational Approver**.

1. **Mandatory 6-Stage Human Review & Approval Gate (Educational Lessons):**
   - Follow `references/learnitcurve_content_standard.md` completely: present the **11-item Review Package** (title/objectives, runtime estimate, continuous narration with `[SCENE XX — ...]` markers, **5 teacher scenes** verified word-for-word via `verify_teacher_dialogue_parity()`, supporting image prompts, whiteboard step instructions, ~40-scene timeline, practice + authentic JAMB/WAEC/NECO past question & verified worked answers) and **WAIT for explicit user approval** before any video production begins! Never silently alter approved dialogue or invent missing assets.
2. **Inspect Uploaded Assets First (`scripts/inspect_project.py`):**
   - Run `python3 scripts/inspect_project.py <project_slug_or_dir>` to inspect `script/direction.md`, `references/`, `project.json`, per-file user notes, and every file uploaded via the local **Learnitcurve Studio Web UI** (`./studio/studio.sh start`, `http://127.0.0.1:8765`).
3. **Support Both Production Modes Seamlessly:**
   - **Mode A — User-Asset Guided Hybrid Production** (when the user uploads files into `audio/`, `teacher/`, `animation/`, `images/`, or `sfx/`):
     - **Master Audio (`audio/`):** Authoritative `1.0x` voice track (`scripts/ingest_audio.py` + `pause_map.json` for subtle silent learning pauses on worked steps and practice prompts). If empty, generate via `.env` Gemini 3.8 Flash TTS (`Sulafat` + `speechMetadata.style`, stripping `[SCENE ...]` markers first!) or offline fallback.
     - **Teacher Scenes (`teacher/`, ~5 × 10s Google Flow clips):** Run `python3 scripts/match_teacher_clip.py --teacher-dir teacher/ --master-transcript script/master_transcript.json --pause-map script/pause_map.json` to transcribe every clip, automatically map which scene/timestamp each video belongs to, clamp speed (`0.85x–1.20x`), clone-hold trailing pauses (`tpad`), and **mute clip audio (`-an`)** in the final video.
     - **Supporting Images (`images/`):** Use uploaded images at the exact scenes specified in the approved plan or per-file notes.
     - **Visual Selection Restraint:** Default to **Teacher + Plain Whiteboard + Supporting Images** for Mathematics and concept lessons; use **`cartoon_2d` animation ONLY** when storytelling/real-world scenarios genuinely aid understanding or when explicitly requested.
   - **Mode B — Full Autonomous Production** (when no external clips are uploaded and the user explicitly approves autonomous rendering):
     - Produce the complete video end-to-end from the approved lesson/storyboard.

---

## 3. Non-Negotiable Production Rules

1. **Always Run Environment Check First:** Run `python3 scripts/check_env.py` before rendering. Never pretend to execute commands or claim success without `ffprobe` and visual QA inspection.
2. **Storyboard, 11-Item Content Review & Preview First:** Always pass the Human Approval Gate (`approved: true`) and render a fast low-res preview (`preview_landscape` / `preview_vertical` / `preview_square`) before `1080p` export.
3. **Word-for-Word Teacher Dialogue Parity:** Run `verify_teacher_dialogue_parity()` before presenting any lesson—not a single word may differ between the 5 Google Flow teacher dialogues and the continuous master narration.
4. **Authentic Past Exam Questions (JAMB → WAEC → NECO):** Include at least ONE verifiable past question per lesson; never invent exam years or question numbers.
5. **Clean Whiteboard Mode & Subtle Learning Pauses:** Plain `#FCFBF7` board, zero watermarks/badges, established fonts (`Kalam`, `Patrick Hand`, `Short Stack` — never substitute without permission), max 2–3 expressions per board, 100% pixel-stationary holds, subtle silent learning pauses on worked steps/practice prompts, and **ZERO writing/marker SFX**.
6. **Strict Audio Focus Discipline (By Scene Mode):**
   - **`teacher` scenes:** **NO background music**, **NO ambient beds**, **NO transition SFX**—pure focused voice.
   - **`whiteboard` scenes:** **NO background music**, **NO writing/marker SFX**, **NO transition SFX**—pure focused voice + subtle silent learning pauses where students practice or absorb steps.
   - **`cartoon_2d` animated story scenes ONLY:** Background music (ducked beneath voice, fading smoothly in/out), environmental ambience, physical story foley, and transition sounds play **ONLY** here.
7. **Strict On-Demand AI Image Generation & API Key Hygiene:** NEVER auto-generate AI images. Only run `scripts/generate_image_on_demand.py --confirm-user-requested` when explicitly instructed with an approved prompt. Read `GEMINI_API_KEY` solely from `.env`.
8. **Broadcast Audio & Visual QA:** Hard cuts default (`80%+`), `-14 LUFS / <= -1.0 dBTP`, zero clipping, and mandatory visual contact-sheet inspection (`*_qa_sheet.png`).

---

## 3. Modular Skill Architecture (Where to Read Next)

Keep workflows modular by consulting the specialized guide for each stage:

| Production Capability | Reference / Manual | Key Engine Module & CLI |
|---|---|---|
| Full 16-Step Workflow | `docs/PRODUCTION_MANUAL.md` | `scripts/new_project.py`, `scripts/produce_video.py` |
| Storyboarding & Teacher Flow Sheet | `docs/STORYBOARD_AND_SHOT_PLANNING.md` | `jovibe/storyboard.py` |
| Hybrid Teacher Clip & Master Audio Sync | `references/hybrid_teacher_workflow.md` | `scripts/ingest_audio.py`, `scripts/match_teacher_clip.py` |
| 2D Character Rigging & 12 Principles | `docs/CHARACTER_ANIMATION_GUIDE.md` | `jovibe/character.py`, `jovibe/animation.py`, `jovibe/scene.py` |
| Plain Whiteboard & Optional `p5.brush` | `references/whiteboard_mode_rules.md` | `jovibe/whiteboard.py`, `scripts/paint_p5brush_plate.py` |
| Multi-Track Editing & Presets | `docs/VIDEO_EDITING_GUIDE.md` | `jovibe/editor.py`, `config/export_presets.json` |
| 13 Scene Transitions | `docs/TRANSITIONS_REFERENCE.md` | `jovibe/transitions.py` |
| 9-Category Sound Design & Mixing | `docs/SOUND_DESIGN_GUIDE.md` | `jovibe/audio.py`, `jovibe/sfx_synth.py`, `assets/sfx/library.json` |
| QA, Troubleshooting & Licensing | `docs/QUALITY_CONTROL.md`, `docs/TROUBLESHOOTING.md`, `docs/ASSET_LICENSING.md` | `jovibe/qa.py` |

---

## 4. Standard 16-Step Autonomous Execution Loop

1. **Understand Brief:** Confirm topic, story/lesson goals, target length, aspect ratio (`16:9`, `9:16`, `1:1`), and whether user audio or teacher clips exist.
2. **Inspect References:** Inspect any uploaded character reference images, audio, teacher clips, or scripts (if character reference images are given, store their path in `character.reference_image` and match proportions/colors faithfully).
3. **Select Production Mode:** Choose hybrid mix (`teacher` + `cartoon_2d` + `whiteboard`) or focused storytelling (`cartoon_2d`).
4. **Check Environment & Init Project:**
   ```bash
   python3 scripts/check_env.py
   python3 scripts/new_project.py ./projects/<slug> --title "<Title>" --aspect 16:9
   ```
5. **Ingest User Audio / Synthesize Voice:**
   ```bash
   python3 scripts/ingest_audio.py --audio ./projects/<slug>/audio/master.wav --out-dir ./projects/<slug>/script
   ```
6. **Plan Storyboard & Teacher Sheet:** Author `script/storyboard.json` and export `storyboard.md` including 10-second Google Flow prompts for every `teacher` shot.
7. **Match Uploaded Teacher Clips (when supplied):**
   ```bash
   python3 scripts/match_teacher_clip.py --teacher-clip ./projects/<slug>/teacher/clip1.mp4 \
     --master-transcript ./projects/<slug>/script/master_transcript.json
   ```
8. **Prepare Characters & Assets:** Configure reusable JSON model sheets in `characters/` and optional watercolor plates via `scripts/paint_p5brush_plate.py`.
9. **Author Production Spec:** Create `script/project_spec.json` defining scenes, character actions, vehicles, camera moves, whiteboard elements, transitions, and sound cues.
10. **Render Fast Preview:**
    ```bash
    python3 scripts/produce_video.py --spec ./projects/<slug>/script/project_spec.json \
      --out ./projects/<slug>/output/preview.mp4 --preset preview_landscape
    ```
11. **Inspect Preview Contact Sheet:** View `output/preview_qa_sheet.png` directly and verify silhouette clarity, connected limbs, clean captions, zero watermarks, and framing.
12. **Iterate & Fix Defects:** Adjust timing, poses, camera framing, or board spacing until preview QA passes cleanly.
13. **Approve Storyboard:** Set `"approved": true` once preview matches creative intent.
14. **Render Final Export:** Re-run `scripts/produce_video.py` with `--preset landscape_1080p` (or `landscape_720p_lowram` on Termux, `vertical_social`, or `square_social`).
15. **Verify Final Output:** Confirm `qa.ok == true`, zero clipping, exact A/V sync, and inspect the final `*_qa_sheet.png`.
16. **Deliver:** Provide exact paths to the final `.mp4`, `.timeline.json`, `storyboard.md`, and QA report.
