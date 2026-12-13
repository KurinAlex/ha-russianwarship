"""Tests for backfilling long-term statistics with the history of the war."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder import Recorder, get_instance
from homeassistant.components.recorder.models import (
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_import_statistics,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
    do_adhoc_statistics,
)

from custom_components.russianwarship.api import RussianWarshipConnectionError
from custom_components.russianwarship.const import DOMAIN, STAT_KEYS

TANKS = "sensor.russianwarship_rip_tanks"
TANKS_INCREASE = "sensor.russianwarship_rip_tanks_daily_increase"
WAR_DAY = "sensor.russianwarship_rip_war_day"
REPORT_DATE = "sensor.russianwarship_rip_report_date"

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
# Local (US/Pacific, the test time zone) midnight of Dec 10, 11 and 12.
REPORT_STARTS = [datetime(2026, 12, day, 8, 0, tzinfo=UTC) for day in (10, 11, 12)]


@pytest.fixture
def mock_recorder_before_hass(async_test_recorder: Any) -> None:
    """Prepare the recorder before hass, which an autouse fixture creates early."""


@pytest.fixture(autouse=True)
def frozen_time(freezer: FrozenDateTimeFactory) -> FrozenDateTimeFactory:
    """Freeze time the day after the latest report."""
    freezer.move_to(NOW)
    return freezer


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Set up the entry (adding it first if needed) and wait for the backfill."""
    if hass.config_entries.async_get_entry(entry.entry_id) is None:
        entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    await async_wait_recording_done(hass)


async def _statistics(
    hass: HomeAssistant, *statistic_ids: str
) -> dict[str, list[dict[str, Any]]]:
    return await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        datetime(2022, 1, 1, tzinfo=UTC),
        None,
        set(statistic_ids),
        "hour",
        None,
        {"state", "sum", "mean", "min", "max"},
    )


def _starts(rows: list[dict[str, Any]]) -> list[datetime]:
    return [datetime.fromtimestamp(row["start"], UTC) for row in rows]


async def test_backfill(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_api: AsyncMock,
    mock_history: AsyncMock,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test every numeric sensor gets one statistics row per past report."""
    await _setup(hass, mock_config_entry)

    entity_ids = {
        entry.entity_id
        for entry in er.async_entries_for_config_entry(
            entity_registry, mock_config_entry.entry_id
        )
    }
    stats = await _statistics(hass, *entity_ids)
    # All sensors but the report date: war day, totals and daily increases.
    assert set(stats) == entity_ids - {REPORT_DATE}
    assert len(stats) == 1 + 2 * len(STAT_KEYS)

    tanks = stats[TANKS]
    assert _starts(tanks) == REPORT_STARTS
    assert [row["state"] for row in tanks] == [12540, 12550, 12552]
    # The sum ends at 0 at the current value, where the recorder starts it.
    assert [row["sum"] for row in tanks] == [-12, -2, 0]

    increase = stats[TANKS_INCREASE]
    assert _starts(increase) == REPORT_STARTS
    assert [row["mean"] for row in increase] == [2, 1, 2]
    assert [row["min"] for row in increase] == [2, 1, 2]
    assert [row["max"] for row in increase] == [2, 1, 2]

    assert [row["mean"] for row in stats[WAR_DAY]] == [1751, 1752, 1753]


async def test_backfill_meets_recorded_statistics(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_api: AsyncMock,
    mock_history: AsyncMock,
    mock_config_entry: MockConfigEntry,
    frozen_time: FrozenDateTimeFactory,
) -> None:
    """Test the recorder's own statistics continue the imported sum seamlessly."""
    await _setup(hass, mock_config_entry)

    frozen_time.move_to(NOW + timedelta(hours=1, seconds=5))
    do_adhoc_statistics(hass, start=NOW + timedelta(minutes=55))
    await async_wait_recording_done(hass)

    tanks = (await _statistics(hass, TANKS))[TANKS]
    assert _starts(tanks) == [*REPORT_STARTS, NOW]
    assert [row["state"] for row in tanks] == [12540, 12550, 12552, 12552]
    assert [row["sum"] for row in tanks] == [-12, -2, 0, 0]


async def test_backfill_before_existing_statistics(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_api: AsyncMock,
    mock_history: AsyncMock,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test only older history is imported, joined to the existing sum."""
    mock_config_entry.add_to_hass(hass)
    entity_registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{mock_config_entry.entry_id}_tanks",
        suggested_object_id="russianwarship_rip_tanks",
        config_entry=mock_config_entry,
    )
    async_import_statistics(
        hass,
        StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            name=None,
            source="recorder",
            statistic_id=TANKS,
            unit_class=None,
            unit_of_measurement=None,
        ),
        [{"start": REPORT_STARTS[2], "state": 12552, "sum": 100}],
    )
    await async_wait_recording_done(hass)

    await _setup(hass, mock_config_entry)

    tanks = (await _statistics(hass, TANKS))[TANKS]
    assert _starts(tanks) == REPORT_STARTS
    assert [row["state"] for row in tanks] == [12540, 12550, 12552]
    assert [row["sum"] for row in tanks] == [88, 98, 100]


async def test_backfill_runs_once(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_api: AsyncMock,
    mock_history: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a reload after a completed backfill only checks the first page."""
    await _setup(hass, mock_config_entry)
    # First page to check, then the full history (here a single page).
    assert mock_history.call_count == 2

    assert await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    await async_wait_recording_done(hass)
    assert mock_history.call_count == 3

    tanks = (await _statistics(hass, TANKS))[TANKS]
    assert [row["sum"] for row in tanks] == [-12, -2, 0]


async def test_backfill_api_error(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_api: AsyncMock,
    mock_history: AsyncMock,
    mock_config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test a failed backfill leaves setup working and is retried next time."""
    mock_history.side_effect = RussianWarshipConnectionError("boom")
    await _setup(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert "Could not backfill historical statistics: boom" in caplog.text
    assert await _statistics(hass, TANKS) == {}


async def test_no_backfill_without_recorder(
    hass: HomeAssistant,
    mock_api: AsyncMock,
    mock_history: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test nothing is fetched when the recorder is not set up."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    mock_history.assert_not_called()
