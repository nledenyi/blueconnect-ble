"""Live readings: id changes, clocks, addresses, age limit, restart."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components import bluetooth
from homeassistant.const import (
    EVENT_STATE_CHANGED,
    EVENT_STATE_REPORTED,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import mock_restore_cache_with_extra_data
from pytest_homeassistant.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant.typing import ClientSessionGenerator

from .common import (
    DOMAIN,
    GOLD,
    ISSUE_2_50000,
    MAC1,
    MAC2,
    MAC3,
    NAME,
    NAME2,
    NOW,
    SERIAL,
    SERIAL2,
    SILVER_FORUM,
    SILVER_ISSUE_1,
    SILVER_ISSUE_2A,
    SILVER_ISSUE_2B,
    SILVER_ISSUE_3,
    Advert,
    FakeProxy,
    entity_id,
    make_entry,
    measured,
    restart,
    settle,
    setup,
    stamped,
    value,
)

HOUR = timedelta(hours=1)
MINUTE = timedelta(minutes=1)
START_6A = 0x6A000000
START_6B = 0x6B000000
START_6C = 0x6C000000


def _move_to(freezer: FrozenDateTimeFactory, timestamp: int) -> None:
    freezer.move_to(NOW + timedelta(seconds=timestamp - NOW.timestamp()))


# --- payloads from the issues ------------------------------------------------


@pytest.mark.parametrize(
    ("advert", "expected"),
    [
        (GOLD, ("26.15", "8.3", "644", "8207", "4.45", "100")),
        (SILVER_ISSUE_1, ("25.91", "7.7", "770", None, None, "100")),
        (SILVER_ISSUE_2A, ("39.34", "7.0", "372", None, None, "100")),
        (SILVER_ISSUE_2B, ("39.17", "7.0", "356", None, None, "100")),
        (ISSUE_2_50000, ("14.8", "7.4", "848", "50000", "42.65", "100")),
        (SILVER_ISSUE_3, ("34.59", "8.2", "655", None, None, "59")),
        (SILVER_FORUM, ("24.21", "7.7", "745", None, None, "100")),
    ],
)
async def test_published_payloads(
    hass: HomeAssistant,
    proxy: FakeProxy,
    freezer: FrozenDateTimeFactory,
    advert: Advert,
    expected: tuple[str | None, ...],
) -> None:
    timestamp = (advert[0] >> 8) << 24 | int(advert[1][:6], 16)
    _move_to(freezer, max(timestamp, START_6A) + 60)
    proxy.hear(advert, name=NAME)
    await setup(hass, make_entry(hass))
    keys = ("temperature", "ph", "orp", "conductivity", "salinity", "battery")
    assert tuple(value(hass, key) for key in keys) == tuple(
        x or STATE_UNAVAILABLE for x in expected
    )


async def test_unique_ids_are_stable(hass: HomeAssistant, proxy: FakeProxy) -> None:
    """A changed unique id would orphan the history of existing users."""
    entry = make_entry(hass)
    await setup(hass, entry)
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert {e.unique_id for e in entities} == {
        f"{SERIAL}_{key}"
        for key in (
            *("temperature", "ph", "orp", "conductivity", "salinity"),
            *("battery", "battery_voltage", "last_measurement"),
        )
    }


# --- the company id changes every 194 days ------------------------------------


@pytest.mark.parametrize("change", [START_6B, START_6C], ids=["6A-6B", "6B-6C"])
async def test_company_id_change(
    hass: HomeAssistant,
    proxy: FakeProxy,
    freezer: FrozenDateTimeFactory,
    change: int,
) -> None:
    """The payload under the old id stays in the merged data and must lose."""
    _move_to(freezer, change + 60)
    proxy.hear(stamped(change - 3000, 20.0), name=NAME)
    await setup(hass, make_entry(hass))
    assert value(hass, "temperature") == "20.0"

    proxy.hear(stamped(change + 30, 21.0))
    await settle(hass)
    info = bluetooth.async_last_service_info(hass, MAC1, connectable=False)
    assert info is not None
    assert len(info.manufacturer_data) == 2
    assert value(hass, "temperature") == "21.0"

    proxy.hear(stamped(change + 50, 22.0))
    await settle(hass)
    assert value(hass, "temperature") == "22.0"


async def test_two_old_ids_at_setup(
    hass: HomeAssistant, proxy: FakeProxy, freezer: FrozenDateTimeFactory
) -> None:
    _move_to(freezer, START_6C + 60)
    proxy.hear(stamped(START_6C + 30, 22.0), name=NAME)
    proxy.hear(stamped(START_6A + 30, 20.0))
    proxy.hear(stamped(START_6B + 30, 21.0))
    await setup(hass, make_entry(hass))
    assert value(hass, "temperature") == "22.0"


async def test_another_proxy_with_an_older_payload(
    hass: HomeAssistant, proxy: FakeProxy, second_proxy: FakeProxy
) -> None:
    """A proxy that takes over can still hold an older reading."""
    second_proxy.hear(measured(NOW - 2 * HOUR, 20.0), name=NAME, rssi=-90)
    proxy.hear(measured(NOW - HOUR, 21.0), name=NAME, rssi=-70)
    await setup(hass, make_entry(hass))
    assert value(hass, "temperature") == "21.0"
    for _ in range(12):  # the signal strength is averaged
        second_proxy.hear(measured(NOW - 2 * HOUR, 20.0), rssi=-30)
    await settle(hass)
    info = bluetooth.async_last_service_info(hass, MAC1, connectable=False)
    assert info is not None
    assert info.source == second_proxy.source
    assert value(hass, "temperature") == "21.0"


# --- upgrade from v0.1.0 -------------------------------------------------------


@pytest.mark.parametrize("name", [NAME, None], ids=["name", "no name"])
async def test_entry_from_0_1_0_recovers(
    hass: HomeAssistant, proxy: FakeProxy, name: str | None
) -> None:
    """Values stored by v0.1.0 have no known age, and a Silver stored 65535."""
    entry = make_entry(hass)
    old = {"temperature": 21.5, "conductivity": 65535, "salinity": 44.5}
    registry = er.async_get(hass)
    ids = {
        key: registry.async_get_or_create(
            "sensor", DOMAIN, f"{SERIAL}_{key}", config_entry=entry
        ).entity_id
        for key in old
    }
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(ids[key], str(old[key])),
                {"native_value": old[key], "native_unit_of_measurement": None},
            )
            for key in old
        ],
    )
    await setup(hass, entry)
    for key in old:
        assert value(hass, key) == STATE_UNAVAILABLE

    proxy.hear(SILVER_ISSUE_1, name=name)  # still remembered from before November
    silver = measured(NOW, 24.0)
    proxy.hear((silver[0], silver[1][:18] + "ffff115d640fd08114"))
    await settle(hass)
    assert value(hass, "temperature") == "24.0"
    assert value(hass, "conductivity") == STATE_UNAVAILABLE
    assert entity_id(hass, "temperature") == ids["temperature"]


# --- device clock ----------------------------------------------------------------


async def test_clock_not_set(
    hass: HomeAssistant, proxy: FakeProxy, freezer: FrozenDateTimeFactory
) -> None:
    proxy.hear(SILVER_FORUM, name=NAME)
    await setup(hass, make_entry(hass))
    assert value(hass, "temperature") == "24.21"
    assert value(hass, "last_measurement") == STATE_UNKNOWN

    # Without a device clock the age counts from the first time we got it. The
    # sensor repeats itself all the time, or it would be unavailable for silence.
    async def repeat(advert: Advert, hours: int) -> None:
        for _ in range(6 * hours):
            await proxy.advance(freezer, 10 * MINUTE)
            proxy.hear(advert)
            await settle(hass)

    await repeat(SILVER_FORUM, 5)
    assert value(hass, "temperature") == "24.21"
    proxy.hear(stamped(200000, 25.0))
    await settle(hass)
    await repeat(stamped(200000, 25.0), 5)
    assert value(hass, "temperature") == "25.0"
    await repeat(stamped(200000, 25.0), 1)
    assert value(hass, "temperature") == STATE_UNAVAILABLE


async def test_clock_reset_and_set_again(
    hass: HomeAssistant, proxy: FakeProxy, freezer: FrozenDateTimeFactory
) -> None:
    proxy.hear(measured(NOW - MINUTE, 20.0), name=NAME)
    await setup(hass, make_entry(hass))

    for temperature, timestamp in ((21.0, 7200), (22.0, 10800), (23.0, 30)):
        proxy.hear(stamped(timestamp, temperature))
        await settle(hass)
        assert value(hass, "temperature") == str(temperature)
        assert value(hass, "last_measurement") == STATE_UNKNOWN
        # An unchanged payload comes in again: back to neither of the old ones.
        proxy.hear(None, name=f"{NAME} ")
        await settle(hass)
        assert value(hass, "temperature") == str(temperature)

    freezer.tick(HOUR)
    proxy.hear(measured(NOW + HOUR, 24.0))
    await settle(hass)
    assert value(hass, "temperature") == "24.0"
    proxy.hear(None, name=NAME)
    await settle(hass)
    assert value(hass, "temperature") == "24.0"


@pytest.mark.parametrize(
    ("age", "expected"), [(HOUR, "20.0"), (timedelta(days=30), "21.0")]
)
async def test_setup_with_dated_and_undated_payloads(
    hass: HomeAssistant, proxy: FakeProxy, age: timedelta, expected: str
) -> None:
    """Which one is live is not known: a fresh dated one is, a stale one is not."""
    proxy.hear(measured(NOW - age, 20.0), name=NAME)
    proxy.hear(stamped(7200, 21.0))
    await setup(hass, make_entry(hass))
    assert value(hass, "temperature") == expected


async def test_clock_ahead_does_not_extend_the_age(
    hass: HomeAssistant, proxy: FakeProxy, freezer: FrozenDateTimeFactory
) -> None:
    proxy.hear(measured(NOW + 48 * HOUR), name=NAME)
    await setup(hass, make_entry(hass))
    assert value(hass, "temperature") == "26.15"
    await proxy.advance(freezer, 6 * HOUR)
    assert value(hass, "temperature") == STATE_UNAVAILABLE


# --- age limit -------------------------------------------------------------------


async def test_identical_repeats_go_stale(
    hass: HomeAssistant, proxy: FakeProxy, freezer: FrozenDateTimeFactory
) -> None:
    """Home Assistant does not call back for these, so this needs the timer."""
    advert = measured(NOW)
    proxy.hear(advert, name=NAME)
    await setup(hass, make_entry(hass))
    for _ in range(6 * 12 - 1):
        await proxy.advance(freezer, 5 * MINUTE)
        proxy.hear(advert, name=NAME)
        assert value(hass, "temperature") == "26.15"
    await proxy.advance(freezer, 5 * MINUTE)
    for key in ("temperature", "ph", "orp", "conductivity", "salinity", "battery"):
        assert value(hass, key) == STATE_UNAVAILABLE
    assert value(hass, "last_measurement") == "2026-12-20T12:00:00+00:00"

    proxy.hear(measured(NOW + 6 * HOUR, 20.0))
    await settle(hass)
    assert value(hass, "temperature") == "20.0"
    assert value(hass, "last_measurement") == "2026-12-20T18:00:00+00:00"


async def test_old_reading_at_setup(hass: HomeAssistant, proxy: FakeProxy) -> None:
    proxy.hear(measured(NOW - 7 * HOUR), name=NAME)
    await setup(hass, make_entry(hass))
    assert value(hass, "temperature") == STATE_UNAVAILABLE
    assert value(hass, "last_measurement") == "2026-12-20T05:00:00+00:00"


async def test_silence_goes_unavailable_and_recovers(
    hass: HomeAssistant, proxy: FakeProxy, freezer: FrozenDateTimeFactory
) -> None:
    proxy.hear(measured(NOW), name=NAME)
    await setup(hass, make_entry(hass))
    for _ in range(4):
        await proxy.advance(freezer, 5 * MINUTE + timedelta(seconds=1))
    assert value(hass, "temperature") == STATE_UNAVAILABLE
    proxy.hear(measured(NOW), name=NAME)
    await settle(hass)
    assert value(hass, "temperature") == "26.15"


# --- restart ------------------------------------------------------------------------


@pytest.mark.usefixtures("hass_storage")
@pytest.mark.parametrize(
    "advert", [measured(NOW), stamped(7200)], ids=["dated", "undated"]
)
async def test_restored_reading_keeps_its_age(
    hass: HomeAssistant,
    proxy: FakeProxy,
    freezer: FrozenDateTimeFactory,
    advert: Advert,
) -> None:
    proxy.hear(advert, name=NAME)
    entry = make_entry(hass)
    await setup(hass, entry)
    last_measurement = value(hass, "last_measurement")

    await proxy.advance(freezer, 4 * HOUR)
    await restart(hass, entry)
    assert value(hass, "temperature") == "26.15"
    assert value(hass, "last_measurement") == last_measurement
    await proxy.advance(freezer, 2 * HOUR)
    assert value(hass, "temperature") == STATE_UNAVAILABLE

    await restart(hass, entry)
    assert value(hass, "temperature") == STATE_UNAVAILABLE
    assert value(hass, "last_measurement") == last_measurement


@pytest.mark.usefixtures("hass_storage")
async def test_advert_beats_restored_reading(
    hass: HomeAssistant, proxy: FakeProxy
) -> None:
    proxy.hear(measured(NOW - HOUR, 20.0), name=NAME)
    entry = make_entry(hass)
    await setup(hass, entry)
    await restart(hass, entry)
    assert value(hass, "temperature") == "20.0"
    proxy.hear(measured(NOW, 21.0))
    await settle(hass)
    assert value(hass, "temperature") == "21.0"


async def test_reload_and_unload(hass: HomeAssistant, proxy: FakeProxy) -> None:
    proxy.hear(measured(NOW), name=NAME)
    entry = make_entry(hass)
    await setup(hass, entry)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await settle(hass)
    assert value(hass, "temperature") == "26.15"
    assert await hass.config_entries.async_unload(entry.entry_id)
    proxy.hear(measured(NOW + MINUTE, 20.0), name=NAME)
    await settle(hass)
    assert value(hass, "temperature") == STATE_UNAVAILABLE


# --- address change and several devices -----------------------------------------------


def _device(hass: HomeAssistant, entry_id: str) -> dr.DeviceEntry:
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry_id)
    return device


async def test_address_change(
    hass: HomeAssistant, proxy: FakeProxy, caplog: pytest.LogCaptureFixture
) -> None:
    proxy.hear(measured(NOW - HOUR, 20.0), name=NAME)
    entry = make_entry(hass)
    await setup(hass, entry)
    seen = []
    hass.bus.async_listen(
        EVENT_STATE_CHANGED,
        callback(lambda event: seen.append(event.data["new_state"].state)),
        event_filter=callback(
            lambda data: data["entity_id"] == entity_id(hass, "temperature")
        ),
    )

    # Without the name it is not known whose advert this is.
    proxy.hear(measured(NOW, 21.0), address=MAC2)
    await settle(hass)
    assert value(hass, "temperature") == "20.0"

    proxy.hear(None, name=NAME, address=MAC2)
    await settle(hass)
    assert value(hass, "temperature") == "21.0"
    # And from here on nameless adverts from the new address count.
    proxy.hear(measured(NOW + MINUTE, 22.0), address=MAC2)
    await settle(hass)
    assert seen == ["21.0", "22.0"]  # no reload, so never unavailable

    assert entry.data["address"] == MAC2
    assert _device(hass, entry.entry_id).connections == {("bluetooth", MAC2)}
    assert "has an update listener" not in caplog.text


async def test_setup_drops_old_addresses(hass: HomeAssistant, proxy: FakeProxy) -> None:
    entry = make_entry(hass)
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, SERIAL)},
        connections={("bluetooth", MAC2), ("bluetooth", MAC3)},
    )
    await setup(hass, entry)
    assert _device(hass, entry.entry_id).connections == {("bluetooth", MAC1)}


async def test_device_name_without_an_advertised_name(
    hass: HomeAssistant, proxy: FakeProxy
) -> None:
    """Home Assistant puts the address where the name would be."""
    proxy.hear(measured(NOW))
    entry = make_entry(hass)
    await setup(hass, entry)
    assert value(hass, "temperature") == "26.15"
    assert _device(hass, entry.entry_id).name == NAME


async def test_two_devices(hass: HomeAssistant, proxy: FakeProxy) -> None:
    proxy.hear(measured(NOW, 20.0), name=NAME)
    proxy.hear(measured(NOW, 21.0), name=NAME2, address=MAC2)
    await setup(hass, make_entry(hass))
    await setup(hass, make_entry(hass, MAC2, SERIAL2))
    reported = []
    for event_type in (EVENT_STATE_REPORTED, EVENT_STATE_CHANGED):
        hass.bus.async_listen(
            event_type,
            callback(lambda event: reported.append(event.data["entity_id"])),
            event_filter=callback(lambda data: data["entity_id"].startswith("sensor.")),
        )

    proxy.hear(measured(NOW + MINUTE, 30.0), address=MAC3)
    proxy.hear(measured(NOW + MINUTE, 30.0), name="BC3-ZZ00000000", address=MAC3)
    await settle(hass)
    assert reported == []

    proxy.hear(measured(NOW + MINUTE, 22.0), name=NAME2, address=MAC2)
    await settle(hass)
    assert value(hass, "temperature") == "20.0"
    assert value(hass, "temperature", SERIAL2) == "22.0"


# --- diagnostics -------------------------------------------------------------------------


async def test_diagnostics(
    hass: HomeAssistant, proxy: FakeProxy, hass_client: ClientSessionGenerator
) -> None:
    proxy.hear(SILVER_ISSUE_2B, name=NAME)
    proxy.hear(measured(NOW))
    entry = make_entry(hass)
    await setup(hass, entry)
    data = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert data["last_advert"]["manufacturer_data"] == {
        "0x6B03": measured(NOW)[1],
    }
    assert data["last_advert"]["has_name"] is True
    assert data["last_advert"]["scanner_type"] == "FakeProxy"
    assert data["reading"]["measured_at"] == "2026-12-20T12:00:00+00:00"
    assert data["available"] is True
    for private in (SERIAL, MAC1, proxy.source):
        assert private not in str(data)
