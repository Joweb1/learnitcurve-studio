# Scene Transitions Reference — Jovibe Video Studio

All **13 transitions** implemented in `jovibe/transitions.py`. **Editorial Golden Rule:** Hard cuts are the default (`80%+` of edits). Use stylized transitions only when narratively or pedagogically motivated.

---

## Complete 13-Transition Matrix

| # | Key | What It Does | When & Why to Use | When NOT to Use | Audio Support | Motion Match |
|---|---|---|---|---|---|---|
| 1 | `hard_cut` | Instant frame cut from Shot A to Shot B | Default cut for most shot changes; invisible and energetic | Long reflective time skips | Optional | No |
| 2 | `match_cut` | Hard cut aligning shape/composition across shots | Linking a real-world circle/prop to a diagram or new world | Unrelated compositions | Optional | **Yes** |
| 3 | `cut_on_action` | Cuts mid-gesture/step into a closer or wider angle | Seamless angle change during walking, waving, or door opening | Motionless static holds | Recommended | **Yes** |
| 4 | `cross_dissolve` | Smooth opacity blend (`xfade=dissolve`, `0.55s`) | Passage of time, memories, gentle recap entry | Rapid action or every shot | Optional | No |
| 5 | `fade_to_black` | Darkens ending of shot to black (`fade=t=out`) | Act endings, emotional closure, final sign-off | Mid-sentence or linked steps | Optional | No |
| 6 | `fade_from_black` | Reveals opening shot from black (`fade=t=in`) | Opening scene or new act after fade to black | Mid-lesson cuts | Optional | No |
| 7 | `j_cut` | Shot B's audio starts `0.5–1.5s` BEFORE video cut | Introducing Lagos street traffic/bus or teacher voice before cutting in | Shock reveals needing simultaneous hit | **Required** | No |
| 8 | `l_cut` | Shot A's audio continues `0.5–1.5s` AFTER video cut | Letting teacher/ambient tone linger over fresh whiteboard or reaction | Immediate switch to quiet new speaker | **Required** | No |
| 9 | `whip_pan` | Rapid 4–6 frame lateral sweep (`xfade=smoothleft`, `0.25s`) | High-energy location jump or cartoon → whiteboard pivot | Quiet/somber beats; never >2/min | **Required (`whoosh_whip_pan`)** | **Yes** |
| 10 | `wipe` | Clean directional wipe (`xfade=wipeleft`, `0.35s`) | Clearing one whiteboard topic into the next | Realistic dramatic acting | Recommended (`whoosh_soft_transition`) | No |
| 11 | `smash_cut` | Abrupt quiet↔loud contrast cut | Deliberate surprise, alarm wake-up, comic contrast | Routine teaching edits | **Required (`impact_cinematic_thump`)** | No |
| 12 | `zoom_transition` | Rapid center push-in (`xfade=zoomin`, `0.35s`) | Diving from real world into a notebook/cell diagram | No clear focal anchor | Recommended (`whoosh_soft_transition`) | **Yes** |
| 13 | `iris` | Circular aperture reveal (`xfade=circleopen`, `0.45s`) | Classic 2D cartoon spotlight bookends | Formal exam math drills | Optional | No |

---

## Usage in `project_spec.json`

```json
{
  "scene_id": "scene_02_bus_stop",
  "transition_in": "j_cut",
  "audio_lead_sec": 0.9,
  "ambient_bed": "ambient_lagos_traffic",
  "transition_out": "whip_pan"
}
```
