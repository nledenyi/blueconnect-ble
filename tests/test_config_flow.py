"""Discovery, the manual step and the calibration options."""

from __future__ import annotations

import pytest
from homeassistant.config_entries import SOURCE_IGNORE, SOURCE_USER, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from .common import (
    DOMAIN,
    GOLD,
    MAC1,
    NAME,
    NOW,
    SERIAL,
    SILVER_FORUM,
    Advert,
    FakeProxy,
    make_entry,
    measured,
    restart,
    settle,
    setup,
    stamped,
    state,
    value,
)


def _flows(hass: HomeAssistant) -> list[ConfigFlowResult]:
    return hass.config_entries.flow.async_progress_by_handler(DOMAIN)


@pytest.mark.parametrize(
    "advert",
    [
        measured(NOW),
        stamped(0x6A000000),
        stamped(0x6C000000),
        stamped(0x6D000000),
        SILVER_FORUM,
    ],
    ids=["now", "6A03", "6C03", "6D03", "0003"],
)
async def test_discovery_under_any_company_id(
    hass: HomeAssistant, proxy: FakeProxy, advert: Advert
) -> None:
    proxy.hear(advert, name=NAME)
    await settle(hass)
    (flow,) = _flows(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    await settle(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == NAME
    assert result["data"] == {"address": MAC1, "serial": SERIAL, "name": NAME}
    assert result["result"].unique_id == SERIAL


async def test_discovery_waits_for_the_name(
    hass: HomeAssistant, proxy: FakeProxy
) -> None:
    proxy.hear(measured(NOW))
    await settle(hass)
    assert _flows(hass) == []
    proxy.hear(None, name=NAME)
    await settle(hass)
    assert len(_flows(hass)) == 1


async def test_other_devices_are_not_discovered(
    hass: HomeAssistant, proxy: FakeProxy
) -> None:
    proxy.hear(GOLD, name="Something else")
    await settle(hass)
    assert _flows(hass) == []


async def _user_flow(hass: HomeAssistant) -> ConfigFlowResult:
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


@pytest.mark.parametrize(
    "advert",
    [measured(NOW), stamped(0x6C000000), SILVER_FORUM],
    ids=["now", "6C03", "0003"],
)
async def test_manual_step(
    hass: HomeAssistant, proxy: FakeProxy, advert: Advert
) -> None:
    proxy.hear(advert, name=NAME)
    await settle(hass)
    result = await _user_flow(hass)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"address": MAC1}
    )
    await settle(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert value(hass, "ph") in ("8.3", "7.7")


async def test_manual_step_without_a_new_sensor(
    hass: HomeAssistant, proxy: FakeProxy
) -> None:
    proxy.hear(measured(NOW), name=NAME)
    await setup(hass, make_entry(hass))
    result = await _user_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_manual_step_offers_an_ignored_sensor(
    hass: HomeAssistant, proxy: FakeProxy
) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id=SERIAL, source=SOURCE_IGNORE).add_to_hass(
        hass
    )
    proxy.hear(measured(NOW), name=NAME)
    await settle(hass)
    assert (await _user_flow(hass))["type"] is FlowResultType.FORM


async def _set_offset(
    hass: HomeAssistant, entry: MockConfigEntry, **offsets: float
) -> None:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], offsets
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await settle(hass)


async def test_calibration_offset(hass: HomeAssistant, proxy: FakeProxy) -> None:
    proxy.hear(measured(NOW), name=NAME)
    entry = make_entry(hass)
    await setup(hass, entry)
    await _set_offset(hass, entry, ph_offset=-0.3)
    assert value(hass, "ph") == "8.0"
    assert state(hass, "ph").attributes["calibration_offset"] == -0.3
    await _set_offset(hass, entry, ph_offset=0)
    assert value(hass, "ph") == "8.3"


@pytest.mark.usefixtures("hass_storage")
async def test_calibration_offset_on_a_restored_reading(
    hass: HomeAssistant, proxy: FakeProxy
) -> None:
    """It applies at once and never twice."""
    proxy.hear(measured(NOW), name=NAME)
    entry = make_entry(hass, options={"ph_offset": -0.3})
    await setup(hass, entry)
    assert value(hass, "ph") == "8.0"
    await restart(hass, entry)
    assert value(hass, "ph") == "8.0"
    await _set_offset(hass, entry, ph_offset=0.2)
    assert value(hass, "ph") == "8.5"
    assert state(hass, "ph").attributes["calibration_offset"] == 0.2
