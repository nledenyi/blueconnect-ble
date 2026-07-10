"""Config flow for the Zodiac Blue Connect (BLE) integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .const import (
    CALIBRATION_FIELDS,
    CONF_ADDRESS,
    CONF_NAME,
    CONF_SERIAL,
    DOMAIN,
    MANUFACTURER_ID,
    offset_key,
)
from .parser import serial_from_name


def _title(info: BluetoothServiceInfoBleak) -> str:
    """Human-friendly title for the flow / entry."""
    return info.name or f"Blue Connect {info.address}"


class BlueConnectConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Blue Connect."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options (calibration) flow."""
        return BlueConnectOptionsFlow(config_entry)

    def __init__(self) -> None:
        self._discovery: BluetoothServiceInfoBleak | None = None
        self._discovered: dict[str, BluetoothServiceInfoBleak] = {}

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a flow initialised by Bluetooth discovery."""
        # The device rotates its MAC, so the unique_id must be the serial from
        # the advertised name. The name can lag the first manufacturer-data
        # match; abort until an advert carrying it re-triggers discovery.
        serial = serial_from_name(discovery_info.name)
        if serial is None:
            return self.async_abort(reason="no_serial")
        await self.async_set_unique_id(serial)
        self._abort_if_unique_id_configured(
            updates={
                CONF_ADDRESS: discovery_info.address,
                CONF_NAME: discovery_info.name,
            }
        )
        self._discovery = discovery_info
        self.context["title_placeholders"] = {"name": _title(discovery_info)}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm adding the discovered device."""
        assert self._discovery is not None
        if user_input is not None:
            return self._async_create(self._discovery)
        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": _title(self._discovery)},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow initialised by the user (pick a discovered device)."""
        if user_input is not None:
            info = self._discovered[user_input[CONF_ADDRESS]]
            await self.async_set_unique_id(
                serial_from_name(info.name), raise_on_progress=False
            )
            self._abort_if_unique_id_configured(
                updates={CONF_ADDRESS: info.address, CONF_NAME: info.name}
            )
            return self._async_create(info)

        current = self._async_current_ids()
        self._discovered = {
            info.address: info
            for info in async_discovered_service_info(self.hass, connectable=False)
            if MANUFACTURER_ID in info.manufacturer_data
            and (serial := serial_from_name(info.name)) is not None
            and serial not in current
        }
        if not self._discovered:
            return self.async_abort(reason="no_devices_found")

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): vol.In(
                        {addr: _title(info) for addr, info in self._discovered.items()}
                    )
                }
            ),
        )

    def _async_create(self, info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        return self.async_create_entry(
            title=_title(info),
            data={
                CONF_ADDRESS: info.address,
                CONF_SERIAL: serial_from_name(info.name),
                CONF_NAME: info.name,
            },
        )


class BlueConnectOptionsFlow(OptionsFlow):
    """Per-reading calibration offsets (single-point, additive - like the app)."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show / save the calibration offsets."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        schema: dict[Any, Any] = {}
        for key, (step, low, high, unit) in CALIBRATION_FIELDS.items():
            current = self._entry.options.get(offset_key(key), 0.0)
            schema[vol.Optional(offset_key(key), default=current)] = NumberSelector(
                NumberSelectorConfig(
                    min=low,
                    max=high,
                    step=step,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement=unit,
                )
            )
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))
