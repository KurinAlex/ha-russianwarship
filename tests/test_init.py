"""Tests for setup, polling and sensors."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ATTRIBUTION, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.russianwarship.api import (
    RussianWarshipConnectionError,
    WarStatistics,
)
from custom_components.russianwarship.const import (
    ATTRIBUTION,
    STAT_KEYS,
    UPDATE_INTERVAL,
)
from custom_components.russianwarship.diagnostics import (
    async_get_config_entry_diagnostics,
)


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_and_unload(
    hass: HomeAssistant, mock_api: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Test the entry is set up and unloaded."""
    await _setup(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_retry(
    hass: HomeAssistant, mock_api: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Test setup is retried when the API is unavailable."""
    mock_api.side_effect = RussianWarshipConnectionError
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_sensors(
    hass: HomeAssistant,
    mock_api: AsyncMock,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test all sensors are created with the expected values."""
    await _setup(hass, mock_config_entry)

    entries = er.async_entries_for_config_entry(
        entity_registry, mock_config_entry.entry_id
    )
    assert len(entries) == 2 + 2 * len(STAT_KEYS)

    state = hass.states.get("sensor.russianwarship_rip_tanks")
    assert state.state == "12552"
    assert state.attributes["state_class"] == "total"
    assert state.attributes[ATTR_ATTRIBUTION] == ATTRIBUTION

    state = hass.states.get("sensor.russianwarship_rip_personnel_daily_increase")
    assert state.state == "1645"
    assert state.attributes["state_class"] == "measurement"

    assert hass.states.get("sensor.russianwarship_rip_war_day").state == "1753"
    assert (
        hass.states.get("sensor.russianwarship_rip_report_date").state == "2026-12-12"
    )


async def test_hourly_polling(
    hass: HomeAssistant,
    mock_api: AsyncMock,
    mock_config_entry: MockConfigEntry,
    statistics: WarStatistics,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test new daily data is picked up by the hourly poll, and errors recover."""
    await _setup(hass, mock_config_entry)
    assert mock_api.call_count == 1

    # Next hour: API failure -> entities unavailable.
    mock_api.side_effect = RussianWarshipConnectionError
    freezer.tick(UPDATE_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_api.call_count == 2
    assert hass.states.get("sensor.russianwarship_rip_tanks").state == STATE_UNAVAILABLE

    # Next hour: new day's figures published.
    mock_api.side_effect = None
    mock_api.return_value = replace(
        statistics,
        date=date(2026, 12, 13),
        day=1754,
        stats={**statistics.stats, "tanks": 12555},
        increase={**statistics.increase, "tanks": 3},
    )
    freezer.tick(UPDATE_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_api.call_count == 3
    assert hass.states.get("sensor.russianwarship_rip_tanks").state == "12555"
    assert (
        hass.states.get("sensor.russianwarship_rip_tanks_daily_increase").state == "3"
    )
    assert hass.states.get("sensor.russianwarship_rip_war_day").state == "1754"


async def test_diagnostics(
    hass: HomeAssistant, mock_api: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Test diagnostics output."""
    await _setup(hass, mock_config_entry)
    diag = await async_get_config_entry_diagnostics(hass, mock_config_entry)
    assert diag["last_update_success"] is True
    assert diag["data"]["date"] == "2026-12-12"
    assert diag["data"]["stats"]["tanks"] == 12552
