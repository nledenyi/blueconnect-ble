"""Advertisement coordinator for the Zodiac Blue Connect (BLE) integration.

Two Bluetooth callbacks feed it (see ``docs/ARCHITECTURE.md``). The one on the
known address delivers the readings, also from adverts without a name. The one on
the device name finds the device again if its address ever changes.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
    async_register_callback,
    async_track_unavailable,
)
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from .const import CONF_ADDRESS, CONF_NAME, CONF_SERIAL, MAX_AGE
from .parser import (
    CLOCK_SET_AFTER,
    BlueConnectReading,
    decode,
    readings_payloads,
    serial_from_name,
)

if TYPE_CHECKING:
    from . import BlueConnectConfigEntry

_LOGGER = logging.getLogger(__name__)


def _is_stale(since: datetime) -> bool:
    return dt_util.utcnow() - since >= MAX_AGE


class BlueConnectCoordinator:
    """Receive the adverts of one sensor and expose its latest reading."""

    def __init__(self, hass: HomeAssistant, entry: BlueConnectConfigEntry) -> None:
        """Initialise from the config entry (stores address/serial/name)."""
        self.hass = hass
        self.entry = entry
        self.address: str = entry.data[CONF_ADDRESS]
        self.serial: str = entry.data[CONF_SERIAL]
        self.device_name: str = entry.data[CONF_NAME]
        self.reading: BlueConnectReading | None = None
        # What the reading was decoded from and the time it ages from, to be
        # stored across restarts.
        self._raw: tuple[int, bytes] | None = None
        self._since: datetime | None = None
        # Newest measurement time accepted so far, and the last one seen from
        # before the device clock was set.
        self._newest = CLOCK_SET_AFTER
        self._undated: int | None = None
        # Cleared when Home Assistant has lost the device. True at startup: a
        # Bluetooth proxy may connect later than we do, and readings have an age
        # limit of their own.
        self._in_range = True
        self._listeners: list[CALLBACK_TYPE] = []
        self._cancel_address: list[CALLBACK_TYPE] = []
        self._cancel_stale: CALLBACK_TYPE | None = None

    @property
    def available(self) -> bool:
        """Whether we hold a reading that can be shown as current."""
        return self._since is not None and self._in_range and not _is_stale(self._since)

    @callback
    def async_start(self) -> None:
        """Register the callbacks. Each one is first called with known adverts."""
        self._track_address()
        self.entry.async_on_unload(self._untrack_address)
        self.entry.async_on_unload(self._cancel_stale_timer)
        self.entry.async_on_unload(
            async_register_callback(
                self.hass,
                self._async_on_named_advert,
                BluetoothCallbackMatcher(local_name="BC3-*", connectable=False),
                BluetoothScanningMode.PASSIVE,
            )
        )

    @callback
    def _track_address(self) -> None:
        """Follow the current address."""
        self._untrack_address()
        self._cancel_address = [
            async_track_unavailable(
                self.hass, self._async_on_unavailable, self.address, connectable=False
            ),
            async_register_callback(
                self.hass,
                self._async_on_advert,
                BluetoothCallbackMatcher(address=self.address, connectable=False),
                BluetoothScanningMode.PASSIVE,
            ),
        ]

    @callback
    def _untrack_address(self) -> None:
        while self._cancel_address:
            self._cancel_address.pop()()

    @callback
    def async_add_listener(self, update_callback: CALLBACK_TYPE) -> CALLBACK_TYPE:
        """Subscribe an entity; returns an unsubscribe callable."""
        self._listeners.append(update_callback)

        @callback
        def _remove() -> None:
            self._listeners.remove(update_callback)

        return _remove

    @callback
    def async_notify_listeners(self) -> None:
        """Refresh all entities."""
        for update_callback in list(self._listeners):
            update_callback()

    @callback
    def _async_on_advert(
        self, service_info: BluetoothServiceInfoBleak, change: BluetoothChange
    ) -> None:
        """Handle an advert from our address."""
        self._in_range = True
        self._process(readings_payloads(service_info.manufacturer_data))
        self.async_notify_listeners()

    @callback
    def _async_on_named_advert(
        self, service_info: BluetoothServiceInfoBleak, change: BluetoothChange
    ) -> None:
        """Follow our serial to a new address; ignore every other advert."""
        if (
            service_info.address == self.address
            or serial_from_name(service_info.name) != self.serial
        ):
            return
        _LOGGER.debug(
            "%s moved from %s to %s", self.serial, self.address, service_info.address
        )
        self.address = service_info.address
        self.hass.config_entries.async_update_entry(
            self.entry, data={**self.entry.data, CONF_ADDRESS: self.address}
        )
        # This also calls _async_on_advert with the advert we are handling.
        self._track_address()
        self.async_update_device_connection()

    @callback
    def _async_on_unavailable(self, _info: BluetoothServiceInfoBleak) -> None:
        self._in_range = False
        self.async_notify_listeners()

    @callback
    def _process(self, payloads: dict[int, bytes]) -> None:
        """Take over the newest measurement, if it is a new one.

        Home Assistant merges the manufacturer data of an address per company id,
        so payloads under old ids stay next to the live one. The newest time wins.
        A device whose clock was reset sends times from 1970 instead, which would
        never win, so those are taken when they change. When we have only just
        started, they are also taken if the newest dated payload is stale.
        """
        if not payloads:
            return
        newest = max(payloads)
        undated = min(payloads)
        if undated >= CLOCK_SET_AFTER:
            undated = None
        undated_is_new = undated is not None and undated != self._undated
        if undated is not None:
            self._undated = undated

        if newest > self._newest and not (
            undated_is_new and _is_stale(dt_util.utc_from_timestamp(newest))
        ):
            self._set_reading(newest, payloads[newest])
        elif undated_is_new:
            self._set_reading(undated, payloads[undated])

    @callback
    def _set_reading(
        self, timestamp: int, payload: bytes, since: datetime | None = None
    ) -> None:
        """Use a payload, and let its reading expire after MAX_AGE."""
        self.reading = decode(timestamp, payload)
        self._raw = (timestamp, payload)
        if self.reading.measured_at is None:
            self._undated = timestamp
        else:
            self._newest = timestamp
        # Without a device clock the age counts from when we first got the reading,
        # and a device clock that runs ahead must not extend it.
        now = dt_util.utcnow()
        self._since = since or min(self.reading.measured_at or now, now)

        # Home Assistant does not call back for repeats of an identical advert, so
        # a device that stopped measuring is only noticed by a timer.
        self._cancel_stale_timer()
        if not _is_stale(self._since):
            self._cancel_stale = async_track_point_in_utc_time(
                self.hass, self._async_on_stale, self._since + MAX_AGE
            )

    @callback
    def _async_on_stale(self, _now: datetime) -> None:
        self._cancel_stale = None
        self.async_notify_listeners()

    @callback
    def _cancel_stale_timer(self) -> None:
        if self._cancel_stale is not None:
            self._cancel_stale()
            self._cancel_stale = None

    def as_stored(self) -> dict[str, Any]:
        """Return the reading in a form that survives a restart."""
        if self._raw is None or self._since is None:
            return {}
        return {
            "timestamp": self._raw[0],
            "payload": self._raw[1].hex(),
            "since": self._since.isoformat(),
        }

    @callback
    def async_restore(self, stored: dict[str, Any]) -> None:
        """Use a stored reading, unless an advert has already given us one."""
        # v0.1.0 stored no payload. Its values have no known age, so they are not
        # restored.
        if self.reading is None and "payload" in stored:
            self._set_reading(
                stored["timestamp"],
                bytes.fromhex(stored["payload"]),
                dt_util.parse_datetime(stored["since"]),
            )

    @callback
    def async_update_device_connection(self) -> None:
        """Keep only the current address on the device (the registry adds them up)."""
        registry = dr.async_get(self.hass)
        connections = {(dr.CONNECTION_BLUETOOTH, self.address)}
        for device in dr.async_entries_for_config_entry(registry, self.entry.entry_id):
            if device.connections != connections:
                registry.async_update_device(device.id, new_connections=connections)
