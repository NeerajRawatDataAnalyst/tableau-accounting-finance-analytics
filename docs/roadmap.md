# Roadmap

| Phase | Scope | Exit criteria |
|---|---|---|
| 0 — Done (this repo) | Generator, star schema, KPI views, 14 DQ checks, 13-week receipts forecast with back-test, Tableau design spec, mockups, CI | 48 tests green; planted signals recovered |
| 1 — Build workbook | Build the `.twbx` against the DuckDB file / a dev warehouse; publish certified data source to a dev site | Dashboards match `metrics.json` values to the cent |
| 2 — Hosted pipeline | Port SQL to Snowflake or SQL Server; schedule `run_pipeline.py`; extract-refresh trigger behind the DQ gate | Two consecutive closes refreshed without manual steps |
| 3 — Accounting depth | Allowance-for-doubtful-accounts model; accruals by vendor; multi-currency (transaction + reporting currency); budget versions and re-forecasts | Controller sign-off on balances |
| 4 — Controls | Journal approval data (poster ≠ approver), AP three-way match, vendor master change log | SoD exceptions visible on the Close dashboard |
| 5 — Forecast | Add disbursement side (payroll, tax, capex calendars) for a full net-cash forecast; customer-level lag curves for large accounts | 13-week net-cash error tracked weekly |
