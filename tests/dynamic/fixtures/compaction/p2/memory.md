# Ledgerline Repository

## Architecture

The system pulls the bank feed, matches payments to invoices and writes
append-only ledger entries. All state lives in a single SQLite file on the
worker host.

Jobs are started by cron entries on the host. The nightly job runs at 02:00 UTC.


## Components

- `ledger/feed/pull.py` — downloads and parses the bank feed.
- `ledger/match/rules.py` — the ordered matching rules.
- `ledger/match/engine.py` — applies the rules and records the matches.
- `ledger/store/db.py` — database connection and migrations.
- `ledger/store/entries.py` — append-only ledger entries.
- `ledger/jobs/nightly.py` — the nightly reconciliation job.
- `ledger/report/export.py` — report and archive export.
- `ledger/fx/convert.py` — currency conversion.
- `ledger/notify/slack.py` — finance notifications.
- `ledger/cli.py` — the `ledger` command line tool.


## Interfaces

- `ledger run <job>` — runs one job in the foreground.
- Bank feed — one file per day with `reference`, `amount_cents`, `value_date` and `currency`.
- Export — CSV with one row per match.


## Environment

- Tests run with `pytest -q -m "not slow"`.
- Staging is refreshed nightly from production.


## Notes

Repository-specific reference notes.
