-- =====================================================================
-- 04_kpi_views.sql  -  reporting views consumed by the Tableau data source
-- All balances are debit-positive unless the column says otherwise.
-- =====================================================================

-- Closed/reportable periods
CREATE OR REPLACE VIEW vw_periods AS
SELECT period, MIN(month_start) AS month_start, MAX(month_end) AS month_end,
       COUNT(*) AS days_in_month,
       COUNT(*) FILTER (WHERE is_business_day) AS business_days
FROM dim_date
WHERE date BETWEEN (SELECT history_start_date FROM etl_parameters) AND (SELECT as_of_date FROM etl_parameters)
GROUP BY period;

-- Period activity per account on a full period x account grid
CREATE OR REPLACE VIEW vw_account_period_activity AS
WITH act AS (
    SELECT period, account_id, SUM(debit) AS period_debit, SUM(credit) AS period_credit
    FROM fact_gl GROUP BY period, account_id
)
SELECT p.period, p.month_end, a.account_id, a.fs_type,
       COALESCE(act.period_debit, 0)  AS period_debit,
       COALESCE(act.period_credit, 0) AS period_credit,
       COALESCE(act.period_debit, 0) - COALESCE(act.period_credit, 0) AS period_net
FROM vw_periods p
CROSS JOIN dim_account a
LEFT JOIN act ON act.period = p.period AND act.account_id = a.account_id;

-- Trial balance: balance-sheet accounts cumulative, P&L accounts year-to-date,
-- prior-year P&L rolled into retained earnings (3000) so every period nets to zero.
CREATE OR REPLACE VIEW vw_trial_balance AS
WITH b AS (
    SELECT *, CAST(left(period, 4) AS INTEGER) AS fiscal_year,
           SUM(period_net) OVER (PARTITION BY account_id ORDER BY period ROWS UNBOUNDED PRECEDING) AS cum_net,
           SUM(period_net) OVER (PARTITION BY account_id, left(period, 4) ORDER BY period
                                 ROWS UNBOUNDED PRECEDING) AS ytd_net
    FROM vw_account_period_activity
), pl_year AS (
    SELECT CAST(left(period, 4) AS INTEGER) AS fiscal_year, SUM(period_net) AS pl_net
    FROM vw_account_period_activity WHERE fs_type = 'PL' GROUP BY 1
), prior_pl AS (
    SELECT y.fiscal_year, COALESCE(SUM(p.pl_net), 0) AS prior_years_pl
    FROM pl_year y LEFT JOIN pl_year p ON p.fiscal_year < y.fiscal_year
    GROUP BY y.fiscal_year
)
SELECT b.period, b.month_end, b.account_id, a.account_name, a.account_type, b.fs_type,
       b.period_debit, b.period_credit, b.period_net,
       CASE WHEN b.fs_type = 'PL' THEN b.ytd_net
            WHEN b.account_id = 3000 THEN b.cum_net + pp.prior_years_pl
            ELSE b.cum_net END AS closing_balance
FROM b
JOIN dim_account a USING (account_id)
JOIN prior_pl pp USING (fiscal_year);

-- Monthly P&L summary (natural sign: revenue positive, costs positive)
CREATE OR REPLACE VIEW vw_pnl_monthly AS
SELECT period,
       -SUM(period_net) FILTER (WHERE a.account_type = 'Revenue')       AS revenue,
       SUM(period_net)  FILTER (WHERE a.account_type = 'Cost of Sales') AS cogs,
       SUM(period_net)  FILTER (WHERE a.account_type = 'Expense')       AS opex,
       -SUM(period_net) FILTER (WHERE a.account_type = 'Other Income')  AS other_income,
       -SUM(period_net) FILTER (WHERE a.fs_type = 'PL')                 AS net_income
FROM vw_account_period_activity v
JOIN dim_account a USING (account_id)
GROUP BY period;

-- Working capital & cash conversion cycle (trailing 3-month flow basis)
CREATE OR REPLACE VIEW vw_working_capital_monthly AS
WITH bal AS (
    SELECT period,
           SUM(closing_balance) FILTER (WHERE account_id = 1000)  AS cash_balance,
           SUM(closing_balance) FILTER (WHERE account_id = 1100)  AS ar_balance,
           SUM(closing_balance) FILTER (WHERE account_id = 1200)  AS inventory_balance,
           -SUM(closing_balance) FILTER (WHERE account_id = 2000) AS ap_balance
    FROM vw_trial_balance GROUP BY period
), flows AS (
    SELECT p.period, p.days_in_month, m.revenue, m.cogs,
           COALESCE((SELECT SUM(amount) FROM fact_ap_bill b WHERE strftime(b.bill_date, '%Y-%m') = p.period), 0)
               AS purchases
    FROM vw_periods p JOIN vw_pnl_monthly m USING (period)
), roll AS (
    SELECT f.*, b.cash_balance, b.ar_balance, b.inventory_balance, b.ap_balance,
           SUM(revenue)       OVER w AS revenue_3m,
           SUM(cogs)          OVER w AS cogs_3m,
           SUM(purchases)     OVER w AS purchases_3m,
           SUM(days_in_month) OVER w AS days_3m,
           COUNT(*)           OVER w AS months_in_window
    FROM flows f JOIN bal b USING (period)
    WINDOW w AS (ORDER BY period ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
)
SELECT period, cash_balance, ar_balance, inventory_balance, ap_balance,
       revenue, cogs, purchases, revenue_3m, cogs_3m, purchases_3m, days_3m,
       CASE WHEN months_in_window = 3 THEN round(ar_balance / revenue_3m * days_3m, 1) END        AS dso_days,
       CASE WHEN months_in_window = 3 THEN round(inventory_balance / cogs_3m * days_3m, 1) END    AS dio_days,
       CASE WHEN months_in_window = 3 THEN round(ap_balance / purchases_3m * days_3m, 1) END      AS dpo_days,
       CASE WHEN months_in_window = 3 THEN round(ar_balance / revenue_3m * days_3m
                                                 + inventory_balance / cogs_3m * days_3m
                                                 - ap_balance / purchases_3m * days_3m, 1) END   AS ccc_days
FROM roll;

-- AR subledger snapshot at every month end (drives CEI, aging trend, reconciliation)
CREATE OR REPLACE VIEW vw_ar_snapshot_monthly AS
SELECT p.period, p.month_end, i.invoice_id, i.customer_id, i.segment, i.bu_id, i.due_date, i.amount,
       i.amount
         - CASE WHEN i.last_payment_date <= p.month_end THEN i.paid_amount ELSE 0 END
         - CASE WHEN i.writeoff_date     <= p.month_end THEN i.writeoff_amount ELSE 0 END AS open_amount,
       datediff('day', i.due_date, p.month_end) AS days_past_due
FROM vw_periods p
JOIN fact_ar_invoice i ON i.invoice_date <= p.month_end;

-- Collection Effectiveness Index (monthly)
-- CEI = (Begin AR + Credit sales - End AR) / (Begin AR + Credit sales - End current AR)
CREATE OR REPLACE VIEW vw_cei_monthly AS
WITH s AS (
    SELECT period,
           SUM(open_amount) AS end_ar,
           SUM(open_amount) FILTER (WHERE days_past_due <= 0) AS end_current_ar,
           SUM(open_amount) FILTER (WHERE days_past_due > 90) AS end_ar_90_plus
    FROM vw_ar_snapshot_monthly GROUP BY period
), sales AS (
    SELECT strftime(invoice_date, '%Y-%m') AS period, SUM(amount) AS credit_sales
    FROM fact_ar_invoice GROUP BY 1
), j AS (
    SELECT s.*, sales.credit_sales, COALESCE(LAG(end_ar) OVER (ORDER BY s.period), 0) AS begin_ar
    FROM s JOIN sales USING (period)
)
SELECT period, begin_ar, credit_sales, end_ar, end_current_ar, end_ar_90_plus,
       round(100 * (begin_ar + credit_sales - end_ar) / NULLIF(begin_ar + credit_sales - end_current_ar, 0), 1)
           AS cei_pct
FROM j;

-- AR aging as of the reporting date
CREATE OR REPLACE VIEW vw_ar_aging AS
SELECT segment, aging_bucket, COUNT(*) AS open_invoices, SUM(open_amount) AS open_amount
FROM fact_ar_invoice
WHERE status = 'Open'
GROUP BY segment, aging_bucket;

-- Payment behaviour and segment DSO (last 3 months)
CREATE OR REPLACE VIEW vw_ar_segment_kpis AS
WITH params AS (SELECT as_of_date FROM etl_parameters),
pay AS (
    SELECT i.segment,
           SUM(i.amount * i.days_to_pay) / SUM(i.amount)          AS wavg_days_to_pay,
           SUM(i.amount * i.days_late_at_payment) / SUM(i.amount) AS wavg_days_late,
           AVG(CASE WHEN i.days_late_at_payment > 0 THEN 1.0 ELSE 0 END) AS share_paid_late
    FROM fact_ar_invoice i WHERE i.status = 'Paid' GROUP BY i.segment
), dso AS (
    SELECT i.segment,
           SUM(i.open_amount) FILTER (WHERE i.status = 'Open') AS open_ar,
           SUM(i.amount) FILTER (WHERE i.invoice_date > (SELECT as_of_date FROM params) - INTERVAL 91 DAY) AS sales_91d
    FROM fact_ar_invoice i GROUP BY i.segment
)
SELECT segment, round(wavg_days_to_pay, 1) AS wavg_days_to_pay, round(wavg_days_late, 1) AS wavg_days_late,
       round(share_paid_late, 3) AS share_paid_late, open_ar, sales_91d,
       round(open_ar / sales_91d * 91, 1) AS segment_dso_days
FROM pay JOIN dso USING (segment);

-- Bad debt: write-offs vs revenue
CREATE OR REPLACE VIEW vw_bad_debt_monthly AS
SELECT p.period, COALESCE(SUM(w.writeoff_amount), 0) AS writeoffs, m.revenue,
       round(COALESCE(SUM(w.writeoff_amount), 0) / m.revenue, 5) AS writeoff_ratio
FROM vw_periods p
JOIN vw_pnl_monthly m USING (period)
LEFT JOIN fact_ar_invoice w ON strftime(w.writeoff_date, '%Y-%m') = p.period
GROUP BY p.period, m.revenue;

-- Early-payment discount capture: bills from vendors offering terms whose due date has passed
-- (open past-due bills count as missed; bills not yet due are excluded to avoid selection bias)
CREATE OR REPLACE VIEW vw_ap_discount_capture AS
SELECT strftime(b.bill_date, '%Y-%m') AS period,
       COUNT(*) AS eligible_bills,
       COUNT(*) FILTER (WHERE b.discount_taken > 0) AS bills_discount_taken,
       SUM(b.discount_available) AS discount_available,
       SUM(b.discount_taken) AS discount_taken,
       round(SUM(b.discount_taken) / NULLIF(SUM(b.discount_available), 0), 4) AS capture_rate
FROM fact_ap_bill b
WHERE b.discount_pct > 0 AND b.due_date <= (SELECT as_of_date FROM etl_parameters)
GROUP BY 1;

-- Duplicate vendor invoice candidates
--   Rule A (high): same vendor + same normalized invoice number
--   Rule B (medium): same vendor + cost center + amount, bill dates within 7 days
CREATE OR REPLACE VIEW vw_ap_duplicate_candidates AS
WITH pairs AS (
    SELECT a.bill_id AS original_bill_id, b.bill_id AS suspect_bill_id, a.vendor_id,
           a.invoice_number AS original_invoice_number, b.invoice_number AS suspect_invoice_number,
           a.amount, a.bill_date AS original_bill_date, b.bill_date AS suspect_bill_date,
           a.invoice_number_norm = b.invoice_number_norm AS rule_a_match,
           (a.cost_center_id = b.cost_center_id AND a.amount = b.amount
            AND abs(datediff('day', a.bill_date, b.bill_date)) <= 7) AS rule_b_match,
           b.status AS suspect_status
    FROM fact_ap_bill a
    JOIN fact_ap_bill b ON a.vendor_id = b.vendor_id AND a.bill_id < b.bill_id
)
SELECT *, CASE WHEN rule_a_match THEN 'High' ELSE 'Medium' END AS confidence,
       suspect_status = 'Paid' AS paid_twice
FROM pairs
WHERE rule_a_match OR rule_b_match;

-- Budget vs actual (natural sign: revenue and costs positive)
CREATE OR REPLACE VIEW vw_budget_vs_actual AS
WITH actual AS (
    SELECT g.period, g.cost_center_id, g.account_id, SUM(g.net_amount * a.natural_sign) AS actual_amount
    FROM fact_gl g JOIN dim_account a USING (account_id)
    WHERE a.fs_type = 'PL' AND g.cost_center_id IS NOT NULL
    GROUP BY ALL
), budget AS (
    SELECT period, cost_center_id, account_id, budget_amount FROM fact_budget
    WHERE period <= (SELECT strftime(as_of_date, '%Y-%m') FROM etl_parameters)
)
SELECT COALESCE(a.period, b.period) AS period,
       COALESCE(a.cost_center_id, b.cost_center_id) AS cost_center_id,
       COALESCE(a.account_id, b.account_id) AS account_id,
       da.account_type,
       COALESCE(a.actual_amount, 0) AS actual_amount,
       COALESCE(b.budget_amount, 0) AS budget_amount,
       COALESCE(a.actual_amount, 0) - COALESCE(b.budget_amount, 0) AS variance,
       round((COALESCE(a.actual_amount, 0) - COALESCE(b.budget_amount, 0)) / NULLIF(b.budget_amount, 0), 4)
           AS variance_pct
FROM actual a
FULL OUTER JOIN budget b ON a.period = b.period AND a.cost_center_id = b.cost_center_id AND a.account_id = b.account_id
JOIN dim_account da ON da.account_id = COALESCE(a.account_id, b.account_id);

-- Operating-expense variance by cost center (costs only)
CREATE OR REPLACE VIEW vw_cost_center_opex_variance AS
SELECT v.period, v.cost_center_id, cc.cost_center_name, cc.bu_id,
       SUM(actual_amount) AS actual_opex, SUM(budget_amount) AS budget_opex,
       SUM(actual_amount) - SUM(budget_amount) AS variance,
       round((SUM(actual_amount) - SUM(budget_amount)) / NULLIF(SUM(budget_amount), 0), 4) AS variance_pct
FROM vw_budget_vs_actual v
JOIN dim_cost_center cc USING (cost_center_id)
WHERE v.account_type = 'Expense'
GROUP BY ALL;

-- Month-end close: business days to close and manual-journal share
CREATE OR REPLACE VIEW vw_close_metrics AS
WITH je AS (
    SELECT period, je_id, ANY_VALUE(is_manual) AS is_manual, ANY_VALUE(posted_date) AS posted_date,
           ANY_VALUE(source) AS source, SUM(debit) AS je_amount
    FROM fact_gl WHERE source <> 'OPENING' GROUP BY period, je_id
), agg AS (
    SELECT period, MAX(posted_date) AS close_complete_date, COUNT(*) AS journal_count,
           COUNT(*) FILTER (WHERE is_manual) AS manual_journal_count,
           SUM(je_amount) FILTER (WHERE is_manual) AS manual_amount, SUM(je_amount) AS total_amount
    FROM je GROUP BY period
)
SELECT a.period, p.month_end, a.close_complete_date,
       (SELECT COUNT(*) FROM dim_date d
         WHERE d.is_business_day AND d.date > p.month_end AND d.date <= a.close_complete_date) AS close_business_days,
       a.journal_count, a.manual_journal_count,
       round(a.manual_journal_count / a.journal_count, 4) AS manual_journal_pct,
       round(a.manual_amount / a.total_amount, 4) AS manual_amount_pct
FROM agg a JOIN vw_periods p USING (period);

-- Subledger-to-GL reconciliation (AR control 1100, AP control 2000)
CREATE OR REPLACE VIEW vw_subledger_reconciliation AS
WITH ar_sub AS (
    SELECT period, SUM(open_amount) AS subledger_balance FROM vw_ar_snapshot_monthly GROUP BY period
), ap_sub AS (
    SELECT p.period,
           SUM(b.amount) - COALESCE(SUM(b.cleared_amount) FILTER (WHERE b.payment_date <= p.month_end), 0)
               AS subledger_balance
    FROM vw_periods p JOIN fact_ap_bill b ON b.bill_date <= p.month_end
    GROUP BY p.period
), gl AS (
    SELECT period, account_id, closing_balance FROM vw_trial_balance WHERE account_id IN (1100, 2000)
)
SELECT 'AR' AS ledger, s.period, s.subledger_balance, g.closing_balance AS gl_balance,
       round(g.closing_balance - s.subledger_balance, 2) AS difference
FROM ar_sub s JOIN gl g ON g.period = s.period AND g.account_id = 1100
UNION ALL
SELECT 'AP', s.period, s.subledger_balance, -g.closing_balance,
       round(-g.closing_balance - s.subledger_balance, 2)
FROM ap_sub s JOIN gl g ON g.period = s.period AND g.account_id = 2000;

-- Weekly cash receipts (actuals) for the forecast back-test and Tableau
CREATE OR REPLACE VIEW vw_weekly_receipts AS
SELECT CAST(date_trunc('week', payment_date) AS DATE) AS week_start, SUM(amount) AS receipts
FROM fact_ar_payment GROUP BY 1;
