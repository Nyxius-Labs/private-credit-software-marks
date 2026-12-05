"""Inline SVG charts for the nyxius.io blog post (dark site: white and grey on black).

Run: python3 code/blog_figures.py -> figures/blog/*.svg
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
QUARTERS = ["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"]
QLAB = ["Q1 25", "Q2 25", "Q3 25", "Q4 25", "Q1 26", "Q2 26", "Q3 26"]


def chart(series, y0, y1, yticks, label, legend, shade=None):
    """series: list of (values by quarter, stroke, width, dash). x is the quarter index."""
    n = len(QUARTERS)

    def X(i):
        return L + 20 + i / (n - 1) * (R - L - 40)

    def Y(v):
        return B - (v - y0) / (y1 - y0) * (B - T)

    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{label}" {FONT}>']
    if shade is not None:
        x_a, x_b = (X(shade - 0.5), X(shade + 0.5))
        out.append(f'<rect x="{x_a:.1f}" y="{T}" width="{x_b-x_a:.1f}" height="{B-T}" fill="#1a1a1a"/>')
        out.append(f'<text x="{X(shade):.1f}" y="{T+14}" font-size="12" fill="{MUTED}" text-anchor="middle">AI launches</text>')
    for v in yticks:
        y = Y(v)
        out.append(f'<line x1="{L}" x2="{R}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        lab = f"{v:+g}¢" if v else "0"
        out.append(f'<text x="{L-8}" y="{y+4:.1f}" font-size="12" fill="{MUTED}" text-anchor="end">{lab}</text>')
    for i, q in enumerate(QLAB):
        out.append(f'<text x="{X(i):.1f}" y="{B+20}" font-size="12" fill="{MUTED}" text-anchor="middle">{q}</text>')
    for vals, stroke, width, dash in series:
        da = f' stroke-dasharray="{dash}"' if dash else ""
        pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(vals))
        out.append(f'<polyline fill="none" stroke="{stroke}" stroke-width="{width}"{da} points="{pts}"/>')
        for i, v in enumerate(vals):
            out.append(f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="3.5" fill="{stroke}"/>')
    lx = L
    for txt, stroke in legend:
        out.append(f'<line x1="{lx}" x2="{lx+24}" y1="16" y2="16" stroke="{stroke}" stroke-width="2"/>')
        out.append(f'<text x="{lx+30}" y="20" font-size="13" fill="{INK}">{txt}</text>')
        lx += 52 + 6.6 * len(txt)
    out.append("</svg>")
    return "\n".join(out)


# 1. Average first-lien mark, software vs other loans, cents per $ of par relative to 2025 Q4
k1 = pd.read_csv(OUT / "k1_marks_by_quarter.csv", index_col=0).loc[QUARTERS]
sw = (k1.all_software - k1.all_software["2025Q4"]).tolist()
ns = (k1.non_sw - k1.non_sw["2025Q4"]).tolist()
fig1 = chart([(ns, MUTED, 2, None), (sw, INK, 2.4, None)], -3.6, 0.8, [-3, -2, -1, 0],
             "First-lien loan marks in 27 BDCs, software against other loans",
             [("Software loans", INK), ("Other loans", MUTED)], shade=4)

# 2. Quoted vs unquoted loans in the same BDCs (change since end-2025, same BDC-borrower loans)
qm = pd.read_csv(OUT / "traded_quoted_means.csv")
qm["q"] = qm.window.str[:6]
qm["lvl"] = np.where(qm.q < "2025Q4", -1, 1) * qm.dmark_w
ser = []
for g, c in [("non_software_quoted", DIM), ("software_unquoted", MUTED), ("software_quoted", INK)]:
    z = qm[qm.group == g].set_index("q").lvl.reindex(QUARTERS).fillna(0.0)
    ser.append((z.tolist(), c, 2.2, None))
fig2 = chart(ser, -13, 2, [-12, -9, -6, -3, 0],
             "BDC marks on software loans with and without a market price",
             [("Software, quoted", INK), ("Software, unquoted", MUTED), ("Other loans, quoted", DIM)], shade=4)

for name, svg in [("fig1_marks", fig1), ("fig2_quoted", fig2)]:
    (BLOG / f"{name}.svg").write_text(svg)
    print("wrote", name)
print("software", [round(v, 2) for v in sw])
print("non-software", [round(v, 2) for v in ns])
