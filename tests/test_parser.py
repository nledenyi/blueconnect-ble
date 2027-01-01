"""Tests for the decoder, with every payload posted so far."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from custom_components.blueconnect_ble.parser import (
    BlueConnectReading,
    decode,
    readings_payloads,
    serial_from_name,
)

from .common import (
    GOLD,
    ISSUE_2_50000,
    SILVER_FORUM,
    SILVER_ISSUE_1,
    SILVER_ISSUE_2A,
    SILVER_ISSUE_2B,
    SILVER_ISSUE_3,
    Advert,
)


@pytest.mark.parametrize(
    ("advert", "expected"),
    [
        (
            GOLD,
            (
                datetime(2026, 7, 9, 20, 51, 24, tzinfo=UTC),
                *(26.15, 8.3, 644, 8207, 4.45, 100, 4.137),
            ),
        ),
        (
            SILVER_ISSUE_1,
            (
                datetime(2026, 8, 1, 16, 50, 45, tzinfo=UTC),
                *(25.91, 7.7, 770, None, None, 100, 4.048),
            ),
        ),
        (
            SILVER_ISSUE_2A,
            (
                datetime(2026, 11, 21, 14, 37, 35, tzinfo=UTC),
                *(39.34, 7.0, 372, None, None, 100, 4.173),
            ),
        ),
        (
            SILVER_ISSUE_2B,
            (
                datetime(2026, 11, 21, 15, 37, 35, tzinfo=UTC),
                *(39.17, 7.0, 356, None, None, 100, 4.173),
            ),
        ),
        (
            # Exactly 50000 uS/cm. Not hidden: a Gold in storage solution really
            # reports more than that, and the app shows the salinity from it.
            ISSUE_2_50000,
            (
                datetime(2026, 11, 30, 16, 20, 36, tzinfo=UTC),
                *(14.8, 7.4, 848, 50000, 42.65, 100, 4.158),
            ),
        ),
        (
            SILVER_ISSUE_3,
            (
                datetime(2026, 12, 16, 9, 57, 10, tzinfo=UTC),
                *(34.59, 8.2, 655, None, None, 59, 3.675),
            ),
        ),
        (
            # The clock of this unit was not set (company id 0x0003).
            SILVER_FORUM,
            (None, 24.21, 7.7, 745, None, None, 100, 4.16),
        ),
    ],
)
def test_published_payloads(advert: Advert, expected: tuple) -> None:
    ((timestamp, payload),) = readings_payloads(
        {advert[0]: bytes.fromhex(advert[1])}
    ).items()
    assert decode(timestamp, payload) == BlueConnectReading(*expected)


@pytest.mark.parametrize(
    ("before", "after", "changes_at"),
    [
        (0x6A03, 0x6B03, datetime(2026, 11, 20, 8, 8, 32, tzinfo=UTC)),
        (0x6B03, 0x6C03, datetime(2027, 6, 2, 12, 28, 48, tzinfo=UTC)),
    ],
)
def test_company_id_is_part_of_the_time(
    before: int, after: int, changes_at: datetime
) -> None:
    first = bytes(18)
    last = b"\xff\xff\xff" + bytes(15)
    change = int(changes_at.timestamp())
    assert list(readings_payloads({before: last, after: first})) == [change - 1, change]


def test_other_manufacturer_data_is_ignored() -> None:
    payload = bytes.fromhex(GOLD[1])
    assert readings_payloads({}) == {}
    assert readings_payloads({0x6A03: payload[:-1], 0x6B03: payload + b"\0"}) == {}
    assert readings_payloads({0x004C: payload, 0x6A04: payload}) == {}


def test_battery_over_100_percent_is_not_a_percentage() -> None:
    payload = bytearray.fromhex(GOLD[1])
    payload[13] = 0xFF
    assert decode(0, bytes(payload)).battery_percent is None


def test_serial_from_name() -> None:
    assert serial_from_name("BC3-AB12345678") == "AB12345678"
    assert serial_from_name(None) is None
    assert serial_from_name("Some Other Device") is None
