"""Diagnostics download for the Zodiac Blue Connect (BLE) integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.bluetooth import (
    async_last_service_info,
    async_scanner_by_source,
)
from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import BlueConnectConfigEntry
from .const import CONF_ADDRESS, CONF_NAME, CONF_SERIAL
from .parser import decode, readings_payloads, serial_from_name


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: BlueConnectConfigEntry
) -> dict[str, Any]:
    """Return the raw and decoded advert data, without serial and addresses."""
    coordinator = entry.runtime_data
    advert = None
    if info := async_last_service_info(hass, coordinator.address, connectable=False):
        scanner = async_scanner_by_source(hass, info.source)
        advert = {
            "manufacturer_data": {
                f"0x{company_id:04X}": bytes(raw).hex()
                for company_id, raw in info.manufacturer_data.items()
            },
            "decoded": [
                asdict(decode(timestamp, payload))
                for timestamp, payload in readings_payloads(
                    info.manufacturer_data
                ).items()
            ],
            "has_name": serial_from_name(info.name) is not None,
            "rssi": info.rssi,
            "connectable": info.connectable,
            "scanner_type": type(scanner).__name__,
        }
    return {
        "entry": async_redact_data(
            dict(entry.data), {CONF_ADDRESS, CONF_NAME, CONF_SERIAL}
        ),
        "options": dict(entry.options),
        "available": coordinator.available,
        "reading": asdict(coordinator.reading) if coordinator.reading else None,
        "last_advert": advert,
    }
