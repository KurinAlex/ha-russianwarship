"""DataUpdateCoordinator for the RussianWarship.rip integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import RussianWarshipApiClient, RussianWarshipError, WarStatistics
from .const import DOMAIN, LOGGER, UPDATE_INTERVAL

type RussianWarshipConfigEntry = ConfigEntry[RussianWarshipCoordinator]


class RussianWarshipCoordinator(DataUpdateCoordinator[WarStatistics]):
    """Poll /statistics/latest hourly and expose the latest daily figures."""

    config_entry: RussianWarshipConfigEntry

    def __init__(
        self, hass: HomeAssistant, config_entry: RussianWarshipConfigEntry
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
            # Entities only need a state write when the figures actually
            # change (i.e. once a day), not after every hourly poll.
            always_update=False,
        )
        self.client = RussianWarshipApiClient(async_get_clientsession(hass))

    async def _async_update_data(self) -> WarStatistics:
        """Fetch the latest statistics."""
        try:
            data = await self.client.async_get_latest_statistics()
        except RussianWarshipError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        if self.data is not None and data.date != self.data.date:
            LOGGER.debug("New daily statistics available for %s", data.date)
        return data
