# Architecture

```
Blue Connect 3  --advert-->  Bluetooth proxy or adapter  -->  HA bluetooth
                                                                  |
                       sensor entities  <--  coordinator  <--  callbacks
```

## Recognising the sensor

The company id is part of a timestamp (see [`PROTOCOL.md`](PROTOCOL.md)), so it
cannot be used to find the sensor.

- **Discovery** matches the name: `"local_name": "BC3-*"` in `manifest.json`. The
  manual step uses the same rule.
- **Identity** is the serial number in the name. It is the unique id of the config
  entry and the device identifier.
- **Readings** come from a callback on the address of the sensor, because many adverts
  arrive without the name.
- A second callback on the name **follows the serial number to a new address** and
  stores it in the config entry.

`connectable: false` everywhere also accepts receivers that only listen, like a
Shelly.

The standard `PassiveBluetoothProcessorCoordinator` is tied to one address and does
not choose between merged payloads, so the integration has its own small coordinator.

## Choosing the reading

Home Assistant merges manufacturer data per company id, so one callback can deliver
several payloads. The coordinator takes the one with the newest measurement time.

A sensor whose clock was reset sends times from 1970, which would never be the newest.
Such a payload is taken when it differs from the last one of its kind. At startup
there is nothing to compare with. Then it is taken only if the newest dated payload is
older than the age limit.

## Age of a reading

- A reading is shown for 6 hours (`MAX_AGE`) from its measurement time. A timer ends
  it, because Home Assistant does not call back for repeats of an identical advert.
- Without a device clock the age counts from when the payload was first received.
- The entities store the raw payload and this start time, and a restart decodes them
  again. So restored readings keep their age and follow the current offsets.
- The entities also become unavailable when Home Assistant reports the address as
  lost. *Last measurement* ignores both.

## Files

| File | Role |
|------|------|
| `parser.py` | byte layout, without Home Assistant imports |
| `coordinator.py` | callbacks, choice of the reading, age |
| `config_flow.py` | discovery, manual step, calibration offsets |
| `sensor.py` | entities |
| `diagnostics.py` | download for bug reports, without serial number and addresses |
| `translations/en.json`, `icons.json` | texts and icons |
| `brand/` | icon, made from `docs/icon.svg` |
