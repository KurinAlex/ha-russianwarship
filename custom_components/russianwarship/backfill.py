"""Backfill the sensors' long-term statistics with the whole history of the war.

The recorder only keeps what it has seen since the entities were created. On
setup, the daily figures for every earlier day are imported into each numeric
sensor's own long-term statistics (statistic ID = entity ID), one hourly row
per report at the start of the report's local day, so history graphs and
statistics cards reach back to the start of the full-scale invasion.

The import is idempotent: rows are only written for hours before the earliest
statistics the recorder already has for an entity, so a restart after a
completed backfill only costs one API request and one database query.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.recorder import DOMAIN as RECORDER_DOMAIN
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    StatisticsRow,
    async_import_statistics,
    statistics_during_period,
)
from homeassistant.components.sensor import SensorStateClass
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .api import RussianWarshipError, WarStatistics
from .const import DOMAIN, LOGGER
from .coordinator import RussianWarshipConfigEntry
from .sensor import SENSOR_DESCRIPTIONS, RussianWarshipSensorEntityDescription


def report_start(report_date: date) -> datetime:
    """Return the hour (UTC) a daily report is stored at: its local midnight.

    Statistics rows must start on the hour, so in time zones with a
    non-whole-hour offset the row moves to the next hour, which is still on
    the report's local day.
    """
    start = dt_util.as_utc(dt_util.start_of_local_day(report_date))
    if start.minute or start.second or start.microsecond:
        start = start.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return start


def _targets(
    hass: HomeAssistant, entry: RussianWarshipConfigEntry
) -> dict[str, RussianWarshipSensorEntityDescription]:
    """Map the statistic ID of every enabled sensor with statistics to its description."""
    registry = er.async_get(hass)
    targets: dict[str, RussianWarshipSensorEntityDescription] = {}
    for description in SENSOR_DESCRIPTIONS:
        if description.state_class is None:
            continue  # No long-term statistics (e.g. the report date).
        entity_id = registry.async_get_entity_id(
            Platform.SENSOR, DOMAIN, f"{entry.entry_id}_{description.key}"
        )
        if entity_id is None:
            continue
        registry_entry = registry.async_get(entity_id)
        if registry_entry is None or registry_entry.disabled:
            continue
        targets[entity_id] = description
    return targets


def _earliest_rows(
    hass: HomeAssistant, start: datetime, statistic_ids: set[str]
) -> dict[str, StatisticsRow]:
    """Return the earliest long- or short-term statistics row per statistic ID."""
    earliest: dict[str, StatisticsRow] = {}
    for period in ("hour", "5minute"):
        found = statistics_during_period(
            hass, start, None, statistic_ids, period, None, {"state", "sum"}
        )
        for statistic_id, rows in found.items():
            if rows and (
                statistic_id not in earliest
                or rows[0]["start"] < earliest[statistic_id]["start"]
            ):
                earliest[statistic_id] = rows[0]
    return earliest


def _as_float(value: int | date | None) -> float | None:
    return float(value) if isinstance(value, int) else None


def _build_statistics(
    description: RussianWarshipSensorEntityDescription,
    history: list[WarStatistics],
    cutoff: datetime,
    anchor: StatisticsRow | None,
    current: float | None,
) -> list[StatisticData]:
    """Build the statistics rows to import for one sensor.

    For "total" sensors the recorder keeps a running ``sum``. When it compiles
    an entity for the first time it starts that sum at 0 at the entity's
    value, and afterwards continues it from its latest row. Imported sums are
    therefore offset to meet the earliest existing row (or, when there is
    none yet, the current value at sum 0), so the series has no jump where the
    imported history meets the recorded data.
    """
    rows: list[StatisticData] = []
    is_sum = description.state_class is SensorStateClass.TOTAL
    offset = 0.0
    if is_sum:
        if anchor is not None and anchor.get("state") is not None:
            offset = (anchor.get("sum") or 0.0) - anchor["state"]
        elif current is not None:
            offset = -current
        else:
            return rows

    for record in history:
        start = report_start(record.date)
        if start >= cutoff:
            continue
        if (value := _as_float(description.value_fn(record))) is None:
            continue
        if is_sum:
            rows.append(StatisticData(start=start, state=value, sum=value + offset))
        else:
            rows.append(StatisticData(start=start, mean=value, min=value, max=value))
    return rows


async def async_backfill_statistics(
    hass: HomeAssistant, entry: RussianWarshipConfigEntry
) -> None:
    """Import the full history of daily reports into the sensors' statistics."""
    coordinator = entry.runtime_data
    targets = _targets(hass, entry)
    if not targets:
        return

    recorder = get_instance(hass)
    if not await recorder.async_db_ready:
        return

    try:
        first_page = await coordinator.client.async_get_statistics()
    except RussianWarshipError as err:
        LOGGER.warning("Could not backfill historical statistics: %s", err)
        return
    if not first_page:
        return

    # An entity whose statistics already reach back to the first report with
    # a value for it has been backfilled before.
    first_start = report_start(first_page[0].date)
    oldest: dict[str, datetime] = {}
    for statistic_id, description in targets.items():
        oldest[statistic_id] = next(
            (
                report_start(record.date)
                for record in first_page
                if description.value_fn(record) is not None
            ),
            report_start(first_page[-1].date),
        )
    existing = await recorder.async_add_executor_job(
        statistics_during_period,
        hass,
        first_start,
        max(oldest.values()) + timedelta(hours=1),
        set(targets),
        "hour",
        None,
        {"state"},
    )
    pending = {
        statistic_id: description
        for statistic_id, description in targets.items()
        if not (rows := existing.get(statistic_id))
        or dt_util.utc_from_timestamp(rows[0]["start"]) > oldest[statistic_id]
    }
    if not pending:
        LOGGER.debug("Historical statistics are already backfilled")
        return

    try:
        history = await coordinator.client.async_get_all_statistics()
    except RussianWarshipError as err:
        LOGGER.warning("Could not backfill historical statistics: %s", err)
        return

    earliest = await recorder.async_add_executor_job(
        _earliest_rows, hass, first_start, set(pending)
    )
    # The recorder compiles the current hour itself from the entity's state.
    current_hour = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)

    imported = 0
    for statistic_id, description in pending.items():
        anchor = earliest.get(statistic_id)
        cutoff = current_hour
        if anchor is not None:
            cutoff = min(cutoff, dt_util.utc_from_timestamp(anchor["start"]))
        current = _as_float(description.value_fn(coordinator.data))
        rows = _build_statistics(description, history, cutoff, anchor, current)
        if not rows:
            continue

        is_sum = description.state_class is SensorStateClass.TOTAL
        metadata = StatisticMetaData(
            mean_type=StatisticMeanType.NONE
            if is_sum
            else StatisticMeanType.ARITHMETIC,
            has_sum=is_sum,
            name=None,
            source=RECORDER_DOMAIN,
            statistic_id=statistic_id,
            unit_class=None,
            unit_of_measurement=None,
        )
        async_import_statistics(hass, metadata, rows)
        imported += 1

    LOGGER.info(
        "Backfilled statistics for %d entities with %d days of history",
        imported,
        len(history),
    )
