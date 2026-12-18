# Tidewatch

## Overview

Tidewatch ingests tide-gauge readings from coastal stations and publishes
flood alerts to the harbour crew.


## Goals

- [x] Ingest readings from the three pilot stations.
- [ ] Publish an alert within 60 seconds of a threshold crossing.
- [ ] Build a read-only dashboard for the harbour office.


## Status

Ingest runs for the three pilot stations. The alert path has not been load
tested. Blocked on a timestamp bug in gauge firmware 4.2.


## Decisions

- 2026-12-02 — Readings are stored in UTC only; local time is a display concern — conversions in storage produced duplicate rows at the clock change.
- 2026-11-28 — The alert threshold is 3.4 m above chart datum for the pilot stations — agreed with the harbour authority.
- 2026-11-21 — Stations are polled every 45 seconds — the gauges rate-limit anything faster than 30 seconds.
- 2026-11-15 — Use SQLite in WAL mode for the pilot and defer Postgres — one writer and three stations.
- 2026-11-10 — Alerts go out by SMS first and email second — the harbour crew reads SMS.
- 2026-11-03 — Station ids are the six-character harbour codes, not numeric ids — the authority's codes are printed on site.
- 2026-10-27 — Python 3.12 with no async framework, one process per station — failures stay isolated.
- 2026-10-20 — Raw readings are kept for 400 days and aggregates forever — insurance claims need a year plus margin.


## Notes

User-owned notes.
