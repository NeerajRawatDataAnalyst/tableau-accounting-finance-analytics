# Published Data Source — `Finance Warehouse (Certified)`

One certified, published data source on Tableau Cloud feeds every dashboard. Workbooks connect to it;
they do not embed their own connections or calculations that redefine a KPI.

## Connection

| Item | Design |
|---|---|
| Source | SQL warehouse, schema `finance_mart` (star schema built by `sql/01`–`05`). Locally: `output/finance.duckdb` |
| Portability | SQL is written for DuckDB and kept ANSI-leaning; the Snowflake / SQL Server deltas are noted in each `sql/*.sql` header (`read_csv` → `COPY INTO` / `BULK INSERT`, `generate_series` → `GENERATOR` / tally table, `strftime` → `TO_CHAR` / `FORMAT`) |
| Mode | **Extract (Hyper)**, full refresh. ~40 K fact rows today; a full refresh is cheaper and simpler than incremental at this size |
| Refresh | Nightly after the pipeline succeeds (pipeline calls the Tableau REST API *Run Extract Refresh Task*); **hourly during close days 1–6** so controllers see their adjustments |
| Gate | Refresh is triggered only when `dq_results` has no `FAIL` rows (see `docs/data-quality.md`) |
| Certification | Owner: Finance Systems. Certified badge + description list KPI definitions and the as-of date |

## Logical layer (relationships, not joins)

Tableau relationships keep each fact at its own grain, so AR, AP, GL and budget can share dimensions
without row duplication.

```mermaid
flowchart LR
  DD["dim_date"] --- GL["fact_gl (journal line)"]
  DA["dim_account"] --- GL
  DC["dim_cost_center"] --- GL
  DC --- BU["fact_budget (period x CC x account)"]
  DA --- BU
  CU["dim_customer"] --- AR["fact_ar_invoice (invoice)"]
  AR --- AP2["fact_ar_payment (receipt)"]
  VE["dim_vendor"] --- APB["fact_ap_bill (bill)"]
  DC --- APB
  APB --- APP["fact_ap_payment (payment)"]
  WC["vw_working_capital_monthly"]
  CL["vw_close_metrics"]
  CF["cash_forecast_weekly / _backtest"]
```

| Relationship | Fields | Cardinality / integrity |
|---|---|---|
| fact_gl → dim_date | `date_key` | many-to-one, all records match |
| fact_gl → dim_account | `account_id` | many-to-one, all records match |
| fact_gl → dim_cost_center | `cost_center_id` | many-to-one, *some* records match (balance-sheet lines carry no cost center) |
| fact_budget → dim_cost_center / dim_account | `cost_center_id`, `account_id` | many-to-one, all match |
| fact_ar_invoice → dim_customer | `customer_id` | many-to-one, all match |
| fact_ar_payment → fact_ar_invoice | `invoice_id` | many-to-one, all match (DQ06) |
| fact_ap_bill → dim_vendor / dim_cost_center | `vendor_id`, `cost_center_id` | many-to-one, all match (DQ08) |
| fact_ap_payment → fact_ap_bill | `bill_id` | many-to-one, all match |
| Monthly views, forecast tables | — | stand-alone logical tables (already aggregated; blended by `period` only where a sheet needs both) |

## Grain and key fields

| Table | Grain | Key measures |
|---|---|---|
| `fact_gl` | journal line | `debit`, `credit`, `net_amount` (debit-positive); `is_manual`, `source`, `posted_date` |
| `fact_ar_invoice` | invoice (status as of the as-of date) | `amount`, `paid_amount`, `writeoff_amount`, `open_amount`, `days_to_pay`, `days_late_at_payment`, `aging_bucket` |
| `fact_ar_payment` | receipt | `amount`, `days_from_invoice`, `days_from_due` |
| `fact_ap_bill` | vendor bill | `amount`, `discount_available`, `discount_taken`, `open_amount`, `invoice_number_norm` |
| `fact_ap_payment` | payment | `amount_paid`, `discount_taken`, `amount_cleared` |
| `fact_budget` | period × cost center × account | `budget_amount` |
| `vw_working_capital_monthly` | period | balances, 3-month flows, `dso_days`, `dio_days`, `dpo_days`, `ccc_days` |
| `vw_close_metrics` | period | `close_business_days`, `manual_journal_pct` |
| `vw_subledger_reconciliation` | ledger × period | `subledger_balance`, `gl_balance`, `difference` |
| `vw_ap_duplicate_candidates` | bill pair | `confidence`, `paid_twice` |
| `cash_forecast_weekly` | week (next 13) | `from_open_ar`, `from_new_billings`, `forecast_receipts`, `ap_disbursements` |
| `cash_forecast_backtest` | origin × week | `actual`, `model`, `pooled`, `naive` |

## Security

- **Data source filter (row-level)** — corporate finance sees all business units; BU controllers see their
  own. Groups are synced from the IdP (SCIM):
  ```tableau
  ISMEMBEROF("fin-corporate")
  OR (ISMEMBEROF("fin-bu-na") AND [Bu Id] = "BU-NA")
  OR (ISMEMBEROF("fin-bu-eu") AND [Bu Id] = "BU-EU")
  OR (ISMEMBEROF("fin-bu-ap") AND [Bu Id] = "BU-AP")
  ```
- Customer and vendor names are visible to Finance groups only; the executive workbook uses BU-level
  aggregates and has no customer-level sheet besides "Top overdue customers" (Finance project only).
- Extract is encrypted at rest (Tableau Cloud default). No personal data in the model.

## Naming

Tableau displays snake_case columns as Title Case (`days_late_at_payment` → *Days Late At Payment*);
calculated fields in [`calculated_fields.md`](calculated_fields.md) use those display names.
Calculations are stored in the published data source, not the workbook, so every dashboard shares one definition.
