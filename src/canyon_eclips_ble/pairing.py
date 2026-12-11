"""Passkey pairing helper.

The bike requires a bonded link and asks the host to *enter* a passkey (the last six
digits of the ECLIPS serial number). On Linux this needs a BlueZ agent that answers
the request; this module registers a temporary one. On other platforms the operating
system shows its own pairing prompt and no agent is needed.
"""

import contextlib
import logging
import sys
from collections.abc import AsyncIterator

_LOGGER = logging.getLogger(__name__)

AGENT_PATH = "/io/github/canyon_eclips_ble/agent"


@contextlib.asynccontextmanager
async def passkey_agent(passkey: int) -> AsyncIterator[None]:
    """Answer BlueZ passkey requests with ``passkey`` while the context is active."""
    if not sys.platform.startswith("linux"):
        yield
        return

    from dbus_fast import BusType
    from dbus_fast.aio import MessageBus
    from dbus_fast.service import ServiceInterface, method

    class Agent(ServiceInterface):
        def __init__(self) -> None:
            super().__init__("org.bluez.Agent1")

        @method()
        def RequestPasskey(self, device: "o") -> "u":  # noqa: F821
            _LOGGER.debug("Passkey requested for %s", device)
            return passkey

        @method()
        def RequestPinCode(self, device: "o") -> "s":  # noqa: F821
            return f"{passkey:06d}"

        @method()
        def RequestConfirmation(self, device: "o", passkey: "u"):  # noqa: F821
            return

        @method()
        def RequestAuthorization(self, device: "o"):  # noqa: F821
            return

        @method()
        def AuthorizeService(self, device: "o", uuid: "s"):  # noqa: F821
            return

        @method()
        def Cancel(self):
            _LOGGER.debug("Pairing cancelled by BlueZ")

        @method()
        def Release(self):
            return

    bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
    try:
        bus.export(AGENT_PATH, Agent())
        introspection = await bus.introspect("org.bluez", "/org/bluez")
        manager = bus.get_proxy_object("org.bluez", "/org/bluez", introspection).get_interface(
            "org.bluez.AgentManager1"
        )
        await manager.call_register_agent(AGENT_PATH, "KeyboardOnly")
        await manager.call_request_default_agent(AGENT_PATH)
        try:
            yield
        finally:
            with contextlib.suppress(Exception):
                await manager.call_unregister_agent(AGENT_PATH)
    finally:
        bus.disconnect()
