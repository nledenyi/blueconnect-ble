"""Fixtures: Home Assistant's real Bluetooth manager, fed by a fake proxy."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import frame

from .common import NOW, FakeProxy


@pytest.fixture(autouse=True)
def frozen_now(freezer: FrozenDateTimeFactory) -> None:
    """Start every test at the same moment, shortly after the sample readings."""
    freezer.move_to(NOW)


@pytest.fixture
async def proxy(
    hass: HomeAssistant, frozen_now: None, enable_bluetooth: None
) -> AsyncGenerator[FakeProxy]:
    """Return a Bluetooth proxy that hears what a test tells it to."""
    # Home Assistant reports the misuse of an API only once per process.
    frame._REPORTED_INTEGRATIONS.clear()
    fake = FakeProxy(hass, "AA:BB:CC:DD:EE:01")
    yield fake
    fake.remove()


@pytest.fixture
async def second_proxy(
    hass: HomeAssistant, proxy: FakeProxy
) -> AsyncGenerator[FakeProxy]:
    """Return another Bluetooth proxy in the same house."""
    fake = FakeProxy(hass, "AA:BB:CC:DD:EE:02")
    yield fake
    fake.remove()
