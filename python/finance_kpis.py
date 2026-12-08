"""Pure-Python reference implementations of the finance KPIs.

The SQL views (sql/04_kpi_views.sql) and Tableau calculations (tableau/calculated_fields.md)
implement the same definitions; tests cross-check them against these functions.
"""
from __future__ import annotations

import re

AGING_BUCKETS = ["0 Current", "1-30", "31-60", "61-90", "90+"]


def aging_bucket(days_past_due: int) -> str:
    """Bucket an open item by days past due (<= 0 means not yet due)."""
    if days_past_due <= 0:
        return "0 Current"
    if days_past_due <= 30:
        return "1-30"
    if days_past_due <= 60:
        return "31-60"
    if days_past_due <= 90:
        return "61-90"
    return "90+"


def _days_ratio(balance: float, flow: float, days: int) -> float:
    if flow <= 0:
        raise ValueError("flow over the period must be positive")
    return balance / flow * days


def dso(ar_balance: float, credit_sales: float, days: int) -> float:
    """Days Sales Outstanding = ending AR / credit sales in period x days in period."""
    return _days_ratio(ar_balance, credit_sales, days)


def dpo(ap_balance: float, purchases: float, days: int) -> float:
    """Days Payables Outstanding = ending AP / purchases in period x days in period."""
    return _days_ratio(ap_balance, purchases, days)


def dio(inventory_balance: float, cogs: float, days: int) -> float:
    """Days Inventory Outstanding = ending inventory / COGS in period x days in period."""
    return _days_ratio(inventory_balance, cogs, days)


def cash_conversion_cycle(dso_days: float, dio_days: float, dpo_days: float) -> float:
    return dso_days + dio_days - dpo_days


def collection_effectiveness_index(begin_ar: float, credit_sales: float, end_ar: float,
                                   end_current_ar: float) -> float:
    """CEI (%) = (begin AR + sales - end AR) / (begin AR + sales - end current AR) x 100."""
    denom = begin_ar + credit_sales - end_current_ar
    if denom <= 0:
        raise ValueError("collectible receivables must be positive")
    return 100.0 * (begin_ar + credit_sales - end_ar) / denom


def discount_capture_rate(discount_taken: float, discount_available: float) -> float:
    return 0.0 if discount_available == 0 else discount_taken / discount_available


def normalize_invoice_number(invoice_number: str) -> str:
    """Upper-case, keep alphanumerics, drop leading zeros of the numeric part (mirrors fact_ap_bill)."""
    s = re.sub(r"[^A-Za-z0-9]", "", invoice_number).upper()
    return re.sub(r"^([A-Z]*)0+", r"\1", s)


def is_duplicate_pair(a: dict, b: dict, window_days: int = 7) -> str | None:
    """Return 'High' / 'Medium' / None for two bills (dicts with vendor_id, invoice_number,
    cost_center_id, amount, bill_date as datetime.date)."""
    if a["vendor_id"] != b["vendor_id"]:
        return None
    if normalize_invoice_number(a["invoice_number"]) == normalize_invoice_number(b["invoice_number"]):
        return "High"
    if (a["cost_center_id"] == b["cost_center_id"] and round(a["amount"], 2) == round(b["amount"], 2)
            and abs((a["bill_date"] - b["bill_date"]).days) <= window_days):
        return "Medium"
    return None
