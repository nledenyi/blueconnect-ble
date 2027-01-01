"""Sample adverts and helpers for the tests.

The payloads were published by their owners in the issues and the forum thread.
The names, serials and addresses used with them here are made up.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

from bluetooth_data_tools import monotonic_time_coarse
from freezegun.api import FrozenDateTimeFactory
from habluetooth import BaseHaRemoteScanner, HaBluetoothConnector
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_restore_state_shutdown_restart,
)

DOMAIN = "blueconnect_ble"
SERIAL = "AB12345678"
NAME = f"BC3-{SERIAL}"
SERIAL2 = "CD87654321"
NAME2 = f"BC3-{SERIAL2}"
MAC1 = "F0:00:00:00:00:01"
MAC2 = "F0:00:00:00:00:02"
MAC3 = "F0:00:00:00:00:03"

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

# Every payload posted so far: (company id, payload).
GOLD = (0x6A03, "5009cc0a3700530284200f01bd6410298014")  # our unit
SILVER_ISSUE_1 = (0x6A03, "6e23e50a1f004d0302ffff115d640fd08114")
SILVER_ISSUE_2A = (0x6B03, "01acaf0f5e00460174ffff0d1564104d8014")
SILVER_ISSUE_2B = (0x6B03, "01babf0f4d00460164ffff0d1564104d8014")
ISSUE_2_50000 = (0x6B03, "0da25405c8004a0350c35010a964103e8114")
SILVER_ISSUE_3 = (0x6B03, "2260760d830052028fffff0e623b0e5b800c")
SILVER_FORUM = (0x0003, "02e9500975004d02e9ffff11c26410408114")

type Advert = tuple[int, str]


def measured(when: datetime, temperature: float = 26.15) -> Advert:
    """Return the Gold sample with another measurement time and temperature."""
    return stamped(int(when.timestamp()), temperature)


def stamped(timestamp: int, temperature: float = 26.15) -> Advert:
    """Return the Gold sample with a raw device time (small: clock not set)."""
    time = timestamp.to_bytes(4, "big")
    value = round(temperature * 100).to_bytes(2, "big")
    return (time[0] << 8 | 0x03, (time[1:] + value).hex() + GOLD[1][10:])


class FakeProxy(BaseHaRemoteScanner):
    """A remote scanner, like an ESPHome or Shelly proxy."""

    def __init__(self, hass: HomeAssistant, source: str) -> None:
        connector = HaBluetoothConnector(object, source, lambda: False)
        super().__init__(source, source, connector, False)
        self._hass = hass
        self._offset = 0.0
        self._remove = [
            self.async_setup(),
            bluetooth.async_register_scanner(hass, self),
        ]

    def remove(self) -> None:
        """Unregister the proxy."""
        while self._remove:
            self._remove.pop()()

    def hear(
        self,
        advert: Advert | None,
        *,
        name: str | None = None,
        address: str = MAC1,
        rssi: int = -60,
    ) -> None:
        """Receive raw advert bytes, as shown in the issues (02 01 06 15 FF ..)."""
        raw = bytes.fromhex("020106")
        if advert:
            body = b"\xff" + advert[0].to_bytes(2, "little") + bytes.fromhex(advert[1])
            raw += bytes([len(body)]) + body
        if name:
            raw += bytes([len(name) + 1, 0x09]) + name.encode()
        self._async_on_raw_advertisement(
            address, rssi, raw, {}, monotonic_time_coarse() + self._offset
        )

    async def advance(self, freezer: FrozenDateTimeFactory, delta: timedelta) -> None:
        """Let time pass, also for the search for lost devices (every 5 minutes)."""
        freezer.tick(delta)
        self._offset += delta.total_seconds()
        now = monotonic_time_coarse() + self._offset
        with (
            patch("habluetooth.manager.monotonic_time_coarse", return_value=now),
            patch("habluetooth.base_scanner.monotonic_time_coarse", return_value=now),
        ):
            async_fire_time_changed(self._hass)
            await self._hass.async_block_till_done()


def make_entry(
    hass: HomeAssistant, address: str = MAC1, serial: str = SERIAL, **kwargs: Any
) -> MockConfigEntry:
    """Add a config entry exactly as v0.1.0 wrote it."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id=serial,
        title=f"BC3-{serial}",
        data={"address": address, "serial": serial, "name": f"BC3-{serial}"},
        **kwargs,
    )
    entry.add_to_hass(hass)
    return entry


async def settle(hass: HomeAssistant) -> None:
    """Wait for everything, including the discovery flows (background tasks)."""
    for _ in range(3):  # a flow can schedule work that schedules more work
        await hass.async_block_till_done(wait_background_tasks=True)
        await asyncio.sleep(0)


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Set up a config entry."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)


async def restart(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Restart with nothing but the stored states: no advert is remembered."""
    assert await hass.config_entries.async_unload(entry.entry_id)
    await async_mock_restore_state_shutdown_restart(hass)
    for address in (MAC1, MAC2):
        bluetooth.async_clear_advertisement_history(hass, address)
    await setup(hass, entry)


def entity_id(hass: HomeAssistant, key: str, serial: str = SERIAL) -> str:
    """Return the entity id behind one of our unique ids."""
    found = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{serial}_{key}")
    assert found is not None
    return found


def state(hass: HomeAssistant, key: str, serial: str = SERIAL) -> State:
    """Return the state object of one of our sensors."""
    found = hass.states.get(entity_id(hass, key, serial))
    assert found is not None
    return found


def value(hass: HomeAssistant, key: str, serial: str = SERIAL) -> str:
    """Return the state of one of our sensors."""
    return state(hass, key, serial).state
