"""
Multi-layer parallax scene & environment animation engine for Jovibe Video Studio.

Supports:
  - Layered backgrounds (gradient sky, drifting clouds, distant silhouettes, swaying trees,
    buildings, road/sidewalk, warm study interior with desk/lamp/bookshelf/moon window)
  - Moving animated vehicles (Lagos yellow Danfo bus / campus shuttle / car) with rotating
    wheels, suspension bounce, headlights, brake lights, door animation, and synced vehicle audio cues
  - Custom uploaded background image / p5.brush watercolor plate compositing
  - Grounded props, warm radial lighting, subtle paper grain, and vignette
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from .animation import apply_easing, clamp01, lerp
from .drawing import (
    adjust_color,
    composite_glow,
    draw_contact_shadow,
    draw_organic_ellipse,
    draw_organic_polygon,
    draw_organic_stroke,
    generate_paper_grain_overlay,
    generate_paper_texture,
    generate_vertical_gradient,
    generate_vignette,
    hex_to_rgba,
    load_p5brush_plate,
)
from .utils import get_palette


class VehicleActor:
    """Animated 2D vehicle (Lagos Danfo bus or campus car) with rotating wheels, suspension, brakes & door."""

    def __init__(self, spec: dict[str, Any]):
        self.spec = spec
        self.vehicle_id = spec.get("id", "danfo_bus")
        self.kind = spec.get("kind", "danfo_bus")  # danfo_bus | campus_car
        self.start_x = float(spec.get("start_x", -0.25))  # normalized canvas width
        self.stop_x = float(spec.get("stop_x", 0.58))
        self.exit_x = float(spec.get("exit_x", 1.25))
        self.ground_y_frac = float(spec.get("ground_y", 0.83))
        self.enter_start = float(spec.get("enter_start", 0.5))
        self.brake_start = float(spec.get("brake_start", 3.2))
        self.stop_time = float(spec.get("stop_time", 4.1))
        self.door_open_time = float(spec.get("door_open_time", 4.5))
        self.depart_time = float(spec.get("depart_time", 99.0))
        self.depart_end = float(spec.get("depart_end", 103.0))
        self.scale = float(spec.get("scale", 1.0))

    def extract_audio_events(self) -> list[dict[str, Any]]:
        """Emit synchronized vehicle approach, braking, and door-slide/close audio events."""
        events = [
            {
                "time_sec": round(self.enter_start, 3),
                "sound_id": "vehicle_engine_approach",
                "duration_sec": round(max(1.2, self.stop_time - self.enter_start + 0.3), 3),
                "gain_db": -10.0,
                "source": f"{self.vehicle_id}:approach",
            },
            {
                "time_sec": round(self.brake_start, 3),
                "sound_id": "vehicle_brake_screech",
                "gain_db": -8.5,
                "source": f"{self.vehicle_id}:brake",
            },
            {
                "time_sec": round(self.door_open_time, 3),
                "sound_id": "vehicle_door_open",
                "gain_db": -7.5,
                "source": f"{self.vehicle_id}:door",
            },
        ]
        if self.depart_time < 90.0:
            events.append(
                {
                    "time_sec": round(self.depart_time, 3),
                    "sound_id": "vehicle_engine_depart",
                    "duration_sec": round(max(1.5, self.depart_end - self.depart_time), 3),
                    "gain_db": -9.5,
                    "source": f"{self.vehicle_id}:depart",
                }
            )
        return events

    def evaluate(self, t: float, width: int, height: int) -> dict[str, Any]:
        """Compute world position, wheel rotation, suspension pitch, brake light, and door slide."""
        x_norm = self.start_x
        braking = False
        moving_speed = 0.0
        if t <= self.enter_start:
            x_norm = self.start_x
        elif t < self.stop_time:
            u = clamp01((t - self.enter_start) / max(0.1, self.stop_time - self.enter_start))
            # Ease-out deceleration into bus stop
            e = apply_easing(u, "ease_out")
            x_norm = lerp(self.start_x, self.stop_x, e)
            moving_speed = max(0.0, 1.0 - u)
            braking = t >= self.brake_start
        elif t < self.depart_time:
            x_norm = self.stop_x
            braking = (t - self.stop_time) < 0.35
        elif t < self.depart_end:
            u = clamp01((t - self.depart_time) / max(0.1, self.depart_end - self.depart_time))
            e = apply_easing(u, "ease_in")
            x_norm = lerp(self.stop_x, self.exit_x, e)
            moving_speed = u
        else:
            x_norm = self.exit_x

        door_open = 0.0
        if t >= self.door_open_time and t < self.depart_time - 0.3:
            door_open = apply_easing(clamp01((t - self.door_open_time) / 0.45), "ease_out")
        elif t >= self.depart_time - 0.3 and t < self.depart_time:
            door_open = 1.0 - apply_easing(clamp01((t - (self.depart_time - 0.3)) / 0.3), "ease_in")

        cx = x_norm * width
        gy = self.ground_y_frac * height
        # Subtle engine idle vibration + brake dip pitch
        idle_vib = math.sin(t * 28.0) * (1.2 if moving_speed < 0.05 else 2.2)
        brake_dip = math.sin(clamp01((t - self.brake_start) / max(0.2, self.stop_time - self.brake_start)) * math.pi) * 3.5 if braking else 0.0
        return {
            "cx": cx,
            "gy": gy,
            "wheel_angle": cx * 0.032,
            "idle_y": idle_vib + brake_dip * 0.6,
            "braking": braking,
            "door_open": door_open,
            "moving_speed": moving_speed,
        }

    def draw(self, img: Image.Image, t: float, palette: dict[str, str], boil_step: int = 0) -> dict[str, Any]:
        w, h = img.size
        st = self.evaluate(t, w, h)
        cx, gy = st["cx"], st["gy"]
        if cx < -w * 0.45 or cx > w * 1.45:
            return st

        sc = (h / 1080.0) * self.scale
        bw = (410.0 if self.kind == "danfo_bus" else 310.0) * sc
        bh = (178.0 if self.kind == "danfo_bus" else 112.0) * sc
        wheel_r = (36.0 if self.kind == "danfo_bus" else 30.0) * sc
        ink = palette.get("ink", "#231B16")
        lw = max(2.2, 3.8 * sc)
        wobble = max(0.8, 1.5 * sc)
        body_col = palette.get("bus_yellow", "#E8A825") if self.kind == "danfo_bus" else palette.get("accent_cool", "#3A5D7A")
        stripe_col = palette.get("bus_stripe", "#2B2624")

        # Ground contact shadow
        draw_contact_shadow(img, cx, gy + 4 * sc, bw * 0.52, 16 * sc, color_hex=ink, alpha=110)

        draw = ImageDraw.Draw(img, "RGBA")
        by_bot = gy - wheel_r * 0.72 + st["idle_y"] * sc
        by_top = by_bot - bh

        # Main vehicle body silhouette
        if self.kind == "danfo_bus":
            body_pts = [
                (cx - bw * 0.50, by_bot),
                (cx - bw * 0.50, by_top + bh * 0.14),
                (cx - bw * 0.44, by_top),
                (cx + bw * 0.36, by_top),
                (cx + bw * 0.48, by_top + bh * 0.28),
                (cx + bw * 0.52, by_bot - bh * 0.14),
                (cx + bw * 0.50, by_bot),
            ]
        else:
            body_pts = [
                (cx - bw * 0.50, by_bot),
                (cx - bw * 0.48, by_top + bh * 0.38),
                (cx - bw * 0.24, by_top),
                (cx + bw * 0.18, by_top),
                (cx + bw * 0.36, by_top + bh * 0.40),
                (cx + bw * 0.52, by_top + bh * 0.52),
                (cx + bw * 0.50, by_bot),
            ]
        draw_organic_polygon(draw, body_pts, fill=body_col, outline=ink, outline_width=lw, wobble=wobble, seed_key=f"{self.vehicle_id}_body", boil_step=boil_step)

        # Iconic twin Lagos Danfo black stripes
        if self.kind == "danfo_bus":
            for sy_off in (0.58, 0.72):
                sy = by_top + bh * sy_off
                draw_organic_stroke(
                    draw,
                    [(cx - bw * 0.49, sy), (cx + bw * 0.50, sy)],
                    stripe_col,
                    width=max(3.0, 9.0 * sc),
                    wobble=wobble * 0.6,
                    seed_key=f"{self.vehicle_id}_st_{sy_off}",
                    boil_step=boil_step,
                )

        # Windows with warm interior tint
        win_col = "#D4E4ED"
        win_top = by_top + bh * 0.14
        win_bot = by_top + bh * 0.48
        if self.kind == "danfo_bus":
            for wi, (x0f, x1f) in enumerate([(-0.44, -0.22), (-0.18, 0.06), (0.10, 0.28), (0.31, 0.44)]):
                wpts = [
                    (cx + bw * x0f, win_top),
                    (cx + bw * x1f, win_top),
                    (cx + bw * (x1f + (0.03 if wi == 3 else 0.0)), win_bot),
                    (cx + bw * x0f, win_bot),
                ]
                draw_organic_polygon(draw, wpts, fill=win_col, outline=ink, outline_width=lw * 0.8, wobble=wobble * 0.6, seed_key=f"{self.vehicle_id}_w{wi}", boil_step=boil_step)

            # Sliding passenger door
            door_x0 = cx - bw * 0.02 + st["door_open"] * bw * 0.17
            door_x1 = door_x0 + bw * 0.16
            if st["door_open"] > 0.05:
                # Dark open doorway cavity
                cav = [(cx - bw * 0.02, win_top), (cx + bw * 0.14, win_top), (cx + bw * 0.14, by_bot - 4 * sc), (cx - bw * 0.02, by_bot - 4 * sc)]
                draw_organic_polygon(draw, cav, fill="#2A2422", outline=ink, outline_width=lw * 0.7, wobble=0.5, seed_key=f"{self.vehicle_id}_cav", boil_step=boil_step)
            door_pts = [(door_x0, win_top - 2 * sc), (door_x1, win_top - 2 * sc), (door_x1, by_bot - 3 * sc), (door_x0, by_bot - 3 * sc)]
            draw_organic_polygon(draw, door_pts, fill=adjust_color(body_col, 0.94), outline=ink, outline_width=lw * 0.85, wobble=wobble * 0.6, seed_key=f"{self.vehicle_id}_door", boil_step=boil_step)
        else:
            wpts = [(cx - bw * 0.22, by_top + bh * 0.12), (cx + bw * 0.15, by_top + bh * 0.12), (cx + bw * 0.30, by_top + bh * 0.44), (cx - bw * 0.36, by_top + bh * 0.44)]
            draw_organic_polygon(draw, wpts, fill=win_col, outline=ink, outline_width=lw * 0.8, wobble=wobble * 0.6, seed_key=f"{self.vehicle_id}_cw", boil_step=boil_step)

        # Headlight & Brake light glow
        hl_x, hl_y = cx + bw * 0.49, by_bot - bh * 0.24
        draw_organic_ellipse(draw, hl_x, hl_y, 9 * sc, 11 * sc, fill="#FFF2B2", outline=ink, outline_width=lw * 0.6, wobble=0.3, seed_key=f"{self.vehicle_id}_hl", boil_step=boil_step)
        composite_glow(img, hl_x + 28 * sc, hl_y + 4 * sc, int(max(12, 65 * sc)), "#FFE594", max_alpha=85)

        if st["braking"]:
            bl_x, bl_y = cx - bw * 0.49, by_bot - bh * 0.26
            draw_organic_ellipse(draw, bl_x, bl_y, 8 * sc, 12 * sc, fill="#EF4444", outline=ink, outline_width=lw * 0.6, wobble=0.3, seed_key=f"{self.vehicle_id}_bl", boil_step=boil_step)
            composite_glow(img, bl_x - 10 * sc, bl_y, int(max(12, 48 * sc)), "#FF4444", max_alpha=125)

        # Rotating Wheels with Spokes
        draw = ImageDraw.Draw(img, "RGBA")
        for wi, wx_off in enumerate((-0.30, 0.31)):
            wx = cx + bw * wx_off
            wy = gy - wheel_r
            draw_organic_ellipse(draw, wx, wy, wheel_r, wheel_r, fill="#2A2625", outline=ink, outline_width=lw, wobble=wobble * 0.5, seed_key=f"{self.vehicle_id}_wh{wi}", boil_step=boil_step)
            draw_organic_ellipse(draw, wx, wy, wheel_r * 0.52, wheel_r * 0.52, fill="#C8BEB0", outline=ink, outline_width=lw * 0.7, wobble=0.4, seed_key=f"{self.vehicle_id}_hub{wi}", boil_step=boil_step)
            # Rotating lug spokes show clear physical motion
            for sp in range(3):
                ang = st["wheel_angle"] + sp * (math.pi / 3.0)
                dx = math.cos(ang) * wheel_r * 0.46
                dy = math.sin(ang) * wheel_r * 0.46
                draw.line([(wx - dx, wy - dy), (wx + dx, wy + dy)], fill=hex_to_rgba(ink), width=max(1, int(round(2.5 * sc))))

        return st


class EnvironmentRenderer:
    """Renders multi-layer animated environments with parallax, wind sway, lighting, and custom plates."""

    def __init__(self, env_type: str = "lagos_morning_street", palette_name: str = "lagos_morning", custom_bg: str | None = None, p5_plate: str | None = None):
        self.env_type = env_type
        self.palette = get_palette(palette_name)
        self.custom_bg_path = custom_bg
        self.p5_plate_path = p5_plate
        self._cached_custom_bg: Image.Image | None = None
        self._cached_p5_plate: Image.Image | None = None

    def render_background(self, width: int, height: int, t: float, camera_x: float = 0.0, boil_step: int = 0) -> Image.Image:
        """Render all background environment layers for frame at time `t`."""
        if self.custom_bg_path and Path(self.custom_bg_path).is_file():
            if self._cached_custom_bg is None or self._cached_custom_bg.size != (width, height):
                self._cached_custom_bg = Image.open(self.custom_bg_path).convert("RGBA").resize((width, height), Image.Resampling.LANCZOS)
            return self._cached_custom_bg.copy()

        if self.env_type == "night_study_room":
            img = self._render_night_study(width, height, t, boil_step)
        elif self.env_type == "campus_walkway":
            img = self._render_campus_walkway(width, height, t, camera_x, boil_step)
        else:
            img = self._render_lagos_street(width, height, t, camera_x, boil_step)

        # Optional p5.brush watercolor plate overlay
        if self.p5_plate_path and Path(self.p5_plate_path).is_file():
            if self._cached_p5_plate is None or self._cached_p5_plate.size != (width, height):
                self._cached_p5_plate = load_p5brush_plate(self.p5_plate_path, (width, height))
            if self._cached_p5_plate is not None:
                img.alpha_composite(self._cached_p5_plate)

        return img

    def apply_atmosphere(self, img: Image.Image, vignette_strength: float = 0.24, grain_strength: float = 0.04) -> Image.Image:
        """Apply subtle warm paper grain and cinematic edge vignette over the composed frame."""
        w, h = img.size
        if grain_strength > 0:
            img.alpha_composite(generate_paper_grain_overlay(w, h, grain_strength))
        if vignette_strength > 0:
            img.alpha_composite(generate_vignette(w, h, self.palette.get("shadow", "#1E140E"), vignette_strength))
        return img

    def _render_lagos_street(self, w: int, h: int, t: float, cam_x: float, boil: int) -> Image.Image:
        pal = self.palette
        sc = h / 1080.0
        ink = pal.get("ink", "#231B16")
        lw = max(1.8, 3.0 * sc)
        wobble = max(0.8, 1.4 * sc)

        # Layer 0: Warm sunrise/morning sky gradient
        sky = generate_vertical_gradient(w, h, pal.get("sky_top", "#7FA9C2"), pal.get("sky_bottom", "#F6D4A2")).convert("RGBA")
        # Warm morning sun glow
        composite_glow(sky, w * 0.78 - cam_x * 0.05, h * 0.22, int(max(40, 220 * sc)), "#FFF1C1", max_alpha=150)

        draw = ImageDraw.Draw(sky, "RGBA")

        # Layer 1: Drifting soft hand-drawn clouds (parallax 0.08)
        for ci, (cx_f, cy_f, rx_f, speed) in enumerate([(0.18, 0.16, 0.09, 9.0), (0.56, 0.12, 0.11, 6.5), (0.86, 0.21, 0.075, 11.0)]):
            cx = ((cx_f * w + t * speed * sc - cam_x * 0.08) % (w * 1.25)) - w * 0.12
            cy = cy_f * h
            rx, ry = rx_f * w, rx_f * w * 0.34
            draw_organic_ellipse(draw, cx, cy, rx, ry, fill="#FCF6EB", outline=None, wobble=wobble, seed_key=f"cld_{ci}a", boil_step=boil)
            draw_organic_ellipse(draw, cx - rx * 0.45, cy + ry * 0.25, rx * 0.65, ry * 0.72, fill="#FAF0DE", outline=None, wobble=wobble, seed_key=f"cld_{ci}b", boil_step=boil)
            draw_organic_ellipse(draw, cx + rx * 0.48, cy + ry * 0.20, rx * 0.58, ry * 0.68, fill="#FAF0DE", outline=None, wobble=wobble, seed_key=f"cld_{ci}c", boil_step=boil)

        # Layer 2: Distant city & hill silhouettes (parallax 0.18)
        horizon_y = h * 0.62
        dist_col = pal.get("distant", "#9B98A3")
        hill_pts = [(0, horizon_y)]
        for i in range(9):
            hx = (i / 8.0) * w
            hy = horizon_y - (45 + 38 * math.sin(i * 1.3 + 0.4)) * sc
            hill_pts.append((hx, hy))
        hill_pts.extend([(w, horizon_y + 30 * sc), (0, horizon_y + 30 * sc)])
        draw_organic_polygon(draw, hill_pts, fill=dist_col, outline=None, wobble=wobble, seed_key="hills", boil_step=boil)

        # Distant warm buildings
        bld_specs = [
            (0.05, 0.11, 0.19, "#B68868"),
            (0.18, 0.09, 0.24, "#A77A5C"),
            (0.32, 0.13, 0.16, "#BE9272"),
            (0.62, 0.12, 0.21, "#A87C60"),
            (0.77, 0.14, 0.18, "#B88C6B"),
        ]
        for bi, (bx_f, bw_f, bh_f, bcol) in enumerate(bld_specs):
            bx = bx_f * w - cam_x * 0.22
            bw_p, bh_p = bw_f * w, bh_f * h
            by = horizon_y - bh_p + 25 * sc
            draw_organic_polygon(
                draw,
                [(bx, by), (bx + bw_p, by), (bx + bw_p, horizon_y + 30 * sc), (bx, horizon_y + 30 * sc)],
                fill=bcol,
                outline=adjust_color(ink, 1.0, 130),
                outline_width=lw * 0.7,
                wobble=wobble * 0.8,
                seed_key=f"bld_{bi}",
                boil_step=boil,
            )
            # Warm lit window grid
            for wy in range(3):
                for wx in range(2):
                    wx0 = bx + bw_p * (0.20 + wx * 0.38)
                    wy0 = by + bh_p * (0.16 + wy * 0.24)
                    draw.rectangle((wx0, wy0, wx0 + bw_p * 0.18, wy0 + bh_p * 0.11), fill=hex_to_rgba("#F7E5C4", 165))

        # Layer 3: Midground swaying trees & bus stop shelter (parallax 0.45)
        for ti, (tx_f, th_f) in enumerate([(0.12, 0.32), (0.48, 0.29), (0.89, 0.34)]):
            tx = tx_f * w - cam_x * 0.45
            base_y = h * 0.69
            sway = math.sin(t * 1.65 + ti * 1.9) * 14.0 * sc
            tr_top = (tx + sway * 0.45, base_y - th_f * h * 0.58)
            draw_organic_polygon(
                draw,
                [(tx - 16 * sc, base_y), (tx - 9 * sc + sway * 0.35, tr_top[1]), (tx + 9 * sc + sway * 0.35, tr_top[1]), (tx + 16 * sc, base_y)],
                fill="#6C4932",
                outline=ink,
                outline_width=lw * 0.9,
                wobble=wobble,
                seed_key=f"trunk_{ti}",
                boil_step=boil,
            )
            # Multi-puff foliage canopy swaying smoothly in the breeze
            f_dark = pal.get("foliage_dark", "#3B5E3C")
            f_light = pal.get("foliage_light", "#618B4E")
            cr = 78 * sc
            draw_organic_ellipse(draw, tr_top[0] - cr * 0.55 + sway * 0.6, tr_top[1] + cr * 0.1, cr * 0.82, cr * 0.68, fill=f_dark, outline=ink, outline_width=lw * 0.85, wobble=wobble * 1.2, seed_key=f"fol_{ti}a", boil_step=boil)
            draw_organic_ellipse(draw, tr_top[0] + cr * 0.52 + sway * 0.7, tr_top[1] + cr * 0.08, cr * 0.78, cr * 0.66, fill=f_dark, outline=ink, outline_width=lw * 0.85, wobble=wobble * 1.2, seed_key=f"fol_{ti}b", boil_step=boil)
            draw_organic_ellipse(draw, tr_top[0] + sway * 0.85, tr_top[1] - cr * 0.32, cr * 0.92, cr * 0.72, fill=f_light, outline=ink, outline_width=lw * 0.9, wobble=wobble * 1.2, seed_key=f"fol_{ti}c", boil_step=boil)

        # Bus stop sign post (story anchor)
        bs_x = w * 0.34 - cam_x * 0.65
        bs_y = h * 0.71
        draw_organic_stroke(draw, [(bs_x, bs_y), (bs_x, bs_y - 180 * sc)], "#3E3734", width=max(3.0, 6.0 * sc), wobble=0.7, seed_key="bspole", boil_step=boil)
        draw_organic_polygon(
            draw,
            [(bs_x - 36 * sc, bs_y - 205 * sc), (bs_x + 36 * sc, bs_y - 205 * sc), (bs_x + 36 * sc, bs_y - 148 * sc), (bs_x - 36 * sc, bs_y - 148 * sc)],
            fill=pal.get("accent_cool", "#2D5D7B"),
            outline=ink,
            outline_width=lw * 0.85,
            wobble=0.8,
            seed_key="bssign",
            boil_step=boil,
        )

        # Layer 4: Sidewalk, curb & asphalt road
        sidewalk_y = h * 0.67
        road_y = h * 0.76
        draw.rectangle((0, sidewalk_y, w, road_y), fill=hex_to_rgba(pal.get("ground", "#B58D64")))
        draw_organic_stroke(draw, [(0, sidewalk_y), (w, sidewalk_y)], ink, width=lw, wobble=wobble, seed_key="sw_top", boil_step=boil)
        draw.rectangle((0, road_y - 8 * sc, w, road_y + 4 * sc), fill=hex_to_rgba("#D7C4A3"))
        draw_organic_stroke(draw, [(0, road_y), (w, road_y)], ink, width=lw, wobble=wobble, seed_key="curb", boil_step=boil)
        draw.rectangle((0, road_y + 2 * sc, w, h), fill=hex_to_rgba(pal.get("road", "#4D4948")))

        # Road dashed markings
        dash_y = h * 0.885
        for di in range(10):
            dx0 = ((di * 230 * sc - cam_x * 1.0) % (w + 260 * sc)) - 130 * sc
            draw_organic_polygon(
                draw,
                [(dx0, dash_y - 6 * sc), (dx0 + 115 * sc, dash_y - 6 * sc), (dx0 + 108 * sc, dash_y + 6 * sc), (dx0 - 7 * sc, dash_y + 6 * sc)],
                fill=pal.get("road_marking", "#F4DFB0"),
                outline=None,
                wobble=0.6,
                seed_key=f"dash_{di}",
                boil_step=boil,
            )

        # Ambient birds gliding gently in sky
        for bi in range(3):
            bx = ((w * (0.2 + bi * 0.08) + t * (45 + bi * 8) * sc) % (w * 1.15)) - w * 0.07
            by = h * (0.14 + bi * 0.03) + math.sin(t * 2.5 + bi) * 8 * sc
            flap = math.sin(t * 8.5 + bi * 1.4) * 7 * sc
            draw.line([(bx - 12 * sc, by + flap), (bx, by), (bx + 12 * sc, by + flap)], fill=hex_to_rgba(ink, 175), width=max(1, int(2.2 * sc)))

        return sky

    def _render_campus_walkway(self, w: int, h: int, t: float, cam_x: float, boil: int) -> Image.Image:
        img = self._render_lagos_street(w, h, t, cam_x, boil)
        # Warm golden sunbeams over campus
        sc = h / 1080.0
        composite_glow(img, w * 0.25, h * 0.25, int(max(40, 260 * sc)), "#FDE6B0", max_alpha=75)
        return img

    def _render_night_study(self, w: int, h: int, t: float, boil: int) -> Image.Image:
        """
        Elevated hand-drawn night study room inspired by the user's reference image:
        warm wooden wall, bookshelf, framed mountain sketch, moonlit night window,
        soft flickering radial desk lamp glow, wooden desk, and open lined notebook.
        """
        pal = get_palette("night_study")
        sc = h / 1080.0
        ink = pal["ink"]
        lw = max(2.0, 3.2 * sc)
        wobble = max(0.8, 1.3 * sc)

        img = generate_paper_texture(w, h, pal["wall_base"], grain_strength=6.5).convert("RGBA")
        draw = ImageDraw.Draw(img, "RGBA")

        # Organic wooden wall planks (soft irregular hand-drawn lines, not rigid stripes)
        plank_step = int(max(24, 52 * sc))
        for py in range(plank_step, int(h * 0.72), plank_step):
            draw_organic_stroke(draw, [(0, py), (w, py)], adjust_color(pal["wall_plank"], 0.85, 115), width=max(1.2, 2.0 * sc), wobble=wobble * 1.2, seed_key=f"plk_{py}", boil_step=boil)

        # Bookshelf on upper left
        sh_x0, sh_x1, sh_y = w * 0.08, w * 0.36, h * 0.24
        draw_organic_polygon(draw, [(sh_x0, sh_y), (sh_x1, sh_y), (sh_x1, sh_y + 22 * sc), (sh_x0, sh_y + 22 * sc)], fill="#5B3B25", outline=ink, outline_width=lw, wobble=wobble, seed_key="shelf", boil_step=boil)
        book_cols = ["#7F4A31", "#B06A3E", "#463B37", "#A46137", "#674333", "#3D5A6C"]
        for bi, bcol in enumerate(book_cols):
            bx = sh_x0 + 18 * sc + bi * 46 * sc
            bh = (92 + (bi % 3) * 14) * sc
            draw_organic_polygon(draw, [(bx, sh_y - bh), (bx + 36 * sc, sh_y - bh), (bx + 36 * sc, sh_y), (bx, sh_y)], fill=bcol, outline=ink, outline_width=lw * 0.8, wobble=wobble * 0.7, seed_key=f"bk_{bi}", boil_step=boil)
            draw_organic_stroke(draw, [(bx + 7 * sc, sh_y - bh + 16 * sc), (bx + 29 * sc, sh_y - bh + 16 * sc)], "#E6CEAA", width=max(1.5, 2.5 * sc), wobble=0.3, seed_key=f"bks_{bi}", boil_step=boil)

        # Framed mountain picture on mid-left wall
        fx0, fy0, fx1, fy1 = w * 0.09, h * 0.32, w * 0.33, h * 0.50
        draw_organic_polygon(draw, [(fx0, fy0), (fx1, fy0), (fx1, fy1), (fx0, fy1)], fill="#B67C52", outline=ink, outline_width=lw, wobble=wobble, seed_key="frame", boil_step=boil)
        draw_organic_stroke(draw, [(fx0 + 20 * sc, fy1 - 24 * sc), (fx0 + 80 * sc, fy0 + 52 * sc), (fx0 + 125 * sc, fy1 - 48 * sc), (fx1 - 75 * sc, fy0 + 38 * sc), (fx1 - 18 * sc, fy1 - 22 * sc)], "#46352B", width=lw, wobble=wobble * 0.7, seed_key="mtn", boil_step=boil)

        # Night Window on right with glowing moon and twinkling stars
        wx0, wy0, wx1, wy1 = w * 0.67, h * 0.09, w * 0.91, h * 0.49
        draw_organic_polygon(draw, [(wx0, wy0), (wx1, wy0), (wx1, wy1), (wx0, wy1)], fill=pal["window_sky"], outline=ink, outline_width=lw * 1.1, wobble=wobble, seed_key="win", boil_step=boil)
        # Twinkling stars
        for si, (sxf, syf) in enumerate([(0.72, 0.16), (0.76, 0.24), (0.83, 0.36), (0.71, 0.39)]):
            tw = 0.55 + 0.45 * math.sin(t * 2.8 + si * 2.1)
            r = (2.5 + 1.8 * tw) * sc
            sx_p, sy_p = w * sxf, h * syf
            draw.ellipse((sx_p - r, sy_p - r, sx_p + r, sy_p + r), fill=hex_to_rgba("#F8ECC2", int(220 * tw)))
        # Moon + soft moon glow
        mx, my = w * 0.85, h * 0.18
        draw_organic_ellipse(draw, mx, my, 32 * sc, 32 * sc, fill=pal["moon"], outline=None, wobble=0.7, seed_key="moon", boil_step=boil)
        composite_glow(img, mx, my, int(max(24, 95 * sc)), pal["moon"], max_alpha=65)
        draw = ImageDraw.Draw(img, "RGBA")
        # Window mullions
        draw_organic_stroke(draw, [((wx0 + wx1) * 0.5, wy0), ((wx0 + wx1) * 0.5, wy1)], "#E8D2A6", width=max(3.0, 5.5 * sc), wobble=0.5, seed_key="winv", boil_step=boil)
        draw_organic_stroke(draw, [(wx0, (wy0 + wy1) * 0.5), (wx1, (wy0 + wy1) * 0.5)], "#E8D2A6", width=max(3.0, 5.5 * sc), wobble=0.5, seed_key="winh", boil_step=boil)

        # Wooden Study Desk
        desk_y = h * 0.69
        draw_organic_polygon(draw, [(0, desk_y), (w, desk_y), (w, h), (0, h)], fill=pal["desk"], outline=ink, outline_width=lw * 1.1, wobble=wobble * 0.7, seed_key="desk", boil_step=boil)

        # Open Lined Notebook on Desk
        nb_cx, nb_cy = w * 0.49, h * 0.79
        nb_w, nb_h = 340 * sc, 130 * sc
        draw_organic_polygon(draw, [(nb_cx - nb_w * 0.5, nb_cy - nb_h * 0.45), (nb_cx, nb_cy - nb_h * 0.38), (nb_cx + nb_w * 0.5, nb_cy - nb_h * 0.45), (nb_cx + nb_w * 0.53, nb_cy + nb_h * 0.48), (nb_cx, nb_cy + nb_h * 0.42), (nb_cx - nb_w * 0.53, nb_cy + nb_h * 0.48)], fill=pal["notebook"], outline=ink, outline_width=lw * 0.9, wobble=wobble * 0.7, seed_key="nb", boil_step=boil)
        draw_organic_stroke(draw, [(nb_cx, nb_cy - nb_h * 0.38), (nb_cx, nb_cy + nb_h * 0.42)], "#8E7358", width=lw * 0.7, wobble=0.4, seed_key="nbmid", boil_step=boil)
        for li in range(5):
            ly = nb_cy - nb_h * 0.25 + li * 20 * sc
            draw_organic_stroke(draw, [(nb_cx - nb_w * 0.42, ly), (nb_cx - 18 * sc, ly + 3 * sc)], "#A89378", width=max(1.2, 2.0 * sc), wobble=0.4, seed_key=f"nbl_{li}", boil_step=boil)
            draw_organic_stroke(draw, [(nb_cx + 18 * sc, ly + 3 * sc), (nb_cx + nb_w * 0.42, ly)], "#A89378", width=max(1.2, 2.0 * sc), wobble=0.4, seed_key=f"nbr_{li}", boil_step=boil)

        # Warm Desk Lamp on right + flickering soft radial warm glow
        lx, ly = w * 0.79, h * 0.55
        draw_organic_stroke(draw, [(lx + 24 * sc, desk_y + 18 * sc), (lx + 10 * sc, ly + 35 * sc)], "#3C271B", width=max(4.0, 9.0 * sc), wobble=0.5, seed_key="larm", boil_step=boil)
        draw_organic_ellipse(draw, lx + 24 * sc, desk_y + 20 * sc, 42 * sc, 14 * sc, fill="#3C271B", outline=ink, outline_width=lw * 0.8, wobble=0.5, seed_key="lbase", boil_step=boil)
        shade_pts = [(lx - 35 * sc, ly - 32 * sc), (lx + 38 * sc, ly - 15 * sc), (lx + 54 * sc, ly + 42 * sc), (lx - 52 * sc, ly + 22 * sc)]
        draw_organic_polygon(draw, shade_pts, fill=pal["lamp_shade"], outline=ink, outline_width=lw, wobble=wobble * 0.7, seed_key="lshade", boil_step=boil)

        flicker = 1.0 + 0.04 * math.sin(t * 5.2) + 0.02 * math.sin(t * 13.7)
        composite_glow(img, lx - 48 * sc, ly + 72 * sc, int(max(60, 310 * sc * flicker)), pal["lamp_glow"], max_alpha=int(155 * flicker))
        composite_glow(img, nb_cx + 40 * sc, nb_cy, int(max(50, 240 * sc)), pal["lamp_glow"], max_alpha=75)

        return img
