# Zodiac Blue Connect (BLE) for Home Assistant

Local Home Assistant integration for the **2026 Zodiac Blue Connect 3** pool and
spa sensor, **Gold** and **Silver**. It listens to the Bluetooth broadcasts of the
sensor. It needs no cloud account, no app and no MQTT, and it never connects to
the sensor.

| Entity | Gold | Silver |
|---|---|---|
| Temperature, pH, ORP (redox) | yes | yes |
| Conductivity, salinity | yes | unavailable, the Silver has no conductivity cell |
| Battery (%) | yes | yes |
| Battery voltage | yes, disabled by default | yes, disabled by default |
| Last measurement (time) | yes | yes |

> **Coming from v0.1.0?** That version stopped receiving readings on
> 20 November 2026, and can still show the last values from before that day.
> Do not dose your pool by them. Update, and your sensor comes back by itself.
> You do not need to add it again.

## What you need

A Bluetooth receiver in range of the sensor. Any of these works:

- an ESPHome Bluetooth proxy (ESP32)
- a Shelly Gen2 or newer device with its Bluetooth scanner enabled
- a Bluetooth adapter in the Home Assistant machine

Setup is quicker if at least one receiver scans in active or automatic mode. Home
Assistant recognises the sensor by its name, and a passive receiver can take hours
to hear the name. After setup, passive scanning is enough as long as the sensor
keeps its Bluetooth address.

Home Assistant 2024.11 or newer is required.

<!-- ha-marketplace:exclude-start -->
## Installation

[![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=nledenyi&repository=blueconnect-ble&category=integration)

1. Use the button, or go to *Settings > Marketplace*, select *Add from link* and
   enter `https://github.com/nledenyi/blueconnect-ble`. Home Assistant asks you to
   connect a GitHub account for this.
2. Open the repository page and select *Install*. Restart Home Assistant if it asks
   for it.

Home Assistant 2026.10 and older has no Marketplace. There, install
[HACS](https://hacs.xyz) and use the same button, or add the link in HACS under
*Custom repositories* with the type *Integration*.
<!-- ha-marketplace:exclude-end -->

## Setup

Home Assistant discovers the sensor by itself. Confirm it under *Settings >
Devices & services*. You can also select *Add integration* there and search for
Zodiac Blue Connect.

The readings show up as soon as the sensor is heard. It measures about once an
hour and repeats the latest measurement in between.

## Calibration

You can add a fixed offset to each reading, for example to match a test kit: go to
*Settings > Devices & services > Zodiac Blue Connect (BLE) > Configure*. Each
sensor shows its offset in the `calibration_offset` attribute.

## Good to know

- **Old readings are not shown as current.** The entities become unavailable when
  there was no new measurement for 6 hours, or when Home Assistant no longer hears
  the sensor. *Last measurement* keeps the time of the last one. Values restored
  after a restart follow the same 6 hour limit.
- **If the clock of the sensor is not set,** the readings work but *Last
  measurement* is unknown. The 6 hours then count from when Home Assistant first
  received a reading.
- **Battery percent** fits the battery voltage in all samples so far, but nobody
  has compared it with the app yet.
- A Gold whose conductivity cell fails would probably look like a Silver.

What is known about each byte is in [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

## Troubleshooting

- **The sensor is not found.** Look for a name that starts with `BC3-` in the
  Bluetooth advertisement monitor of Home Assistant. If it is not there, move a
  receiver closer or set it to active scanning.
- **Something else is wrong.** Open an
  [issue](https://github.com/nledenyi/blueconnect-ble/issues/new/choose) and attach
  the diagnostics file (*Settings > Devices & services > Zodiac Blue Connect (BLE)*,
  three dots menu, *Download diagnostics*). The serial number and the Bluetooth
  addresses are removed from it.

## Removal

1. Go to *Settings > Devices & services > Zodiac Blue Connect (BLE)*, open the
   three dots menu of the entry and select *Delete*.
2. Uninstall the repository in the Marketplace (or in HACS) and restart Home
   Assistant.

Nothing is stored on the sensor.

## Other integrations

- [Blue Connect Local](https://github.com/Adrien40/ha-blue-connect-local) is also
  local and supports the same sensors. It can connect to the sensor as well, to
  start a measurement or to calibrate it. Choose it if you want that. Choose this
  one if you want to listen only, or if your only receiver cannot connect, like a
  Shelly.
- [Fluidra-pool](https://github.com/foXaCe/Fluidra-pool) reads the sensor from the
  Fluidra cloud, so it works without Bluetooth in range.
- [BlueConnect](https://github.com/adamantivm/BlueConnect) is for the older Blue
  Connect Go.

## Credits

The first decoding of the protocol is by **mattsday** on the
[Home Assistant community forum](https://community.home-assistant.io/t/zodiac-2026-version-blue-connect-pool-water-quality-monitor/1015005).
Stefan75, JensMKofoed, thogens, FelixClaus83 and Spaco provided the raw data of
their sensors.

This project is not affiliated with Zodiac, Fluidra or iAqualink.

## AI disclosure

The protocol analysis and the code of this integration are written by Claude
models, and reviewed by further Claude agents. A human decides what is released,
and reads and answers the issues. v0.1.0 was checked against a real Blue Connect 3
Gold in a salt water pool. v0.2.0 was tested with recorded and synthetic
broadcasts only, because that sensor is in winter storage. The release notes say
what each version was tested with.

## License

[MIT](LICENSE)
