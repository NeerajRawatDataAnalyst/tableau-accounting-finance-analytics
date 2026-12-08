-- =====================================================================
-- 01_staging.sql  -  typed staging tables over the landed CSV extracts
-- Dialect: DuckDB (local runner). {{DATA_DIR}} and {{AS_OF}} are substituted
-- by python/run_pipeline.py.
-- Snowflake: replace read_csv(...) with COPY INTO stg_* FROM @landing_stage
--            FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1).
-- SQL Server: BULK INSERT / ADF copy into the same stg_* tables.
-- =====================================================================

CREATE OR REPLACE TABLE etl_parameters AS
SELECT CAST('{{AS_OF}}' AS DATE) AS as_of_date,
       CAST('2024-01-01' AS DATE) AS history_start_date;

CREATE OR REPLACE TABLE stg_business_units AS
SELECT CAST(bu_id AS VARCHAR) AS bu_id, CAST(bu_name AS VARCHAR) AS bu_name, CAST(region AS VARCHAR) AS region
FROM read_csv('{{DATA_DIR}}/business_units.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_cost_centers AS
SELECT cost_center_id, cost_center_name, bu_id, "function" AS cost_center_function
FROM read_csv('{{DATA_DIR}}/cost_centers.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_accounts AS
SELECT CAST(account_id AS INTEGER) AS account_id, account_name, account_type, fs_type, normal_balance, rollup
FROM read_csv('{{DATA_DIR}}/accounts.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_customers AS
SELECT customer_id, customer_name, segment, bu_id, payment_terms,
       CAST(terms_days AS INTEGER) AS terms_days, CAST(credit_limit AS DECIMAL(18, 2)) AS credit_limit
FROM read_csv('{{DATA_DIR}}/customers.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_vendors AS
SELECT vendor_id, vendor_name, category, CAST(default_account_id AS INTEGER) AS default_account_id,
       payment_terms, CAST(terms_days AS INTEGER) AS terms_days,
       CAST(discount_pct AS DECIMAL(6, 4)) AS discount_pct, CAST(discount_days AS INTEGER) AS discount_days
FROM read_csv('{{DATA_DIR}}/vendors.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_ar_invoices AS
SELECT invoice_id, customer_id, bu_id, cost_center_id, CAST(revenue_account_id AS INTEGER) AS revenue_account_id,
       CAST(invoice_date AS DATE) AS invoice_date, CAST(due_date AS DATE) AS due_date,
       CAST(amount AS DECIMAL(18, 2)) AS amount
FROM read_csv('{{DATA_DIR}}/ar_invoices.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_ar_payments AS
SELECT payment_id, invoice_id, customer_id, CAST(payment_date AS DATE) AS payment_date,
       CAST(amount AS DECIMAL(18, 2)) AS amount, method
FROM read_csv('{{DATA_DIR}}/ar_payments.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_ar_writeoffs AS
SELECT writeoff_id, invoice_id, customer_id, CAST(writeoff_date AS DATE) AS writeoff_date,
       CAST(amount AS DECIMAL(18, 2)) AS amount, reason
FROM read_csv('{{DATA_DIR}}/ar_writeoffs.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_ap_bills AS
SELECT bill_id, vendor_id, invoice_number, bu_id, cost_center_id, CAST(account_id AS INTEGER) AS account_id,
       CAST(bill_date AS DATE) AS bill_date, CAST(due_date AS DATE) AS due_date,
       CAST(amount AS DECIMAL(18, 2)) AS amount
FROM read_csv('{{DATA_DIR}}/ap_bills.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_ap_payments AS
SELECT ap_payment_id, bill_id, vendor_id, CAST(payment_date AS DATE) AS payment_date,
       CAST(amount_paid AS DECIMAL(18, 2)) AS amount_paid, CAST(discount_taken AS DECIMAL(18, 2)) AS discount_taken
FROM read_csv('{{DATA_DIR}}/ap_payments.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_journal_entries AS
SELECT je_id, CAST(je_date AS DATE) AS je_date, period, source, (lower(is_manual) = 'true') AS is_manual,
       CAST(posted_date AS DATE) AS posted_date, posted_by, bu_id, description
FROM read_csv('{{DATA_DIR}}/journal_entries.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_gl_lines AS
SELECT je_id, CAST(line_no AS INTEGER) AS line_no, CAST(account_id AS INTEGER) AS account_id, bu_id,
       NULLIF(cost_center_id, '') AS cost_center_id,
       CAST(debit AS DECIMAL(18, 2)) AS debit, CAST(credit AS DECIMAL(18, 2)) AS credit
FROM read_csv('{{DATA_DIR}}/gl_lines.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stg_budget AS
SELECT period, cost_center_id, CAST(account_id AS INTEGER) AS account_id,
       CAST(budget_amount AS DECIMAL(18, 2)) AS budget_amount
FROM read_csv('{{DATA_DIR}}/budget.csv', header = true, all_varchar = true);
