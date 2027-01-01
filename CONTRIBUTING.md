# Contributing

## Tests

The tests need Python 3.14 and run a real Home Assistant with a fake Bluetooth
proxy:

```
pip install -r requirements_test.txt
ruff check .
ruff format --check .
pytest
```

`requirements_test.txt` pins the Home Assistant version. When you change it, pin
`pytest-homeassistant` to the same version number as Home Assistant.

To try a change on a real system, copy `custom_components/blueconnect_ble/` to the
`custom_components` folder of your Home Assistant and restart it.

## Protocol changes

`custom_components/blueconnect_ble/parser.py` is the only place that knows the byte
layout. When you change it, add a test with the raw bytes and the expected values,
and update `docs/PROTOCOL.md`. Do not match on a fixed company id: it is part of a
timestamp.

For a new entity, also add a description in `sensor.py` and update the table in the
README. Never change the unique id of an existing entity.

## Icon

`docs/icon.svg` is the source of the two PNG files in
`custom_components/blueconnect_ble/brand/` (256 and 512 pixels).

## Commits

Write commit messages in English. Keep secrets, serial numbers, Bluetooth addresses
and private IP addresses out of the repository. Use payloads only if their owner
has published them or agreed to it.
