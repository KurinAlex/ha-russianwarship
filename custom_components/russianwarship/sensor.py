"""Sensor platform for the RussianWarship.rip integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import WarStatistics
from .const import ATTRIBUTION, DOMAIN, STAT_KEYS, WEBSITE_URL
from .coordinator import RussianWarshipConfigEntry, RussianWarshipCoordinator

# Coordinator-based platform: no per-entity polling, no update limits needed.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class RussianWarshipSensorEntityDescription(SensorEntityDescription):
    """Describes a RussianWarship.rip sensor."""

    value_fn: Callable[[WarStatistics], int | date | None]


def _total_description(key: str) -> RussianWarshipSensorEntityDescription:
    """Cumulative losses since the start of the full-scale invasion."""
    return RussianWarshipSensorEntityDescription(
        key=key,
        translation_key=key,
        # "total" rather than "total_increasing": the figures only grow, but a
        # rare downward correction must not be interpreted as a meter reset.
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda data: data.stats.get(key),
    )


def _increase_description(key: str) -> RussianWarshipSensorEntityDescription:
    """Losses reported for the latest day."""
    return RussianWarshipSensorEntityDescription(
        key=f"{key}_increase",
        translation_key=f"{key}_increase",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.increase.get(key),
    )


SENSOR_DESCRIPTIONS: tuple[RussianWarshipSensorEntityDescription, ...] = (
    RussianWarshipSensorEntityDescription(
        key="day",
        translation_key="day",
        # A state class gives the sensor long-term statistics, which the
        # history backfill fills in for every day of the war.
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.day,
    ),
    RussianWarshipSensorEntityDescription(
        key="date",
        translation_key="date",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda data: data.date,
    ),
    *(_total_description(key) for key in STAT_KEYS),
    *(_increase_description(key) for key in STAT_KEYS),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RussianWarshipConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up RussianWarship.rip sensors from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        RussianWarshipSensor(coordinator, description)
        for description in SENSOR_DESCRIPTIONS
    )


class RussianWarshipSensor(CoordinatorEntity[RussianWarshipCoordinator], SensorEntity):
    """A sensor exposing one value from /statistics/latest."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    entity_description: RussianWarshipSensorEntityDescription

    def __init__(
        self,
        coordinator: RussianWarshipCoordinator,
        description: RussianWarshipSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="RussianWarship.rip",
            manufacturer="russianwarship.rip",
            model="Russian losses statistics",
            configuration_url=WEBSITE_URL,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> int | date | None:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)
