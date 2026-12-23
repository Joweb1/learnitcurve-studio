# Research & Technology Decisions — Jovibe Video Studio

**Document Version:** 1.0  
**Date:** 2026-12-23  
**Target Environments:** Ubuntu Linux (x86_64 & ARM64) and Android Termux / proot-distro Ubuntu (resource-constrained, ~1.4 GB RAM floor).

---

## 1. Research Summary & Official References

| Domain | Verified Technology / Standard | Reference | Verified Host Status |
|---|---|---|---|
| Video encoding, compositing & transitions | FFmpeg `6.1.1` (`libx264`, `aac`, `xfade` 54 transitions, `concat`, `loudnorm`, `silencedetect`, `tpad`) | [FFmpeg Documentation](https://ffmpeg.org/documentation.html), [FFmpeg Filters (`xfade`, `loudnorm`)](https://ffmpeg.org/ffmpeg-filters.html) | Installed (`6.1.1-3ubuntu5`), verified 54 `xfade` modes |
| 2D raster & vector-style drawing | Pillow (PIL Fork) `13.0.0` + NumPy `2.5.5` + SciPy `1.18.1` | [Pillow 13.0.0 Documentation](https://pillow.readthedocs.io/en/stable/) | Installed (`PIL 13.0.0`, `numpy 2.5.5`, `scipy 1.18.1`) |
| Loudness & Broadcast Mastering | EBU R128 / ITU-R BS.1770-4 via FFmpeg `loudnorm` (`I=-14`, `TP=-1.0`, `LRA=9`) | [FFmpeg `loudnorm` Filter Docs](https://ffmpeg.org/ffmpeg-filters.html#loudnorm) | Verified on host |
| Painterly Watercolor / Brush Plates (Optional Desktop Adapter) | `p5.brush` + `p5.js` via headless Chromium (Playwright) WebGL2 | Existing verified setup in `whiteboard-video-studio` | Installed (`node`, `playwright`, `p5.brush` available locally) |
| Speech Alignment & Teacher Clip Matching | `faster-whisper` `1.2.1` (fed 16 kHz mono float32 PCM from FFmpeg to avoid PyAV version mismatch) | Local verified installation + CTranslate2 | Installed (`1.2.1`) |
| Natural Storytelling Voice Synthesis | Google AI Studio `gemini-3.8-flash-tts` (`Sulafat` + `speechMetadata.style` via `.env`) + offline `edge-tts` / WAV fallback | Verified live API behavior (`parts[].text` verbatim; `parts[].speechMetadata.style` for accent/tone) | Verified; `.env` opt-in |
| Termux ARM64 Portability | Native `pkg install ffmpeg python python-pillow` + `numpy` wheels | [Termux Packages (`ffmpeg`)](https://github.com/termux/termux-packages/blob/master/packages/ffmpeg/build.sh) | Verified architecture choice |

---

## 2. Core Rendering Engine Decision

### Candidates Evaluated

1. **Pure Python + Pillow (2× Supersampled Organic Brush Engine) + NumPy + SciPy + FFmpeg** *(SELECTED CORE)*
   - **Pros:** Prebuilt packages exist on Ubuntu x86_64, Ubuntu ARM64, and native Termux (`pkg install python-pillow ffmpeg`). Zero browser memory overhead (`<120 MB` RAM per render worker). Streams raw RGB24 directly into `ffmpeg` stdin—zero huge PNG frame caches filling disk. Renders 2D articulated characters, bezier/organic wobbly ink strokes, soft radial lighting, contact shadows, layered parallax backgrounds, and handwritten math whiteboards at high speed (20–60 fps on preview, 8–20 fps at 1080p).
   - **Cons:** Complex WebGL2 watercolor physics (like `p5.brush` pigment bleed) require either pre-baked procedural NumPy/PIL paper-and-wash textures OR optional desktop `p5.brush` plate generation.
2. **SVG + `rsvg-convert` (`librsvg`) + OpenCV** *(Evaluated from PDF)*
   - **Pros:** Crisp vector shapes and CSS styling.
   - **Cons:** Neither `rsvg-convert` nor `cv2` is installed by default on this VM, OpenCV compilation on Termux ARM64 is fragile and heavy (>200 MB), and invoking `rsvg-convert` per frame spawns thousands of subprocesses for a 10-minute video (14,400+ frames).
3. **Headless Chromium + HTML5 Canvas / `p5.brush` per frame** *(Evaluated as Optional Plate Engine)*
   - **Pros:** Authentic `p5.brush` WebGL2 watercolor blooms and SVG stroke interpolation.
   - **Cons:** Chromium consumes 400–900 MB RAM and software-WebGL rendering is ~3–5 fps at 1080p, unsuitable as the sole engine on 1.4 GB RAM Termux/ARM64 devices. **Decision:** Support `p5.brush` as an **optional static/reusable plate generator** on desktop/Ubuntu (transparent PNG washes composited by our Python engine) while keeping procedural NumPy/PIL paper grain + watercolor washes built-in so the engine works 100% offline everywhere.
4. **Blender (Grease Pencil / VSE)** *(Rejected for Core)*
   - **Pros:** Professional 2D/3D studio features.
   - **Cons:** Heavyweight (>500 MB install), unavailable on Termux Android, steep GPU/RAM footprint, violates low-resource constraint.

---

## 3. Character Rigging & 2D Animation Architecture

To meet the requirement for **actual expressive 2D animation** (never geometric blocks sliding across a canvas or static slideshows):

- **Hierarchical Forward-Kinematic (FK) Articulated Skeleton (`jovibe/character.py`):**
  - Rooted at ground contact / pelvis (`hip`) with child chains:
    - `hip -> spine/torso -> neck -> head` (with head tilt, head turn yaw `-1..+1`, blinking eyelids, tracking pupils, independent left/right eyebrows, expressive mouth shapes/visemes, hair silhouette).
    - `shoulder_L/R -> upper_arm -> elbow -> forearm -> hand` (rounded overlapping joints so limbs never detach or expose sharp gaps).
    - `hip_L/R -> thigh -> knee -> shin -> ankle/foot` (grounded heel-toe walk/run contact cycles with automatic vertical hip bounce and body lean).
    - `carried_prop` (e.g., backpack / notebook) attached to torso with **delayed spring follow-through** (secondary motion!).
- **12 Animation Principles (`jovibe/animation.py`):**
  - Easing library (`linear`, `ease_in`, `ease_out`, `ease_in_out`, `back_out` overshoot/anticipation, `bounce_out`, `elastic`, `step` holds).
  - Squash & stretch volume-preserving transform (`sx = 1/sqrt(sy)`).
  - Anticipation offsets before gestures/jumps/turns.
  - Overlapping action & secondary motion (delayed phase lags on hair, backpack, arms, head bob).
  - Arc trajectories for arm raises and head turns.
  - Pose-to-pose keyframe interpolation + straight-ahead procedural cycles (breathing, blinking, walking, running, sitting, writing, talking lip-sync).
- **Hand-Drawn Organic Drawing Engine (`jovibe/drawing.py`):**
  - **Controlled Organic Ink:** Polylines and Bezier curves subdivided with deterministic Perlin/sinusoidal hand-drawn wobble seeded per stroke (with configurable boil cadence: `0` static for crisp whiteboard, `4` frames = 6fps subtle cartoon line boil on expressive shots, never noisy per-frame static!).
  - **Variable Tapered Line Weight:** Thick outer silhouette contours + finer inner detail strokes.
  - **Warm Paper Grain & Watercolor Washes:** Cached procedural fibrous paper texture + soft multi-stop radial lighting (warm lamp glow, sunbeams, grounded elliptical contact shadows).
  - **Character Consistency & Reference Support:** JSON character sheets (`characters/<id>.json`) define exact proportions, skin/hair/clothing palettes, expression presets, and optional `reference_image` path stored as the visual source of truth.

---

## 4. Hybrid 3-Mode Scene Architecture

Jovibe Video Studio natively unifies three visual scene types on a single timeline:

1. **`cartoon_2d` (Hand-Drawn Animated World):** Multi-layer parallax backgrounds (sky, distant hills/city, midground buildings/trees with wind sway, road/ground, moving vehicles with spinning wheels & headlight cones, foreground silhouettes), articulated characters, props, and subtle cinematic camera moves (`push_in`, `pull_out`, `pan`, `track`, `establishing`, `close_up`, `ots`).
2. **`whiteboard` (Clean Plain-Whiteboard Diagrams & Math):** Warm-white `#FCFBF7` canvas with **zero corner badges or watermarks**, bundled `Kalam`/`PatrickHand`/`ShortStack` fonts, rich math markup (`frac()`, `^`, `_`, `{blue:...}` colors), progressive write-on & vector diagram strokes with optional moving marker tip, optional `p5.brush` watercolor wash layer, and **100% pixel-stationary holds** (zero camera drift!) during silent learning pauses.
3. **`teacher` (External Teacher Clip Integration — e.g. Google Flow / Veo):**
   - Plans ~10-second teacher scene slots in the storyboard with exact spoken dialogue excerpts and Veo/Flow visual prompts.
   - Ingests uploaded teacher `.mp4` clips, extracts audio, transcribes via `faster-whisper` (or matches provided transcript), computes best fuzzy alignment against the master narration timeline (`jovibe/teacher.py`), applies gentle speed clamping (`0.85x–1.20x`) + end-frame clone hold (`tpad`) if needed, and mutes clip audio (`-an`) so master narration plays seamlessly—or retains teacher clip audio when no external master voiceover is supplied.

---

## 5. Multi-Track Video Editing & 13-Transition Architecture

- **Constant-Memory Two-Stage Pipeline (`jovibe/editor.py`, `jovibe/transitions.py`):**
  - Every scene renders independently to a normalized intermediate H.264 segment (`yuv420p`, exact target resolution/fps, `-an`).
  - Adjacent hard cuts concatenate losslessly via FFmpeg `concat` demuxer (`-c:v copy`, `<100 MB` RAM).
  - Pairs joined by visual transitions (`cross_dissolve`, `wipe`, `zoom`, `iris`, `fade_to_black`, `fade_from_black`, `whip_pan`) render pairwise short bridge clips (`~0.25–0.8s`) using FFmpeg `xfade` or custom Python motion-blurred whip/iris frames, then concatenate cleanly—avoiding massive single-graph `filter_complex` OOM crashes on 10-minute videos!
  - **J-Cuts and L-Cuts:** Implemented cleanly by decoupling the visual timeline from the multi-track audio engine. An incoming scene's ambient/dialogue track starts `0.5–1.5s` *before* the video cut (J-cut), or the outgoing scene's audio extends `0.5–1.5s` *past* the video cut (L-cut) with smooth cosine crossfades.

---

## 6. Sound Design, Event Sync & Audio Mastering Architecture

- **Procedural Sound Synthesizer + Metadata Registry (`jovibe/sfx_synth.py`, `jovibe/audio.py`):**
  - Generates 100% original, royalty-free (`CC0-1.0` self-generated) WAV assets covering all **9 required categories**: Ambient (traffic, classroom, wind, rain, birds, room tone), Foley (footsteps, page turn, bag zip, coins, door, chair, pencil scribble), Whooshes, Risers, Impacts, UI sounds, Vehicle sounds (engine approach/pass-by, braking screech, horn, car door), Human cues (sigh, breath), and Musical accents + warm low-passed background score.
  - Every asset is indexed in `assets/sfx/library.json` with full licensing metadata (`name`, `category`, `description`, `duration`, `format`, `source`, `licence`, `attribution`, `tags`, `intended_use`).
- **Event-Driven Synchronization:** Animation actions (e.g., character `walk` footstrike frames, `vehicle_brake`, `door_close`, `page_turn`, `diagram_draw`, `callout_pop`) emit structured `AudioCue(time_sec, sound_id, gain_db, pan)` events directly into the audio timeline!
- **Mixing & Mastering:**
  - Multi-track float32 mixdown (`dialogue`, `music`, `ambient`, `foley`, `sfx`) with `O(N)` cumsum RMS sidechain ducking (keeps music/ambience `-14` to `-18 dB` beneath voice) and soft peak limiting.
  - Final EBU R128 mastering via FFmpeg `loudnorm=I=-14:TP=-1.0:LRA=9`, verifying no clipping (`max_volume <= -1.0 dB`) and checking mono-compatibility for phone speakers.

---

## 7. Export Presets & Direct Final Render Policy

Defined in `config/export_presets.json`. Once content and storyboard approvals are recorded, Mode C renders the final preset directly (no mandatory preview-first step) and runs mandatory internal QA (`ffprobe <= 600s`, codec/audio checks, and contact sheet):

| Preset | Resolution | Aspect | FPS | Video Codec / CRF | Audio | Default Use |
|---|---|---|---|---|---|---|
| `landscape_1080p` | `1920x1080` | `16:9` | `24` (or `30`) | `libx264` medium CRF 19 | AAC 192k 48kHz | **Default final YouTube / LearnItCurve export** |
| `landscape_720p_lowram` | `1280x720` | `16:9` | `24` (or `30`) | `libx264` veryfast CRF 21 | AAC 160k 44.1kHz | Low-RAM VPS / Termux final export |
| `vertical_social` | `1080x1920` | `9:16` | `24` (or `30`) | `libx264` medium CRF 19 | AAC 192k 48kHz | Reels / Shorts / TikTok |
| `square_social` | `1080x1080` | `1:1` | `24` (or `30`) | `libx264` medium CRF 19 | AAC 192k 48kHz | Instagram / LinkedIn feed |
| `preview_landscape` | `640x360` | `16:9` | `15` | `libx264` veryfast CRF 26 | AAC 128k | Optional diagnostic draft (not mandatory) |
| `preview_vertical` | `540x960` | `9:16` | `15` | `libx264` veryfast CRF 26 | AAC 128k | Optional vertical diagnostic draft |
| `preview_square` | `540x540` | `1:1` | `15` | `libx264` veryfast CRF 26 | AAC 128k | Optional square diagnostic draft |

---

## 8. Module Boundaries

```text
jovibe-video-studio/
├── jovibe/                  # Reusable Python package (independent, replaceable modules)
│   ├── __init__.py
│   ├── utils.py             # Env checks, disk checks, logging, FFmpeg/ffprobe wrappers, error types
│   ├── palettes.py          # Artistic color palettes (warm_earthy, whiteboard_clean, night_study, daylight_campus)
│   ├── animation.py         # Keyframes, easing, 12 animation principles, arcs, squash/stretch, secondary motion
│   ├── drawing.py           # Hand-drawn organic strokes, paper grain, radial lighting, shadows, p5.brush loader
│   ├── character.py         # Character sheets, hierarchical articulated 2D rigs, expressions, walk/run/sit/act cycles
│   ├── scene.py             # Multi-layer parallax backgrounds, vehicles, moving trees/clouds, lighting, props
│   ├── whiteboard.py        # Clean plain-whiteboard math + diagram + live marker renderer (watermark-free)
│   ├── camera.py            # Camera rig (pan, zoom, track, shot-size framing presets)
│   ├── storyboard.py        # Storyboard & shot-list schema, validation, approval gate, teacher-slot planner
│   ├── teacher.py           # Teacher clip audio extraction, Whisper transcription, fuzzy alignment & segmenting
│   ├── sfx_synth.py         # Procedural 9-category CC0 sound generator & metadata library builder
│   ├── audio.py             # Multi-track audio mixer, event sync, learning pauses, O(N) ducking, -14 LUFS master
│   ├── transitions.py       # All 13 scene transitions (FFmpeg xfade + custom whip/zoom/iris + J/L-cut metadata)
│   ├── editor.py            # Multi-track timeline assembly, trimming, overlays, captions, export presets
│   ├── render.py            # Preview/final frame renderer, streaming FFmpeg pipe, multi-scene batch orchestrator
│   └── qa.py                # Automated codec/sync/audio/gap verifier + contact-sheet visual QA generator
├── scripts/                 # Executable CLI entry points for AI agents and users
├── config/                  # Export presets, palettes, .env.example
├── templates/               # Project, storyboard, character, and timeline JSON templates
├── examples/                # Runnable demonstration projects (Tests A–E + 1-minute hybrid showcase)
├── tests/                   # Automated unittest/pytest suite
├── assets/                  # Bundled fonts, generated CC0 SFX library + metadata JSON
├── references/              # Modular sub-skill references (animation, editing, audio, whiteboard, teacher sync)
├── docs/                    # All 14 required engineering & production manuals
├── SKILL.md                 # Coordinator AI Agent Skill specification
└── README.md                # Quickstart & architecture overview
```
