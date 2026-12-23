# Learnitcurve Studio Plugin Rules

When the user asks to create, script, plan, sync, edit, or render an educational lesson or video with **Learnitcurve Studio**:

1. **Activate `learnitcurve-studio` skill** (`skills/learnitcurve-studio/SKILL.md`; studio scripts/engine live at the plugin root containing `scripts/`, `jovibe/`, `studio/`, `references/`, `config/`, and `assets/`).
2. **Follow the LearnItCurve Educational Video Content Creation Standard** (`references/learnitcurve_content_standard.md`):
   - Always present the complete **11-item Review Package** (5–10 min lesson, ~40 visual scenes, **exactly 5 × 10-second Google Flow teacher clips** verified word-for-word against the continuous master narration via `verify_teacher_dialogue_parity()`, mandatory authentic **JAMB → WAEC → NECO** past exam question, supporting image prompts, whiteboard instructions, worked answers) and **wait for explicit user approval** before video production.
3. **Strict Audio Focus Discipline:**
   - `teacher` & `whiteboard` scenes: **ZERO background music**, **ZERO writing/marker SFX**, **ZERO transition sounds**. Use subtle silent learning pauses (`pause_map.json`) on whiteboard steps & practice questions.
   - `cartoon_2d` animated story scenes: Use selectively only when storytelling/real-world scenarios genuinely aid comprehension (or when explicitly requested); background music, ambience, foley, and transition SFX play **ONLY** here.
4. **User Asset Priority & Teacher Audio Muting:**
   - Run `python3 scripts/inspect_project.py <project>` first. Mute source audio (`-an`) on uploaded teacher/video clips after extracting speech to align timestamps via `scripts/match_teacher_clip.py --teacher-dir ... --pause-map ...`.
5. **Strict On-Demand AI Image Generation & Secret Hygiene:**
   - Never auto-generate AI images; only run `scripts/generate_image_on_demand.py --confirm-user-requested` when explicitly instructed with an approved prompt. Read `GEMINI_API_KEY` only from `.env`; never print or commit secrets.
