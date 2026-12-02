"""Motion safety enforcement for AURA upper-body joints."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict

logger = logging.getLogger(__name__)


@dataclass
class SafetyStatus:
    emergency_stopped: bool = False
    obstacle_detected: bool = False
    crime_alert_active: bool = False
    hardware_fault: bool = False
    reason: str = ""


class SafetyManager:
    """Enforces angle limits, emergency stops, obstacle halts, and safe alert rules."""

    def __init__(self, config: Dict[str, Any]) -> None:
        motion_cfg = config.get("motion", {})
        self.validated_alert_pose_enabled: bool = bool(motion_cfg.get("validated_alert_pose_enabled", False))
        self.status = SafetyStatus()

    def can_move(self) -> bool:
        """Return True only if physical motion is currently permitted."""
        return not (self.status.emergency_stopped or self.status.obstacle_detected)

    def clamp_angle(self, angle: float, min_angle: float, max_angle: float) -> float:
        """Strictly clamp any target angle within configured mechanical limits."""
        lo = min(min_angle, max_angle)
        hi = max(min_angle, max_angle)
        return max(lo, min(hi, float(angle)))

    def trigger_emergency_stop(self, reason: str = "EMERGENCY_STOP") -> None:
        self.status.emergency_stopped = True
        self.status.reason = reason
        logger.critical("EMERGENCY STOP TRIGGERED: %s", reason)

    def reset_emergency_stop(self) -> None:
        self.status.emergency_stopped = False
        self.status.reason = ""
        logger.warning("Emergency stop cleared.")

    def set_obstacle_detected(self, active: bool, reason: str = "obstacle") -> None:
        self.status.obstacle_detected = active
        if active:
            self.status.reason = reason
            logger.warning("Obstacle detected — physical movement halted (%s).", reason)
        elif not self.status.emergency_stopped:
            self.status.reason = ""

    def set_crime_alert(self, active: bool) -> None:
        self.status.crime_alert_active = active

    def set_hardware_fault(self, active: bool, reason: str = "") -> None:
        self.status.hardware_fault = active
        if active:
            self.status.reason = reason
