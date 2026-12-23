# Hybrid Teacher Clip + Master Audio Synchronization Workflow

Use this reference whenever producing a 3-mode educational video (e.g., 5–10+ minute lesson) combining **externally generated ~10-second Teacher clips (Google Flow / Veo)**, **2D Hand-Drawn Animated scenes**, and **Plain Whiteboard scenes** locked to a user-uploaded master audio narration.

## Step 1: Transcribe & Silence-Map User Master Audio
```bash
python3 scripts/ingest_audio.py \
  --audio projects/<slug>/audio/master.wav \
  --out-dir projects/<slug>/script
```
- Preserves 100% of spoken words at `1.0x` natural speed.
- Optionally pass `--pauses-json script/pauses_input.json` to splice lossless silent learning pauses at natural breath boundaries (`pause_map.json`).

## Step 2: Follow User Content Guide & Mark ~4 Teacher Slots (~10s Each)
- Inspect any Content Guide in `references/` or `script/direction.md` that marks where the ~4 × 10-second teacher scenes appear across the lesson (e.g., hook, mid-lesson pivot, practice prompt, closing recap).
- Export `storyboard.md` with exact spoken lines + ready-to-use Google Flow prompts for each slot.

## Step 3: Batch-Transcribe & Auto-Map All Uploaded Teacher Clips
Once the user places all ~4 downloaded Google Flow clips in `projects/<slug>/teacher/` (any filenames):
```bash
python3 scripts/match_teacher_clip.py \
  --teacher-dir projects/<slug>/teacher/ \
  --master-transcript projects/<slug>/script/master_transcript.json \
  --out-json projects/<slug>/script/teacher_mapping.json
```
- Automatically extracts audio from **every** clip in `teacher/`, transcribes what the teacher speaks, matches each video to its exact `[master_start_sec, master_end_sec]` scene slot in chronological order, and computes safe `recommended_speed` (`0.85x–1.20x`).
- In `project_spec.json`, map each clip with `"mute_audio": true` (`-an`) so the authoritative master narration plays seamlessly across the entire lesson.
- **Audio Focus Rule:** Never play background music during `teacher` scenes (or `whiteboard` scenes)—reserve background music and ambient soundscapes strictly for `cartoon_2d` animated storytelling scenes!
