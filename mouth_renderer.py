"""Expressive animated mouth and talking lip-sync renderer for AURA."""

from __future__ import annotations

import math
from typing import Any, Tuple

from animation_manager import FaceAnimationState
from emotion_manager import BlendedEmotion, EmotionState


class MouthRenderer:
    """Renders AURA's digital mouth with emotion curves and talking modulation."""

    def __init__(self, width: int = 800, height: int = 480) -> None:
        self.width = width
        self.height = height

    def render_pygame(
        self,
        surface: Any,
        pygame_mod: Any,
        emotion: BlendedEmotion,
        anim: FaceAnimationState,
        bg_color: Tuple[int, int, int],
    ) -> None:
        """Draw the mouth onto a pygame Surface."""
        cx = self.width * 0.5 + anim.jitter_x * self.width
        cy = self.height * 0.74 + anim.breath_offset * 0.6 + anim.jitter_y * self.height
        half_w = self.width * 0.13 * emotion.mouth_width_scale
        open_amt = max(emotion.mouth_open, anim.speech_open)
        curve = emotion.mouth_curve
        color = emotion.eye_color

        # Thinking subtle wavy mouth
        if emotion.state == EmotionState.THINKING and open_amt < 0.15:
            pts = []
            for i in range(17):
                t = i / 16.0
                x = cx - half_w * 0.7 + t * half_w * 1.4
                y = cy + math.sin(t * math.pi * 2.0 + anim.thinking_phase) * 5.0
                pts.append((int(x), int(y)))
            pygame_mod.draw.lines(surface, color, False, pts, 5)
            return

        # Open talking or expressive mouth
        if open_amt > 0.08:
            mouth_h = max(8.0, self.height * 0.14 * open_amt)
            top_pts = []
            bot_pts = []
            steps = 16
            for i in range(steps + 1):
                t = i / steps
                x = cx - half_w + t * (half_w * 2.0)
                arch = math.sin(t * math.pi)
                y_mid = cy + curve * 16.0 * (arch - 0.5)
                top_pts.append((int(x), int(y_mid - mouth_h * 0.45 * arch)))
                bot_pts.append((int(x), int(y_mid + mouth_h * 0.55 * arch)))
            poly = top_pts + list(reversed(bot_pts))
            pygame_mod.draw.polygon(surface, color, poly)
            # Inner dark cavity for depth
            inner_top = [(x, int(y + 3)) for (x, y) in top_pts[2:-2]]
            inner_bot = [(x, int(y - 3)) for (x, y) in bot_pts[2:-2]]
            if len(inner_top) >= 2:
                pygame_mod.draw.polygon(surface, bg_color, inner_top + list(reversed(inner_bot)))
            return

        # Closed curved mouth line
        pts = []
        steps = 18
        for i in range(steps + 1):
            t = i / steps
            x = cx - half_w + t * (half_w * 2.0)
            y = cy + curve * 22.0 * math.sin(t * math.pi) - curve * 8.0
            pts.append((int(x), int(y)))
        pygame_mod.draw.lines(surface, color, False, pts, 6)
