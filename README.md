# LearnItCurve Studio

**LearnItCurve Studio** (`learnitcurve-studio`) is a conversational, remotely operated AI educational video-production plugin and Python/FFmpeg rendering engine for **Antigravity CLI** (Ubuntu Linux VPS and ARM64/Termux-friendly).

Antigravity serves directly as the dedicated LearnItCurve educational video-production agent across three clear operational modes—**Mode A (Content Development)**, **Mode B (Video Planning)**, and **Mode C (Direct Final Video Production + Mandatory Internal QA)**—with persistent conversational state (`project_state.json`), revision history (`revisions/`), and interrupted-render recovery.

---

## Core Capabilities

- **Three-Mode Conversational Workflow & Persistent State (`jovibe/project_state.py`, `scripts/new_project.py`, `scripts/inspect_project.py`):**
  - **Mode A — Content Development:** Analyzes teacher-supplied materials (`sources/`: notes, PDF, TXT, DOCX, images, audio, video), preserves the teacher's educational intent, distinguishes supplied facts from externally researched information, and integrates at least one authentic, verifiable past exam question (**JAMB first → WAEC second**; no automatic NECO fallback).
  - **Mode B — Video Planning:** Generates a readable Markdown storyboard review table (`jovibe/storyboard.py`) with **dynamic scene counts** (no forced scene count), narration-to-scene consistency checks, optional asset choices, and a strict **`<= 10 minutes (600s)` maximum duration** with **no fixed minimum**.
  - **Mode C — Direct Final Production + Mandatory Internal QA (`scripts/produce_video.py`):** Renders full final resolution directly once explicitly approved (no mandatory low-res preview step and no `--force-unapproved` bypass), recovers cleanly from interrupted VPS renders (`--resume`), and runs mandatory `ffprobe` (`<= 600s`) + audio + contact-sheet QA (`jovibe/qa.py`).
- **Clean Plain-Whiteboard Mode (`jovibe/whiteboard.py`, `jovibe/drawing.py`):**
  - Watermark-free warm-white canvas (`#FCFBF7`), bundled LearnItCurve fonts (`Kalam-Bold` for math, `PatrickHand-Regular` for teaching notes/text, `DejaVuSans-Bold` / `DejaVuMathTeXGyre` for math symbols), rich math markup (`frac()`, `^`, `_`, inline marker colors), progressive reveals, silent learning pauses, **zero writing SFX**, and **zero background music**.
- **Optional Flexible Assets:**
  - **Narration:** Authoritative uploaded master audio (`scripts/ingest_audio.py` + `pause_map.json`) OR optional Gemini TTS (`jovibe.audio.synthesize_narration_gemini` via `.env` `GEMINI_API_KEY`, strictly separate from Antigravity auth).
  - **Teacher Footage (Optional, Dynamic 0..N):** Auto-aligns uploaded clips (`scripts/match_teacher_clip.py`), verifies word-for-word dialogue parity (`verify_teacher_dialogue_parity()`), clamps speed safely (`0.85x–1.20x`), and mutes source audio (`-an`).
  - **Supporting Images (Optional):** Supports uploaded images or explicit on-demand AI generation (`scripts/generate_image_on_demand.py --confirm-user-requested`), with seamless fallback to the whiteboard & procedural drawing engine.
  - **Expressive 2D Cartoon Animation (Optional):** Articulated character rigs, parallax environments, 12 animation principles, and 9-category CC0 sound design—used only when storytelling adds educational value (`use_cartoon_animation: true`), with music/ambience/SFX strictly gated to `cartoon_2d` scenes.
- **Multi-Track Video Editor & 13 Scene Transitions (`jovibe/editor.py`, `jovibe/transitions.py`):**
  - Tracks: `video`, `animation`, `image`, `music`, `ambient`, `foley`, `sfx`, `dialogue`, `captions`.
  - Pairwise constant-memory FFmpeg assembly supporting all 13 transitions (`hard_cut` default) and `-14 LUFS / -1 dBTP` broadcast audio mastering.

---

## Install or Update in Antigravity (Plugin or Skill)

This repository ships with **both** an Antigravity plugin manifest (`plugin.json` + `skills/learnitcurve-studio/SKILL.md` + `rules/AGENTS.md`) **and** a root `SKILL.md`:

### Option A — Install / Update as an Antigravity Plugin (Recommended)
```bash
# Fresh install via Antigravity CLI:
agy plugin install https://github.com/Joweb1/learnitcurve-studio

# Or clone / update manually in ~/.gemini/config/plugins:
mkdir -p ~/.gemini/config/plugins
git clone https://github.com/Joweb1/learnitcurve-studio.git ~/.gemini/config/plugins/learnitcurve-studio
# To update an existing install:
git -C ~/.gemini/config/plugins/learnitcurve-studio pull origin main
```

### Option B — Install / Update as a Standalone Skill
```bash
mkdir -p ~/.gemini/config/skills
git clone https://github.com/Joweb1/learnitcurve-studio.git ~/.gemini/config/skills/learnitcurve-studio
# To update an existing install:
git -C ~/.gemini/config/skills/learnitcurve-studio pull origin main
```

---

## Quickstart (Ubuntu / Linux VPS / Termux)

```bash
# 1. Install dependencies & verify environment + CC0 SFX library
sudo apt-get update && sudo apt-get install -y ffmpeg python3 python3-pip python3-venv fonts-dejavu-core
pip install pillow numpy scipy pyyaml faster-whisper edge-tts
python3 scripts/check_env.py

# 2. Initialize a new project in Mode A (Content Development)
python3 scripts/new_project.py ./projects/my_lesson --title "Simultaneous Equations" --subject "Mathematics"

# 3. Inspect project state, sources/, uploaded assets, and production readiness
python3 scripts/inspect_project.py ./projects/my_lesson

# 4. Run full automated unit & workflow test suite
python3 -m unittest discover -s tests -v
```

*(Note: The optional local browser asset viewer in `studio/` remains available as a standalone utility for local machines, though the primary workflow operates headlessly through the remote Antigravity CLI without requiring it.)*

---

## Directory Structure

```text
learnitcurve-studio/
├── plugin.json                   # Antigravity Plugin Manifest (v2.0.0)
├── SKILL.md                      # Root AI Agent Skill
├── skills/learnitcurve-studio/   # Plugin Skill Entrypoint
├── rules/AGENTS.md               # Plugin Operating Rules
├── jovibe/                       # Modular Python engine + persistent ProjectState
├── scripts/                      # Headless CLI entry points (new, inspect, ingest, match, produce)
├── config/                       # Export presets (landscape_1080p default), palettes, .env.example
├── templates/                    # Starter character, storyboard, and project JSON templates
├── examples/                     # Demonstration scripts
├── tests/                        # Automated unit & v2 conversational workflow test suites
├── assets/                       # Bundled LearnItCurve TTF fonts & 9-category CC0 SFX library
├── references/                   # Content standard, optional teacher sync & whiteboard rules
└── docs/                         # Production, storyboarding, QA, editing & installation manuals
```
