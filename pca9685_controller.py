"""PCA9685 16-channel PWM servo driver over I2C with graceful simulation fallback."""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, Optional

from event_bus import EventBus, EventType

logger = logging.getLogger(__name__)

# PCA9685 Registers
_MODE1 = 0x00
_MODE2 = 0x01
_PRESCALE = 0xFE
_LED0_ON_L = 0x06
_ALL_LED_ON_L = 0xFA
_ALL_LED_OFF_L = 0xFC
_ALL_LED_OFF_H = 0xFD

_RESTART = 0x80
_SLEEP = 0x10
_ALLCALL = 0x01
_OUTDRV = 0x04


class PCA9685Controller:
    """Controls a PCA9685 16-channel PWM board over I2C, degrading safely if unavailable."""

    def __init__(self, config: Dict[str, Any], event_bus: Optional[EventBus] = None) -> None:
        hw_cfg = config.get("hardware", {}).get("pca9685", {})
        self.enabled: bool = bool(hw_cfg.get("enabled", True))
        self.i2c_bus_num: int = int(hw_cfg.get("i2c_bus", 1))
        addr = hw_cfg.get("i2c_address", 0x40)
        self.address: int = int(addr, 16) if isinstance(addr, str) else int(addr)
        self.frequency_hz: int = int(hw_cfg.get("pwm_frequency_hz", 50))
        self.simulate_if_unavailable: bool = bool(hw_cfg.get("simulate_if_unavailable", True))
        self.default_min_pulse_us: float = float(hw_cfg.get("default_min_pulse_us", 500.0))
        self.default_max_pulse_us: float = float(hw_cfg.get("default_max_pulse_us", 2500.0))

        self._event_bus = event_bus
        self._bus: Any = None
        self._connected: bool = False
        self._simulated: bool = False
        self._last_pulses_us: Dict[int, float] = {}

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def is_simulated(self) -> bool:
        return self._simulated

    @property
    def last_pulses_us(self) -> Dict[int, float]:
        return dict(self._last_pulses_us)

    def initialize(self) -> bool:
        """Open I2C bus and configure PCA9685 PWM frequency. Never crashes the face display."""
        if not self.enabled:
            self._simulated = True
            logger.info("PCA9685 disabled in config; running in simulated mode.")
            return False

        try:
            import smbus2  # type: ignore

            self._bus = smbus2.SMBus(self.i2c_bus_num)
            self._configure_chip()
            self._connected = True
            self._simulated = False
            logger.info("PCA9685 initialized on I2C bus %d at 0x%02X (%d Hz)", self.i2c_bus_num, self.address, self.frequency_hz)
            return True
        except Exception as exc:
            self._connected = False
            self._simulated = self.simulate_if_unavailable
            logger.warning("PCA9685 unavailable (%s); continuing with digital face only (simulated=%s).", exc, self._simulated)
            if self._event_bus is not None:
                self._event_bus.publish(EventType.HARDWARE_FAULT, {"component": "pca9685", "error": str(exc)}, source="pca9685")
            return False

    def _configure_chip(self) -> None:
        if self._bus is None:
            return
        self._bus.write_byte_data(self.address, _MODE2, _OUTDRV)
        self._bus.write_byte_data(self.address, _MODE1, _ALLCALL)
        time.sleep(0.005)
        mode1 = self._bus.read_byte_data(self.address, _MODE1)
        mode1 = mode1 & ~_SLEEP
        self._bus.write_byte_data(self.address, _MODE1, mode1)
        time.sleep(0.005)

        prescale_val = int(round(25_000_000.0 / (4096.0 * self.frequency_hz) - 1.0))
        old_mode = self._bus.read_byte_data(self.address, _MODE1)
        new_mode = (old_mode & 0x7F) | _SLEEP
        self._bus.write_byte_data(self.address, _MODE1, new_mode)
        self._bus.write_byte_data(self.address, _PRESCALE, prescale_val)
        self._bus.write_byte_data(self.address, _MODE1, old_mode)
        time.sleep(0.005)
        self._bus.write_byte_data(self.address, _MODE1, old_mode | _RESTART)

    def set_pulse_us(self, channel: int, pulse_us: float) -> None:
        """Set servo pulse width in microseconds for channel 0..15."""
        if not 0 <= channel <= 15:
            raise ValueError(f"PCA9685 channel must be 0..15, got {channel}")

        self._last_pulses_us[channel] = pulse_us
        if not self._connected or self._bus is None:
            return

        period_us = 1_000_000.0 / self.frequency_hz
        off_ticks = int(round((pulse_us / period_us) * 4096.0))
        off_ticks = max(0, min(4095, off_ticks))
        self._set_pwm_raw(channel, 0, off_ticks)

    def _set_pwm_raw(self, channel: int, on: int, off: int) -> None:
        if self._bus is None:
            return
        base = _LED0_ON_L + 4 * channel
        try:
            self._bus.write_byte_data(self.address, base, on & 0xFF)
            self._bus.write_byte_data(self.address, base + 1, (on >> 8) & 0x0F)
            self._bus.write_byte_data(self.address, base + 2, off & 0xFF)
            self._bus.write_byte_data(self.address, base + 3, (off >> 8) & 0x0F)
        except Exception as exc:
            logger.error("PCA9685 I2C write failed on channel %d: %s", channel, exc)
            self._connected = False
            self._simulated = self.simulate_if_unavailable
            if self._event_bus is not None:
                self._event_bus.publish(EventType.HARDWARE_FAULT, {"component": "pca9685", "error": str(exc)}, source="pca9685")

    def disable_channel(self, channel: int) -> None:
        """Turn off PWM output on a single channel."""
        if not 0 <= channel <= 15:
            return
        self._last_pulses_us.pop(channel, None)
        if not self._connected or self._bus is None:
            return
        base = _LED0_ON_L + 4 * channel
        try:
            self._bus.write_byte_data(self.address, base + 2, 0x00)
            self._bus.write_byte_data(self.address, base + 3, 0x10)  # Full OFF bit
        except Exception as exc:
            logger.error("Failed to disable PCA9685 channel %d: %s", channel, exc)

    def disable_all(self) -> None:
        """Immediately cut PWM output on all 16 channels (Emergency Stop)."""
        self._last_pulses_us.clear()
        if not self._connected or self._bus is None:
            return
        try:
            self._bus.write_byte_data(self.address, _ALL_LED_OFF_L, 0x00)
            self._bus.write_byte_data(self.address, _ALL_LED_OFF_H, 0x10)
        except Exception as exc:
            logger.error("Failed to disable all PCA9685 channels: %s", exc)

    def shutdown(self) -> None:
        self.disable_all()
        if self._bus is not None:
            try:
                self._bus.close()
            except Exception:
                pass
            self._bus = None
        self._connected = False
