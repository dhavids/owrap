## Session

session: p1fixture
last_updated: 2026-12-02 17:40

## Focus

Wiring the alert process to read the newest rows and apply the threshold rule.

## Key Locations

### Read Now

- alert/rules.py — the threshold rule being wired in
- notify/sms.py — first alert channel

### Note

- poller/station.py — normalises readings to UTC


## Decisions

- Readings are stored in UTC only — local time is a display concern.
- The alert threshold is 3.4 m above chart datum — agreed with the harbour authority.
- Stations are polled every 45 seconds — gauges rate-limit below 30 seconds.


## Environment

Python 3.12; tests with `pytest -q`, no network.


## How To

- `pytest -q` — run the tests.
