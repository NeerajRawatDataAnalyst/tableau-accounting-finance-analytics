# Executive Summary — Accounting & Finance Analytics (Tableau)

**For:** CFO / Controller / CIO · **Type:** reference architecture with working demo on synthetic data

## The problem
Finance teams close the books in spreadsheets: AR aging, AP checks, budget variance and cash forecasts are
rebuilt every month from ERP exports, reconciled by hand, and reported days after close. Errors such as
duplicate vendor payments or unsupported GL entries surface late, if at all.

## The blueprint
One SQL star schema over the General Ledger and the AR/AP subledgers, with accounting controls built in
(balanced journals, trial balance = 0, subledger-to-GL reconciliation, duplicate-invoice detection), a
receivables-based 13-week cash forecast that is back-tested, and one certified Tableau Cloud data source
serving six dashboards with subscriptions and alerts.

## What the demo shows (synthetic company, 3 business units, Jan 2024 – Jun 2026)

| Area | Demo result (computed by `python/run_pipeline.py`) |
|---|---|
| Controls | 14 checks; 12 pass, 2 warnings — both are planted issues the checks were built to catch |
| Reconciliation | AR subledger vs GL off by $48,500 from Nov 2025 — the planted GL-only credit is found |
| Duplicate payments | 21 of 22 planted duplicate bills flagged, 0 false positives; $98,957 paid twice |
| Collections | Public Sector pays 46 days after due vs ≤ 10 for other segments (segment DSO 70 days) |
| Budget | Marketing EU 15.3 % over budget since Jul 2025; all other cost centers within ±5 % |
| Close | 9.3 → 6.0 business days; manual journals 36 % → 20 % (H1 2024 vs H1 2026) |
| Cash forecast | 13-week receipts total within 2.9 % on average over 10 back-test origins (naive: 6.4 %) |

## Target outcomes (to be measured in a real deployment)

| Outcome | Target | How measured |
|---|---|---|
| Faster close | −2 business days within two quarters | `vw_close_metrics.close_business_days`, 3-month average vs baseline |
| Duplicate payments | Caught before payment run | `vw_ap_duplicate_candidates` with `paid_twice = false` share |
| Working capital | DSO −3 days on the slowest segment | `vw_ar_segment_kpis.segment_dso_days` |
| Forecast trust | 13-week receipts error ≤ 5 % | `cash_forecast_backtest`, rolling |

## Decision requested
Approve phase 1 (build the workbook against a dev warehouse) — see `docs/roadmap.md`.

> Reference architecture built on synthetic data for portfolio purposes. No client or production data is included.
