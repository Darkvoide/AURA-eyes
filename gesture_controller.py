"""Non-blocking, configuration-aware upper-body gesture sequencer for AURA."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, Optional

from joint_controller import JointController


@dataclass
class GestureStep:
    """Single keyframe in an upper-body gesture."""

    offsets_from_center: Dict[str, float] = field(default_factory=dict)
    return_neutral: bool = False
    speed: str = "slow"
    hold_sec: float = 0.2


class GestureController:
    """Executes safe, interruptible, configuration-aware arm/upper-body gestures."""

    def __init__(self, joints: JointController) -> None:
        self.joints = joints
        self._queue: Deque[GestureStep] = deque()
        self._active_step: Optional[GestureStep] = None
        self._hold_elapsed: float = 0.0
        self._current_name: str = ""

    @property
    def is_busy(self) -> bool:
        return self._active_step is not None or len(self._queue) > 0

    @property
    def current_gesture(self) -> str:
        return self._current_name

    def cancel_all(self) -> None:
        """Immediately cancel any active or queued gestures."""
        self._queue.clear()
        self._active_step = None
        self._hold_elapsed = 0.0
        self._current_name = ""

    def enqueue_sequence(self, name: str, steps: list[GestureStep], replace: bool = True) -> None:
        if replace:
            self.cancel_all()
        self._current_name = name
        for step in steps:
            self._queue.append(step)

    def _select_arm_side(self, preferred: str = "right") -> str:
        """Pick preferred arm side if enabled, else fall back to the other side if available."""
        opp = "left" if preferred == "right" else "right"
        if self.joints.is_enabled(f"{preferred}_shoulder") or self.joints.is_enabled(f"{preferred}_elbow"):
            return preferred
        if self.joints.is_enabled(f"{opp}_shoulder") or self.joints.is_enabled(f"{opp}_elbow"):
            return opp
        return preferred

    def wave(self, side: str = "right", cycles: int = 2) -> None:
        """Raise arm, bend elbow if available, wave gently 2-3 times, and return to neutral."""
        s = self._select_arm_side(side)
        steps: list[GestureStep] = []

        raise_pose: Dict[str, float] = {
            f"{s}_shoulder": 35.0,
            f"{s}_elbow": 25.0,
        }
        steps.append(GestureStep(offsets_from_center=raise_pose, speed="slow", hold_sec=0.25))

        for _ in range(max(1, min(3, cycles))):
            if self.joints.is_enabled(f"{s}_wrist"):
                steps.append(GestureStep(offsets_from_center={f"{s}_wrist": 18.0}, speed="medium", hold_sec=0.18))
                steps.append(GestureStep(offsets_from_center={f"{s}_wrist": -18.0}, speed="medium", hold_sec=0.18))
            elif self.joints.is_enabled(f"{s}_elbow"):
                steps.append(GestureStep(offsets_from_center={f"{s}_elbow": 35.0}, speed="medium", hold_sec=0.2))
                steps.append(GestureStep(offsets_from_center={f"{s}_elbow": 10.0}, speed="medium", hold_sec=0.2))
            else:
                steps.append(GestureStep(offsets_from_center={f"{s}_shoulder": 42.0}, speed="slow", hold_sec=0.22))
                steps.append(GestureStep(offsets_from_center={f"{s}_shoulder": 28.0}, speed="slow", hold_sec=0.22))

        steps.append(GestureStep(return_neutral=True, speed="slow", hold_sec=0.1))
        self.enqueue_sequence("wave", steps, replace=True)

    def greeting_sweep(self, side: str = "right") -> None:
        """Raise one arm, move slowly side-to-side, and return to neutral."""
        s = self._select_arm_side(side)
        steps = [
            GestureStep(offsets_from_center={f"{s}_shoulder": 32.0, f"{s}_elbow": 20.0}, speed="slow", hold_sec=0.25),
            GestureStep(offsets_from_center={f"{s}_shoulder": 40.0, f"{s}_upper_arm": 15.0}, speed="slow", hold_sec=0.25),
            GestureStep(offsets_from_center={f"{s}_shoulder": 24.0, f"{s}_upper_arm": -15.0}, speed="slow", hold_sec=0.25),
            GestureStep(return_neutral=True, speed="slow", hold_sec=0.1),
        ]
        self.enqueue_sequence("greeting", steps, replace=True)

    def small_speaking_gesture(self, side: str = "right") -> None:
        """Subtle single-arm gesture for longer spoken responses (never continuous)."""
        s = self._select_arm_side(side)
        steps = [
            GestureStep(offsets_from_center={f"{s}_shoulder": 14.0, f"{s}_elbow": 15.0}, speed="slow", hold_sec=0.35),
            GestureStep(return_neutral=True, speed="slow", hold_sec=0.1),
        ]
        self.enqueue_sequence("speaking_gesture", steps, replace=True)

    def thinking_pose(self, side: str = "right") -> None:
        """Move one arm slightly toward body if mechanically safe, then return neutral."""
        s = self._select_arm_side(side)
        steps = [
            GestureStep(offsets_from_center={f"{s}_shoulder": 12.0, f"{s}_elbow": 28.0}, speed="slow", hold_sec=1.2),
            GestureStep(return_neutral=True, speed="slow", hold_sec=0.1),
        ]
        self.enqueue_sequence("thinking_pose", steps, replace=True)

    def return_arms_neutral(self, speed: str = "slow") -> None:
        """Lower arms slowly to neutral position."""
        arm_joints = [
            "left_shoulder", "left_upper_arm", "left_elbow", "left_wrist",
            "right_shoulder", "right_upper_arm", "right_elbow", "right_wrist",
            "waist_pan",
        ]
        self.cancel_all()
        self.joints.move_to_neutral(arm_joints, speed=speed)

    def update(self, dt: float) -> None:
        """Advance active gesture keyframes without blocking the main loop."""
        if self._active_step is None:
            if not self._queue:
                self._current_name = ""
                return
            self._active_step = self._queue.popleft()
            self._hold_elapsed = 0.0
            self._apply_step(self._active_step)
            return

        if not self.joints.is_moving():
            self._hold_elapsed += dt
            if self._hold_elapsed >= self._active_step.hold_sec:
                self._active_step = None

    def _apply_step(self, step: GestureStep) -> None:
        if step.return_neutral:
            self.joints.move_to_neutral(
                [
                    "left_shoulder", "left_upper_arm", "left_elbow", "left_wrist",
                    "right_shoulder", "right_upper_arm", "right_elbow", "right_wrist",
                ],
                speed=step.speed,
            )
            return
        for joint_name, offset in step.offsets_from_center.items():
            if self.joints.is_enabled(joint_name):
                self.joints.set_offset_from_center(joint_name, offset, speed=step.speed)
