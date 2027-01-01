# Blue Connect 3 (2026) Bluetooth protocol

The first decoding is by **mattsday** on the
[Home Assistant community forum](https://community.home-assistant.io/t/zodiac-2026-version-blue-connect-pool-water-quality-monitor/1015005).
It was checked against a real Gold in a salt water pool and its app, and against the
payloads that owners of other units have posted.

The sensor broadcasts its readings. Nothing has to connect to it. It measures about
once an hour and repeats the latest measurement in between, so a receiver normally
gets a reading soon after it starts listening. We have received the same measurement
up to 58 minutes after it was taken.

## The company id is part of a timestamp

The manufacturer data on air is 20 bytes: `0x03`, then a 4-byte big-endian unix
timestamp of the measurement, then the values.

Bluetooth software takes the first two bytes as a little-endian company id. So the
"company id" is `0x03` plus the top byte of the timestamp, and it changes every 2^24
seconds (about 194 days):

| Company id | Decimal | From (UTC) | Until (UTC) |
|---|---|---|---|
| `0x6A03` | 27139 | 2026-05-10 03:48:16 | 2026-11-20 08:08:32 |
| `0x6B03` | 27395 | 2026-11-20 08:08:32 | 2027-06-02 12:28:48 |
| `0x6C03` | 27651 | 2027-06-02 12:28:48 | 2027-12-13 16:49:04 |
| `0x6D03` | 27907 | 2027-12-13 16:49:04 | 2028-06-24 21:09:20 |

One unit was seen with `0x0003`. Its timestamp is 3 January 1970, so most likely its
clock had not been set yet and was counting from zero.

What follows from this:

- Do not match on a fixed company id. Use the name, or the low byte `0x03` together
  with the length. `0x0003` is also a real company id of another manufacturer.
- Home Assistant merges the manufacturer data of a device per company id. After a
  change, the last payload under the old id stays next to the live one. Use the one
  with the newest timestamp.

## Name and address

The device name is `BC3-` followed by a 10-character serial number, for example
`BC3-AB12345678`. The raw advertisements with the readings that we have seen do not
contain the name. It is probably sent in the scan response, which a receiver only
asks for when it scans actively.

The address is a random static one. In our captures (30 adverts in 25 hours from one
unit) it did not change. It may change after a power cycle, but nobody has reported
that. The serial number is the safe identity.

## Byte layout

Offsets are into the 18 bytes after the company id, as Home Assistant shows them. All
numbers are big-endian.

| Offset | Field | Decode | Confidence |
|---:|---|---|---|
| 0-2 | Measurement time, lower 3 bytes | top byte: see above | high |
| 3-4 | Water temperature, °C | ÷ 100 | high, matches the app |
| 5-6 | pH | ÷ 10 | high, matches the app |
| 7-8 | ORP (redox), mV | | high, matches the app |
| 9-10 | Conductivity, µS/cm | `0xFFFF` = no cell | high |
| 11-12 | Salinity, g/L | ÷ 100 | high, matches the app |
| 13 | Battery, % | | good, see below |
| 14-15 | Battery, V | ÷ 1000 | good |
| 16-17 | Status flags | not decoded | |

Notes:

- **Check against the app.** In the pool the broadcast said 26.77 °C, pH 8.3, 648 mV
  and 4.59 g/L. The app showed 26.8, 8.3, 648 and 4.6.
- **Salinity** is computed by the device from conductivity and temperature. The
  standard seawater formula (PSS-78) gives nearly the same numbers.
- **Conductivity** is not corrected to 25 °C. In storage solution a Gold reports
  57041 µS/cm and 36.34 g/L, and the app shows 36.3. So a high value is not
  necessarily an error.
- **Battery percent** moves together with the voltage: 100 at 4.05 V and more, 59 at
  3.675 V. It has not been compared with the app side by side.
- **Below 0 °C** the encoding is unknown.

### Example

Company id `0x6A03`, payload `50 09 CC 0A 37 00 53 02 84 20 0F 01 BD 64 10 29 80 14`:

| Bytes | Value |
|---|---|
| `6A` + `50 09 CC` | 2026-07-09 20:51:24 UTC |
| `0A 37` | 26.15 °C |
| `00 53` | pH 8.3 |
| `02 84` | 644 mV |
| `20 0F` | 8207 µS/cm |
| `01 BD` | 4.45 g/L |
| `64` | 100 % |
| `10 29` | 4.137 V |

## Units without a conductivity cell (Silver)

The Silver uses the same layout and sends `0xFFFF` as conductivity. Its salinity
bytes still hold a number, which the device computes from the `0xFFFF`. It means
nothing, so the decoder drops it too.

| Source | Id | Payload | °C | pH | mV | 9-10 | 11-12 | Battery |
|---|---|---|---|---|---|---|---|---|
| Issue #1 | `6A03` | `6e23e50a1f004d0302ffff115d640fd08114` | 25.91 | 7.7 | 770 | `FFFF` | 44.45 | 100 %, 4.048 V |
| Issue #2 | `6B03` | `01babf0f4d00460164ffff0d1564104d8014` | 39.17 | 7.0 | 356 | `FFFF` | 33.49 | 100 %, 4.173 V |
| Issue #3 | `6B03` | `2260760d830052028fffff0e623b0e5b800c` | 34.59 | 8.2 | 655 | `FFFF` | 36.82 | 59 %, 3.675 V |
| Forum | `0003` | `02e9500975004d02e9ffff11c26410408114` | 24.21 | 7.7 | 745 | `FFFF` | 45.46 | 100 %, 4.160 V |

The broadcast does not say which model it is. A Gold with a failed cell would
probably look the same, so the decoder does not guess the model.

## Open questions

- Issue #2 has one payload with a conductivity of exactly 50000 µS/cm and 42.65 g/L,
  from a unit described as a Silver (`0da25405c8004a0350c35010a964103e8114`). It is
  shown as it is until we know what the app shows for it.
- The meaning of the status flags.
- Battery percent next to the number in the app.
