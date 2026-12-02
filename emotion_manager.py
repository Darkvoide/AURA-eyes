"""Emotion state definitions, visual style parameters, and smooth transitions for AURA."""

from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional, Tuple


class EmotionState(str, Enum):
    """All 18 required AURA emotional states."""

    NORMAL = "NORMAL"
    HAPPY = "HAPPY"
    SAD = "SAD"
    CRYING = "CRYING"
    ANGRY = "ANGRY"
    AGGRESSIVE = "AGGRESSIVE"
    LOVE = "LOVE"
    POSSESSIVE = "POSSESSIVE"
    SURPRISED = "SURPRISED"
    CONFUSED = "CONFUSED"
    THINKING = "THINKING"
    LISTENING = "LISTENING"
    SPEAKING = "SPEAKING"
    SLEEPY = "SLEEPY"
    CURIOUS = "CURIOUS"
    RECOGNITION = "RECOGNITION"
    ALERT = "ALERT"
    ERROR = "ERROR"


ColorRGB = Tuple[int, int, int]


@dataclass(frozen=True)
class EmotionProfile:
    """Visual and behavioral parameters for an emotional state."""

    eye_color: ColorRGB
    glow_color: ColorRGB
    eye_width_scale: float = 1.0
    eye_height_scale: float = 1.0
    pupil_scale: float = 1.0
    top_lid: float = 0.0          # 0.0 = open, 1.0 = closed
    bottom_lid: float = 0.0       # 0.0 = open, 1.0 = raised cheek/lower lid
    brow_tilt: float = 0.0        # -1.0 = sad/worried outer droop, +1.0 = angry inner pinch
    mouth_curve: float = 0.1      # -1.0 = frown, +1.0 = big smile
    mouth_open: float = 0.0       # 0.0 = closed, 1.0 = wide open
    mouth_width_scale: float = 1.0
    eye_shape: str = "rounded"    # rounded, happy_arc, heart, alert_ring, x_error, crescent
    tear_drop: bool = False
    heart_pulse: bool = False
    blink_rate_hz: float = 0.22
    jitter: float = 0.0


EMOTION_PROFILES: Dict[EmotionState, EmotionProfile] = {
    EmotionState.NORMAL: EmotionProfile(
        eye_color=(72, 224, 255),
        glow_color=(24, 110, 150),
        mouth_curve=0.18,
    ),
    EmotionState.HAPPY: EmotionProfile(
        eye_color=(90, 255, 210),
        glow_color=(30, 150, 110),
        eye_width_scale=1.08,
        eye_height_scale=0.82,
        bottom_lid=0.45,
        mouth_curve=0.85,
        mouth_open=0.18,
        eye_shape="happy_arc",
        blink_rate_hz=0.28,
    ),
    EmotionState.SAD: EmotionProfile(
        eye_color=(90, 150, 235),
        glow_color=(30, 60, 120),
        eye_height_scale=0.86,
        top_lid=0.35,
        brow_tilt=-0.65,
        mouth_curve=-0.6,
        mouth_width_scale=0.8,
        blink_rate_hz=0.15,
    ),
    EmotionState.CRYING: EmotionProfile(
        eye_color=(110, 175, 255),
        glow_color=(35, 75, 145),
        eye_height_scale=0.72,
        top_lid=0.45,
        bottom_lid=0.3,
        brow_tilt=-0.85,
        mouth_curve=-0.8,
        mouth_open=0.28,
        tear_drop=True,
        blink_rate_hz=0.35,
        jitter=0.015,
    ),
    EmotionState.ANGRY: EmotionProfile(
        eye_color=(255, 110, 45),
        glow_color=(160, 45, 15),
        eye_height_scale=0.78,
        top_lid=0.38,
        bottom_lid=0.15,
        brow_tilt=0.85,
        pupil_scale=0.85,
        mouth_curve=-0.55,
        mouth_width_scale=0.9,
        blink_rate_hz=0.12,
    ),
    EmotionState.AGGRESSIVE: EmotionProfile(
        eye_color=(255, 48, 48),
        glow_color=(180, 18, 18),
        eye_width_scale=1.05,
        eye_height_scale=0.68,
        top_lid=0.45,
        bottom_lid=0.22,
        brow_tilt=1.0,
        pupil_scale=0.72,
        mouth_curve=-0.75,
        mouth_open=0.22,
        mouth_width_scale=1.1,
        blink_rate_hz=0.08,
        jitter=0.02,
    ),
    EmotionState.LOVE: EmotionProfile(
        eye_color=(255, 105, 180),
        glow_color=(165, 40, 105),
        eye_width_scale=1.1,
        eye_height_scale=1.05,
        mouth_curve=0.9,
        mouth_open=0.12,
        eye_shape="heart",
        heart_pulse=True,
        blink_rate_hz=0.25,
    ),
    EmotionState.POSSESSIVE: EmotionProfile(
        eye_color=(220, 65, 160),
        glow_color=(125, 25, 95),
        eye_height_scale=0.82,
        top_lid=0.3,
        brow_tilt=0.45,
        pupil_scale=1.15,
        mouth_curve=0.35,
        mouth_width_scale=0.88,
        heart_pulse=True,
        blink_rate_hz=0.10,
    ),
    EmotionState.SURPRISED: EmotionProfile(
        eye_color=(140, 245, 255),
        glow_color=(50, 150, 185),
        eye_width_scale=1.18,
        eye_height_scale=1.24,
        pupil_scale=0.72,
        mouth_curve=0.05,
        mouth_open=0.72,
        mouth_width_scale=0.65,
        blink_rate_hz=0.08,
    ),
    EmotionState.CONFUSED: EmotionProfile(
        eye_color=(130, 210, 255),
        glow_color=(45, 95, 145),
        eye_height_scale=0.92,
        top_lid=0.18,
        brow_tilt=-0.35,
        mouth_curve=-0.15,
        mouth_width_scale=0.75,
        blink_rate_hz=0.2,
    ),
    EmotionState.THINKING: EmotionProfile(
        eye_color=(125, 195, 255),
        glow_color=(45, 85, 150),
        eye_height_scale=0.88,
        top_lid=0.22,
        brow_tilt=-0.2,
        pupil_scale=0.92,
        mouth_curve=-0.05,
        mouth_width_scale=0.68,
        blink_rate_hz=0.16,
    ),
    EmotionState.LISTENING: EmotionProfile(
        eye_color=(85, 240, 230),
        glow_color=(25, 130, 130),
        eye_width_scale=1.06,
        eye_height_scale=1.08,
        pupil_scale=1.08,
        mouth_curve=0.24,
        mouth_width_scale=0.85,
        blink_rate_hz=0.24,
    ),
    EmotionState.SPEAKING: EmotionProfile(
        eye_color=(90, 235, 255),
        glow_color=(30, 125, 165),
        eye_width_scale=1.04,
        eye_height_scale=1.02,
        mouth_curve=0.35,
        mouth_open=0.35,
        blink_rate_hz=0.26,
    ),
    EmotionState.SLEEPY: EmotionProfile(
        eye_color=(85, 145, 200),
        glow_color=(25, 55, 95),
        eye_height_scale=0.55,
        top_lid=0.68,
        bottom_lid=0.15,
        mouth_curve=0.0,
        mouth_open=0.1,
        mouth_width_scale=0.65,
        eye_shape="crescent",
        blink_rate_hz=0.08,
    ),
    EmotionState.CURIOUS: EmotionProfile(
        eye_color=(95, 250, 240),
        glow_color=(30, 145, 140),
        eye_width_scale=1.1,
        eye_height_scale=1.12,
        pupil_scale=1.1,
        brow_tilt=-0.15,
        mouth_curve=0.32,
        mouth_open=0.08,
        blink_rate_hz=0.22,
    ),
    EmotionState.RECOGNITION: EmotionProfile(
        eye_color=(110, 255, 190),
        glow_color=(35, 165, 100),
        eye_width_scale=1.12,
        eye_height_scale=0.95,
        bottom_lid=0.35,
        mouth_curve=0.88,
        mouth_open=0.22,
        eye_shape="happy_arc",
        blink_rate_hz=0.3,
    ),
    EmotionState.ALERT: EmotionProfile(
        eye_color=(255, 65, 45),
        glow_color=(180, 30, 15),
        eye_width_scale=1.12,
        eye_height_scale=1.14,
        brow_tilt=0.75,
        pupil_scale=0.75,
        mouth_curve=-0.45,
        mouth_open=0.32,
        eye_shape="alert_ring",
        blink_rate_hz=0.1,
        jitter=0.015,
    ),
    EmotionState.ERROR: EmotionProfile(
        eye_color=(255, 80, 60),
        glow_color=(150, 30, 20),
        eye_width_scale=0.95,
        eye_height_scale=0.95,
        mouth_curve=-0.5,
        mouth_width_scale=0.85,
        eye_shape="x_error",
        blink_rate_hz=0.0,
    ),
}


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _lerp_color(c1: ColorRGB, c2: ColorRGB, t: float) -> ColorRGB:
    return (
        int(round(_lerp(c1[0], c2[0], t))),
        int(round(_lerp(c1[1], c2[1], t))),
        int(round(_lerp(c1[2], c2[2], t))),
    )


@dataclass
class BlendedEmotion:
    """Smoothly interpolated emotion parameters for the current frame."""

    state: EmotionState
    eye_color: ColorRGB
    glow_color: ColorRGB
    eye_width_scale: float
    eye_height_scale: float
    pupil_scale: float
    top_lid: float
    bottom_lid: float
    brow_tilt: float
    mouth_curve: float
    mouth_open: float
    mouth_width_scale: float
    eye_shape: str
    tear_drop: bool
    heart_pulse: bool
    blink_rate_hz: float
    jitter: float


class EmotionManager:
    """Manages active emotion state and smooth transitions between emotions."""

    def __init__(self, initial_state: EmotionState = EmotionState.NORMAL, transition_sec: float = 0.35) -> None:
        self._current_state: EmotionState = initial_state
        self._previous_profile: EmotionProfile = EMOTION_PROFILES[initial_state]
        self._target_profile: EmotionProfile = EMOTION_PROFILES[initial_state]
        self._transition_sec: float = max(0.05, transition_sec)
        self._transition_start: float = time.monotonic()
        self._last_change_time: float = self._transition_start
        self._locked_until: float = 0.0

    @property
    def current_state(self) -> EmotionState:
        return self._current_state

    def set_emotion(
        self,
        state: EmotionState | str,
        transition_sec: Optional[float] = None,
        lock_sec: float = 0.0,
        force: bool = False,
    ) -> bool:
        """Transition smoothly to a new emotion state."""
        target = EmotionState(state) if isinstance(state, str) else state
        now = time.monotonic()
        if not force and now < self._locked_until and target not in (EmotionState.ALERT, EmotionState.ERROR, EmotionState.AGGRESSIVE):
            return False

        if target == self._current_state and lock_sec <= 0.0:
            return True

        blended_now = self.get_blended(now)
        self._previous_profile = EmotionProfile(
            eye_color=blended_now.eye_color,
            glow_color=blended_now.glow_color,
            eye_width_scale=blended_now.eye_width_scale,
            eye_height_scale=blended_now.eye_height_scale,
            pupil_scale=blended_now.pupil_scale,
            top_lid=blended_now.top_lid,
            bottom_lid=blended_now.bottom_lid,
            brow_tilt=blended_now.brow_tilt,
            mouth_curve=blended_now.mouth_curve,
            mouth_open=blended_now.mouth_open,
            mouth_width_scale=blended_now.mouth_width_scale,
            eye_shape=blended_now.eye_shape,
            tear_drop=blended_now.tear_drop,
            heart_pulse=blended_now.heart_pulse,
            blink_rate_hz=blended_now.blink_rate_hz,
            jitter=blended_now.jitter,
        )
        self._current_state = target
        self._target_profile = EMOTION_PROFILES[target]
        if transition_sec is not None:
            self._transition_sec = max(0.05, transition_sec)
        self._transition_start = now
        self._last_change_time = now
        if lock_sec > 0.0:
            self._locked_until = now + lock_sec
        return True

    def get_blended(self, now: Optional[float] = None) -> BlendedEmotion:
        """Return smoothly interpolated emotion parameters for rendering."""
        t_now = time.monotonic() if now is None else now
        raw = min(1.0, max(0.0, (t_now - self._transition_start) / self._transition_sec))
        # Smoothstep easing
        t = raw * raw * (3.0 - 2.0 * raw)
        a = self._previous_profile
        b = self._target_profile
        return BlendedEmotion(
            state=self._current_state,
            eye_color=_lerp_color(a.eye_color, b.eye_color, t),
            glow_color=_lerp_color(a.glow_color, b.glow_color, t),
            eye_width_scale=_lerp(a.eye_width_scale, b.eye_width_scale, t),
            eye_height_scale=_lerp(a.eye_height_scale, b.eye_height_scale, t),
            pupil_scale=_lerp(a.pupil_scale, b.pupil_scale, t),
            top_lid=_lerp(a.top_lid, b.top_lid, t),
            bottom_lid=_lerp(a.bottom_lid, b.bottom_lid, t),
            brow_tilt=_lerp(a.brow_tilt, b.brow_tilt, t),
            mouth_curve=_lerp(a.mouth_curve, b.mouth_curve, t),
            mouth_open=_lerp(a.mouth_open, b.mouth_open, t),
            mouth_width_scale=_lerp(a.mouth_width_scale, b.mouth_width_scale, t),
            eye_shape=b.eye_shape if t >= 0.35 else a.eye_shape,
            tear_drop=b.tear_drop if t >= 0.4 else a.tear_drop,
            heart_pulse=b.heart_pulse if t >= 0.4 else a.heart_pulse,
            blink_rate_hz=_lerp(a.blink_rate_hz, b.blink_rate_hz, t),
            jitter=_lerp(a.jitter, b.jitter, t),
        )
