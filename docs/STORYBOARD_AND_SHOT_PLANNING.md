# Storyboard & Shot Planning Guide — Jovibe Video Studio

Never jump directly from a story idea to rendering full-resolution video. Plan every shot in `script/storyboard.json` first and review `script/storyboard.md` before final encoding.

---

## 1. Required Shot Metadata (`jovibe/storyboard.py`)

Every shot entry records **16 structured production fields**:

| Field | Example | Purpose |
|---|---|---|
| `shot_id` | `"shot_02_bus_stop"` | Unique stable identifier |
| `duration` | `8.5` | Planned duration in seconds |
| `scene_mode` | `"cartoon_2d"` / `"whiteboard"` / `"teacher"` | Selects studio engine |
| `location` | `"Lagos Morning Bus Stop"` | Environment anchor |
| `time_of_day` | `"morning"` / `"night"` | Palette & sky lighting |
| `camera_angle` | `"eye_level"` / `"low_angle"` / `"straight_on"` | Psychological power/framing |
| `shot_size` | `"wide"`, `"medium"`, `"close_up"`, `"extreme_close_up"`, `"over_the_shoulder"`, `"establishing"`, `"insert"`, `"tracking"` | Controls camera zoom & emotional intimacy |
| `character_position` | `"left_third_walking_right"` | Screen direction & rule-of-thirds staging |
| `character_action` | `"walks to stop, raises hand to flag Danfo bus"` | Concrete physical acting verb |
| `facial_expression` | `"determined"` | Visual emotional anchor |
| `emotional_intention` | `"quiet perseverance despite early-morning rush"` | Guides pacing, music & shot choice |
| `background_movement` | `"drifting clouds, swaying trees, approaching yellow bus"` | Ensures living frame |
| `props` | `["backpack", "bus_stop_sign", "danfo_bus"]` | Grounded physical world details |
| `lighting` | `"golden morning backlight"` | Mood & contrast |
| `transition_in` / `transition_out` | `"j_cut"` -> `"whip_pan"` | Editorial continuity |
| `audio_cues` | `[{"time_sec": 0.0, "sound_id": "ambient_lagos_traffic"}]` | Sound-design plan |

---

## 2. Why Shot Selection Matters (Visual Storytelling)

Choose shot size for **emotional and pedagogical clarity**, not random variety:

- **Establishing / Wide Shot (`1.00–1.08×`):** Orients the viewer in a new place (e.g., Lagos street at sunrise before Tunde steps into frame).
- **Medium Shot (`1.12–1.22×`):** Best for teacher hooks, character dialogue, and body language (gestures + facial expression together).
- **Close-Up (`1.38–1.52×`):** Captures emotional shifts—a tired blink at midnight, a sudden smile of understanding.
- **Insert / Extreme Close-Up (`1.42–1.80×`):** Communicates story subtext without narration (e.g., a student's hand counting coins or sketching a key formula in a notebook).
- **Over-the-Shoulder (`1.25–1.35×`):** Connects the character's point of view to the bus arriving or the diagram on a board.
- **Static (`1.00×`):** Mandatory for `whiteboard` math/diagram holds so students read cleanly with zero motion fatigue.

---

## 3. Hybrid Teacher Scene Sheet (Google Flow / Veo)

For 10-minute educational lessons, reserve 4–6 **~10-second `teacher` shots** (opening hook, major section pivots, WAEC/JAMB question setup, closing recap). Calling `Storyboard.to_markdown()` automatically outputs a dedicated **Google Flow / Veo Teacher Scene Sheet** listing exact timestamps, spoken lines, expected upload filename (`teacher/shot_XX.mp4`), and a ready-to-paste visual prompt.

---

## 4. Approval Gate

`Storyboard.validate(require_approved=True)` and `scripts/produce_video.py` enforce `approved: true` before full-resolution final renders (`landscape_1080p`, `vertical_social`, `square_social`), while always allowing fast preview renders (`preview_*`) during iteration.
