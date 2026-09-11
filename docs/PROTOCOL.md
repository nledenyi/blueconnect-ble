# Blue Connect Gold (2026) BLE protocol

Protocol groundwork by **mattsday** (HA community, 2026):
<https://community.home-assistant.io/t/zodiac-2026-version-blue-connect-pool-water-quality-monitor/1015005>
Offsets refined and validated against a real 2026 Gold unit (fw 2.3.0) on a
salt-water pool, cross-checked with the iAqualink+ app (2026-07-09).

The device is a passive BLE beacon. No connection, pairing, GATT or cloud is
involved. It broadcasts under manufacturer company identifier **`0x6A03`
(27139)** and emits **two distinct advertisement types**:

1. **The readings advert - an 18-byte, plaintext, big-endian payload.** This
   is the one that carries the measurements and the only one the integration
   decodes. It is sent with the device's latest full measurement (taken
   roughly hourly, more often while the app is in use).
2. **A 27-byte opaque beacon**, broadcast much more frequently. Its payload is
   rolling/high-entropy (likely encrypted cloud telemetry) and carries no
   decodable readings. The decoder rejects it by its length.

The advertised *Complete Local Name* is `BC3-` followed by a 10-character
serial (e.g. `BC3-AB12345678`). The BLE MAC is random-static and **rotates**;
the serial in the name is the only stable identity anchor.

## Byte layout (18-byte readings payload)

All multi-byte fields are **16-bit big-endian**: `value = (high << 8) | low`.
Offsets are into the **manufacturer payload** - the bytes *after* the 2-byte
`03 6A` company ID (i.e. the value of `manufacturer_data[0x6A03]`).

| Offset | Field                 | Decode        | Confidence |
|-------:|-----------------------|---------------|------------|
| 0–1    | Measurement counter   | raw           | high (rolls per measurement) |
| 2      | status / checksum     | -             | unknown |
| 3–4    | Water temperature °C  | ÷ 100         | high (matches app) |
| 5–6    | pH                    | ÷ 10          | high (exact vs app) |
| 7–8    | ORP / redox mV        | raw           | high (within 4 mV of app) |
| 9–10   | Conductivity µS/cm    | raw           | high (consistent with salinity) |
| 11–12  | Salinity g/L          | ÷ 100         | medium (derived from 9–10, see below) |
| 13     | unknown               | -             | unknown |
| 14–15  | Battery V             | ÷ 1000        | medium (unconfirmed scale) |
| 16–17  | tail / status         | -             | unknown |

### Worked example (captured from a real salt pool)

Payload `50 09 CC 0A 37 00 53 02 84 20 0F 01 BD 64 10 29 80 14`:

- Counter `0x5009` = 20489
- Temp `0x0A37` = 2615 ÷ 100 = **26.15 °C**
- pH `0x0053` = 83 ÷ 10 = **8.3** (app: 8.3, exact)
- ORP `0x0284` = **644 mV** (app: 648)
- Conductivity `0x200F` = **8207 µS/cm**
- Salinity `0x01BD` = 445 ÷ 100 = **4.45 g/L** (app: 4.6)
- Battery `0x1029` = 4137 ÷ 1000 = **4.137 V**

The decoder is `custom_components/blueconnect_ble/parser.py` - the single
source of truth for this layout. `tests/test_parser.py` pins this exact
capture as a regression test.

## Units with no conductivity cell (Blue Connect 3 Silver)

The Silver measures temperature, pH and ORP only. It uses the same 18-byte
layout and the same `0x6A03` company id, and sends `0xFFFF` in bytes 9–10:

| Source | Payload | Temp | pH | ORP | 9–10 | 11–12 | Battery |
|---|---|---|---|---|---|---|---|
| Gold (ours) | `5009cc0a3700530284200f01bd6410298014` | 26.15 | 8.3 | 644 | 8207 | 4.45 | 4.137 |
| Silver, Stefan75 (issue #1) | `6e23e50a1f004d0302ffff115d640fd08114` | 25.91 | 7.7 | 770 | `FFFF` | 44.45 | 4.048 |
| Silver, Spaco (forum post #3) | `02e9500975004d02e9ffff11c26410408114` | 24.21 | 7.7 | 745 | `FFFF` | 45.46 | 4.160 |

Bytes 11–12 do **not** get a sentinel of their own on the Silver. Both units
report roughly 44–45 g/L there, which is seawater and not a pool, and the two
values come from different pools. That is what a value computed from the
conductivity reading looks like when the input is `0xFFFF`, so the decoder
returns salinity as absent whenever conductivity is absent rather than
publishing a saturated number.

Note that a Gold whose conductivity cell has failed or fouled would look the
same from outside. The decoder therefore treats `0xFFFF` as "this reading is
not available", and does not use it to name the model variant.

## Open questions

- Exact meaning of byte 2 and bytes 13/16–17 - not needed for decoding.
- Battery scale: ÷ 1000 → V is plausible (Li-ion range) but not confirmed
  against a reference; the battery entity ships disabled by default.
- Salinity on a second, independent pool would raise its confidence to high.
- Silver: confirmed to share the protocol (two units, see above). What bytes
  11–12 actually carry when there is no cell is still unknown; "derived and
  saturated" fits the two samples but has not been proven.
- Spaco reports their Silver advertising under company id `0x0003` rather than
  `0x6A03`. Stefan75's raw advert is `15 FF 03 6A ...`, which is `0x6A03`
  little-endian, and Spaco's payload decodes byte for byte in this layout, so
  it is probably a parsing artefact on their side. Unresolved until someone
  posts the raw advert bytes: if a variant really does use `0x0003`, the
  manifest matcher would never discover it.
