# canyon-eclips-ble

Unofficial Python library for the Bluetooth LE interface of the Canyon ECLIPS bike
light and power system (advertises as `Canyon Power Supply`).

Not affiliated with or endorsed by Canyon Bicycles. Tested on firmware 0.1.2.

## What it does

- read state: battery level, voltage and current, charging, USB plugged in, front and
  rear light, speed (from the hub dynamo), firmware version
- switch the front and rear light on and off
- pair with the bike using its passkey (Linux/BlueZ)

## Pairing

The bike only talks over a bonded link. The passkey is the **last six digits of the
ECLIPS serial number** (on the frame and on the Quick Start Guide). The bike keeps
bonds for up to three devices.

On Linux the library registers a temporary BlueZ agent to enter the passkey, which
needs access to the system D-Bus. On other systems the OS shows its own prompt.

## Usage

```python
import asyncio
from bleak import BleakScanner
from canyon_eclips_ble import LOCAL_NAME, EclipsDevice

async def main():
    ble_device = await BleakScanner.find_device_by_name(LOCAL_NAME)
    bike = EclipsDevice(ble_device, passkey="123456")  # passkey only needed until bonded
    state = await bike.update()
    print(state.battery_level, state.front_light, state.speed_kmh)
    await bike.set_front_light(True)
    await bike.disconnect()

asyncio.run(main())
```

Command line:

```
canyon-eclips --passkey 123456 pair
canyon-eclips info
canyon-eclips on          # both lights
canyon-eclips front-off
canyon-eclips monitor
```

## Protocol

Nordic UART Service, one command byte per write, plain text replies.

| Byte | Command |
|---|---|
| `0x03` / `0x04` | front light on / off |
| `0x05` / `0x06` | rear light on / off |
| `0x0E` | get device info |

The bike also pushes `Event received: <n>` messages; 135/136 are front light on/off and
137/138 rear light on/off. Other command bytes exist but are unknown and are not sent
by this library.
