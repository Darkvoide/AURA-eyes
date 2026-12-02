"""Thread-safe publish-subscribe event bus for AURA."""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)


class EventType(str, Enum):
    """Canonical events exchanged across AURA subsystems."""

    PERSON_DETECTED = "PERSON_DETECTED"
    PERSON_LOST = "PERSON_LOST"
    SPEECH_DETECTED = "SPEECH_DETECTED"
    ASSISTANT_THINKING = "ASSISTANT_THINKING"
    ASSISTANT_SPEAKING = "ASSISTANT_SPEAKING"
    ASSISTANT_IDLE = "ASSISTANT_IDLE"
    ATTENDANCE_RECOGNIZED = "ATTENDANCE_RECOGNIZED"
    CRIME_ALERT = "CRIME_ALERT"
    OBSTACLE_DETECTED = "OBSTACLE_DETECTED"
    OBSTACLE_CLEARED = "OBSTACLE_CLEARED"
    GOODBYE = "GOODBYE"
    EMERGENCY_STOP = "EMERGENCY_STOP"
    EMERGENCY_RESET = "EMERGENCY_RESET"
    EMOTION_SET = "EMOTION_SET"
    ACTION_REQUEST = "ACTION_REQUEST"
    HARDWARE_FAULT = "HARDWARE_FAULT"
    WAKE = "WAKE"


@dataclass(frozen=True)
class Event:
    """Immutable event payload."""

    type: EventType
    payload: Dict[str, Any] = field(default_factory=dict)
    source: str = "system"
    timestamp: float = field(default_factory=time.monotonic)


EventHandler = Callable[[Event], None]


class EventBus:
    """Decoupled thread-safe event bus with synchronous and queued dispatch."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._subscribers: Dict[Optional[EventType], List[EventHandler]] = defaultdict(list)
        self._queue: queue.Queue[Event] = queue.Queue()

    def subscribe(self, event_type: Optional[EventType], handler: EventHandler) -> None:
        """Subscribe a handler to a specific EventType, or None for all events."""
        with self._lock:
            if handler not in self._subscribers[event_type]:
                self._subscribers[event_type].append(handler)

    def unsubscribe(self, event_type: Optional[EventType], handler: EventHandler) -> None:
        """Remove a previously registered handler."""
        with self._lock:
            handlers = self._subscribers.get(event_type)
            if handlers and handler in handlers:
                handlers.remove(handler)

    def publish(self, event_type: EventType, payload: Optional[Dict[str, Any]] = None, source: str = "system") -> Event:
        """Enqueue an event for main-loop dispatch."""
        evt = Event(type=event_type, payload=dict(payload or {}), source=source)
        self._queue.put(evt)
        return evt

    def publish_immediate(self, event_type: EventType, payload: Optional[Dict[str, Any]] = None, source: str = "system") -> Event:
        """Dispatch an event immediately on the caller thread (used for EMERGENCY_STOP)."""
        evt = Event(type=event_type, payload=dict(payload or {}), source=source)
        self._dispatch(evt)
        return evt

    def drain(self, max_events: int = 64) -> int:
        """Process queued events on the main loop thread."""
        processed = 0
        while processed < max_events:
            try:
                evt = self._queue.get_nowait()
            except queue.Empty:
                break
            self._dispatch(evt)
            processed += 1
        return processed

    def _dispatch(self, evt: Event) -> None:
        with self._lock:
            handlers = list(self._subscribers.get(evt.type, ())) + list(self._subscribers.get(None, ()))
        for handler in handlers:
            try:
                handler(evt)
            except Exception:
                logger.exception("Unhandled error in event handler %r for %s", handler, evt.type.value)
