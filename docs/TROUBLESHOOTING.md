# Troubleshooting Guide — Jovibe Video Studio

Practical diagnosis and fixes for common rendering, FFmpeg, audio, and ARM64 issues.

---

## 1. Missing FFmpeg or Python Dependencies
- **Symptom:** `EnvironmentErrorJovibe: FFmpeg and ffprobe are required on PATH.`
- **Fix:** Run `sudo apt-get install -y ffmpeg` (Ubuntu) or `pkg install ffmpeg` (Termux), then re-run `python3 scripts/check_env.py`.

## 2. `approved=false` Blocks Final 1080p Render
- **Symptom:** `ConfigValidationError: Project spec has approved=false.`
- **Cause:** Intentional safety gate preventing expensive 1080p renders before storyboard/preview review.
- **Fix:** Render with `--preset preview_landscape`, inspect `*_qa_sheet.png`, set `"approved": true` in your JSON spec (or pass `--force-unapproved` when running automated pipelines).

## 3. `faster-whisper` Fails with PyAV `metadata_errors`
- **Symptom:** `TypeError: open() got an unexpected keyword argument 'metadata_errors'`.
- **Cause:** Upstream PyAV mismatch inside `faster_whisper.audio.decode_audio()`.
- **Fix:** Already mitigated in `jovibe/teacher.py` — `decode_audio_16k_mono_float32()` decodes media via FFmpeg directly into a NumPy float32 array before calling `WhisperModel.transcribe()`.

## 4. Gemini 3.8 Flash TTS Speaks Director Instructions Aloud
- **Symptom:** Synthesized voice reads accent/style notes verbatim.
- **Cause:** Placing delivery instructions in `parts[].text` instead of `parts[].speechMetadata.style`.
- **Fix:** Use `jovibe.audio.synthesize_narration_gemini()`, which places ONLY spoken text + `<short pause>` in `parts[].text` and accent/tone strictly in `speechMetadata.style`.

## 5. Audio/Video Duration Mismatch or Drift
- **Symptom:** `qa.py` reports `Audio/video duration mismatch > 0.6s`.
- **Fix:** Check transition overlaps (`cross_dissolve`, `whip_pan`, `wipe`) — `produce_video.py` automatically computes exact post-transition total duration via `ffprobe` before creating `AudioMixer(duration_sec=total_dur)`. If manually invoking `mux_final_mp4`, pass an audio WAV matching the assembled video duration.

## 6. Out-of-Memory (OOM) on Android / Termux During 1080p Render
- **Symptom:** Python or FFmpeg killed (`exit -9`).
- **Fix:** Switch preset to `--preset landscape_720p_lowram` (`1280x720`, `supersample=1`, `-threads 2`) and ensure no stale `.work_*` directories are consuming disk space.

## 7. Inspecting Production Logs
Every run of `scripts/produce_video.py` writes a timestamped log beside the output MP4 (`<output_stem>_production.log`). Inspect it first when diagnosing scene failures.
