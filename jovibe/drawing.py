"""
Hand-drawn 2D drawing engine for Jovibe Video Studio.

Provides:
  - Controlled organic hand-drawn ink outlines (subdivided jittered polylines
    with deterministic stroke seeding & optional low-cadence cartoon line boil)
  - Tapered brush/pencil polygons & soft multi-layered fills
  - Cached fibrous paper texture & subtle watercolor wash overlays
  - Soft radial lighting (warm desk lamps, sunbeams, headlights) & elliptical contact shadows
  - Optional p5.brush transparent PNG watercolor plate compositing
  - Portable font loader with automatic Unicode math glyph fallback
"""

from __future__ import annotations

import hashlib
import math
from functools import lru_cache
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont

from . import FONTS_DIR


def hex_to_rgba(color: str | tuple[int, ...], alpha: int = 255) -> tuple[int, int, int, int]:
    if isinstance(color, tuple):
        if len(color) == 4:
            return (color[0], color[1], color[2], int(color[3] * (alpha / 255.0)))
        return (color[0], color[1], color[2], alpha)
    rgb = ImageColor.getrgb(color)
    return (rgb[0], rgb[1], rgb[2], max(0, min(255, int(alpha))))


def adjust_color(color: str | tuple[int, ...], factor: float = 1.0, alpha: int = 255) -> tuple[int, int, int, int]:
    """Lighten (>1.0) or darken (<1.0) a color while keeping warm harmony."""
    r, g, b, _ = hex_to_rgba(color, alpha)
    return (
        max(0, min(255, int(round(r * factor)))),
        max(0, min(255, int(round(g * factor)))),
        max(0, min(255, int(round(b * factor)))),
        max(0, min(255, int(alpha))),
    )


def blend_colors(c1: str | tuple[int, ...], c2: str | tuple[int, ...], t: float, alpha: int = 255) -> tuple[int, int, int, int]:
    r1, g1, b1, _ = hex_to_rgba(c1)
    r2, g2, b2, _ = hex_to_rgba(c2)
    t = max(0.0, min(1.0, t))
    return (
        int(round(r1 + (r2 - r1) * t)),
        int(round(g1 + (g2 - g1) * t)),
        int(round(b1 + (b2 - b1) * t)),
        alpha,
    )


# ---------------------------------------------------------------------------
# Font Management (Bundled Handwriting + Clean Sans + Math Symbol Fallback)
# ---------------------------------------------------------------------------

FONT_CANDIDATES = {
    "hand_bold": [
        FONTS_DIR / "Kalam-Bold.ttf",
        Path("/usr/local/share/fonts/learnitcurve/Kalam-Bold.ttf"),
        Path("/usr/share/fonts/truetype/comic-neue/ComicNeue-Bold.ttf"),
        FONTS_DIR / "PatrickHand-Regular.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ],
    "hand_regular": [
        FONTS_DIR / "PatrickHand-Regular.ttf",
        FONTS_DIR / "Kalam-Regular.ttf",
        FONTS_DIR / "ShortStack-Regular.ttf",
        Path("/usr/share/fonts/truetype/comic-neue/ComicNeue-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ],
    "clean": [
        FONTS_DIR / "Nunito.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ],
    "symbol": [
        Path("/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuMathTeXGyre.ttf"),
        Path("/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuMathTeXGyre.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ],
}


@lru_cache(maxsize=128)
def load_font(role: str, size_px: int) -> ImageFont.FreeTypeFont:
    size_px = max(10, int(round(size_px)))
    for p in FONT_CANDIDATES.get(role, FONT_CANDIDATES["clean"]):
        if p.is_file():
            return ImageFont.truetype(str(p), size_px)
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Cached Paper Grain & Atmospheric Gradient Textures
# ---------------------------------------------------------------------------

@lru_cache(maxsize=16)
def generate_paper_texture(width: int, height: int, base_hex: str = "#F6EFE4", grain_strength: float = 7.5) -> Image.Image:
    """
    Generate a subtle, warm organic fine-art paper texture with faint fiber grain.
    Cached per (width, height, base_hex) so animation frames incur near-zero overhead.
    """
    r, g, b, _ = hex_to_rgba(base_hex)
    rng = np.random.default_rng(20261223)
    # Fine tooth + gentle warm cloud variation
    small_h, small_w = max(8, height // 16), max(8, width // 16)
    cloud = rng.normal(0.0, grain_strength * 0.75, (small_h, small_w)).astype(np.float32)
    cloud_img = Image.fromarray(np.clip(cloud + 128, 0, 255).astype(np.uint8), mode="L").resize(
        (width, height), Image.Resampling.BILINEAR
    )
    cloud_arr = (np.asarray(cloud_img, dtype=np.float32) - 128.0)

    tooth = rng.normal(0.0, grain_strength * 0.45, (height, width)).astype(np.float32)
    # Faint horizontal paper fiber
    fiber = rng.normal(0.0, grain_strength * 0.25, (height, 1)).astype(np.float32)
    delta = cloud_arr + tooth + fiber

    arr = np.empty((height, width, 3), dtype=np.uint8)
    arr[..., 0] = np.clip(r + delta * 1.0, 0, 255).astype(np.uint8)
    arr[..., 1] = np.clip(g + delta * 0.96, 0, 255).astype(np.uint8)
    arr[..., 2] = np.clip(b + delta * 0.88, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


@lru_cache(maxsize=16)
def generate_paper_grain_overlay(width: int, height: int, strength: float = 0.045) -> Image.Image:
    """Subtle monochrome paper grain overlay composited over rendered 2D scenes."""
    rng = np.random.default_rng(77123)
    noise = rng.normal(128.0, 32.0, (height // 2, width // 2)).astype(np.float32)
    n_img = Image.fromarray(np.clip(noise, 0, 255).astype(np.uint8), mode="L").resize(
        (width, height), Image.Resampling.BILINEAR
    )
    alpha = int(round(max(0.0, min(1.0, strength)) * 255))
    rgba = Image.new("RGBA", (width, height), (255, 250, 240, 0))
    # Tint subtly warm
    a_mask = n_img.point(lambda p: int(abs(p - 128) * (alpha / 64.0)))
    rgba.putalpha(a_mask)
    return rgba


@lru_cache(maxsize=24)
def generate_vertical_gradient(width: int, height: int, top_hex: str, bottom_hex: str) -> Image.Image:
    """Smooth vertical sky/wall gradient."""
    r1, g1, b1, _ = hex_to_rgba(top_hex)
    r2, g2, b2, _ = hex_to_rgba(bottom_hex)
    t = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    arr = np.empty((height, width, 3), dtype=np.uint8)
    arr[..., 0] = np.clip(r1 + (r2 - r1) * t, 0, 255).astype(np.uint8)
    arr[..., 1] = np.clip(g1 + (g2 - g1) * t, 0, 255).astype(np.uint8)
    arr[..., 2] = np.clip(b1 + (b2 - b1) * t, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


@lru_cache(maxsize=32)
def generate_radial_glow(radius: int, color_hex: str, max_alpha: int = 160) -> Image.Image:
    """Soft radial warm light / headlight / sun glow sprite."""
    size = max(8, radius * 2)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    cx = cy = size * 0.5
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / max(radius, 1)
    falloff = np.clip(1.0 - dist, 0.0, 1.0) ** 2.1
    r, g, b, _ = hex_to_rgba(color_hex)
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[..., 0] = r
    rgba[..., 1] = g
    rgba[..., 2] = b
    rgba[..., 3] = np.clip(falloff * max_alpha, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


@lru_cache(maxsize=24)
def generate_vignette(width: int, height: int, color_hex: str = "#1E140E", strength: float = 0.28) -> Image.Image:
    """Gentle cinematic edge vignette focusing attention toward the subject."""
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    nx = (xx / max(width, 1) - 0.5) * 2.0
    ny = (yy / max(height, 1) - 0.5) * 2.0
    dist = np.sqrt(nx * nx * 0.85 + ny * ny)
    mask = np.clip((dist - 0.58) / 0.72, 0.0, 1.0) ** 1.8
    r, g, b, _ = hex_to_rgba(color_hex)
    rgba = np.zeros((height, width, 4), dtype=np.uint8)
    rgba[..., 0] = r
    rgba[..., 1] = g
    rgba[..., 2] = b
    rgba[..., 3] = np.clip(mask * strength * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


# ---------------------------------------------------------------------------
# Controlled Hand-Drawn Ink Strokes & Organic Geometry
# ---------------------------------------------------------------------------

def _stroke_hash(seed_key: str, boil_step: int) -> float:
    h = hashlib.md5(f"{seed_key}:{boil_step}".encode("utf-8")).digest()
    return (int.from_bytes(h[:4], "little") % 10000) / 10000.0


def organic_polyline(
    points: list[tuple[float, float]],
    wobble: float = 1.6,
    segment_len: float = 18.0,
    seed_key: str = "line",
    boil_step: int = 0,
    closed: bool = False,
) -> list[tuple[float, float]]:
    """
    Subdivide a polyline and displace points perpendicularly with smooth deterministic
    hand-drawn ink character. Never produces chaotic random noise.
    """
    if len(points) < 2 or wobble <= 0.01:
        return list(points) + ([points[0]] if closed and points else [])

    phase = _stroke_hash(seed_key, boil_step) * math.tau
    freq = 0.45 + _stroke_hash(seed_key + "_f", boil_step) * 0.35
    pts = list(points) + ([points[0]] if closed else [])
    out: list[tuple[float, float]] = []
    acc_dist = 0.0

    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        dx, dy = x1 - x0, y1 - y0
        dist = math.hypot(dx, dy)
        if dist < 1e-3:
            continue
        nx, ny = -dy / dist, dx / dist
        steps = max(1, int(math.ceil(dist / max(segment_len, 4.0))))
        for s in range(steps):
            u = s / float(steps)
            px = x0 + dx * u
            py = y0 + dy * u
            # Taper wobble slightly at corners for clean joins
            edge_taper = math.sin(u * math.pi) * 0.7 + 0.3
            wave = (
                math.sin((acc_dist + dist * u) * 0.065 * freq + phase) * 0.65
                + math.sin((acc_dist + dist * u) * 0.17 * freq + phase * 2.1) * 0.35
            )
            off = wave * wobble * edge_taper
            out.append((px + nx * off, py + ny * off))
        acc_dist += dist
    out.append(pts[-1])
    return out


def draw_organic_stroke(
    draw: ImageDraw.ImageDraw,
    points: list[tuple[float, float]],
    color: str | tuple[int, ...],
    width: float = 3.0,
    wobble: float = 1.4,
    seed_key: str = "stroke",
    boil_step: int = 0,
    closed: bool = False,
) -> None:
    """Draw a hand-inked line with rounded joints and optional double-pass pencil warmth."""
    if len(points) < 2:
        return
    org = organic_polyline(points, wobble=wobble, seed_key=seed_key, boil_step=boil_step, closed=closed)
    col = hex_to_rgba(color)
    w_int = max(1, int(round(width)))
    draw.line(org, fill=col, width=w_int, joint="curve")
    # Rounded end caps
    r = w_int * 0.45
    if not closed and r >= 1.0:
        for ex, ey in (org[0], org[-1]):
            draw.ellipse((ex - r, ey - r, ex + r, ey + r), fill=col)


def draw_organic_polygon(
    draw: ImageDraw.ImageDraw,
    points: list[tuple[float, float]],
    fill: str | tuple[int, ...] | None = None,
    outline: str | tuple[int, ...] | None = None,
    outline_width: float = 3.0,
    wobble: float = 1.5,
    seed_key: str = "poly",
    boil_step: int = 0,
) -> None:
    """Draw a filled shape with natural hand-drawn ink silhouette."""
    if len(points) < 3:
        return
    org = organic_polyline(points, wobble=wobble, seed_key=seed_key, boil_step=boil_step, closed=True)
    if fill is not None:
        draw.polygon(org, fill=hex_to_rgba(fill))
    if outline is not None and outline_width > 0:
        draw.line(org, fill=hex_to_rgba(outline), width=max(1, int(round(outline_width))), joint="curve")


def ellipse_points(cx: float, cy: float, rx: float, ry: float, steps: int = 28, angle_rad: float = 0.0) -> list[tuple[float, float]]:
    ca, sa = math.cos(angle_rad), math.sin(angle_rad)
    pts = []
    for i in range(steps):
        a = (i / float(steps)) * math.tau
        lx = math.cos(a) * rx
        ly = math.sin(a) * ry
        pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
    return pts


def draw_organic_ellipse(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    fill: str | tuple[int, ...] | None = None,
    outline: str | tuple[int, ...] | None = None,
    outline_width: float = 3.0,
    wobble: float = 1.2,
    seed_key: str = "ell",
    boil_step: int = 0,
    angle_rad: float = 0.0,
) -> None:
    pts = ellipse_points(cx, cy, rx, ry, steps=28, angle_rad=angle_rad)
    draw_organic_polygon(
        draw,
        pts,
        fill=fill,
        outline=outline,
        outline_width=outline_width,
        wobble=wobble,
        seed_key=seed_key,
        boil_step=boil_step,
    )


def capsule_polygon(
    p0: tuple[float, float],
    p1: tuple[float, float],
    r0: float,
    r1: float,
    cap_steps: int = 8,
) -> list[tuple[float, float]]:
    """
    Build a smooth tapered limb/segment capsule between p0 (radius r0) and p1 (radius r1).
    Rounded caps ensure elbows, shoulders, knees, and wrists stay 100% seamlessly connected!
    """
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    ang = math.atan2(dy, dx)
    pts: list[tuple[float, float]] = []
    # Cap around p0 (from ang + pi/2 to ang + 3*pi/2)
    for i in range(cap_steps + 1):
        a = ang + math.pi * 0.5 + (i / float(cap_steps)) * math.pi
        pts.append((x0 + math.cos(a) * r0, y0 + math.sin(a) * r0))
    # Cap around p1 (from ang - pi/2 to ang + pi/2)
    for i in range(cap_steps + 1):
        a = ang - math.pi * 0.5 + (i / float(cap_steps)) * math.pi
        pts.append((x1 + math.cos(a) * r1, y1 + math.sin(a) * r1))
    return pts


def draw_tapered_limb(
    draw: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    r0: float,
    r1: float,
    fill: str | tuple[int, ...],
    outline: str | tuple[int, ...],
    outline_width: float = 3.0,
    wobble: float = 1.0,
    seed_key: str = "limb",
    boil_step: int = 0,
    shade_fill: str | tuple[int, ...] | None = None,
) -> None:
    """Draw an anatomically tapered, rounded-joint limb segment with subtle shading & hand-drawn ink."""
    pts = capsule_polygon(p0, p1, r0, r1)
    draw_organic_polygon(
        draw,
        pts,
        fill=fill,
        outline=outline,
        outline_width=outline_width,
        wobble=wobble,
        seed_key=seed_key,
        boil_step=boil_step,
    )
    if shade_fill is not None:
        # Subtle inner shadow along lower edge of limb
        x0, y0 = p0
        x1, y1 = p1
        dx, dy = x1 - x0, y1 - y0
        dist = max(math.hypot(dx, dy), 1e-3)
        nx, ny = -dy / dist, dx / dist
        s_pts = [
            (x0 + nx * r0 * 0.35, y0 + ny * r0 * 0.35),
            (x1 + nx * r1 * 0.35, y1 + ny * r1 * 0.35),
        ]
        draw.line(s_pts, fill=hex_to_rgba(shade_fill, 90), width=max(1, int(round((r0 + r1) * 0.28))))


def draw_contact_shadow(
    img: Image.Image,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    color_hex: str = "#2B1E17",
    alpha: int = 95,
) -> None:
    """Composite a soft grounded contact shadow beneath feet, vehicles, or furniture."""
    pad = max(8, int(max(rx, ry) * 0.4))
    w = max(8, int(rx * 2 + pad * 2))
    h = max(8, int(ry * 2 + pad * 2))
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse((pad, pad, pad + rx * 2, pad + ry * 2), fill=hex_to_rgba(color_hex, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(radius=max(1.5, ry * 0.25)))
    img.alpha_composite(layer, (int(round(cx - rx - pad)), int(round(cy - ry - pad))))


def composite_glow(img: Image.Image, cx: float, cy: float, radius: int, color_hex: str, max_alpha: int = 150) -> None:
    """Composite a warm radial light sprite centered at (cx, cy)."""
    glow = generate_radial_glow(int(radius), color_hex, int(max_alpha))
    img.alpha_composite(glow, (int(round(cx - radius)), int(round(cy - radius))))


def load_p5brush_plate(plate_path: str | Path, target_size: tuple[int, int] | None = None) -> Image.Image | None:
    """
    Load an optional p5.brush watercolor plate (pre-rendered PNG), converting near-white
    background pixels to soft alpha so it composites cleanly without CSS blend modes.
    """
    p = Path(plate_path)
    if not p.is_file():
        return None
    im = Image.open(p).convert("RGBA")
    if target_size is not None and im.size != target_size:
        im = im.resize(target_size, Image.Resampling.LANCZOS)
    arr = np.asarray(im, dtype=np.float32).copy()
    # If opaque plate on #FCFBF7 paper, compute luminance-based soft alpha
    if arr[..., 3].min() > 245:
        lum = (arr[..., 0] * 0.299 + arr[..., 1] * 0.587 + arr[..., 2] * 0.114) / 255.0
        alpha = np.clip((0.97 - lum) / 0.25, 0.0, 1.0) * 255.0
        arr[..., 3] = alpha
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")
