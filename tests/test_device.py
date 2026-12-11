import asyncio

import pytest
from bleak.backends.device import BLEDevice

from canyon_eclips_ble import EclipsDevice


@pytest.fixture
def device():
    return EclipsDevice(BLEDevice("FA:00:00:00:00:01", "Canyon Power Supply", {}), "000570")


def test_passkey_parsed(device):
    assert device._passkey == 570


def test_chunked_reply_and_events(device):
    async def run():
        events = []
        device.register_event_callback(events.append)
        device._reply = asyncio.get_running_loop().create_future()
        device._on_notify(None, bytearray(b"SOC: 6%\nFL"))
        device._on_notify(None, bytearray(b"Event received: 135"))
        device._on_notify(None, bytearray(b": 1\n"))
        assert await asyncio.wait_for(device._reply, 1) == "SOC: 6%\nFL: 1\n"
        assert events == [135]

    asyncio.run(run())


def test_unsolicited_data_ignored(device):
    device._on_notify(None, bytearray(b"SOC: 6%\n"))
    assert device._buffer == ""
