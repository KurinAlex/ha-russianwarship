# ha-russianwarship

A Home Assistant custom integration that shows statistics of Russian losses in the war against Ukraine. The figures are published every day by the General Staff of the Armed Forces of Ukraine and served by the [russianwarship.rip API](https://russianwarship.rip/api-documentation/v2) (`/statistics/latest`).

## Entities

One service device, **RussianWarship.rip**, with 32 sensors:

| Sensor | Example entity ID | State class |
| --- | --- | --- |
| Total losses, one per category (15) | `sensor.russianwarship_rip_tanks` | `total` |
| Losses reported for the latest day, one per category (15) | `sensor.russianwarship_rip_tanks_daily_increase` | `measurement` |
| War day | `sensor.russianwarship_rip_war_day` | – |
| Report date (the day the figures are for) | `sensor.russianwarship_rip_report_date` | – (`date` device class) |

The categories are personnel, tanks, armoured fighting vehicles, artillery systems, MLRS, anti-aircraft warfare systems, planes, helicopters, vehicles and fuel tanks, warships and cutters, cruise missiles, UAV systems, special military equipment, ATGM/SRBM systems and submarines.

Entity names are translated into English and Ukrainian.

## Update schedule

New figures come out once a day, but the publication time varies. The integration polls the API **every hour**, so a new day's figures appear within an hour of publication. Entity states are written only when the data changes. Until the new day's report is out, the sensors keep the previous day's figures, and **Report date** shows which day they are for.

To refresh on demand, call the `homeassistant.update_entity` action on any of the sensors.

## Installation

### HACS (custom repository)

1. In HACS, open **⋮ → Custom repositories** and add this repository's URL with the category **Integration**.
2. Install **RussianWarship.rip** and restart Home Assistant.

### Manual

Copy `custom_components/russianwarship` into `<config>/custom_components/` and restart Home Assistant.

### Setup

Go to **Settings → Devices & services → Add integration** and search for **RussianWarship.rip**. No configuration is needed, and only one instance can be added.

Requires Home Assistant 2025.2 or newer.

## Development

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements_test.txt
.venv/bin/python -m pytest
```
