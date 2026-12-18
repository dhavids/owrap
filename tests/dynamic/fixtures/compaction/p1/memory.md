# Tidewatch Repository

## Architecture

One poller process per station writes readings to SQLite in WAL mode. A
separate alert process reads the newest rows every 15 seconds and publishes
events.


## Components

- `poller/station.py` — polls one station and normalises readings to UTC.
- `store/schema.sql` — the readings and aggregates tables.
- `alert/rules.py` — threshold rules.
- `notify/sms.py` — client for the SMS gateway.
- `poller/config.py` — loads `stations.toml`.
- `store/aggregate.py` — builds the hourly aggregates.
- `alert/publish.py` — publishes alert events.


## Interfaces

- `stations.toml` — one table per station with `code`, `url` and `interval_s`.
- Alert event — JSON `{station, level_m, rule, ts}`.


## Environment

- Tests run with `pytest -q` and need no network.
- The SMS gateway key is read from the environment variable `TIDEWATCH_SMS_KEY`.


## Notes

Repository-specific reference notes.
