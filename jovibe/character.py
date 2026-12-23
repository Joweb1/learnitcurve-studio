"""
Character Management & Hierarchical Articulated 2D Rig Engine for Jovibe Video Studio.

Features:
  - Reusable JSON Character Sheets (id, proportions, colors, hairstyle, clothing, reference_image)
  - Connected forward-kinematic skeleton (hip -> torso -> neck -> head,
    shoulders -> upper_arm -> elbow -> forearm -> hand, hips -> thigh -> knee -> shin -> foot)
  - Grounded walking & running cycles (alternating legs, heel-toe foot contact, hip bounce,
    arm counterbalance, torso lean, secondary backpack & head follow-through)
  - Expressive acting: gaze direction, automatic/forced 2-frame blinks, eyebrows,
    8 emotion states, mouth shapes/lip-sync, breathing, head tilt/turn, arm gestures, sitting/writing
  - Emits exact AudioEvent cues (e.g., footstep timestamps) synchronized to limb contact!
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from .animation import (
    anticipation_pulse,
    apply_easing,
    breathing_wave,
    clamp01,
    lerp,
    natural_blink_factor,
    squash_and_stretch,
)
from .drawing import (
    adjust_color,
    draw_contact_shadow,
    draw_organic_ellipse,
    draw_organic_polygon,
    draw_organic_stroke,
    draw_tapered_limb,
    hex_to_rgba,
)


@dataclass
class CharacterSpec:
    """Reusable character model sheet ensuring visual consistency across all scenes."""

    char_id: str
    name: str
    height_px: float = 340.0
    skin: str = "#9E5B37"
    skin_shadow: str = "#7A4225"
    hair: str = "#221813"
    hairstyle: str = "coils_short"  # coils_short | fade | braids | afro_puff | teacher_bun
    shirt: str = "#F2ECE1"
    shirt_accent: str = "#D97736"
    pants: str = "#323B4C"
    shoes: str = "#26201D"
    backpack: str = "#3A405A"
    has_backpack: bool = True
    ink: str = "#231914"
    reference_image: str | None = None
    proportions: dict[str, float] = field(
        default_factory=lambda: {
            "head_scale": 1.0,
            "torso_width": 1.0,
            "limb_thickness": 1.0,
        }
    )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CharacterSpec":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)

    @classmethod
    def load(cls, path: str | Path) -> "CharacterSpec":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def to_dict(self) -> dict[str, Any]:
        return {
            "char_id": self.char_id,
            "name": self.name,
            "height_px": self.height_px,
            "skin": self.skin,
            "skin_shadow": self.skin_shadow,
            "hair": self.hair,
            "hairstyle": self.hairstyle,
            "shirt": self.shirt,
            "shirt_accent": self.shirt_accent,
            "pants": self.pants,
            "shoes": self.shoes,
            "backpack": self.backpack,
            "has_backpack": self.has_backpack,
            "ink": self.ink,
            "reference_image": self.reference_image,
            "proportions": dict(self.proportions),
        }


# Built-in reusable Nigerian student & educator character presets
DEFAULT_CHARACTERS: dict[str, CharacterSpec] = {
    "tunde_student": CharacterSpec(
        char_id="tunde_student",
        name="Tunde",
        height_px=340.0,
        skin="#A45E3B",
        skin_shadow="#7E4326",
        hair="#211611",
        hairstyle="coils_short",
        shirt="#F4EEE3",
        shirt_accent="#C96A2B",
        pants="#2F3B4D",
        shoes="#2B211C",
        backpack="#394058",
        has_backpack=True,
    ),
    "amara_student": CharacterSpec(
        char_id="amara_student",
        name="Amara",
        height_px=330.0,
        skin="#8D4C2D",
        skin_shadow="#68351D",
        hair="#1D1410",
        hairstyle="afro_puff",
        shirt="#E89A3C",
        shirt_accent="#2D5D7B",
        pants="#2A3342",
        shoes="#251E1B",
        backpack="#5B3A29",
        has_backpack=True,
    ),
    "ada_teacher": CharacterSpec(
        char_id="ada_teacher",
        name="Ms. Ada",
        height_px=350.0,
        skin="#935131",
        skin_shadow="#6F3920",
        hair="#1E1410",
        hairstyle="teacher_bun",
        shirt="#2B5D7A",
        shirt_accent="#E6A942",
        pants="#282F3A",
        shoes="#2A1F1A",
        backpack="#4B362A",
        has_backpack=False,
    ),
}


@dataclass
class CharacterPose:
    """Resolved pose of every joint & facial controller for a single frame."""

    x: float = 0.0
    ground_y: float = 0.0
    facing: int = 1  # +1 right, -1 left
    scale: float = 1.0
    squash_y: float = 1.0

    # Body articulation (angles in degrees; 0 = straight down for limbs, 0 = upright for torso/head)
    hip_bob_y: float = 0.0
    torso_lean: float = 0.0
    breath: float = 0.0
    head_tilt: float = 0.0
    head_yaw: float = 0.25  # -1 left, 0 front, +1 right (relative to facing)

    # Limbs (far = back limb, near = front limb)
    far_thigh_deg: float = 4.0
    far_knee_deg: float = -4.0
    near_thigh_deg: float = -4.0
    near_knee_deg: float = -4.0

    far_upper_arm_deg: float = 10.0
    far_elbow_deg: float = 14.0
    near_upper_arm_deg: float = -8.0
    near_elbow_deg: float = 16.0

    # Secondary motion
    backpack_swing_deg: float = 0.0
    backpack_bob_y: float = 0.0

    # Facial acting
    emotion: str = "neutral"  # neutral|focused|happy|surprised|determined|tired|worried|proud
    eye_open: float = 1.0
    look_x: float = 0.25  # -1..+1
    look_y: float = 0.0   # -1..+1
    mouth_open: float = 0.0  # 0..1 (for talking / gasp)
    seated: bool = False
    holding_pencil: bool = False


class CharacterRig:
    """Evaluates scripted character actions over time and renders the articulated 2D character."""

    def __init__(self, spec: CharacterSpec):
        self.spec = spec

    @staticmethod
    def extract_footstep_events(actions: list[dict[str, Any]], char_id: str = "char") -> list[dict[str, Any]]:
        """
        Inspect walk/run action blocks and compute exact ground-contact footstep timestamps
        so foley footsteps lock to visible foot strikes.
        """
        events: list[dict[str, Any]] = []
        for act in actions:
            kind = act.get("type", "stand")
            if kind not in {"walk", "run"}:
                continue
            t0 = float(act.get("start", 0.0))
            t1 = float(act.get("end", t0))
            freq = float(act.get("step_hz", 1.85 if kind == "walk" else 2.85))
            if t1 <= t0 or freq <= 0:
                continue
            # Two foot strikes per full cycle (phase 0.25 and 0.75)
            step_interval = 0.5 / freq
            t = t0 + step_interval * 0.45
            idx = 0
            while t < t1 - 0.05:
                events.append(
                    {
                        "time_sec": round(t, 3),
                        "sound_id": "foley_footstep_soft" if idx % 2 == 0 else "foley_footstep_gravel",
                        "gain_db": -9.0 if kind == "walk" else -6.5,
                        "source": f"{char_id}:{kind}:step_{idx}",
                    }
                )
                t += step_interval
                idx += 1
        return events

    def evaluate_pose(
        self,
        t: float,
        base_x: float,
        ground_y: float,
        actions: list[dict[str, Any]],
        facing: int = 1,
        scale: float = 1.0,
        speech_energy: float = 0.0,
    ) -> CharacterPose:
        """
        Evaluate a sequence of timed character actions (stand, blink, look, head_turn,
        raise_arm, wave, walk, run, sit_study, react) with smooth blending, anticipation,
        squash & stretch, overlapping secondary motion, and 2-frame blinks on emotion shifts.
        """
        pose = CharacterPose(
            x=base_x,
            ground_y=ground_y,
            facing=facing,
            scale=scale,
            breath=breathing_wave(t, rate_hz=0.34, amplitude=1.0),
        )

        # Collect forced blinks right before emotional expression transitions
        forced_blinks: list[float] = []
        prev_emo = "neutral"
        cur_x = base_x

        for act in sorted(actions, key=lambda a: float(a.get("start", 0.0))):
            a_type = act.get("type", "stand")
            t0 = float(act.get("start", 0.0))
            t1 = float(act.get("end", t0 + 1.0))
            dur = max(0.05, t1 - t0)

            if "emotion" in act and act["emotion"] != prev_emo:
                forced_blinks.append(max(0.0, t0 - 0.05))
                prev_emo = act["emotion"]

            # Track cumulative horizontal displacement for walk/run
            if a_type in {"walk", "run"}:
                dx = float(act.get("dx", 0.0))
                if t >= t1:
                    cur_x += dx
                    if dx < -1:
                        pose.facing = -1
                    elif dx > 1:
                        pose.facing = 1
                elif t >= t0:
                    u = clamp01((t - t0) / dur)
                    # Smooth start & settle (ease-in/out on velocity)
                    u_pos = apply_easing(u, act.get("ease", "ease_in_out"))
                    cur_x += dx * u_pos
                    if dx < -1:
                        pose.facing = -1
                    elif dx > 1:
                        pose.facing = 1

                    # Active walk/run stride cycle
                    freq = float(act.get("step_hz", 1.85 if a_type == "walk" else 2.85))
                    # Envelope ramps stride cleanly in & out so legs never snap at stop!
                    env = math.sin(min(1.0, u / 0.14) * math.pi * 0.5) * math.sin(
                        min(1.0, (1.0 - u) / 0.16) * math.pi * 0.5
                    )
                    phase = (t - t0) * freq * math.tau
                    stride_amp = (30.0 if a_type == "walk" else 46.0) * env
                    arm_amp = (26.0 if a_type == "walk" else 48.0) * env

                    s_near = math.sin(phase)
                    s_far = math.sin(phase + math.pi)

                    pose.near_thigh_deg = s_near * stride_amp
                    pose.far_thigh_deg = s_far * stride_amp
                    # Knee bends naturally on swing-back and pass-through
                    pose.near_knee_deg = -max(0.0, -math.cos(phase)) * (32.0 if a_type == "walk" else 56.0) * env - 5.0 * env
                    pose.far_knee_deg = -max(0.0, -math.cos(phase + math.pi)) * (32.0 if a_type == "walk" else 56.0) * env - 5.0 * env

                    # Arms counterbalance opposite legs!
                    pose.near_upper_arm_deg = -s_near * arm_amp
                    pose.far_upper_arm_deg = -s_far * arm_amp
                    pose.near_elbow_deg = 16.0 + max(0.0, -s_near) * 24.0 * env
                    pose.far_elbow_deg = 16.0 + max(0.0, -s_far) * 24.0 * env

                    # Double-frequency vertical hip bounce & subtle forward lean
                    bounce = abs(math.sin(phase)) * (9.5 if a_type == "walk" else 16.0) * env
                    pose.hip_bob_y = -bounce
                    pose.torso_lean = (6.5 if a_type == "walk" else 14.0) * env + math.sin(phase * 2.0) * 1.6 * env
                    pose.head_tilt = -pose.torso_lean * 0.35 + math.sin(phase * 2.0 - 0.5) * 2.2 * env
                    # Secondary overlapping backpack lag
                    pose.backpack_swing_deg = -math.sin(phase - 0.55) * (9.0 if a_type == "walk" else 15.0) * env
                    pose.backpack_bob_y = abs(math.sin(phase - 0.45)) * 5.0 * env
                    pose.squash_y = 1.0 + math.sin(phase * 2.0) * 0.03 * env

            if t < t0:
                # Apply anticipation pullback right before major gestures or reactions
                if a_type in {"raise_arm", "wave", "react"}:
                    anti = anticipation_pulse(t, t0, lead_sec=0.16, magnitude=1.0)
                    if anti != 0.0:
                        pose.squash_y = 1.0 + anti * 0.05
                        pose.near_upper_arm_deg += anti * 10.0
                continue

            u = clamp01((t - t0) / dur)

            if "facing" in act and t >= t0:
                pose.facing = int(act["facing"])
            if "emotion" in act and t >= t0:
                pose.emotion = str(act["emotion"])

            if a_type == "blink":
                forced_blinks.append((t0 + t1) * 0.5)

            elif a_type == "look_around" and t <= t1 + 0.25:
                if t <= t1:
                    look_wave = math.sin(u * math.tau)
                    pose.look_x = look_wave * 0.85
                    pose.head_yaw = 0.2 + look_wave * 0.55
                    pose.head_tilt = look_wave * 6.0
                else:
                    ret = clamp01((t - t1) / 0.25)
                    pose.head_yaw = lerp(0.2, 0.25, ret)

            elif a_type == "head_move" and t <= t1 + 0.3:
                target_tilt = float(act.get("tilt", 10.0))
                target_yaw = float(act.get("yaw", 0.5))
                if t <= t1:
                    e = apply_easing(u, act.get("ease", "ease_in_out"))
                    pose.head_tilt = lerp(0.0, target_tilt, e)
                    pose.head_yaw = lerp(0.25, target_yaw, e)
                    pose.look_x = lerp(0.25, clamp01(target_yaw) if target_yaw >= 0 else -clamp01(-target_yaw), e)
                else:
                    r_u = clamp01((t - t1) / 0.3)
                    pose.head_tilt = lerp(target_tilt, 0.0, apply_easing(r_u, "ease_out"))

            elif a_type in {"raise_arm", "wave", "point"} and t <= t1 + 0.35:
                arm_target = float(act.get("arm_deg", 122.0 if a_type != "point" else 82.0))
                elbow_target = float(act.get("elbow_deg", 36.0 if a_type == "wave" else 18.0))
                if t <= t1:
                    raise_u = clamp01((t - t0) / min(0.45, dur * 0.35))
                    lower_u = clamp01((t1 - t) / min(0.35, dur * 0.25)) if act.get("auto_lower", True) else 1.0
                    blend = apply_easing(min(raise_u, lower_u), "follow_through")
                    wave_osc = math.sin((t - t0) * 11.0) * 18.0 * blend if a_type == "wave" else 0.0
                    pose.near_upper_arm_deg = lerp(pose.near_upper_arm_deg, arm_target, blend)
                    pose.near_elbow_deg = lerp(pose.near_elbow_deg, elbow_target + wave_osc, blend)
                    pose.torso_lean -= 3.0 * blend
                    pose.head_tilt += 2.5 * blend

            elif a_type == "sit_study" and t <= t1:
                pose.seated = True
                pose.holding_pencil = bool(act.get("holding_pencil", True))
                pose.head_yaw = 0.08
                pose.torso_lean = 7.0 + math.sin(t * 1.4) * 1.2
                pose.head_tilt = 7.0 + math.sin(t * 1.1) * 1.8
                pose.look_y = 0.35
                # Writing hand extends naturally down onto the open notebook on the desk
                write_x = math.sin(t * 6.5) * 8.0
                pose.near_upper_arm_deg = 28.0 + write_x * 0.35
                pose.near_elbow_deg = 42.0 + write_x * 0.65
                pose.far_upper_arm_deg = 16.0
                pose.far_elbow_deg = 32.0

            elif a_type == "react" and t <= t1:
                emo = str(act.get("emotion", "surprised"))
                pose.emotion = emo
                snap_u = clamp01((t - t0) / 0.16)
                settle_u = clamp01((t - t0) / dur)
                pop = math.sin(snap_u * math.pi)
                if emo in {"surprised", "happy", "proud"}:
                    pose.squash_y = 1.0 + pop * 0.09
                    pose.hip_bob_y -= pop * 10.0
                    pose.head_tilt = -5.5 * apply_easing(snap_u, "follow_through")
                    pose.near_upper_arm_deg = lerp(pose.near_upper_arm_deg, 118.0 if emo == "proud" else 68.0, apply_easing(snap_u, "follow_through"))
                    pose.near_elbow_deg = 40.0
                    pose.far_upper_arm_deg = lerp(pose.far_upper_arm_deg, 108.0 if emo == "proud" else 52.0, apply_easing(snap_u, "follow_through"))
                    pose.far_elbow_deg = 38.0
                    pose.mouth_open = 0.55 if emo == "surprised" else 0.35 * (1.0 - settle_u * 0.4)
                elif emo in {"tired", "worried"}:
                    slump = apply_easing(snap_u, "ease_out")
                    pose.squash_y = 1.0 - slump * 0.04
                    pose.torso_lean += 10.0 * slump
                    pose.head_tilt += 12.0 * slump
                    pose.look_y = 0.35 * slump
                    pose.near_upper_arm_deg += 8.0 * slump

        pose.x = cur_x
        pose.eye_open = natural_blink_factor(t, seed=len(self.spec.char_id) * 0.7, forced_blinks=forced_blinks)
        if speech_energy > 0.05:
            pose.mouth_open = max(pose.mouth_open, min(1.0, speech_energy))
        return pose

    # -----------------------------------------------------------------------
    # Articulated Rendering (Hierarchical FK -> Organic Tapered Ink Drawing)
    # -----------------------------------------------------------------------

    def draw(
        self,
        img: Image.Image,
        pose: CharacterPose,
        boil_step: int = 0,
        draw_shadow: bool = True,
    ) -> dict[str, tuple[float, float]]:
        """
        Render the articulated character onto RGBA `img` and return key joint positions
        (head_center, hand_near, hip) for camera tracking or prop attachment.
        """
        s = self.spec
        H = s.height_px * pose.scale
        sx, sy = squash_and_stretch(pose.squash_y)
        f = 1.0 if pose.facing >= 0 else -1.0
        ink = s.ink
        lw = max(2.2, H * 0.011)
        wobble = max(0.8, H * 0.004)
        thick = s.proportions.get("limb_thickness", 1.0)
        head_sc = s.proportions.get("head_scale", 1.0)
        torso_w_sc = s.proportions.get("torso_width", 1.0)

        # Segment lengths proportional to total height H
        leg_upper = H * 0.22 * sy
        leg_lower = H * 0.22 * sy
        torso_h = H * 0.27 * sy
        neck_h = H * 0.045 * sy
        head_rx = H * 0.112 * head_sc * sx
        head_ry = H * 0.126 * head_sc * sy
        arm_upper = H * 0.155
        arm_lower = H * 0.145

        # Ground contact shadow
        if draw_shadow and not pose.seated:
            shadow_scale = max(0.7, 1.0 + pose.hip_bob_y / (H * 0.35))
            draw_contact_shadow(
                img,
                pose.x,
                pose.ground_y + H * 0.01,
                H * 0.14 * shadow_scale,
                H * 0.032 * shadow_scale,
                color_hex=ink,
                alpha=95,
            )

        draw = ImageDraw.Draw(img, "RGBA")

        # Pelvis / hip world coordinate (rooted directly above ground)
        hip_x = pose.x
        hip_y = pose.ground_y - (leg_upper + leg_lower) + pose.hip_bob_y
        if pose.seated:
            hip_y = pose.ground_y + H * 0.02

        torso_rad = math.radians(pose.torso_lean * f)
        breath_lift = pose.breath * (H * 0.009)
        shoulder_cx = hip_x + math.sin(torso_rad) * (torso_h + breath_lift)
        shoulder_cy = hip_y - math.cos(torso_rad) * (torso_h + breath_lift)

        # Shoulders offset slightly for 3/4 view depth
        sh_spread = H * 0.068 * torso_w_sc * sx
        far_sh = (shoulder_cx - f * sh_spread * 0.72, shoulder_cy + H * 0.012)
        near_sh = (shoulder_cx + f * sh_spread * 0.45, shoulder_cy + H * 0.018)

        hip_spread = H * 0.042 * sx
        far_hip = (hip_x - f * hip_spread * 0.55, hip_y)
        near_hip = (hip_x + f * hip_spread * 0.55, hip_y)

        def limb_chain(origin: tuple[float, float], a1_deg: float, l1: float, a2_deg: float, l2: float):
            r1 = math.radians(a1_deg * f)
            mid = (origin[0] + math.sin(r1) * l1, origin[1] + math.cos(r1) * l1)
            r2 = math.radians((a1_deg + a2_deg) * f)
            end = (mid[0] + math.sin(r2) * l2, mid[1] + math.cos(r2) * l2)
            return mid, end

        # Compute joint chains
        far_knee, far_ankle = limb_chain(far_hip, pose.far_thigh_deg, leg_upper, pose.far_knee_deg, leg_lower)
        near_knee, near_ankle = limb_chain(near_hip, pose.near_thigh_deg, leg_upper, pose.near_knee_deg, leg_lower)
        far_elbow, far_hand = limb_chain(far_sh, pose.far_upper_arm_deg, arm_upper, pose.far_elbow_deg, arm_lower)
        near_elbow, near_hand = limb_chain(near_sh, pose.near_upper_arm_deg, arm_upper, pose.near_elbow_deg, arm_lower)

        # Clamp feet gently to ground plane when standing/walking
        if not pose.seated:
            if far_ankle[1] > pose.ground_y:
                far_ankle = (far_ankle[0], pose.ground_y)
            if near_ankle[1] > pose.ground_y:
                near_ankle = (near_ankle[0], pose.ground_y)

        # --- LAYER 1: Backpack (behind torso, with secondary overlapping swing) ---
        if s.has_backpack and not pose.seated:
            bp_ang = torso_rad + math.radians(pose.backpack_swing_deg * f)
            bp_cx = shoulder_cx - f * H * 0.088 * sx - math.sin(bp_ang) * (torso_h * 0.35)
            bp_cy = shoulder_cy + math.cos(bp_ang) * (torso_h * 0.42) + pose.backpack_bob_y
            bp_w = H * 0.085 * sx
            bp_h = H * 0.175 * sy
            bp_poly = [
                (bp_cx - bp_w * 0.65, bp_cy - bp_h * 0.48),
                (bp_cx + bp_w * 0.55, bp_cy - bp_h * 0.52),
                (bp_cx + bp_w * 0.68, bp_cy + bp_h * 0.46),
                (bp_cx - bp_w * 0.62, bp_cy + bp_h * 0.50),
            ]
            draw_organic_polygon(draw, bp_poly, fill=s.backpack, outline=ink, outline_width=lw, wobble=wobble, seed_key=f"{s.char_id}_bp", boil_step=boil_step)
            # Front pocket detail
            pk_poly = [
                (bp_cx - bp_w * 0.42, bp_cy + bp_h * 0.02),
                (bp_cx + bp_w * 0.38, bp_cy + bp_h * 0.02),
                (bp_cx + bp_w * 0.42, bp_cy + bp_h * 0.36),
                (bp_cx - bp_w * 0.40, bp_cy + bp_h * 0.36),
            ]
            draw_organic_polygon(draw, pk_poly, fill=adjust_color(s.backpack, 1.15), outline=ink, outline_width=lw * 0.7, wobble=wobble * 0.7, seed_key=f"{s.char_id}_bpp", boil_step=boil_step)

        # --- LAYER 2: Far Arm (behind torso) ---
        arm_r0 = H * 0.032 * thick
        arm_r1 = H * 0.024 * thick
        arm_r2 = H * 0.020 * thick
        draw_tapered_limb(draw, far_sh, far_elbow, arm_r0, arm_r1, adjust_color(s.shirt, 0.90), ink, lw, wobble, f"{s.char_id}_fa1", boil_step)
        draw_tapered_limb(draw, far_elbow, far_hand, arm_r1 * 0.92, arm_r2, adjust_color(s.skin, 0.90), ink, lw, wobble, f"{s.char_id}_fa2", boil_step)
        draw_organic_ellipse(draw, far_hand[0], far_hand[1], arm_r2 * 1.15, arm_r2 * 0.95, fill=adjust_color(s.skin, 0.90), outline=ink, outline_width=lw * 0.85, wobble=wobble * 0.6, seed_key=f"{s.char_id}_fh", boil_step=boil_step)

        # --- LAYER 3: Far Leg & Shoe ---
        if not pose.seated:
            leg_r0 = H * 0.044 * thick
            leg_r1 = H * 0.033 * thick
            leg_r2 = H * 0.025 * thick
            far_pants = adjust_color(s.pants, 0.86)
            draw_tapered_limb(draw, far_hip, far_knee, leg_r0, leg_r1, far_pants, ink, lw, wobble, f"{s.char_id}_fl1", boil_step)
            draw_tapered_limb(draw, far_knee, far_ankle, leg_r1 * 0.94, leg_r2, far_pants, ink, lw, wobble, f"{s.char_id}_fl2", boil_step)
            self._draw_shoe(draw, far_ankle, f, H, adjust_color(s.shoes, 0.85), ink, lw, wobble, f"{s.char_id}_fsh", boil_step)

            # --- LAYER 4: Near Leg & Shoe ---
            draw_tapered_limb(draw, near_hip, near_knee, leg_r0, leg_r1, s.pants, ink, lw, wobble, f"{s.char_id}_nl1", boil_step, shade_fill=adjust_color(s.pants, 0.72))
            draw_tapered_limb(draw, near_knee, near_ankle, leg_r1 * 0.94, leg_r2, s.pants, ink, lw, wobble, f"{s.char_id}_nl2", boil_step, shade_fill=adjust_color(s.pants, 0.72))
            self._draw_shoe(draw, near_ankle, f, H, s.shoes, ink, lw, wobble, f"{s.char_id}_nsh", boil_step)

        # --- LAYER 5: Torso (Rounded Organic Shirt Silhouette + Collar + Backpack Strap) ---
        tw_top = H * 0.095 * torso_w_sc * sx
        tw_bot = H * 0.088 * torso_w_sc * sx
        perp_x = math.cos(torso_rad)
        perp_y = math.sin(torso_rad)
        torso_pts = [
            (shoulder_cx - perp_x * tw_top, shoulder_cy - perp_y * tw_top + H * 0.01),
            (shoulder_cx, shoulder_cy - H * 0.015),
            (shoulder_cx + perp_x * tw_top, shoulder_cy + perp_y * tw_top + H * 0.01),
            (hip_x + perp_x * tw_bot, hip_y + perp_y * tw_bot + H * 0.025),
            (hip_x, hip_y + H * 0.038),
            (hip_x - perp_x * tw_bot, hip_y - perp_y * tw_bot + H * 0.025),
        ]
        draw_organic_polygon(draw, torso_pts, fill=s.shirt, outline=ink, outline_width=lw * 1.05, wobble=wobble, seed_key=f"{s.char_id}_torso", boil_step=boil_step)

        # Subtle shirt fold / accent stripe
        fold_start = (shoulder_cx + f * tw_top * 0.15, shoulder_cy + torso_h * 0.25)
        fold_end = (hip_x + f * tw_bot * 0.22, hip_y - torso_h * 0.12)
        draw_organic_stroke(draw, [fold_start, fold_end], adjust_color(s.shirt, 0.86), width=lw * 0.65, wobble=wobble * 0.6, seed_key=f"{s.char_id}_fold", boil_step=boil_step)

        # Backpack front strap on shoulder
        if s.has_backpack and not pose.seated:
            strap_p0 = (shoulder_cx - f * tw_top * 0.15, shoulder_cy + H * 0.005)
            strap_p1 = (hip_x - f * tw_bot * 0.48, hip_y - torso_h * 0.15)
            draw_organic_stroke(draw, [strap_p0, strap_p1], s.backpack, width=max(4.0, H * 0.022), wobble=wobble * 0.5, seed_key=f"{s.char_id}_strap", boil_step=boil_step)

        # --- LAYER 6: Neck & Expressive Head ---
        neck_top = (
            shoulder_cx + math.sin(torso_rad) * neck_h,
            shoulder_cy - math.cos(torso_rad) * neck_h,
        )
        draw_tapered_limb(draw, (shoulder_cx, shoulder_cy + H * 0.01), neck_top, H * 0.036 * sx, H * 0.032 * sx, s.skin_shadow, ink, lw * 0.9, wobble * 0.5, f"{s.char_id}_neck", boil_step)

        head_rad = torso_rad + math.radians(pose.head_tilt * f)
        head_cx = neck_top[0] + math.sin(head_rad) * (head_ry * 0.88)
        head_cy = neck_top[1] - math.cos(head_rad) * (head_ry * 0.88)

        self._draw_head(draw, head_cx, head_cy, head_rx, head_ry, head_rad, f, pose, lw, wobble, boil_step)

        # --- LAYER 7: Near Arm & Hand (in front of torso) ---
        draw_tapered_limb(draw, near_sh, near_elbow, arm_r0 * 1.05, arm_r1, s.shirt, ink, lw, wobble, f"{s.char_id}_na1", boil_step, shade_fill=adjust_color(s.shirt, 0.86))
        # Sleeve cuff accent
        draw_organic_ellipse(draw, near_elbow[0], near_elbow[1], arm_r1 * 0.98, arm_r1 * 0.98, fill=s.shirt, outline=None, outline_width=0, wobble=0.4, seed_key=f"{s.char_id}_cuff", boil_step=boil_step)
        draw_tapered_limb(draw, near_elbow, near_hand, arm_r1 * 0.90, arm_r2, s.skin, ink, lw, wobble, f"{s.char_id}_na2", boil_step, shade_fill=s.skin_shadow)
        draw_organic_ellipse(draw, near_hand[0], near_hand[1], arm_r2 * 1.25, arm_r2 * 1.0, fill=s.skin, outline=ink, outline_width=lw * 0.85, wobble=wobble * 0.6, seed_key=f"{s.char_id}_nh", boil_step=boil_step)

        # Optional pencil held in writing hand
        if pose.holding_pencil:
            p_tip = (near_hand[0] + f * H * 0.075, near_hand[1] + H * 0.055)
            p_end = (near_hand[0] - f * H * 0.035, near_hand[1] - H * 0.025)
            draw_organic_stroke(draw, [p_end, p_tip], "#D99B29", width=max(2.5, H * 0.011), wobble=0.3, seed_key=f"{s.char_id}_pen", boil_step=boil_step)
            draw_organic_stroke(draw, [(p_tip[0] - f * 4, p_tip[1] - 3), p_tip], ink, width=max(1.8, H * 0.008), wobble=0.2, seed_key=f"{s.char_id}_pentip", boil_step=boil_step)

        return {
            "head": (head_cx, head_cy),
            "hip": (hip_x, hip_y),
            "near_hand": near_hand,
            "far_hand": far_hand,
            "ground": (pose.x, pose.ground_y),
        }

    def _draw_shoe(self, draw: ImageDraw.ImageDraw, ankle: tuple[float, float], f: float, H: float, color: Any, ink: str, lw: float, wobble: float, key: str, boil: int) -> None:
        ax, ay = ankle
        sw = H * 0.068
        sh = H * 0.028
        pts = [
            (ax - f * sw * 0.35, ay - sh * 0.45),
            (ax + f * sw * 0.35, ay - sh * 0.40),
            (ax + f * sw * 0.85, ay + sh * 0.10),
            (ax + f * sw * 0.80, ay + sh * 0.50),
            (ax - f * sw * 0.42, ay + sh * 0.50),
        ]
        draw_organic_polygon(draw, pts, fill=color, outline=ink, outline_width=lw * 0.9, wobble=wobble * 0.7, seed_key=key, boil_step=boil)

    def _draw_head(
        self,
        draw: ImageDraw.ImageDraw,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        head_rad: float,
        f: float,
        pose: CharacterPose,
        lw: float,
        wobble: float,
        boil: int,
    ) -> None:
        s = self.spec
        ink = s.ink
        ca, sa = math.cos(head_rad), math.sin(head_rad)

        def to_world(lx: float, ly: float) -> tuple[float, float]:
            return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca)

        yaw = max(-0.85, min(0.85, pose.head_yaw)) * f

        # Back hair puff / bun behind head for certain hairstyles
        if s.hairstyle in {"afro_puff", "teacher_bun"}:
            bx, by = to_world(-yaw * rx * 0.55 - f * rx * 0.45, -ry * 0.45)
            pr = rx * (0.68 if s.hairstyle == "afro_puff" else 0.46)
            draw_organic_ellipse(draw, bx, by, pr, pr * 0.92, fill=s.hair, outline=ink, outline_width=lw, wobble=wobble * 1.4, seed_key=f"{s.char_id}_bun", boil_step=boil)

        # Ears (shift naturally with head yaw)
        for side in (-1.0, 1.0):
            vis = 1.0 - max(0.0, side * yaw * 0.85)
            if vis > 0.25:
                ex, ey = to_world(side * rx * 0.96 - yaw * rx * 0.18, ry * 0.08)
                draw_organic_ellipse(draw, ex, ey, rx * 0.22 * vis, ry * 0.27, fill=s.skin, outline=ink, outline_width=lw * 0.9, wobble=wobble * 0.6, seed_key=f"{s.char_id}_ear_{side}", boil_step=boil)

        # Head base silhouette
        draw_organic_ellipse(draw, cx, cy, rx, ry, fill=s.skin, outline=ink, outline_width=lw * 1.05, wobble=wobble, seed_key=f"{s.char_id}_head", boil_step=boil, angle_rad=head_rad)

        # Subtle cheek blush / warm shading
        bx, by = to_world(yaw * rx * 0.35 - f * rx * 0.28, ry * 0.25)
        draw_organic_ellipse(draw, bx, by, rx * 0.22, ry * 0.11, fill=adjust_color(s.skin_shadow, 0.95, 70), outline=None, outline_width=0, wobble=0.3, seed_key=f"{s.char_id}_blush", boil_step=boil)

        # Hairstyle crown
        hair_pts = []
        crown_steps = 12
        for i in range(crown_steps + 1):
            a = math.pi + (i / float(crown_steps)) * math.pi  # left -> top -> right
            bump = (1.16 + 0.10 * math.sin(i * 2.3)) if s.hairstyle == "coils_short" else 1.09
            lx = math.cos(a) * rx * 1.06
            ly = math.sin(a) * ry * bump - ry * 0.16
            hair_pts.append(to_world(lx, ly))
        # Natural hairline curve across forehead
        hair_pts.append(to_world(rx * 0.88, -ry * 0.26))
        hair_pts.append(to_world(yaw * rx * 0.35, -ry * 0.42))
        hair_pts.append(to_world(-rx * 0.88, -ry * 0.26))
        draw_organic_polygon(draw, hair_pts, fill=s.hair, outline=ink, outline_width=lw, wobble=wobble * 1.15, seed_key=f"{s.char_id}_hair", boil_step=boil)

        # Coiled hair texture accents (nodding to user's reference style)
        if s.hairstyle == "coils_short":
            hl_col = adjust_color(s.hair, 1.85, 160)
            for row in range(2):
                for col in range(-2, 3):
                    hx, hy = to_world(col * rx * 0.31, -ry * (0.58 + row * 0.26))
                    draw_organic_stroke(
                        draw,
                        [(hx - rx * 0.08, hy + ry * 0.05), (hx, hy - ry * 0.06), (hx + rx * 0.08, hy + ry * 0.05)],
                        hl_col,
                        width=max(1.5, lw * 0.55),
                        wobble=0.3,
                        seed_key=f"{s.char_id}_hc_{row}_{col}",
                        boil_step=boil,
                    )

        # --- Facial Features (shifted smoothly by yaw) ---
        face_cx = yaw * rx * 0.34
        eye_y = -ry * 0.04
        eye_sep = rx * 0.34
        eye_rx = rx * 0.165
        eye_ry = ry * 0.115 * max(0.08, pose.eye_open)
        if pose.emotion == "surprised":
            eye_ry *= 1.25
        elif pose.emotion == "tired":
            eye_ry *= 0.72

        for idx, side in enumerate((-1.0, 1.0)):
            ex_l = face_cx + side * eye_sep * (1.0 - abs(yaw) * 0.18)
            ex, ey = to_world(ex_l, eye_y)
            if pose.eye_open < 0.22:
                # Closed blink arc
                p0 = to_world(ex_l - eye_rx, eye_y)
                p1 = to_world(ex_l, eye_y + ry * 0.05)
                p2 = to_world(ex_l + eye_rx, eye_y)
                draw_organic_stroke(draw, [p0, p1, p2], ink, width=lw * 0.95, wobble=0.4, seed_key=f"{s.char_id}_blk_{idx}", boil_step=boil)
            else:
                # Sclera + tracking iris/pupil + specular sparkle
                draw_organic_ellipse(draw, ex, ey, eye_rx, eye_ry, fill="#FFFDF8", outline=ink, outline_width=lw * 0.75, wobble=0.4, seed_key=f"{s.char_id}_eye_{idx}", boil_step=boil, angle_rad=head_rad)
                gx = max(-1.0, min(1.0, pose.look_x)) * eye_rx * 0.38
                gy = max(-1.0, min(1.0, pose.look_y)) * eye_ry * 0.35
                px, py = to_world(ex_l + gx, eye_y + gy)
                pr = min(eye_rx * 0.46, eye_ry * 0.78)
                draw.ellipse((px - pr, py - pr, px + pr, py + pr), fill=hex_to_rgba(ink))
                # Tiny warm eye highlight makes character feel alive
                hr = max(1.2, pr * 0.32)
                draw.ellipse((px - pr * 0.42 - hr, py - pr * 0.42 - hr, px - pr * 0.42 + hr, py - pr * 0.42 + hr), fill=(255, 255, 255, 235))

            # Expressive Eyebrows
            eb_y = eye_y - ry * 0.22
            in_off = 0.0
            out_off = 0.0
            if pose.emotion == "focused" or pose.emotion == "determined":
                in_off = ry * 0.055
                out_off = -ry * 0.025
            elif pose.emotion in {"worried", "tired"}:
                in_off = -ry * 0.06
                out_off = ry * 0.045
            elif pose.emotion in {"surprised", "happy", "proud"}:
                in_off = -ry * 0.065
                out_off = -ry * 0.055
            p_in = to_world(ex_l - side * eye_rx * 0.95, eb_y + in_off)
            p_mid = to_world(ex_l, eb_y + (in_off + out_off) * 0.5 - ry * 0.03)
            p_out = to_world(ex_l + side * eye_rx * 1.05, eb_y + out_off)
            draw_organic_stroke(draw, [p_in, p_mid, p_out], ink, width=lw * 0.9, wobble=0.4, seed_key=f"{s.char_id}_eb_{idx}", boil_step=boil)

        # Nose (clean hand-drawn bridge & tip)
        n_top = to_world(face_cx + f * rx * 0.02, ry * 0.02)
        n_tip = to_world(face_cx + f * rx * 0.11, ry * 0.22)
        n_base = to_world(face_cx - f * rx * 0.03, ry * 0.24)
        draw_organic_stroke(draw, [n_top, n_tip, n_base], adjust_color(s.skin_shadow, 0.72), width=lw * 0.8, wobble=0.35, seed_key=f"{s.char_id}_nose", boil_step=boil)

        # Expressive Mouth & Lip-Sync
        m_y = ry * 0.47
        m_w = rx * 0.30
        if pose.mouth_open > 0.18:
            # Open talking / surprised / joyful mouth
            oh = ry * (0.08 + 0.16 * pose.mouth_open)
            mcx, mcy = to_world(face_cx, m_y + oh * 0.2)
            draw_organic_ellipse(draw, mcx, mcy, m_w * 0.78, oh, fill="#5A2520", outline=ink, outline_width=lw * 0.8, wobble=0.35, seed_key=f"{s.char_id}_mo", boil_step=boil, angle_rad=head_rad)
        else:
            curve = 0.0
            if pose.emotion in {"happy", "proud"}:
                curve = ry * 0.11
            elif pose.emotion in {"worried", "tired"}:
                curve = -ry * 0.08
            elif pose.emotion == "determined":
                curve = -ry * 0.025
            elif pose.emotion == "focused":
                curve = -ry * 0.03
            m_l = to_world(face_cx - m_w, m_y - curve * 0.35)
            m_m = to_world(face_cx, m_y + curve)
            m_r = to_world(face_cx + m_w, m_y - curve * 0.35)
            draw_organic_stroke(draw, [m_l, m_m, m_r], ink, width=lw * 0.92, wobble=0.35, seed_key=f"{s.char_id}_mouth", boil_step=boil)
