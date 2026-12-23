# Video Editing & Multi-Track Timeline Guide — Jovibe Video Studio

Jovibe's modular editing engine (`jovibe/editor.py`) separates **project timeline data** from **FFmpeg execution**, allowing programmatic multi-track editing today while staying cleanly extensible for a future interactive web/GUI editor.

---

## 1. Multi-Track Timeline Architecture

Every project supports **9 dedicated tracks** with arbitrary overlaps and explicit `start_time`, `end_time`, `duration`, `position`, and `properties`:

1. `video` — Primary rendered scenes (`cartoon_2d`, `whiteboard`, `teacher`, `uploaded_clip`)
2. `animation` — Supplementary animated clips or overlays
3. `image` — Still illustrations, uploaded diagrams, or picture-in-picture PNG overlays
4. `dialogue` — Authoritative master narration or voiceover stem
5. `music` — Background score stem (auto-ducked beneath `dialogue`)
6. `ambient` — Environmental beds (supports J-cut leads & L-cut trails)
7. `foley` — Physical action sounds attached to character/object frames
8. `sfx` — Whooshes, risers, impacts, UI chimes, vehicle sounds
9. `captions` — Timed subtitle entries with active-word highlighting

Saved automatically alongside every export as `<output>.timeline.json`.

---

## 2. Constant-Memory Two-Stage Assembly (Termux / Low-RAM Safe)

A multi-scene lesson up to 10 minutes may contain many scenes depending on topic depth. Feeding dozens of scenes into a single FFmpeg `filter_complex` graph exhausts RAM on low-RAM VPS hosts or Android/Termux. LearnItCurve Studio avoids this via **pairwise constant-memory assembly**:

1. Every scene renders independently to a normalized `H.264 / yuv420p / -an` intermediate segment (`work_dir/seg_XX.mp4`), enabling automatic `--resume` recovery if interrupted.
2. Adjacent **hard cuts** join via FFmpeg's `concat` demuxer with `-c:v copy` (zero re-encoding, `<60 MB` RAM).
3. Pairs joined by visual transitions (`cross_dissolve`, `whip_pan`, `wipe`, `zoom_transition`, `iris`, `fade_to_black`) invoke FFmpeg `xfade` on **only two clips at a time**, keeping peak memory low and predictable.
4. Mastered audio (`master_mix_final.wav`) muxes in a single final `-c:v copy -c:a aac -movflags +faststart` pass.
5. Previous final renders are automatically backed up as `final_video_prev_<YYYYMMDD_HHMMSS>.mp4`.

---

## 3. Programmatic Editing Operations (`VideoEditor`)

```python
from jovibe.editor import VideoEditor

ed = VideoEditor("landscape_1080p")

# Trim, speed-adjust, crop, and subtly warm-grade an uploaded clip
ed.trim_and_normalize_clip(
    "raw/campus_broll.mp4",
    "work/broll_norm.mp4",
    start_sec=2.0,
    duration_sec=5.5,
    speed=1.05,
    contrast=1.06,
    saturation=1.08,
    mute_audio=True,
)

# Composite an RGBA PNG graphic overlay between t=1.0s and t=4.5s
ed.overlay_image("work/broll_norm.mp4", "images/callout.png", "work/broll_ov.mp4", x=120, y=80, start_sec=1.0, end_sec=4.5)
```

---

## 4. Export Presets (`config/export_presets.json`)

| Preset Name | Resolution | Aspect | FPS | Use Case |
|---|---|---|---|---|
| `landscape_1080p` | `1920x1080` | `16:9` | `24` (or `--fps 30`) | **Default final YouTube / LearnItCurve export** |
| `landscape_720p_lowram` | `1280x720` | `16:9` | `24` (or `--fps 30`) | Final low-RAM VPS / ARM64 / Termux export |
| `vertical_social` | `1080x1920` | `9:16` | `24` (or `--fps 30`) | Reels / Shorts / TikTok |
| `square_social` | `1080x1080` | `1:1` | `24` (or `--fps 30`) | Feed / LinkedIn square |
| `preview_landscape` | `640x360` | `16:9` | `15` | Optional fast diagnostic draft (not mandatory) |
| `preview_vertical` | `540x960` | `9:16` | `15` | Optional fast vertical diagnostic draft |
| `preview_square` | `540x540` | `1:1` | `15` | Optional fast square diagnostic draft |

> **Never upscale poor animation:** Always re-render from source specs at the target preset (`supersample: 2` on 1080p presets) rather than upscaling a `640x360` preview MP4.
