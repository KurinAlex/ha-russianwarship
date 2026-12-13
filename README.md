# ha-russianwarship

A Home Assistant custom integration that shows statistics of Russian losses in the war against Ukraine. The figures are published every day by the General Staff of the Armed Forces of Ukraine and served by the [russianwarship.rip API](https://russianwarship.rip/api-documentation/v2) (`/statistics/latest`).

## Entities

One service device, **RussianWarship.rip**, with 32 sensors:

| Sensor | Example entity ID | State class |
| --- | --- | --- |
| Total losses, one per category (15) | `sensor.russianwarship_rip_tanks` | `total` |
| Losses reported for the latest day, one per category (15) | `sensor.russianwarship_rip_tanks_daily_increase` | `measurement` |
| War day | `sensor.russianwarship_rip_war_day` | `measurement` |
| Report date (the day the figures are for) | `sensor.russianwarship_rip_report_date` | – (`date` device class) |

The categories are personnel, tanks, armoured fighting vehicles, artillery systems, MLRS, anti-aircraft warfare systems, planes, helicopters, vehicles and fuel tanks, warships and cutters, cruise missiles, UAV systems, special military equipment, ATGM/SRBM systems and submarines.

Entity names are translated into English and Ukrainian.

## Update schedule

New figures come out once a day, but the publication time varies. The integration polls the API **every hour**, so a new day's figures appear within an hour of publication. Entity states are written only when the data changes. Until the new day's report is out, the sensors keep the previous day's figures, and **Report date** shows which day they are for.

To refresh on demand, call the `homeassistant.update_entity` action on any of the sensors.

## Historical data

When the integration is set up, it loads every daily report since the start of the full-scale invasion from the `/statistics` endpoint (about 35 paged requests) and imports them into the long-term statistics of every sensor except **Report date**, which has no statistics. History graphs and statistics cards therefore go back to February 2022 right away, with one data point per day.

- The import runs in the background after setup and needs the [recorder](https://www.home-assistant.io/integrations/recorder/) (part of `default_config`). Without the recorder, it is skipped.
- Each report is stored at local midnight of its date. The current hour and later are left to the recorder, which records them from the sensors as usual.
- For the total sensors, the imported running sum is aligned with the one the recorder keeps, so the *change* shown by statistics cards has no jump where the history meets the recorded data.
- The import is done once. When Home Assistant restarts or the integration reloads, it only checks (with one request) that the history is in place. If the import failed, for example because the API was unreachable, it is retried at the next setup.
- Disabled sensors are skipped. If you enable one later, reload the integration to backfill it.

## Installation

### HACS (custom repository)

1. In HACS, open **⋮ → Custom repositories** and add this repository's URL with the category **Integration**.
2. Install **RussianWarship.rip** and restart Home Assistant.

### Manual

Copy `custom_components/russianwarship` into `<config>/custom_components/` and restart Home Assistant.

### Setup

Go to **Settings → Devices & services → Add integration** and search for **RussianWarship.rip**. No configuration is needed, and only one instance can be added.

Requires Home Assistant 2025.11 or newer.

## Development

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements_test.txt
.venv/bin/python -m pytest
```
