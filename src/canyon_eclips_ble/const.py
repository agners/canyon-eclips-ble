"""Protocol constants for the Canyon ECLIPS system."""

from enum import IntEnum

LOCAL_NAME = "Canyon Power Supply"
MANUFACTURER_ID = 0x0EC7

NUS_SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
NUS_RX_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"  # host -> bike, write
NUS_TX_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"  # bike -> host, notify


class Command(IntEnum):
    """Single-byte commands written to the NUS RX characteristic."""

    FRONT_LIGHT_ON = 0x03
    FRONT_LIGHT_OFF = 0x04
    REAR_LIGHT_ON = 0x05
    REAR_LIGHT_OFF = 0x06
    GET_DEVICE_INFO = 0x0E


class Event(IntEnum):
    """Known ``Event received: <n>`` notifications (meanings inferred from observation)."""

    FRONT_LIGHT_ON = 135
    FRONT_LIGHT_OFF = 136
    REAR_LIGHT_ON = 137
    REAR_LIGHT_OFF = 138


LIGHT_EVENTS = frozenset(e.value for e in Event)
