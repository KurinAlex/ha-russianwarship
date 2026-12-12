"""Diagnostics support for the RussianWarship.rip integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import RussianWarshipConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: RussianWarshipConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry (no secrets are involved)."""
    coordinator = entry.runtime_data
    data = coordinator.data
    return {
        "last_update_success": coordinator.last_update_success,
        "update_interval": str(coordinator.update_interval),
        "data": None
        if data is None
        else {**asdict(data), "date": data.date.isoformat()},
    }
