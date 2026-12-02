"""Original Eilik/EMO-inspired digital eye renderer for AURA."""

from __future__ import annotations

import math
from typing import Any, Tuple

from animation_manager import FaceAnimationState
from emotion_manager import BlendedEmotion


class EyeRenderer:
    """Renders two expressive digital eyes with pupils, eyelids, glow, and emotion shapes."""

    def __init__(self, width: int = 800, height: int = 480, glow_enabled: bool = True) -> None:
        self.width = width
        self.height = height
        self.glow_enabled = glow_enabled

    def render_pygame(
        self,
        surface: Any,
        pygame_mod: Any,
        emotion: BlendedEmotion,
        anim: FaceAnimationState,
        bg_color: Tuple[int, int, int],
    ) -> None:
        """Draw left and right eyes onto a pygame Surface."""
        cx = self.width * 0.5
        cy = self.height * 0.42 + anim.breath_offset
        eye_spacing = self.width * 0.21
        base_w = self.width * 0.17 * emotion.eye_width_scale * anim.pulse_scale
        base_h = self.height * 0.34 * emotion.eye_height_scale * anim.pulse_scale

        # Apply blink compression
        open_factor = max(0.06, 1.0 - anim.blink_amount * 0.94)
        eff_h = base_h * open_factor

        jx = anim.jitter_x * self.width
        jy = anim.jitter_y * self.height

        for side in (-1, 1):
            ex = cx + side * eye_spacing + jx
            ey = cy + jy
            self._draw_single_eye_pygame(
                surface,
                pygame_mod,
                ex,
                ey,
                base_w,
                eff_h,
                base_h,
                side,
                emotion,
                anim,
                bg_color,
            )

    def _draw_single_eye_pygame(
        self,
        surface: Any,
        pg: Any,
        ex: float,
        ey: float,
        w: float,
        h: float,
        unblinked_h: float,
        side: int,
        emotion: BlendedEmotion,
        anim: FaceAnimationState,
        bg_color: Tuple[int, int, int],
    ) -> None:
        color = emotion.eye_color
        glow = emotion.glow_color

        # Soft outer glow aura
        if self.glow_enabled and h > 10:
            glow_rect = pg.Rect(int(ex - w * 0.58), int(ey - h * 0.58), int(w * 1.16), int(h * 1.16))
            pg.draw.rect(surface, glow, glow_rect, border_radius=int(min(w, h) * 0.38))

        shape = emotion.eye_shape
        if shape == "x_error":
            self._draw_x_eye(surface, pg, ex, ey, w * 0.45, h * 0.45, color)
            return
        if shape == "heart" and anim.blink_amount < 0.6:
            self._draw_heart_eye(surface, pg, ex, ey, w * 0.52, h * 0.48, color)
            return
        if shape == "happy_arc" and anim.blink_amount < 0.6:
            self._draw_happy_arc_eye(surface, pg, ex, ey, w, h, color)
            return
        if shape == "crescent":
            self._draw_crescent_eye(surface, pg, ex, ey, w, h, color)
            return

        # Standard rounded AURA eye body
        rect = pg.Rect(int(ex - w * 0.5), int(ey - h * 0.5), int(w), int(h))
        radius = int(min(w, h) * 0.36)
        pg.draw.rect(surface, color, rect, border_radius=max(4, radius))

        # Pupil & specular highlight (when eye is sufficiently open)
        if h > 26:
            pupil_r = max(6, int(min(w, unblinked_h) * 0.22 * emotion.pupil_scale))
            max_px = w * 0.24
            max_py = h * 0.22
            px = ex + anim.gaze_x * max_px
            py = ey + anim.gaze_y * max_py
            pg.draw.circle(surface, (10, 18, 30), (int(px), int(py)), pupil_r)

            # Specular highlight dot
            hl_r = max(3, int(pupil_r * 0.35))
            pg.draw.circle(surface, (240, 252, 255), (int(px - pupil_r * 0.35), int(py - pupil_r * 0.35)), hl_r)

            if shape == "alert_ring":
                pg.draw.circle(surface, (255, 220, 120), (int(px), int(py)), max(4, pupil_r // 2), width=2)

        # Eyelid masking (top & bottom) with brow tilt
        top_cov = emotion.top_lid * h * 0.65
        if top_cov > 2 or abs(emotion.brow_tilt) > 0.05:
            tilt_drop = emotion.brow_tilt * 18.0 * side
            pts = [
                (int(ex - w * 0.56), int(ey - h * 0.6)),
                (int(ex + w * 0.56), int(ey - h * 0.6)),
                (int(ex + w * 0.56), int(ey - h * 0.5 + top_cov + tilt_drop)),
                (int(ex - w * 0.56), int(ey - h * 0.5 + top_cov - tilt_drop)),
            ]
            pg.draw.polygon(surface, bg_color, pts)

        bot_cov = emotion.bottom_lid * h * 0.55
        if bot_cov > 2:
            bot_rect = pg.Rect(int(ex - w * 0.55), int(ey + h * 0.5 - bot_cov), int(w * 1.1), int(bot_cov + 12))
            pg.draw.rect(surface, bg_color, bot_rect)

        # Animated tear drop for CRYING
        if emotion.tear_drop:
            ty = ey + h * 0.45 + anim.tear_progress * (self.height * 0.18)
            tx = ex + side * (w * 0.2)
            pg.draw.circle(surface, (140, 215, 255), (int(tx), int(ty)), 6)

    def _draw_happy_arc_eye(self, surface: Any, pg: Any, ex: float, ey: float, w: float, h: float, color: Tuple[int, int, int]) -> None:
        pts = []
        steps = 16
        for i in range(steps + 1):
            t = i / steps
            x = ex - w * 0.45 + t * w * 0.9
            y = ey + h * 0.1 - math.sin(t * math.pi) * (h * 0.48)
            pts.append((int(x), int(y)))
        pg.draw.lines(surface, color, False, pts, max(6, int(w * 0.11)))

    def _draw_crescent_eye(self, surface: Any, pg: Any, ex: float, ey: float, w: float, h: float, color: Tuple[int, int, int]) -> None:
        pts = []
        steps = 16
        for i in range(steps + 1):
            t = i / steps
            x = ex - w * 0.44 + t * w * 0.88
            y = ey - h * 0.05 + math.sin(t * math.pi) * (h * 0.32)
            pts.append((int(x), int(y)))
        pg.draw.lines(surface, color, False, pts, max(5, int(w * 0.09)))

    def _draw_heart_eye(self, surface: Any, pg: Any, ex: float, ey: float, rx: float, ry: float, color: Tuple[int, int, int]) -> None:
        pts = []
        for i in range(36):
            t = (i / 36.0) * 2.0 * math.pi
            hx = 16 * (math.sin(t) ** 3)
            hy = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((int(ex + (hx / 17.0) * rx), int(ey + (hy / 17.0) * ry)))
        pg.draw.polygon(surface, color, pts)

    def _draw_x_eye(self, surface: Any, pg: Any, ex: float, ey: float, rx: float, ry: float, color: Tuple[int, int, int]) -> None:
        thickness = max(6, int(rx * 0.22))
        pg.draw.line(surface, color, (int(ex - rx), int(ey - ry)), (int(ex + rx), int(ey + ry)), thickness)
        pg.draw.line(surface, color, (int(ex - rx), int(ey + ry)), (int(ex + rx), int(ey - ry)), thickness)
