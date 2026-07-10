# Contributing / development

## Local development loop

The integration is a standard HA custom component:

1. Symlink or copy `custom_components/blueconnect_ble/` into a dev HA config's
   `config/custom_components/`.
2. Ensure a Bluetooth proxy is in range of the sensor.
3. Restart HA; add the integration; watch entities.

The decoder is pure Python and unit-testable without HA — plain `pytest` works
(`tests/conftest.py` loads the parser without importing Home Assistant).

## Protocol changes

`custom_components/blueconnect_ble/parser.py` is the **single source of truth**
for the byte layout. If validation shows a field is wrong, fix it there only,
and update `docs/PROTOCOL.md`. Add a regression test with the captured raw
bytes and expected values.

## Adding a decoded field

1. Add/confirm the offset in `parser.py` (+ a test with real bytes).
2. Add a `SensorEntityDescription` in `sensor.py`.
3. Update `docs/PROTOCOL.md` and the entity table in `docs/ARCHITECTURE.md`.

## Parser library split (planned)

For a possible HA core / default-store submission the decoder would be
extracted to a PyPI package (built on `bluetooth-sensor-state-data`). Until
then it is vendored to keep the integration dependency-free. See
`docs/ARCHITECTURE.md`.

## Code style / checks

- `ruff check` + `ruff format`
- `mypy custom_components/blueconnect_ble`
- `pytest`
- The HACS and Hassfest GitHub Actions must pass.

## Commit hygiene

- Commit messages in English.
- No secrets, no personal data, no private IPs in tracked files.
