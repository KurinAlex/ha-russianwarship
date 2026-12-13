"""Minimal async client for the russianwarship.rip API (v2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import aiohttp

from .const import API_BASE_URL

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)

# The largest page /statistics accepts ("The limit may not be greater than 50").
HISTORY_PAGE_SIZE = 50


class RussianWarshipError(Exception):
    """Base error for the russianwarship.rip API."""


class RussianWarshipConnectionError(RussianWarshipError):
    """Error communicating with the API."""


class RussianWarshipResponseError(RussianWarshipError):
    """The API returned an unexpected response."""


@dataclass(frozen=True, slots=True)
class WarStatistics:
    """Statistics for a single day, as returned by /statistics/latest."""

    date: date
    day: int
    resource: str | None
    war_status: str | None
    stats: dict[str, int]
    increase: dict[str, int]

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> WarStatistics:
        """Build an instance from the API ``data`` object."""
        try:
            return cls(
                date=date.fromisoformat(data["date"]),
                day=int(data["day"]),
                resource=data.get("resource"),
                war_status=(data.get("war_status") or {}).get("alias"),
                stats={k: int(v) for k, v in data["stats"].items() if v is not None},
                increase={
                    k: int(v) for k, v in data["increase"].items() if v is not None
                },
            )
        except (KeyError, TypeError, ValueError, AttributeError) as err:
            raise RussianWarshipResponseError(
                f"Unexpected API response: {err}"
            ) from err


class RussianWarshipApiClient:
    """Client for the russianwarship.rip API."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Initialize the client with a shared aiohttp session."""
        self._session = session

    async def _get(self, path: str) -> dict[str, Any]:
        url = f"{API_BASE_URL}{path}"
        try:
            async with self._session.get(
                url,
                timeout=REQUEST_TIMEOUT,
                headers={"Accept": "application/json"},
            ) as response:
                response.raise_for_status()
                payload = await response.json()
        except TimeoutError as err:
            raise RussianWarshipConnectionError(
                f"Timeout while requesting {url}"
            ) from err
        except aiohttp.ContentTypeError as err:
            raise RussianWarshipResponseError(f"Non-JSON response from {url}") from err
        except aiohttp.ClientError as err:
            raise RussianWarshipConnectionError(
                f"Error requesting {url}: {err}"
            ) from err

        if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
            raise RussianWarshipResponseError(f"Unexpected payload from {url}")
        return payload["data"]

    async def async_get_latest_statistics(self) -> WarStatistics:
        """Fetch the latest daily statistics."""
        return WarStatistics.from_api(await self._get("/statistics/latest"))

    async def async_get_statistics(
        self, offset: int = 0, limit: int = HISTORY_PAGE_SIZE
    ) -> list[WarStatistics]:
        """Fetch one page of daily statistics, oldest first."""
        data = await self._get(f"/statistics?offset={offset}&limit={limit}")
        records = data.get("records")
        if not isinstance(records, list):
            raise RussianWarshipResponseError("Unexpected payload: no records list")
        return [WarStatistics.from_api(record) for record in records]

    async def async_get_all_statistics(self) -> list[WarStatistics]:
        """Fetch the daily statistics for every day of the war, oldest first."""
        history: list[WarStatistics] = []
        while True:
            page = await self.async_get_statistics(len(history))
            history.extend(page)
            # The last page is the one that is not full; its "next_url"
            # points back to itself, so the page size is the only signal.
            if len(page) < HISTORY_PAGE_SIZE:
                return history
