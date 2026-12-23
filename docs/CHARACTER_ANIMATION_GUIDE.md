# Character Animation & Rigging Guide — Jovibe Video Studio

Jovibe Video Studio treats character animation as **physical, hierarchical, expressive acting**—never static cutouts or sliding geometric shapes.

---

## 1. Reusable Character Model Sheets (`characters/*.json`)

Every character is defined once in JSON and reused across all shots so proportions, skin tone, hair silhouette, clothing, and accessories stay 100% consistent.

```json
{
  "char_id": "tunde_student",
  "name": "Tunde",
  "height_px": 340.0,
  "skin": "#A45E3B",
  "skin_shadow": "#7E4326",
  "hair": "#211611",
  "hairstyle": "coils_short",
  "shirt": "#F4EEE3",
  "shirt_accent": "#C96A2B",
  "pants": "#2F3B4D",
  "shoes": "#2B211C",
  "backpack": "#394058",
  "has_backpack": true,
  "reference_image": "references/tunde_sheet.png",
  "proportions": {"head_scale": 1.0, "torso_width": 1.0, "limb_thickness": 1.0}
}
```

- **Supported hairstyles:** `coils_short`, `fade`, `braids`, `afro_puff`, `teacher_bun`.
- **Built-in presets (`jovibe/character.py`):** `tunde_student`, `amara_student`, `ada_teacher`.
- **Reference Image Rule:** When the user supplies a character reference image, store its path in `reference_image` and tune skin, hair, clothing, and proportions to match it as the visual source of truth.

---

## 2. Forward-Kinematic Articulated Skeleton

All limbs derive their world coordinates directly from parent joints using rounded tapered capsules (`draw_tapered_limb`), preventing detached elbows, floating shoulders, or broken silhouettes:

- **Root:** Ground contact plane `(x, ground_y)` → Pelvis `(hip_x, hip_y)` with double-frequency vertical bounce during walking/running.
- **Spine & Head:** `hip -> torso (lean + breathing lift) -> neck -> head (tilt + yaw -1..+1)`.
- **Arms:** `far/near shoulder -> upper_arm -> elbow -> forearm -> hand` (with optional held pencil in `sit_study` mode).
- **Legs:** `far/near hip -> thigh -> knee -> shin -> ankle/shoe` clamped cleanly to `ground_y`.
- **Secondary Motion:** Backpack lags behind torso lean/bob (`backpack_swing_deg`, `backpack_bob_y`) so weight feels physical.

---

## 3. Supported Character Actions & Facial Expressions

Specify timed action blocks inside each character's `"actions"` list:

| Action `type` | Key Parameters | Behavior |
|---|---|---|
| `stand` | `start`, `end`, `emotion`, `facing` | Alive idle with breathing wave & periodic natural blinks |
| `blink` | `start`, `end` | Explicit 2–3 frame intentional blink |
| `look_around` | `start`, `end` | Smooth gaze & head yaw sweep left/right with head tilt |
| `head_move` | `start`, `end`, `tilt`, `yaw`, `ease` | Expressive head turn/nod/tilt with smooth settle |
| `raise_arm` / `wave` / `point` | `start`, `end`, `arm_deg`, `elbow_deg` | Anticipation pullback → overshoot follow-through gesture |
| `walk` / `run` | `start`, `end`, `dx`, `step_hz`, `ease` | Grounded stride cycle, counterbalancing arms, hip bounce, backpack lag, **auto-emits footstep audio cues!** |
| `sit_study` | `start`, `end`, `holding_pencil` | Seated desk posture with subtle torso sway & writing hand motion |
| `react` | `start`, `end`, `emotion` | Fast 2–3 frame snap + squash/stretch + posture shift (`surprised`, `happy`, `proud`, `tired`, `worried`, `determined`, `focused`) |

### Applying the 12 Principles of Animation (`jovibe/animation.py`)
- **Anticipation:** `anticipation_pulse()` automatically adds a brief opposite pullback `0.16s` before `raise_arm`, `wave`, and `react`.
- **Follow-Through & Overlapping Action:** `ease_out_back` (`follow_through`) overshoots slightly and settles; `secondary_lag_sample()` delays backpack and head sway behind torso motion.
- **Squash & Stretch:** `squash_and_stretch(sy)` preserves volume (`sx = 1/sqrt(sy)`) during reactions and walking steps.
- **Blink Before Expression Change:** `CharacterRig.evaluate_pose()` automatically schedules a crisp 2-frame blink `0.05s` before every `emotion` change so facial transitions read like classic hand-drawn 2D animation!
- **Controlled Line Boil:** Set `"boil_cadence": 4` (6 fps subtle ink boil on 24 fps) for expressive hand-drawn warmth, or `0` for completely steady ink.
