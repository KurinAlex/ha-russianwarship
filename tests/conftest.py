"""Fixtures for RussianWarship.rip tests."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.russianwarship.api import WarStatistics
from custom_components.russianwarship.const import DOMAIN

API_RESPONSE: dict[str, Any] = {
    "date": "2026-12-12",
    "day": 1753,
    "resource": "https://www.facebook.com/GeneralStaff.ua/posts/example",
    "war_status": {"code": 1, "alias": "in_progress"},
    "stats": {
        "personnel_units": 1682559,
        "tanks": 12552,
        "armoured_fighting_vehicles": 26212,
        "artillery_systems": 53549,
        "mlrs": 2346,
        "aa_warfare_systems": 1808,
        "planes": 457,
        "helicopters": 356,
        "vehicles_fuel_tanks": 189034,
        "warships_cutters": 36,
        "cruise_missiles": 5360,
        "uav_systems": 641484,
        "special_military_equip": 5015,
        "atgm_srbm_systems": 3354,
        "submarines": 2,
    },
    "increase": {
        "personnel_units": 1645,
        "tanks": 2,
        "armoured_fighting_vehicles": 24,
        "artillery_systems": 30,
        "mlrs": 1,
        "aa_warfare_systems": 1,
        "planes": 0,
        "helicopters": 0,
        "vehicles_fuel_tanks": 365,
        "warships_cutters": 0,
        "cruise_missiles": 34,
        "uav_systems": 1147,
        "special_military_equip": 4,
        "atgm_srbm_systems": 6,
        "submarines": 0,
    },
}


def history_record(day_offset: int, **stats: int) -> dict[str, Any]:
    """Return an API record ``day_offset`` days before API_RESPONSE.

    ``stats`` overrides totals; each daily increase is set to the same value
    so records are easy to tell apart.
    """
    report_date = date.fromisoformat(API_RESPONSE["date"]) - timedelta(days=day_offset)
    return {
        **API_RESPONSE,
        "date": report_date.isoformat(),
        "day": API_RESPONSE["day"] - day_offset,
        "stats": {**API_RESPONSE["stats"], **stats},
        "increase": {
            **API_RESPONSE["increase"],
            **{key: day_offset for key in API_RESPONSE["increase"]},
        },
    }


# Three daily reports, oldest first; the last one is API_RESPONSE itself.
HISTORY_RESPONSE: list[dict[str, Any]] = [
    history_record(2, tanks=12540),
    history_record(1, tanks=12550),
    API_RESPONSE,
]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading custom integrations in all tests."""


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a config entry."""
    return MockConfigEntry(domain=DOMAIN, title="RussianWarship.rip", data={})


@pytest.fixture
def statistics() -> WarStatistics:
    """Return parsed statistics."""
    return WarStatistics.from_api(API_RESPONSE)


@pytest.fixture
def mock_api(statistics: WarStatistics) -> Generator[Any]:
    """Patch the API client used by the integration and the config flow."""
    with patch(
        "custom_components.russianwarship.api.RussianWarshipApiClient."
        "async_get_latest_statistics",
        return_value=statistics,
    ) as mock:
        yield mock


@pytest.fixture
def mock_history() -> Generator[Any]:
    """Patch the paged history endpoint to serve HISTORY_RESPONSE."""
    records = [WarStatistics.from_api(record) for record in HISTORY_RESPONSE]

    async def _page(offset: int = 0, limit: int = 50) -> list[WarStatistics]:
        return records[offset : offset + limit]

    with patch(
        "custom_components.russianwarship.api.RussianWarshipApiClient."
        "async_get_statistics",
        side_effect=_page,
    ) as mock:
        yield mock
