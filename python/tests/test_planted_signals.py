"""The analysis layer must recover every signal planted by the generator."""


def test_slow_paying_segment_recovered(con, planted):
    rows = con.execute("SELECT segment, wavg_days_late, segment_dso_days FROM vw_ar_segment_kpis "
                       "ORDER BY wavg_days_late DESC").fetchall()
    seg, late, seg_dso = rows[0]
    assert seg == planted["slow_paying_segment"]["segment"]
    assert late > 35 and all(r[1] < 15 for r in rows[1:])
    assert seg_dso == max(r[2] for r in rows)


def test_duplicate_invoices_recovered(metrics):
    d = metrics["payables"]["duplicate_detection"]
    assert d["precision"] == 1.0          # no legitimate recurring bills flagged
    assert d["recall"] >= 0.9
    assert d["paid_twice_count"] >= 10


def test_recurring_same_amount_bills_not_flagged(con):
    # monthly rent and per-cost-center SaaS fees share amounts but must not be flagged
    n = con.execute("""SELECT COUNT(*) FROM vw_ap_duplicate_candidates d JOIN dim_vendor v USING (vendor_id)
                       WHERE v.category IN ('Landlord', 'IT & Software')""").fetchone()[0]
    assert n == 0


def test_over_budget_cost_center_recovered(metrics, planted):
    ccs = metrics["budget_vs_actual_since_2025_07"]["cost_centers"]
    assert ccs[0]["cost_center_id"] == planted["over_budget_cost_center"]["cost_center_id"]
    assert ccs[0]["variance_pct"] > 0.10
    assert all(abs(c["variance_pct"]) < 0.05 for c in ccs[1:])


def test_overspend_starts_in_planted_period(con, planted):
    rows = dict(con.execute("""SELECT period, variance_pct FROM vw_cost_center_opex_variance
                               WHERE cost_center_id = 'CC-230'""").fetchall())
    start = planted["over_budget_cost_center"]["from_period"]
    before = [v for p, v in rows.items() if p < start]
    after = [v for p, v in rows.items() if p >= start]
    # monthly noise (bill timing, reclasses) is ~+/-5%; compare the regime averages
    assert abs(sum(float(v) for v in before) / len(before)) < 0.03
    assert sum(float(v) for v in after) / len(after) > 0.10
    assert sum(float(v) > 0 for v in after) >= len(after) - 1


def test_close_days_and_manual_share_trend_down(con, planted):
    rows = con.execute("SELECT period, close_business_days, manual_journal_pct FROM vw_close_metrics "
                       "ORDER BY period").fetchall()
    first = [r for r in rows[:6]]
    last = [r for r in rows[-6:]]
    assert sum(r[1] for r in first) / 6 - sum(r[1] for r in last) / 6 >= 2
    assert sum(float(r[2]) for r in first) / 6 > 0.33 and sum(float(r[2]) for r in last) / 6 < 0.22
    # measured close days track the generator's schedule within one business day
    target = planted["close_days_target"]
    assert all(abs(r[1] - target[r[0]]) <= 1 for r in rows)
