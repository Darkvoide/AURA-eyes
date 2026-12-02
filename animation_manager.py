"""Animation state manager for blinking, gaze smoothing, breathing, and lip-sync."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass
from typing import Tuple

from emotion_manager import BlendedEmotion, EmotionState


@dataclass
class FaceAnimationState:
    """Frame-by-frame animated parameters consumed by eye and mouth renderers."""

    gaze_x: float = 0.0           # -1.0 (left) to +1.0 (right)
    gaze_y: float = 0.0           # -1.0 (up) to +1.0 (down)
    blink_amount: float = 0.0     # 0.0 (open) to 1.0 (closed)
    speech_open: float = 0.0      # 0.0 to 1.0 lip-sync modulation
    breath_offset: float = 0.0    # Subtle idle vertical float
    pulse_scale: float = 1.0      # Heart/alert pulse scale
    tear_progress: float = 0.0    # 0.0 to 1.0 tear drop cycle
    thinking_phase: float = 0.0   # 0.0 to 2*pi for thinking mouth/eye cue
    jitter_x: float = 0.0
    jitter_y: float = 0.0


class AnimationManager:
    """Computes smooth eye gaze, natural blinking, talking mouth, and idle animations."""

    def __init__(self, gaze_smoothing: float = 12.0) -> None:
        self._gaze_smoothing = gaze_smoothing
        self._target_gaze_x = 0.0
        self._target_gaze_y = 0.0
        self._gaze_x = 0.0
        self._gaze_y = 0.0

        self._blink_timer = 0.0
        self._next_blink_interval = 3.2
        self._blink_duration = 0.16
        self._is_blinking = False
        self._blink_elapsed = 0.0

        self._speaking = False
        self._speech_level = 0.0
        self._speech_phase = 0.0
        self._thinking_phase = 0.0
        self._tear_progress = 0.0
        self._time_acc = 0.0

    def set_target_gaze(self, x: float, y: float) -> None:
        """Set normalized gaze target in [-1.0, 1.0]."""
        self._target_gaze_x = max(-1.0, min(1.0, x))
        self._target_gaze_y = max(-1.0, min(1.0, y))

    def set_speaking(self, speaking: bool, audio_level: float = 0.6) -> None:
        """Enable/disable talking mouth animation with optional audio amplitude [0..1]."""
        self._speaking = speaking
        self._speech_level = max(0.0, min(1.0, audio_level))

    def trigger_blink(self) -> None:
        """Trigger an immediate natural blink."""
        if not self._is_blinking:
            self._is_blinking = True
            self._blink_elapsed = 0.0

    @property
    def gaze(self) -> Tuple[float, float]:
        return (self._gaze_x, self._gaze_y)

    def update(self, dt: float, emotion: BlendedEmotion) -> FaceAnimationState:
        """Advance all face animations by dt seconds."""
        dt = max(0.0, min(0.1, dt))
        self._time_acc += dt

        # Smooth exponential gaze interpolation (eyes move smoothly toward target)
        alpha = 1.0 - math.exp(-self._gaze_smoothing * dt)
        self._gaze_x += (self._target_gaze_x - self._gaze_x) * alpha
        self._gaze_y += (self._target_gaze_y - self._gaze_y) * alpha

        # Natural blinking driven by emotion blink rate
        blink_amount = 0.0
        if emotion.blink_rate_hz > 0.001:
            if self._is_blinking:
                self._blink_elapsed += dt
                if self._blink_elapsed >= self._blink_duration:
                    self._is_blinking = False
                    self._blink_elapsed = 0.0
                    mean_interval = 1.0 / emotion.blink_rate_hz
                    self._next_blink_interval = random.uniform(0.6 * mean_interval, 1.4 * mean_interval)
                else:
                    half = self._blink_duration * 0.5
                    if self._blink_elapsed < half:
                        blink_amount = self._blink_elapsed / half
                    else:
                        blink_amount = 1.0 - (self._blink_elapsed - half) / half
            else:
                self._blink_timer += dt
                if self._blink_timer >= self._next_blink_interval:
                    self._blink_timer = 0.0
                    self._is_blinking = True
                    self._blink_elapsed = 0.0

        # Talking mouth modulation
        speech_open = 0.0
        if self._speaking or emotion.state == EmotionState.SPEAKING:
            self._speech_phase += dt * 15.0
            wave = 0.5 + 0.35 * math.sin(self._speech_phase) + 0.15 * math.sin(self._speech_phase * 2.3 + 0.7)
            speech_open = max(0.05, min(1.0, wave * max(0.35, self._speech_level)))

        # Thinking & tear cycles
        self._thinking_phase = (self._thinking_phase + dt * 3.0) % (2.0 * math.pi)
        if emotion.tear_drop:
            self._tear_progress = (self._tear_progress + dt * 0.75) % 1.0
        else:
            self._tear_progress = 0.0

        # Subtle idle breathing & pulse
        breath_offset = math.sin(self._time_acc * 1.8) * 3.0
        pulse_scale = 1.0 + (0.08 * math.sin(self._time_acc * 5.0) if emotion.heart_pulse else 0.0)

        jitter_x = 0.0
        jitter_y = 0.0
        if emotion.jitter > 0.001:
            jitter_x = random.uniform(-emotion.jitter, emotion.jitter)
            jitter_y = random.uniform(-emotion.jitter, emotion.jitter)

        return FaceAnimationState(
            gaze_x=self._gaze_x,
            gaze_y=self._gaze_y,
            blink_amount=max(0.0, min(1.0, blink_amount)),
            speech_open=speech_open,
            breath_offset=breath_offset,
            pulse_scale=pulse_scale,
            tear_progress=self._tear_progress,
            thinking_phase=self._thinking_phase,
            jitter_x=jitter_x,
            jitter_y=jitter_y,
        )
