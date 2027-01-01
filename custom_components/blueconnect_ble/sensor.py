"""Sensor platform for the Zodiac Blue Connect (BLE) integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfConductivity,
    UnitOfElectricPotential,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity

from . import BlueConnectConfigEntry
from .const import CALIBRATION_FIELDS, DOMAIN, MANUFACTURER, MODEL, offset_key
from .coordinator import BlueConnectCoordinator
from .parser import BlueConnectReading

PARALLEL_UPDATES = 0  # push-based; no polling


@dataclass(frozen=True, kw_only=True)
class BlueConnectSensorDescription(SensorEntityDescription):
    """Describes a Blue Connect sensor, incl. how to pull its value."""

    value_fn: Callable[[BlueConnectReading], float | int | datetime | None]


SENSORS: tuple[BlueConnectSensorDescription, ...] = (
    BlueConnectSensorDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda r: r.temperature_c,
    ),
    BlueConnectSensorDescription(
        key="ph",
        device_class=SensorDeviceClass.PH,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda r: r.ph,
    ),
    BlueConnectSensorDescription(
        key="orp",
        translation_key="orp",
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        icon="mdi:flash-outline",
        value_fn=lambda r: r.orp_mv,
    ),
    BlueConnectSensorDescription(
        key="conductivity",
        device_class=SensorDeviceClass.CONDUCTIVITY,
        native_unit_of_measurement=UnitOfConductivity.MICROSIEMENS_PER_CM,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda r: r.conductivity_us_cm,
    ),
    BlueConnectSensorDescription(
        key="salinity",
        translation_key="salinity",
        native_unit_of_measurement="g/L",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        icon="mdi:shaker-outline",
        value_fn=lambda r: r.salinity_g_l,
    ),
    BlueConnectSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda r: r.battery_percent,
    ),
    BlueConnectSensorDescription(
        key="battery_voltage",
        translation_key="battery_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda r: r.battery_v,
    ),
)

LAST_MEASUREMENT = BlueConnectSensorDescription(
    key="last_measurement",
    translation_key="last_measurement",
    device_class=SensorDeviceClass.TIMESTAMP,
    entity_category=EntityCategory.DIAGNOSTIC,
    value_fn=lambda r: r.measured_at,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BlueConnectConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Blue Connect sensors from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            *(BlueConnectSensor(coordinator, description) for description in SENSORS),
            BlueConnectLastMeasurementSensor(coordinator, LAST_MEASUREMENT),
        ]
    )


class BlueConnectSensor(RestoreEntity, SensorEntity):
    """A single Blue Connect measurement, fed by advertisement decodes."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: BlueConnectSensorDescription

    def __init__(
        self,
        coordinator: BlueConnectCoordinator,
        description: BlueConnectSensorDescription,
    ) -> None:
        self.coordinator = coordinator
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.serial}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.serial)},
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            name=coordinator.device_name,
            manufacturer=MANUFACTURER,
            model=MODEL,
            serial_number=coordinator.serial,
        )

    @property
    def available(self) -> bool:
        """Available when the reading is current and the hardware reports this value."""
        return self.coordinator.available and self._reading_value() is not None

    @property
    def native_value(self) -> float | int | datetime | None:
        """Return the value, with the calibration offset applied."""
        value = self._reading_value()
        if isinstance(value, (int, float)) and (offset := self._calibration_offset()):
            value = round(value + offset, 4)
        return value

    @property
    def extra_state_attributes(self) -> dict[str, float] | None:
        """Expose the applied calibration offset, when this sensor supports one."""
        if self.entity_description.key not in CALIBRATION_FIELDS:
            return None
        return {"calibration_offset": self._calibration_offset()}

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        """Store the reading itself, so that it keeps its age across a restart."""
        return RestoredExtraData(self.coordinator.as_stored())

    def _reading_value(self) -> float | int | datetime | None:
        if (reading := self.coordinator.reading) is None:
            return None
        return self.entity_description.value_fn(reading)

    def _calibration_offset(self) -> float:
        return self.coordinator.entry.options.get(
            offset_key(self.entity_description.key), 0.0
        )

    async def async_added_to_hass(self) -> None:
        """Restore the last reading if there is no newer one, and subscribe."""
        await super().async_added_to_hass()
        if (stored := await self.async_get_last_extra_data()) is not None:
            self.coordinator.async_restore(stored.as_dict())
        self.async_on_remove(
            self.coordinator.async_add_listener(self.async_write_ha_state)
        )


class BlueConnectLastMeasurementSensor(BlueConnectSensor):
    """When the device last measured. Stays available when the readings are stale."""

    @property
    def available(self) -> bool:
        """Available once there is a reading; unknown if the device clock is unset."""
        return self.coordinator.reading is not None
