# Troubleshooting Guide — LearnItCurve Studio

Practical diagnosis and fixes for approval gates, missing assets, duration validation, interrupted VPS renders, FFmpeg, audio, and ARM64 issues.

---

## 1. Missing FFmpeg or Python Dependencies
- **Symptom:** `EnvironmentErrorJovibe: FFmpeg and ffprobe are required on PATH.`
- **Fix:** Run `sudo apt-get install -y ffmpeg` (Ubuntu) or `pkg install ffmpeg` (Termux), then re-run `python3 scripts/check_env.py`.

## 2. Unapproved Project Spec or Unsatisfied Mode C Gates
- **Symptom:** `ConfigValidationError: Project spec is not approved` or `Project state is not authorized for Mode C production`.
- **Cause:** Intentional approval gate enforcing Mode A (content approval) → Mode B (storyboard approval) → explicit Mode C production authorization. There is intentionally **no `--force-unapproved` bypass**.
- **Fix:** Review and obtain explicit user approval in conversation, update `project_state.json` via `approve_content()` → `approve_storyboard()` → `authorize_production()`, and set `"approved": true` in `project_spec.json`.

## 3. Video Exceeds 10-Minute (600s) Maximum Duration
- **Symptom:** `ConfigValidationError` before rendering or `qa.py` failure `Rendered video duration (...) exceeds strict 10-minute maximum (600s)`.
- **Fix:** Do not silently delete important educational explanations. Inform the user and recommend splitting the lesson into two focused subtopics/lessons, then revise the storyboard and re-approve.

## 4. Missing Required Production Assets
- **Symptom:** `MediaError: Missing required production asset(s): ...`.
- **Cause:** A referenced `master_audio`, `clip_path`, `image_path`, `background_image`, or `p5_plate` does not exist on disk.
- **Fix:** Never invent replacement assets silently. Report the exact missing file(s) to the user so they can upload them, or explicitly update the approved storyboard to use the built-in whiteboard/drawing fallback.

## 5. Interrupted VPS Render Recovery
- **Symptom:** A long Mode C render stopped mid-way due to timeout, disconnect, or signal.
- **Fix:** Completed segments are preserved inside `output/.work_<stem>/` and tracked in `project_state.json -> render_progress`. Simply re-run the exact same `scripts/produce_video.py` command (resume is enabled by default) to skip verified finished scenes and complete the render. Pass `--no-resume` only if you want a clean rebuild from scratch.

## 6. `faster-whisper` Fails with PyAV `metadata_errors`
- **Symptom:** `TypeError: open() got an unexpected keyword argument 'metadata_errors'`.
- **Cause:** Upstream PyAV mismatch inside `faster_whisper.audio.decode_audio()`.
- **Fix:** Already mitigated in `jovibe/teacher.py` — `decode_audio_16k_mono_float32()` decodes media via FFmpeg directly into a NumPy float32 array before calling `WhisperModel.transcribe()`.

## 7. Gemini TTS Missing API Key or Speaks Director Notes
- **Symptom:** `RuntimeError: GEMINI_API_KEY is not set` or voice reads style instructions aloud.
- **Fix:** Antigravity's conversational auth is separate from Google AI Studio TTS. Only set `GEMINI_API_KEY` in `.env` if the user selects Gemini TTS narration (otherwise use uploaded master narration). Always use `jovibe.audio.synthesize_narration_gemini()`, which puts spoken text in `parts[].text` and accent/delivery strictly in `parts[].speechMetadata.style`.

## 8. Out-of-Memory (OOM) on Low-RAM VPS / ARM64 / Termux
- **Symptom:** Python or FFmpeg killed (`exit -9`).
- **Fix:** Switch preset to `--preset landscape_720p_lowram` (`1280x720`, `supersample=1`, `-threads 2`) and remove stale `.work_*` folders from completed projects.

## 9. Inspecting Production Logs
Every run of `scripts/produce_video.py` writes a timestamped log beside the output MP4 (`<output_stem>_production.log`). Inspect it first when diagnosing scene failures.
