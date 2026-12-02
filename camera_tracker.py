"""Logitech 720p webcam face tracking and most-relevant-person selector for AURA."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from event_bus import EventBus, EventType

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DetectedFace:
    x: int
    y: int
    w: int
    h: int


def select_most_relevant_face(
    faces: Sequence[DetectedFace],
    frame_width: int,
    frame_height: int,
) -> Optional[DetectedFace]:
    """
    Pick the most relevant face among multiple detections.
    Scores by normalized area (closeness) penalized by distance from frame center.
    """
    if not faces or frame_width <= 0 or frame_height <= 0:
        return None

    frame_area = float(frame_width * frame_height)
    cx_frame = frame_width * 0.5
    cy_frame = frame_height * 0.5
    max_dist = (cx_frame ** 2 + cy_frame ** 2) ** 0.5

    best_face: Optional[DetectedFace] = None
    best_score = -1.0
    for f in faces:
        area_score = (f.w * f.h) / frame_area
        fcx = f.x + f.w * 0.5
        fcy = f.y + f.h * 0.5
        dist = ((fcx - cx_frame) ** 2 + (fcy - cy_frame) ** 2) ** 0.5
        center_score = 1.0 - (dist / max_dist if max_dist > 0 else 0.0)
        score = area_score * 3.0 + center_score * 0.35
        if score > best_score:
            best_score = score
            best_face = f
    return best_face


class CameraTracker:
    """Background OpenCV webcam tracker that publishes PERSON_DETECTED / PERSON_LOST events."""

    def __init__(self, config: Dict[str, Any], event_bus: EventBus) -> None:
        cam_cfg = config.get("camera", {})
        self.enabled: bool = bool(cam_cfg.get("enabled", True))
        self.device_index: int = int(cam_cfg.get("device_index", 0))
        self.width: int = int(cam_cfg.get("width", 1280))
        self.height: int = int(cam_cfg.get("height", 720))
        self.fps: int = int(cam_cfg.get("fps", 30))
        self.process_every_n: int = max(1, int(cam_cfg.get("process_every_n_frames", 2)))
        self.face_lost_timeout_sec: float = float(cam_cfg.get("face_lost_timeout_sec", 3.0))
        self.min_face_size_px: int = int(cam_cfg.get("min_face_size_px", 48))
        self.smoothing_alpha: float = float(cam_cfg.get("smoothing_alpha", 0.25))
        self.mirror_horizontal: bool = bool(cam_cfg.get("mirror_horizontal", True))

        self.event_bus = event_bus
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._smooth_x: float = 0.0
        self._smooth_y: float = 0.0
        self._has_person: bool = False
        self._last_seen_time: float = 0.0

    def start(self) -> bool:
        if not self.enabled:
            logger.info("CameraTracker disabled in config.")
            return False
        if self._thread is not None and self._thread.is_alive():
            return True
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="AURA-CameraTracker", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def process_detections(
        self,
        faces: Sequence[DetectedFace],
        frame_width: int,
        frame_height: int,
        now: Optional[float] = None,
    ) -> Optional[Tuple[float, float]]:
        """Process a list of face bounding boxes and emit PERSON_DETECTED / PERSON_LOST."""
        t_now = time.monotonic() if now is None else now
        best = select_most_relevant_face(faces, frame_width, frame_height)

        if best is not None:
            fcx = best.x + best.w * 0.5
            fcy = best.y + best.h * 0.5
            nx = (fcx / (frame_width * 0.5)) - 1.0
            ny = (fcy / (frame_height * 0.5)) - 1.0
            if self.mirror_horizontal:
                nx = -nx

            if not self._has_person:
                self._smooth_x = nx
                self._smooth_y = ny
            else:
                a = self.smoothing_alpha
                self._smooth_x = a * nx + (1.0 - a) * self._smooth_x
                self._smooth_y = a * ny + (1.0 - a) * self._smooth_y

            newly_detected = not self._has_person
            self._has_person = True
            self._last_seen_time = t_now
            self.event_bus.publish(
                EventType.PERSON_DETECTED,
                {
                    "norm_x": max(-1.0, min(1.0, self._smooth_x)),
                    "norm_y": max(-1.0, min(1.0, self._smooth_y)),
                    "face_count": len(faces),
                    "newly_detected": newly_detected,
                },
                source="camera_tracker",
            )
            return (self._smooth_x, self._smooth_y)

        if self._has_person and (t_now - self._last_seen_time) >= self.face_lost_timeout_sec:
            self._has_person = False
            self.event_bus.publish(EventType.PERSON_LOST, {}, source="camera_tracker")
        return None

    def _run_loop(self) -> None:
        try:
            import cv2  # type: ignore
        except Exception as exc:
            logger.warning("OpenCV unavailable (%s); CameraTracker inactive.", exc)
            return

        cap = cv2.VideoCapture(self.device_index)
        if not cap.isOpened():
            logger.warning("Could not open webcam index %d; CameraTracker inactive.", self.device_index)
            cap.release()
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)

        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        face_cascade = cv2.CascadeClassifier(cascade_path)
        frame_idx = 0
        logger.info("CameraTracker started on device %d (%dx%d)", self.device_index, self.width, self.height)

        try:
            while not self._stop_event.is_set():
                ok, frame = cap.read()
                if not ok or frame is None:
                    time.sleep(0.05)
                    continue

                frame_idx += 1
                if frame_idx % self.process_every_n != 0:
                    continue

                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                rects = face_cascade.detectMultiScale(
                    gray,
                    scaleFactor=1.15,
                    minNeighbors=5,
                    minSize=(self.min_face_size_px, self.min_face_size_px),
                )
                faces: List[DetectedFace] = [
                    DetectedFace(int(x), int(y), int(w), int(h)) for (x, y, w, h) in rects
                ]
                h, w = frame.shape[:2]
                self.process_detections(faces, w, h)
        finally:
            cap.release()
            logger.info("CameraTracker stopped.")
