# Source Material Analysis — Jovibe Video Studio

**Document Version:** 1.0  
**Date:** 2026-12-23  
**Scope:** Forensic inspection of all user-supplied materials, existing Antigravity skills, and host environment capabilities prior to architecting **Jovibe Video Studio**.

---

## 1. Executive Summary

Before designing or writing code, four primary inputs were inspected without modifying or executing untrusted archive code:

1. **Uploaded ZIP Archive:** `learnitcurve-video-producer-workflow-jbxrpy.zip` (30 files, 1,504,312 bytes uncompressed), extracted into `analysis/zip_extract/`.
2. **Uploaded Reference PDF:** `Animated-Reels-Guide-6hlvze.pdf` (18 pages).
3. **Uploaded Reference Image:** `file_00000000c16891f49d1feff3e6d751f6-tzesuw.png` (vertical hand-drawn 2D animated student-at-desk still).
4. **Existing Environment Skills:** Inventoried via `list_skills` and inspected (`whiteboard-video-studio`, plus platform skills).

**Core Architectural Conclusion:**  
None of the existing assets alone satisfies the complete Jovibe Video Studio vision. However, combining their strongest verified patterns produces a cohesive, low-resource, ARM64/Termux-friendly studio supporting **three unified visual modes** on one multi-track timeline:

- **Mode 1 — Teacher Scenes** (externally generated 10s clips, e.g. Google Flow / Veo, ingested, transcribed, matched to master audio, speed-clamped within `0.85x–1.20x`, audio-muted or blended).
- **Mode 2 — Expressive Hand-Drawn 2D Animated Scenes** (articulated character rigs, facial acting, walk/run/gesture cycles, vehicles, layered parallax backgrounds, organic ink/paper/watercolor styling, cinematic camera moves).
- **Mode 3 — Clean Plain-Whiteboard Diagram & Math Scenes** (watermark-free warm-white canvas `#FCFBF7`, handwritten marker typography, progressive reveals, optional `p5.brush` watercolor washes, pixel-stationary holds during silent learning pauses).

---

## 2. ZIP Archive Inspection (`learnitcurve-video-producer-workflow-jbxrpy.zip`)

### 2.1 Verified Directory Structure (30 Files)

```text
learnitcurve-video-producer-workflow/
├── WORKFLOW_AND_SKILL_DOCUMENTATION.md          (19.0 KB — master workflow manual)
├── skill/learnitcurve-video-producer/
│   ├── SKILL.md                                 (23.1 KB — autonomous 13-phase skill)
│   ├── references/
│   │   ├── whiteboard_animation_guide.md        (11.2 KB — friendly teacher board aesthetic)
│   │   └── ffmpeg_and_manifest_guide.md         (8.4 KB  — low-RAM 2-stage concat spec)
│   ├── scripts/
│   │   ├── inspect_project.py                   (8.7 KB  — ffprobe inventory + Method A/B)
│   │   ├── build_paused_audio.py                (12.5 KB — silence detect + lossless pauses)
│   │   ├── whiteboard_animator.py               (41.6 KB — 2x supersampled Pillow math board)
│   │   └── verify_render.py                     (10.3 KB — automated codec/sync/cap QC)
│   └── resources/fonts/
│       ├── Kalam-Bold.ttf                       (460.9 KB)
│       ├── Kalam-Regular.ttf                    (427.4 KB)
│       ├── PatrickHand-Regular.ttf              (214.8 KB)
│       └── ShortStack-Regular.ttf               (68.2 KB)
├── studio/learnitcurve-video-studio/
│   ├── app.py                                   (48.9 KB — Flask local web asset server)
│   ├── README.md, studio.sh, start/stop/status.sh
│   ├── .agents/skills.json
│   ├── templates/ (index.html, project.html)
│   └── static/    (dashboard.js, project.js, styles.css)
└── example_lesson_9/
    ├── pauses_input.json, pause_map.json
    ├── whiteboard_scenes.json, timeline.json
    └── visual_plan.md, edit_report.md
```

### 2.2 Languages, Libraries & Dependencies Verified in ZIP

| Component | Technology | Verified Dependencies | OS / ARM64 / Termux Status |
|---|---|---|---|
| Skill automation scripts | Python 3 | `pillow`, `numpy`, `ffmpeg`/`ffprobe` (CLI) | **Fully compatible** with Ubuntu x86_64, ARM64, and Termux Android (`<100 MB` RAM) |
| Studio Web UI | Python 3 + Vanilla JS/HTML/CSS | `flask`, `werkzeug` | **Fully compatible** (uses 256 KB streaming uploads, port `8765`) |
| Bundled Typography | TrueType Fonts | `Kalam`, `PatrickHand`, `ShortStack` + system `DejaVu` fallback | **Fully portable** (self-contained `.ttf` files) |
| Compiled Binaries | None | Relies on system `ffmpeg`/`ffprobe` | Zero x86-only binaries in archive |

### 2.3 Verified Reusable Strengths

1. **Master-Audio-First Sync & Lossless Learning Pauses (`build_paused_audio.py`):**
   - Keeps user's master narration untouched at `1.0x` speed.
   - Uses FFmpeg `silencedetect` to find natural sentence/breath pauses and splices clean silence with 8 ms anti-click micro-tapers, outputting a deterministic `master_sec -> timeline_sec` mapping (`pause_map.json`).
2. **Two-Stage Constant-Memory Rendering (`ffmpeg_and_manifest_guide.md`):**
   - Renders each scene segment individually to normalized H.264/yuv420p (`-an`), then concatenates via FFmpeg `concat` demuxer (`-c:v copy`). Keeps RAM `<100 MB` even on 10+ minute lessons on Android/Termux.
3. **Rich Handwritten Math Whiteboard Renderer (`whiteboard_animator.py`):**
   - Supports stacked fractions (`frac(a,b)`), superscripts (`x^2`), subscripts (`x_1`), inline marker colors (`{blue:...}`, `{green:...}`, `{orange:...}`, `{purple:...}`), Unicode math symbol fallback, 2× supersampling, and bit-identical frame caching during stationary holds.
4. **Teacher Clip Synchronization Pattern:**
   - Clips uploaded in `teacher/` are matched to dialogue timestamps, gently time-adjusted (`0.85x–1.20x`), optionally frame-held (`tpad=stop_mode=clone`), and audio-muted (`-an`) so master narration remains seamless.
5. **Project Directory Convention & Automated QC (`inspect_project.py`, `verify_render.py`):**
   - Clean project folder layout (`audio/`, `teacher/`, `animation/`, `images/`, `gifs/`, `script/`, `references/`, `output/`) and automated checks for codec, aspect ratio, timeline continuity, duration delta, and frame extraction.

### 2.4 Verified Gaps & Limitations in ZIP

- **No 2D Character or Environment Animation Engine:** Cannot rig characters, animate faces/blinks/walking/gestures, animate vehicles, or render multi-layer parallax worlds.
- **No Sound Design / Mixing Engine:** Mutes all clip audio (`-an`) and muxes raw master voice only; lacks ambient beds, foley, whooshes, risers, impacts, vehicle SFX, music ducking, and `-14 LUFS` loudness normalization.
- **Minimal Transitions:** Only hard cuts and `0.15–0.25s` fades; no J-cuts, L-cuts, whip pans, match cuts, dissolves, wipes, zoom, or iris transitions.
- **Fixed Resolution & Aspect Ratio:** Hardcoded to `1280x720 @ 30fps` (16:9); lacks 1080p Full HD (`1920x1080`), vertical (`1080x1920`), square (`1080x1080`), and low-res preview presets.
- **Hardcoded Root Path:** `STUDIO_PROJECTS_ROOT = Path("/root/projects/learnitcurve-video-studio/projects")` is hardcoded across scripts, reducing portability outside root Termux/proot environments.
- **No Automated Whisper Transcription/Matching Script:** `SKILL.md` instructs the agent to transcribe master audio and teacher clips, but no script in the ZIP automates `faster-whisper` word-timestamp extraction or teacher-to-master transcript alignment.

---

## 3. PDF Inspection (`Animated-Reels-Guide-6hlvze.pdf`, 18 Pages)

### 3.1 Verified Architecture & Methodology

- **Pipeline:** `Python scene generator -> SVG frames -> rsvg-convert -> NumPy/OpenCV compositing -> FFmpeg H.264/AAC`.
- **Target Format:** Vertical `1080x1920 @ 24fps`, 40–60 second animated cartoon shorts ("Pet Rock" example).
- **Audio & Sync:** Local Kokoro TTS generates speech + `timings.json` word/event timestamps; Python synthesizes score + SFX mastered to **`-14 LUFS` integrated**, **`<= -1.0 dBTP` true peak**, with voice **≥ 12 dB** above the music bed.
- **Director & QA Workflow:** 6-stage pipeline with parallel shot rendering and mandatory **contact-sheet QA** (`start+2, middle, end-2` frames per shot inspected visually before final render).
- **Animation & Cinematic Craft Rules:**
  - Every animated shot carries subtle intentional camera movement (`1.2–1.6x` push-in/pull-out or tracking) and depth/focus separation.
  - **2–3 frame acting snaps** and **2-frame blinks** preceding emotional expression changes.
  - Hard cuts as default; brief **4–6 frame whip pans** reserved for time/place transitions.
  - Grounded props with contact shadows; clear character silhouettes; short high-contrast captions positioned away from faces and key props.
- **Modular Skill Split:** Separates narrative/storyboarding (`toon-story`) from technical rendering/production (`toon-film`).

### 3.2 Gaps vs. Jovibe Video Studio Requirements

- Scoped exclusively to 40–60s vertical shorts; lacks 10-minute hybrid educational workflows, teacher-clip ingestion, whiteboard mode, or multi-aspect presets.
- Depends on `rsvg-convert` (`librsvg2-bin`) and OpenCV (`cv2`), neither of which is installed by default on this Ubuntu host (nor trivial to build on Termux ARM64).

---

## 4. Reference Image Inspection (`file_00000000c16891f49d1feff3e6d751f6-tzesuw.png`)

### 4.1 Verified Visual Observations

- **Composition & Subject:** Vertical (`9:16`) hand-drawn 2D cartoon scene of a young Nigerian/African male student sitting at a dark wooden desk at night, studying an open lined notebook with a pencil in his right hand, a dark navy backpack resting on the left, a glowing warm amber desk lamp on the right, a wooden bookshelf and framed mountain sketch on the warm striped wood wall behind him, and a night window showing a pale yellow moon.
- **Palette:** Warm, muted, earthy tones (terracotta brown skin, espresso hair and outlines, cream shirt, ochre/amber lamp glow, muted slate night sky, warm tan wood wall).
- **Emotional Storytelling:** Communicates quiet late-night perseverance and focus immediately without text or narration.
- **Technical & Artistic Deficiencies to Improve in Jovibe Engine:**
  1. **Disconnected/stiff limbs:** Arms attach abruptly to an angular trapezoidal shirt with sharp elbows and circular detached hands.
  2. **Flat shading:** Lamp light is a flat opaque yellow circle/polygon rather than a soft radial warm glow with cast shadows.
  3. **Rigid background lines:** Horizontal wall lines look uniformly mechanical rather than organic hand-drawn brushwork + paper grain.
  4. **Static geometry:** No layered depth separation or soft atmospheric lighting.

**Design Implication:** Jovibe Video Studio's default `warm_earthy` palette and character design system will honor this authentic, heartfelt Nigerian student-life aesthetic while solving every visual weakness via **connected hierarchical skeletal joints (rounded shoulders, smooth FK/IK limbs, natural hand shapes, soft radial lighting/contact shadows, controlled hand-drawn ink wobble, subtle warm paper grain, and layered parallax depth)**.

---

## 5. Existing Environment Skills Analysis

Inventoried via `list_skills`:

| Skill Name | Purpose | Strengths | Limitations | Integration Decision |
|---|---|---|---|---|
| `whiteboard-video-studio` | End-to-end whiteboard explainer pipeline (Gemini 3.8 Flash TTS `Sulafat` via `.env`, `faster-whisper` alignment, `p5.brush` WebGL2 watercolor plates, SVG marker drawing, Python SFX + ducked music `-14 LUFS`, on-demand AI image generation). | Authentic Nigerian storytelling voice via `.env`, watermark-free canvas, real `p5.brush` plates, fast `O(N)` audio ducking, chunked parallel rendering. | **Whiteboard-only** — no articulated 2D character/environment animation, no multi-track NLE/13-transition editor, no teacher-clip transcript matcher. | **Keep completely intact** (do not overwrite). Reuse proven patterns (Gemini 3.8 TTS `.env` hygiene, `faster-whisper` FFmpeg PCM decode fix, `O(N)` ducking, `-14 LUFS` mastering, optional `p5.brush` integration, on-demand-only AI image policy) inside `jovibe-video-studio` and cross-reference `whiteboard-video-studio` for pure-whiteboard jobs. |
| `agy-customizations`, `antigravity-guide`, `env-setup`, `generative_ui`, `migrate-workflows`, `web-app-development` | Platform utility skills (docs, setup, UI widgets, web dev). | Orthogonal platform capabilities. | Not video production pipelines. | Keep separate; no overlap. |

---

## 6. Host Environment Verification (Verified Facts)

Probed directly on this Ubuntu VM on `2026-12-23`:

- **OS / Arch:** Linux x86_64 (Ubuntu 24.04), 4 CPU cores, 15 GiB RAM (9.4 GiB available), 83 GiB free disk.
- **Installed & Verified:**
  - `python3` `3.12.16`
  - `ffmpeg` / `ffprobe` `6.1.1-3ubuntu5`
  - `node` / `npm` (plus `p5` and `p5.brush` in existing workspace)
  - Python libs: `PIL (Pillow) 13.0.0`, `numpy 2.5.5`, `scipy 1.18.1`, `yaml (PyYAML) 6.0.5`, `playwright 1.65.2`, `faster_whisper 1.2.1`, `edge_tts 7.4.2`
- **Not Installed by Default (Verified Missing):**
  - `cv2` (OpenCV), `rsvg-convert`, `cairosvg`, `inkscape`, `blender`, `reportlab`, `weasyprint`, `pytest`.
- **Verification Consequence:** Building the core 2D animation, drawing, whiteboard, and audio engines purely on **`Python 3 + Pillow + NumPy + SciPy + FFmpeg`** guarantees **zero native-compilation bottlenecks** on both Ubuntu x86_64 and ARM64/Termux Android, while treating `faster-whisper`, `edge-tts`, Gemini 3.8 Flash TTS (`.env`), and `p5.brush` (Node + Chromium) as clean, gracefully degradable optional adapters!

---

## 7. Integration Matrix & Architectural Decisions

| Capability | Source Adopted From | Decision for Jovibe Video Studio |
|---|---|---|
| Project folder layout & manifest validation | ZIP (`learnitcurve-video-producer`) | **Reuse & Generalize** (remove hardcoded `/root/...` path; add `characters/`, `audio/sfx/`, `storyboard.json`, `timeline.json`). |
| Lossless silence detection & learning pauses | ZIP (`build_paused_audio.py`) | **Integrate & Refactor** into `jovibe/audio.py` + `scripts/ingest_audio.py`. |
| Teacher-clip audio extraction & matching | User spec + ZIP concept | **Build New** automated `faster-whisper` transcript & fuzzy timestamp matcher in `jovibe/teacher.py` + `scripts/match_teacher_clip.py`. |
| Handwritten math/diagram whiteboard | ZIP (`whiteboard_animator.py`) + `whiteboard-video-studio` | **Unify** into `jovibe/whiteboard.py` (clean `#FCFBF7` watermark-free canvas, bundled `Kalam`/`PatrickHand`/`ShortStack` fonts, rich math markup, diagram primitives, live marker draw-on, optional `p5.brush` watercolor wash). |
| Hand-drawn 2D character & environment animation | PDF principles + Reference PNG aesthetic + User spec | **Build New Core Engine** (`jovibe/character.py`, `drawing.py`, `scene.py`, `animation.py`, `camera.py`, `render.py`) using 2× supersampled organic ink/brush Pillow + NumPy rendering, hierarchical articulated character rigs, 12 animation principles, grounded vehicles & parallax layers. |
| Multi-track video editor & 13 transitions | User spec + ZIP 2-stage concat | **Build New** (`jovibe/editor.py`, `jovibe/transitions.py`) supporting all 13 transitions (FFmpeg `xfade`, custom whip/zoom/iris, J-cut/L-cut audio leads/trails, multi-track overlaps, 16:9 / 9:16 / 1:1 / preview presets). |
| Sound design library, event sync & mastering | `whiteboard-video-studio` + PDF `-14 LUFS` + User spec | **Build New** (`jovibe/audio.py`, `jovibe/sfx_synth.py`) with JSON metadata registry covering all 9 sound categories, frame-accurate event attachment, `O(N)` sidechain ducking, and FFmpeg `loudnorm` (`-14 LUFS`, `-1 dBTP`). |
| Voice synthesis & on-demand AI images | `whiteboard-video-studio` | **Reuse Pattern** (`.env` `GEMINI_API_KEY`, Gemini 3.8 Flash TTS `Sulafat` + `speechMetadata.style` + offline fallback; strict on-demand-only AI image generation script). |
| QA & verification | PDF contact-sheet + ZIP `verify_render.py` | **Unify** into `jovibe/qa.py` (automated stream/codec/sync/disk/clipping checks + `start+2, mid, end-2` contact sheet generator). |

---

## 8. Identified Technical Risks & Mitigations

1. **RAM & CPU limits on Termux/ARM64:** Mitigated by 2×-optional supersampling, low-res preview default (`640x360` / `540x960` at `12–24 fps`), per-scene streaming RGB pipe directly to FFmpeg stdin (no raw uncompressed PNG frame dumps filling disk), and two-stage `-c:v copy` concatenation.
2. **Audio/Video Drift Across Multi-Scene Hybrid Edits:** Mitigated by snapping scene durations to exact frame boundaries (`round(dur * fps) / fps`) and verifying final muxed duration parity via `ffprobe`.
3. **Transition Audio/Video Desync (J-cuts / L-cuts / Dissolves):** Mitigated by decoupling the visual timeline and multi-track audio mixdown — video transitions compute exact overlap offsets (`xfade` offset math), while audio clips sit on absolute master timeline timestamps and mix independently before final mux.
4. **Limb Disconnection or Jitter in Procedural 2D Animation:** Mitigated by forward-kinematic bone hierarchies rooted at the pelvis/ground contact point (every child joint derives directly from its parent joint's world coordinates) and deterministic per-stroke seeded wobble (boiling at controlled 2s/4s/static cadence rather than noisy per-frame random jitter).
5. **Licensing & Copyright Risk for Sound Assets:** Mitigated by bundling 100% original procedurally synthesized CC0/self-owned SFX with complete JSON metadata (`licence`, `source`, `attribution`) and enforcing licence metadata checks for externally imported assets.
