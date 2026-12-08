# Tableau Calculated Fields & Parameters

All calculations live in the published data source `Finance Warehouse (Certified)` so every workbook uses
one definition. Field names are Tableau display names of the warehouse columns (see `data_source.md`).
Each KPI has a SQL twin in `sql/04_kpi_views.sql` and a Python reference in `python/finance_kpis.py`;
pytest checks the SQL against Python (`python/tests/test_dq_and_reconciliation.py`).

## Parameters

| Parameter | Type | Default | Used for |
|---|---|---|---|
| `p_AsOfDate` | Date | 2026-06-30 | Aging, open balances, YTD / LTM windows |
| `p_VarianceThreshold` | Float, range 0–0.25 step 0.01 | 0.05 | Budget-variance flag and alert |
| `p_DSOWindowMonths` | Integer, list 1 / 3 / 6 / 12 | 3 | Trailing window for DSO / DPO table calcs |
| `p_DuplicateWindowDays` | Integer, range 1–30 | 7 | Duplicate-invoice date window (UI what-if; the certified rule in SQL uses 7) |
| `p_Measure` | String list: Revenue / Opex / Net income | Revenue | Executive trend measure swap |

## 1. Receivables

```tableau
// [Open Amount As Of] — invoice balance at p_AsOfDate (row level, fact_ar_invoice)
IF [Invoice Date] <= [p_AsOfDate] THEN
    [Amount]
    - (IF [Last Payment Date] <= [p_AsOfDate] THEN IFNULL([Paid Amount], 0) ELSE 0 END)
    - (IF [Writeoff Date] <= [p_AsOfDate] THEN IFNULL([Writeoff Amount], 0) ELSE 0 END)
END
```
Purpose: lets the aging and AR sheets be re-run for any as-of date, not just the extract date.

```tableau
// [Days Past Due As Of]
DATEDIFF('day', [Due Date], [p_AsOfDate])
```

```tableau
// [Aging Bucket As Of] — same boundaries as finance_kpis.aging_bucket()
IF [Open Amount As Of] <= 0 OR ISNULL([Open Amount As Of]) THEN NULL
ELSEIF [Days Past Due As Of] <= 0  THEN "0 Current"
ELSEIF [Days Past Due As Of] <= 30 THEN "1-30"
ELSEIF [Days Past Due As Of] <= 60 THEN "31-60"
ELSEIF [Days Past Due As Of] <= 90 THEN "61-90"
ELSE "90+"
END
```

```tableau
// [Customer Avg Days Late] — FIXED LOD: amount-weighted days paid after due, per customer
{ FIXED [Customer Id] :
    SUM(IF [Status] = "Paid" THEN [Amount] * [Days Late At Payment] END)
    / SUM(IF [Status] = "Paid" THEN [Amount] END) }
```
Purpose: customer-level behaviour that stays stable when the view is filtered to a month or segment;
used to colour customers on the "Top overdue" sheet and to rank segments (Public Sector surfaces first).

```tableau
// [Avg Days To Pay (invoice level)] — INCLUDE LOD: average of invoice-level values in any view
AVG({ INCLUDE [Invoice Id] : MAX([Days To Pay]) })
```

```tableau
// [Share of Open AR] — EXCLUDE LOD: segment share of total open AR, unaffected by the segment on rows
SUM([Open Amount As Of]) / SUM({ EXCLUDE [Segment] : SUM([Open Amount As Of]) })
```

```tableau
// [DSO (trailing)] — table calc on vw_working_capital_monthly, computed along Period
SUM([Ar Balance])
/ WINDOW_SUM(SUM([Revenue]), -([p_DSOWindowMonths] - 1), 0)
* WINDOW_SUM(SUM([Days In Month]), -([p_DSOWindowMonths] - 1), 0)
```
Purpose: DSO = ending AR / credit sales in window × days in window. With the default 3 months it equals
`vw_working_capital_monthly.dso_days`.

```tableau
// [CEI %] — Collection Effectiveness Index (vw_cei_monthly)
(SUM([Begin Ar]) + SUM([Credit Sales]) - SUM([End Ar]))
/ (SUM([Begin Ar]) + SUM([Credit Sales]) - SUM([End Current Ar])) * 100
```

```tableau
// [Bad Debt Ratio LTM]
SUM(IF [Writeoff Date] > DATEADD('month', -12, [p_AsOfDate]) AND [Writeoff Date] <= [p_AsOfDate]
       THEN [Writeoff Amount] END)
/ SUM(IF [Invoice Date] > DATEADD('month', -12, [p_AsOfDate]) AND [Invoice Date] <= [p_AsOfDate]
       THEN [Amount] END)
```

## 2. Payables

```tableau
// [DPO (trailing)] — same window logic as DSO, purchases = AP bills
SUM([Ap Balance])
/ WINDOW_SUM(SUM([Purchases]), -([p_DSOWindowMonths] - 1), 0)
* WINDOW_SUM(SUM([Days In Month]), -([p_DSOWindowMonths] - 1), 0)
```

```tableau
// [Cash Conversion Cycle]
[DSO (trailing)]
+ SUM([Inventory Balance]) / WINDOW_SUM(SUM([Cogs]), -([p_DSOWindowMonths] - 1), 0)
  * WINDOW_SUM(SUM([Days In Month]), -([p_DSOWindowMonths] - 1), 0)
- [DPO (trailing)]
```

```tableau
// [Discount Capture Rate] — matured bills from vendors offering early-payment terms
SUM(IF [Discount Pct] > 0 AND [Due Date] <= [p_AsOfDate] THEN [Discount Taken] END)
/ SUM(IF [Discount Pct] > 0 AND [Due Date] <= [p_AsOfDate] THEN [Discount Available] END)
```

```tableau
// [Discount Missed $]
SUM(IF [Discount Pct] > 0 AND [Due Date] <= [p_AsOfDate] AND [Discount Taken] = 0
    THEN [Discount Available] END)
```

```tableau
// [Is Duplicate Invoice Number] — FIXED LOD on the normalized invoice number (Rule A)
{ FIXED [Vendor Id], [Invoice Number Norm] : COUNTD([Bill Id]) } > 1
```
Purpose: flags every bill in a group that shares a vendor and normalized invoice number; the paired,
two-rule list (incl. same amount within N days) comes from `vw_ap_duplicate_candidates`.

## 3. General Ledger, budget and close

```tableau
// [Signed Amount] — natural sign: revenue and liabilities positive when credit-normal
[Net Amount] * (IF [Normal Balance] = "D" THEN 1 ELSE -1 END)
```

```tableau
// [Account Running Balance] — table calc along Period (balance-sheet accounts)
RUNNING_SUM(SUM([Net Amount]))
```

```tableau
// [Is YTD]
DATETRUNC('year', [Je Date]) = DATETRUNC('year', [p_AsOfDate]) AND [Je Date] <= [p_AsOfDate]
```

```tableau
// [Is LTM]
[Je Date] > DATEADD('month', -12, [p_AsOfDate]) AND [Je Date] <= [p_AsOfDate]
```

```tableau
// [Selected Measure] — parameter-driven measure swap for the executive trend
CASE [p_Measure]
    WHEN "Revenue"    THEN SUM(IF [Account Type] = "Revenue" THEN -[Net Amount] END)
    WHEN "Opex"       THEN SUM(IF [Account Type] = "Expense" THEN [Net Amount] END)
    WHEN "Net income" THEN SUM(IF [Fs Type] = "PL" THEN -[Net Amount] END)
END
```

```tableau
// [Budget Variance %] — on the GL/budget relationship (costs and revenue in natural sign)
(SUM([Signed Amount]) - SUM([Budget Amount])) / SUM([Budget Amount])
```

```tableau
// [Variance Status] — drives colour and the data-driven alert
IF [Budget Variance %] > [p_VarianceThreshold] THEN "Over budget"
ELSEIF [Budget Variance %] < -[p_VarianceThreshold] THEN "Under budget"
ELSE "Within threshold"
END
```

```tableau
// [Manual Journal %] — share of journal entries keyed manually (excl. opening balances)
COUNTD(IF [Is Manual] AND [Source] <> "OPENING" THEN [Je Id] END)
/ COUNTD(IF [Source] <> "OPENING" THEN [Je Id] END)
```

```tableau
// [Posted After Period End] — late adjustments posted during the close window
[Posted Date] > DATEADD('day', -1, DATETRUNC('month', DATEADD('month', 1, [Je Date])))
```
Note: business days to close (`close_business_days`) is computed in SQL against `dim_date.is_business_day`
because Tableau has no native network-days function.

## 4. Cash forecast

```tableau
// [Forecast WAPE] — cash_forecast_backtest
SUM(ABS([Model] - [Actual])) / SUM([Actual])
```

```tableau
// [Net Scheduled Cash] — cash_forecast_weekly, cumulative over the 13 weeks
RUNNING_SUM(SUM([Forecast Receipts]) - SUM([Ap Disbursements]))
```
