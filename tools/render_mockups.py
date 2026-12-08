"""Render Tableau-style dashboard mockups (HTML + inline SVG) from metrics/*.json.

Every number shown comes from metrics/metrics.json or metrics/dashboard_data.json, which
python/run_pipeline.py computes from sample-data/. These are design mockups, not Tableau
screenshots. PNGs are produced by tools/screenshot_mockups.ps1.

Usage: python tools/render_mockups.py   -> tools/_html/NN-name.html
"""
from __future__ import annotations

import html
import json
import math
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "tools" / "_html"
M = json.loads((REPO / "metrics" / "metrics.json").read_text(encoding="utf-8"))
D = json.loads((REPO / "metrics" / "dashboard_data.json").read_text(encoding="utf-8"))

# Validated categorical palette (dataviz validator: all checks pass on white)
BLUE, ORANGE, PURPLE = "#2F6EB5", "#E0701F", "#8E4FA8"
GRAY, GRID, INK, INK2 = "#9AA0A6", "#E6E6E6", "#333333", "#666666"
SEQ = ["#C6DBEF", "#9ECAE1", "#6BAED6", "#3182BD", "#08519C"]   # single-hue blue ramp (aging)
GOOD, BAD, WARN = "#2E7D32", "#C62828", "#B26A00"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FOOTER = "Design mockup rendered from demo data — not a Tableau screenshot"


def mlabel(period: str) -> str:
    return f"{MONTHS[int(period[5:7]) - 1]} {period[2:4]}"


def usd(x: float, d: int = 1) -> str:
    a = abs(x)
    s = f"${a / 1e6:.{d}f}M" if a >= 1e6 else f"${a / 1e3:.{d}f}K" if a >= 1e3 else f"${a:,.0f}"
    return ("-" if x < 0 else "") + s


def usd_axis(x: float) -> str:
    a = abs(x)
    return f"${x / 1e6:.1f}M".replace(".0M", "M") if a >= 1e6 else f"${x / 1e3:.0f}K" if a >= 1e3 else f"${x:.0f}"


def pct(x: float, d: int = 1) -> str:
    return f"{x * 100:.{d}f}%"


def nice(v: float) -> float:
    if v <= 0:
        return 1
    p = 10 ** math.floor(math.log10(v))
    for m in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * p >= v:
            return m * p
    return v


def T(x, y, s, size=11, fill=INK2, anchor="start", weight=None, halo=False):
    w = f' font-weight="{weight}"' if weight else ""
    h = ' stroke="#fff" stroke-width="3" paint-order="stroke"' if halo else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}"{w}{h}>{html.escape(str(s))}</text>'


def legend(items, x, y):
    out, cx = "", x
    for name, color, kind in items:
        if kind == "line":
            out += f'<line x1="{cx}" y1="{y - 4}" x2="{cx + 16}" y2="{y - 4}" stroke="{color}" stroke-width="2"/>'
        elif kind == "dash":
            out += f'<line x1="{cx}" y1="{y - 4}" x2="{cx + 16}" y2="{y - 4}" stroke="{color}" stroke-width="2" stroke-dasharray="4 3"/>'
        else:
            out += f'<rect x="{cx}" y="{y - 10}" width="10" height="10" rx="2" fill="{color}"/>'
        off = 20 if kind in ("line", "dash") else 14
        out += T(cx + off, y, name)
        cx += off + 10 + len(name) * 6.3
    return out


def pick_ticks(lo, hi):
    """Choose 3-6 intervals whose step is a round number (1, 2, 2.5, 5 x 10^k)."""
    for t in (4, 5, 6, 3):
        step = (hi - lo) / t
        if step <= 0:
            continue
        k = 10 ** math.floor(math.log10(step))
        if any(abs(step - m * k) < 1e-9 * max(1, step) for m in (1, 2, 2.5, 5, 10)):
            return t
    return 4


def y_axis(x0, y0, w, h, lo, hi, fmt, ticks=None):
    ticks = ticks or pick_ticks(lo, hi)
    out = ""
    for i in range(ticks + 1):
        v = lo + (hi - lo) * i / ticks
        y = y0 + h - h * i / ticks
        out += f'<line x1="{x0}" y1="{y:.1f}" x2="{x0 + w}" y2="{y:.1f}" stroke="{GRID}"/>'
        out += T(x0 - 6, y + 4, fmt(v), size=10, anchor="end")
    return out


def x_labels(x0, bw, y, labels, every):
    return "".join(T(x0 + i * bw + bw / 2, y, lab, size=10, anchor="middle")
                   for i, lab in enumerate(labels) if i % every == 0)


def svg(w, h, body):
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif">{body}</svg>'


def combo_chart(w, h, labels, bars=(), lines=(), fmt=usd_axis, every=1, lo=0.0, hi=None, ml=56, leg=True,
                bar_colors=None, ref=None):
    """Columns + lines on ONE value axis. bars/lines: (name, color, values[, kind])."""
    m = dict(l=ml, r=14, t=26 if (leg or ref is not None) else 10, b=24)
    iw, ih = w - m["l"] - m["r"], h - m["t"] - m["b"]
    vals = [v for s in list(bars) + list(lines) for v in s[2] if v is not None]
    hi = hi if hi is not None else nice(max(vals) * 1.05)
    n = len(labels)
    bw = iw / n
    sc = lambda v: m["t"] + ih - (v - lo) / (hi - lo) * ih  # noqa: E731
    out = y_axis(m["l"], m["t"], iw, ih, lo, hi, fmt)
    nb = len(bars)
    for j, (name, color, values, *_) in enumerate(bars):
        gw = bw * 0.7 / nb
        for i, v in enumerate(values):
            if v is None:
                continue
            x = m["l"] + i * bw + bw * 0.15 + j * gw
            y = sc(max(v, lo))
            c = bar_colors[i] if bar_colors else color
            out += f'<rect x="{x:.1f}" y="{y:.1f}" width="{gw - 1.5:.1f}" height="{max(sc(lo) - y, 0):.1f}" rx="1.5" fill="{c}"/>'
    if ref is not None:  # reference line, named in the legend row (never drawn over the marks)
        out += f'<line x1="{m["l"]}" x2="{m["l"] + iw}" y1="{sc(ref[0]):.1f}" y2="{sc(ref[0]):.1f}" stroke="{INK2}" stroke-width="1.5" stroke-dasharray="5 4"/>'
        leg = True
    for name, color, values, *kind in lines:
        pts = [(m["l"] + i * bw + bw / 2, sc(v)) for i, v in enumerate(values) if v is not None]
        dash = ' stroke-dasharray="5 4"' if kind and kind[0] == "dash" else ""
        out += f'<polyline fill="none" stroke="{color}" stroke-width="2"{dash} points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}"/>'
        if not dash:
            x, y = pts[-1]
            out += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{color}" stroke="#fff" stroke-width="1.5"/>'
    out += x_labels(m["l"], bw, h - 6, labels, every)
    if leg:
        items = [(b[0], b[1], "box") for b in bars] + [(l[0], l[1], (l[3] if len(l) > 3 else "line")) for l in lines]
        if ref is not None:
            items.append((ref[1], INK2, "dash"))
        out += legend(items, m["l"], 14)
    return svg(w, h, out)


def hbar_chart(w, h, cats, values, fmt, colors=None, diverging=False, label_w=150, hi=None, highlight=None):
    m = dict(l=label_w, r=60, t=8, b=8)
    iw, ih = w - m["l"] - m["r"], h - m["t"] - m["b"]
    n = len(cats)
    rh = ih / n
    if diverging:
        ext = nice(max(abs(v) for v in values) * 1.1)
        lo, hi = -ext, ext
    else:
        lo, hi = 0, hi or nice(max(values) * 1.1)
    sx = lambda v: m["l"] + (v - lo) / (hi - lo) * iw  # noqa: E731
    out = f'<line x1="{sx(0):.1f}" x2="{sx(0):.1f}" y1="{m["t"]}" y2="{m["t"] + ih}" stroke="#BBBBBB"/>'
    for i, (c, v) in enumerate(zip(cats, values)):
        y = m["t"] + i * rh
        col = colors[i] if colors else (ORANGE if (diverging and v > 0) else BLUE)
        x0, x1 = sorted((sx(0), sx(v)))
        out += f'<rect x="{x0:.1f}" y="{y + rh * 0.2:.1f}" width="{max(x1 - x0, 1):.1f}" height="{rh * 0.6:.1f}" rx="1.5" fill="{col}"/>'
        wt = "600" if highlight and c == highlight else None
        out += T(m["l"] - 8, y + rh / 2 + 4, c, size=11, fill=INK, anchor="end", weight=wt)
        tx = x1 + 5 if v >= 0 else x0 - 5
        out += T(tx, y + rh / 2 + 4, fmt(v), size=10.5, fill=INK, anchor="start" if v >= 0 else "end", weight=wt)
    return svg(w, h, out)


def stacked_hbar(w, h, cats, segs, fmt, label_w=110):
    m = dict(l=label_w, r=70, t=26, b=8)
    iw, ih = w - m["l"] - m["r"], h - m["t"] - m["b"]
    totals = [sum(s[2][i] for s in segs) for i in range(len(cats))]
    hi = nice(max(totals) * 1.02)
    rh = ih / len(cats)
    out = legend([(s[0], s[1], "box") for s in segs], m["l"], 14)
    for i, c in enumerate(cats):
        y = m["t"] + i * rh
        x = m["l"]
        for name, color, vals in segs:
            ww = vals[i] / hi * iw
            if ww > 0:
                out += f'<rect x="{x:.1f}" y="{y + rh * 0.2:.1f}" width="{max(ww - 1.5, 0.5):.1f}" height="{rh * 0.6:.1f}" fill="{color}"/>'
            x += ww
        out += T(m["l"] - 8, y + rh / 2 + 4, c, size=11, fill=INK, anchor="end")
        out += T(x + 6, y + rh / 2 + 4, fmt(totals[i]), size=10.5, fill=INK)
    return svg(w, h, out)


def table(cols, rows, aligns=None, widths=None):
    aligns = aligns or ["left"] * len(cols)
    th = "".join(f'<th style="text-align:{a}{";width:" + w if widths else ""}">{html.escape(c)}</th>'
                 for c, a, w in zip(cols, aligns, widths or [""] * len(cols)))
    trs = "".join("<tr>" + "".join(f'<td style="text-align:{a}">{v}</td>' for v, a in zip(r, aligns)) + "</tr>" for r in rows)
    return f'<table class="tbl"><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>'


def tiles(items):
    return '<div class="tiles">' + "".join(
        f'<div class="tile"><div class="tl">{html.escape(a)}</div><div class="tv">{b}</div><div class="ts">{c}</div></div>'
        for a, b, c in items) + "</div>"


def sheet(x, y, w, h, title, inner, sub=""):
    s = f'<span class="ss">{html.escape(sub)}</span>' if sub else ""
    return (f'<div class="sheet" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px">'
            f'<div class="st">{html.escape(title)}{s}</div><div class="sb">{inner}</div></div>')


def filters(extra=()):
    cards = [("Business Unit", "(All)"), ("Period", "Jun 2026"), ("As-of date", "30 Jun 2026")] + list(extra)
    return "".join(f'<div class="fc"><div class="fl">{html.escape(a)}</div><div class="fv">{html.escape(b)}<span>&#9662;</span></div></div>'
                   for a, b in cards)


CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{width:1600px;height:900px;background:#fff;font-family:'Segoe UI',Arial,sans-serif;color:#333;overflow:hidden}
.top{height:34px;background:#1F3B57;color:#fff;display:flex;align-items:center;padding:0 16px;font-size:12px;gap:22px}
.top b{font-size:13px}.top .tab{opacity:.75}.top .on{opacity:1;border-bottom:2px solid #fff;padding-bottom:3px}
.hdr{height:52px;padding:8px 18px 0;border-bottom:1px solid #E0E0E0}
.hdr .t{font-size:20px;font-weight:600;color:#1F3B57}.hdr .s{font-size:11.5px;color:#777;margin-top:1px}
.main{position:absolute;left:0;top:86px;width:1368px;height:786px}
.side{position:absolute;left:1368px;top:86px;width:232px;height:786px;border-left:1px solid #E0E0E0;padding:12px}
.fc{margin-bottom:12px}.fl{font-size:11px;font-weight:600;color:#555;margin-bottom:3px}
.fv{border:1px solid #CFCFCF;border-radius:2px;font-size:12px;padding:5px 8px;display:flex;justify-content:space-between;color:#333}
.fv span{color:#888}
.note{font-size:11px;color:#666;line-height:1.45;margin-top:14px;border-top:1px solid #E6E6E6;padding-top:10px}
.note b{color:#333}
.sheet{position:absolute;padding:8px 10px}
.st{font-size:13px;font-weight:600;color:#333;height:20px;white-space:nowrap}
.ss{font-weight:400;color:#888;font-size:11px;margin-left:8px}
.sb{position:relative}
.tiles{position:absolute;left:12px;top:8px;width:1344px;height:82px;display:flex;gap:10px}
.tile{flex:1;border:1px solid #E3E3E3;border-top:3px solid #1F3B57;padding:7px 12px}
.tl{font-size:11px;color:#666;font-weight:600;text-transform:uppercase;letter-spacing:.3px}
.tv{font-size:24px;font-weight:600;color:#222;margin-top:2px}
.ts{font-size:11px;color:#777;margin-top:1px;white-space:nowrap}
.tbl{border-collapse:collapse;width:100%;font-size:11.5px}
.tbl th{background:#F3F3F3;color:#444;font-weight:600;padding:5px 7px;border-bottom:1px solid #D6D6D6}
.tbl td{padding:4.5px 7px;border-bottom:1px solid #EEEEEE;white-space:nowrap}
.pill{display:inline-block;padding:0 7px;border-radius:9px;font-size:10.5px;font-weight:600;color:#fff}
.ftr{position:absolute;left:0;top:872px;width:1600px;height:28px;border-top:1px solid #E0E0E0;background:#FAFAFA;
     font-size:11px;color:#666;display:flex;align-items:center;justify-content:space-between;padding:0 16px}
"""

PAGES = ["Executive Overview", "Receivables", "Payables & Controls", "Budget vs Actual", "Month-End Close", "Cash Forecast"]


def page(idx, title, subtitle, main, side_note):
    tabs = "".join(f'<span class="tab{" on" if i == idx else ""}">{p}</span>' for i, p in enumerate(PAGES))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title><style>{CSS}</style></head>
<body><div class="top"><b>Accounting &amp; Finance Analytics</b>{tabs}</div>
<div class="hdr"><div class="t">{html.escape(title)}</div><div class="s">{html.escape(subtitle)}</div></div>
<div class="main">{main}</div>
<div class="side">{filters()}<div class="note">{side_note}</div></div>
<div class="ftr"><span>{FOOTER}</span><span>Synthetic data (seed 42) · values from metrics/dashboard_data.json</span></div>
</body></html>"""


def status_pill(s):
    col = {"PASS": GOOD, "WARN": WARN, "FAIL": BAD}[s]
    icon = {"PASS": "&#10003;", "WARN": "!", "FAIL": "&#10007;"}[s]
    return f'<span class="pill" style="background:{col}">{icon} {s}</span>'


# ---------------------------------------------------------------- pages
def p1_exec():
    wc, pnl, rb = D["working_capital"], D["pnl"], D["revenue_bva"]
    wl, w0 = M["working_capital_latest"], M["working_capital_2025_06"]
    ltm = M["pnl_ltm"]
    t = tiles([
        ("Revenue (LTM)", usd(ltm["revenue"]), "Jul 25 – Jun 26"),
        ("Net income (LTM)", usd(ltm["net_income"]), f"margin {pct(ltm['net_income'] / ltm['revenue'])}"),
        ("Cash balance", usd(wl["cash_balance"]), "GL 1000 at 30 Jun 26"),
        ("DSO", f"{wl['dso_days']:.1f} d", f"Jun 25: {w0['dso_days']:.1f} d"),
        ("DPO", f"{wl['dpo_days']:.1f} d", f"Jun 25: {w0['dpo_days']:.1f} d"),
        ("Cash conversion cycle", f"{wl['ccc_days']:.1f} d", f"Jun 25: {w0['ccc_days']:.1f} d"),
        ("CEI (Jun 26)", f"{M['receivables']['cei_latest']:.1f}%", f"LTM avg {M['receivables']['cei_avg_ltm']:.1f}%"),
    ])
    labels = [mlabel(r["period"]) for r in rb]
    c1 = combo_chart(880, 300, labels, bars=[("Actual revenue", BLUE, [r["actual"] for r in rb])],
                     lines=[("Budget", ORANGE, [r["budget"] for r in rb], "dash")], every=3)
    wcx = [r for r in wc if r["dso_days"] is not None]
    lab2 = [mlabel(r["period"]) for r in wcx]
    c2 = combo_chart(440, 300, lab2, lines=[("DSO", BLUE, [r["dso_days"] for r in wcx]),
                                            ("DIO", PURPLE, [r["dio_days"] for r in wcx]),
                                            ("DPO", ORANGE, [r["dpo_days"] for r in wcx])],
                     fmt=lambda v: f"{v:.0f}", every=6, ml=36)
    c3 = combo_chart(880, 300, [mlabel(r["period"]) for r in pnl],
                     bars=[("Operating expenses", PURPLE, [r["opex"] for r in pnl]),
                           ("Net income", BLUE, [r["net_income"] for r in pnl])], every=3)
    c4 = combo_chart(440, 300, lab2, lines=[("Cash conversion cycle (days)", BLUE, [r["ccc_days"] for r in wcx])],
                     fmt=lambda v: f"{v:.0f}", every=6, ml=36, lo=0)
    main = (t + sheet(10, 96, 900, 340, "Revenue vs budget by month", c1, "all business units")
            + sheet(912, 96, 456, 340, "Working-capital days", c2, "trailing 3-month basis")
            + sheet(10, 440, 900, 340, "Operating expenses and net income by month", c3)
            + sheet(912, 440, 456, 340, "Cash conversion cycle", c4, "DSO + DIO − DPO"))
    note = ("<b>Reading this page</b><br>Revenue tracks budget within a few percent each month. "
            "DPO is lumpy because materials bills are large and few; the 3-month window smooths but does not remove it.")
    return page(0, "Executive Finance Overview", "Synthetic company · 3 business units · Jan 2024 – Jun 2026", main, note)


def p2_ar():
    r = M["receivables"]
    segs = D["segments"]
    t = tiles([
        ("Open AR", usd(r["open_ar"]), "subledger, 30 Jun 26"),
        ("AR 90+ days", usd(r["ar_90_plus"]), f"{pct(r['ar_90_plus_share'])} of open AR"),
        ("CEI (Jun 26)", f"{r['cei_latest']:.1f}%", f"LTM avg {r['cei_avg_ltm']:.1f}%"),
        ("Bad-debt ratio (LTM)", pct(r["bad_debt_ratio_ltm"], 2), "write-offs / revenue"),
        ("Slowest segment", r["slowest_segment"], f"{segs[0]['wavg_days_late']:.1f} days late on average"),
    ])
    order = ["Enterprise", "Mid-Market", "SMB", "Public Sector"]
    buckets = ["0 Current", "1-30", "31-60", "61-90", "90+"]
    ag = {(a["segment"], a["aging_bucket"]): a["open_amount"] for a in D["aging"]}
    stack = stacked_hbar(640, 250, order, [(b.replace("0 ", ""), SEQ[i], [ag.get((s, b), 0) for s in order])
                                            for i, b in enumerate(buckets)], usd)
    sk = {s["segment"]: s for s in segs}
    late = hbar_chart(640, 250, order, [sk[s]["wavg_days_late"] for s in order], lambda v: f"{v:.1f} d",
                      colors=[ORANGE if s == "Public Sector" else BLUE for s in order], label_w=110,
                      highlight="Public Sector")
    cei = [c for c in D["cei"] if c["period"] >= "2024-03"]
    c3 = combo_chart(640, 290, [mlabel(c["period"]) for c in cei],
                     lines=[("Collection effectiveness index (%)", BLUE, [c["cei_pct"] for c in cei])],
                     fmt=lambda v: f"{v:.0f}%", every=4, lo=50, hi=100, ml=40, ref=(80, "Target 80%"))
    rows = [[html.escape(o["customer_name"]), o["segment"], usd(o["overdue"]), f'{o["max_days_past_due"]}']
            for o in D["top_overdue"]]
    tb = table(["Customer", "Segment", "Overdue", "Max days past due"], rows, ["left", "left", "right", "right"])
    main = (t + sheet(10, 96, 670, 300, "Open AR by segment and aging bucket", stack, "days past due")
            + sheet(690, 96, 670, 300, "Average days paid after due date", late, "paid invoices, amount-weighted")
            + sheet(10, 440, 670, 340, "Collection effectiveness index by month", c3)
            + sheet(690, 440, 670, 340, "Top overdue customers", tb, "open and past due at 30 Jun 26"))
    ps = sk["Public Sector"]
    note = (f"<b>Signal recovered</b><br>Public Sector pays {ps['wavg_days_late']:.1f} days after due on average "
            f"(segment DSO {ps['segment_dso_days']:.1f} d) vs ≤ {max(sk[s]['wavg_days_late'] for s in order[:3]):.1f} days "
            "for other segments. Action: dunning cadence and e-invoicing for public bodies.")
    return page(1, "Receivables & Collections", "Aging, collection effectiveness and payment behaviour", main, note)


def p3_ap():
    p = M["payables"]
    dd = p["duplicate_detection"]
    wl = M["working_capital_latest"]
    t = tiles([
        ("DPO (Jun 26)", f"{wl['dpo_days']:.1f} d", "AP / 3-month purchases"),
        ("Discount capture", pct(p["discount_capture_rate"]), "2/10 NET30 vendors, matured bills"),
        ("Discount missed", usd(p["discount_missed_total"]), f"captured {usd(p['discount_taken_total'])}"),
        ("Duplicate candidates", f"{dd['candidates']}", f"{dd['high_confidence']} high · {dd['medium_confidence']} medium"),
        ("Paid twice", usd(dd["paid_twice_amount"]), f"{dd['paid_twice_count']} bills to recover"),
    ])
    q = {}
    for r in D["discount_capture"]:
        key = f"Q{(int(r['period'][5:7]) - 1) // 3 + 1} {r['period'][2:4]}"
        a, b = q.get(key, (0.0, 0.0))
        q[key] = (a + r["discount_taken"], b + r["discount_available"])
    c1 = combo_chart(640, 290, list(q), bars=[("Capture rate", BLUE, [a / b for a, b in q.values()])],
                     fmt=lambda v: f"{v * 100:.0f}%", every=1, hi=1.0, ml=40, leg=False,
                     ref=(p["discount_capture_rate"], f"overall {pct(p['discount_capture_rate'])}"))
    wc = [r for r in D["working_capital"] if r["dpo_days"] is not None]
    c2 = combo_chart(640, 290, [mlabel(r["period"]) for r in wc],
                     lines=[("DPO (days)", ORANGE, [r["dpo_days"] for r in wc])], fmt=lambda v: f"{v:.0f}",
                     every=4, ml=36, leg=False)
    rows = []
    for r in D["duplicates"]:
        conf = f'<span class="pill" style="background:{BAD if r["confidence"] == "High" else WARN}">{r["confidence"]}</span>'
        rows.append([r["original_bill_id"], r["suspect_bill_id"], html.escape(r["original_invoice_number"]),
                     html.escape(r["suspect_invoice_number"]), usd(r["amount"]), conf,
                     "Yes" if r["paid_twice"] else "No"])
    tb = table(["Original", "Suspect", "Orig. inv #", "Suspect inv #", "Amount", "Rule", "Paid twice"], rows,
               ["left", "left", "left", "left", "right", "left", "left"])
    main = (t + sheet(10, 96, 670, 330, "Early-payment discount capture by bill quarter", c1)
            + sheet(690, 96, 670, 330, "Days payables outstanding", c2, "trailing 3-month basis")
            + sheet(10, 430, 1350, 350, "Duplicate vendor invoice candidates (latest 8)", tb,
                    "Rule A: same vendor + normalized invoice # · Rule B: same vendor, cost center, amount within 7 days"))
    note = (f"<b>Signal recovered</b><br>{dd['true_positives']} of {dd['planted']} planted duplicates flagged "
            f"(precision {pct(dd['precision'], 0)}, recall {pct(dd['recall'], 0)}). Monthly rent and per-cost-center "
            "SaaS fees share amounts but are not flagged.")
    return page(2, "Payables & Controls", "DPO, discount capture and duplicate-payment detection", main, note)


def p4_bva():
    ccs = M["budget_vs_actual_since_2025_07"]["cost_centers"]
    cc230 = D["cc230"]
    top = ccs[0]
    tot_a = sum(c["actual"] for c in ccs)
    tot_b = sum(c["budget"] for c in ccs)
    t = tiles([
        ("Opex actual (Jul 25–Jun 26)", usd(tot_a), "12 cost centers"),
        ("Opex budget", usd(tot_b), "same period"),
        ("Variance", usd(tot_a - tot_b), pct((tot_a - tot_b) / tot_b) + " over budget"),
        ("Most over budget", top["cost_center_id"], f"{top['cost_center_name']} · +{pct(top['variance_pct'])}"),
    ])
    cats = [f"{c['cost_center_id']} {c['cost_center_name']}" for c in ccs]
    c1 = hbar_chart(640, 600, cats, [c["variance_pct"] for c in ccs], lambda v: f"{v * 100:+.1f}%", diverging=True,
                    label_w=190, highlight=cats[0])
    c2 = combo_chart(670, 290, [mlabel(r["period"]) for r in cc230],
                     bars=[("Actual opex", BLUE, [r["actual_opex"] for r in cc230])],
                     lines=[("Budget", ORANGE, [r["budget_opex"] for r in cc230], "dash")], every=3)
    rows = [[f"{c['cost_center_id']}", html.escape(c["cost_center_name"]), usd(c["actual"]), usd(c["budget"]),
             usd(c["actual"] - c["budget"]), f"{c['variance_pct'] * 100:+.1f}%"] for c in ccs[:6]]
    tb = table(["CC", "Name", "Actual", "Budget", "Variance", "Var %"], rows,
               ["left", "left", "right", "right", "right", "right"])
    main = (t + sheet(10, 96, 660, 684, "Opex variance % by cost center", c1, "Jul 2025 – Jun 2026 · orange = over budget")
            + sheet(672, 96, 690, 330, "CC-230 Marketing EU — monthly opex vs budget", c2)
            + sheet(672, 430, 690, 350, "Largest variances", tb, "Jul 2025 – Jun 2026"))
    after = [r for r in cc230 if r["period"] >= "2025-07"]
    n_over = sum(r["variance_pct"] > 0 for r in after)
    avg = sum(r["variance_pct"] for r in after) / len(after)
    note = (f"<b>Signal recovered</b><br>CC-230 Marketing EU is over budget in {n_over} of {len(after)} months "
            f"since Jul 2025 (avg {avg * 100:+.1f}%, events spend); every other cost center stays within ±5%. "
            "Parameter <i>Variance threshold</i> drives the alert in Tableau.")
    return page(3, "Budget vs Actual", "Operating expenses by cost center, natural sign (costs positive)", main, note)


def p5_close():
    cl = D["close"]
    c = M["close"]
    rc = M["reconciliation"]
    dq = M["data_quality"]
    t = tiles([
        ("Close days (H1 2026 avg)", f"{c['close_days_last_6m_avg']:.1f}", f"H1 2024: {c['close_days_first_6m_avg']:.1f} business days"),
        ("Manual journals (H1 2026)", pct(c["manual_journal_pct_last_6m"]), f"H1 2024: {pct(c['manual_journal_pct_first_6m'])}"),
        ("Trial balance", "Balanced", "nets to 0.00 in all 30 periods"),
        ("AR reconciliation", f"{rc['ar_periods_out_of_balance']} periods", f"break {usd(rc['ar_break_amount'], 1)} from {mlabel(rc['ar_first_break_period'])}"),
        ("DQ checks", f"{dq['pass']}/{dq['checks']} pass", f"{dq['warn']} warn · {dq['fail']} fail"),
    ])
    labels = [mlabel(r["period"]) for r in cl]
    c1 = combo_chart(660, 290, labels, bars=[("Business days to close", BLUE, [r["close_business_days"] for r in cl])],
                     fmt=lambda v: f"{v:.0f}", every=3, ml=32, leg=False, hi=12, ref=(5, "Target: 5 business days"))
    c2 = combo_chart(660, 290, labels, lines=[("Manual journals (% of entries)", PURPLE, [r["manual_journal_pct"] for r in cl])],
                     fmt=lambda v: f"{v * 100:.0f}%", every=3, ml=40, leg=False, lo=0, hi=0.5)
    rows = [[r["check_id"], html.escape(r["check_name"]), r["severity"], f'{r["failed_rows"]}', status_pill(r["status"])]
            for r in dq["results"]]
    tb = table(["ID", "Check", "Severity", "Exceptions", "Status"], rows[:8], ["left", "left", "left", "right", "left"])
    tb2 = table(["ID", "Check", "Severity", "Exceptions", "Status"], rows[8:], ["left", "left", "left", "right", "left"])
    main = (t + sheet(10, 96, 680, 330, "Business days to close by period", c1)
            + sheet(690, 96, 680, 330, "Manual-journal share by period", c2, "excl. opening balances")
            + sheet(10, 430, 680, 350, "Data-quality & control checks (1/2)", tb)
            + sheet(690, 430, 680, 350, "Data-quality & control checks (2/2)", tb2))
    note = ("<b>Signals recovered</b><br>Close shortens as COGS relief is automated (Jan 2025) and reclasses fall. "
            "DQ03 flags the unsupported GL-only credit to AR control posted in Nov 2025; DQ05 lists duplicate bills.")
    return page(4, "Month-End Close & Controls", "Close cycle, journal mix, trial balance and reconciliations", main, note)


def p6_forecast():
    bt = M["cash_forecast_backtest"]
    last = D["backtest_last_origin"]
    fwd = D["forward_forecast"]
    nx = M["cash_forecast_next_13w"]
    t = tiles([
        ("13-week receipts (forecast)", usd(nx["receipts"]), "from 1 Jul 2026"),
        ("Scheduled AP outflows", usd(nx["ap_disbursements"]), "open bills by due / discount date"),
        ("Back-test: 13-wk total error", pct(bt["total_13w_ape"]["model"]), f"naive run-rate {pct(bt['total_13w_ape']['naive'])}"),
        ("Back-test: weekly WAPE", pct(bt["weekly_wape"]["model"]), f"naive {pct(bt['weekly_wape']['naive'])}"),
        ("Back-test origins", f"{bt['origins']}", f"{bt['first_origin']} → {bt['last_origin']}"),
    ])
    lab = [f"W{r['week']}" for r in last]
    c1 = combo_chart(660, 290, lab, bars=[("Actual receipts", BLUE, [r["actual"] for r in last])],
                     lines=[("Model forecast", ORANGE, [r["model"] for r in last]),
                            ("Naive run-rate", GRAY, [r["naive"] for r in last], "dash")])
    lab2 = [f"W{i + 1}" for i in range(len(fwd))]
    c2 = combo_chart(660, 290, lab2, bars=[("Receipts from open AR", BLUE, [r["from_open_ar"] for r in fwd]),
                                           ("Receipts from new billings", PURPLE, [r["from_new_billings"] for r in fwd]),
                                           ("Scheduled AP outflows", ORANGE, [r["ap_disbursements"] for r in fwd])])
    bd = D["backtest_detail"]
    origins = sorted({r["origin"] for r in bd})
    tot = {o: {k: sum(r[k] for r in bd if r["origin"] == o) for k in ("actual", "model", "naive")} for o in origins}
    rows = [[o, usd(v["actual"], 2), usd(v["model"], 2), f'{(v["model"] / v["actual"] - 1) * 100:+.1f}%',
             usd(v["naive"], 2), f'{(v["naive"] / v["actual"] - 1) * 100:+.1f}%'] for o, v in tot.items()]
    tb = table(["Origin", "Actual 13 wk", "Model", "Model err", "Naive", "Naive err"], rows,
               ["left", "right", "right", "right", "right", "right"])
    main = (t + sheet(10, 96, 680, 330, f"Back-test, origin {bt['last_origin']}: weekly receipts", c1)
            + sheet(690, 96, 680, 330, "Next 13 weeks: expected receipts vs scheduled AP outflows", c2, "from 30 Jun 2026")
            + sheet(10, 430, 1350, 350, "Rolling-origin back-test (13-week totals)", tb, "origins every 4 weeks"))
    note = ("<b>Method</b><br>Segment invoice-to-cash lag curves (censoring-aware), applied to open AR plus a "
            "13-week billing run-rate. Beats the naive run-rate on 13-week totals; weekly accuracy is similar, "
            "because day-level payment timing is noisy.")
    return page(5, "13-Week Cash Forecast", "Receivables-based receipts forecast with back-test (Python, scheduled)", main, note)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pages = {"01-executive-overview": p1_exec, "02-receivables": p2_ar, "03-payables-controls": p3_ap,
             "04-budget-vs-actual": p4_bva, "05-month-end-close": p5_close, "06-cash-forecast": p6_forecast}
    for name, fn in pages.items():
        (OUT / f"{name}.html").write_text(fn(), encoding="utf-8")
        print(OUT / f"{name}.html")


if __name__ == "__main__":
    main()
