# Architecture

Cloud-neutral design: ERP/subledger extracts land as files, a Python pipeline loads a SQL warehouse
(DuckDB locally; Snowflake or SQL Server in a hosted deployment), SQL builds a finance star schema with
controls, and a certified Tableau Cloud data source serves six dashboards.

## 1. Business architecture

```mermaid
flowchart LR
  subgraph Record["Record to report"]
    GL["General Ledger"] --> TB["Trial balance"]
    TB --> CLOSE["Month-end close"]
  end
  subgraph O2C["Order to cash"]
    INV["Customer invoices"] --> COLL["Collections"] --> CASH["Cash receipts"]
  end
  subgraph P2P["Procure to pay"]
    BILL["Vendor bills"] --> APPR["Approval and duplicate check"] --> PAY["Payment runs"]
  end
  subgraph FPA["Plan and forecast"]
    BUD["Budget by cost center"] --> BVA["Budget vs actual"]
    FC["13-week cash forecast"]
  end
  O2C --> GL
  P2P --> GL
  GL --> BVA
  O2C --> FC
  P2P --> FC
  CLOSE --> EXEC["CFO pack and alerts"]
  BVA --> EXEC
  FC --> EXEC
```

| Capability | Owner | Questions answered |
|---|---|---|
| Record to report | Controller | Is the ledger balanced, reconciled and closed on time? How much is manual? |
| Order to cash | AR / Credit | Who pays late, how effective is collection, what is at risk of write-off? |
| Procure to pay | AP | Are we capturing early-pay discounts and stopping duplicate payments? |
| Plan & forecast | FP&A / Treasury | Which cost centers overspend? What cash comes in over the next 13 weeks? |

## 2. Solution architecture

```mermaid
flowchart LR
  ERP["ERP / subledgers (CSV extracts)"] --> LAND["Landing folder or object storage"]
  BUDF["Budget file (FP&A)"] --> LAND
  LAND --> PIPE["Python pipeline (run_pipeline.py)"]
  PIPE --> WH["SQL warehouse: DuckDB local / Snowflake / SQL Server"]
  WH --> DQ{"DQ gate: any FAIL?"}
  DQ -- "no" --> FCST["Cash forecast job (Python)"]
  FCST --> WH
  DQ -- "no" --> REFRESH["Tableau REST API: extract refresh"]
  DQ -- "yes" --> ALERT["Alert Finance Systems, keep last good extract"]
  REFRESH --> PDS["Tableau Cloud published data source (certified)"]
  PDS --> WB["Workbook: 6 dashboards"]
  WB --> SUBS["Subscriptions and data-driven alerts"]
```

## 3. Data architecture

```mermaid
flowchart TB
  subgraph Staging["Staging (typed copies of extracts)"]
    S1["stg_journal_entries / stg_gl_lines"]
    S2["stg_ar_invoices / payments / writeoffs"]
    S3["stg_ap_bills / stg_ap_payments"]
    S4["stg_budget + master data"]
  end
  subgraph Star["Star schema"]
    F1["fact_gl"]
    F2["fact_ar_invoice / fact_ar_payment"]
    F3["fact_ap_bill / fact_ap_payment"]
    F4["fact_budget"]
    D1["dim_date / dim_account / dim_cost_center"]
    D2["dim_customer / dim_vendor"]
  end
  subgraph Serve["Serving views"]
    V1["vw_trial_balance / vw_pnl_monthly"]
    V2["vw_working_capital_monthly / vw_cei_monthly / vw_ar_aging"]
    V3["vw_budget_vs_actual / vw_close_metrics"]
    V4["vw_subledger_reconciliation / vw_ap_duplicate_candidates"]
    V5["dq_results / cash_forecast_weekly"]
  end
  Staging --> Star --> Serve
```

Grain decisions: GL at journal-line grain; subledgers at document grain with status *as of* the reporting
date; budget at period × cost center × account. Subledgers post **daily summary journals** to the GL (as
most ERPs do), so subledger-to-GL reconciliation is a balance comparison at each month end.

## 4. ETL architecture

```mermaid
flowchart LR
  A["1. Generate or receive extracts (sample-data/*.csv)"] --> B["2. 01_staging.sql: typed load"]
  B --> C["3. 02_dimensions.sql"]
  C --> D["4. 03_facts.sql: status as of date, normalized invoice numbers"]
  D --> E["5. 04_kpi_views.sql"]
  E --> F["6. 05_dq_checks.sql: dq_results"]
  F --> G["7. cash_forecast.py: back-test + next 13 weeks"]
  G --> H["8. metrics.json + forecast tables"]
  H --> I["9. Extract refresh (hosted only)"]
```

Idempotent by design: every object is `CREATE OR REPLACE`; a rerun with the same inputs produces the same
outputs (the generator is seeded and its output hash is tested).

## 5. Analytics architecture

```mermaid
flowchart LR
  WH["Warehouse views and facts"] --> PDS["Published data source: relationships, calcs, RLS filter"]
  PDS --> D1["Executive Overview"]
  PDS --> D2["Receivables"]
  PDS --> D3["Payables and Controls"]
  PDS --> D4["Budget vs Actual"]
  PDS --> D5["Month-End Close"]
  PDS --> D6["13-Week Cash Forecast"]
  D1 --> SUB["PDF subscription: CFO, close day 6"]
  D4 --> AL["Data-driven alert: variance above threshold"]
  D5 --> AL2["Alert: reconciliation difference not zero"]
```

## 6. Security architecture

```mermaid
flowchart LR
  IDP["Identity provider (SSO + SCIM groups)"] --> TC["Tableau Cloud site"]
  TC --> P1["Project Finance/Certified: data source, owner Finance Systems"]
  TC --> P2["Project Finance/Dashboards: viewers by group"]
  P1 --> RLS["Data source filter: ISMEMBEROF group per BU"]
  WH["Warehouse"] --> SVC["Read-only service account (key-pair / managed identity)"]
  SVC --> P1
  VAULT["Secret store"] --> PIPE["Pipeline runtime"]
  PIPE --> WH
```

Details: [`../docs/security.md`](../docs/security.md).
