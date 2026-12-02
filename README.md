# AURA Upper-Body Interaction, Digital Face, and Emotion System

Interactive upper-body control and expressive digital face system for **AURA**, designed for **Raspberry Pi 5 (8 GB)**, **Waveshare 4.3-inch display**, **Logitech 720p webcam**, and a **PCA9685 16-channel I²C PWM servo driver**.

## Features
- **Expressive Digital Face (`display_face.py`, `eye_renderer.py`, `mouth_renderer.py`)**: Two animated eyes with pupils, specular highlights, eyelids, natural blinking, smooth gaze tracking, talking mouth animation, and smooth transitions across all **18 emotional states**.
- **Fault-Tolerant Hardware Isolation (`pca9685_controller.py`)**: If the PCA9685 or any servo is disconnected, the digital face continues operating normally.
- **Strict Upper-Body Scope (`joint_controller.py`, `config.yaml`)**: Only upper-body joints (`neck_pan`, `neck_tilt`, `left_shoulder`, `left_upper_arm`, `left_elbow`, `left_wrist`, `right_shoulder`, `right_upper_arm`, `right_elbow`, `right_wrist`, `waist_pan`) are supported. Every joint is explicitly enabled/disabled in `config.yaml`.
- **Coordinated Attention (`camera_tracker.py`, `head_controller.py`)**: Selects the most relevant face, shifts eyes first, then smoothly turns the neck within configured safety limits, returning to center when the person leaves.
- **Safe Reusable Actions & Event Bus (`upper_body_actions.py`, `gesture_controller.py`, `event_bus.py`, `safety_manager.py`)**: Supports `PERSON_DETECTED`, `SPEECH_DETECTED`, `ASSISTANT_THINKING`, `ASSISTANT_SPEAKING`, `ATTENDANCE_RECOGNIZED`, `CRIME_ALERT`, `OBSTACLE_DETECTED`, `GOODBYE`, and `EMERGENCY_STOP`.

## Installation (Raspberry Pi 5)
```bash
pip install -r requirements.txt
```
Enable I²C on Raspberry Pi OS (`sudo raspi-config` -> Interface Options -> I2C). Ensure servos are powered from a separate regulated supply (from the 12 V battery) with a shared ground to the Pi/PCA9685.

## Running
```bash
# Normal run
python aura_main.py --config config.yaml

# Headless / no-camera simulation or demo
python aura_main.py --demo --headless --no-camera
```

## Calibration Note
Channel numbers and angle limits in `config.yaml` are examples. Calibrate `min_angle`, `center_angle`, `max_angle`, `neutral_angle`, and `inverted` on the assembled robot before enabling `validated_alert_pose_enabled`.
