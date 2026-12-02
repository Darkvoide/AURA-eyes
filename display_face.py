"""Display coordinator for AURA's Waveshare 4.3-inch face (pygame + headless fallback)."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Tuple

from animation_manager import AnimationManager, FaceAnimationState
from emotion_manager import BlendedEmotion, EmotionManager
from eye_renderer import EyeRenderer
from mouth_renderer import MouthRenderer

logger = logging.getLogger(__name__)


class DisplayFace:
    """Renders AURA's digital eyes and mouth independently of physical servo hardware."""

    def __init__(
        self,
        config: Dict[str, Any],
        emotion_manager: EmotionManager,
        animation_manager: AnimationManager,
    ) -> None:
        disp_cfg = config.get("display", {})
        self.width: int = int(disp_cfg.get("width", 800))
        self.height: int = int(disp_cfg.get("height", 480))
        self.fullscreen: bool = bool(disp_cfg.get("fullscreen", False))
        self.bg_color: Tuple[int, int, int] = tuple(disp_cfg.get("background_color", [8, 12, 20]))  # type: ignore[assignment]
        self.glow_enabled: bool = bool(disp_cfg.get("eye_glow_enabled", True))
        self.headless_fallback: bool = bool(config.get("system", {}).get("headless_fallback", True))

        self.emotion_manager = emotion_manager
        self.animation_manager = animation_manager
        self.eye_renderer = EyeRenderer(self.width, self.height, self.glow_enabled)
        self.mouth_renderer = MouthRenderer(self.width, self.height)

        self._pygame: Any = None
        self._screen: Any = None
        self._headless: bool = True
        self._last_frame_state: Optional[Tuple[BlendedEmotion, FaceAnimationState]] = None

    @property
    def is_headless(self) -> bool:
        return self._headless

    @property
    def last_frame_state(self) -> Optional[Tuple[BlendedEmotion, FaceAnimationState]]:
        return self._last_frame_state

    def initialize(self) -> bool:
        """Initialize pygame display if available; otherwise run in headless mode."""
        try:
            import pygame  # type: ignore

            pygame.init()
            flags = pygame.FULLSCREEN if self.fullscreen else 0
            self._screen = pygame.display.set_mode((self.width, self.height), flags)
            pygame.display.set_caption("AURA Digital Face")
            pygame.mouse.set_visible(not self.fullscreen)
            self._pygame = pygame
            self._headless = False
            logger.info("DisplayFace initialized with pygame (%dx%d, fullscreen=%s)", self.width, self.height, self.fullscreen)
            return True
        except Exception as exc:
            if not self.headless_fallback:
                raise
            self._headless = True
            logger.warning("DisplayFace running in headless mode (%s)", exc)
            return False

    def poll_quit(self) -> bool:
        """Return True if the user closed the display window or pressed ESC."""
        if self._headless or self._pygame is None:
            return False
        for event in self._pygame.event.get():
            if event.type == self._pygame.QUIT:
                return True
            if event.type == self._pygame.KEYDOWN and event.key == self._pygame.K_ESCAPE:
                return True
        return False

    def update_and_render(self, dt: float) -> Tuple[BlendedEmotion, FaceAnimationState]:
        """Advance animations and render one frame."""
        emotion = self.emotion_manager.get_blended()
        anim = self.animation_manager.update(dt, emotion)
        self._last_frame_state = (emotion, anim)

        if not self._headless and self._screen is not None and self._pygame is not None:
            self._screen.fill(self.bg_color)
            self.eye_renderer.render_pygame(self._screen, self._pygame, emotion, anim, self.bg_color)
            self.mouth_renderer.render_pygame(self._screen, self._pygame, emotion, anim, self.bg_color)
            self._pygame.display.flip()

        return emotion, anim

    def shutdown(self) -> None:
        if not self._headless and self._pygame is not None:
            try:
                self._pygame.quit()
            except Exception:
                pass
            self._headless = True
