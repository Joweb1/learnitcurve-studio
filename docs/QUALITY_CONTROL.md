# Quality Control Checklist — Jovibe Video Studio

Never treat exit code `0` as proof of a good video. Every render MUST pass both **automated QA** (`jovibe/qa.py`) and **visual contact-sheet inspection**.

---

## 1. Automated Verification (`jovibe/qa.py`)

Executed automatically at the end of `scripts/produce_video.py` (or standalone via Python):
- Video codec is `h264`, pixel format is `yuv420p` (universal mobile/browser playback).
- Exact target resolution (`640x360`, `1280x720`, `1920x1080`, `1080x1920`, or `1080x1080`) and FPS match the chosen preset.
- Audio stream is `aac`, non-silent (`RMS > 1e-4`), clip-free (`peak <= -0.05 dBFS`), and matches video duration within `<= 0.6s`.
- Multi-track timeline JSON (`*.timeline.json`) validates with zero negative durations or unknown transitions.

---

## 2. Visual Inspection Checklist (`*_qa_sheet.png`)

Open the generated contact sheet (`<output>_qa_sheet.png`) and check every tile:

### Character & Animation Quality
- [ ] Proportions stay consistent across all shots; silhouettes read clearly at thumbnail size.
- [ ] All limbs connect cleanly at shoulders, elbows, hips, and knees (no floating hands or detached arms).
- [ ] Feet contact the ground plane with soft grounded shadows during standing and walking.
- [ ] Facial features (eyes, eyebrows, mouth) communicate the intended emotion clearly.

### Art, Lighting & Whiteboard Quality
- [ ] Warm organic ink outlines, subtle paper grain, and harmonious color palette.
- [ ] Layered backgrounds show depth separation (sky → distant hills/buildings → midground trees → foreground ground).
- [ ] Whiteboard scenes are **plain and clean** (`#FCFBF7`, ZERO corner badges, progress bars, or watermarks) with crisp legible handwriting and generous whitespace.
- [ ] Captions sit cleanly in the lower safe area and never cover character faces or equations.

### Editing & Sound Quality
- [ ] Cuts feel purposeful; transitions are restrained (hard cuts default; dissolves/whips motivated).
- [ ] Footsteps, vehicle approach/braking/door sounds, and whiteboard cues lock to visible motion.
- [ ] Voice remains clear and intelligible over ducked music/ambience on both headphones and mono phone speakers.
