"""Main orchestrator for AURA Upper-Body Interaction, Digital Face, and Emotion System."""

from __future__ import annotations

import argparse
import logging
import signal
import time
from pathlib import Path
from typing import Any, Dict, Optional

from animation_manager import AnimationManager
from camera_tracker import CameraTracker
from display_face import DisplayFace
from emotion_manager import EmotionManager, EmotionState
from event_bus import Event, EventBus, EventType
from gesture_controller import GestureController
from head_controller import HeadController
from joint_controller import JointController
from pca9685_controller import PCA9685Controller
from safety_manager import SafetyManager
from upper_body_actions import UpperBodyActions

logger = logging.getLogger(__name__)


def _parse_scalar(val: str) -> Any:
    v = val.strip()
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        return v[1:-1]
    low = v.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "none", "~"):
        return None
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item) for item in inner.split(",")]
    try:
        if low.startswith("0x"):
            return int(v, 16)
        if "." in v:
            return float(v)
        return int(v)
    except ValueError:
        return v


def _fallback_yaml_load(text: str) -> Dict[str, Any]:
    """Minimal indentation-based YAML loader used if PyYAML is not installed."""
    root: Dict[str, Any] = {}
    stack: list[tuple[int, Dict[str, Any]]] = [(-1, root)]

    for raw_line in text.splitlines():
        # Strip inline comments outside quotes
        in_quote: Optional[str] = None
        cleaned_chars = []
        for ch in raw_line:
            if ch in ('"', "'"):
                if in_quote is None:
                    in_quote = ch
                elif in_quote == ch:
                    in_quote = None
            if ch == "#" and in_quote is None:
                break
            cleaned_chars.append(ch)
        line = "".join(cleaned_chars).rstrip()
        if not line.strip():
            continue

        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if ":" not in stripped:
            continue
        key, rest = stripped.split(":", 1)
        key = key.strip()
        rest = rest.strip()

        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        current = stack[-1][1]

        if rest == "":
            child: Dict[str, Any] = {}
            current[key] = child
            stack.append((indent, child))
        else:
            current[key] = _parse_scalar(rest)
    return root


def load_config(path: str | Path) -> Dict[str, Any]:
    """Load YAML configuration using PyYAML if available, else built-in fallback."""
    cfg_path = Path(path)
    text = cfg_path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text)
        return data if isinstance(data, dict) else {}
    except ImportError:
        return _fallback_yaml_load(text)


class AuraSystem:
    """Top-level AURA system coordinating display, emotions, tracking, and upper-body motion."""

    def __init__(self, config: Dict[str, Any], headless: bool = False) -> None:
        self.config = config
        if headless:
            self.config = dict(config)
            self.config.setdefault("system", {})["headless_fallback"] = True

        self.tick_rate_hz: float = float(config.get("system", {}).get("tick_rate_hz", 60))
        self.auto_sleep_timeout_sec: float = float(config.get("display", {}).get("auto_sleep_timeout_sec", 45.0))

        self.event_bus = EventBus()
        self.emotions = EmotionManager(EmotionState.NORMAL)
        self.animation = AnimationManager()
        self.display = DisplayFace(self.config, self.emotions, self.animation)

        self.safety = SafetyManager(self.config)
        self.pca9685 = PCA9685Controller(self.config, event_bus=self.event_bus)
        self.joints = JointController(self.config, self.pca9685, self.safety)
        self.head = HeadController(self.config, self.joints, self.animation)
        self.gestures = GestureController(self.joints)
        self.actions = UpperBodyActions(
            self.emotions,
            self.animation,
            self.head,
            self.gestures,
            self.joints,
            self.safety,
        )
        self.camera = CameraTracker(self.config, self.event_bus)

        self._running = False
        self._last_activity_time = time.monotonic()
        self._wire_events()

    def _wire_events(self) -> None:
        self.event_bus.subscribe(EventType.PERSON_DETECTED, self._on_person_detected)
        self.event_bus.subscribe(EventType.PERSON_LOST, self._on_person_lost)
        self.event_bus.subscribe(EventType.SPEECH_DETECTED, self._on_speech_detected)
        self.event_bus.subscribe(EventType.ASSISTANT_THINKING, self._on_assistant_thinking)
        self.event_bus.subscribe(EventType.ASSISTANT_SPEAKING, self._on_assistant_speaking)
        self.event_bus.subscribe(EventType.ASSISTANT_IDLE, self._on_assistant_idle)
        self.event_bus.subscribe(EventType.ATTENDANCE_RECOGNIZED, self._on_attendance_recognized)
        self.event_bus.subscribe(EventType.CRIME_ALERT, self._on_crime_alert)
        self.event_bus.subscribe(EventType.OBSTACLE_DETECTED, self._on_obstacle_detected)
        self.event_bus.subscribe(EventType.OBSTACLE_CLEARED, self._on_obstacle_cleared)
        self.event_bus.subscribe(EventType.GOODBYE, self._on_goodbye)
        self.event_bus.subscribe(EventType.EMERGENCY_STOP, self._on_emergency_stop)
        self.event_bus.subscribe(EventType.EMERGENCY_RESET, self._on_emergency_reset)
        self.event_bus.subscribe(EventType.EMOTION_SET, self._on_emotion_set)
        self.event_bus.subscribe(EventType.ACTION_REQUEST, self._on_action_request)
        self.event_bus.subscribe(EventType.WAKE, self._on_wake)

    def _mark_activity(self) -> None:
        self._last_activity_time = time.monotonic()

    def _on_wake(self, _evt: Event) -> None:
        self._mark_activity()
        if self.emotions.current_state == EmotionState.SLEEPY:
            self.emotions.set_emotion(EmotionState.NORMAL)

    def _on_person_detected(self, evt: Event) -> None:
        self._mark_activity()
        nx = float(evt.payload.get("norm_x", 0.0))
        ny = float(evt.payload.get("norm_y", 0.0))
        newly = bool(evt.payload.get("newly_detected", False))

        if self.emotions.current_state == EmotionState.SLEEPY or newly:
            self.emotions.set_emotion(EmotionState.CURIOUS)

        self.head.track_target(nx, ny)

    def _on_person_lost(self, _evt: Event) -> None:
        self.head.on_person_lost()
        if self.emotions.current_state in (EmotionState.CURIOUS, EmotionState.LISTENING):
            self.emotions.set_emotion(EmotionState.NORMAL)

    def _on_speech_detected(self, evt: Event) -> None:
        self._mark_activity()
        if "norm_x" in evt.payload or "norm_y" in evt.payload:
            self.head.track_target(float(evt.payload.get("norm_x", 0.0)), float(evt.payload.get("norm_y", 0.0)))
        self.actions.listening(occasional_nod=bool(evt.payload.get("nod", False)))

    def _on_assistant_thinking(self, _evt: Event) -> None:
        self._mark_activity()
        self.actions.thinking()

    def _on_assistant_speaking(self, evt: Event) -> None:
        self._mark_activity()
        longer = bool(evt.payload.get("longer_response", False))
        level = float(evt.payload.get("audio_level", 0.65))
        self.actions.speaking(longer_response=longer, audio_level=level)

    def _on_assistant_idle(self, _evt: Event) -> None:
        self.actions.stop_speaking()

    def _on_attendance_recognized(self, evt: Event) -> None:
        self._mark_activity()
        wave = bool(evt.payload.get("wave", True))
        love = bool(evt.payload.get("love", False))
        self.actions.recognition(wave=wave, love_mode=love)

    def _on_crime_alert(self, _evt: Event) -> None:
        self._mark_activity()
        self.actions.crime_alert()

    def _on_obstacle_detected(self, _evt: Event) -> None:
        self.actions.obstacle_detected()

    def _on_obstacle_cleared(self, _evt: Event) -> None:
        self.safety.set_obstacle_detected(False)
        self.emotions.set_emotion(EmotionState.NORMAL)

    def _on_goodbye(self, _evt: Event) -> None:
        self._mark_activity()
        self.actions.goodbye()

    def _on_emergency_stop(self, evt: Event) -> None:
        reason = str(evt.payload.get("reason", "EMERGENCY_STOP"))
        self.actions.emergency_stop(reason=reason)

    def _on_emergency_reset(self, _evt: Event) -> None:
        self.safety.reset_emergency_stop()
        self.emotions.set_emotion(EmotionState.NORMAL, force=True)

    def _on_emotion_set(self, evt: Event) -> None:
        self._mark_activity()
        state = evt.payload.get("emotion")
        if state:
            self.emotions.set_emotion(state, force=bool(evt.payload.get("force", False)))

    def _on_action_request(self, evt: Event) -> None:
        self._mark_activity()
        action = str(evt.payload.get("action", "")).lower()
        if action == "greeting":
            self.actions.greeting()
        elif action == "wave":
            self.actions.waving(side=str(evt.payload.get("side", "right")))
        elif action == "sad":
            self.actions.sadness(crying=bool(evt.payload.get("crying", False)))
        elif action == "anger":
            self.actions.anger(aggressive=bool(evt.payload.get("aggressive", False)))
        elif action == "goodbye":
            self.actions.goodbye()

    def start(self, start_camera: bool = True, init_display: bool = True) -> None:
        """Initialize hardware, display, and optional camera tracker."""
        if init_display:
            self.display.initialize()
        self.pca9685.initialize()
        self.joints.move_all_neutral_on_startup()
        if start_camera:
            self.camera.start()
        self._running = True
        logger.info("AURA system started (enabled_joints=%s)", self.joints.enabled_joints())

    def step(self, dt: float) -> None:
        """Execute one non-blocking tick of events, head/gestures, servos, and display."""
        self.event_bus.drain()

        if (
            self.auto_sleep_timeout_sec > 0
            and (time.monotonic() - self._last_activity_time) > self.auto_sleep_timeout_sec
            and self.emotions.current_state == EmotionState.NORMAL
            and not self.safety.status.emergency_stopped
        ):
            self.emotions.set_emotion(EmotionState.SLEEPY)

        if self.safety.can_move():
            self.head.update(dt)
            self.gestures.update(dt)
            self.joints.update(dt)

        self.display.update_and_render(dt)

    def run(self, max_seconds: Optional[float] = None) -> None:
        """Run the main 60 Hz loop until quit, Ctrl+C, or max_seconds."""
        period = 1.0 / max(1.0, self.tick_rate_hz)
        start_t = time.monotonic()
        last_t = start_t

        try:
            while self._running:
                now = time.monotonic()
                dt = now - last_t
                last_t = now

                if self.display.poll_quit():
                    break
                if max_seconds is not None and (now - start_t) >= max_seconds:
                    break

                self.step(dt)
                elapsed = time.monotonic() - now
                sleep_time = period - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        self._running = False
        self.camera.stop()
        self.joints.stop_all(cut_pwm=True)
        self.pca9685.shutdown()
        self.display.shutdown()
        logger.info("AURA system shut down cleanly.")


def _run_demo(aura: AuraSystem) -> None:
    """Demonstrate face emotions, tracking, and upper-body actions safely."""
    demo_events = [
        (0.5, EventType.PERSON_DETECTED, {"norm_x": -0.6, "norm_y": -0.2, "newly_detected": True}),
        (1.5, EventType.ATTENDANCE_RECOGNIZED, {"wave": True}),
        (3.5, EventType.SPEECH_DETECTED, {"norm_x": 0.1, "norm_y": 0.0, "nod": True}),
        (4.8, EventType.ASSISTANT_THINKING, {}),
        (6.2, EventType.ASSISTANT_SPEAKING, {"longer_response": True, "audio_level": 0.8}),
        (8.0, EventType.ASSISTANT_IDLE, {}),
        (8.8, EventType.GOODBYE, {}),
    ]
    start = time.monotonic()
    idx = 0
    period = 1.0 / max(1.0, aura.tick_rate_hz)
    last_t = start
    while aura._running:
        now = time.monotonic()
        rel = now - start
        while idx < len(demo_events) and rel >= demo_events[idx][0]:
            _, etype, payload = demo_events[idx]
            aura.event_bus.publish(etype, payload, source="demo")
            idx += 1
        if aura.display.poll_quit() or rel >= 11.0:
            break
        aura.step(now - last_t)
        last_t = now
        time.sleep(max(0.0, period - (time.monotonic() - now)))


def main() -> None:
    parser = argparse.ArgumentParser(description="AURA Upper-Body Interaction & Digital Face System")
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    parser.add_argument("--headless", action="store_true", help="Run without opening a display window")
    parser.add_argument("--no-camera", action="store_true", help="Disable webcam tracking thread")
    parser.add_argument("--demo", action="store_true", help="Run a short interactive demo sequence")
    args = parser.parse_args()

    cfg = load_config(args.config)
    log_level = getattr(logging, str(cfg.get("system", {}).get("log_level", "INFO")).upper(), logging.INFO)
    logging.basicConfig(level=log_level, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    aura = AuraSystem(cfg, headless=args.headless)

    def _sig_handler(_signum: int, _frame: Any) -> None:
        aura.event_bus.publish_immediate(EventType.EMERGENCY_STOP, {"reason": "SIGINT/SIGTERM"}, source="signal")
        aura._running = False

    signal.signal(signal.SIGINT, _sig_handler)
    aura.start(start_camera=not args.no_camera, init_display=not args.headless)

    if args.demo:
        try:
            _run_demo(aura)
        finally:
            aura.shutdown()
    else:
        aura.run()


if __name__ == "__main__":
    main()
