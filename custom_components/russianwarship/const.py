"""Constants for the RussianWarship.rip integration."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Final

DOMAIN: Final = "russianwarship"
LOGGER = logging.getLogger(__package__)

API_BASE_URL: Final = "https://russianwarship.rip/api/v2"
WEBSITE_URL: Final = "https://russianwarship.rip"
ATTRIBUTION: Final = (
    "Data provided by russianwarship.rip (General Staff of the Armed Forces of Ukraine)"
)

# The General Staff publishes figures once a day, but the time of
# publication varies. Poll hourly so new daily data is picked up promptly.
UPDATE_INTERVAL: Final = timedelta(hours=1)

# Keys of the "stats" / "increase" objects returned by /statistics/latest.
STAT_KEYS: Final = (
    "personnel_units",
    "tanks",
    "armoured_fighting_vehicles",
    "artillery_systems",
    "mlrs",
    "aa_warfare_systems",
    "planes",
    "helicopters",
    "vehicles_fuel_tanks",
    "warships_cutters",
    "cruise_missiles",
    "uav_systems",
    "special_military_equip",
    "atgm_srbm_systems",
    "submarines",
)
