"""Data model for the device info reply."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .const import MANUFACTURER_ID

_INT_RE = re.compile(r"-?\d+")


def battery_level_from_advertisement(manufacturer_data: dict[int, bytes]) -> int | None:
    """Return the battery level (%) carried in the BLE advertisement.

    The bike advertises under :data:`MANUFACTURER_ID` with the battery state of
    charge as the first byte of the manufacturer data (the remaining bytes are the
    MAC address as ASCII text). This lets a client read the battery level passively,
    without connecting. Returns ``None`` if the data is absent or empty.
    """
    data = manufacturer_data.get(MANUFACTURER_ID)
    if not data:
        return None
    return data[0]


def _int(value: str | None) -> int | None:
    if value is None:
        return None
    match = _INT_RE.search(value)
    return int(match.group()) if match else None


def _bool(value: str | None) -> bool | None:
    number = _int(value)
    return None if number is None else number != 0


@dataclass(frozen=True)
class EclipsState:
    """Parsed reply to the device info command.

    Any field is ``None`` if the firmware did not report it. ``raw`` keeps every
    ``key: value`` line as sent by the bike.
    """

    battery_level: int | None = None  # SOC, %
    battery_voltage_mv: int | None = None  # VBat
    battery_current_ma: int | None = None  # iBat, positive = charging
    charge_status: tuple[int, int] | None = None  # Chg, charger-state code: 3 = charging, 255 = idle
    usb_connected: bool | None = None  # USB
    front_light: bool | None = None  # FL
    rear_light: bool | None = None  # RL
    speed_kmh: int | None = None  # Speed, from the hub dynamo
    power_state: int | None = None  # Power State, 0 = riding, 2 = stationary on USB
    firmware_version: str | None = None  # FW
    eeprom_version: str | None = None  # EEPROM_Ver
    uid: str | None = None  # UID
    raw: dict[str, str] = field(default_factory=dict, compare=False)

    @property
    def charging(self) -> bool | None:
        """Whether the battery is being charged.

        Based on the battery current (``iBat``): positive means energy is flowing
        into the battery (from USB or the dynamo), negative means it is
        discharging. This is more reliable than the ``Chg`` status code, whose
        first value is a charger-state code (``3`` while charging, ``255`` when
        idle) rather than a boolean. Returns ``None`` if the current is unknown.
        """
        return None if self.battery_current_ma is None else self.battery_current_ma > 0

    @classmethod
    def from_text(cls, text: str) -> EclipsState:
        """Parse the newline separated ``Key: value`` reply."""
        raw: dict[str, str] = {}
        for line in text.splitlines():
            key, sep, value = line.partition(":")
            if sep and key.strip():
                raw[key.strip()] = value.strip()

        charge_status = None
        if chg := raw.get("Chg"):
            numbers = _INT_RE.findall(chg)
            if len(numbers) >= 2:
                charge_status = (int(numbers[0]), int(numbers[1]))

        return cls(
            battery_level=_int(raw.get("SOC")),
            battery_voltage_mv=_int(raw.get("VBat")),
            battery_current_ma=_int(raw.get("iBat")),
            charge_status=charge_status,
            usb_connected=_bool(raw.get("USB")),
            front_light=_bool(raw.get("FL")),
            rear_light=_bool(raw.get("RL")),
            speed_kmh=_int(raw.get("Speed")),
            power_state=_int(raw.get("Power State")),
            firmware_version=raw.get("FW") or None,
            eeprom_version=raw.get("EEPROM_Ver") or None,
            uid=raw.get("UID") or None,
            raw=raw,
        )
