# Data Quality & Accounting Controls

Implemented in [`sql/05_dq_checks.sql`](../sql/05_dq_checks.sql) as one view, `dq_results`.
`error` blocks the Tableau extract refresh; `warn` publishes and opens an exception item.

| ID | Check | Severity | Demo result |
|---|---|---|---|
| DQ01 | Every journal entry balances (debits = credits) | error | PASS |
| DQ02 | Trial balance nets to zero in every period (P&L YTD + prior-year P&L in retained earnings) | error | PASS (30 periods) |
| DQ03 | AR subledger = GL control 1100 at each month end | warn | **WARN — 8 periods**, -$48,500 from Nov 2025 (planted GL-only credit) |
| DQ04 | AP subledger = GL control 2000 at each month end | warn | PASS |
| DQ05 | Duplicate vendor invoice candidates | warn | **WARN — 21 pairs** (planted) |
| DQ06 | AR payments reference an existing invoice | error | PASS |
| DQ07 | No invoice over-applied | error | PASS |
| DQ08 | AP bills reference valid vendor / cost center / account | error | PASS |
| DQ09 | P&L lines carry a cost center | error | PASS |
| DQ10 | Primary keys unique | error | PASS |
| DQ11 | Dates inside the reporting window | error | PASS |
| DQ12 | Every cost center with actuals has a budget | warn | PASS |
| DQ13 | Subledger amounts positive | error | PASS |
| DQ14 | Manual journals have a named (non-service) poster | error | PASS |

Demo results are from `metrics/metrics.json` (produced by `python/run_pipeline.py`).

## Duplicate-invoice rules

- **Rule A (High):** same vendor and same *normalized* invoice number — upper-case, alphanumerics only,
  leading zeros of the numeric part removed (`KFS-00451`, `KFS00451`, `kfs-00451`, `KFS-451` → `KFS451`).
- **Rule B (Medium):** same vendor, cost center and amount, bill dates within 7 days.
- Deliberately *not* flagged: same-amount monthly rent (30 days apart) and per-cost-center SaaS fees
  (same day and amount, different cost centers). Tests assert these stay unflagged.
- Known miss in the demo: 1 of 22 planted duplicates was re-keyed with a new invoice number 8 calendar
  days later — outside Rule B's window. Widening the window raises recall at the cost of more review.

## Tests that guard the rules

`python/tests/test_dq_and_reconciliation.py` injects an unbalanced journal and an orphan payment into a
fresh build and asserts DQ01/DQ02/DQ06 turn to FAIL, and checks that only the two planted warnings appear.
