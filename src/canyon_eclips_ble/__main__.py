"""Command line client: ``canyon-eclips [--passkey 123456] info | front-on | ... | monitor``."""

from __future__ import annotations

import argparse
import asyncio
import logging

from bleak import BleakScanner

from . import LOCAL_NAME, EclipsDevice

ACTIONS = ("pair", "info", "front-on", "front-off", "rear-on", "rear-off", "on", "off", "monitor")


async def main() -> None:
    parser = argparse.ArgumentParser(prog="canyon-eclips", description=__doc__)
    parser.add_argument("action", nargs="+", choices=ACTIONS)
    parser.add_argument("-a", "--address", help="BLE address (default: first ECLIPS found)")
    parser.add_argument("-p", "--passkey", help="last 6 digits of the ECLIPS serial number")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)

    if args.address:
        ble_device = await BleakScanner.find_device_by_address(args.address, timeout=15)
    else:
        ble_device = await BleakScanner.find_device_by_name(LOCAL_NAME, timeout=15)
    if ble_device is None:
        raise SystemExit("No ECLIPS system found")

    device = EclipsDevice(ble_device, args.passkey)
    device.register_event_callback(lambda event: print(f"event {event}"))
    try:
        for action in args.action:
            match action:
                case "pair":
                    await device.pair()
                    print("paired")
                case "info":
                    state = await device.update()
                    for key, value in state.raw.items():
                        print(f"{key}: {value}")
                case "monitor":
                    while True:
                        state = await device.update()
                        print(
                            f"SOC {state.battery_level}%  {state.battery_voltage_mv} mV  "
                            f"{state.battery_current_ma} mA  speed {state.speed_kmh} km/h  "
                            f"front {state.front_light}  rear {state.rear_light}  "
                            f"charging {state.charging}"
                        )
                        await asyncio.sleep(1)
                case "on" | "off":
                    await device.set_lights(action == "on")
                case _:
                    light, _, onoff = action.partition("-")
                    setter = device.set_front_light if light == "front" else device.set_rear_light
                    await setter(onoff == "on")
    finally:
        await device.disconnect()


def run() -> None:
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    run()
