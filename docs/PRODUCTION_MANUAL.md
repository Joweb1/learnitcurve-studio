# LearnItCurve Studio — Production Manual

This manual walks through the complete conversational, remotely operated three-mode educational video-production workflow (**Mode A: Content Development → Mode B: Video Planning → Mode C: Video Production + Mandatory Internal QA**) powered directly by the authenticated Antigravity CLI agent on a VPS or Ubuntu host.

---

## 1. Project Workspace Layout

Every project created via `scripts/new_project.py <dir>` starts in **Mode A (`content_development`)** with persistent state and revision recovery:

```text
my_lesson_project/
├── project_state.json  # Persistent conversational state, approvals, decisions, checkpoints, QA
├── revisions/          # Immutable rev_XXXX.json snapshots archived before overwriting approved state
├── sources/            # Teacher-supplied lesson notes, PDF, TXT, DOCX, images, audio, video
├── audio/              # Authoritative uploaded master narration or optional Gemini TTS WAV
├── teacher/            # Optional uploaded teacher clips (dynamic count 0..N)
├── animation/          # Optional external animation clips
├── characters/         # Optional reusable character rigs (used only when cartoon_2d is enabled)
├── images/             # Optional user-uploaded or user-approved generated supporting images
├── script/             # storyboard.json, storyboard.md, master_transcript.json, pause_map.json, project_spec.json
├── references/         # Verifiable past exam references (JAMB -> WAEC) & research notes
├── output/             # Final MP4, *.timeline.json, *_qa_sheet.png, *_production.log
└── logs/               # Timestamped production logs
```

---

## 2. Three-Mode Conversational Workflow

### Mode A — Content Development (Default)
1. Initialize and inspect the project workspace:
   ```bash
   python3 scripts/check_env.py
   python3 scripts/new_project.py ./projects/my_lesson --title "Simultaneous Equations" --subject "Mathematics"
   python3 scripts/inspect_project.py ./projects/my_lesson
   ```
2. Analyze all teacher-supplied files in `sources/`, preserve the teacher's educational intent, and clearly separate user-supplied facts (`source_materials`) from externally researched information (`researched_information`).
3. Include at least ONE authentic, verifiable past exam question (**JAMB first → WAEC second**; no automatic NECO fallback; never fabricate exam years or question numbers).
4. Iterate conversationally until the user explicitly approves the lesson content (`state.approve_content(...)` → `state.enter_video_planning(...)`).

### Mode B — Video Planning (Dynamic Storyboard)
1. Convert approved content into `script/storyboard.json` and export a readable Markdown review table (`script/storyboard.md`) via `Storyboard.to_markdown()`:
   - **Dynamic scene count** determined naturally by lesson content (no fixed ~40-scene mandate).
   - **Strict duration ceiling:** `<= 600.0s` (10 minutes) with **no fixed minimum** (short lessons stay concise; oversized topics are recommended for splitting).
   - Every scene maps exact assigned narration, visual mode, visual description, required assets, audio instructions, and transitions.
2. Resolve optional production asset decisions:
   - **Narration:** Uploaded authoritative master audio (`scripts/ingest_audio.py`) OR optional Gemini TTS (`jovibe.audio.synthesize_narration_gemini` via `.env` `GEMINI_API_KEY` — separate from Antigravity auth).
   - **Teacher Footage (Optional, Dynamic 0..N):** Only request clips if needed; use the user-supplied teacher name; verify exact word-for-word parity via `verify_teacher_dialogue_parity()`; match uploaded clips via `scripts/match_teacher_clip.py` and mute clip audio (`-an`) in final render.
   - **Supporting Images (Optional):** Use uploaded images or on-demand generation (`scripts/generate_image_on_demand.py --confirm-user-requested`) if opted in; otherwise fall back seamlessly to the whiteboard & procedural drawing engine.
   - **Cartoon 2D Animation (Optional):** Enable only when storytelling improves comprehension; if disabled (`"use_cartoon_animation": false`), use whiteboard, drawing, teacher, or still-image modes.
3. Wait for explicit storyboard approval (`state.approve_storyboard(...)`).

### Mode C — Video Production (Direct Final Render + Mandatory Internal QA)
Once content is approved, storyboard is approved, all required assets are collected, and explicit final production authorization is recorded (`state.authorize_production(...)`):

```bash
# Direct Full HD 1080p Final Render (default — no mandatory preview step):
python3 scripts/produce_video.py \
  --spec ./projects/my_lesson/script/project_spec.json \
  --out ./projects/my_lesson/output/my_lesson_final.mp4 \
  --project-dir ./projects/my_lesson \
  --preset landscape_1080p

# Low-RAM VPS / ARM64 / Termux 720p Final Render:
python3 scripts/produce_video.py \
  --spec ./projects/my_lesson/script/project_spec.json \
  --out ./projects/my_lesson/output/my_lesson_720p.mp4 \
  --project-dir ./projects/my_lesson \
  --preset landscape_720p_lowram
```

**Built-In Safety, Recovery & Internal QA:**
- **No `--force-unapproved` bypass:** Unapproved specs, missing assets, disabled `cartoon_2d` scenes, or specs > 600 seconds are rejected before rendering starts.
- **Interrupted Render Recovery (`--resume`, enabled by default):** Completed segments in `.work_<stem>/` are checkpointed in `project_state.json` and reused automatically on retry after a VPS disconnect or crash.
- **Mandatory Internal QA:** `verify_video_export(..., max_duration_sec=600.0)` validates H.264/yuv420p, resolution, FPS, AAC audio peaks/RMS, AND actual `ffprobe` duration `<= 600s`, followed by `*_qa_sheet.png` contact-sheet inspection.

---

## 3. Optional On-Demand AI Image Generation
Never generate AI raster images automatically. Only when the user selects image generation and approves the prompt:
```bash
python3 scripts/generate_image_on_demand.py \
  --prompt "Clean educational botanical cross-section of a leaf on cream paper, zero text" \
  --out ./projects/my_lesson/images/generated/leaf_ref.png \
  --aspect 16:9 \
  --confirm-user-requested
```
