# Accounting & Finance Analytics — Tableau Reference Architecture

**General Ledger, receivables, payables, budget and cash in one governed Tableau model, with accounting controls
built into the pipeline and a back-tested 13-week cash forecast.**

![Tableau](https://img.shields.io/badge/Tableau-Cloud-E97627?logo=tableau&logoColor=white)
![SQL](https://img.shields.io/badge/SQL-DuckDB%20%7C%20Snowflake%20%7C%20SQL%20Server-4479A1)
![DuckDB](https://img.shields.io/badge/DuckDB-local%20warehouse-FFF000?logo=duckdb&logoColor=black)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-2.x-150458?logo=pandas&logoColor=white)
![Tests](https://img.shields.io/badge/pytest-48%20passed-brightgreen)

---

## Executive Summary

A reference architecture and working demo for finance analytics on a synthetic three-business-unit company
(Jan 2024 – Jun 2026). ERP-style extracts — journal entries, AR invoices and receipts, AP bills and payments,
budgets — load into a SQL star schema with **accounting controls as code**: balanced journals, a trial balance
that nets to zero every period, subledger-to-GL reconciliation and duplicate-invoice detection. A Python job
produces a **receivables-based 13-week cash forecast** and back-tests it. One **certified Tableau Cloud
published data source** feeds six dashboards, subscriptions and data-driven alerts.

Everything runs locally: a seeded generator, SQL that runs in DuckDB (with Snowflake / SQL Server portability
notes), a runner that writes `metrics/metrics.json`, and 48 pytest tests. The generator plants five realistic
problems; the demo shows the pipeline finds each of them. One-page CFO view:
[`executive-summary/EXECUTIVE_SUMMARY.md`](executive-summary/EXECUTIVE_SUMMARY.md).

## Business Challenge

| Pain point | Consequence | What this blueprint does |
|---|---|---|
| AR aging and DSO rebuilt in spreadsheets each month | Slow-paying segments noticed late; collection effort misdirected | Aging, DSO by segment and CEI from the subledger, any as-of date |
| AP keyed manually from PDFs | Duplicate payments and missed 2/10 discounts | Normalized-invoice-number and amount/date rules; discount capture KPI |
| Budget vs actual assembled after close | Overspend found a quarter late | Cost-center variance with a threshold parameter and alert |
| Close relies on manual journals and ad-hoc reconciliations | Long close; unsupported entries to control accounts | Close-day and manual-journal KPIs; automatic subledger-to-GL reconciliation |
| Cash forecast is a run-rate guess | Treasury over- or under-funds | Lag-curve forecast from open AR, back-tested against actuals |

## Solution Architecture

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
  DQ -- "yes" --> ALERT["Alert, keep last good extract"]
  REFRESH --> PDS["Tableau Cloud published data source (certified)"]
  PDS --> WB["Workbook: 6 dashboards"]
  WB --> SUBS["Subscriptions and data-driven alerts"]
```

The warehouse is deliberately cloud-neutral: the same `sql/*.sql` files build the model in DuckDB for the demo
and port to Snowflake or SQL Server with the dialect swaps listed in each file header. Tableau connects only to
the certified published data source, so KPI definitions exist once. All six architecture views (business,
solution, data, ETL, analytics, security) are in [`architecture/README.md`](architecture/README.md).

## Data Architecture

```mermaid
flowchart TB
  subgraph Staging["Staging: typed extracts"]
    S1["stg_journal_entries / stg_gl_lines"]
    S2["stg_ar_invoices / payments / writeoffs"]
    S3["stg_ap_bills / stg_ap_payments"]
    S4["stg_budget + master data"]
  end
  subgraph Star["Star schema"]
    F1["fact_gl (journal line)"]
    F2["fact_ar_invoice / fact_ar_payment"]
    F3["fact_ap_bill / fact_ap_payment"]
    F4["fact_budget (period x CC x account)"]
    D1["dim_date / dim_account / dim_cost_center"]
    D2["dim_customer / dim_vendor"]
  end
  subgraph Serve["Serving views"]
    V1["vw_trial_balance / vw_pnl_monthly"]
    V2["vw_working_capital_monthly / vw_cei_monthly"]
    V3["vw_budget_vs_actual / vw_close_metrics"]
    V4["vw_subledger_reconciliation / vw_ap_duplicate_candidates"]
    V5["dq_results / cash_forecast_weekly"]
  end
  Staging --> Star --> Serve
```

Subledgers post **daily summary journals** to the GL, as most ERPs do, so reconciliation compares the
subledger open balance with the GL control account at each month end. Subledger facts carry status *as of*
the reporting date (`etl_parameters.as_of_date`).

## Analytics Architecture

```mermaid
flowchart LR
  WH["Warehouse facts and views"] --> PDS["Published data source: relationships, calcs, row-level filter"]
  PDS --> D1["1 Executive Overview"]
  PDS --> D2["2 Receivables"]
  PDS --> D3["3 Payables and Controls"]
  PDS --> D4["4 Budget vs Actual"]
  PDS --> D5["5 Month-End Close"]
  PDS --> D6["6 13-Week Cash Forecast"]
  D1 --> SUB["PDF subscription to CFO, close day 6"]
  D4 --> AL["Alert: variance above threshold"]
  D5 --> AL2["Alert: reconciliation difference"]
```

## Technology Stack

| Layer | Technology | Why chosen |
|---|---|---|
| Source extracts | CSV (ERP export format) | Lowest common denominator across ERPs; easy to land in any storage |
| Warehouse (demo) | DuckDB | Runs the full SQL model in ~1 s on a laptop, no server |
| Warehouse (hosted) | Snowflake or SQL Server | Same SQL with documented dialect swaps; choose the platform finance already runs |
| Transformation | Plain SQL files, ordered | Reviewable by accountants; no framework lock-in |
| Pipeline & forecast | Python 3.12, pandas, numpy | Orchestration, censoring-aware lag curves, back-test |
| BI | Tableau Cloud (published data source + workbook) | Certified sources, relationships for multi-fact models, subscriptions and data-driven alerts |
| Testing / CI | pytest, GitHub Actions | KPI maths, controls and planted-signal recovery checked on every push |

## Data Engineering

**Sources.** 13 CSVs in [`sample-data/`](sample-data/) from [`python/generate_data.py`](python/generate_data.py)
(seed 42, 2.9 MB total): 3 business units, 12 cost centers, 21 GL accounts, 120 customers, 44 vendors,
7,050 AR invoices, 6,638 receipts, 56 write-offs, 3,087 AP bills, 2,993 AP payments, 8,554 journal entries /
18,881 GL lines, 1,470 budget rows.

**ETL pipeline.** `run_pipeline.py` executes `sql/01_staging.sql` → `02_dimensions.sql` → `03_facts.sql` →
`04_kpi_views.sql` → `05_dq_checks.sql`, then the forecast, and writes `metrics/metrics.json`. Every object
is `CREATE OR REPLACE`, so reruns are idempotent.

**ELT pipeline.** Hosted, extracts land unchanged and all transformation runs in the warehouse (`COPY INTO`
on Snowflake / `BULK INSERT` on SQL Server replaces `read_csv`); Python only orchestrates and forecasts.

**Data quality.** 14 checks in one `dq_results` view — journals balance, trial balance = 0 per period,
AR and AP subledger-to-GL reconciliation, duplicate invoices, referential integrity, over-application,
date window, budget coverage, named poster on manual journals. `error` blocks the extract refresh; `warn`
publishes and raises an exception item. See [`docs/data-quality.md`](docs/data-quality.md).

**Data validation.** KPI SQL is cross-checked against Python reference functions (aging buckets on every
open invoice, invoice-number normalization on every bill, DSO/DPO/CEI on sample periods). The generator's
output is hash-compared with the committed CSVs.

**Monitoring.** Run status, DQ warnings, refresh status, freshness and forecast accuracy — thresholds and
actions in [`docs/monitoring.md`](docs/monitoring.md).

**Performance tuning.** Facts at natural grain, month-end snapshots computed once in `vw_ar_snapshot_monthly`,
a Hyper extract (≈40 K fact rows) rather than live queries, and business-day counts precomputed in SQL
because Tableau has no network-days function.

## BI & Semantic Layer (Tableau)

### KPIs

| KPI | Definition | Source |
|---|---|---|
| DSO | Ending AR ÷ revenue over trailing 3 months × days in those months | `vw_working_capital_monthly` |
| DPO | Ending AP ÷ AP bills over trailing 3 months × days | `vw_working_capital_monthly` |
| DIO | Ending inventory ÷ COGS over trailing 3 months × days | `vw_working_capital_monthly` |
| Cash conversion cycle | DSO + DIO − DPO | `vw_working_capital_monthly` |
| Collection effectiveness index | (Begin AR + sales − end AR) ÷ (begin AR + sales − end current AR) × 100 | `vw_cei_monthly` |
| Aging bucket | Current, 1–30, 31–60, 61–90, 90+ days past due at the as-of date | `fact_ar_invoice` |
| Bad-debt ratio | Write-offs ÷ revenue, last 12 months | `vw_bad_debt_monthly` |
| Discount capture | Discount taken ÷ discount available, matured bills from 2/10 vendors | `vw_ap_discount_capture` |
| Duplicate candidates | Rule A normalized invoice # / Rule B same vendor, CC, amount ≤ 7 days | `vw_ap_duplicate_candidates` |
| Budget variance % | (Actual − budget) ÷ budget, natural sign, by cost center | `vw_budget_vs_actual` |
| Close days | Business days from period end to last posting for the period | `vw_close_metrics` |
| Manual-journal % | Manual journal entries ÷ all entries (excl. opening) | `vw_close_metrics` |
| Forecast error | 13-week total absolute % error and weekly WAPE vs actual receipts | `cash_forecast_backtest` |

### Key Tableau calculations

Full list with purposes: [`tableau/calculated_fields.md`](tableau/calculated_fields.md).

```tableau
// [Customer Avg Days Late] — FIXED LOD, stable under month/segment filters
{ FIXED [Customer Id] :
    SUM(IF [Status] = "Paid" THEN [Amount] * [Days Late At Payment] END)
    / SUM(IF [Status] = "Paid" THEN [Amount] END) }

// [Share of Open AR] — EXCLUDE LOD
SUM([Open Amount As Of]) / SUM({ EXCLUDE [Segment] : SUM([Open Amount As Of]) })

// [DSO (trailing)] — table calc along Period, window set by parameter
SUM([Ar Balance])
/ WINDOW_SUM(SUM([Revenue]), -([p_DSOWindowMonths] - 1), 0)
* WINDOW_SUM(SUM([Days In Month]), -([p_DSOWindowMonths] - 1), 0)

// [Aging Bucket As Of]
IF [Open Amount As Of] <= 0 OR ISNULL([Open Amount As Of]) THEN NULL
ELSEIF DATEDIFF('day', [Due Date], [p_AsOfDate]) <= 0  THEN "0 Current"
ELSEIF DATEDIFF('day', [Due Date], [p_AsOfDate]) <= 30 THEN "1-30"
ELSEIF DATEDIFF('day', [Due Date], [p_AsOfDate]) <= 60 THEN "31-60"
ELSEIF DATEDIFF('day', [Due Date], [p_AsOfDate]) <= 90 THEN "61-90"
ELSE "90+"
END

// [Variance Status] — drives colour and the data-driven alert
IF [Budget Variance %] > [p_VarianceThreshold] THEN "Over budget"
ELSEIF [Budget Variance %] < -[p_VarianceThreshold] THEN "Under budget"
ELSE "Within threshold"
END

// [Is Duplicate Invoice Number]
{ FIXED [Vendor Id], [Invoice Number Norm] : COUNTD([Bill Id]) } > 1
```

### Data source & relationships

One published, certified data source (`Finance Warehouse (Certified)`), Hyper extract refreshed nightly and
hourly during close days 1–6, only when the DQ gate passes. The logical layer uses **relationships** so GL,
AR, AP and budget facts keep their own grain while sharing `dim_date`, `dim_account`, `dim_cost_center`,
`dim_customer` and `dim_vendor`. Row-level security is a data source filter on business unit using
`ISMEMBEROF`. Details: [`tableau/data_source.md`](tableau/data_source.md).

### Dashboard Pages

Workbook spec (sheets, filters, actions, parameters): [`tableau/README.md`](tableau/README.md) —
**status: design spec, .twbx to be added**.

| # | Dashboard | Purpose | Key visuals |
|---|---|---|---|
| 1 | Executive Overview | One-page CFO view | KPI tiles, revenue vs budget, working-capital days, CCC |
| 2 | Receivables & Collections | Where cash is stuck | Aging by segment, days paid after due, CEI, top overdue |
| 3 | Payables & Controls | Discounts and duplicate payments | Discount capture, DPO, duplicate-candidate table |
| 4 | Budget vs Actual | Cost-center accountability | Diverging variance bars, selected-CC trend, largest variances |
| 5 | Month-End Close & Controls | Close speed and control health | Close days, manual-journal %, DQ checks, reconciliation |
| 6 | 13-Week Cash Forecast | Treasury planning | Back-test vs actual, next 13 weeks receipts vs AP outflows |

### Executive Reporting

- **Tableau Cloud subscriptions:** Executive Overview PDF to the CFO group on close day 6 at 07:00;
  Receivables page to collections leads every Monday.
- **Data-driven alerts:** budget variance above `p_VarianceThreshold`; CEI below 70 %; any non-zero
  reconciliation difference; any new duplicate candidate.
- Every dashboard header shows the as-of date; a skipped refresh (DQ gate) leaves the last good extract live.

## Dashboard Snapshots

Design mockups rendered from demo data (HTML + SVG from `metrics/*.json`) — **not Tableau screenshots**.
How they are produced: [`dashboard-screenshots/README.md`](dashboard-screenshots/README.md).

| | |
|---|---|
| ![Executive Overview](dashboard-screenshots/01-executive-overview.png) | ![Receivables](dashboard-screenshots/02-receivables.png) |
| ![Payables & Controls](dashboard-screenshots/03-payables-controls.png) | ![Budget vs Actual](dashboard-screenshots/04-budget-vs-actual.png) |
| ![Month-End Close](dashboard-screenshots/05-month-end-close.png) | ![Cash Forecast](dashboard-screenshots/06-cash-forecast.png) |

## Security

Row-level security by business unit (data source filter with `ISMEMBEROF`, groups via SCIM); read-only
warehouse service account with key-pair or managed-identity auth; secrets only in the platform secret store;
customer- and vendor-level sheets restricted to AR/AP groups; DQ14 requires a named poster on manual journals.
See [`docs/security.md`](docs/security.md).

## Governance

One KPI definition, three implementations (SQL, Tableau, Python) kept equal by tests; certified data source
owned by Finance Systems; KPI changes need FP&A approval in the pull request; accounting policies (calendar
fiscal year, direct write-off at 180 days, single currency) documented. See [`docs/governance.md`](docs/governance.md).

## Scalability

- Facts are additive at natural grain; at ERP scale (tens of millions of GL lines) switch the extract to
  incremental refresh on `je_date` and cluster `fact_gl` by period (Snowflake) or partition by month (SQL Server).
- Month-end AR snapshots grow with invoices × periods; at scale persist `vw_ar_snapshot_monthly` as a table
  built incrementally for the newly closed period only.
- New business units or cost centers are master-data rows — no model change.

## Cost Optimization

- One Hyper extract refreshed nightly (hourly only during close) instead of live queries keeps warehouse
  compute minimal; Snowflake warehouse can be XS with auto-suspend at 60 s.
- One published data source instead of per-workbook extracts avoids duplicate refresh cost and drift.
- Viewer licences for consumers; Creator licences only for Finance Systems.

## Demo Results

All values below are computed by `python python/run_pipeline.py` on the synthetic data and written to
[`metrics/metrics.json`](metrics/metrics.json) (as of 30 Jun 2026).

| Area | Result |
|---|---|
| Build | Full warehouse (staging → star → views → DQ) in **0.94 s**; forecast back-test (10 origins) in 0.35 s |
| Tests | **48 passed** (pytest) |
| Data quality | 14 checks: **12 PASS, 2 WARN, 0 FAIL**; trial balance = 0.00 in all 30 periods |
| P&L (last 12 months) | Revenue $70.69M, opex $40.21M, net income $14.09M |
| Working capital (Jun 2026) | DSO **44.7** d · DIO **58.5** d · DPO **31.2** d · CCC **72.0** d (Jun 2025: 41.4 / 55.5 / 42.7 / 54.3) |
| Receivables | Open AR $8.93M; CEI 76.2 % (Jun 2026), 72.4 % LTM average; bad-debt ratio 0.53 % LTM |
| Payables | Discount capture **52.8 %**; $171.4K of discounts missed vs $191.5K taken |
| Cash forecast back-test | 13-week total error **2.9 %** vs **6.4 %** naive run-rate; weekly WAPE 15.9 % vs 15.9 % |
| Next 13 weeks | Expected receipts $18.22M; scheduled AP outflows $2.50M |

**Planted signals and recovery**

| Planted by the generator | Recovered by | Result |
|---|---|---|
| Public Sector customers pay ~45 days after due | `vw_ar_segment_kpis` | Public Sector ranks first: **46.2 days late**, segment DSO **69.9** d; others ≤ 10.3 days late |
| 22 duplicate bills from one facilities vendor (16 paid) | `vw_ap_duplicate_candidates` | **21 of 22** found, precision 100 %, recall 95.5 %; 16 paid twice = **$98,956.88** |
| CC-230 Marketing EU marketing line +35 % from Jul 2025 | `vw_cost_center_opex_variance` | CC-230 **+15.3 %** over budget Jul 2025 – Jun 2026; all other cost centers within ±3.1 % |
| GL-only $48,500 credit to AR control in Nov 2025 | DQ03 / `vw_subledger_reconciliation` | Break of **−$48,500.00** from 2025-11, 8 periods flagged; AP reconciles to the cent |
| Close days 9 → 5, manual journals 38 % → 18 % | `vw_close_metrics` | Close **9.3 → 6.0** business days, manual journals **36.2 % → 19.8 %** (first vs last 6 months) |

The one missed duplicate was re-keyed under a new invoice number 8 calendar days after the original —
outside Rule B's 7-day window (see `docs/data-quality.md`).

## Target Outcomes & Business Impact

Targets for a real deployment — not results.

| Dimension | Target outcome | How it would be measured |
|---|---|---|
| Strategic | CFO pack available on close day 6 without manual assembly | Subscription delivery time vs close calendar |
| Operational | Close shortened by 2 business days within two quarters | `vw_close_metrics.close_business_days`, 3-month average vs pre-go-live baseline |
| Financial | Duplicate payments stopped before the payment run; discount capture +15 pts | `paid_twice` share of duplicate candidates; `vw_ap_discount_capture.capture_rate` vs baseline quarter |
| Technology | Zero manual steps between ERP extract and dashboard refresh | Count of manual interventions per month in run logs |
| Data Maturity | Every KPI certified with one definition; reconciliation breaks resolved within the close | DQ03/DQ04 open items at close day 6; certified-source usage share in Tableau admin views |

## Key Learnings & Design Decisions

### Technical
- Censoring matters for payment-lag curves: recent unpaid invoices must be treated as "not yet paid", not
  dropped, or the profile is biased fast. A discrete-time hazard estimate handles this in ~30 lines.
- Weekly receipts are noisy (payment timing within a week), so the forecast beats a run-rate on 13-week
  totals (2.9 % vs 6.4 %) but not on individual weeks. Report both; treasury decisions use the total.
- Segment-level lag curves did not improve the total forecast over a pooled curve (2.9 % vs 2.8 %) because
  the segment mix is stable; they are kept because they explain *where* cash is late.

### Architecture
- Daily summary journals from subledgers to GL mirror real ERPs and make reconciliation a balance test.
- Status "as of" a parameterized date in the facts lets the same model answer historical aging questions.
- Relationships (not joins) in Tableau keep AR, AP, GL and budget at their own grain without duplication.

### Governance
- KPI definitions live in the published data source, implemented once in SQL and tested against Python.
- Warnings vs errors: reconciliation breaks and duplicates publish with an exception item; broken
  journals or a non-zero trial balance stop the refresh.

### Stakeholder
- Controllers trust numbers they can tie out: the trial balance and reconciliation sit on a dashboard,
  not in a log file.
- AP needs a worklist, not a chart: the duplicate view is a table of bill pairs with the rule that fired.

### Cost Optimization
- A ~40 K-row extract refreshed nightly costs almost nothing; live connections would keep warehouse
  compute running all day for the same answers.

### Scalability
- The AR month-end snapshot is the first object to materialize incrementally as invoice volume grows.
- Cost centers and business units are data, not schema.

### AI Adoption
- The forecast is a transparent statistical model on purpose: finance teams adopt what they can explain.
  The back-test table is the gate for any future ML model — it must beat 2.9 % on the same origins.
- Tableau Pulse-style metric summaries could sit on the certified KPIs once definitions are stable.

## Enterprise Frameworks

- [Governance](docs/governance.md) — ownership, KPI contract, certification rules, accounting policies
- [Security](docs/security.md) — identity, row-level security, warehouse access, segregation of duties
- [Monitoring](docs/monitoring.md) — run, DQ, refresh, freshness and forecast-accuracy signals
- [CI/CD](docs/ci-cd.md) — GitHub Actions build and test; publish flow for the data source and workbook
- [Data quality](docs/data-quality.md) — the 14 checks, duplicate rules, demo results
- [Roadmap](docs/roadmap.md) — workbook build, hosted pipeline, accounting depth, controls, forecast

## Repository Structure

```
tableau-accounting-finance-analytics/
├── README.md
├── architecture/README.md          # business, solution, data, ETL, analytics, security (Mermaid)
├── sample-data/                    # 13 CSVs + planted_signals.json (seed 42)
├── sql/
│   ├── 01_staging.sql              # typed staging over CSV extracts
│   ├── 02_dimensions.sql           # dim_date, dim_account, dim_cost_center, dim_customer, dim_vendor
│   ├── 03_facts.sql                # fact_gl, fact_ar_*, fact_ap_*, fact_budget
│   ├── 04_kpi_views.sql            # trial balance, working capital, CEI, aging, BvA, close, reconciliation
│   └── 05_dq_checks.sql            # dq_results (14 checks)
├── python/
│   ├── generate_data.py            # deterministic generator with planted signals
│   ├── run_pipeline.py             # local runner (DuckDB) -> metrics/*.json
│   ├── finance_kpis.py             # Python reference KPI functions
│   ├── cash_forecast.py            # 13-week receipts forecast + back-test
│   ├── requirements.txt
│   └── tests/                      # 48 pytest tests
├── tableau/
│   ├── README.md                   # workbook design spec (status: .twbx to be added)
│   ├── calculated_fields.md        # LOD, table calcs, parameters
│   └── data_source.md              # published data source, relationships, refresh, RLS
├── metrics/                        # metrics.json, dashboard_data.json (runner output)
├── dashboard-screenshots/          # 6 design mockups (PNG) + README
├── tools/                          # render_mockups.py, screenshot_mockups.ps1
├── executive-summary/EXECUTIVE_SUMMARY.md
├── docs/                           # governance, security, monitoring, ci-cd, data-quality, roadmap
├── .github/workflows/ci.yml
└── .gitignore
```

## Quick Start

Windows PowerShell, from the repository root (Python 3.12):

```powershell
python -m venv $env:TEMP\venv-acct
& "$env:TEMP\venv-acct\Scripts\python.exe" -m pip install -r python\requirements.txt
& "$env:TEMP\venv-acct\Scripts\python.exe" python\generate_data.py      # optional: sample-data is committed
& "$env:TEMP\venv-acct\Scripts\python.exe" python\run_pipeline.py       # builds output\finance.duckdb + metrics\
& "$env:TEMP\venv-acct\Scripts\python.exe" -m pytest python\tests -q    # 48 tests
```

Optional — re-render the mockups (needs Microsoft Edge):

```powershell
& "$env:TEMP\venv-acct\Scripts\python.exe" tools\render_mockups.py
powershell -ExecutionPolicy Bypass -File tools\screenshot_mockups.ps1
```

Explore the model in Tableau Desktop: connect to `output\finance.duckdb` (DuckDB JDBC/ODBC driver) or export
the `vw_*` views to CSV/Hyper, then follow `tableau/data_source.md`.

> Reference architecture built on synthetic data for portfolio purposes. No client or production data is included.
