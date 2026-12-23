# Quality Control Checklist — LearnItCurve Studio

Removing the mandatory low-resolution preview step does **NOT** remove quality assurance. Internal QA is **mandatory** on every final Mode C video produced by `scripts/produce_video.py` before delivery.

---

## 1. Automated Internal QA (`jovibe/qa.py`)

Executed automatically at the end of `scripts/produce_video.py` and recorded into `project_state.json -> qa_results`:
- **Actual Duration Check (`ffprobe`):** Verifies the actual rendered MP4 duration is **`<= 600.0` seconds (10 minutes)** (not merely the estimated storyboard sum). If the rendered video exceeds 600 seconds, QA fails and the project returns for revision.
- **Video Stream Check:** Video codec is `h264`, pixel format is `yuv420p` (universal browser & mobile playback), and exact resolution/FPS match the target preset.
- **Audio Stream Check:** Audio codec is `aac`, non-silent (`RMS > 1e-4`), clip-free (`peak <= -0.05 dBFS`, `-14 LUFS`), and matches video duration within `<= 0.6s`.
- **Timeline Integrity:** Multi-track timeline JSON (`*.timeline.json`) validates with zero negative durations or unknown transitions.

---

## 2. Visual Contact-Sheet Inspection (`*_qa_sheet.png`)

Inspect the automatically generated contact sheet (`<output>_qa_sheet.png`):

### Whiteboard & Educational Clarity
- [ ] Plain warm-white `#FCFBF7` board with **ZERO corner badges, watermarks, or progress bars**.
- [ ] Uses exact bundled LearnItCurve fonts (`Kalam-Bold` for math, `PatrickHand-Regular` for notes/text, `DejaVuSans-Bold` / `DejaVuMathTeXGyre` for math symbols).
- [ ] Equations, labels, and steps are well-spaced, legible, and synchronized with narration (never revealing final answers prematurely).
- [ ] Subtle silent learning pauses allow learners time to read worked steps or attempt practice questions.

### Optional Visual Modes (When Enabled)
- [ ] **Teacher footage:** Clean framing, matched timing, source clip audio muted (`-an`), seamless handoff to master narration.
- [ ] **Supporting images:** High contrast, relevant educational value, properly scaled/framed without distortion.
- [ ] **2D Cartoon animation:** Consistent proportions, connected limbs, grounded feet, readable expressions, and layered depth.

### Audio Focus & Editing Quality
- [ ] **Zero writing/marker SFX**, **zero background music**, and **zero transition SFX** on `whiteboard` and `teacher` scenes.
- [ ] Music, ambience, foley, and transition accents play strictly inside `cartoon_2d` scenes when enabled.
- [ ] Hard cuts are the default; voice remains crisp and intelligible on both headphones and mono phone speakers.
