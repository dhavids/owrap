# Ledgerline

## Overview

Ledgerline reconciles bank feed payments against issued invoices for a
mid-size wholesaler and keeps an append-only ledger of the result.


## Goals

- [x] Match payments for the Dutch entities.
- [ ] Extend matching to the German entities.
- [ ] Cut unmatched items at month end below 300.


## Status

Matching is in production for the Dutch entities. The German entities are next.


## Decisions

- 2026-11-26 — Dependency updates are batched monthly — fewer surprises.
- 2026-11-19 — Unmatched items escalate after 10 working days — holidays distorted calendar days.
- 2026-11-12 — A runbook entry is written after every incident — knowledge is shared.
- 2026-11-05 — Partial payments are matched to the oldest invoice first — customer terms.
- 2026-10-30 — Archives are exported as Parquet and finance reports stay CSV — archives grew too large.
- 2026-10-20 — Documentation lives next to the code in `docs/` — kept current with changes.
- 2026-10-11 — Currency conversion uses the rate on the invoice date — auditors asked for it.
- 2026-10-02 — Customer ids are opaque strings — upstream may change the format.
- 2026-09-25 — The nightly job starts at 01:30 UTC — the feed is published at 01:00.
- 2026-09-18 — The dashboard is read-only — no edits outside the ledger.
- 2026-09-14 — The match window is plus or minus 5 days — holiday delays broke the 3-day window.
- 2026-09-03 — Pull requests need one reviewer from finance engineering — domain check.
- 2026-08-27 — Jobs run on queue workers, four in production — cron could not retry or scale.
- 2026-08-19 — Bank feed timestamps are read as Europe/Amsterdam local time — the feed omits the offset.
- 2026-08-12 — Staging mirrors production nightly — realistic data volume.
- 2026-08-06 — Failed bank feed pulls are retried 5 times with backoff starting at 2 seconds and doubling — August outages lasted minutes.
- 2026-07-30 — Queries slower than 500 ms are logged — spot index problems.
- 2026-07-21 — Invoices above 50,000 EUR need manual approval before matching — fraud control.
- 2026-07-15 — Error reports go to the shared mailbox — nobody owns a personal inbox.
- 2026-07-08 — Dependencies are pinned with hashes — reproducible builds.
- 2026-07-02 — Rounding is banker's rounding — half-up biased the monthly totals.
- 2026-06-24 — The command line tool is `ledger` with one subcommand per job — one entry point.
- 2026-06-17 — Finance is notified in the `#fin-recon` channel — one place to watch.
- 2026-06-09 — Every job writes a run record — debugging after the fact.
- 2026-06-03 — Reports are exported as CSV — finance opens them in a spreadsheet.
- 2026-05-30 — Unmatched items escalate after 14 days — finance reviews fortnightly.
- 2026-05-27 — Matching rules are plain functions registered in order — easy to test one at a time.
- 2026-05-20 — State is stored in Postgres 16 — concurrent writers outgrew SQLite.
- 2026-05-16 — One migration per pull request — easier rollbacks.
- 2026-05-12 — Ledger entries are append-only and corrections are new reversing entries — audit requirement.
- 2026-05-07 — Test data comes from anonymised exports — real names never enter the repository.
- 2026-05-02 — Currency conversion uses the daily ECB rate — one rate per day is simple.
- 2026-04-28 — Money is a small immutable class — avoids mixing currencies.
- 2026-04-22 — Amounts are stored as integer cents — floating point drifted in totals.
- 2026-04-18 — Failed bank feed pulls are retried 3 times — the feed rarely fails twice.
- 2026-04-14 — Pydantic models are used at the feed boundary only — keeps the core plain.
- 2026-04-09 — Jobs run from cron entries on the host — nothing else is installed yet.
- 2026-04-06 — Feature flags live in the database, not the environment — flags change without a deploy.
- 2026-04-02 — The match window is plus or minus 3 days — covers weekend delays.
- 2026-03-30 — Logs are structured JSON — finance wants searchable runs.
- 2026-03-24 — Rounding is half-up — matches the invoice system.
- 2026-03-18 — Payment references are upper-cased and stripped of spaces before matching — banks mix case.
- 2026-03-14 — Python 3.12 with type hints throughout — catches mismatched ledgers early.
- 2026-03-10 — State is stored in SQLite — one file and no server to run.
- 2026-03-05 — Repository layout is one package per bounded area — keeps ownership clear.


## Notes

User-owned notes.
