# Architecture

## Data flow

```
Blue Connect Gold  ──BLE advert (mfr 0x6A03)──▶  Bluetooth proxy
   (passive beacon)                              (Shelly Gen2+ / ESPHome ESP32)
                                                        │ forwards advertisement
                                                        ▼
                                              HA `bluetooth` integration
                                                        │ manufacturer_id match (27139)
                                                        ▼
                                        this integration decodes → SensorEntity ×6
```

No cloud, no app, **no MQTT**. A native HA integration receives advertisements
from the Bluetooth stack (transparently including any proxy) and creates
entities directly through the entity/coordinator model. MQTT is only relevant
to *external* pushers (standalone scripts, Zigbee2MQTT); it plays no part here.

## Why the standard passive coordinator is not enough

The textbook pattern for passive BLE sensors is
`PassiveBluetoothProcessorCoordinator`, constructed with a single `address=`.
It subscribes **per MAC**. The Blue Connect Gold appears to **rotate its BLE
address** (mattsday matched on manufacturer ID precisely for this reason). With
a per-address coordinator, a rotation would:

1. silence the coordinator (entities go unavailable), and
2. trigger a *new* discovery for the new MAC → duplicate device/entities.

## Chosen design: manufacturer-ID callback + stable identity

Discovery is by manifest matcher; the live data path is a manufacturer-ID
callback that is immune to MAC rotation.

**Manifest matcher** (`manifest.json`):

```json
"bluetooth": [ { "connectable": false, "manufacturer_id": 27139 } ]
```

`connectable: false` is what lets non-connectable proxies (Shelly) deliver the
advert. Fires on **any** MAC.

**Live updates** - register a manufacturer-ID callback rather than an
address-bound coordinator:

```python
bluetooth.async_register_callback(
    hass,
    self._async_on_advertisement,
    BluetoothCallbackMatcher(manufacturer_id=27139, connectable=False),
    BluetoothScanningMode.PASSIVE,
)
```

The callback decodes via `parser.py` and updates the entities directly.

**Identity / `unique_id`** - never the MAC. The advertised *Complete Local
Name* carries a stable 10-character serial (`BC3-XXXXXXXXXX`), used as the
config-entry `unique_id` and device identifier. Discovery aborts until an
advertisement carrying the name has been seen, so a rotating MAC can never
become the identity. When an advert arrives from a new MAC with a matching
serial, the coordinator rebinds its availability tracking to it, and the next
discovery flow for that serial persists the new address in the config entry.

## Proxy notes

- **ESPHome** proxy: forwards advertisement + scan-response, supports active
  scan and connections. Most robust.
- **Shelly Gen2+** gateway: registers as a **non-connectable** scanner, forwards
  passive advertisements only (no active scan, no GATT). Sufficient here because
  every reading is in the advertisement. If some value ever appears only over
  ESPHome and never over Shelly, it lives in the scan response and needs active
  scanning Shelly cannot do.

## Parser / integration split

HA convention keeps BLE decoding in a standalone, unit-testable PyPI package
(e.g. `govee-ble`, `xiaomi-ble`) consumed by the integration.

- **Now:** the decoder is *vendored* at
  `custom_components/blueconnect_ble/parser.py` - zero external deps, easy local
  iteration during validation.
- **Later (release):** extract to a `blueconnect-ble` PyPI package built on
  `bluetooth-sensor-state-data` / `sensor-state-data`, exposing a
  `BlueConnectDeviceData(BluetoothData)` class whose `update()` returns a
  `SensorUpdate`. The integration then maps `SensorUpdate` →
  `PassiveBluetoothDataUpdate` → entities. Add `requirements: ["blueconnect-ble==x.y.z"]`
  to the manifest at that point.

## File map

| File | Role |
|------|------|
| `manifest.json` | metadata + `bluetooth` matcher |
| `const.py` | `DOMAIN`, `MANUFACTURER_ID`, calibration field definitions |
| `parser.py` | byte-layout decoder (pure Python, HA-free) |
| `__init__.py` | `async_setup_entry`: build coordinator, forward `sensor` |
| `coordinator.py` | manufacturer-ID coordinator (MAC-rotation safe) |
| `config_flow.py` | `async_step_bluetooth` / `_confirm` / `async_step_user` + calibration options flow |
| `sensor.py` | 6 `SensorEntityDescription`s + entity wiring (RestoreSensor) |
| `strings.json` + `translations/en.json` | config-flow strings |

## Entity model

| Entity | device_class | unit | state_class |
|--------|--------------|------|-------------|
| Temperature | temperature | °C | measurement |
| pH | ph | - | measurement |
| ORP / redox | - (no dc) | mV | measurement |
| Conductivity | conductivity | µS/cm | measurement |
| Salinity | - (no dc) | g/L | measurement |
| Battery voltage | voltage | V | measurement (diagnostic, disabled by default) |

## Key references

- HA Bluetooth manifest matcher: <https://developers.home-assistant.io/docs/creating_integration_manifest#bluetooth>
- Fetching data / passive coordinator: <https://developers.home-assistant.io/docs/core/bluetooth/bluetooth_fetching_data/>
- Bluetooth API (`async_register_callback`): <https://developers.home-assistant.io/docs/core/bluetooth/api/>
- Reference integrations: `govee_ble`, `xiaomi_ble` in `home-assistant/core`.
