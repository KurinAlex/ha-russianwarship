"""Tests for the API client."""

from __future__ import annotations

from datetime import date

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.russianwarship.api import (
    RussianWarshipApiClient,
    RussianWarshipConnectionError,
    RussianWarshipResponseError,
)
from custom_components.russianwarship.const import API_BASE_URL

from .conftest import API_RESPONSE

URL = f"{API_BASE_URL}/statistics/latest"


async def test_get_latest(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test parsing a valid response."""
    aioclient_mock.get(URL, json={"message": "ok", "data": API_RESPONSE})
    client = RussianWarshipApiClient(async_get_clientsession(hass))
    result = await client.async_get_latest_statistics()
    assert result.date == date(2026, 12, 12)
    assert result.day == 1753
    assert result.war_status == "in_progress"
    assert result.stats["tanks"] == 12552
    assert result.increase["personnel_units"] == 1645


async def test_http_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test HTTP errors are mapped to connection errors."""
    aioclient_mock.get(URL, status=500)
    session = async_get_clientsession(hass)
    with pytest.raises(RussianWarshipConnectionError):
        await RussianWarshipApiClient(session).async_get_latest_statistics()


async def test_timeout(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test timeouts are mapped to connection errors."""
    aioclient_mock.get(URL, exc=TimeoutError)
    session = async_get_clientsession(hass)
    with pytest.raises(RussianWarshipConnectionError):
        await RussianWarshipApiClient(session).async_get_latest_statistics()


@pytest.mark.parametrize(
    "payload",
    [
        {"message": "ok"},
        {"data": {"date": "2026-12-12"}},
        {"data": {**API_RESPONSE, "date": "not-a-date"}},
        ["unexpected"],
    ],
)
async def test_invalid_payload(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, payload: object
) -> None:
    """Test malformed payloads raise response errors."""
    aioclient_mock.get(URL, json=payload)
    session = async_get_clientsession(hass)
    with pytest.raises(RussianWarshipResponseError):
        await RussianWarshipApiClient(session).async_get_latest_statistics()
