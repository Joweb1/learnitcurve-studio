# Optional Teacher Footage & Master Audio Synchronization Workflow

Use this reference whenever a lesson combines **optional uploaded Teacher footage** (any dynamic count `0..N`, e.g., clips from Google Flow / Veo or camera recordings) with **Plain Whiteboard**, **Supporting Images**, or **Optional 2D Cartoon Animation** locked to an authoritative master narration track.

> Teacher footage is completely optional. Do NOT force a fixed number of teacher scenes (such as 4 or 5 clips). Determine the right number of teacher appearances from the lesson structure and user preferences.

## Step 1: Ingest Authoritative Master Narration
Whether the user uploads a pre-recorded narration (Option B) or generates one via optional Gemini TTS (Option A):
```bash
python3 scripts/ingest_audio.py \
  --audio projects/<slug>/audio/master.wav \
  --out-dir projects/<slug>/script
```
- Preserves 100% of spoken narration at `1.0x` natural speed.
- Optionally pass `--pauses-json script/pauses_input.json` to splice lossless silent learning pauses (`pause_map.json`) at natural breath boundaries for worked math steps or student practice prompts.

## Step 2: Plan Dynamic Teacher Slots (Only If Requested)
- Mark teacher scenes naturally in the Mode B storyboard table (`Storyboard.to_markdown()`).
- Always ask the user for the **teacher's name** when writing Google Flow / footage prompts (never hardcode a teacher identity).
- Verify exact word-for-word parity between every teacher clip's spoken lines and the continuous master narration using `verify_teacher_dialogue_parity(master_narration, teacher_scenes)`.
- Wait for the user to upload the required clips into `projects/<slug>/teacher/` before Mode C production. Never silently replace missing teacher footage.

## Step 3: Transcribe & Auto-Map Uploaded Teacher Clips
Once the user uploads their teacher clips into `projects/<slug>/teacher/` (any filenames, any count `1..N`):
```bash
python3 scripts/match_teacher_clip.py \
  --teacher-dir projects/<slug>/teacher/ \
  --master-transcript projects/<slug>/script/master_transcript.json \
  --pause-map projects/<slug>/script/pause_map.json \
  --out-json projects/<slug>/script/teacher_mapping.json
```
- Extracts audio from each uploaded clip, transcribes spoken words, matches each clip to its chronological `[timeline_start_sec, timeline_end_sec]` slot, and computes safe playback speed clamping (`0.85x–1.20x`).
- In `project_spec.json`, map each teacher clip with `"mute_audio": true` (`-an`) so the continuous master narration remains the single authoritative voice track.
- **Audio Focus Rule:** Zero background music, zero ambient beds, and zero transition SFX on `teacher` and `whiteboard` scenes.
