"""Coordinated eye-first, slow-neck-follow head controller for AURA."""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

from animation_manager import AnimationManager
from joint_controller import JointController


class HeadController:
    """Coordinates digital eye gaze with slow, safety-limited neck pan/tilt."""

    def __init__(
        self,
        config: Dict[str, Any],
        joints: JointController,
        animation: AnimationManager,
    ) -> None:
        self.joints = joints
        self.animation = animation

        att = config.get("attention", {})
        self.eye_deadzone: float = float(att.get("eye_deadzone", 0.05))
        self.neck_deadzone: float = float(att.get("neck_deadzone", 0.14))
        self.neck_follow_delay_sec: float = float(att.get("neck_follow_delay_sec", 0.25))
        self.neck_gain_pan: float = float(att.get("neck_gain_pan", 22.0))
        self.neck_gain_tilt: float = float(att.get("neck_gain_tilt", 12.0))
        self.return_speed: str = str(att.get("return_to_center_speed", "slow"))

        self._person_present: bool = False
        self._person_detected_at: float = 0.0
        self._nod_phase: int = 0
        self._nod_timer: float = 0.0

    def track_target(self, norm_x: float, norm_y: float, now: Optional[float] = None) -> None:
        """
        Coordinate eyes and neck toward normalized target (norm_x, norm_y in [-1, 1]).
        Eyes move first; neck follows slowly after neck_follow_delay_sec and beyond neck_deadzone.
        """
        t_now = time.monotonic() if now is None else now
        if not self._person_present:
            self._person_present = True
            self._person_detected_at = t_now

        nx = max(-1.0, min(1.0, norm_x))
        ny = max(-1.0, min(1.0, norm_y))

        # 1. Eyes move first (with small deadzone)
        eye_x = 0.0 if abs(nx) < self.eye_deadzone else nx
        eye_y = 0.0 if abs(ny) < self.eye_deadzone else ny
        self.animation.set_target_gaze(eye_x, eye_y)

        # 2. Neck follows slowly after delay and outside neck deadzone
        if (t_now - self._person_detected_at) < self.neck_follow_delay_sec:
            return

        if self.joints.is_enabled("neck_pan"):
            if abs(nx) <= self.neck_deadzone:
                self.joints.move_to_center(["neck_pan"], speed="slow")
            else:
                pan_offset = -nx * self.neck_gain_pan
                self.joints.set_offset_from_center("neck_pan", pan_offset, speed="slow")

        if self.joints.is_enabled("neck_tilt") and self._nod_phase == 0:
            if abs(ny) <= self.neck_deadzone:
                self.joints.move_to_center(["neck_tilt"], speed="slow")
            else:
                # ny < 0 means person is above camera center -> tilt upward
                tilt_offset = -ny * self.neck_gain_tilt
                self.joints.set_offset_from_center("neck_tilt", tilt_offset, speed="slow")

    def on_person_lost(self) -> None:
        """Return eyes and neck smoothly toward center after person leaves."""
        self._person_present = False
        self.animation.set_target_gaze(0.0, 0.0)
        self.return_to_center()

    def return_to_center(self) -> None:
        self.joints.move_to_center(["neck_pan", "neck_tilt"], speed=self.return_speed)

    def nod_once(self) -> None:
        """Perform a gentle single nod if neck_tilt is enabled."""
        if not self.joints.is_enabled("neck_tilt"):
            return
        self._nod_phase = 1
        self._nod_timer = 0.0
        self.joints.set_offset_from_center("neck_tilt", -8.0, speed="slow")

    def tilt_for_thinking(self) -> None:
        """Slightly tilt head upward/sideways for thinking if neck joints are enabled."""
        self.animation.set_target_gaze(0.25, -0.45)
        if self.joints.is_enabled("neck_tilt"):
            self.joints.set_offset_from_center("neck_tilt", 6.0, speed="slow")
        if self.joints.is_enabled("neck_pan"):
            self.joints.set_offset_from_center("neck_pan", 5.0, speed="very_slow")

    def tilt_for_sadness(self) -> None:
        """Slightly lower head for sadness if neck_tilt is enabled."""
        self.animation.set_target_gaze(0.0, 0.35)
        if self.joints.is_enabled("neck_tilt"):
            self.joints.set_offset_from_center("neck_tilt", -10.0, speed="very_slow")

    def update(self, dt: float) -> None:
        """Advance multi-step head gestures like nodding."""
        if self._nod_phase == 0:
            return
        self._nod_timer += dt
        if self._nod_phase == 1 and self._nod_timer >= 0.35:
            self._nod_phase = 2
            self._nod_timer = 0.0
            self.joints.move_to_center(["neck_tilt"], speed="slow")
        elif self._nod_phase == 2 and self._nod_timer >= 0.4:
            self._nod_phase = 0
            self._nod_timer = 0.0
