"""Unit and integration tests for AURA Upper-Body Interaction, Digital Face, and Emotion System."""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aura_main import AuraSystem, load_config
from camera_tracker import DetectedFace, select_most_relevant_face
from emotion_manager import EMOTION_PROFILES, EmotionManager, EmotionState
from event_bus import EventType


REQUIRED_EMOTIONS = [
    "NORMAL", "HAPPY", "SAD", "CRYING", "ANGRY", "AGGRESSIVE",
    "LOVE", "POSSESSIVE", "SURPRISED", "CONFUSED", "THINKING",
    "LISTENING", "SPEAKING", "SLEEPY", "CURIOUS", "RECOGNITION",
    "ALERT", "ERROR",
]


def test_all_18_emotions_defined_and_blend():
    for name in REQUIRED_EMOTIONS:
        state = EmotionState(name)
        assert state in EMOTION_PROFILES

    em = EmotionManager(EmotionState.NORMAL, transition_sec=0.2)
    em.set_emotion(EmotionState.HAPPY)
    mid = em.get_blended()
    assert mid.state == EmotionState.HAPPY
    time.sleep(0.22)
    end = em.get_blended()
    assert end.eye_color == EMOTION_PROFILES[EmotionState.HAPPY].eye_color


def test_config_loads_and_ignores_non_upper_body_joints():
    cfg = load_config(ROOT / "config.yaml")
    cfg["joints"]["left_knee"] = {
        "enabled": True,
        "channel": 15,
        "min_angle": 0,
        "center_angle": 90,
        "max_angle": 180,
    }
    aura = AuraSystem(cfg, headless=True)
    assert aura.joints.get_config("left_knee") is None
    assert aura.joints.is_enabled("neck_pan") is True
    assert aura.joints.is_enabled("neck_tilt") is False
    assert aura.joints.set_target("neck_tilt", 100.0) is False


def test_joint_clamping_and_smooth_interpolation():
    cfg = load_config(ROOT / "config.yaml")
    aura = AuraSystem(cfg, headless=True)
    aura.start(start_camera=False, init_display=False)

    # Target beyond max_angle (120) must clamp to 120
    assert aura.joints.set_target("neck_pan", 175.0) is True
    start_angle = aura.joints.get_angle("neck_pan")
    assert start_angle == 90.0

    # Single small step should move smoothly, not jump straight to 120
    aura.joints.update(0.05)
    after_one_step = aura.joints.get_angle("neck_pan")
    assert 90.0 < after_one_step < 120.0

    # After enough steps, reaches clamped max_angle 120.0
    for _ in range(120):
        aura.joints.update(0.05)
    assert abs(aura.joints.get_angle("neck_pan") - 120.0) < 0.1


def test_face_continues_when_pca9685_disconnected():
    cfg = load_config(ROOT / "config.yaml")
    aura = AuraSystem(cfg, headless=True)
    aura.start(start_camera=False, init_display=False)
    # On Windows / without smbus2, PCA9685 is not connected
    assert aura.pca9685.is_connected is False

    aura.event_bus.publish(EventType.ATTENDANCE_RECOGNIZED, {"wave": True})
    aura.step(0.016)
    assert aura.display.last_frame_state is not None
    emotion, _ = aura.display.last_frame_state
    assert emotion.state == EmotionState.RECOGNITION


def test_most_relevant_face_selection_and_tracking():
    faces = [
        DetectedFace(x=50, y=50, w=60, h=60),       # Small far face
        DetectedFace(x=520, y=240, w=220, h=220),   # Large centered face
    ]
    best = select_most_relevant_face(faces, 1280, 720)
    assert best == faces[1]


def test_eyes_move_first_then_neck_follows():
    cfg = load_config(ROOT / "config.yaml")
    aura = AuraSystem(cfg, headless=True)
    aura.start(start_camera=False, init_display=False)

    t0 = 100.0
    aura.head.track_target(-0.8, 0.0, now=t0)
    aura.step(0.05)
    # Eyes have started moving left, neck still at 90 due to follow delay
    assert aura.animation.gaze[0] < -0.1
    assert aura.joints.get_angle("neck_pan") == 90.0

    # After follow delay, neck begins turning toward target
    aura.head.track_target(-0.8, 0.0, now=t0 + 0.5)
    for _ in range(20):
        aura.step(0.05)
    assert aura.joints.get_angle("neck_pan") > 90.0

    # Person leaves -> returns toward center
    aura.head.on_person_lost()
    for _ in range(80):
        aura.step(0.05)
    assert abs(aura.joints.get_angle("neck_pan") - 90.0) < 0.6


def test_event_mappings_and_emergency_stop():
    cfg = load_config(ROOT / "config.yaml")
    aura = AuraSystem(cfg, headless=True)
    aura.start(start_camera=False, init_display=False)

    aura.event_bus.publish(EventType.SPEECH_DETECTED, {"norm_x": 0.0})
    aura.step(0.016)
    assert aura.emotions.current_state == EmotionState.LISTENING

    aura.event_bus.publish(EventType.ASSISTANT_THINKING)
    aura.step(0.016)
    assert aura.emotions.current_state == EmotionState.THINKING

    aura.event_bus.publish(EventType.ASSISTANT_SPEAKING, {"longer_response": True})
    aura.step(0.016)
    assert aura.emotions.current_state == EmotionState.SPEAKING
    assert aura.gestures.is_busy is True

    aura.event_bus.publish(EventType.GOODBYE)
    aura.step(0.016)
    assert aura.emotions.current_state == EmotionState.HAPPY

    aura.event_bus.publish(EventType.CRIME_ALERT)
    aura.step(0.016)
    assert aura.emotions.current_state == EmotionState.ALERT
    assert aura.gestures.is_busy is False

    aura.event_bus.publish(EventType.OBSTACLE_DETECTED)
    aura.step(0.016)
    assert aura.safety.can_move() is False
    assert aura.emotions.current_state == EmotionState.ALERT

    aura.event_bus.publish(EventType.OBSTACLE_CLEARED)
    aura.step(0.016)
    assert aura.safety.can_move() is True

    aura.event_bus.publish_immediate(EventType.EMERGENCY_STOP, {"reason": "test"})
    assert aura.safety.can_move() is False
    assert aura.emotions.current_state == EmotionState.ERROR
    assert aura.gestures.is_busy is False
    # Display still updates safely during emergency stop
    aura.step(0.016)
    assert aura.display.last_frame_state is not None
