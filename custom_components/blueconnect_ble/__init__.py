"""Zodiac Blue Connect (BLE) integration.

Local, passive Bluetooth integration for the 2026-generation Zodiac Blue
Connect 3 pool sensor (Gold and Silver). Readings arrive as BLE advertisements (through any
Home Assistant Bluetooth proxy - a Shelly Gen2+ gateway or an ESPHome ESP32)
and are decoded into native sensor entities. No cloud, no app, no MQTT.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import BlueConnectCoordinator

type BlueConnectConfigEntry = ConfigEntry[BlueConnectCoordinator]

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: BlueConnectConfigEntry) -> bool:
    """Set up Blue Connect from a config entry."""
    coordinator = BlueConnectCoordinator(hass, entry)
    coordinator.async_start()
    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_update_device_connection()
    return True


async def _async_options_updated(
    hass: HomeAssistant, entry: BlueConnectConfigEntry
) -> None:
    """Apply new calibration offsets at once by re-rendering entities in place.

    Sensors read ``entry.options`` live, so re-writing their state picks up the new
    offset immediately without a reload (which would drop the current reading).
    """
    entry.runtime_data.async_notify_listeners()


async def async_unload_entry(
    hass: HomeAssistant, entry: BlueConnectConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
