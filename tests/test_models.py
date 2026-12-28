from canyon_eclips_ble import EclipsState, battery_level_from_advertisement
from canyon_eclips_ble.const import MANUFACTURER_ID

# Captured from a bike on firmware 0.1.2, plugged in and charging.
REPLY = (
    "UID: cps_02\nChg: 3, 0\niBat: 538 mA\nVBat: 7216 mV\nSOC: 6%\nUSB: 1\nFL: 0\nRL: 1\n"
    "BL: 1\nSpeed: 8 km/h\nFW: 0.1.2\nPower State: 2\nCount: 2736\nTPS_COMM_Fail: 0\n"
    "EEPROM_Ver: 0006\nPaired_Conn: 2\nVAC1: 3789\nVAC2: 0\n"
)


def test_parse_reply():
    state = EclipsState.from_text(REPLY)
    assert state.battery_level == 6
    assert state.battery_voltage_mv == 7216
    assert state.battery_current_ma == 538
    assert state.charge_status == (3, 0)  # 3 = fast charging
    assert state.charging is True
    assert state.measurements_live is True
    assert state.usb_connected is True
    assert state.front_light is False
    assert state.rear_light is True
    assert state.speed_kmh == 8
    assert state.power_state == 2
    assert state.firmware_version == "0.1.2"
    assert state.eeprom_version == "0006"
    assert state.uid == "cps_02"
    assert state.raw["VAC1"] == "3789"


def test_not_charging():
    # Awake, Chg status 0 = Not Charging.
    state = EclipsState.from_text("Chg: 0, 2\niBat: -430 mA\n")
    assert state.charging is False
    assert state.measurements_live is True
    assert state.battery_current_ma == -430


def test_charge_completed_is_not_charging():
    # Status 6 = Charge Completed (battery full): charging is False, not unknown.
    state = EclipsState.from_text("Chg: 6, 0\n")
    assert state.charging is False
    assert state.measurements_live is True


def test_asleep_charger_not_read_is_unknown():
    # Device asleep: Chg reads the 255 "not read" sentinel and iBat/VBat are a
    # frozen snapshot, so charging and the live measurements are unknown, not False.
    state = EclipsState.from_text("Chg: 255, 0\niBat: -7 mA\nVBat: 8361 mV\nUSB: 0\n")
    assert state.charge_status == (255, 0)
    assert state.charging is None
    assert state.measurements_live is False


def test_missing_and_garbage_fields():
    state = EclipsState.from_text("SOC: \nnonsense\nFL: x\n")
    assert state.battery_level is None
    assert state.front_light is None
    assert state.charging is None
    assert state.measurements_live is None
    assert state.firmware_version is None


def test_battery_level_from_advertisement():
    # First byte is the SOC %, the rest is the MAC address as ASCII text.
    mfr = bytes([89]) + b"FA:8F:73:8D:62:64 \x00\x00\x00"
    assert battery_level_from_advertisement({MANUFACTURER_ID: mfr}) == 89
    assert battery_level_from_advertisement({MANUFACTURER_ID: b"\x04"}) == 4
    assert battery_level_from_advertisement({MANUFACTURER_ID: b""}) is None
    assert battery_level_from_advertisement({}) is None
    assert battery_level_from_advertisement({0x1234: b"\x50"}) is None
