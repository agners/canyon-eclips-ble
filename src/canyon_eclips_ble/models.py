"""Data model for the device info reply."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .const import MANUFACTURER_ID

_INT_RE = re.compile(r"-?\d+")

# First value of the ``Chg`` field is the charger IC status code.
CHARGER_NOT_READ = 0xFF  # 255: charger not polled (device asleep) -> readings stale
# Codes that mean current is flowing into the battery.
_CHARGING_STATUSES = frozenset({1, 2, 3, 4, 5})  # trickle, pre, fast, taper, top-off
# (0 = not charging, 6 = charge completed, 255 = not read.)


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
    charge_status: tuple[int, int] | None = None  # Chg, (charger status code, ?)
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
    def measurements_live(self) -> bool | None:
        """Whether the live electrical readings reflect the current state.

        In the firmware's Sleep state the charger/ADC polling loop is paused to
        save power, so ``battery_current_ma``, ``battery_voltage_mv`` and
        ``charge_status`` hold a frozen snapshot and the charger status reads
        ``255`` (:data:`CHARGER_NOT_READ`). Only ``battery_level`` (SOC) stays
        live, since the fuel gauge runs autonomously. Returns ``None`` if the
        ``Chg`` field is absent.
        """
        if self.charge_status is None:
            return None
        return self.charge_status[0] != CHARGER_NOT_READ

    @property
    def charging(self) -> bool | None:
        """Whether the battery is actively charging.

        Derived from the ``Chg`` charger status code (first value): ``0`` not
        charging, ``1`` trickle, ``2`` pre, ``3`` fast, ``4`` taper, ``5``
        top-off, ``6`` charge completed, ``255`` not read. Returns ``None`` when
        the status is unknown -- no ``Chg`` field, or ``255`` because the device
        is asleep and not polling the charger (see :attr:`measurements_live`).
        The battery may still be charging in hardware while asleep; the firmware
        simply cannot report it, so ``None`` (unknown) is the honest answer.
        """
        if self.charge_status is None:
            return None
        status = self.charge_status[0]
        if status == CHARGER_NOT_READ:
            return None
        return status in _CHARGING_STATUSES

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
