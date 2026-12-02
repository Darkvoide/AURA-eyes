"""High-level safe reusable upper-body actions combining face, head, and arms."""

from __future__ import annotations

from typing import Optional

from animation_manager import AnimationManager
from emotion_manager import EmotionManager, EmotionState
from gesture_controller import GestureController
from head_controller import HeadController
from joint_controller import JointController
from safety_manager import SafetyManager


class UpperBodyActions:
    """Orchestrates expressive digital face + safe upper-body physical actions."""

    def __init__(
        self,
        emotions: EmotionManager,
        animation: AnimationManager,
        head: HeadController,
        gestures: GestureController,
        joints: JointController,
        safety: SafetyManager,
    ) -> None:
        self.emotions = emotions
        self.animation = animation
        self.head = head
        self.gestures = gestures
        self.joints = joints
        self.safety = safety

    def greeting(self, side: str = "right") -> None:
        self.emotions.set_emotion(EmotionState.HAPPY)
        self.animation.set_speaking(False)
        self.gestures.greeting_sweep(side=side)

    def waving(self, side: str = "right", cycles: int = 2) -> None:
        self.emotions.set_emotion(EmotionState.HAPPY)
        self.gestures.wave(side=side, cycles=cycles)

    def listening(self, occasional_nod: bool = False) -> None:
        self.emotions.set_emotion(EmotionState.LISTENING)
        self.animation.set_speaking(False)
        self.gestures.return_arms_neutral(speed="slow")
        if occasional_nod:
            self.head.nod_once()

    def thinking(self) -> None:
        self.emotions.set_emotion(EmotionState.THINKING)
        self.animation.set_speaking(False)
        self.head.tilt_for_thinking()
        self.gestures.thinking_pose()

    def speaking(self, longer_response: bool = False, audio_level: float = 0.65) -> None:
        self.emotions.set_emotion(EmotionState.SPEAKING)
        self.animation.set_speaking(True, audio_level=audio_level)
        if longer_response and not self.gestures.is_busy:
            self.gestures.small_speaking_gesture()

    def stop_speaking(self) -> None:
        self.animation.set_speaking(False)
        if self.emotions.current_state == EmotionState.SPEAKING:
            self.emotions.set_emotion(EmotionState.NORMAL)

    def recognition(self, wave: bool = True, love_mode: bool = False) -> None:
        self.emotions.set_emotion(EmotionState.LOVE if love_mode else EmotionState.RECOGNITION, lock_sec=2.0)
        self.animation.set_speaking(False)
        self.head.nod_once()
        if wave:
            self.gestures.wave(side="right", cycles=2)

    def sadness(self, crying: bool = False) -> None:
        self.emotions.set_emotion(EmotionState.CRYING if crying else EmotionState.SAD)
        self.animation.set_speaking(False)
        self.gestures.return_arms_neutral(speed="very_slow")
        self.head.tilt_for_sadness()

    def anger(self, aggressive: bool = False) -> None:
        self.emotions.set_emotion(EmotionState.AGGRESSIVE if aggressive else EmotionState.ANGRY)
        self.animation.set_speaking(False)
        # Keep arms still in controlled neutral/alert position; no sudden/threatening motion
        self.gestures.return_arms_neutral(speed="slow")

    def crime_alert(self) -> None:
        self.safety.set_crime_alert(True)
        self.emotions.set_emotion(EmotionState.ALERT, force=True, lock_sec=3.0)
        self.animation.set_speaking(False)
        self.gestures.cancel_all()
        self.joints.stop_all(cut_pwm=False)

        # Move to predefined safe upper-body alert pose ONLY if validated in config
        if self.safety.validated_alert_pose_enabled and self.safety.can_move():
            self.joints.move_to_center(["neck_pan", "neck_tilt"], speed="slow")
            self.gestures.return_arms_neutral(speed="slow")

    def obstacle_detected(self) -> None:
        self.safety.set_obstacle_detected(True, reason="OBSTACLE_DETECTED")
        self.gestures.cancel_all()
        self.joints.stop_all(cut_pwm=False)
        self.emotions.set_emotion(EmotionState.ALERT, force=True)

    def goodbye(self) -> None:
        self.emotions.set_emotion(EmotionState.HAPPY)
        self.animation.set_speaking(False)
        self.gestures.wave(side="right", cycles=2)
        self.head.return_to_center()

    def emergency_stop(self, reason: str = "EMERGENCY_STOP") -> None:
        self.safety.trigger_emergency_stop(reason=reason)
        self.gestures.cancel_all()
        self.joints.stop_all(cut_pwm=True)
        self.animation.set_speaking(False)
        self.emotions.set_emotion(EmotionState.ERROR, force=True)
