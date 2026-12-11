"""Unofficial Bluetooth LE client for the Canyon ECLIPS light and power system."""

from .const import LOCAL_NAME, MANUFACTURER_ID, Command, Event
from .device import (
    EclipsConnectionError,
    EclipsDevice,
    EclipsError,
    EclipsPairingError,
    EclipsTimeoutError,
)
from .models import EclipsState

__all__ = [
    "LOCAL_NAME",
    "MANUFACTURER_ID",
    "Command",
    "EclipsConnectionError",
    "EclipsDevice",
    "EclipsError",
    "EclipsPairingError",
    "EclipsState",
    "EclipsTimeoutError",
    "Event",
]
