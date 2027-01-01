"""Decoder for the Zodiac Blue Connect 3 (2026, "BC3") passive BLE advert.

The sensor repeats its latest measurement in BLE *manufacturer-specific data*:
plaintext, big-endian, no connection or pairing needed. See ``docs/PROTOCOL.md``.

There is no fixed company id. The bytes on air are 0x03 followed by a unix
timestamp, so the "company id" that Bluetooth stacks report is 0x03 plus the top
byte of the measurement time. It was 0x6A03 until 2026-11-20, is 0x6B03 until
2027-06-02 and changes again every 194 days. Hence :func:`readings_payloads`
accepts any id with the low byte 0x03.

Byte map (offsets into the 18-byte payload, i.e. after the 2-byte company id;
``u16`` = 16-bit big-endian):

    off    field                    decode
    0-2    measurement time         low 3 bytes of the unix time (top byte: id)
    3-4    water temperature (C)    u16 / 100
    5-6    pH                       u16 / 10
    7-8    ORP / redox (mV)         u16
    9-10   conductivity (uS/cm)     u16, 0xFFFF = no conductivity cell
    11-12  salinity (g/L)           u16 / 100, computed by the device from 9-10
    13     battery (%)              u8
    14-15  battery (V)              u16 / 1000
    16-17  status flags             not decoded here

A unit without a conductivity cell (the Silver) still sends a number in bytes
11-12. It is computed from the 0xFFFF and means nothing, so salinity is reported
as absent together with conductivity.

Protocol credit: the Home Assistant community (mattsday, 2026),
https://community.home-assistant.io/t/zodiac-2026-version-blue-connect-pool-water-quality-monitor/1015005
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

PAYLOAD_LENGTH = 18

# Sent in bytes 9-10 by units with no conductivity cell (Blue Connect 3 Silver).
CONDUCTIVITY_ABSENT = 0xFFFF

# 2020-01-01. An earlier measurement time means the clock of the device was never
# set (it then counts from 1970).
CLOCK_SET_AFTER = 1577836800

# Complete Local Name looks like "BC3-AB12345678"; the 10-char tail is the serial.
_SERIAL_RE = re.compile(r"BC3-([A-Z0-9]{10})")


@dataclass(frozen=True, slots=True)
class BlueConnectReading:
    """One decoded measurement."""

    measured_at: datetime | None  # None: the device clock is not set
    temperature_c: float
    ph: float
    orp_mv: int
    conductivity_us_cm: int | None
    salinity_g_l: float | None
    battery_percent: int | None
    battery_v: float


def _u16(data: bytes, offset: int) -> int:
    """Read a 16-bit big-endian unsigned integer at ``offset``."""
    return (data[offset] << 8) | data[offset + 1]


def readings_payloads(manufacturer_data: Mapping[int, bytes]) -> dict[int, bytes]:
    """Return the readings payloads, keyed by measurement time (unix seconds)."""
    return {
        (company_id >> 8) << 24 | int.from_bytes(raw[:3], "big"): bytes(raw)
        for company_id, raw in manufacturer_data.items()
        if company_id & 0xFF == 0x03 and len(raw) == PAYLOAD_LENGTH
    }


def decode(timestamp: int, payload: bytes) -> BlueConnectReading:
    """Decode one item of :func:`readings_payloads`."""
    conductivity = _u16(payload, 9)
    absent = conductivity == CONDUCTIVITY_ABSENT
    battery = payload[13]
    return BlueConnectReading(
        measured_at=(
            datetime.fromtimestamp(timestamp, UTC)
            if timestamp >= CLOCK_SET_AFTER
            else None
        ),
        temperature_c=_u16(payload, 3) / 100.0,
        ph=_u16(payload, 5) / 10.0,
        orp_mv=_u16(payload, 7),
        conductivity_us_cm=None if absent else conductivity,
        salinity_g_l=None if absent else _u16(payload, 11) / 100.0,
        battery_percent=battery if battery <= 100 else None,
        battery_v=_u16(payload, 14) / 1000.0,
    )


def serial_from_name(name: str | None) -> str | None:
    """Extract the 10-char serial from the advertised name (e.g. BC3-AB12345678)."""
    if not name:
        return None
    match = _SERIAL_RE.search(name)
    return match.group(1) if match else None
