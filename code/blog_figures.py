"""Inline SVG charts for the nyxius.io blog post (dark site: white and grey on black), plus PNG previews.

Run: python3 code/blog_figures.py -> figures/blog/*.svg; then code/svg_preview.py renders PNG previews and flags clipped labels.
Every label is kept inside the 660 x 360 viewBox: labels near the right edge are anchored at their end.
"""
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
BLOG = ROOT / "figures" / "blog"
BLOG.mkdir(parents=True, exist_ok=True)

W, H = 660, 360
L, R, T, B = 70, 640, 40, 300
FONT = 'font-family="Source Serif 4, Georgia, serif"'
GRID, MUTED, INK, DIM = "#2a2a2a", "#8c8c8c", "#ffffff", "#5c5c5c"
Q7 = ["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"]


def short(q):
    return f"Q{q[-1]} {q[2:4]}"


def chart(series, xlabels, y0, y1, yticks, label, legend, shade=None, shade_text="AI launches", every=1, ends=None):
    """series: list of (values, stroke, width, dash). x is the index into xlabels.
    ends: optional list of (text, value, stroke) labels drawn at the right end, anchored at their end."""
    n = len(xlabels)

    def X(i):
        return L + 20 + i / (n - 1) * (R - L - 40)

    def Y(v):
        return B - (v - y0) / (y1 - y0) * (B - T)

    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{label}" {FONT}>']
    if shade is not None:
        x_a, x_b = (X(shade - 0.5), X(shade + 0.5))
        out.append(f'<rect x="{x_a:.1f}" y="{T}" width="{x_b - x_a:.1f}" height="{B - T}" fill="#1a1a1a"/>')
        anchor = "end" if X(shade) > R - 60 else "middle"
        out.append(f'<text x="{min(X(shade), R):.1f}" y="{T + 14}" font-size="12" fill="{MUTED}" text-anchor="{anchor}">{shade_text}</text>')
    for v in yticks:
        y = Y(v)
        out.append(f'<line x1="{L}" x2="{R}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        lab = f"{v:+g}¢" if v else "0"
        out.append(f'<text x="{L - 8}" y="{y + 4:.1f}" font-size="12" fill="{MUTED}" text-anchor="end">{lab}</text>')
    for i, q in enumerate(xlabels):
        if i % every == 0 or i == n - 1:
            anchor = "end" if X(i) > R - 25 else "middle"
            out.append(f'<text x="{X(i) + (8 if anchor == "end" else 0):.1f}" y="{B + 20}" font-size="12" fill="{MUTED}" text-anchor="{anchor}">{q}</text>')
    for vals, stroke, width, dash in series:
        da = f' stroke-dasharray="{dash}"' if dash else ""
        pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(vals))
        out.append(f'<polyline fill="none" stroke="{stroke}" stroke-width="{width}"{da} points="{pts}"/>')
        if not dash:
            for i, v in enumerate(vals):
                out.append(f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="3" fill="{stroke}"/>')
    lx = L
    for txt, stroke in legend:
        out.append(f'<line x1="{lx}" x2="{lx + 24}" y1="16" y2="16" stroke="{stroke}" stroke-width="2"/>')
        out.append(f'<text x="{lx + 30}" y="20" font-size="13" fill="{INK}">{txt}</text>')
        lx += 58 + 7.0 * len(txt)
    for txt, v, stroke in ends or []:
        out.append(f'<text x="{R}" y="{Y(v):.1f}" font-size="12" fill="{stroke}" text-anchor="end">{txt}</text>')
    out.append("</svg>")
    return "\n".join(out)


def bars(rows, label, xmax=1.1):
    """Horizontal bars: rows of (text, value, lo, hi, stroke). Value labels sit inside the viewBox."""
    top, step = 44, 58
    x0, x1 = 250, 610

    def X(v):
        return x0 + v / xmax * (x1 - x0)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{label}" {FONT}>']
    for v in [0, 0.5, 1.0]:
        out.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{top - 14}" y2="{top + step * len(rows) - 20}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{X(v):.1f}" y="{top + step * len(rows) - 2}" font-size="12" fill="{MUTED}" text-anchor="middle">{v:g}</text>')
    for k, (txt, v, lo, hi, stroke) in enumerate(rows):
        y = top + k * step
        out.append(f'<text x="{x0 - 12}" y="{y + 5}" font-size="13" fill="{INK}" text-anchor="end">{txt}</text>')
        out.append(f'<rect x="{X(min(v, 0)):.1f}" y="{y - 9}" width="{abs(X(v) - X(0)):.1f}" height="18" fill="{stroke}"/>')
        if lo is not None:
            out.append(f'<line x1="{X(max(lo, 0)):.1f}" x2="{X(min(hi, xmax)):.1f}" y1="{y}" y2="{y}" stroke="{MUTED}" stroke-width="1.5"/>')
        tx = X(max(v, hi if hi is not None else v)) + 8
        anchor = "start"
        if tx > W - 40:
            tx, anchor = X(v) - 6, "end"
        out.append(f'<text x="{tx:.1f}" y="{y + 5}" font-size="13" fill="{INK}" text-anchor="{anchor}">{v:.2f}</text>')
    out.append(f'<text x="{W // 2}" y="{H - 12}" font-size="12" fill="{MUTED}" text-anchor="middle">Response of BDC marks as a share of the benchmark move (line: 95% interval)</text>')
    out.append("</svg>")
    return "\n".join(out)


# 1. Market-wide moves, 2022Q3-2026Q3, non-software loans: fund prices of quoted loans vs BDC marks on unquoted loans
ag = pd.read_csv(OUT / "long_aggregate.csv")
lab = ["2022Q3"] + [w[-6:] for w in ag.window]
fund = [0.0] + list(ag.cum_fund_quoted)
mq = [0.0] + list(ag.cum_mark_quoted)
mu = [0.0] + list(ag.cum_mark_unquoted)
fig1 = chart([(mq, DIM, 1.6, "5 4"), (fund, INK, 2.2, None), (mu, MUTED, 2.2, None)], [short(q) for q in lab],
             -2.6, 4.2, [-2, 0, 2, 4], "Loan prices and BDC marks on loans without a price, 2022 to 2026",
             [("Loan prices", INK), ("BDC marks, no price", MUTED), ("BDC marks, priced", DIM)], shade=lab.index("2026Q1"), shade_text="Q1 26", every=4)

# 2. Quoted vs unquoted software loans in the same BDCs (change since end-2025)
qm = pd.read_csv(OUT / "traded_quoted_means.csv")
qm["q"] = qm.window.str[:6]
qm["lvl"] = np.where(qm.q < "2025Q4", -1, 1) * qm.dmark_w
ser = []
for g, c in [("non_software_quoted", DIM), ("software_unquoted", MUTED), ("software_quoted", INK)]:
    z = qm[qm.group == g].set_index("q").lvl.reindex(Q7).fillna(0.0)
    ser.append((z.tolist(), c, 2.2, None))
fig2 = chart(ser, [short(q) for q in Q7], -13, 2, [-12, -9, -6, -3, 0],
             "BDC marks on software loans with and without a market price",
             [("Software, quoted", INK), ("Software, unquoted", MUTED), ("Other, quoted", DIM)], shade=4)

# 3. The ratios: how much of the market move reached marks
qd = pd.read_csv(OUT / "traded_quoted_did.csv").set_index(["window", "sample"])
inf = pd.read_csv(OUT / "long_inference.csv")
sc = pd.read_csv(OUT / "rv_spread_cutoffs.csv")
sc = sc[(sc.cutoff_bp == 400) & (sc["sample"] == "all BDCs")].iloc[0]
mw = pd.read_csv(OUT / "long_marketwide.csv").set_index("sample").loc["all 16 quarters"]
pt = pd.read_csv(OUT / "traded_passthrough.csv").set_index("sample").loc["2025Q4 to 2026Q1: software"]
rows = [("Quoted loans, same borrower", pt.b, pt.b - 1.96 * pt.se, pt.b + 1.96 * pt.se, INK),
        ("No price, software, ≤ 400 bp", sc.ratio, sc.lo, sc.hi, MUTED),
        ("No price, software shock", inf.ratio.iloc[0], inf.lo.iloc[0], inf.hi.iloc[0], MUTED),
        ("No price, market-wide moves", max(mw.ratio, 0.0), mw.ratio_lo, mw.ratio_hi, MUTED)]
fig3 = bars(rows, "Response of BDC marks as a share of the benchmark move")

# 4. Software vs other loans, average first-lien mark (kept from the first post)
k1 = pd.read_csv(OUT / "k1_marks_by_quarter.csv", index_col=0).loc[Q7]
sw = (k1.all_software - k1.all_software["2025Q4"]).tolist()
ns = (k1.non_sw - k1.non_sw["2025Q4"]).tolist()
fig4 = chart([(ns, MUTED, 2, None), (sw, INK, 2.4, None)], [short(q) for q in Q7], -3.6, 0.8, [-3, -2, -1, 0],
             "First-lien loan marks in 27 BDCs, software against other loans",
             [("Software loans", INK), ("Other loans", MUTED)], shade=4)

for name, svg in [("fig1_market", fig1), ("fig2_quoted", fig2), ("fig3_ratios", fig3), ("fig4_marks", fig4)]:
    (BLOG / f"{name}.svg").write_text(svg)
    print("wrote", name)
old = BLOG / "fig1_marks.svg"
if old.exists():
    old.unlink()
