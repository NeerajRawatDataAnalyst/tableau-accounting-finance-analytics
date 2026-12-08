-- =====================================================================
-- 02_dimensions.sql  -  conformed dimensions for the finance star schema
-- Snowflake portability: generate_series -> TABLE(GENERATOR(ROWCOUNT => n)) + DATEADD;
-- strftime -> TO_CHAR; dayofweek -> DAYOFWEEKISO.
-- =====================================================================

CREATE OR REPLACE TABLE dim_date AS
WITH d AS (
    SELECT CAST(ts AS DATE) AS dt
    FROM generate_series(TIMESTAMP '2024-01-01', TIMESTAMP '2026-12-31', INTERVAL 1 DAY) AS t(ts)
)
SELECT CAST(strftime(dt, '%Y%m%d') AS INTEGER) AS date_key,
       dt                                       AS date,
       year(dt)                                 AS fiscal_year,      -- fiscal year = calendar year
       quarter(dt)                              AS fiscal_quarter,
       month(dt)                                AS month_num,
       strftime(dt, '%b')                       AS month_name,
       strftime(dt, '%Y-%m')                    AS period,
       CAST(date_trunc('month', dt) AS DATE)    AS month_start,
       last_day(dt)                             AS month_end,
       CAST(date_trunc('week', dt) AS DATE)     AS week_start,       -- ISO week (Monday)
       isodow(dt)                               AS iso_day_of_week,
       isodow(dt) <= 5                          AS is_business_day
FROM d;

CREATE OR REPLACE TABLE dim_account AS
SELECT account_id, account_name, account_type, fs_type, normal_balance, rollup,
       CASE WHEN normal_balance = 'D' THEN 1 ELSE -1 END AS natural_sign,
       account_id IN (1100, 2000) AS is_subledger_control
FROM stg_accounts;

CREATE OR REPLACE TABLE dim_cost_center AS
SELECT c.cost_center_id, c.cost_center_name, c.cost_center_function, c.bu_id, b.bu_name, b.region
FROM stg_cost_centers c
JOIN stg_business_units b USING (bu_id);

CREATE OR REPLACE TABLE dim_customer AS
SELECT c.customer_id, c.customer_name, c.segment, c.bu_id, b.bu_name, c.payment_terms, c.terms_days, c.credit_limit
FROM stg_customers c
JOIN stg_business_units b USING (bu_id);

CREATE OR REPLACE TABLE dim_vendor AS
SELECT vendor_id, vendor_name, category, default_account_id, payment_terms, terms_days, discount_pct, discount_days,
       discount_pct > 0 AS offers_early_pay_discount
FROM stg_vendors;
