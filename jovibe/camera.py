"""
Camera engine for Jovibe Video Studio.

Supports:
  - Camera position (pan X/Y), zoom (push-in / pull-out), subject tracking
  - Cinematography shot-size framing presets:
      wide, establishing, medium, close_up, extreme_close_up, over_the_shoulder, insert, tracking
  - Smooth eased camera moves on oversampled canvas (strictly disabled on static whiteboard holds!)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from PIL import Image

from .animation import apply_easing, clamp01, lerp


SHOT_SIZE_ZOOM_DEFAULTS: dict[str, tuple[float, float]] = {
    "establishing": (1.00, 1.08),
    "wide": (1.00, 1.06),
    "medium": (1.12, 1.22),
    "close_up": (1.38, 1.52),
    "extreme_close_up": (1.65, 1.80),
    "over_the_shoulder": (1.25, 1.35),
    "insert": (1.42, 1.52),
    "tracking": (1.08, 1.14),
    "static": (1.00, 1.00),
}


@dataclass
class CameraMove:
    """Declarative camera instruction for a shot."""

    shot_size: str = "wide"
    zoom_start: float | None = None
    zoom_end: float | None = None
    focus_x_start: float = 0.5  # normalized 0..1
    focus_y_start: float = 0.5
    focus_x_end: float = 0.5
    focus_y_end: float = 0.5
    easing: str = "ease_in_out"
    track_target: str | None = None  # optional character_id or vehicle_id
    track_strength: float = 0.55

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "CameraMove":
        if not data:
            return cls()
        return cls(
            shot_size=str(data.get("shot_size", "wide")),
            zoom_start=data.get("zoom_start"),
            zoom_end=data.get("zoom_end"),
            focus_x_start=float(data.get("focus_x_start", data.get("focus_x", 0.5))),
            focus_y_start=float(data.get("focus_y_start", data.get("focus_y", 0.5))),
            focus_x_end=float(data.get("focus_x_end", data.get("focus_x", 0.5))),
            focus_y_end=float(data.get("focus_y_end", data.get("focus_y", 0.5))),
            easing=str(data.get("easing", "ease_in_out")),
            track_target=data.get("track_target"),
            track_strength=float(data.get("track_strength", 0.55)),
        )


class CameraEngine:
    """Computes framed viewport crops & zoom transforms cleanly without edge black bars."""

    def __init__(self, move: CameraMove):
        self.move = move
        dz0, dz1 = SHOT_SIZE_ZOOM_DEFAULTS.get(move.shot_size, (1.0, 1.06))
        self.z0 = float(move.zoom_start) if move.zoom_start is not None else dz0
        self.z1 = float(move.zoom_end) if move.zoom_end is not None else dz1

    def sample(
        self,
        t: float,
        duration: float,
        target_pos_norm: tuple[float, float] | None = None,
    ) -> dict[str, float]:
        u = clamp01(t / max(duration, 1e-4))
        e = apply_easing(u, self.move.easing)
        zoom = max(1.0, lerp(self.z0, self.z1, e))
        fx = lerp(self.move.focus_x_start, self.move.focus_x_end, e)
        fy = lerp(self.move.focus_y_start, self.move.focus_y_end, e)
        if target_pos_norm is not None and self.move.track_target:
            tx, ty = target_pos_norm
            fx = lerp(fx, clamp01(tx), self.move.track_strength)
            fy = lerp(fy, clamp01(ty), self.move.track_strength * 0.6)
        return {"zoom": zoom, "focus_x": fx, "focus_y": fy}

    def apply(
        self,
        frame: Image.Image,
        t: float,
        duration: float,
        out_size: tuple[int, int],
        target_pos_norm: tuple[float, float] | None = None,
    ) -> Image.Image:
        """Apply smooth sub-pixel camera crop/zoom onto `frame` and return RGB image at `out_size`."""
        st = self.sample(t, duration, target_pos_norm)
        zoom = st["zoom"]
        fw, fh = frame.size
        ow, oh = out_size

        if zoom <= 1.0005 and (fw, fh) == (ow, oh):
            return frame.convert("RGB")

        crop_w = fw / zoom
        crop_h = fh / zoom
        cx = st["focus_x"] * fw
        cy = st["focus_y"] * fh
        x0 = max(0.0, min(fw - crop_w, cx - crop_w * 0.5))
        y0 = max(0.0, min(fh - crop_h, cy - crop_h * 0.5))
        box = (x0, y0, x0 + crop_w, y0 + crop_h)
        cropped = frame.crop(box).resize((ow, oh), Image.Resampling.LANCZOS)
        return cropped.convert("RGB")
