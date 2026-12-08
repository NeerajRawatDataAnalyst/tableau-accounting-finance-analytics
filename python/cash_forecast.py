"""Receivables-based 13-week cash receipts forecast with a rolling-origin back-test.

Method
------
1. Lag profile: for each customer segment, estimate the distribution of days from invoice to
   cash with an amount-weighted discrete-time hazard (Kaplan-Meier style), using only
   invoices and payments known at the forecast origin. Unpaid invoices are treated as
   right-censored, so recent invoices do not bias the profile towards fast payers.
2. Open AR: each invoice open at the origin with age ``a`` is collected on day ``k > a`` with
   probability f(k) / S(a+1) (conditional on not having paid yet).
3. New billings: trailing 13-week average billings per segment, spread over business days in
   the horizon, collected with the unconditional lag profile.
4. Back-test: origins every 4 weeks over the last year; compare with actual weekly receipts
   and with a naive baseline (trailing 13-week average receipts) and a pooled (no-segment) profile.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

MAX_LAG = 210          # days; anything not collected by then is treated as uncollectible
HORIZON_WEEKS = 13


@dataclass
class LagProfile:
    pmf: np.ndarray        # f(k): probability (amount-weighted) of collection on day k after invoice
    survival: np.ndarray   # S(k): probability not yet collected before day k (S[0] = 1)


def _known_at(inv: pd.DataFrame, origin: pd.Timestamp) -> pd.DataFrame:
    """Restrict the invoice table to what was known at the origin date."""
    df = inv[inv.invoice_date <= origin].copy()
    df["paid_by_origin"] = df.payment_date.notna() & (df.payment_date <= origin)
    df["written_off_by_origin"] = df.writeoff_date.notna() & (df.writeoff_date <= origin)
    return df


def fit_lag_profiles(inv: pd.DataFrame, origin: pd.Timestamp, lookback_days: int = 365,
                     by_segment: bool = True) -> dict[str, LagProfile]:
    df = _known_at(inv, origin)
    df = df[df.invoice_date > origin - pd.Timedelta(days=lookback_days)]
    age = (origin - df.invoice_date).dt.days.to_numpy()
    lag = (df.payment_date - df.invoice_date).dt.days.to_numpy()
    paid = df.paid_by_origin.to_numpy()
    duration = np.where(paid, lag, age).astype(int).clip(0, MAX_LAG + 1)
    event = paid & (duration <= MAX_LAG)
    keys = df.segment.to_numpy() if by_segment else np.full(len(df), "All")
    w = df.amount.to_numpy(float)
    profiles = {}
    for seg in np.unique(keys):
        m = keys == seg
        n = MAX_LAG + 2
        exits = np.bincount(duration[m], weights=w[m], minlength=n)
        at_risk = exits[::-1].cumsum()[::-1]                     # amount with duration >= k
        events = np.bincount(duration[m & event], weights=w[m & event], minlength=n)
        h = np.divide(events, at_risk, out=np.zeros(n), where=at_risk > 0)[: MAX_LAG + 1]
        surv = np.concatenate([[1.0], np.cumprod(1 - h)])         # length MAX_LAG + 2
        profiles[str(seg)] = LagProfile(pmf=surv[:-1] * h, survival=surv)
    return profiles


def forecast_receipts(inv: pd.DataFrame, origin: pd.Timestamp, weeks: int = HORIZON_WEEKS,
                      by_segment: bool = True) -> pd.DataFrame:
    """Expected receipts per week; week w covers origin+7w+1 .. origin+7w+7."""
    origin = pd.Timestamp(origin)
    prof = fit_lag_profiles(inv, origin, by_segment=by_segment)
    horizon = weeks * 7
    open_part = np.zeros(weeks)
    new_part = np.zeros(weeks)
    df = _known_at(inv, origin)
    seg_key = (lambda s: s) if by_segment else (lambda s: "All")

    # 1) open receivables at origin
    open_ar = df[~df.paid_by_origin & ~df.written_off_by_origin]
    for r in open_ar.itertuples():
        p = prof.get(seg_key(r.segment))
        a = (origin - r.invoice_date).days
        if p is None or a >= MAX_LAG or p.survival[a + 1] <= 1e-9:
            continue
        ks = np.arange(a + 1, min(a + horizon, MAX_LAG) + 1)
        probs = p.pmf[ks] / p.survival[a + 1]
        np.add.at(open_part, (ks - a - 1) // 7, r.amount * probs)

    # 2) new billings (trailing 13-week run-rate per segment, on business days)
    recent = df[df.invoice_date > origin - pd.Timedelta(days=91)]
    weekly_billing = recent.groupby(recent.segment.map(seg_key)).amount.sum() / 13.0
    bdays = pd.bdate_range(origin + pd.Timedelta(days=1), origin + pd.Timedelta(days=horizon))
    for seg, wk_amt in weekly_billing.items():
        p = prof.get(seg)
        if p is None:
            continue
        daily = wk_amt / 5.0
        for d in bdays:
            off = (d - origin).days                         # 1..horizon
            ks = np.arange(0, min(horizon - off, MAX_LAG) + 1)
            np.add.at(new_part, (off + ks - 1) // 7, daily * p.pmf[ks])

    starts = [origin + pd.Timedelta(days=7 * w + 1) for w in range(weeks)]
    return pd.DataFrame({"week_start": starts, "from_open_ar": open_part, "from_new_billings": new_part,
                         "forecast": open_part + new_part})


def actual_weekly_receipts(payments: pd.DataFrame, origin: pd.Timestamp, weeks: int = HORIZON_WEEKS) -> np.ndarray:
    off = (payments.payment_date - pd.Timestamp(origin)).dt.days.to_numpy()
    m = (off >= 1) & (off <= weeks * 7)
    return np.bincount((off[m] - 1) // 7, weights=payments.amount.to_numpy(float)[m], minlength=weeks)[:weeks]


def naive_forecast(payments: pd.DataFrame, origin: pd.Timestamp, weeks: int = HORIZON_WEEKS) -> np.ndarray:
    """Trailing 13-week average weekly receipts, held flat."""
    hist = actual_weekly_receipts(payments, pd.Timestamp(origin) - pd.Timedelta(days=91), 13)
    return np.full(weeks, hist.mean())


def backtest(inv: pd.DataFrame, payments: pd.DataFrame, as_of: pd.Timestamp,
             first_origin: str = "2025-06-29", step_weeks: int = 4) -> dict:
    as_of = pd.Timestamp(as_of)
    origins = []
    o = pd.Timestamp(first_origin)
    while o + pd.Timedelta(days=HORIZON_WEEKS * 7) <= as_of:
        origins.append(o)
        o += pd.Timedelta(weeks=step_weeks)
    rows = []
    for o in origins:
        model = forecast_receipts(inv, o).forecast.to_numpy()
        pooled = forecast_receipts(inv, o, by_segment=False).forecast.to_numpy()
        naive = naive_forecast(payments, o)
        actual = actual_weekly_receipts(payments, o)
        for w in range(HORIZON_WEEKS):
            rows.append(dict(origin=o.date().isoformat(), week=w + 1, actual=actual[w], model=model[w],
                             pooled=pooled[w], naive=naive[w]))
    bt = pd.DataFrame(rows)

    def wape(col):
        return float((bt[col] - bt.actual).abs().sum() / bt.actual.sum())

    def total_ape(col):
        t = bt.groupby("origin")[[col, "actual"]].sum()
        return float(((t[col] - t.actual).abs() / t.actual).mean())

    def bias(col):
        return float((bt[col] - bt.actual).sum() / bt.actual.sum())

    summary = {
        "origins": len(origins), "first_origin": origins[0].date().isoformat(),
        "last_origin": origins[-1].date().isoformat(), "horizon_weeks": HORIZON_WEEKS,
        "weekly_wape": {c: round(wape(c), 4) for c in ("model", "pooled", "naive")},
        "total_13w_ape": {c: round(total_ape(c), 4) for c in ("model", "pooled", "naive")},
        "bias": {c: round(bias(c), 4) for c in ("model", "pooled", "naive")},
    }
    return {"summary": summary, "detail": bt}


def scheduled_ap_disbursements(bills: pd.DataFrame, as_of: pd.Timestamp, weeks: int = HORIZON_WEEKS) -> np.ndarray:
    """Open AP at the as-of date, scheduled on the discount deadline (if still available) else the due date."""
    as_of = pd.Timestamp(as_of)
    open_b = bills[bills.status == "Open"].copy()
    use_disc = open_b.discount_deadline.notna() & (open_b.discount_deadline > as_of)
    pay_on = open_b.due_date.where(~use_disc, open_b.discount_deadline)
    amt = open_b.open_amount.where(~use_disc, open_b.open_amount - open_b.discount_available)
    off = (pay_on - as_of).dt.days.clip(lower=1).to_numpy()      # overdue items go in week 1
    m = off <= weeks * 7
    return np.bincount((off[m] - 1) // 7, weights=amt.to_numpy(float)[m], minlength=weeks)[:weeks]
