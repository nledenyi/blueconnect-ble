"""Tests for the Blue Connect advertisement decoder.

These assert the decode against a real payload captured 2026-07-09 from a
2026 Blue Connect Gold (cross-checked with the iAqualink+ app) and the
rejection of the 27-byte opaque beacon. See docs/PROTOCOL.md.
"""

from custom_components.blueconnect_ble.parser import (
    PAYLOAD_LENGTH,
    decode,
    serial_from_name,
)

# Real 18-byte 0x6A03 readings payload (nRF Connect + HA bluetooth), pool water.
REAL_PAYLOAD = bytes.fromhex("5009cc0a3700530284200f01bd6410298014")
# The separate 27-byte opaque beacon the same device also broadcasts.
BEACON_PAYLOAD = bytes.fromhex("e74d3d71cd1adfbd34e77d36f38db4d1fd356ddeb8d74dbdf34d78")


def test_decodes_real_readings_payload() -> None:
    reading = decode(REAL_PAYLOAD)
    assert reading is not None
    assert reading.counter == 20489
    assert reading.temperature_c == 26.15  # app showed 26.8 (7.5 h earlier)
    assert reading.ph == 8.3  # exact vs app
    assert reading.orp_mv == 644  # app showed 648
    assert reading.conductivity_us_cm == 8207  # ~4.6 g/L salt
    assert reading.salinity_g_l == 4.45  # app showed 4.6
    assert reading.battery_v == 4.137


def test_rejects_27_byte_beacon() -> None:
    assert decode(BEACON_PAYLOAD) is None


def test_rejects_short_and_empty() -> None:
    assert decode(b"") is None
    assert decode(bytes(PAYLOAD_LENGTH - 1)) is None


def test_serial_from_name() -> None:
    assert serial_from_name("BC3-AB12345678") == "AB12345678"
    assert serial_from_name(None) is None
    assert serial_from_name("Some Other Device") is None
