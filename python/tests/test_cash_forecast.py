"""13-week receivables-based cash forecast: method checks and back-test."""
import numpy as np
import pandas as pd
import pytest

import cash_forecast as cf


def _toy(n=200, lag=30, origin="2025-06-30"):
    o = pd.Timestamp(origin)
    dates = pd.date_range(o - pd.Timedelta(days=360), periods=n, freq="D")
    pay = dates + pd.Timedelta(days=lag)
    return pd.DataFrame({"invoice_id": [f"I{i}" for i in range(n)], "segment": "Enterprise",
                         "invoice_date": dates, "amount": 1000.0,
                         "payment_date": pay.where(pay <= pd.Timestamp("2099-01-01")),
                         "writeoff_date": pd.NaT}), o


def test_lag_profile_recovers_deterministic_lag():
    inv, o = _toy(lag=30)
    p = cf.fit_lag_profiles(inv, o)["Enterprise"]
    assert p.pmf[30] == pytest.approx(1.0)
    assert np.all(np.diff(p.survival) <= 1e-12)          # survival is non-increasing


def test_censoring_does_not_bias_profile():
    # invoices issued in the last 30 days are unpaid at the origin; they must not shorten the lag
    inv, o = _toy(lag=45)
    p = cf.fit_lag_profiles(inv, o)["Enterprise"]
    assert int(np.argmax(p.pmf)) == 45


def test_open_invoice_lands_in_expected_week():
    inv, o = _toy(lag=30)
    one = pd.DataFrame({"invoice_id": ["X"], "segment": ["Enterprise"], "invoice_date": [o - pd.Timedelta(days=20)],
                        "amount": [5000.0], "payment_date": [pd.NaT], "writeoff_date": [pd.NaT]})
    fc = cf.forecast_receipts(pd.concat([inv, one], ignore_index=True), o)
    # lag 30 -> collected on origin + 10 -> week 2 (days 8-14)
    assert fc.from_open_ar.iloc[1] == pytest.approx(5000.0)
    assert fc.from_open_ar.drop(index=1).sum() == pytest.approx(0.0)


def test_no_lookahead(forecast_inputs):
    inv, pay, _ = forecast_inputs
    origin = pd.Timestamp("2025-12-28")
    base = cf.forecast_receipts(inv, origin).forecast.to_numpy()
    shifted = inv.copy()
    future = shifted.payment_date > origin
    shifted.loc[future, "payment_date"] = shifted.loc[future, "payment_date"] + pd.Timedelta(days=60)
    assert np.allclose(base, cf.forecast_receipts(shifted, origin).forecast.to_numpy())


def test_backtest_beats_naive_on_13_week_total(forecast_inputs):
    inv, pay, _ = forecast_inputs
    s = cf.backtest(inv, pay, pd.Timestamp("2026-06-30"))["summary"]
    assert s["origins"] == 10
    assert s["total_13w_ape"]["model"] < s["total_13w_ape"]["naive"]
    assert s["total_13w_ape"]["model"] < 0.05
    assert s["weekly_wape"]["model"] < 0.25


def test_actual_weekly_receipts_windows():
    pay = pd.DataFrame({"payment_date": pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-08", "2025-01-09"]),
                        "amount": [1.0, 2.0, 4.0, 8.0]})
    a = cf.actual_weekly_receipts(pay, pd.Timestamp("2025-01-01"), weeks=2)
    assert a.tolist() == [6.0, 8.0]   # origin day excluded; week 1 = Jan 2-8


def test_forecast_tables_persisted(con, metrics):
    assert con.execute("SELECT COUNT(*) FROM cash_forecast_weekly").fetchone()[0] == 13
    assert con.execute("SELECT COUNT(*) FROM cash_forecast_backtest").fetchone()[0] == 13 * metrics["cash_forecast_backtest"]["origins"]
