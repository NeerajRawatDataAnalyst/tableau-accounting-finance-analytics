-- =====================================================================
-- 03_facts.sql  -  fact tables (star schema) at their natural grain
--   fact_gl            : one row per journal line
--   fact_ar_invoice    : one row per customer invoice (status as of as_of_date)
--   fact_ar_payment    : one row per cash receipt applied to an invoice
--   fact_ap_bill       : one row per vendor bill (status as of as_of_date)
--   fact_ap_payment    : one row per bill payment
--   fact_budget        : period x cost center x account
-- =====================================================================

CREATE OR REPLACE TABLE fact_gl AS
SELECT l.je_id, l.line_no, h.je_date,
       CAST(strftime(h.je_date, '%Y%m%d') AS INTEGER) AS date_key,
       h.period, h.source, h.is_manual, h.posted_date, h.posted_by, h.description,
       l.account_id, l.bu_id, l.cost_center_id, l.debit, l.credit,
       l.debit - l.credit AS net_amount                      -- debit-positive
FROM stg_gl_lines l
JOIN stg_journal_entries h USING (je_id);

CREATE OR REPLACE TABLE fact_ar_payment AS
SELECT p.payment_id, p.invoice_id, p.customer_id, p.payment_date,
       CAST(strftime(p.payment_date, '%Y%m%d') AS INTEGER) AS date_key,
       p.amount, p.method,
       datediff('day', i.invoice_date, p.payment_date) AS days_from_invoice,
       datediff('day', i.due_date, p.payment_date)     AS days_from_due
FROM stg_ar_payments p
JOIN stg_ar_invoices i USING (invoice_id);

CREATE OR REPLACE TABLE fact_ar_invoice AS
WITH paid AS (
    SELECT invoice_id, SUM(amount) AS paid_amount, MAX(payment_date) AS last_payment_date
    FROM stg_ar_payments GROUP BY invoice_id
), wo AS (
    SELECT invoice_id, SUM(amount) AS writeoff_amount, MAX(writeoff_date) AS writeoff_date
    FROM stg_ar_writeoffs GROUP BY invoice_id
), base AS (
    SELECT i.*, c.segment, c.terms_days,
           COALESCE(p.paid_amount, 0)     AS paid_amount, p.last_payment_date,
           COALESCE(w.writeoff_amount, 0) AS writeoff_amount, w.writeoff_date,
           (SELECT as_of_date FROM etl_parameters) AS as_of_date
    FROM stg_ar_invoices i
    JOIN stg_customers c USING (customer_id)
    LEFT JOIN paid p USING (invoice_id)
    LEFT JOIN wo w USING (invoice_id)
)
SELECT invoice_id, customer_id, segment, bu_id, cost_center_id, revenue_account_id,
       invoice_date, CAST(strftime(invoice_date, '%Y%m%d') AS INTEGER) AS date_key,
       due_date, terms_days, amount, paid_amount, last_payment_date, writeoff_amount, writeoff_date,
       amount - paid_amount - writeoff_amount AS open_amount,
       CASE WHEN writeoff_amount > 0 THEN 'Written off'
            WHEN amount - paid_amount <= 0 THEN 'Paid'
            ELSE 'Open' END AS status,
       CASE WHEN last_payment_date IS NOT NULL AND amount - paid_amount <= 0
            THEN datediff('day', invoice_date, last_payment_date) END AS days_to_pay,
       CASE WHEN last_payment_date IS NOT NULL AND amount - paid_amount <= 0
            THEN datediff('day', due_date, last_payment_date) END AS days_late_at_payment,
       greatest(datediff('day', due_date, as_of_date), 0) AS days_past_due_as_of,
       CASE WHEN amount - paid_amount - writeoff_amount <= 0 THEN NULL
            WHEN datediff('day', due_date, as_of_date) <= 0 THEN '0 Current'
            WHEN datediff('day', due_date, as_of_date) <= 30 THEN '1-30'
            WHEN datediff('day', due_date, as_of_date) <= 60 THEN '31-60'
            WHEN datediff('day', due_date, as_of_date) <= 90 THEN '61-90'
            ELSE '90+' END AS aging_bucket
FROM base;

CREATE OR REPLACE TABLE fact_ap_payment AS
SELECT p.ap_payment_id, p.bill_id, p.vendor_id, p.payment_date,
       CAST(strftime(p.payment_date, '%Y%m%d') AS INTEGER) AS date_key,
       p.amount_paid, p.discount_taken, p.amount_paid + p.discount_taken AS amount_cleared,
       datediff('day', b.bill_date, p.payment_date) AS days_from_bill,
       datediff('day', b.due_date, p.payment_date)  AS days_from_due
FROM stg_ap_payments p
JOIN stg_ap_bills b USING (bill_id);

CREATE OR REPLACE TABLE fact_ap_bill AS
WITH paid AS (
    SELECT bill_id, SUM(amount_cleared) AS cleared_amount, SUM(discount_taken) AS discount_taken,
           MAX(payment_date) AS payment_date
    FROM fact_ap_payment GROUP BY bill_id
)
SELECT b.bill_id, b.vendor_id, b.invoice_number,
       -- normalized invoice number: upper-case, alphanumerics only, leading zeros of the numeric part removed
       regexp_replace(upper(regexp_replace(b.invoice_number, '[^A-Za-z0-9]', '', 'g')), '^([A-Z]*)0+', '\1')
           AS invoice_number_norm,
       b.bu_id, b.cost_center_id, b.account_id, b.bill_date,
       CAST(strftime(b.bill_date, '%Y%m%d') AS INTEGER) AS date_key,
       b.due_date, b.amount, v.discount_pct, v.discount_days,
       CASE WHEN v.discount_pct > 0 THEN b.bill_date + v.discount_days END AS discount_deadline,
       round(b.amount * v.discount_pct, 2) AS discount_available,
       COALESCE(p.cleared_amount, 0) AS cleared_amount,
       COALESCE(p.discount_taken, 0) AS discount_taken,
       p.payment_date,
       b.amount - COALESCE(p.cleared_amount, 0) AS open_amount,
       CASE WHEN b.amount - COALESCE(p.cleared_amount, 0) <= 0 THEN 'Paid' ELSE 'Open' END AS status
FROM stg_ap_bills b
JOIN stg_vendors v USING (vendor_id)
LEFT JOIN paid p USING (bill_id);

CREATE OR REPLACE TABLE fact_budget AS
SELECT b.period, CAST(strptime(b.period || '-01', '%Y-%m-%d') AS DATE) AS month_start,
       b.cost_center_id, cc.bu_id, b.account_id, b.budget_amount
FROM stg_budget b
JOIN dim_cost_center cc USING (cost_center_id);
