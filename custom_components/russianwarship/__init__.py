"""The RussianWarship.rip integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .coordinator import RussianWarshipConfigEntry, RussianWarshipCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(
    hass: HomeAssistant, entry: RussianWarshipConfigEntry
) -> bool:
    """Set up RussianWarship.rip from a config entry."""
    coordinator = RussianWarshipCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if "recorder" in hass.config.components:
        # Imported lazily: the recorder is an optional (after-)dependency.
        from .backfill import async_backfill_statistics

        # Runs in the background (cancelled on unload) so setup is not held
        # up by the ~35 paged API requests the full history takes.
        entry.async_create_background_task(
            hass,
            async_backfill_statistics(hass, entry),
            f"{DOMAIN} statistics backfill",
        )
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: RussianWarshipConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
