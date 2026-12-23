# Plain Whiteboard Mode Rules & Optional `p5.brush` Integration

When switching from `teacher` or `cartoon_2d` into `whiteboard` mode (`jovibe/whiteboard.py`) to draw a diagram, formula, or worked example:

1. **Zero Watermarks or UI Chrome:** Always render on plain warm-white `#FCFBF7` paper. Never add top-right chapter badges, progress bars, or corporate PowerPoint borders.
2. **One Main Idea Per Board:** Keep at most 2–3 related equations or 1 focused diagram per scene with generous open whitespace. Transition to a fresh clean board when moving to the next step.
3. **100% Pixel-Stationary Holds:** Never apply `zoompan`, Ken Burns drift, or camera wobble on whiteboard scenes. `render.py` caches bit-identical RGB frames during stationary holds and learning pauses.
4. **Rich Math & Diagram Syntax:**
   - Stacked fractions: `frac(v - u, t)`
   - Powers & subscripts: `x^2`, `3a^{2n}`, `x_1`, `H_2O`
   - Inline marker colors: `{blue:x}`, `{green:ATP}`, `{orange:− 3}`, `{purple:Nucleus}`
   - Diagram primitives: `diagram_cell`, `ellipse`, `arrow`, `underline`, `highlight`, `image`.
5. **Optional Watercolor Wash Plates (`p5.brush` / Procedural):**
   - Generate a soft transparent wash plate with `python3 scripts/paint_p5brush_plate.py --out assets/brushes/wash.png` and set `"p5_plate": "assets/brushes/wash.png"` in the scene spec.
6. **Zero Writing SFX & Zero Background Music:**
   - Never play marker scratching/scribble sounds or background music on whiteboard scenes. Keep audio purely focused on the instructor's voice so students maintain complete concentration.
