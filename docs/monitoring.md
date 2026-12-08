# Monitoring

| Signal | Source | Threshold | Action |
|---|---|---|---|
| Pipeline run status and duration | runner exit code, `metrics.json.build_seconds` (0.9 s locally on demo data) | failure, or > 10× baseline | Page Finance Systems |
| DQ errors | `dq_results` where `status = 'FAIL'` | any | Block extract refresh; keep last good extract |
| DQ warnings | `dq_results` where `status = 'WARN'` | any new | Ticket to the owning team (AR reconciliation → GL accountant; duplicates → AP lead) |
| Extract refresh | Tableau Cloud job history / REST API | failed or > 30 min | Retry once, then alert |
| Data freshness | as-of date shown on every dashboard header | > 1 business day stale outside close | Alert data source owner |
| Forecast accuracy | `cash_forecast_backtest` | rolling 13-week total error > 5 % for 3 origins | Review lag profiles (customer mix shift, new payment terms) |
| Row counts | `metrics.json.row_counts` | ± 30 % vs prior run | Investigate extract completeness |

Operational view: the *Month-End Close & Controls* dashboard doubles as the data-health page (DQ table,
reconciliation differences, close status).
