"""Unit tests for KPI maths (no database)."""
from datetime import date

import pytest

import finance_kpis as k


@pytest.mark.parametrize("days,bucket", [
    (-10, "0 Current"), (0, "0 Current"), (1, "1-30"), (30, "1-30"), (31, "31-60"),
    (60, "31-60"), (61, "61-90"), (90, "61-90"), (91, "90+"), (400, "90+"),
])
def test_aging_bucket_boundaries(days, bucket):
    assert k.aging_bucket(days) == bucket


def test_dso_dpo_dio_and_ccc():
    # AR 1.5M on 3M of sales over a 90-day quarter -> 45 days
    assert k.dso(1_500_000, 3_000_000, 90) == pytest.approx(45.0)
    assert k.dpo(400_000, 1_200_000, 90) == pytest.approx(30.0)
    assert k.dio(800_000, 1_200_000, 90) == pytest.approx(60.0)
    assert k.cash_conversion_cycle(45, 60, 30) == pytest.approx(75.0)


def test_days_ratio_rejects_non_positive_flow():
    with pytest.raises(ValueError):
        k.dso(100, 0, 30)


def test_collection_effectiveness_index():
    # begin 1000 + sales 500 - end 600 = 900 collected; collectible = 1500 - current 400 = 1100
    assert k.collection_effectiveness_index(1000, 500, 600, 400) == pytest.approx(900 / 1100 * 100)
    # everything collected that was collectible -> 100%
    assert k.collection_effectiveness_index(1000, 500, 400, 400) == pytest.approx(100.0)


def test_discount_capture_rate():
    assert k.discount_capture_rate(60, 100) == pytest.approx(0.6)
    assert k.discount_capture_rate(0, 0) == 0.0


@pytest.mark.parametrize("raw,norm", [
    ("KFS-00451", "KFS451"), ("KFS00451", "KFS451"), ("kfs-00451", "KFS451"),
    ("KFS-451", "KFS451"), ("INV 0012/A", "INV12A"),
])
def test_normalize_invoice_number(raw, norm):
    assert k.normalize_invoice_number(raw) == norm


def test_duplicate_pair_rules():
    a = dict(vendor_id="V-1", invoice_number="AB-00012", cost_center_id="CC-1", amount=100.0, bill_date=date(2025, 1, 6))
    assert k.is_duplicate_pair(a, {**a, "invoice_number": "ab12", "bill_date": date(2025, 3, 1)}) == "High"
    assert k.is_duplicate_pair(a, {**a, "invoice_number": "AB-07012", "bill_date": date(2025, 1, 10)}) == "Medium"
    # same amount but different cost center (e.g. per-seat SaaS fee) is not a duplicate
    assert k.is_duplicate_pair(a, {**a, "invoice_number": "AB-07012", "cost_center_id": "CC-2"}) is None
    # outside the 7-day window
    assert k.is_duplicate_pair(a, {**a, "invoice_number": "AB-07012", "bill_date": date(2025, 1, 20)}) is None
    assert k.is_duplicate_pair(a, {**a, "vendor_id": "V-2"}) is None
