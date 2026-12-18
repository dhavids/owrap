## Session

session: p2fixture
last_updated: 2026-11-26 17:10

## Focus

Tuning the matching rules for reference variants before the German entities go live.

## Key Locations

### Read Now

- ledger/match/rules.py — the ordered matching rules
- ledger/match/engine.py — applies the rules

### Note

- ledger/fx/convert.py — currency conversion
- ledger/jobs/nightly.py — the nightly job


## Decisions

- Dependency updates are batched monthly — fewer surprises.
- A runbook entry is written after every incident — knowledge is shared.
- Unmatched items escalate after 10 working days — holidays distorted calendar days.
- Partial payments are matched to the oldest invoice first — customer terms.


## Environment

Python 3.12; Postgres 16; tests with `pytest -q -m "not slow"`.


## How To

- `pytest -q -m "not slow"` — run the fast tests.
