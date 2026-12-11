"""Connection handling and command API for a Canyon ECLIPS system."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
from collections.abc import Callable

from bleak import BleakClient
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from .const import NUS_RX_UUID, NUS_TX_UUID, Command
from .models import EclipsState
from .pairing import passkey_agent

_LOGGER = logging.getLogger(__name__)

_EVENT_RE = re.compile(r"Event received:\s*(\d+)\s*")
REPLY_TIMEOUT = 5.0
# The reply can span several notifications on a small MTU. It is complete once a
# chunk ends in a newline and nothing follows for this long.
REPLY_IDLE = 0.2


class EclipsError(Exception):
    """Base error."""


class EclipsConnectionError(EclipsError):
    """Could not connect to or talk to the bike."""


class EclipsPairingError(EclipsConnectionError):
    """The link is not bonded and pairing failed or was not possible."""


class EclipsTimeoutError(EclipsError):
    """The bike did not answer in time."""


class EclipsDevice:
    """A Canyon ECLIPS system.

    ``passkey`` is the last six digits of the ECLIPS serial number. It is only needed
    while this host is not yet bonded with the bike.
    """

    def __init__(self, ble_device: BLEDevice, passkey: int | str | None = None) -> None:
        self._ble_device = ble_device
        self._passkey = int(passkey) if passkey is not None else None
        self._client: BleakClient | None = None
        self._connect_lock = asyncio.Lock()
        self._command_lock = asyncio.Lock()
        self._buffer = ""
        self._reply: asyncio.Future[str] | None = None
        self._reply_timer: asyncio.TimerHandle | None = None
        self._event_callbacks: list[Callable[[int], None]] = []
        self._disconnect_callbacks: list[Callable[[], None]] = []
        self.state: EclipsState | None = None

    @property
    def address(self) -> str:
        return self._ble_device.address

    @property
    def is_connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    def set_ble_device(self, ble_device: BLEDevice) -> None:
        """Update the BLE device, e.g. after a new advertisement was seen."""
        self._ble_device = ble_device

    def register_event_callback(self, callback: Callable[[int], None]) -> Callable[[], None]:
        """Call ``callback(event_number)`` for every event the bike pushes."""
        self._event_callbacks.append(callback)
        return lambda: self._event_callbacks.remove(callback)

    def register_disconnect_callback(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Call ``callback()`` when the connection drops."""
        self._disconnect_callbacks.append(callback)
        return lambda: self._disconnect_callbacks.remove(callback)

    async def pair(self) -> None:
        """Connect and bond with the bike using the passkey. Safe to call when bonded."""
        if self._passkey is None:
            raise EclipsPairingError("A passkey is required for pairing")
        await self.disconnect()
        await self._ensure_connected(pair=True)

    async def connect(self) -> None:
        """Connect and subscribe to replies. Pairs first if needed and a passkey is set."""
        await self._ensure_connected()

    async def disconnect(self) -> None:
        async with self._connect_lock:
            client, self._client = self._client, None
            if client is not None:
                with contextlib.suppress(BleakError, EOFError, TimeoutError):
                    await client.disconnect()

    async def update(self) -> EclipsState:
        """Request and return the current state."""
        async with self._command_lock:
            await self._ensure_connected()
            loop = asyncio.get_running_loop()
            self._buffer = ""
            self._reply = loop.create_future()
            try:
                await self._write(Command.GET_DEVICE_INFO)
                async with asyncio.timeout(REPLY_TIMEOUT):
                    text = await self._reply
            except TimeoutError as err:
                raise EclipsTimeoutError("No reply to device info request") from err
            finally:
                self._reply = None
            self.state = EclipsState.from_text(text)
            return self.state

    async def set_front_light(self, on: bool) -> None:
        await self.send_command(Command.FRONT_LIGHT_ON if on else Command.FRONT_LIGHT_OFF)

    async def set_rear_light(self, on: bool) -> None:
        await self.send_command(Command.REAR_LIGHT_ON if on else Command.REAR_LIGHT_OFF)

    async def set_lights(self, on: bool) -> None:
        """Switch front and rear light, in the order the Canyon app uses."""
        await self.set_front_light(on)
        await self.set_rear_light(on)

    async def send_command(self, command: int) -> None:
        """Send a raw single-byte command."""
        async with self._command_lock:
            await self._ensure_connected()
            await self._write(command)

    async def _write(self, command: int) -> None:
        assert self._client is not None
        try:
            await self._client.write_gatt_char(NUS_RX_UUID, bytes([command]), response=True)
        except (BleakError, EOFError, TimeoutError) as err:
            raise EclipsConnectionError(f"Failed to send command {command:#04x}: {err}") from err

    async def _ensure_connected(self, pair: bool = False) -> None:
        async with self._connect_lock:
            if self.is_connected:
                return
            # Subscribing on an unbonded link fails and can leave BlueZ in a state where
            # the next attempt fails too, so pair up front when we know there is no bond.
            if not pair and self._passkey is not None and self._known_unpaired():
                _LOGGER.debug("%s: not bonded, pairing", self.address)
                pair = True
            try:
                await self._connect(pair)
            except EclipsPairingError:
                if not pair:
                    raise
                # The bike tends to drop the link right after a new bond is created.
                # If bonding worked, a fresh connection is usable straight away.
                _LOGGER.debug("%s: link lost after pairing, reconnecting", self.address)
                await asyncio.sleep(1)
                await self._connect(pair=False)

    def _known_unpaired(self) -> bool:
        """Return True if the backend reports the device as not paired (BlueZ only)."""
        details = self._ble_device.details
        if not isinstance(details, dict):
            return False
        props = details.get("props")
        return isinstance(props, dict) and props.get("Paired") is False

    async def _connect(self, pair: bool) -> None:
        try:
            client = await establish_connection(
                BleakClientWithServiceCache,
                self._ble_device,
                self._ble_device.name or self._ble_device.address,
                disconnected_callback=self._on_disconnect,
                ble_device_callback=lambda: self._ble_device,
            )
        except (BleakError, EOFError, TimeoutError) as err:
            raise EclipsConnectionError(f"Failed to connect: {err}") from err

        try:
            if pair:
                assert self._passkey is not None
                async with passkey_agent(self._passkey):
                    await client.pair()
            # Enabling notifications needs an encrypted link, so this fails if not bonded.
            await client.start_notify(NUS_TX_UUID, self._on_notify)
        except Exception as err:
            with contextlib.suppress(BleakError, EOFError, TimeoutError):
                await client.disconnect()
            if isinstance(err, (BleakError, EOFError, TimeoutError, NotImplementedError)):
                raise EclipsPairingError(
                    f"Could not {'pair' if pair else 'subscribe'}; "
                    f"is the bike bonded and the passkey correct? ({err!r})"
                ) from err
            raise
        self._client = client

    def _on_disconnect(self, _client: BleakClient) -> None:
        _LOGGER.debug("%s: disconnected", self.address)
        self._client = None
        if self._reply_timer is not None:
            self._reply_timer.cancel()
            self._reply_timer = None
        if self._reply is not None and not self._reply.done():
            self._reply.set_exception(EclipsConnectionError("Disconnected while waiting for reply"))
        for callback in list(self._disconnect_callbacks):
            callback()

    def _on_notify(self, _sender: object, data: bytearray) -> None:
        text = bytes(data).decode("utf-8", errors="replace")
        if match := _EVENT_RE.fullmatch(text):
            event = int(match.group(1))
            _LOGGER.debug("%s: event %s", self.address, event)
            for callback in list(self._event_callbacks):
                callback(event)
            return
        if self._reply is None:
            return
        self._buffer += text
        if self._reply_timer is not None:
            self._reply_timer.cancel()
            self._reply_timer = None
        if self._buffer.endswith("\n"):
            self._reply_timer = asyncio.get_running_loop().call_later(
                REPLY_IDLE, self._finish_reply
            )

    def _finish_reply(self) -> None:
        self._reply_timer = None
        if self._reply is not None and not self._reply.done():
            self._reply.set_result(self._buffer)
