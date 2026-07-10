"""Advertisement coordinator for the Zodiac Blue Connect (BLE) integration.

Design (see ``docs/ARCHITECTURE.md``): the live data path is a **manufacturer-id
callback**, not an address-bound coordinator, so it is immune to BLE MAC
rotation. Every 0x6A03 advertisement is decoded by ``parser.decode``; only the
18-byte readings advert yields a value (the 27-byte opaque beacon decodes to
``None`` and is ignored). Entities subscribe via :meth:`async_add_listener`.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
    async_address_present,
    async_last_service_info,
    async_register_callback,
    async_track_unavailable,
)
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback

from .const import CONF_ADDRESS, CONF_NAME, CONF_SERIAL, MANUFACTURER_ID
from .parser import BlueConnectReading, decode, serial_from_name

if TYPE_CHECKING:
    from . import BlueConnectConfigEntry

_LOGGER = logging.getLogger(__name__)


class BlueConnectCoordinator:
    """Receive 0x6A03 advertisements and expose the latest decoded reading."""

    def __init__(self, hass: HomeAssistant, entry: BlueConnectConfigEntry) -> None:
        """Initialise from the config entry (stores address/serial/name)."""
        self.hass = hass
        self.entry = entry
        self.address: str = entry.data[CONF_ADDRESS]
        self.serial: str = (
            entry.data.get(CONF_SERIAL) or entry.unique_id or self.address
        )
        self.device_name: str = (
            entry.data.get(CONF_NAME) or entry.title or f"Blue Connect {self.serial}"
        )
        self.reading: BlueConnectReading | None = None
        self._available = False
        self._listeners: list[CALLBACK_TYPE] = []
        self._cancel_unavailable: CALLBACK_TYPE | None = None

    @property
    def available(self) -> bool:
        """Whether the device is present and we hold a decoded reading."""
        return self._available and self.reading is not None

    @property
    def present(self) -> bool:
        """Whether the device is currently present on the mesh."""
        return self._available

    @callback
    def async_start(self) -> None:
        """Register the advertisement + unavailable callbacks (auto-unloaded)."""
        # Seed from the last-seen advertisement so entities are not stuck
        # unavailable until the next broadcast (the readings advert is sparse).
        if info := async_last_service_info(self.hass, self.address, connectable=False):
            self._process(info)
        self._available = async_address_present(
            self.hass, self.address, connectable=False
        )

        self.entry.async_on_unload(
            async_register_callback(
                self.hass,
                self._async_on_advertisement,
                BluetoothCallbackMatcher(
                    manufacturer_id=MANUFACTURER_ID, connectable=False
                ),
                BluetoothScanningMode.PASSIVE,
            )
        )
        self._track_unavailable()
        self.entry.async_on_unload(self._async_stop_unavailable_tracking)

    @callback
    def _track_unavailable(self) -> None:
        """(Re-)register the unavailable tracker on the current address."""
        self._async_stop_unavailable_tracking()
        self._cancel_unavailable = async_track_unavailable(
            self.hass, self._async_on_unavailable, self.address, connectable=False
        )

    @callback
    def _async_stop_unavailable_tracking(self) -> None:
        if self._cancel_unavailable is not None:
            self._cancel_unavailable()
            self._cancel_unavailable = None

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
        """Force-refresh entities (e.g. after a calibration-offset change)."""
        self._notify()

    @callback
    def _async_on_advertisement(
        self, service_info: BluetoothServiceInfoBleak, change: BluetoothChange
    ) -> None:
        self._process(service_info)
        self._notify()

    @callback
    def _async_on_unavailable(self, _info: BluetoothServiceInfoBleak) -> None:
        self._available = False
        self._notify()

    @callback
    def _process(self, service_info: BluetoothServiceInfoBleak) -> None:
        """Decode a service info; keep the reading only if it is the 18-byte advert."""
        if service_info.address != self.address:
            # The manufacturer-id callback fires for any Blue Connect. A different
            # MAC is only ours if the serial (from the name) matches - this both
            # tolerates MAC rotation and rejects a second Blue Connect sensor.
            if serial_from_name(service_info.name) != self.serial:
                return
            # Follow the rotation: rebind availability tracking to the new MAC
            # so a genuinely offline device is still detected. The config flow
            # persists the new address on the next discovery of this serial.
            _LOGGER.debug(
                "%s rotated its address %s -> %s",
                self.serial,
                self.address,
                service_info.address,
            )
            self.address = service_info.address
            self._track_unavailable()
        raw = service_info.manufacturer_data.get(MANUFACTURER_ID)
        if not raw:
            return
        reading = decode(bytes(raw))
        if reading is None:
            # The 27-byte opaque beacon (or any non-readings advert). The device
            # is still present, so keep availability but don't overwrite readings.
            self._available = True
            return
        self.reading = reading
        self._available = True
        if service_info.name:
            self.device_name = service_info.name

    @callback
    def _notify(self) -> None:
        for update_callback in list(self._listeners):
            update_callback()
