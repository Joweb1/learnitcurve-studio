# Storyboard & Dynamic Shot Planning Guide — LearnItCurve Studio

In **Mode B (Video Planning)**, convert the approved Mode A lesson content into `script/storyboard.json` and export a readable Markdown review table (`script/storyboard.md`) via `Storyboard.to_markdown()` before any Mode C video production begins.

---

## 1. Dynamic Scene Planning & Strict 10-Minute Ceiling

- **Dynamic Scene Count:** Determine the exact number of scenes naturally from the lesson's explanations, examples, and visual shifts. Never force an artificial fixed scene count.
- **Duration Policy:** Total storyboard duration must **never exceed `600.0` seconds (10 minutes)** (`MAX_VIDEO_DURATION_SEC`). There is **no fixed minimum**—short lessons stay concise (e.g., 30s, 3 min, 4 min) and never pad out time. If a topic requires more than 10 minutes to teach well, recommend splitting it into separate subtopics.
- **Narration Consistency:** Every scene's `dialogue_excerpt` (assigned narration) must match the continuous `master_narration` cleanly, verified by `Storyboard.validate()`.

---

## 2. Structured Shot Fields (`jovibe/storyboard.py`)

Each `ShotPlan` records full production intent:

| Field | Example | Purpose |
|---|---|---|
| `shot_id` | `"scene_02_substitution"` | Unique stable identifier |
| `duration` | `8.5` | Planned duration in seconds (`> 0.1s`) |
| `scene_mode` | `"whiteboard"` / `"teacher"` / `"still_image"` / `"cartoon_2d"` / `"uploaded_clip"` | Selects studio engine |
| `dialogue_excerpt` | `"Substitute x = 5 minus y into equation two."` | Exact narration assigned to this scene |
| `visual_description` | `"Plain whiteboard showing step-by-step substitution"` | High-level visual goal |
| `whiteboard_instructions` | `"Write (1) and (2) first; highlight y term in blue"` | Step-by-step board progression |
| `cartoon_instructions` | `""` | Optional 2D animation instructions (only when enabled) |
| `required_assets` | `["built-in whiteboard"]` or `["teacher/intro.mp4"]` | Tracks required external assets |
| `teacher_flow_prompt` | `None` or Google Flow prompt | Optional prompt when teacher footage is planned |
| `supporting_image_prompt` | `None` or image prompt | Optional prompt when user opts into images |
| `audio_instructions` | `"Voice only; 1.5s silent learning pause after step 2"` | Enforces audio focus rules |
| `shot_size` & `camera_angle` | `"static"` / `"medium"` / `"close_up"` | Framing and visual intimacy |
| `transition_in` / `transition_out` | `"hard_cut"` -> `"hard_cut"` | Editorial continuity (hard cuts default) |

---

## 3. Optional Teacher Footage Sheet (Dynamic 0..N Clips)

Teacher footage is completely optional. Do **not** mandate a fixed count of 4 or 5 teacher scenes. Whenever teacher scenes are included in a storyboard:
- Ask the user for the **teacher's name** (never hardcode a teacher identity).
- Calling `Storyboard.to_markdown()` automatically outputs an **Optional Teacher Footage Requirements** section listing each planned clip's timestamps, exact spoken lines, upload path (`teacher/<shot_id>.mp4`), and footage prompt.
- Verify exact word-for-word parity against the master narration using `verify_teacher_dialogue_parity()`.

---

## 4. Approval Gate

Both `Storyboard.validate(require_approved=True)` and `scripts/produce_video.py` enforce explicit approval (`approved: true` plus `project_state.json` Mode C authorization when present) before final video rendering begins—with **no mandatory preview-first step** and **no `--force-unapproved` bypass**.
