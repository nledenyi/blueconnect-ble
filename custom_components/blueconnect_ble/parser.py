"""Decoder for the Zodiac Blue Connect Gold (2026 / "BC3") passive BLE advert.

The sensor broadcasts its readings in BLE *manufacturer-specific data* under
company identifier 0x6A03 (27139) as an **18-byte, plaintext, big-endian**
payload. No connection, pairing or GATT is required.

Verified 2026-07-09 against the iAqualink+ app on a real salt pool
(see ``docs/PROTOCOL.md``):

    payload (18 B): 50 09 CC 0A 37 00 53 02 84 20 0F 01 BD 64 10 29 80 14
      -> counter 20489, 26.15 C, pH 8.3, ORP 644 mV, conductivity 8207 uS/cm,
         salinity 4.45 g/L, battery 4.137 V
    app at the time: pH 8.3 (exact), ORP 648 (within 4), salinity 4.6 g/L.

Byte map (offsets into the payload, i.e. the bytes *after* the 2-byte company
id; ``u16`` = 16-bit big-endian):

    off    field                    decode        confidence
    0-1    measurement counter      u16           high  (rolls per measurement)
    2      status / checksum        u8            unknown
    3-4    water temperature (C)    u16 / 100     high  (matches app)
    5-6    pH                       u16 / 10      high  (exact vs app)
    7-8    ORP / redox (mV)         u16           high  (within 4 mV of app)
    9-10   conductivity (uS/cm)     u16           high  (consistent w/ 4.6 g/L)
    11-12  salinity (g/L)           u16 / 100     medium (derived from 9-10)
    13     unknown                  u8            unknown
    14-15  battery (V)              u16 / 1000    medium (mattsday-derived)
    16-17  tail / status            u16           unknown

Models without a conductivity cell (the Blue Connect 3 Silver) send 0xFFFF in
bytes 9-10. Bytes 11-12 then hold a saturated value around 44-45 g/L rather
than a sentinel of their own, which is why salinity is reported as absent
together with conductivity: it is derived from the conductivity reading, so
with no cell there is nothing behind it. Two Silver units in the community
thread show this (issue #1; forum post #3), against the Gold captures above.

This device ALSO emits a separate 27-byte, non-connectable 0x6A03 beacon whose
payload is opaque/rolling (a fast counter + high-entropy body, likely encrypted
cloud telemetry). It carries no readings and is **rejected by the length gate**
below - only an 18-byte payload decodes. See ``docs/PROTOCOL.md``.

Protocol credit: the Home Assistant community (mattsday, 2026),
https://community.home-assistant.io/t/zodiac-2026-version-blue-connect-pool-water-quality-monitor/1015005
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MANUFACTURER_ID = 0x6A03  # 27139
PAYLOAD_LENGTH = 18  # the readings advert; the opaque beacon is 27 bytes

# Sent in bytes 9-10 by units with no conductivity cell (Blue Connect 3 Silver).
CONDUCTIVITY_ABSENT = 0xFFFF

# Complete Local Name looks like "BC3-AB12345678"; the 10-char tail is the serial.
_SERIAL_RE = re.compile(r"BC3-([A-Z0-9]{10})")


@dataclass(frozen=True, slots=True)
class BlueConnectReading:
    """One decoded measurement from a Blue Connect readings advertisement."""

    counter: int
    temperature_c: float
    ph: float
    orp_mv: int
    conductivity_us_cm: int | None
    salinity_g_l: float | None
    battery_v: float


def _u16(data: bytes, offset: int) -> int:
    """Read a 16-bit big-endian unsigned integer at ``offset``."""
    return (data[offset] << 8) | data[offset + 1]


def decode(payload: bytes) -> BlueConnectReading | None:
    """Decode the manufacturer payload (the bytes *after* the company id).

    ``payload`` is the value of ``manufacturer_data[0x6A03]`` as delivered by
    Home Assistant's Bluetooth stack. Returns ``None`` for anything that is not
    the 18-byte readings advert (in particular the 27-byte opaque beacon), so
    callers can decode every 0x6A03 advertisement unconditionally.
    """
    if len(payload) != PAYLOAD_LENGTH:
        return None
    conductivity = _u16(payload, 9)
    absent = conductivity == CONDUCTIVITY_ABSENT
    return BlueConnectReading(
        counter=_u16(payload, 0),
        temperature_c=_u16(payload, 3) / 100.0,
        ph=_u16(payload, 5) / 10.0,
        orp_mv=_u16(payload, 7),
        conductivity_us_cm=None if absent else conductivity,
        salinity_g_l=None if absent else _u16(payload, 11) / 100.0,
        battery_v=_u16(payload, 14) / 1000.0,
    )


def serial_from_name(name: str | None) -> str | None:
    """Extract the 10-char serial from the advertised name (e.g. BC3-AB12345678)."""
    if not name:
        return None
    match = _SERIAL_RE.search(name)
    return match.group(1) if match else None
