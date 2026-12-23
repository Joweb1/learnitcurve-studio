# Asset Licensing & Attribution Policy — Jovibe Video Studio

Jovibe Video Studio respects copyright and commercial licensing strictly. Never assume arbitrary files downloaded from the internet are free for commercial use.

---

## 1. Bundled Studio Assets (Verified Licences)

| Asset Group | Location | Source | Licence | Commercial Use |
|---|---|---|---|---|
| **Built-in 9-Category SFX (23 WAVs)** | `assets/sfx/*.wav` | Synthesized locally by `jovibe/sfx_synth.py` (NumPy/SciPy) | **CC0-1.0** (self-generated original audio) | Unrestricted; no attribution required |
| **Procedural Background Score** | Generated on-demand by `generate_warm_music_bed()` | Local NumPy/SciPy synthesis | **CC0-1.0** (self-generated original audio) | Unrestricted; no attribution required |
| **Handwriting & UI Fonts** | `assets/fonts/*.ttf` (`Kalam`, `PatrickHand`, `ShortStack`, `Caveat`, `Nunito`) | Google Fonts (SIL Open Font License 1.1) | **OFL-1.1** | Permitted for commercial video & embedding |
| **Fallback System Math Fonts** | `/usr/share/fonts/truetype/dejavu/` | DejaVu Fonts (Bitstream Vera / Arev) | Permissive open-source font licence | Permitted |

---

## 2. Sound Library Metadata Schema (`assets/sfx/library.json`)

Every asset registered in `assets/sfx/library.json` records:
- `id`, `name`, `category`, `description`, `duration_sec`, `format`, `file`
- `source` — exact origin or creator URL
- `licence` — explicit licence identifier (e.g., `CC0-1.0`, `CC-BY-4.0`, `Commercial-Purchased`, `User-Owned`)
- `attribution` — required credit string (`"None required"` for CC0/user-owned)
- `tags`, `intended_use`

When importing third-party SFX, music, images, or video clips:
1. Record the source URL, licence type, and required attribution inside your project's `references/credits.md` or `assets/sfx/library.json`.
2. Reject assets with `CC-BY-NC` (Non-Commercial) or unknown licences for monetized YouTube / commercial courses.
3. Keep user-recorded narration, user-owned Google Flow teacher clips, and user photos inside the project folder without overwriting originals.
