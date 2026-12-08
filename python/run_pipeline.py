"""Local runner: builds the finance warehouse in DuckDB, runs DQ checks, KPIs and the cash
forecast back-test, and writes metrics/metrics.json (+ metrics/dashboard_data.json for the mockups).

Usage (from the repo root):
    python python/generate_data.py          # optional - sample-data/ is committed
    python python/run_pipeline.py           # builds output/finance.duckdb and metrics/*.json
    python python/run_pipeline.py --memory  # in-memory build, no database file
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cash_forecast as cf  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
SQL_DIR = REPO / "sql"
SQL_FILES = ["01_staging.sql", "02_dimensions.sql", "03_facts.sql", "04_kpi_views.sql", "05_dq_checks.sql"]
AS_OF = "2026-06-30"


def build(db_path: str = ":memory:", data_dir: Path = REPO / "sample-data", as_of: str = AS_OF):
    con = duckdb.connect(db_path)
    for name in SQL_FILES:
        sql = (SQL_DIR / name).read_text(encoding="utf-8")
        sql = sql.replace("{{DATA_DIR}}", data_dir.as_posix()).replace("{{AS_OF}}", as_of)
        con.execute(sql)
    return con


def q(con, sql: str) -> pd.DataFrame:
    return con.execute(sql).df()


def scalar(con, sql: str):
    return con.execute(sql).fetchone()[0]


def load_forecast_inputs(con):
    inv = q(con, """SELECT invoice_id, segment, invoice_date, amount,
                           CASE WHEN status = 'Paid' THEN last_payment_date END AS payment_date, writeoff_date
                    FROM fact_ar_invoice""")
    for c in ("invoice_date", "payment_date", "writeoff_date"):
        inv[c] = pd.to_datetime(inv[c])
    inv["amount"] = inv.amount.astype(float)
    pay = q(con, "SELECT payment_date, amount FROM fact_ar_payment")
    pay["payment_date"] = pd.to_datetime(pay.payment_date)
    pay["amount"] = pay.amount.astype(float)
    bills = q(con, "SELECT * FROM fact_ap_bill")
    for c in ("bill_date", "due_date", "discount_deadline", "payment_date"):
        bills[c] = pd.to_datetime(bills[c])
    for c in ("amount", "open_amount", "discount_available"):
        bills[c] = bills[c].astype(float)
    return inv, pay, bills


def duplicate_detection_quality(con, planted: dict) -> dict:
    cand = q(con, "SELECT suspect_bill_id, original_bill_id, confidence, paid_twice, amount FROM vw_ap_duplicate_candidates")
    truth = set(zip(planted["original_bill_ids"], planted["duplicate_bill_ids"]))
    found = set(zip(cand.original_bill_id, cand.suspect_bill_id))
    tp = len(found & truth)
    return {
        "candidates": len(cand),
        "high_confidence": int((cand.confidence == "High").sum()),
        "medium_confidence": int((cand.confidence == "Medium").sum()),
        "planted": len(truth), "true_positives": tp,
        "precision": round(tp / len(found), 4) if found else None,
        "recall": round(tp / len(truth), 4),
        "paid_twice_count": int(cand.paid_twice.sum()),
        "paid_twice_amount": round(float(cand[cand.paid_twice].amount.astype(float).sum()), 2),
    }


def collect(con, as_of: str = AS_OF) -> tuple[dict, dict]:
    planted = json.loads((REPO / "sample-data" / "planted_signals.json").read_text(encoding="utf-8"))
    f = lambda x: None if x is None or pd.isna(x) else round(float(x), 4)  # noqa: E731

    counts = {t: scalar(con, f"SELECT COUNT(*) FROM {t}") for t in
              ["fact_gl", "fact_ar_invoice", "fact_ar_payment", "fact_ap_bill", "fact_ap_payment", "fact_budget",
               "dim_customer", "dim_vendor", "dim_cost_center", "dim_account"]}
    counts["journal_entries"] = scalar(con, "SELECT COUNT(DISTINCT je_id) FROM fact_gl")
    dq = q(con, "SELECT * FROM dq_results")

    wc = q(con, "SELECT * FROM vw_working_capital_monthly ORDER BY period")
    pnl = q(con, "SELECT * FROM vw_pnl_monthly ORDER BY period")
    last, prior = wc.iloc[-1], wc[wc.period == "2025-06"].iloc[0]
    cei = q(con, "SELECT * FROM vw_cei_monthly ORDER BY period")
    seg = q(con, "SELECT * FROM vw_ar_segment_kpis ORDER BY wavg_days_late DESC")
    aging = q(con, "SELECT * FROM vw_ar_aging ORDER BY segment, aging_bucket")
    bad = q(con, "SELECT * FROM vw_bad_debt_monthly ORDER BY period")
    disc = q(con, "SELECT * FROM vw_ap_discount_capture ORDER BY period")
    close = q(con, "SELECT * FROM vw_close_metrics ORDER BY period")
    recon = q(con, "SELECT * FROM vw_subledger_reconciliation ORDER BY ledger, period")
    ccv = q(con, """SELECT cost_center_id, cost_center_name, SUM(actual_opex) actual, SUM(budget_opex) budget,
                           (SUM(actual_opex) - SUM(budget_opex)) / SUM(budget_opex) AS variance_pct
                    FROM vw_cost_center_opex_variance WHERE period >= '2025-07'
                    GROUP BY ALL ORDER BY variance_pct DESC""")
    cc230 = q(con, """SELECT period, actual_opex, budget_opex, variance_pct FROM vw_cost_center_opex_variance
                      WHERE cost_center_id = 'CC-230' ORDER BY period""")
    rev_bva = q(con, """SELECT period, SUM(actual_amount) actual, SUM(budget_amount) budget FROM vw_budget_vs_actual
                        WHERE account_type = 'Revenue' GROUP BY period ORDER BY period""")
    ltm = pnl.tail(12)
    ar_breaks = recon[(recon.ledger == "AR") & (recon.difference.abs() > 0.005)]
    ap_breaks = recon[(recon.ledger == "AP") & (recon.difference.abs() > 0.005)]
    dups = duplicate_detection_quality(con, planted["duplicate_invoices"])

    inv, pay, bills = load_forecast_inputs(con)
    t0 = time.perf_counter()
    bt = cf.backtest(inv, pay, pd.Timestamp(as_of))
    bt_secs = time.perf_counter() - t0
    fwd = cf.forecast_receipts(inv, pd.Timestamp(as_of))
    fwd["ap_disbursements"] = cf.scheduled_ap_disbursements(bills, pd.Timestamp(as_of))
    # persist forecast outputs so the Tableau data source can read them like any other table
    bt_detail = bt["detail"]
    con.register("fwd_df", fwd)
    con.register("bt_df", bt_detail)
    con.execute("CREATE OR REPLACE TABLE cash_forecast_weekly AS SELECT CAST(week_start AS DATE) AS week_start, "
                "from_open_ar, from_new_billings, forecast AS forecast_receipts, ap_disbursements FROM fwd_df")
    con.execute("CREATE OR REPLACE TABLE cash_forecast_backtest AS SELECT CAST(origin AS DATE) AS origin, week, "
                "actual, model, pooled, naive FROM bt_df")
    con.unregister("fwd_df")
    con.unregister("bt_df")

    open_ar = float(scalar(con, "SELECT SUM(open_amount) FROM fact_ar_invoice WHERE status = 'Open'"))
    ar_90 = float(scalar(con, "SELECT COALESCE(SUM(open_amount), 0) FROM fact_ar_invoice WHERE aging_bucket = '90+'"))
    cap = q(con, "SELECT SUM(discount_taken) t, SUM(discount_available) a FROM vw_ap_discount_capture").iloc[0]

    metrics = {
        "as_of_date": as_of,
        "row_counts": counts,
        "data_quality": {"checks": len(dq), "pass": int((dq.status == "PASS").sum()),
                         "warn": int((dq.status == "WARN").sum()), "fail": int((dq.status == "FAIL").sum()),
                         "results": dq.to_dict(orient="records")},
        "working_capital_latest": {
            "period": last.period, "dso_days": f(last.dso_days), "dio_days": f(last.dio_days),
            "dpo_days": f(last.dpo_days), "ccc_days": f(last.ccc_days), "cash_balance": f(last.cash_balance),
            "ar_balance": f(last.ar_balance), "ap_balance": f(last.ap_balance)},
        "working_capital_2025_06": {"dso_days": f(prior.dso_days), "dio_days": f(prior.dio_days),
                                    "dpo_days": f(prior.dpo_days), "ccc_days": f(prior.ccc_days)},
        "pnl_ltm": {"revenue": f(ltm.revenue.sum()), "opex": f(ltm.opex.sum()), "cogs": f(ltm.cogs.sum()),
                    "net_income": f(ltm.net_income.sum())},
        "receivables": {
            "open_ar": round(open_ar, 2), "ar_90_plus": round(ar_90, 2), "ar_90_plus_share": f(ar_90 / open_ar),
            "cei_latest": f(cei.cei_pct.iloc[-1]), "cei_avg_ltm": f(cei.cei_pct.tail(12).mean()),
            "bad_debt_ratio_ltm": f(bad.tail(12).writeoffs.sum() / bad.tail(12).revenue.sum()),
            "writeoffs_total": f(bad.writeoffs.sum()),
            "segments": seg.assign(open_ar=seg.open_ar.astype(float), sales_91d=seg.sales_91d.astype(float))
                           .to_dict(orient="records"),
            "slowest_segment": seg.iloc[0].segment,
        },
        "payables": {"discount_capture_rate": f(float(cap.t) / float(cap.a)),
                     "discount_taken_total": f(cap.t), "discount_missed_total": f(float(cap.a) - float(cap.t)),
                     "duplicate_detection": dups},
        "budget_vs_actual_since_2025_07": {
            "most_over_budget_cost_center": ccv.iloc[0].cost_center_id,
            "cost_centers": ccv.assign(actual=ccv.actual.astype(float), budget=ccv.budget.astype(float))
                               .round(4).to_dict(orient="records")},
        "close": {
            "close_days_first_6m_avg": f(close.close_business_days.head(6).mean()),
            "close_days_last_6m_avg": f(close.close_business_days.tail(6).mean()),
            "manual_journal_pct_first_6m": f(close.manual_journal_pct.head(6).mean()),
            "manual_journal_pct_last_6m": f(close.manual_journal_pct.tail(6).mean())},
        "reconciliation": {
            "ar_periods_out_of_balance": len(ar_breaks),
            "ar_first_break_period": ar_breaks.period.min() if len(ar_breaks) else None,
            "ar_break_amount": f(ar_breaks.difference.iloc[0]) if len(ar_breaks) else 0.0,
            "ap_periods_out_of_balance": len(ap_breaks)},
        "cash_forecast_backtest": {**bt["summary"], "runtime_seconds": round(bt_secs, 2)},
        "cash_forecast_next_13w": {"receipts": f(fwd.forecast.sum()), "ap_disbursements": f(fwd.ap_disbursements.sum())},
    }

    def recs(df):
        return json.loads(df.to_json(orient="records", date_format="iso"))

    top_overdue = q(con, """SELECT c.customer_name, c.segment, SUM(i.open_amount) AS overdue,
                                   MAX(i.days_past_due_as_of) AS max_days_past_due
                            FROM fact_ar_invoice i JOIN dim_customer c USING (customer_id)
                            WHERE i.status = 'Open' AND i.days_past_due_as_of > 0
                            GROUP BY ALL ORDER BY overdue DESC LIMIT 8""")
    dup_table = q(con, """SELECT d.suspect_bill_id, d.original_bill_id, v.vendor_name, d.original_invoice_number,
                                 d.suspect_invoice_number, d.amount, d.confidence, d.paid_twice
                          FROM vw_ap_duplicate_candidates d JOIN dim_vendor v USING (vendor_id)
                          ORDER BY d.suspect_bill_date DESC LIMIT 8""")
    last_origin = bt["detail"][bt["detail"].origin == bt["summary"]["last_origin"]]
    dashboard = {
        "working_capital": recs(wc), "pnl": recs(pnl), "revenue_bva": recs(rev_bva), "cei": recs(cei),
        "aging": recs(aging), "segments": recs(seg), "top_overdue": recs(top_overdue), "bad_debt": recs(bad),
        "discount_capture": recs(disc), "duplicates": recs(dup_table), "cc_variance": recs(ccv),
        "cc230": recs(cc230), "close": recs(close), "reconciliation": recs(recon),
        "backtest_detail": recs(bt["detail"]), "backtest_last_origin": recs(last_origin),
        "forward_forecast": recs(fwd),
    }
    return metrics, dashboard


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--memory", action="store_true", help="build in memory instead of output/finance.duckdb")
    args = ap.parse_args()
    t0 = time.perf_counter()
    if args.memory:
        db = ":memory:"
    else:
        (REPO / "output").mkdir(exist_ok=True)
        db = str(REPO / "output" / "finance.duckdb")
        Path(db).unlink(missing_ok=True)
    con = build(db)
    build_secs = time.perf_counter() - t0
    metrics, dashboard = collect(con)
    metrics["build_seconds"] = round(build_secs, 2)
    out = REPO / "metrics"
    out.mkdir(exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, default=str) + "\n", encoding="utf-8")
    (out / "dashboard_data.json").write_text(json.dumps(dashboard, default=str) + "\n", encoding="utf-8")
    print(q(con, "SELECT check_id, status, failed_rows, check_name FROM dq_results").to_string(index=False))
    wc = metrics["working_capital_latest"]
    print(f"\nDSO {wc['dso_days']}  DIO {wc['dio_days']}  DPO {wc['dpo_days']}  CCC {wc['ccc_days']}  ({wc['period']})")
    print("Backtest:", json.dumps(metrics["cash_forecast_backtest"]))
    print(f"Build {build_secs:.2f}s -> {out / 'metrics.json'}")


if __name__ == "__main__":
    main()
