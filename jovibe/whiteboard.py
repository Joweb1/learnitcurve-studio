"""
Clean Plain-Whiteboard Diagram & Handwritten Math Renderer for Jovibe Video Studio.

Rules enforced by design:
  - Plain warm-white canvas (#FCFBF7) with ZERO corner badges, progress bars, or watermarks.
  - Friendly teacher marker palette (Charcoal Ink, Blue, Green, Orange, Purple) and bundled
    handwriting fonts (Kalam, Patrick Hand, Short Stack) with Unicode math fallback.
  - Supports rich math markup: stacked fractions `frac(a, b)`, powers `x^2`, subscripts `x_1`,
    inline colors `{blue:...}`, `{green:...}`, `{orange:...}`, `{purple:...}`.
  - Supports diagram primitives (cell/organelle diagrams, nodes, boxes, ellipses, arrows,
    curved arcs, highlights, underlines, embedded images & optional p5.brush watercolor washes).
  - Live marker draw-on animation + optional moving marker tip cursor during active drawing,
    while all completed/resting elements remain 100% pixel-stationary (zero shake/zoompan!).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from .animation import apply_easing, clamp01, lerp
from .drawing import (
    draw_organic_ellipse,
    draw_organic_polygon,
    draw_organic_stroke,
    generate_paper_texture,
    hex_to_rgba,
    load_font,
    load_p5brush_plate,
)

COLOR_ALIASES = {
    "ink": "#1E293B",
    "dark": "#1E293B",
    "blue": "#2563EB",
    "green": "#059669",
    "orange": "#EA580C",
    "purple": "#7C3AED",
    "red": "#DC2626",
    "muted": "#64748B",
}


def _find_matching(s: str, start: int, o_ch: str, c_ch: str) -> int:
    depth = 0
    for i in range(start, len(s)):
        if s[i] == o_ch:
            depth += 1
        elif s[i] == c_ch:
            depth -= 1
            if depth == 0:
                return i
    return -1


def _split_comma(s: str) -> tuple[str, str] | None:
    dp = db = 0
    for i, ch in enumerate(s):
        if ch == "(":
            dp += 1
        elif ch == ")":
            dp -= 1
        elif ch == "{":
            db += 1
        elif ch == "}":
            db -= 1
        elif ch == "," and dp == 0 and db == 0:
            return s[:i].strip(), s[i + 1 :].strip()
    return None


def parse_rich_math(text: str, default_color: str = "#1E293B", is_math: bool = True) -> list[dict[str, Any]]:
    """Parse inline colored math/note syntax into layout AST nodes."""
    nodes: list[dict[str, Any]] = []
    i, n = 0, len(text)
    buf: list[str] = []

    def flush() -> None:
        if buf:
            s_val = "".join(buf)
            if is_math:
                s_val = s_val.replace("-", "−")
            nodes.append({"kind": "run", "text": s_val, "color": default_color})
            buf.clear()

    while i < n:
        if text[i] == "{":
            eb = _find_matching(text, i, "{", "}")
            if eb != -1:
                inner = text[i + 1 : eb]
                ci = inner.find(":")
                if ci > 0:
                    tag = inner[:ci].strip()
                    if tag.lower() in COLOR_ALIASES or tag.startswith("#"):
                        flush()
                        col = COLOR_ALIASES.get(tag.lower(), tag)
                        nodes.extend(parse_rich_math(inner[ci + 1 :], col, is_math))
                        i = eb + 1
                        continue
        if is_math and text.startswith("frac(", i):
            ep = _find_matching(text, i + 4, "(", ")")
            if ep != -1:
                parts = _split_comma(text[i + 5 : ep])
                if parts:
                    flush()
                    nodes.append(
                        {
                            "kind": "frac",
                            "num": parse_rich_math(parts[0], default_color, True),
                            "den": parse_rich_math(parts[1], default_color, True),
                            "color": default_color,
                        }
                    )
                    i = ep + 1
                    continue
        if is_math and text[i] in {"^", "_"} and i + 1 < n:
            kind = "sup" if text[i] == "^" else "sub"
            flush()
            if text[i + 1] == "{":
                eb = _find_matching(text, i + 1, "{", "}")
                if eb != -1:
                    nodes.append({"kind": kind, "children": parse_rich_math(text[i + 2 : eb], default_color, True), "color": default_color})
                    i = eb + 1
                    continue
            nodes.append({"kind": kind, "children": parse_rich_math(text[i + 1], default_color, True), "color": default_color})
            i += 2
            continue
        buf.append(text[i])
        i += 1
    flush()
    return nodes


class WhiteboardSceneRenderer:
    """
    Renders clean plain-whiteboard educational scenes (both static and progressive animated)
    with zero watermarks, optional p5.brush watercolor washes, and optional marker cursor.
    Coordinates in spec are normalized to a 1920x1080 virtual board and scale cleanly to any preset!
    """

    VIRTUAL_W = 1920.0
    VIRTUAL_H = 1080.0

    def __init__(self, spec: dict[str, Any]):
        self.spec = spec
        self.bg_hex = spec.get("background", {}).get("color", "#FCFBF7")
        self.elements = spec.get("elements", [])
        self.show_marker = bool(spec.get("show_marker_cursor", True))
        self.p5_plate_path = spec.get("p5_plate")
        self._cached_plate: Image.Image | None = None
        self._cached_images: dict[str, Image.Image] = {}

    def extract_audio_events(self) -> list[dict[str, Any]]:
        """
        Whiteboard scenes stay silent of writing/marker SFX by default so students focus
        purely on the instructor's voice and visual clarity. Only explicit user-supplied
        `audio_cues` on the scene will play.
        """
        return []

    SYMBOL_CHARS = set("−×÷≠≤≥±√∴∞≈∑∏∫πθΔ°·✓✗✔✘→←⇄•")

    def _split_symbol_runs(self, text: str) -> list[tuple[str, bool]]:
        runs: list[tuple[str, bool]] = []
        buf: list[str] = []
        cur_sym: bool | None = None
        for ch in text:
            is_s = ch in self.SYMBOL_CHARS
            if cur_sym is None or is_s == cur_sym:
                buf.append(ch)
                cur_sym = is_s
            else:
                runs.append(("".join(buf), cur_sym))
                buf = [ch]
                cur_sym = is_s
        if buf:
            runs.append(("".join(buf), bool(cur_sym)))
        return runs

    def _measure_nodes(self, nodes: list[dict[str, Any]], font_size: int, role: str) -> tuple[float, float]:
        f = load_font(role, font_size)
        f_sym = load_font("symbol", max(12, int(font_size * 0.88)))
        total_w = 0.0
        max_h = float(font_size * 1.15)
        for nd in nodes:
            k = nd["kind"]
            if k == "run":
                for sub_txt, is_sym in self._split_symbol_runs(nd["text"]):
                    uf = f_sym if is_sym else f
                    total_w += uf.getlength(sub_txt)
                total_w += font_size * 0.04
            elif k in {"sup", "sub"}:
                cw, _ = self._measure_nodes(nd["children"], max(12, int(font_size * 0.62)), role)
                total_w += cw + 2
                max_h = max(max_h, font_size * 1.32)
            elif k == "frac":
                fs_sub = max(14, int(font_size * 0.80))
                nw, nh = self._measure_nodes(nd["num"], fs_sub, role)
                dw, dh = self._measure_nodes(nd["den"], fs_sub, role)
                total_w += max(nw, dw) + font_size * 0.32
                max_h = max(max_h, nh + dh + font_size * 0.25)
        return total_w, max_h

    def _draw_nodes(self, draw: ImageDraw.ImageDraw, nodes: list[dict[str, Any]], x: float, cy: float, font_size: int, role: str, alpha_mult: float = 1.0) -> float:
        f = load_font(role, font_size)
        f_sym = load_font("symbol", max(12, int(font_size * 0.88)))
        cur_x = x
        for nd in nodes:
            k = nd["kind"]
            col = hex_to_rgba(nd.get("color", "#1E293B"), int(255 * alpha_mult))
            if k == "run":
                for sub_txt, is_sym in self._split_symbol_runs(nd["text"]):
                    uf = f_sym if is_sym else f
                    draw.text((cur_x, cy), sub_txt, font=uf, fill=col, anchor="lm")
                    cur_x += uf.getlength(sub_txt)
                cur_x += font_size * 0.04
            elif k == "sup":
                fs_s = max(12, int(font_size * 0.62))
                cur_x = self._draw_nodes(draw, nd["children"], cur_x, cy - font_size * 0.34, fs_s, role, alpha_mult) + 2
            elif k == "sub":
                fs_s = max(12, int(font_size * 0.62))
                cur_x = self._draw_nodes(draw, nd["children"], cur_x, cy + font_size * 0.30, fs_s, role, alpha_mult) + 2
            elif k == "frac":
                fs_s = max(14, int(font_size * 0.80))
                nw, nh = self._measure_nodes(nd["num"], fs_s, role)
                dw, dh = self._measure_nodes(nd["den"], fs_s, role)
                fw = max(nw, dw) + font_size * 0.22
                self._draw_nodes(draw, nd["num"], cur_x + (fw - nw) * 0.5, cy - nh * 0.52, fs_s, role, alpha_mult)
                draw.line([(cur_x + 4, cy), (cur_x + fw - 4, cy)], fill=col, width=max(2, int(font_size * 0.065)))
                self._draw_nodes(draw, nd["den"], cur_x + (fw - dw) * 0.5, cy + dh * 0.54, fs_s, role, alpha_mult)
                cur_x += fw + font_size * 0.12
        return cur_x

    def _draw_marker_cursor(self, draw: ImageDraw.ImageDraw, mx: float, my: float, sc: float) -> None:
        """Draw a clean angled whiteboard marker tip at the active writing/drawing point."""
        body = [
            (mx, my),
            (mx + 14 * sc, my - 26 * sc),
            (mx + 88 * sc, my - 118 * sc),
            (mx + 106 * sc, my - 102 * sc),
            (mx + 26 * sc, my - 12 * sc),
        ]
        draw.polygon(body, fill=(30, 41, 59, 235), outline=(15, 23, 42, 255))
        cap = [
            (mx + 62 * sc, my - 86 * sc),
            (mx + 88 * sc, my - 118 * sc),
            (mx + 106 * sc, my - 102 * sc),
            (mx + 79 * sc, my - 71 * sc),
        ]
        draw.polygon(cap, fill=(37, 99, 235, 245))
        draw.ellipse((mx - 4 * sc, my - 4 * sc, mx + 4 * sc, my + 4 * sc), fill=(37, 99, 235, 255))

    def render_frame(self, width: int, height: int, t: float) -> Image.Image:
        """Render the clean plain-whiteboard frame at time `t` (returns RGB Image)."""
        img = generate_paper_texture(width, height, self.bg_hex, grain_strength=3.5).convert("RGBA")
        sx = width / self.VIRTUAL_W
        sy = height / self.VIRTUAL_H
        sc = min(sx, sy)

        # Optional p5.brush watercolor plate (pre-rendered transparent wash)
        if self.p5_plate_path and Path(self.p5_plate_path).is_file():
            if self._cached_plate is None or self._cached_plate.size != (width, height):
                self._cached_plate = load_p5brush_plate(self.p5_plate_path, (width, height))
            if self._cached_plate is not None:
                img.alpha_composite(self._cached_plate)

        active_cursor: tuple[float, float] | None = None

        for idx, el in enumerate(self.elements):
            t0 = float(el.get("appear_at", 0.0))
            anim_dur = max(0.05, float(el.get("anim_duration", 0.55)))
            if t < t0:
                continue
            u = clamp01((t - t0) / anim_dur)
            e = apply_easing(u, el.get("ease", "ease_out"))
            is_drawing = 0.02 < u < 0.99
            et = el.get("type", "note")

            if et == "highlight":
                x = float(el["x"]) * sx
                y = float(el["y"]) * sy
                w_el = float(el["w"]) * sx * e
                h_el = float(el["h"]) * sy
                rad = int(float(el.get("radius", 18)) * sc)
                fill = hex_to_rgba(el.get("fill", "#D1FAE5"), int(220 * min(1.0, e * 1.4)))
                layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                d = ImageDraw.Draw(layer)
                if w_el > 2:
                    d.rounded_rectangle((x, y, x + w_el, y + h_el), radius=rad, fill=fill)
                img.alpha_composite(layer)

            elif et in {"math", "note", "text"}:
                is_math = et == "math"
                role = "hand_bold" if is_math else "hand_regular"
                fsize = max(14, int(round(float(el.get("font_size", 62 if is_math else 44)) * sc)))
                col_str = COLOR_ALIASES.get(str(el.get("color", "ink")).lower(), str(el.get("color", "#1E293B")))
                nodes = parse_rich_math(str(el.get("text", "")), col_str, is_math=is_math)
                tw, th = self._measure_nodes(nodes, fsize, role)
                align = el.get("align", "center")
                cx_v = float(el["x"]) * sx
                cy_v = float(el["y"]) * sy
                if align == "center":
                    x0 = cx_v - tw * 0.5
                elif align == "right":
                    x0 = cx_v - tw
                else:
                    x0 = cx_v

                anim_type = el.get("anim_type", "write_on")
                if anim_type == "write_on" and u < 1.0:
                    # Progressive left-to-right marker write reveal
                    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                    d = ImageDraw.Draw(layer)
                    self._draw_nodes(d, nodes, x0, cy_v, fsize, role, alpha_mult=1.0)
                    reveal_x = int(round(x0 + tw * e))
                    mask = Image.new("L", (width, height), 0)
                    md = ImageDraw.Draw(mask)
                    md.rectangle((0, 0, reveal_x, height), fill=255)
                    clipped = Image.composite(layer, Image.new("RGBA", (width, height), (0, 0, 0, 0)), mask)
                    img.alpha_composite(clipped)
                    if is_drawing:
                        active_cursor = (float(reveal_x), cy_v + fsize * 0.1)
                else:
                    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                    d = ImageDraw.Draw(layer)
                    self._draw_nodes(d, nodes, x0, cy_v, fsize, role, alpha_mult=e if anim_type == "fade_in" else 1.0)
                    img.alpha_composite(layer)

            elif et in {"line", "underline", "arrow"}:
                x1, y1 = float(el["x1"]) * sx, float(el["y1"]) * sy
                x2, y2 = float(el["x2"]) * sx, float(el["y2"]) * sy
                cx_p = lerp(x1, x2, e)
                cy_p = lerp(y1, y2, e)
                col = COLOR_ALIASES.get(str(el.get("color", "blue")).lower(), str(el.get("color", "#2563EB")))
                lw = max(2.0, float(el.get("width", 5.0)) * sc)
                d = ImageDraw.Draw(img, "RGBA")
                draw_organic_stroke(d, [(x1, y1), (cx_p, cy_p)], col, width=lw, wobble=1.0 * sc, seed_key=f"wb_ln_{idx}", boil_step=0)
                if et == "arrow" and e > 0.82:
                    ang = math.atan2(y2 - y1, x2 - x1)
                    ah = 18.0 * sc
                    p_l = (cx_p - math.cos(ang - 0.45) * ah, cy_p - math.sin(ang - 0.45) * ah)
                    p_r = (cx_p - math.cos(ang + 0.45) * ah, cy_p - math.sin(ang + 0.45) * ah)
                    draw_organic_stroke(d, [p_l, (cx_p, cy_p), p_r], col, width=lw, wobble=0.4 * sc, seed_key=f"wb_ah_{idx}", boil_step=0)
                if is_drawing:
                    active_cursor = (cx_p, cy_p)

            elif et == "ellipse":
                cx_v, cy_v = float(el["cx"]) * sx, float(el["cy"]) * sy
                rx_v, ry_v = float(el["rx"]) * sx, float(el["ry"]) * sy
                fill_c = el.get("fill")
                out_c = COLOR_ALIASES.get(str(el.get("color", "ink")).lower(), str(el.get("color", "#1E293B")))
                lw = max(2.0, float(el.get("width", 4.5)) * sc)
                d = ImageDraw.Draw(img, "RGBA")
                # Progressive perimeter stroke draw-on
                steps = 40
                n_draw = max(2, int(round(steps * e)))
                pts = [
                    (cx_v + math.cos((k / float(steps)) * math.tau) * rx_v, cy_v + math.sin((k / float(steps)) * math.tau) * ry_v)
                    for k in range(n_draw + 1)
                ]
                if fill_c and e > 0.5:
                    fa = int(255 * clamp01((e - 0.5) * 2.0) * float(el.get("fill_alpha", 0.35)))
                    draw_organic_ellipse(d, cx_v, cy_v, rx_v, ry_v, fill=hex_to_rgba(fill_c, fa), outline=None, wobble=1.2 * sc, seed_key=f"wb_ef_{idx}", boil_step=0)
                draw_organic_stroke(d, pts, out_c, width=lw, wobble=1.1 * sc, seed_key=f"wb_eo_{idx}", boil_step=0)
                if is_drawing:
                    active_cursor = pts[-1]

            elif et == "diagram_cell":
                # Reusable educational hand-drawn cell diagram (membrane, cytoplasm wash, nucleus, mitochondria)
                cx_v, cy_v = float(el.get("cx", 960)) * sx, float(el.get("cy", 540)) * sy
                rx_v, ry_v = float(el.get("rx", 310)) * sx, float(el.get("ry", 215)) * sy
                d = ImageDraw.Draw(img, "RGBA")
                # Membrane progressive draw (0..0.45)
                u_mem = clamp01(e / 0.45)
                steps = 44
                n_m = max(2, int(round(steps * u_mem)))
                m_pts = [
                    (
                        cx_v + math.cos((k / float(steps)) * math.tau) * rx_v * (1.0 + 0.04 * math.sin(k * 0.7)),
                        cy_v + math.sin((k / float(steps)) * math.tau) * ry_v * (1.0 + 0.03 * math.cos(k * 0.5)),
                    )
                    for k in range(n_m + 1)
                ]
                if u_mem > 0.6:
                    fa = int(78 * clamp01((u_mem - 0.6) / 0.4))
                    draw_organic_polygon(d, m_pts, fill=hex_to_rgba("#BAE6FD", fa), outline=None, wobble=1.0 * sc, seed_key="cell_cyto", boil_step=0)
                draw_organic_stroke(d, m_pts, "#2563EB", width=max(2.5, 5.5 * sc), wobble=1.3 * sc, seed_key="cell_mem", boil_step=0)
                if 0.02 < u_mem < 0.99:
                    active_cursor = m_pts[-1]

                # Nucleus (0.42..0.72)
                if e > 0.42:
                    u_nuc = clamp01((e - 0.42) / 0.30)
                    nrx, nry = rx_v * 0.32 * u_nuc, ry_v * 0.35 * u_nuc
                    draw_organic_ellipse(d, cx_v - rx_v * 0.12, cy_v - ry_v * 0.05, nrx, nry, fill=hex_to_rgba("#C4B5FD", 130), outline="#7C3AED", outline_width=max(2.0, 4.5 * sc), wobble=1.0 * sc, seed_key="cell_nuc", boil_step=0)
                    if u_nuc > 0.7:
                        draw_organic_ellipse(d, cx_v - rx_v * 0.12, cy_v - ry_v * 0.05, nrx * 0.38, nry * 0.38, fill="#6D28D9", outline=None, wobble=0.5 * sc, seed_key="cell_nucl", boil_step=0)
                    if u_nuc < 0.99:
                        active_cursor = (cx_v - rx_v * 0.12 + nrx, cy_v - ry_v * 0.05)

                # Mitochondria (0.70..1.0)
                if e > 0.70:
                    u_mit = clamp01((e - 0.70) / 0.30)
                    for mi, (ox, oy, ang) in enumerate([(0.44, -0.25, 0.4), (0.35, 0.38, -0.35)]):
                        mx, my = cx_v + rx_v * ox, cy_v + ry_v * oy
                        mrx, mry = rx_v * 0.19 * u_mit, ry_v * 0.11 * u_mit
                        draw_organic_ellipse(d, mx, my, mrx, mry, fill=hex_to_rgba("#FDBA74", 180), outline="#EA580C", outline_width=max(2.0, 3.8 * sc), wobble=0.9 * sc, seed_key=f"mit_{mi}", boil_step=0, angle_rad=ang)
                        if u_mit > 0.5:
                            # Cristae zigzag inside mitochondrion
                            z_pts = [(mx - mrx * 0.65, my), (mx - mrx * 0.25, my - mry * 0.45), (mx + mrx * 0.15, my + mry * 0.45), (mx + mrx * 0.60, my)]
                            draw_organic_stroke(d, z_pts, "#C2410C", width=max(1.5, 2.8 * sc), wobble=0.4 * sc, seed_key=f"cris_{mi}", boil_step=0)
                    if u_mit < 0.99:
                        active_cursor = (cx_v + rx_v * 0.35, cy_v + ry_v * 0.38)

            elif et == "image":
                src = str(el.get("path", ""))
                if src and Path(src).is_file():
                    if src not in self._cached_images:
                        self._cached_images[src] = Image.open(src).convert("RGBA")
                    im = self._cached_images[src]
                    tw = int(round(float(el.get("w", 480)) * sx))
                    th = int(round(float(el.get("h", 360)) * sy))
                    resized = im.resize((max(4, tw), max(4, th)), Image.Resampling.LANCZOS)
                    if e < 1.0:
                        r, g, b, a = resized.split()
                        a = a.point(lambda p: int(p * e))
                        resized = Image.merge("RGBA", (r, g, b, a))
                    px = int(round(float(el.get("x", 960)) * sx - tw * 0.5))
                    py = int(round(float(el.get("y", 540)) * sy - th * 0.5))
                    img.alpha_composite(resized, (px, py))

        if self.show_marker and active_cursor is not None:
            d = ImageDraw.Draw(img, "RGBA")
            self._draw_marker_cursor(d, active_cursor[0], active_cursor[1], sc)

        return img.convert("RGB")
