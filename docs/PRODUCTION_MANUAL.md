# Jovibe Video Studio — Production Manual

This manual walks through the complete end-to-end production pipeline for creating single-scene animations, multi-scene narrative shorts, and 10-minute hybrid educational lessons (Teacher + 2D Animation + Plain Whiteboard).

---

## 1. Project Folder Layout

Every project created via `scripts/new_project.py <dir>` follows a portable, self-contained layout:

```text
my_video_project/
├── audio/              # Authoritative master narration (.wav/.mp3/.m4a) + custom SFX
├── teacher/            # Uploaded ~10s Google Flow / Veo teacher clips
├── animation/          # Optional pre-rendered or uploaded animation clips
├── characters/         # Reusable JSON character model sheets (+ optional reference PNGs)
├── images/             # User-uploaded photos/diagrams & images/generated/ (on-demand only)
├── script/             # storyboard.json, storyboard.md, master_transcript.json, pause_map.json, project_spec.json
├── references/         # Exam past questions (WAEC/JAMB), PDFs, style references
├── output/             # preview.mp4, final_video.mp4, *.timeline.json, *_qa_sheet.png
└── logs/               # Timestamped production logs
```

---

## 2. Hybrid 3-Mode Workflow (Master Audio + Teacher + 2D Animation + Whiteboard)

### Step A — Ingest Master Narration Audio
If you recorded or generated your own voiceover (e.g., 10-minute biology or math narration):

```bash
python3 scripts/ingest_audio.py \
  --audio ./projects/cells_lesson/audio/master_narration.wav \
  --out-dir ./projects/cells_lesson/script
```

This outputs:
- `script/master_transcript.json`: exact word-level timestamps (`start`, `end`, `word`).
- `script/silences.json`: natural sentence and breath pauses where silent learning pauses can be spliced cleanly.

If you want intentional silent learning pauses (e.g., 2.5s after a complex formula or 5s for a WAEC practice question), create `script/pauses_input.json` and re-run with `--pauses-json script/pauses_input.json` to generate `script/timeline_master_audio.wav` + `script/pause_map.json`.

### Step B — Plan Storyboard & Generate Teacher Scene Sheet
Author `script/storyboard.json` partitioning the narration into:
- `teacher` shots (~10s hooks, transitions, exam prompts, recaps)
- `cartoon_2d` shots (real-world stories, analogies, characters, vehicles, environments)
- `whiteboard` shots (diagrams, equations, labeled summaries on `#FCFBF7`)

Export the human-readable storyboard + Google Flow prompt sheet using Python:
```python
from jovibe.storyboard import Storyboard
sb = Storyboard.load("projects/cells_lesson/script/storyboard.json")
assert not sb.validate(), sb.validate()
open("projects/cells_lesson/script/storyboard.md", "w").write(sb.to_markdown())
```

### Step C — Match Uploaded Teacher Clips Automatically
After generating your ~10s teacher scenes in Google Flow / Veo and placing them in `teacher/`:

```bash
python3 scripts/match_teacher_clip.py \
  --teacher-clip ./projects/cells_lesson/teacher/shot_01_teacher.mp4 \
  --master-transcript ./projects/cells_lesson/script/master_transcript.json \
  --out-json ./projects/cells_lesson/script/teacher_match_01.json
```

The matcher extracts audio from the teacher MP4, transcribes what the teacher speaks, finds the matching span in `master_transcript.json`, and computes the exact `master_start_sec`, `master_end_sec`, and safe `recommended_speed` (`0.85x–1.20x`). If you haven't uploaded a Flow clip yet, Jovibe renders an animated Studio Teacher Presenter preview in that slot automatically so you can review pacing immediately!

### Step D — Preview Render & Visual QA (Mandatory Before Final 1080p)
Always render with a preview preset first (`preview_landscape`, `preview_vertical`, or `preview_square`):

```bash
python3 scripts/produce_video.py \
  --spec ./projects/cells_lesson/script/project_spec.json \
  --out ./projects/cells_lesson/output/preview.mp4 \
  --preset preview_landscape
```

Inspect `output/preview_qa_sheet.png` visually. Check:
- Characters have connected joints, expressive faces, and readable silhouettes.
- Whiteboard boards are uncluttered, high contrast, and free of any watermarks/badges.
- Captions never collide with faces or equations.
- Audio events match visible motion.

### Step E — Approve & Render Final Export
Set `"approved": true` in `project_spec.json` and export in your target delivery format:

```bash
# Desktop / YouTube Full HD 1080p:
python3 scripts/produce_video.py --spec script/project_spec.json --out output/final_1080p.mp4 --preset landscape_1080p

# Low-RAM Termux / Android 720p:
python3 scripts/produce_video.py --spec script/project_spec.json --out output/final_720p.mp4 --preset landscape_720p_lowram

# Vertical Social (Reels / Shorts / TikTok):
python3 scripts/produce_video.py --spec script/project_spec.json --out output/final_vertical.mp4 --preset vertical_social
```

---

## 3. Optional On-Demand AI Image Generation
Never generate AI raster images automatically. Only when explicitly requested with a user-approved prompt:
```bash
python3 scripts/generate_image_on_demand.py \
  --prompt "Warm watercolor botanical cross-section of a leaf, clean cream background, zero text" \
  --out ./projects/cells_lesson/images/generated/leaf_ref.png \
  --aspect 16:9 \
  --confirm-user-requested
```
