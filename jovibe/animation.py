"""
Animation engine implementing keyframes, motion curves, and the 12 principles of animation:
  1. Squash and stretch      7. Arcs
  2. Anticipation            8. Secondary action
  3. Staging                 9. Timing and spacing
  4. Straight-ahead action  10. Exaggeration
  5. Pose-to-pose           11. Solid drawing (handled with character rig)
  6. Follow-through &       12. Holds, pauses & ease-in/ease-out
     overlapping action
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable


def clamp01(u: float) -> float:
    return 0.0 if u < 0.0 else (1.0 if u > 1.0 else u)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


# ---------------------------------------------------------------------------
# Easing & Motion Curves (Ease-in / Ease-out / Overshoot / Anticipation / Hold)
# ---------------------------------------------------------------------------

def ease_linear(u: float) -> float:
    return clamp01(u)


def ease_in_quad(u: float) -> float:
    u = clamp01(u)
    return u * u


def ease_out_quad(u: float) -> float:
    u = clamp01(u)
    return 1.0 - (1.0 - u) * (1.0 - u)


def ease_in_out_cubic(u: float) -> float:
    u = clamp01(u)
    return 4.0 * u * u * u if u < 0.5 else 1.0 - ((-2.0 * u + 2.0) ** 3) / 2.0


def ease_out_cubic(u: float) -> float:
    u = clamp01(u)
    return 1.0 - (1.0 - u) ** 3


def ease_in_cubic(u: float) -> float:
    u = clamp01(u)
    return u * u * u


def ease_out_back(u: float, overshoot: float = 1.4) -> float:
    """Smooth overshoot & settle (follow-through principle)."""
    u = clamp01(u)
    c1 = overshoot
    c3 = c1 + 1.0
    return 1.0 + c3 * ((u - 1.0) ** 3) + c1 * ((u - 1.0) ** 2)


def ease_in_back(u: float, pullback: float = 1.35) -> float:
    """Pullback before forward launch (anticipation principle)."""
    u = clamp01(u)
    c1 = pullback
    c3 = c1 + 1.0
    return c3 * u * u * u - c1 * u * u


def ease_in_out_back(u: float, strength: float = 1.2) -> float:
    """Anticipation pullback + follow-through settle."""
    u = clamp01(u)
    c2 = strength * 1.525
    if u < 0.5:
        return (((2.0 * u) ** 2) * ((c2 + 1.0) * 2.0 * u - c2)) / 2.0
    return (((2.0 * u - 2.0) ** 2) * ((c2 + 1.0) * (u * 2.0 - 2.0) + c2) + 2.0) / 2.0


def ease_hold(u: float) -> float:
    """Stepped hold until the final instant (holds & pauses / acting snaps)."""
    return 1.0 if u >= 1.0 else 0.0


def ease_snap(u: float) -> float:
    """Fast 2-3 frame acting snap (sharp ease-out with slight settle)."""
    u = clamp01(u)
    return 1.0 - (1.0 - u) ** 4


EASINGS: dict[str, Callable[[float], float]] = {
    "linear": ease_linear,
    "ease_in": ease_in_cubic,
    "ease_out": ease_out_cubic,
    "ease_in_out": ease_in_out_cubic,
    "ease_in_quad": ease_in_quad,
    "ease_out_quad": ease_out_quad,
    "anticipation": ease_in_back,
    "follow_through": ease_out_back,
    "overshoot": ease_out_back,
    "anticipate_settle": ease_in_out_back,
    "hold": ease_hold,
    "snap": ease_snap,
}


def apply_easing(u: float, name: str = "ease_in_out") -> float:
    fn = EASINGS.get(name, ease_in_out_cubic)
    return fn(u)


# ---------------------------------------------------------------------------
# Keyframe Track (Pose-to-Pose Interpolation + Holds)
# ---------------------------------------------------------------------------

@dataclass
class Keyframe:
    time: float
    value: float
    easing: str = "ease_in_out"


@dataclass
class AnimationTrack:
    """Scalar keyframe track supporting pose-to-pose interpolation, holds, and easing."""

    keyframes: list[Keyframe] = field(default_factory=list)
    default: float = 0.0

    def add(self, time: float, value: float, easing: str = "ease_in_out") -> "AnimationTrack":
        self.keyframes.append(Keyframe(float(time), float(value), easing))
        self.keyframes.sort(key=lambda k: k.time)
        return self

    def sample(self, t: float) -> float:
        if not self.keyframes:
            return self.default
        if t <= self.keyframes[0].time:
            return self.keyframes[0].value
        if t >= self.keyframes[-1].time:
            return self.keyframes[-1].value
        for i in range(len(self.keyframes) - 1):
            k0 = self.keyframes[i]
            k1 = self.keyframes[i + 1]
            if k0.time <= t <= k1.time:
                span = k1.time - k0.time
                if span <= 1e-6:
                    return k1.value
                u = (t - k0.time) / span
                e = apply_easing(u, k1.easing)
                return lerp(k0.value, k1.value, e)
        return self.keyframes[-1].value

    @classmethod
    def from_list(cls, items: list[dict | list | tuple], default: float = 0.0) -> "AnimationTrack":
        track = cls(default=default)
        for item in items:
            if isinstance(item, dict):
                track.add(item["t"], item["v"], item.get("ease", "ease_in_out"))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                ease = item[2] if len(item) >= 3 else "ease_in_out"
                track.add(float(item[0]), float(item[1]), str(ease))
        return track


# ---------------------------------------------------------------------------
# 12 Principles Helpers
# ---------------------------------------------------------------------------

def squash_and_stretch(stretch_y: float) -> tuple[float, float]:
    """
    Volume-preserving squash & stretch: returns (scale_x, scale_y).
    stretch_y > 1.0 stretches vertically and narrows horizontally;
    stretch_y < 1.0 squashes vertically and widens horizontally.
    """
    sy = max(0.65, min(1.45, stretch_y))
    sx = 1.0 / math.sqrt(sy)
    return sx, sy


def arc_position(
    p0: tuple[float, float],
    p1: tuple[float, float],
    u: float,
    arc_height: float = -35.0,
    easing: str = "ease_in_out",
) -> tuple[float, float]:
    """
    Move a point or limb along a natural quadratic Bezier arc (Arcs principle)
    instead of robotic straight-line interpolation.
    """
    e = apply_easing(u, easing)
    mx = (p0[0] + p1[0]) * 0.5
    my = (p0[1] + p1[1]) * 0.5 + arc_height
    inv = 1.0 - e
    x = inv * inv * p0[0] + 2.0 * inv * e * mx + e * e * p1[0]
    y = inv * inv * p0[1] + 2.0 * inv * e * my + e * e * p1[1]
    return x, y


def secondary_lag_sample(track: AnimationTrack, t: float, lag_sec: float = 0.09, damping: float = 0.82) -> float:
    """
    Overlapping action / follow-through: sample a parent motion slightly delayed
    with natural overshoot damping (used for backpacks, hair, coats, and sleeves).
    """
    delayed = track.sample(max(0.0, t - lag_sec))
    current = track.sample(t)
    return lerp(current, delayed, damping)


def anticipation_pulse(t: float, action_start: float, lead_sec: float = 0.16, magnitude: float = 1.0) -> float:
    """
    Returns a smooth negative pullback (-magnitude .. 0) right before action_start,
    creating visible anticipation before an arm raise, turn, or step.
    """
    t0 = action_start - lead_sec
    if t <= t0 or t >= action_start:
        return 0.0
    u = (t - t0) / max(lead_sec, 1e-4)
    return -magnitude * math.sin(u * math.pi)


def natural_blink_factor(t: float, seed: float = 0.0, interval: float = 3.6, forced_blinks: list[float] | None = None) -> float:
    """
    Returns eye openness 1.0 (open) down to 0.0 (closed) with crisp 2-3 frame cartoon blinks (~0.13s).
    Supports forced blinks (e.g. 2-frame blink right before an expression change).
    """
    blink_half = 0.065
    if forced_blinks:
        for bt in forced_blinks:
            dt = abs(t - bt)
            if dt < blink_half:
                return max(0.0, (dt / blink_half) ** 1.6)
    # Periodic natural blink with mild organic variation
    cycle_idx = int((t + seed) / interval)
    jitter = ((cycle_idx * 1.6180339) % 1.0 - 0.5) * 0.9
    center = (cycle_idx + 0.65) * interval - seed + jitter
    dt = abs(t - center)
    if dt < blink_half:
        return max(0.0, (dt / blink_half) ** 1.6)
    return 1.0


def breathing_wave(t: float, rate_hz: float = 0.32, amplitude: float = 1.0, phase: float = 0.0) -> float:
    """Asymmetric organic breathing curve (gentle inhale, relaxed exhale)."""
    raw = math.sin(2.0 * math.pi * rate_hz * t + phase)
    return amplitude * (0.5 + 0.5 * raw) ** 1.25
