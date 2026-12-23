# Installation Guide — Ubuntu Linux & Termux (ARM64)

Jovibe Video Studio is engineered to install cleanly without heavyweight GUI applications (no Blender, no mandatory OpenCV compilation, no mandatory Chromium browser).

---

## 1. Ubuntu 22.04 / 24.04 LTS (x86_64 & ARM64)

```bash
# 1. System packages
sudo apt-get update
sudo apt-get install -y ffmpeg python3 python3-pip python3-venv fonts-dejavu-core

# 2. Extract or enter the studio directory
cd /path/to/jovibe-video-studio

# 3. Create virtual environment & install core Python dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install pillow numpy scipy pyyaml

# 4. Optional: speech alignment & offline voice synthesis
pip install faster-whisper edge-tts

# 5. Copy .env template if using Gemini 3.8 Flash TTS or on-demand AI images
cp config/.env.example .env
# Edit .env and set GEMINI_API_KEY=... (optional)

# 6. Verify installation & build the 9-category CC0 SFX library
python3 scripts/check_env.py
```

---

## 2. Android Termux (Native ARM64) & proot-distro Ubuntu

### Option A: Native Termux (Lowest RAM footprint)
```bash
pkg update && pkg upgrade -y
pkg install -y ffmpeg python python-pillow python-numpy
pip install scipy pyyaml
```
*ARM64 / Termux Notes:*
- Prefer **`landscape_720p_lowram`** (`1280x720`, `supersample=1`, `veryfast`) for low-RAM VPS / ARM64 / Termux renders to stay comfortably under 1.4 GB RAM (optional `preview_*` presets remain available for quick diagnostics if explicitly requested).
- `faster-whisper` (CTranslate2) may require prebuilt wheels or running inside `proot-distro ubuntu` on ARM64; if unavailable, pass `--skip-transcribe` to `ingest_audio.py` and `--clip-text` to `match_teacher_clip.py`.
- `playwright` / Chromium is **not required**; `scripts/paint_p5brush_plate.py` generates organic watercolor wash plates purely in NumPy/PIL on ARM64!

### Option B: Ubuntu via `proot-distro` on Termux
Follow the Ubuntu steps above, using `--preset landscape_720p_lowram` for final renders.

---

## 3. Verifying Your Setup

Run the automated verification suite:
```bash
python3 scripts/check_env.py
python3 -m unittest discover -s tests -v
```
Both commands should exit with status `0` and `"ok": true`.
