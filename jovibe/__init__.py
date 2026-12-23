"""
Jovibe Video Studio — Modular AI Video Production & 2D Animation Engine.

Supports three unified visual production modes on a single multi-track timeline:
  1. Expressive Hand-Drawn 2D Character & Environment Animation
  2. Clean Plain-Whiteboard Diagrams & Handwritten Math (watermark-free)
  3. External Teacher Clip & User Media Synchronization (e.g. Google Flow / Veo)
"""

__version__ = "1.0.0"

from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = STUDIO_ROOT / "config"
ASSETS_DIR = STUDIO_ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
SFX_DIR = ASSETS_DIR / "sfx"
TEMPLATES_DIR = STUDIO_ROOT / "templates"
