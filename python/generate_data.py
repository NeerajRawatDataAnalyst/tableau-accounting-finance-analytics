"""Deterministic synthetic accounting dataset for a 3-business-unit company (seed 42).

Produces 30 months (Jan 2024 - Jun 2026) of subledger and General Ledger data:
customers, vendors, AR invoices / payments / write-offs, AP bills / payments,
journal entries + GL lines (subledgers post daily summary journals), and budgets.

Planted signals (documented in sample-data/planted_signals.json) are what the
SQL layer and tests must recover:
  1. Public Sector customers pay ~45 days after due date (slow-paying segment).
  2. One facilities vendor's bills are keyed twice (duplicate invoices, most paid twice).
  3. Cost center CC-230 (Marketing EU) overspends its marketing budget by 35% from Jul 2025.
  4. A manual GL-only credit to AR control in Nov 2025 breaks subledger-to-GL reconciliation.
  5. Close days trend from ~9 to ~5 business days; manual-journal share falls from ~38% to ~18%.

Usage:  python python/generate_data.py [--out sample-data]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
START = pd.Timestamp("2024-01-01")
AS_OF = pd.Timestamp("2026-06-30")
REPO = Path(__file__).resolve().parents[1]
PERIODS = pd.period_range("2024-01", "2026-06", freq="M")

BUSINESS_UNITS = [
    ("BU-NA", "Industrial Products", "North America"),
    ("BU-EU", "Professional Services", "Europe"),
    ("BU-AP", "Software", "Asia Pacific"),
]
BU_SCALE = {"BU-NA": 1.0, "BU-EU": 0.65, "BU-AP": 0.45}
BU_REVENUE_BASE = {"BU-NA": 2_500_000.0, "BU-EU": 1_500_000.0, "BU-AP": 1_000_000.0}
BU_REVENUE_ACCOUNT = {"BU-NA": 4000, "BU-EU": 4100, "BU-AP": 4200}
SEASON = np.array([0.92, 0.95, 1.02, 0.98, 1.00, 1.03, 0.95, 0.97, 1.03, 1.05, 1.07, 1.03])
ACTUAL_GROWTH = 0.09   # realised annual revenue growth
BUDGET_GROWTH = 0.08   # growth assumed in each annual budget
OPEX_GROWTH = 0.03
COGS_RATIO = 0.47      # BU-NA product cost of sales

COST_CENTERS = [
    ("CC-110", "Sales NA", "BU-NA", "Sales"),
    ("CC-120", "Operations NA", "BU-NA", "Operations"),
    ("CC-130", "Marketing NA", "BU-NA", "Marketing"),
    ("CC-140", "G&A NA", "BU-NA", "G&A"),
    ("CC-210", "Sales EU", "BU-EU", "Sales"),
    ("CC-220", "Delivery EU", "BU-EU", "Operations"),
    ("CC-230", "Marketing EU", "BU-EU", "Marketing"),
    ("CC-240", "G&A EU", "BU-EU", "G&A"),
    ("CC-310", "Sales APAC", "BU-AP", "Sales"),
    ("CC-320", "Engineering APAC", "BU-AP", "Operations"),
    ("CC-330", "Marketing APAC", "BU-AP", "Marketing"),
    ("CC-340", "G&A APAC", "BU-AP", "G&A"),
]
CC_BU = {c[0]: c[2] for c in COST_CENTERS}
SALES_CC = {"BU-NA": "CC-110", "BU-EU": "CC-210", "BU-AP": "CC-310"}
GA_CC = {"BU-NA": "CC-140", "BU-EU": "CC-240", "BU-AP": "CC-340"}

ACCOUNTS = [
    # id, name, account_type, fs_type, normal_balance, rollup
    (1000, "Cash and Cash Equivalents", "Asset", "BS", "D", "Current Assets"),
    (1100, "Accounts Receivable - Trade", "Asset", "BS", "D", "Current Assets"),
    (1200, "Inventory", "Asset", "BS", "D", "Current Assets"),
    (1500, "Property, Plant and Equipment", "Asset", "BS", "D", "Non-current Assets"),
    (1590, "Accumulated Depreciation", "Contra-Asset", "BS", "C", "Non-current Assets"),
    (2000, "Accounts Payable - Trade", "Liability", "BS", "C", "Current Liabilities"),
    (2100, "Accrued Liabilities", "Liability", "BS", "C", "Current Liabilities"),
    (3000, "Share Capital and Retained Earnings", "Equity", "BS", "C", "Equity"),
    (4000, "Product Revenue", "Revenue", "PL", "C", "Revenue"),
    (4100, "Services Revenue", "Revenue", "PL", "C", "Revenue"),
    (4200, "Subscription Revenue", "Revenue", "PL", "C", "Revenue"),
    (4900, "Purchase Discounts Earned", "Other Income", "PL", "C", "Other Income"),
    (5000, "Cost of Goods Sold", "Cost of Sales", "PL", "D", "Cost of Sales"),
    (6000, "Salaries and Benefits", "Expense", "PL", "D", "Operating Expenses"),
    (6100, "Rent and Facilities", "Expense", "PL", "D", "Operating Expenses"),
    (6200, "Marketing and Events", "Expense", "PL", "D", "Operating Expenses"),
    (6300, "Travel", "Expense", "PL", "D", "Operating Expenses"),
    (6400, "Software and IT", "Expense", "PL", "D", "Operating Expenses"),
    (6500, "Professional Fees", "Expense", "PL", "D", "Operating Expenses"),
    (6600, "Bad Debt Expense", "Expense", "PL", "D", "Operating Expenses"),
    (6700, "Depreciation", "Expense", "PL", "D", "Operating Expenses"),
]

# Monthly opex plan per function (BU-NA scale), by account.
OPEX_PLAN = {
    "Sales": {6000: 300_000, 6300: 38_000, 6400: 16_000},
    "Operations": {6000: 420_000, 6400: 28_000, 6500: 22_000},
    "Marketing": {6000: 120_000, 6200: 130_000, 6300: 12_000},
    "G&A": {6000: 220_000, 6100: 85_000, 6400: 34_000, 6500: 45_000},
}
DEPRECIATION = {"BU-NA": 40_000.0, "BU-EU": 15_000.0, "BU-AP": 10_000.0}

SEGMENTS = ["Enterprise", "Mid-Market", "SMB", "Public Sector"]
SEGMENT_COUNTS = {  # per BU: Enterprise, Mid-Market, SMB, Public Sector
    "BU-NA": [9, 17, 18, 6],
    "BU-EU": [7, 13, 15, 5],
    "BU-AP": [5, 10, 12, 3],
}
SEG_INVOICES_PER_MONTH = {"Enterprise": 3.0, "Mid-Market": 2.0, "SMB": 1.5, "Public Sector": 1.5}
SEG_SIZE = {"Enterprise": 4.0, "Mid-Market": 1.6, "SMB": 0.5, "Public Sector": 2.4}
# Days paid after due date: (mean, sd). Public Sector is the planted slow payer.
SEG_PAY_DELAY = {"Enterprise": (3, 7), "Mid-Market": (6, 9), "SMB": (10, 14), "Public Sector": (45, 14)}
SEG_NEVER_PAY = {"Enterprise": 0.0, "Mid-Market": 0.008, "SMB": 0.025, "Public Sector": 0.0}

NAME_A = ["Apex", "Summit", "Harbor", "Pioneer", "Granite", "Silverline", "Bluewater", "Redwood", "Northstar",
          "Ironclad", "Crescent", "Evergreen", "Cobalt", "Meridian", "Sterling", "Brightpath", "Oakridge",
          "Clearview", "Highland", "Keystone", "Lumen", "Vantage", "Westfield", "Trident", "Horizon"]
NAME_B = ["Industries", "Logistics", "Health", "Systems", "Manufacturing", "Retail Group", "Foods", "Energy",
          "Analytics", "Partners", "Engineering", "Labs", "Holdings", "Networks", "Supply"]
PLACES = ["Riverton", "Lakeside", "Westbrook", "Northgate", "Elmwood", "Fairhaven", "Stonebridge", "Ashford",
          "Brookvale", "Kingsmere", "Millbrook", "Glenwood", "Bayview", "Hollowell"]
AGENCY = ["Transit Authority", "Water District", "Health Board", "School District", "Housing Agency"]

VENDOR_SPEC = [
    # category, account, count, terms list
    ("Materials", 1200, 10, ["2/10 NET30"] * 4 + ["NET45"] * 6),
    ("Marketing", 6200, 8, ["2/10 NET30"] * 2 + ["NET30"] * 6),
    ("Travel", 6300, 5, ["NET30"] * 5),
    ("IT & Software", 6400, 7, ["NET30"] * 7),
    ("Professional Services", 6500, 7, ["2/10 NET30"] + ["NET30"] * 6),
    ("Landlord", 6100, 3, ["NET30"] * 3),
    ("Facilities Services", 6100, 4, ["NET30"] * 4),
]
DUPLICATE_VENDOR_NAME = "Keystone Facility Services"
SAAS_VENDOR_NAME = "Cloudway Software"
SAAS_FIXED_FEE = 5_000.0
RECON_BREAK = {"period": "2025-11", "amount": 48_500.00, "bu_id": "BU-NA"}
OVERSPEND = {"cost_center_id": "CC-230", "account_id": 6200, "from_period": "2025-07", "uplift": 0.35}


def bday_roll(dates) -> pd.DatetimeIndex:
    """Roll dates forward to the next business day (Mon-Fri)."""
    arr = np.asarray(pd.to_datetime(dates), dtype="datetime64[D]")
    return pd.to_datetime(np.busday_offset(arr, 0, roll="forward"))


def next_tue_thu(dates) -> pd.DatetimeIndex:
    """AP payment runs happen on Tuesdays and Thursdays."""
    arr = np.asarray(pd.to_datetime(dates), dtype="datetime64[D]")
    return pd.to_datetime(np.busday_offset(arr, 0, roll="forward", weekmask="0101000"))


def month_index(period: pd.Period) -> int:
    return (period.year - 2024) * 12 + period.month - 1


def revenue_actual_plan(bu: str, p: pd.Period) -> float:
    return BU_REVENUE_BASE[bu] * (1 + ACTUAL_GROWTH) ** (month_index(p) / 12) * SEASON[p.month - 1]


def revenue_budget(bu: str, p: pd.Period) -> float:
    return BU_REVENUE_BASE[bu] * (1 + BUDGET_GROWTH) ** (p.year - 2024) * SEASON[p.month - 1]


def opex_budget(cc: str, function: str, account: int, p: pd.Period) -> float:
    base = OPEX_PLAN[function][account] * BU_SCALE[CC_BU[cc]] * (1 + OPEX_GROWTH) ** (p.year - 2024)
    if account == 6200:
        base *= SEASON[p.month - 1]
    return round(base, 2)


class Ledger:
    """Collects journal entries; ids are assigned after chronological sort."""

    def __init__(self) -> None:
        self.entries: list[dict] = []

    def add(self, je_date, source, is_manual, posted_date, description, bu, user, lines):
        lines = [(a, cc, round(dr, 2), round(cr, 2)) for a, cc, dr, cr in lines if round(dr, 2) or round(cr, 2)]
        diff = round(sum(l[2] for l in lines) - sum(l[3] for l in lines), 2)
        if diff:  # absorb rounding cents on the last line
            a, cc, dr, cr = lines[-1]
            lines[-1] = (a, cc, dr, round(cr + diff, 2)) if cr else (a, cc, round(dr - diff, 2), cr)
        self.entries.append(dict(je_date=pd.Timestamp(je_date), source=source, is_manual=bool(is_manual),
                                 posted_date=pd.Timestamp(posted_date), description=description,
                                 bu_id=bu, posted_by=user, lines=lines))

    def frames(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        order = sorted(range(len(self.entries)),
                       key=lambda i: (self.entries[i]["je_date"], self.entries[i]["source"] != "OPENING",
                              self.entries[i]["posted_date"], i))
        heads, lines = [], []
        for n, i in enumerate(order, 1):
            e = self.entries[i]
            je_id = f"JE-{n:06d}"
            heads.append(dict(je_id=je_id, je_date=e["je_date"].date(), period=e["je_date"].strftime("%Y-%m"),
                              source=e["source"], is_manual=e["is_manual"], posted_date=e["posted_date"].date(),
                              posted_by=e["posted_by"], bu_id=e["bu_id"], description=e["description"]))
            for ln, (a, cc, dr, cr) in enumerate(e["lines"], 1):
                lines.append(dict(je_id=je_id, line_no=ln, account_id=a, bu_id=e["bu_id"],
                                  cost_center_id=cc or "", debit=dr, credit=cr))
        return pd.DataFrame(heads), pd.DataFrame(lines)


def build_customers(rng) -> pd.DataFrame:
    rows, n, used = [], 0, set()
    for bu, counts in SEGMENT_COUNTS.items():
        for seg, cnt in zip(SEGMENTS, counts):
            for _ in range(cnt):
                n += 1
                while True:
                    if seg == "Public Sector":
                        name = f"{rng.choice(PLACES)} {rng.choice(AGENCY)}"
                    else:
                        name = f"{rng.choice(NAME_A)} {rng.choice(NAME_B)}"
                    if name not in used:
                        used.add(name)
                        break
                if seg == "Enterprise":
                    terms = 45 if rng.random() < 0.5 else 30
                elif seg == "SMB":
                    terms = 15 if rng.random() < 0.2 else 30
                else:
                    terms = 30
                rows.append(dict(customer_id=f"C-{n:04d}", customer_name=name, segment=seg, bu_id=bu,
                                 payment_terms=f"NET{terms}", terms_days=terms,
                                 credit_limit=float(round(SEG_SIZE[seg] * 150_000, -3)),
                                 pay_offset=float(rng.normal(0, 3))))
    return pd.DataFrame(rows)


def build_vendors(rng) -> pd.DataFrame:
    rows, n, used = [], 0, {DUPLICATE_VENDOR_NAME, SAAS_VENDOR_NAME}
    suffix = {"Materials": ["Metals", "Components", "Polymers", "Fasteners", "Castings"],
              "Marketing": ["Media", "Creative", "Events", "Digital"],
              "Travel": ["Travel", "Corporate Travel"],
              "IT & Software": ["Software", "IT Services", "Cloud"],
              "Professional Services": ["Advisory", "Legal LLP", "Consulting"],
              "Landlord": ["Properties", "Realty"],
              "Facilities Services": ["Facility Services", "Maintenance"]}
    for cat, acct, cnt, terms in VENDOR_SPEC:
        for k in range(cnt):
            n += 1
            if cat == "Facilities Services" and k == 1:
                name = DUPLICATE_VENDOR_NAME
            elif cat == "IT & Software" and k == 0:
                name = SAAS_VENDOR_NAME
            else:
                while True:
                    name = f"{rng.choice(NAME_A)} {rng.choice(suffix[cat])}"
                    if name not in used:
                        used.add(name)
                        break
            prefix = "".join(w[0] for w in name.split()[:3]).upper()
            t = terms[k]
            rows.append(dict(vendor_id=f"V-{n:03d}", vendor_name=name, category=cat, default_account_id=acct,
                             payment_terms=t, terms_days=30 if "30" in t else 45,
                             discount_pct=0.02 if t.startswith("2/10") else 0.0,
                             discount_days=10 if t.startswith("2/10") else 0,
                             invoice_prefix=prefix))
    return pd.DataFrame(rows)


def random_bdays(rng, p: pd.Period, k: int) -> pd.DatetimeIndex:
    days = pd.bdate_range(p.start_time, p.end_time)
    return pd.DatetimeIndex(np.sort(rng.choice(days.values, size=k, replace=True)))


def generate(out_dir: Path) -> dict:
    rng = np.random.default_rng(SEED)
    out_dir.mkdir(parents=True, exist_ok=True)
    customers = build_customers(rng)
    vendors = build_vendors(rng)
    led = Ledger()

    # ---------------- AR: invoices ----------------
    inv_rows = []
    revenue_actual = {}
    for p in PERIODS:
        for bu in BU_REVENUE_BASE:
            cust = customers[customers.bu_id == bu]
            batch = []
            for c in cust.itertuples():
                k = rng.poisson(SEG_INVOICES_PER_MONTH[c.segment])
                for d in random_bdays(rng, p, k):
                    batch.append([c.customer_id, c.segment, c.terms_days, d,
                                  SEG_SIZE[c.segment] * rng.lognormal(0, 0.5)])
            target = revenue_actual_plan(bu, p) * (1 + rng.normal(0, 0.03))
            w = np.array([b[4] for b in batch])
            amounts = np.round(w / w.sum() * target, 2)
            revenue_actual[(bu, str(p))] = float(amounts.sum())
            for b, amt in zip(batch, amounts):
                inv_rows.append(dict(customer_id=b[0], segment=b[1], bu_id=bu, invoice_date=b[3],
                                     due_date=b[3] + pd.Timedelta(days=int(b[2])), amount=float(amt)))
    inv = pd.DataFrame(inv_rows).sort_values(["invoice_date", "customer_id"]).reset_index(drop=True)
    inv["invoice_id"] = [f"INV-{i:06d}" for i in range(1, len(inv) + 1)]
    inv["cost_center_id"] = inv.bu_id.map(SALES_CC)
    inv["revenue_account_id"] = inv.bu_id.map(BU_REVENUE_ACCOUNT)

    # ---------------- AR: payments & write-offs ----------------
    offs = customers.set_index("customer_id").pay_offset
    mu = inv.segment.map(lambda s: SEG_PAY_DELAY[s][0]).to_numpy(float) + inv.customer_id.map(offs).to_numpy()
    sd = inv.segment.map(lambda s: SEG_PAY_DELAY[s][1]).to_numpy(float)
    delay = np.round(rng.normal(mu, sd)).astype(int)
    never = rng.random(len(inv)) < inv.segment.map(SEG_NEVER_PAY).to_numpy()
    pay_date = inv.due_date + pd.to_timedelta(delay, unit="D")
    pay_date = pay_date.where(pay_date >= inv.invoice_date + pd.Timedelta(days=2), inv.invoice_date + pd.Timedelta(days=2))
    pay_date = pd.Series(bday_roll(pay_date), index=inv.index)
    methods = rng.choice(["ACH", "Wire", "Check"], size=len(inv), p=[0.6, 0.25, 0.15])
    paid_mask = (~never) & (pay_date <= AS_OF)
    pay = pd.DataFrame(dict(invoice_id=inv.invoice_id, customer_id=inv.customer_id, payment_date=pay_date,
                            amount=inv.amount, method=methods))[paid_mask]
    pay = pay.sort_values(["payment_date", "invoice_id"]).reset_index(drop=True)
    pay.insert(0, "payment_id", [f"RCP-{i:06d}" for i in range(1, len(pay) + 1)])

    wo_date = (inv.due_date + pd.Timedelta(days=180)) + pd.offsets.MonthEnd(0)
    wo_mask = never & (wo_date <= AS_OF)
    wo = pd.DataFrame(dict(invoice_id=inv.invoice_id, customer_id=inv.customer_id, writeoff_date=wo_date,
                           amount=inv.amount, reason="Uncollectible - 180 days past due"))[wo_mask]
    wo = wo.sort_values(["writeoff_date", "invoice_id"]).reset_index(drop=True)
    wo.insert(0, "writeoff_id", [f"WO-{i:05d}" for i in range(1, len(wo) + 1)])

    # AR -> GL daily summary journals
    for (d, bu), g in inv.groupby(["invoice_date", "bu_id"]):
        tot = g.amount.sum()
        led.add(d, "AR", False, d, "AR invoice register - daily summary", bu, "svc_ar_integration",
                [(1100, None, tot, 0), (BU_REVENUE_ACCOUNT[bu], SALES_CC[bu], 0, tot)])
    pay_bu = pay.merge(inv[["invoice_id", "bu_id"]], on="invoice_id")
    for (d, bu), g in pay_bu.groupby(["payment_date", "bu_id"]):
        tot = g.amount.sum()
        led.add(d, "AR", False, d, "AR cash receipts - daily summary", bu, "svc_ar_integration",
                [(1000, None, tot, 0), (1100, None, 0, tot)])
    wo_bu = wo.merge(inv[["invoice_id", "bu_id"]], on="invoice_id")
    for r in wo_bu.itertuples():
        led.add(r.writeoff_date, "AR-WRITEOFF", True, r.writeoff_date, f"Bad debt write-off {r.invoice_id}",
                r.bu_id, "usr_ar_02", [(6600, SALES_CC[r.bu_id], r.amount, 0), (1100, None, 0, r.amount)])

    # ---------------- Budget + opex actual lines ----------------
    budget_rows, actual_lines = [], []  # actual_lines: (period, cc, account, amount)
    for p in PERIODS:
        for bu in BU_REVENUE_BASE:
            rb = round(revenue_budget(bu, p), 2)
            budget_rows.append((str(p), SALES_CC[bu], BU_REVENUE_ACCOUNT[bu], rb))
            budget_rows.append((str(p), SALES_CC[bu], 6600, round(rb * 0.003, 2)))
            budget_rows.append((str(p), GA_CC[bu], 6700, DEPRECIATION[bu]))
            if bu == "BU-NA":
                budget_rows.append((str(p), "CC-120", 5000, round(rb * COGS_RATIO, 2)))
        for cc, _, bu, fn in COST_CENTERS:
            for acct in OPEX_PLAN[fn]:
                b = opex_budget(cc, fn, acct, p)
                budget_rows.append((str(p), cc, acct, b))
                noise = 0.015 if acct == 6000 else 0.05
                a = b * (1 + rng.normal(0, noise))
                if (cc, acct) == (OVERSPEND["cost_center_id"], OVERSPEND["account_id"]) and str(p) >= OVERSPEND["from_period"]:
                    a *= 1 + OVERSPEND["uplift"]
                actual_lines.append((p, cc, acct, round(a, 2)))
    budget = pd.DataFrame(budget_rows, columns=["period", "cost_center_id", "account_id", "budget_amount"])

    # Payroll (recurring journal per BU, last business day)
    for p in PERIODS:
        d = pd.bdate_range(p.start_time, p.end_time)[-1]
        for bu in BU_REVENUE_BASE:
            ls = [(6000, cc, a, 0) for (pp, cc, acct, a) in actual_lines if pp == p and acct == 6000 and CC_BU[cc] == bu]
            tot = sum(l[2] for l in ls)
            led.add(d, "PAYROLL", False, d, "Payroll - monthly", bu, "svc_payroll", ls + [(1000, None, 0, tot)])

    # ---------------- AP: bills ----------------
    vid = vendors.set_index("vendor_name").vendor_id
    by_cat = {c: vendors[vendors.category == c].vendor_id.tolist() for c in vendors.category.unique()}
    dup_vendor = vid[DUPLICATE_VENDOR_NAME]
    saas_vendor = vid[SAAS_VENDOR_NAME]
    landlords = dict(zip(BU_REVENUE_BASE, by_cat["Landlord"]))
    cat_of_acct = {6200: "Marketing", 6300: "Travel", 6400: "IT & Software", 6500: "Professional Services",
                   6100: "Facilities Services"}
    bill_rows = []

    def split_bills(p, cc, acct, amount, vendor_pool, weights=None):
        k = 1 + rng.poisson(2)
        shares = rng.dirichlet(np.ones(k) * 2)
        dates = random_bdays(rng, p, k)
        vs = rng.choice(vendor_pool, size=k, p=weights)
        for s, d, v in zip(shares, dates, vs):
            bill_rows.append(dict(vendor_id=v, cost_center_id=cc, account_id=acct, bill_date=d,
                                  amount=round(amount * s, 2)))

    for p in PERIODS:
        first_bd = pd.bdate_range(p.start_time, p.end_time)[0]
        for (pp, cc, acct, a) in actual_lines:
            if pp != p or acct == 6000:
                continue
            if acct == 6100:
                rent = round(opex_budget(cc, "G&A", 6100, pd.Period(f"{p.year}-01", "M")) * 0.7, 2)
                bill_rows.append(dict(vendor_id=landlords[CC_BU[cc]], cost_center_id=cc, account_id=6100,
                                      bill_date=first_bd, amount=rent))
                pool = by_cat["Facilities Services"]
                w = np.array([0.4 if v == dup_vendor else 0.2 for v in pool])
                split_bills(p, cc, acct, a - rent, pool, w / w.sum())
            elif acct == 6400:
                bill_rows.append(dict(vendor_id=saas_vendor, cost_center_id=cc, account_id=6400,
                                      bill_date=first_bd, amount=SAAS_FIXED_FEE))
                pool = [v for v in by_cat["IT & Software"] if v != saas_vendor]
                split_bills(p, cc, acct, a - SAAS_FIXED_FEE, pool)
            else:
                split_bills(p, cc, acct, a, by_cat[cat_of_acct[acct]])
        # Materials: purchases ahead of next month's cost of sales (BU-NA)
        nxt = p + 1
        purchases = COGS_RATIO * revenue_actual_plan("BU-NA", nxt) * (1 + rng.normal(0, 0.04))
        k = int(rng.integers(6, 11))
        shares = rng.dirichlet(np.ones(k) * 3)
        for s, d, v in zip(shares, random_bdays(rng, p, k), rng.choice(by_cat["Materials"], size=k)):
            bill_rows.append(dict(vendor_id=v, cost_center_id="CC-120", account_id=1200, bill_date=d,
                                  amount=round(purchases * s, 2)))

    bills = pd.DataFrame(bill_rows).sort_values(["bill_date", "vendor_id", "cost_center_id"]).reset_index(drop=True)
    vend = vendors.set_index("vendor_id")
    seq = {}
    inv_nos = []
    for v in bills.vendor_id:
        seq[v] = seq.get(v, 100) + int(rng.integers(1, 4))
        inv_nos.append(f"{vend.at[v, 'invoice_prefix']}-{seq[v]:05d}")
    bills["invoice_number"] = inv_nos
    bills["is_planted_duplicate"] = False

    # Planted duplicates: 22 bills of one facilities vendor re-keyed 1-6 business days later
    cand = bills[(bills.vendor_id == dup_vendor) & (bills.bill_date <= AS_OF - pd.Timedelta(days=60))].index
    picks = np.sort(rng.choice(cand, size=22, replace=False))
    dups = []
    for j, i in enumerate(picks):
        src = bills.loc[i]
        num = src.invoice_number
        pre, digits = num.split("-")
        variant = [f"{pre}{digits}", f"{pre}-{int(digits)}", num.lower()][j % 3]
        if j % 6 == 5:  # resubmitted under a new number: only the amount/date rule can catch it
            variant = f"{pre}-{int(digits) + 7000:05d}"
        d = pd.Timestamp(np.busday_offset(np.datetime64(src.bill_date.date()), int(rng.integers(1, 7))))
        dups.append(dict(vendor_id=src.vendor_id, cost_center_id=src.cost_center_id, account_id=src.account_id,
                         bill_date=d, amount=src.amount, invoice_number=variant, is_planted_duplicate=True,
                         original_index=i))
    dup_df = pd.DataFrame(dups)
    bills["original_index"] = np.nan
    bills = pd.concat([bills, dup_df], ignore_index=True)
    bills["_k"] = range(len(bills))
    bills = bills.sort_values(["bill_date", "vendor_id", "_k"]).reset_index()
    bills["bill_id"] = [f"BILL-{i:06d}" for i in range(1, len(bills) + 1)]
    idx_to_id = dict(zip(bills["index"], bills.bill_id))
    bills["duplicate_of"] = bills.original_index.map(lambda x: idx_to_id.get(int(x)) if pd.notna(x) else "")
    bills["terms_days"] = bills.vendor_id.map(vend.terms_days)
    bills["due_date"] = bills.bill_date + pd.to_timedelta(bills.terms_days, unit="D")
    bills["bu_id"] = bills.cost_center_id.map(CC_BU)

    # ---------------- AP: payments ----------------
    disc_pct = bills.vendor_id.map(vend.discount_pct).to_numpy()
    take = (disc_pct > 0) & (rng.random(len(bills)) < 0.6)
    early = bills.bill_date + pd.to_timedelta(rng.integers(3, 8, len(bills)), unit="D")
    normal = bills.due_date + pd.to_timedelta(np.round(rng.normal(-1, 3, len(bills))).astype(int), unit="D")
    pdate = pd.Series(next_tue_thu(np.where(take, early, normal)), index=bills.index)
    pdate = pdate.where(pdate > bills.bill_date, pd.Series(next_tue_thu(bills.bill_date + pd.Timedelta(days=1)), index=bills.index))
    in_window = pdate <= bills.bill_date + pd.Timedelta(days=10)
    disc_taken = np.where(take & in_window, np.round(bills.amount * disc_pct, 2), 0.0)
    held = bills.is_planted_duplicate & (rng.random(len(bills)) < 0.25)  # some duplicates caught by the AP clerk
    paid = (pdate <= AS_OF) & ~held
    appay = pd.DataFrame(dict(bill_id=bills.bill_id, vendor_id=bills.vendor_id, payment_date=pdate,
                              amount_paid=np.round(bills.amount - disc_taken, 2), discount_taken=disc_taken,
                              bu_id=bills.bu_id))[paid]
    appay = appay.sort_values(["payment_date", "bill_id"]).reset_index(drop=True)
    appay.insert(0, "ap_payment_id", [f"APP-{i:06d}" for i in range(1, len(appay) + 1)])

    for (d, bu), g in bills.groupby(["bill_date", "bu_id"]):
        ls = [(int(a), cc, x, 0) for (a, cc), x in g.groupby(["account_id", "cost_center_id"]).amount.sum().items()]
        ls = [(a, None if a == 1200 else cc, x, c) for a, cc, x, c in ls]
        led.add(d, "AP", False, d, "AP invoice register - daily summary", bu, "svc_ap_integration",
                ls + [(2000, None, 0, g.amount.sum())])
    for (d, bu), g in appay.groupby(["payment_date", "bu_id"]):
        gross = g.amount_paid.sum() + g.discount_taken.sum()
        led.add(d, "AP", False, d, "AP payment run", bu, "svc_ap_integration",
                [(2000, None, gross, 0), (1000, None, 0, g.amount_paid.sum()),
                 (4900, GA_CC[bu], 0, g.discount_taken.sum())])

    # ---------------- Recurring, manual and close journals ----------------
    eq = 6_000_000 + 2 * COGS_RATIO * BU_REVENUE_BASE["BU-NA"] + 4_800_000
    led.add(START, "OPENING", False, START, "Opening balances", "BU-NA", "svc_migration",
            [(1000, None, 6_000_000, 0), (1200, None, 2 * COGS_RATIO * BU_REVENUE_BASE["BU-NA"], 0),
             (1500, None, 4_800_000, 0), (3000, None, 0, eq)])
    close_days, manual_target = {}, {}
    n = len(PERIODS)
    for t, p in enumerate(PERIODS):
        pe = p.end_time.normalize()
        cd = int(np.clip(round(9 - 4 * t / (n - 1) + rng.normal(0, 0.6)), 4, 11))
        close_days[str(p)] = cd
        close_dates = pd.DatetimeIndex(np.busday_offset(np.datetime64(pe.date()), np.arange(1, cd + 1), roll="forward"))
        final = close_dates[-1]
        manual = 0
        cogs_manual = p < pd.Period("2025-01", "M")
        na_rev = revenue_actual[("BU-NA", str(p))]
        led.add(pe, "COGS", cogs_manual, close_dates[min(1, cd - 1)], "Cost of sales relief - inventory",
                "BU-NA", "usr_gl_03" if cogs_manual else "svc_inventory",
                [(5000, "CC-120", COGS_RATIO * na_rev, 0), (1200, None, 0, COGS_RATIO * na_rev)])
        manual += int(cogs_manual)
        for bu in BU_REVENUE_BASE:
            led.add(pe, "DEPRECIATION", False, pe, "Depreciation - monthly", bu, "svc_fixed_assets",
                    [(6700, GA_CC[bu], DEPRECIATION[bu], 0), (1590, None, 0, DEPRECIATION[bu])])
            acc = round(float(rng.uniform(15_000, 30_000)) * BU_SCALE[bu], 2)
            led.add(pe, "MANUAL", True, final, "Month-end accrual - professional fees", bu, "usr_gl_01",
                    [(6500, GA_CC[bu], acc, 0), (2100, None, 0, acc)])
            nxt = (p + 1).start_time
            if nxt <= AS_OF:
                led.add(nxt, "REVERSAL", False, nxt, "Auto-reversal of month-end accrual", bu, "svc_gl",
                        [(2100, None, acc, 0), (6500, GA_CC[bu], 0, acc)])
            manual += 1
        manual += int(((wo.writeoff_date.dt.to_period("M")) == p).sum())
        if str(p) == RECON_BREAK["period"]:
            a = RECON_BREAK["amount"]
            led.add(pe, "MANUAL", True, close_dates[min(2, cd - 1)], "Customer credit - booked directly to AR control",
                    RECON_BREAK["bu_id"], "usr_gl_02", [(4000, "CC-110", a, 0), (1100, None, 0, a)])
            manual += 1
        # reclasses between cost centers of the same BU (net zero per BU/account)
        share = 0.38 - 0.20 * t / (n - 1)
        system_jes = sum(1 for e in led.entries if not e["is_manual"] and e["source"] != "OPENING"
                         and e["je_date"].to_period("M") == p)
        target_manual = int(round(share * system_jes / (1 - share)))
        manual_target[str(p)] = share
        for _ in range(max(target_manual - manual, 0)):
            bu = str(rng.choice(list(BU_REVENUE_BASE)))
            ccs = [c[0] for c in COST_CENTERS if c[2] == bu]
            a_cc, b_cc = rng.choice(ccs, size=2, replace=False)
            acct = int(rng.choice([6300, 6400, 6500]))
            amt = round(float(rng.uniform(300, 4000)), 2)
            in_close = rng.random() < 0.5
            je_date = pe if in_close else random_bdays(rng, p, 1)[0]
            posted = close_dates[int(rng.integers(0, cd))] if in_close else je_date
            led.add(je_date, "MANUAL", True, posted, "Cost center reclass", bu, f"usr_gl_0{int(rng.integers(1, 4))}",
                    [(acct, a_cc, amt, 0), (acct, b_cc, 0, amt)])

    je, gl = led.frames()

    # ---------------- Write files ----------------
    def w(df, name):
        df.to_csv(out_dir / name, index=False, lineterminator="\n", date_format="%Y-%m-%d")

    w(pd.DataFrame(BUSINESS_UNITS, columns=["bu_id", "bu_name", "region"]), "business_units.csv")
    w(pd.DataFrame(COST_CENTERS, columns=["cost_center_id", "cost_center_name", "bu_id", "function"]), "cost_centers.csv")
    w(pd.DataFrame(ACCOUNTS, columns=["account_id", "account_name", "account_type", "fs_type", "normal_balance", "rollup"]), "accounts.csv")
    w(customers.drop(columns=["pay_offset"]), "customers.csv")
    w(vendors.drop(columns=["invoice_prefix"]), "vendors.csv")
    w(inv[["invoice_id", "customer_id", "bu_id", "cost_center_id", "revenue_account_id", "invoice_date", "due_date", "amount"]], "ar_invoices.csv")
    w(pay, "ar_payments.csv")
    w(wo, "ar_writeoffs.csv")
    w(bills[["bill_id", "vendor_id", "invoice_number", "bu_id", "cost_center_id", "account_id", "bill_date", "due_date", "amount"]], "ap_bills.csv")
    w(appay.drop(columns=["bu_id"]), "ap_payments.csv")
    w(je, "journal_entries.csv")
    w(gl, "gl_lines.csv")
    w(budget, "budget.csv")

    planted_dups = bills[bills.is_planted_duplicate]
    signals = {
        "seed": SEED, "as_of_date": str(AS_OF.date()),
        "slow_paying_segment": {"segment": "Public Sector", "mean_days_late": SEG_PAY_DELAY["Public Sector"][0]},
        "duplicate_invoices": {
            "vendor_id": dup_vendor, "vendor_name": DUPLICATE_VENDOR_NAME,
            "duplicate_bill_ids": planted_dups.bill_id.tolist(),
            "original_bill_ids": planted_dups.duplicate_of.tolist(),
            "duplicates_paid": int(planted_dups.bill_id.isin(appay.bill_id).sum()),
            "duplicate_amount": round(float(planted_dups.amount.sum()), 2),
        },
        "over_budget_cost_center": OVERSPEND,
        "reconciliation_break": {**RECON_BREAK, "account_id": 1100},
        "close_days_target": close_days,
        "manual_journal_share_target": {k: round(v, 3) for k, v in manual_target.items()},
    }
    (out_dir / "planted_signals.json").write_text(json.dumps(signals, indent=2) + "\n", encoding="utf-8")
    return {"invoices": len(inv), "payments": len(pay), "writeoffs": len(wo), "bills": len(bills),
            "ap_payments": len(appay), "journal_entries": len(je), "gl_lines": len(gl), "budget_rows": len(budget)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "sample-data"))
    args = ap.parse_args()
    print(json.dumps(generate(Path(args.out)), indent=2))
