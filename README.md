# Zodiac Blue Connect (BLE) for Home Assistant

Local Home Assistant integration for the 2026 Zodiac Blue Connect 3 pool and
spa sensor, both Gold and Silver. It reads the Bluetooth broadcasts of the sensor, so it
works without the cloud or the app and never has to connect to the sensor.

| Entity | Gold | Silver |
|---|---|---|
| Temperature, pH, ORP (redox) | yes | yes |
| Conductivity, salinity | yes | unavailable, the Silver has no conductivity cell |
| Battery (%) | yes | yes |
| Battery voltage | yes, disabled by default | yes, disabled by default |
| Last measurement (time) | yes | yes |

> v0.1.0 stopped receiving readings on 20 November 2026 and may still show the last
> values from before that day, so please do not dose your pool by them. After the
> update your sensor comes back by itself and you do not need to add it again.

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

The readings show up as soon as Home Assistant hears the sensor, which measures about
once an hour and repeats the latest measurement in between.

## Calibration

You can add a fixed offset to each reading, for example to match a test kit: go to
*Settings > Devices & services > Zodiac Blue Connect (BLE) > Configure*. Each
sensor shows its offset in the `calibration_offset` attribute.

## Good to know

The entities become unavailable when there has been no new measurement for 6 hours, or
when Home Assistant no longer hears the sensor. That way an old pH is never shown as
the current one. *Last measurement* keeps the time of the last reading, and the same
6 hour limit applies to values restored after a restart.

If the clock of the sensor is not set, the readings still work but *Last measurement*
is unknown. The 6 hours then count from when Home Assistant first got the reading.

The battery percentage fits the battery voltage in all samples so far, but nobody has
compared it with the app yet. A Gold whose conductivity cell fails would probably look
like a Silver.

What is known about each byte is in [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

## Troubleshooting

If the sensor is not found, look for a name that starts with `BC3-` in the Bluetooth
advertisement monitor of Home Assistant. If it is not there, move a receiver closer or
set it to active scanning.

For anything else, open an
[issue](https://github.com/nledenyi/blueconnect-ble/issues/new/choose) and attach the
diagnostics file. You get it under *Settings > Devices & services > Zodiac Blue Connect
(BLE)*, in the three dots menu, with *Download diagnostics*. Your serial number and
Bluetooth addresses are removed from it.

## Removal

1. Go to *Settings > Devices & services > Zodiac Blue Connect (BLE)*, open the
   three dots menu of the entry and select *Delete*.
2. Uninstall the repository in the Marketplace (or in HACS) and restart Home
   Assistant.

Nothing is stored on the sensor.

## Other integrations

- [Blue Connect Local](https://github.com/Adrien40/ha-blue-connect-local) is also
  local and supports the same sensors. It can also connect to the sensor to start a
  measurement or to calibrate it, which this one does not do. Connecting takes a
  receiver that can connect, and a Shelly only listens.
- [Fluidra-pool](https://github.com/foXaCe/Fluidra-pool) reads the sensor from the
  Fluidra cloud, so it works without Bluetooth in range.
- [BlueConnect](https://github.com/adamantivm/BlueConnect) is for the older Blue
  Connect Go.

## Credits

The first decoding of the protocol is by mattsday on the
[Home Assistant community forum](https://community.home-assistant.io/t/zodiac-2026-version-blue-connect-pool-water-quality-monitor/1015005).
Stefan75, JensMKofoed, thogens, FelixClaus83 and Spaco provided the raw data of
their sensors.

This project is not affiliated with Zodiac, Fluidra or iAqualink.

## AI disclosure

The protocol analysis and the code of this integration are written by Claude
models, and reviewed by further Claude agents. A human decides what is released
and approves the replies to issues. v0.1.0 was checked against a real Blue Connect 3
Gold in a salt water pool. v0.2.0 was tested with recorded and synthetic
broadcasts only, because that sensor is in winter storage. The release notes say
what each version was tested with.

## License

[MIT](LICENSE)
