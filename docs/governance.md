# Governance

## Ownership

| Asset | Owner | Steward | Change control |
|---|---|---|---|
| Chart of accounts, cost centers (`dim_account`, `dim_cost_center`) | Controller | Finance Systems | Change request; new accounts need `rollup` and `normal_balance` before first posting |
| KPI definitions (`sql/04_kpi_views.sql`, `tableau/calculated_fields.md`) | FP&A lead | Finance Systems | Pull request with a test update; definition text in the certified data source description |
| Budget (`fact_budget`) | FP&A | — | Loaded once per budget cycle; re-forecasts are new versions, not overwrites (roadmap) |
| Published data source | Finance Systems | — | Only the owner can publish; certification re-checked each quarter |
| DQ rules (`sql/05_dq_checks.sql`) | Controller | Finance Systems | Severity changes need Controller sign-off |

## KPI contract

Each KPI has exactly one definition, implemented three times and kept equal by tests:
SQL view (serving), Tableau calculation (interactive), Python function (reference). Example: DSO =
ending AR ÷ credit sales over the trailing 3 months × days in those months. `test_dso_dpo_sql_match_python`
fails if SQL and Python drift.

## Certification rules for the Tableau data source

1. Built only from serving views and star tables — never from staging tables.
2. No `FAIL` rows in `dq_results` for the refresh being published.
3. Description lists: as-of date, KPI definitions, owner, refresh schedule.
4. Workbooks may add presentation calcs only; KPI calcs live in the data source.

## Accounting policies reflected in the model

- Fiscal year = calendar year; P&L accounts reset each January and roll into retained earnings (3000)
  in `vw_trial_balance`.
- Bad debt uses the **direct write-off method** at 180 days past due (demo simplification; an allowance
  model is on the roadmap).
- Single currency (USD). Multi-currency would add `dim_currency`, transaction and reporting amounts.

## Lineage

`sample-data/*.csv` → `stg_*` → `dim_*` / `fact_*` → `vw_*` / `dq_results` → published data source → dashboards.
Lineage is visible in Tableau Catalog (Data Management) for the published source and its workbooks.
