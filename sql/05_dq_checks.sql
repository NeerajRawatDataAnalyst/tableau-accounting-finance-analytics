-- =====================================================================
-- 05_dq_checks.sql  -  data-quality & accounting-control checks
-- severity 'error' blocks publication of the Tableau extract;
-- severity 'warn' publishes but raises an exception item for Finance.
-- =====================================================================

CREATE OR REPLACE VIEW dq_results AS
WITH checks AS (
    SELECT 'DQ01' AS check_id, 'Every journal entry balances (debits = credits)' AS check_name, 'error' AS severity,
           (SELECT COUNT(*) FROM (SELECT je_id FROM fact_gl GROUP BY je_id
                                  HAVING abs(SUM(debit) - SUM(credit)) > 0.005)) AS failed_rows
    UNION ALL
    SELECT 'DQ02', 'Trial balance nets to zero in every period', 'error',
           (SELECT COUNT(*) FROM (SELECT period FROM vw_trial_balance GROUP BY period
                                  HAVING abs(SUM(closing_balance)) > 0.005))
    UNION ALL
    SELECT 'DQ03', 'AR subledger reconciles to GL control 1100 (periods out of balance)', 'warn',
           (SELECT COUNT(*) FROM vw_subledger_reconciliation WHERE ledger = 'AR' AND abs(difference) > 0.005)
    UNION ALL
    SELECT 'DQ04', 'AP subledger reconciles to GL control 2000 (periods out of balance)', 'warn',
           (SELECT COUNT(*) FROM vw_subledger_reconciliation WHERE ledger = 'AP' AND abs(difference) > 0.005)
    UNION ALL
    SELECT 'DQ05', 'Duplicate vendor invoice candidates', 'warn',
           (SELECT COUNT(*) FROM vw_ap_duplicate_candidates)
    UNION ALL
    SELECT 'DQ06', 'AR payments reference an existing invoice', 'error',
           (SELECT COUNT(*) FROM stg_ar_payments p LEFT JOIN stg_ar_invoices i USING (invoice_id)
             WHERE i.invoice_id IS NULL)
    UNION ALL
    SELECT 'DQ07', 'No invoice over-applied (payments + write-offs <= amount)', 'error',
           (SELECT COUNT(*) FROM fact_ar_invoice WHERE open_amount < -0.005)
    UNION ALL
    SELECT 'DQ08', 'AP bills reference valid vendor, cost center and account', 'error',
           (SELECT COUNT(*) FROM stg_ap_bills b
             LEFT JOIN dim_vendor v USING (vendor_id)
             LEFT JOIN dim_cost_center c USING (cost_center_id)
             LEFT JOIN dim_account a USING (account_id)
             WHERE v.vendor_id IS NULL OR c.cost_center_id IS NULL OR a.account_id IS NULL)
    UNION ALL
    SELECT 'DQ09', 'P&L journal lines carry a cost center', 'error',
           (SELECT COUNT(*) FROM fact_gl g JOIN dim_account a USING (account_id)
             WHERE a.fs_type = 'PL' AND g.cost_center_id IS NULL)
    UNION ALL
    SELECT 'DQ10', 'Primary keys unique (invoice, receipt, bill, journal line)', 'error',
           (SELECT (SELECT COUNT(*) - COUNT(DISTINCT invoice_id) FROM stg_ar_invoices)
                 + (SELECT COUNT(*) - COUNT(DISTINCT payment_id) FROM stg_ar_payments)
                 + (SELECT COUNT(*) - COUNT(DISTINCT bill_id) FROM stg_ap_bills)
                 + (SELECT COUNT(*) - COUNT(DISTINCT (je_id, line_no)) FROM stg_gl_lines))
    UNION ALL
    SELECT 'DQ11', 'Transaction dates inside the reporting window', 'error',
           (SELECT COUNT(*) FROM fact_gl, etl_parameters
             WHERE je_date < history_start_date OR je_date > as_of_date)
         + (SELECT COUNT(*) FROM stg_ar_payments, etl_parameters WHERE payment_date > as_of_date)
         + (SELECT COUNT(*) FROM stg_ap_payments, etl_parameters WHERE payment_date > as_of_date)
    UNION ALL
    SELECT 'DQ12', 'Every cost center with actuals has a budget for the period', 'warn',
           (SELECT COUNT(*) FROM (SELECT DISTINCT period, cost_center_id FROM vw_budget_vs_actual
                                   WHERE actual_amount <> 0) a
             WHERE NOT EXISTS (SELECT 1 FROM fact_budget b
                                WHERE b.period = a.period AND b.cost_center_id = a.cost_center_id))
    UNION ALL
    SELECT 'DQ13', 'Subledger amounts are positive', 'error',
           (SELECT COUNT(*) FROM stg_ar_invoices WHERE amount <= 0)
         + (SELECT COUNT(*) FROM stg_ap_bills WHERE amount <= 0)
         + (SELECT COUNT(*) FROM stg_ar_payments WHERE amount <= 0)
    UNION ALL
    SELECT 'DQ14', 'Manual journals have a named (non-service) poster', 'error',
           (SELECT COUNT(*) FROM stg_journal_entries WHERE is_manual AND posted_by LIKE 'svc_%')
)
SELECT check_id, check_name, severity, failed_rows,
       CASE WHEN failed_rows = 0 THEN 'PASS' WHEN severity = 'warn' THEN 'WARN' ELSE 'FAIL' END AS status
FROM checks
ORDER BY check_id;
