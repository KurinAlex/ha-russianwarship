"""Tests for the API client."""

from __future__ import annotations

from datetime import date

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.russianwarship.api import (
    HISTORY_PAGE_SIZE,
    RussianWarshipApiClient,
    RussianWarshipConnectionError,
    RussianWarshipResponseError,
)
from custom_components.russianwarship.const import API_BASE_URL

from .conftest import API_RESPONSE, history_record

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


async def test_get_all_statistics_pages(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test the full history is fetched page by page until a short page."""
    full_page = [history_record(day) for day in range(HISTORY_PAGE_SIZE, 0, -1)]
    aioclient_mock.get(
        f"{API_BASE_URL}/statistics?offset=0&limit={HISTORY_PAGE_SIZE}",
        json={"data": {"records": full_page}},
    )
    aioclient_mock.get(
        f"{API_BASE_URL}/statistics?offset={HISTORY_PAGE_SIZE}"
        f"&limit={HISTORY_PAGE_SIZE}",
        json={"data": {"records": [API_RESPONSE]}},
    )
    client = RussianWarshipApiClient(async_get_clientsession(hass))
    history = await client.async_get_all_statistics()
    assert aioclient_mock.call_count == 2
    assert len(history) == HISTORY_PAGE_SIZE + 1
    assert history[0].date == date(2026, 10, 23)
    assert history[-1].date == date(2026, 12, 12)


@pytest.mark.parametrize(
    "payload", [{"data": {}}, {"data": {"records": [{"date": "2026-12-12"}]}}]
)
async def test_get_statistics_invalid_payload(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, payload: object
) -> None:
    """Test malformed history pages raise response errors."""
    aioclient_mock.get(
        f"{API_BASE_URL}/statistics?offset=0&limit={HISTORY_PAGE_SIZE}", json=payload
    )
    session = async_get_clientsession(hass)
    with pytest.raises(RussianWarshipResponseError):
        await RussianWarshipApiClient(session).async_get_statistics()
