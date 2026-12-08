"""Data-quality rules, trial balance and subledger-to-GL reconciliation."""
import pytest

import run_pipeline


def test_no_error_severity_check_fails(con):
    failed = con.execute("SELECT check_id FROM dq_results WHERE status = 'FAIL'").fetchall()
    assert failed == []


def test_expected_warnings_only(con):
    warns = {r[0] for r in con.execute("SELECT check_id FROM dq_results WHERE status = 'WARN'").fetchall()}
    assert warns == {"DQ03", "DQ05"}  # planted reconciliation break + planted duplicate invoices


def test_trial_balance_is_zero_every_period(con):
    rows = con.execute("SELECT period, SUM(closing_balance) FROM vw_trial_balance GROUP BY period").fetchall()
    assert len(rows) == 30
    assert all(abs(float(v)) < 0.005 for _, v in rows)


def test_pl_resets_each_fiscal_year(con):
    # January YTD for a P&L account equals January activity
    ytd, act = con.execute("""SELECT closing_balance, period_net FROM vw_trial_balance
                              WHERE period = '2025-01' AND account_id = 6000""").fetchone()
    assert ytd == act


def test_ar_reconciliation_break_recovered(con, planted):
    brk = planted["reconciliation_break"]
    rows = con.execute("""SELECT period, difference FROM vw_subledger_reconciliation
                          WHERE ledger = 'AR' AND abs(difference) > 0.005 ORDER BY period""").fetchall()
    assert rows[0][0] == brk["period"]
    assert all(float(d) == pytest.approx(-brk["amount"]) for _, d in rows)   # GL lower than subledger
    assert [p for p, _ in rows] == [p for (p,) in con.execute(
        "SELECT period FROM vw_periods WHERE period >= ? ORDER BY period", [brk["period"]]).fetchall()]


def test_ap_subledger_reconciles(con):
    assert con.execute("""SELECT MAX(abs(difference)) FROM vw_subledger_reconciliation
                          WHERE ledger = 'AP'""").fetchone()[0] < 0.005


def test_unbalanced_journal_is_caught():
    c = run_pipeline.build(":memory:")
    c.execute("""INSERT INTO fact_gl (je_id, line_no, je_date, date_key, period, source, is_manual, posted_date,
                                      posted_by, description, account_id, bu_id, cost_center_id, debit, credit, net_amount)
                 VALUES ('JE-TEST', 1, DATE '2025-05-15', 20250515, '2025-05', 'MANUAL', true, DATE '2025-05-15',
                         'usr_test', 'one-sided entry', 6300, 'BU-NA', 'CC-110', 100, 0, 100)""")
    res = dict(c.execute("SELECT check_id, status FROM dq_results").fetchall())
    assert res["DQ01"] == "FAIL" and res["DQ02"] == "FAIL"
    c.close()


def test_orphan_payment_is_caught():
    c = run_pipeline.build(":memory:")
    c.execute("""INSERT INTO stg_ar_payments VALUES ('RCP-X', 'INV-NOPE', 'C-0001', DATE '2025-01-02', 10, 'ACH')""")
    assert c.execute("SELECT status FROM dq_results WHERE check_id = 'DQ06'").fetchone()[0] == "FAIL"
    c.close()


def test_aging_buckets_sql_match_python(con):
    from finance_kpis import aging_bucket
    rows = con.execute("SELECT days_past_due_as_of, aging_bucket FROM fact_ar_invoice WHERE status = 'Open'").fetchall()
    assert rows
    assert all(aging_bucket(d) == b for d, b in rows)


def test_invoice_number_normalization_sql_matches_python(con):
    from finance_kpis import normalize_invoice_number
    rows = con.execute("SELECT invoice_number, invoice_number_norm FROM fact_ap_bill").fetchall()
    assert all(normalize_invoice_number(r) == n for r, n in rows)


def test_dso_dpo_sql_match_python(con):
    from finance_kpis import dpo, dso
    r = con.execute("""SELECT ar_balance, revenue_3m, ap_balance, purchases_3m, days_3m, dso_days, dpo_days
                       FROM vw_working_capital_monthly WHERE period = '2026-06'""").fetchone()
    ar, rev, ap, pur, days, dso_sql, dpo_sql = (float(x) for x in r)
    assert dso(ar, rev, int(days)) == pytest.approx(dso_sql, abs=0.05)
    assert dpo(ap, pur, int(days)) == pytest.approx(dpo_sql, abs=0.05)
    assert days == 30 + 31 + 30  # Apr-Jun


def test_cei_sql_matches_python(con):
    from finance_kpis import collection_effectiveness_index
    r = con.execute("""SELECT begin_ar, credit_sales, end_ar, end_current_ar, cei_pct FROM vw_cei_monthly
                       WHERE period = '2026-03'""").fetchone()
    b, s, e, ec, cei = (float(x) for x in r)
    assert collection_effectiveness_index(b, s, e, ec) == pytest.approx(cei, abs=0.05)
