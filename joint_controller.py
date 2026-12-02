"""Configuration-driven joint controller with smooth velocity/acceleration interpolation."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional

from pca9685_controller import PCA9685Controller
from safety_manager import SafetyManager

logger = logging.getLogger(__name__)

# Strict upper-body-only allowlist (no legs, knees, ankles, balance, or fingers)
ALLOWED_UPPER_BODY_JOINTS = frozenset({
    "neck_pan",
    "neck_tilt",
    "left_shoulder",
    "left_upper_arm",
    "left_elbow",
    "left_wrist",
    "right_shoulder",
    "right_upper_arm",
    "right_elbow",
    "right_wrist",
    "waist_pan",
})


@dataclass
class JointConfig:
    name: str
    enabled: bool
    channel: int
    min_angle: float
    center_angle: float
    max_angle: float
    neutral_angle: float
    max_speed_deg_s: float
    max_accel_deg_s2: float
    min_pulse_us: float
    max_pulse_us: float
    inverted: bool = False


@dataclass
class JointState:
    config: JointConfig
    current_angle: float
    target_angle: float
    velocity_deg_s: float = 0.0
    speed_override_deg_s: Optional[float] = None


class JointController:
    """Manages all configured upper-body joints without assuming any joint exists."""

    def __init__(
        self,
        config: Dict[str, Any],
        pca9685: PCA9685Controller,
        safety: SafetyManager,
    ) -> None:
        self.pca9685 = pca9685
        self.safety = safety

        motion_cfg = config.get("motion", {})
        self._speed_presets: Dict[str, float] = {
            k: float(v) for k, v in motion_cfg.get("speed_presets", {"slow": 35.0, "medium": 65.0, "fast": 110.0}).items()
        }
        default_accel = float(motion_cfg.get("default_accel_deg_s2", 90.0))

        self._joints: Dict[str, JointState] = {}
        raw_joints = config.get("joints", {}) or {}
        for name, jcfg in raw_joints.items():
            if name not in ALLOWED_UPPER_BODY_JOINTS:
                logger.warning("Ignoring unsupported/non-upper-body joint '%s' in config.", name)
                continue

            min_a = float(jcfg.get("min_angle", 60.0))
            max_a = float(jcfg.get("max_angle", 120.0))
            center_a = self.safety.clamp_angle(float(jcfg.get("center_angle", 90.0)), min_a, max_a)
            neutral_a = self.safety.clamp_angle(float(jcfg.get("neutral_angle", center_a)), min_a, max_a)

            speed_raw = jcfg.get("speed", "slow")
            if isinstance(speed_raw, str):
                max_speed = self._speed_presets.get(speed_raw, 35.0)
            else:
                max_speed = float(speed_raw)

            jc = JointConfig(
                name=name,
                enabled=bool(jcfg.get("enabled", False)),
                channel=int(jcfg.get("channel", 0)),
                min_angle=min_a,
                center_angle=center_a,
                max_angle=max_a,
                neutral_angle=neutral_a,
                max_speed_deg_s=max(1.0, max_speed),
                max_accel_deg_s2=max(5.0, float(jcfg.get("max_accel", default_accel))),
                min_pulse_us=float(jcfg.get("min_pulse_us", pca9685.default_min_pulse_us)),
                max_pulse_us=float(jcfg.get("max_pulse_us", pca9685.default_max_pulse_us)),
                inverted=bool(jcfg.get("inverted", False)),
            )
            self._joints[name] = JointState(
                config=jc,
                current_angle=neutral_a,
                target_angle=neutral_a,
            )

    def is_enabled(self, joint_name: str) -> bool:
        js = self._joints.get(joint_name)
        return bool(js is not None and js.config.enabled)

    def enabled_joints(self) -> List[str]:
        return [name for name, js in self._joints.items() if js.config.enabled]

    def get_config(self, joint_name: str) -> Optional[JointConfig]:
        js = self._joints.get(joint_name)
        return js.config if js is not None else None

    def get_angle(self, joint_name: str) -> Optional[float]:
        js = self._joints.get(joint_name)
        return js.current_angle if js is not None else None

    def set_target(self, joint_name: str, angle: float, speed: Optional[float | str] = None) -> bool:
        """Set a clamped target angle for an enabled joint. No-op if disabled or missing."""
        js = self._joints.get(joint_name)
        if js is None or not js.config.enabled:
            return False
        if not self.safety.can_move():
            return False

        clamped = self.safety.clamp_angle(angle, js.config.min_angle, js.config.max_angle)
        js.target_angle = clamped

        if speed is None:
            js.speed_override_deg_s = None
        elif isinstance(speed, str):
            js.speed_override_deg_s = self._speed_presets.get(speed, js.config.max_speed_deg_s)
        else:
            js.speed_override_deg_s = max(1.0, float(speed))
        return True

    def set_offset_from_center(self, joint_name: str, offset_deg: float, speed: Optional[float | str] = None) -> bool:
        """Move joint to center_angle + offset_deg (respecting inversion and safety limits)."""
        js = self._joints.get(joint_name)
        if js is None or not js.config.enabled:
            return False
        signed_offset = -offset_deg if js.config.inverted else offset_deg
        return self.set_target(joint_name, js.config.center_angle + signed_offset, speed=speed)

    def move_to_neutral(self, joint_names: Optional[Iterable[str]] = None, speed: Optional[float | str] = None) -> None:
        names = list(joint_names) if joint_names is not None else list(self._joints.keys())
        for name in names:
            js = self._joints.get(name)
            if js is not None and js.config.enabled:
                self.set_target(name, js.config.neutral_angle, speed=speed)

    def move_to_center(self, joint_names: Optional[Iterable[str]] = None, speed: Optional[float | str] = None) -> None:
        names = list(joint_names) if joint_names is not None else list(self._joints.keys())
        for name in names:
            js = self._joints.get(name)
            if js is not None and js.config.enabled:
                self.set_target(name, js.config.center_angle, speed=speed)

    def is_moving(self, joint_name: Optional[str] = None, tolerance_deg: float = 0.5) -> bool:
        if joint_name is not None:
            js = self._joints.get(joint_name)
            if js is None or not js.config.enabled:
                return False
            return abs(js.target_angle - js.current_angle) > tolerance_deg
        return any(
            js.config.enabled and abs(js.target_angle - js.current_angle) > tolerance_deg
            for js in self._joints.values()
        )

    def stop_all(self, cut_pwm: bool = False) -> None:
        """Freeze all joints at their current angles; optionally cut all PCA9685 PWM outputs."""
        for js in self._joints.values():
            js.target_angle = js.current_angle
            js.velocity_deg_s = 0.0
        if cut_pwm:
            self.pca9685.disable_all()

    def move_all_neutral_on_startup(self) -> None:
        """Send initial neutral pulse to all enabled joints."""
        if not self.safety.can_move():
            return
        for js in self._joints.values():
            if js.config.enabled:
                js.current_angle = js.config.neutral_angle
                js.target_angle = js.config.neutral_angle
                self._write_joint_pwm(js)

    def update(self, dt: float) -> None:
        """Advance smooth velocity+acceleration-limited interpolation for all enabled joints."""
        if not self.safety.can_move():
            return
        dt = max(0.0, min(0.1, dt))
        if dt == 0.0:
            return

        for js in self._joints.values():
            if not js.config.enabled:
                continue

            error = js.target_angle - js.current_angle
            if abs(error) < 0.05 and abs(js.velocity_deg_s) < 0.5:
                js.current_angle = js.target_angle
                js.velocity_deg_s = 0.0
                continue

            max_speed = min(
                js.config.max_speed_deg_s,
                js.speed_override_deg_s if js.speed_override_deg_s is not None else js.config.max_speed_deg_s,
            )
            max_accel = js.config.max_accel_deg_s2

            # Braking distance check for smooth deceleration without overshoot
            stopping_dist = (js.velocity_deg_s ** 2) / (2.0 * max_accel)
            direction = 1.0 if error > 0.0 else -1.0

            if abs(error) <= stopping_dist + 0.1:
                desired_vel = 0.0
            else:
                desired_vel = direction * max_speed

            vel_diff = desired_vel - js.velocity_deg_s
            max_dv = max_accel * dt
            if abs(vel_diff) <= max_dv:
                js.velocity_deg_s = desired_vel
            else:
                js.velocity_deg_s += math.copysign(max_dv, vel_diff)

            step = js.velocity_deg_s * dt
            if abs(step) >= abs(error):
                js.current_angle = js.target_angle
                js.velocity_deg_s = 0.0
            else:
                js.current_angle = self.safety.clamp_angle(
                    js.current_angle + step,
                    js.config.min_angle,
                    js.config.max_angle,
                )

            self._write_joint_pwm(js)

    def _write_joint_pwm(self, js: JointState) -> None:
        norm = js.current_angle / 180.0
        norm = max(0.0, min(1.0, norm))
        pulse_us = js.config.min_pulse_us + norm * (js.config.max_pulse_us - js.config.min_pulse_us)
        self.pca9685.set_pulse_us(js.config.channel, pulse_us)
