# Tableau Workbook Design Spec — `Accounting & Finance Analytics`

**Status: design spec — .twbx to be added.** No workbook binary is committed. The PNGs in
[`../dashboard-screenshots/`](../dashboard-screenshots/) are design mockups rendered from the demo data
(HTML/SVG), not Tableau screenshots.

| Item | Design |
|---|---|
| Data source | Published, certified `Finance Warehouse (Certified)` — see [`data_source.md`](data_source.md) |
| Calculations | Stored in the data source — see [`calculated_fields.md`](calculated_fields.md) |
| Site / project | Tableau Cloud · project `Finance / Certified` (data source) and `Finance / Dashboards` (workbook) |
| Size | Fixed 1600 × 900 dashboards; phone layouts for Executive Overview and Cash Forecast |
| Global filters | Business Unit (applied to all sheets using related data sources), Period (single value, default = latest closed period) |
| Parameters | `p_AsOfDate`, `p_VarianceThreshold`, `p_DSOWindowMonths`, `p_DuplicateWindowDays`, `p_Measure` |

## Dashboards and sheets

### 1. Executive Overview
| Sheet | Viz | Fields |
|---|---|---|
| KPI tiles | 7 BANs | Revenue LTM, Net income LTM, Cash, DSO, DPO, CCC, CEI |
| Revenue vs budget | Bars + reference line per month (one axis) | `Selected Measure`, `Budget Amount`, Period |
| Working-capital days | 3 lines, one axis (days) | `DSO (trailing)`, DIO, `DPO (trailing)` |
| Opex & net income | Side-by-side bars | Opex, Net income by Period |
| CCC trend | Line | `Cash Conversion Cycle` |

Actions: clicking a month on *Revenue vs budget* filters the other sheets (filter action, *keep filtered values*).

### 2. Receivables & Collections
| Sheet | Viz | Fields |
|---|---|---|
| Aging by segment | Stacked bar, sequential blue by bucket | `Open Amount As Of`, `Aging Bucket As Of`, Segment |
| Days paid after due | Horizontal bar | `Customer Avg Days Late` aggregated by Segment |
| CEI trend | Line + 80 % reference line | `CEI %` |
| Top overdue customers | Text table, top 8 by overdue | Customer, Segment, `Open Amount As Of`, max `Days Past Due As Of` |

Actions: select a segment → highlight the aging bar and filter the customer table; *Go to URL* action on a
customer opens the collections-system record (URL template only, no data passed beyond the customer id).

### 3. Payables & Controls
| Sheet | Viz | Fields |
|---|---|---|
| Discount capture | Bars by bill quarter + overall reference line | `Discount Capture Rate`, `Discount Missed $` |
| DPO trend | Line | `DPO (trailing)` |
| Duplicate candidates | Text table with confidence pill | `vw_ap_duplicate_candidates` |
| Vendor drill | Tooltip viz (bills by month for the hovered vendor) | `Amount`, Bill Date |

### 4. Budget vs Actual
| Sheet | Viz | Fields |
|---|---|---|
| Variance by cost center | Diverging bar, orange = over / blue = under | `Budget Variance %`, `Variance Status` |
| Selected CC trend | Bars (actual) + dashed line (budget), one axis | `Signed Amount`, `Budget Amount` |
| Largest variances | Text table | CC, actual, budget, variance, % |

Actions: selecting a cost center on the diverging bar drives the trend sheet (filter action); a
`p_VarianceThreshold` slider recolours bars.

### 5. Month-End Close & Controls
| Sheet | Viz | Fields |
|---|---|---|
| Close days | Bars + 5-day target line | `close_business_days` |
| Manual-journal share | Line | `Manual Journal %` |
| DQ & control checks | Text table with status pill | `dq_results` |
| Subledger reconciliation | Bars of `difference` by ledger and period | `vw_subledger_reconciliation` |

### 6. 13-Week Cash Forecast
| Sheet | Viz | Fields |
|---|---|---|
| Back-test, latest origin | Bars (actual) + model and naive lines | `cash_forecast_backtest` |
| Next 13 weeks | Grouped bars: receipts from open AR, from new billings, scheduled AP | `cash_forecast_weekly` |
| Back-test table | 13-week totals by origin with errors | `Forecast WAPE` |

## Executive reporting

- **Subscriptions:** Executive Overview PDF to the CFO group on business day 6 at 07:00 (after the close
  refresh); Receivables page to collections leads every Monday.
- **Data-driven alerts:** `Budget Variance %` > `p_VarianceThreshold` on any cost center (owner + FP&A);
  CEI below 70 %; DQ03/DQ04 reconciliation difference ≠ 0; duplicate-candidate count > 0 (AP lead).
- **Certified source only:** the workbook is published without embedded extracts; if the data source
  fails its DQ gate the refresh is skipped and the dashboards keep the last good extract, with the as-of
  date shown in every header.
