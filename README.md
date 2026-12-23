# Learnitcurve Studio

**Learnitcurve Studio** (`learnitcurve-studio`) is a modular, portable, Ubuntu- and ARM64/Termux-friendly AI educational video-production engine, local Web Studio asset manager, and reusable AI agent skill (`SKILL.md`). It implements the official **LearnItCurve Educational Video Content Creation Standard** (`references/learnitcurve_content_standard.md`) alongside clean watermark-free whiteboard animation, Google Flow teacher-clip auto-sync, selective hand-drawn 2D story animation, multi-track FFmpeg editing (13 transitions), and `-14 LUFS` audio mastering.

---

## Core Capabilities

- **Hand-Drawn 2D Character & Environment Animation (`jovibe/character.py`, `scene.py`, `drawing.py`, `animation.py`):**
  - Articulated forward-kinematic character rigs (connected shoulders/elbows/wrists/hips/knees/ankles, blinking, eye gaze, eyebrows, 8 emotions, lip-sync, breathing, grounded walking/running cycles, sitting/studying, and secondary backpack motion).
  - Multi-layer parallax worlds (Lagos morning street, campus walkway, warm night study room, swaying trees, drifting clouds, moving Danfo commuter buses & cars with rotating wheels, headlights, brake lights, and opening doors).
  - Controlled organic hand-drawn ink outlines, subtle paper grain, soft radial lighting, contact shadows, and optional `p5.brush` watercolor wash plates.
- **Clean Plain-Whiteboard Mode (`jovibe/whiteboard.py`):**
  - Watermark-free warm-white canvas (`#FCFBF7`), bundled handwriting fonts (`Kalam`, `Patrick Hand`, `Short Stack`), rich math markup (`frac()`, `^`, `_`, inline marker colors), animated cell/diagram primitives, moving marker tip, and 100% pixel-stationary holds.
- **Hybrid Teacher Clip & User Audio Workflow (`jovibe/teacher.py`, `scripts/ingest_audio.py`, `scripts/match_teacher_clip.py`):**
  - Upload your own master narration audio → automatic `faster-whisper` word timestamps + silence detection + lossless silent learning pauses (`pause_map.json`).
  - Upload ~10s teacher clips from Google Flow / Veo → automatic speech extraction and fuzzy timeline alignment + speed clamping (`0.85x–1.20x`) + audio muting (`-an`).
- **Multi-Track Video Editor & 13 Scene Transitions (`jovibe/editor.py`, `transitions.py`):**
  - Tracks: `video`, `animation`, `image`, `music`, `ambient`, `foley`, `sfx`, `dialogue`, `captions`.
  - All 13 transitions (`hard_cut`, `match_cut`, `cut_on_action`, `cross_dissolve`, `fade_to_black`, `fade_from_black`, `j_cut`, `l_cut`, `whip_pan`, `wipe`, `smash_cut`, `zoom_transition`, `iris`) via constant-memory pairwise FFmpeg assembly.
- **9-Category CC0 Sound Design & `-14 LUFS` Mastering (`jovibe/sfx_synth.py`, `audio.py`):**
  - 23 locally synthesized royalty-free (`CC0-1.0`) SFX assets indexed with full licence metadata (`assets/sfx/library.json`).
  - Automatic animation-to-audio event sync (footsteps, bus approach/brake/door, whiteboard scribbles, chimes) + fast `O(N)` sidechain voice ducking + EBU R128 `loudnorm`.
- **Export Presets & Automated Visual QA (`config/export_presets.json`, `jovibe/qa.py`):**
  - Preview-first presets (`preview_landscape`, `preview_vertical`, `preview_square`) + final exports (`landscape_1080p`, `landscape_720p_lowram`, `vertical_social`, `square_social`).
  - Automated stream/codec/sync/clipping checks + labelled contact-sheet PNG generation.

- **Local Web Studio Interface (`studio/server.py`, `studio/studio.sh`):**
  - Zero-dependency local browser UI (`./studio/studio.sh start` on your Ubuntu or Termux machine) where you view all rendered videos in one place, click **Create New Video Project**, save your creative direction/script, and upload Master Audio, Google Flow Teacher Clips, External Animation Clips, Images, and Custom SFX with per-file instructions.
  - `scripts/inspect_project.py` automatically detects uploaded files (`USER_ASSET_HYBRID_MODE`) vs full autonomous production (`AUTONOMOUS_FULL_PRODUCTION_MODE`).

---

## Install in Any Antigravity Instance (Plugin or Skill)

This repository ships with **both** a native Antigravity plugin manifest (`plugin.json` + `skills/learnitcurve-studio/SKILL.md` + `rules/AGENTS.md`) **and** a root `SKILL.md` so you can install it either way:

### Option A — Install as an Antigravity Plugin (Recommended)
```bash
# Via Antigravity CLI:
agy plugin install https://github.com/Joweb1/learnitcurve-studio

# Or manually into your global Antigravity plugins folder:
mkdir -p ~/.gemini/config/plugins
git clone https://github.com/Joweb1/learnitcurve-studio.git ~/.gemini/config/plugins/learnitcurve-studio
```

### Option B — Install as a Standalone Skill
```bash
mkdir -p ~/.gemini/config/skills
git clone https://github.com/Joweb1/learnitcurve-studio.git ~/.gemini/config/skills/learnitcurve-studio
```

---

## Quickstart (Ubuntu / Linux / Termux)

```bash
# 1. Install dependencies & verify environment + CC0 SFX library
sudo apt-get update && sudo apt-get install -y ffmpeg python3 python3-pip python3-venv fonts-dejavu-core
pip install pillow numpy scipy pyyaml faster-whisper edge-tts
python3 scripts/check_env.py

# 2. Optional: Launch the local Learnitcurve Studio Web UI on your machine
./studio/studio.sh start
# Open http://127.0.0.1:8765 in your local browser to create projects & upload assets

# 3. Inspect a project's uploaded assets & creative direction
python3 scripts/inspect_project.py ./projects/my_lesson

# 4. Run automated unit & integration tests
python3 -m unittest discover -s tests -v
```

---

## Directory Structure

```text
jovibe-video-studio/
├── SKILL.md                      # AI Agent Coordinator Skill
├── README.md                     # This overview
├── jovibe/                       # Independent modular Python engine packages
├── scripts/                      # CLI entry points for agents & creators
├── config/                       # Export presets, artistic palettes, .env.example
├── templates/                    # Starter character, storyboard, and project JSON templates
├── examples/                     # Tests A–E & 1-Minute Hybrid Studio Showcase
├── tests/                        # Automated test suite
├── assets/                       # Bundled TTF fonts & 9-category CC0 SFX library + metadata
├── references/                   # Modular sub-skill references
└── docs/                         # 14 engineering & production manuals
```

See [docs/INSTALLATION_UBUNTU.md](docs/INSTALLATION_UBUNTU.md) and [docs/PRODUCTION_MANUAL.md](docs/PRODUCTION_MANUAL.md) for complete setup and production walkthroughs.
