"""Portfolio figures for the BDC software-loan write-up. Reads only local outputs; no network.

Run (after analysis.py; figure 4 also reads output/spreads_k1_did.csv and output/spreads_k2.log):
    python3 code/make_portfolio_figures.py
Writes figures/portfolio/*.png and prints the numbers each chart labels, so they can be checked against output/.
"""
import pathlib, re
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = pathlib.Path(__file__).resolve().parent.parent
import re as _re
# position count from output/results.md (was hard-coded as 86,463, a pre-audit value)
N_POS = _re.search(r"Position rows with fair value, cost and principal: ([\d,]+)", (ROOT / "output/results.md").read_text()).group(1)
OUT = ROOT / "output"
FIG = ROOT / "figures/portfolio"
FIG.mkdir(parents=True, exist_ok=True)
SPREADS = OUT  # spreads_k1_did.csv and spreads_k2.log come from k1_new_loan_spreads.py and k2_quantity.py

ACCENT, GRAY, LIGHT, INK, INK2 = "#257de0", "#9a9a9a", "#d9d9d9", "#191919", "#666666"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 13, "axes.edgecolor": LIGHT, "axes.linewidth": 1,
    "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "xtick.labelsize": 12, "ytick.labelsize": 12,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "axes.grid.axis": "y",
    "grid.color": "#ececec", "grid.linewidth": 1, "figure.facecolor": "white", "axes.facecolor": "white",
    "savefig.facecolor": "white", "legend.frameon": False,
})


def frame(fig, title, subtitle, source, top=0.80, bottom=0.14, tsize=19):
    fig.text(0.04, 0.955, title, fontsize=tsize, fontweight="bold", color=INK, va="top")
    fig.text(0.04, 0.875, subtitle, fontsize=13.5, color=INK2, va="top")
    fig.text(0.04, 0.025, source, fontsize=10.5, color=INK2, va="bottom")
    fig.subplots_adjust(left=0.10, right=0.96, top=top, bottom=bottom)


# 1. Headline: first-lien marks, software vs everything else, indexed to 2025Q4 (1200 x 675)
k1 = pd.read_csv(OUT / "k1_marks_by_quarter.csv", index_col=0)
q = list(k1.index)
sw = k1.all_software - k1.all_software["2025Q4"]
ns = k1.non_sw - k1.non_sw["2025Q4"]
print(f"[fig1] 2025Q4->2026Q1: software {sw['2026Q1']:+.2f}, non-software {ns['2026Q1']:+.2f} cents; "
      f"2026Q3: software {sw['2026Q3']:+.2f}, non-software {ns['2026Q3']:+.2f}")
fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
x = range(len(q))
ax.axvspan(3.5, 4.5, color="#f3f7fd", zorder=0, lw=0)
ax.text(4, -3.45, "AI launches\nhit software\nstocks", ha="center", va="bottom", fontsize=10.5, color=INK2)
ax.axhline(0, color=GRAY, lw=1)
ax.plot(x, ns, color=INK, lw=1.8, marker="o", ms=6, mec="white", mew=1.5)
ax.plot(x, sw, color=ACCENT, lw=2.4, marker="o", ms=8, mec="white", mew=1.5, zorder=3)
ax.text(4.15, sw["2026Q1"] + 0.12, f"Software {sw['2026Q1']:.1f}¢", fontsize=12.5, color=ACCENT, fontweight="bold", va="center")
ax.text(4.15, ns["2026Q1"] + 0.27, f"Other loans {ns['2026Q1']:.1f}¢", fontsize=12.5, color=INK, fontweight="bold", va="center")
ax.set_xticks(list(x)); ax.set_xticklabels([s.replace("20", "'", 1).replace("Q", " Q") for s in q])
ax.set_ylim(-3.6, 0.8); ax.set_xlim(-0.3, len(q) - 0.4)
ax.set_ylabel("¢ per $ of par, vs 2025 Q4")
frame(fig, "Private credit marked software loans down 2¢",
      "Fair value of first-lien loans in 27 BDCs, per dollar of face value",
      "Source: SEC XBRL schedules of investments, 2025 Q1 to 2026 Q3 (" + N_POS + " positions). Par-weighted.",
      top=0.78, bottom=0.12, tsize=20)
fig.subplots_adjust(left=0.11)
fig.savefig(FIG / "fig1_headline_software_marks.png", dpi=150)
plt.close(fig)

# 2. Merton benchmark: model markdown across calibrations vs the actual markdown
ms = pd.read_csv(OUT / "merton_sensitivity.csv")
mv = pd.read_csv(OUT / "k3_merton_vs_actual.csv")
q1 = mv[(mv.quarter == "2026Q1") & ~mv.category.isin(["none", "non_sw", "broad_saas"])]
ratio_med = q1.ratio_actual_to_model.median()
actual_tg = k1.targeted_sw["2026Q1"] - k1.targeted_sw["2025Q4"]
print(f"[fig2] median actual/model ratio across {len(q1)} targeted categories (baseline): {ratio_med:.2f}; "
      f"actual targeted par-weighted change {actual_tg:+.2f}; baseline model unit-weighted mean {q1.merton_dmark.mean():+.2f}")
base = ms[(ms.L == 0.45) & (ms.sigma_A == 0.45)]
fig, ax = plt.subplots(figsize=(8, 5.4), dpi=180)
ax.axhline(actual_tg, color=ACCENT, lw=2.2)
ax.text(560, actual_tg + 0.35, f"Actual change in marks: {actual_tg:.1f}¢", color=ACCENT, fontsize=12.5, fontweight="bold", ha="right")
for L, g in ms.groupby("L"):
    g = g.sort_values("implied_credit_spread_bp")
    ax.plot(g.implied_credit_spread_bp, g.targeted_basket_2026Q1, color=LIGHT, lw=1, zorder=1)
ax.scatter(ms.implied_credit_spread_bp, ms.targeted_basket_2026Q1, s=60, color=INK2, edgecolor="white", lw=1.2, zorder=3)
ax.axvline(300, color=GRAY, lw=1, ls=(0, (3, 3)))
ax.text(305, -12.2, "baseline\n(300 bp)", fontsize=11, color=INK2, va="bottom")
for _, r in ms.iterrows():
    if (r.L, r.sigma_A) in [(0.3, 0.25), (0.6, 0.35), (0.75, 0.45)]:
        right = r.implied_credit_spread_bp > 600
        ax.annotate(f"L={r.L:.2f}, σ={r.sigma_A:.2f}", (r.implied_credit_spread_bp, r.targeted_basket_2026Q1),
                    xytext=(-7 if right else 7, 7), textcoords="offset points", fontsize=10.5, color=INK2, ha="right" if right else "left")
ax.set_xlim(-20, 740); ax.set_ylim(-12.5, 0.5)
ax.set_xlabel("Credit spread the calibration implies before the shock (bp)")
ax.set_ylabel("Model markdown, 2026 Q1 (¢ per $)")
ax.grid(axis="x", color="#ececec")
frame(fig, "The model's answer depends on the calibration",
      "Merton markdown for the Q1 stock drop of AI-targeted software peers",
      "Source: Yahoo peer returns; Merton model, 5-year debt, r = 4%. Actual = AI-targeted first-lien loans.",
      top=0.81, bottom=0.15, tsize=18)
fig.subplots_adjust(left=0.11)
fig.savefig(FIG / "fig2_merton_sensitivity.png")
plt.close(fig)

# 3. BDC share prices vs NAV, by quarter
b = pd.read_csv(OUT / "k3_bdc_regressions.csv")
print("[fig3] " + "; ".join(f"{r.quarter}: price {r.mean_price_tr*100:+.1f}% NAV {r.mean_nav_tr*100:+.1f}%" for r in b.itertuples()))
fig, ax = plt.subplots(figsize=(8, 5), dpi=180)
ax.set_axisbelow(True)
w = 0.38
xs = range(len(b))
ax.bar([i - w / 2 - 0.01 for i in xs], b.mean_price_tr * 100, w, color=ACCENT, label="Share price total return")
ax.bar([i + w / 2 + 0.01 for i in xs], b.mean_nav_tr * 100, w, color=GRAY, label="NAV total return")
ax.axhline(0, color=INK2, lw=1)
i1 = list(b.quarter).index("2026Q1")
ax.text(i1 - w / 2, b.mean_price_tr[i1] * 100 - 0.4, f"{b.mean_price_tr[i1]*100:.1f}%", ha="center", va="top", fontsize=12, color=INK, fontweight="bold")
ax.text(i1 + w / 2, 0.4, f"{abs(b.mean_nav_tr[i1])*100:.1f}%", ha="center", va="bottom", fontsize=12, color=INK, fontweight="bold")
ax.set_xticks(list(xs)); ax.set_xticklabels([s.replace("20", "'", 1).replace("Q", " Q") for s in b.quarter])
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:+.0f}%" if v else "0"))
ax.set_ylim(-10.5, 4)
ax.legend(loc="lower left", fontsize=12)
frame(fig, "In 2026 Q1, BDC shares fell 8.6%; NAVs were flat",
      "Average quarterly total return across 25-26 listed BDCs",
      "Source: Yahoo prices and dividends; NAV per share from SEC XBRL (companyconcept).", top=0.80, bottom=0.12)
fig.savefig(FIG / "fig3_bdc_price_vs_nav.png")
plt.close(fig)

# 4. Marks moved; spreads and lending did not (software vs non-software, after vs before 2026 Q1)
k2 = pd.read_csv(OUT / "k2_did.csv").set_index("window")
r = k2.loc["2026Q1 vs 2025Q4"]
sp = pd.read_csv(SPREADS / "spreads_k1_did.csv").set_index("sample").loc["new tranche"]
m = re.search(r"post-2026Q1 change within BDC: (-?[\d.]+) \(se ([\d.]+)", (SPREADS / "spreads_k2.log").read_text())
qd, qse = float(m.group(1)) * 100, float(m.group(2)) * 100
panels = [
    ("Loan marks", "¢ per $ of par", [("AI-targeted software", r.b_tg, r.se_tg), ("Other software", r.b_osw, r.se_osw)]),
    ("Spread on new loans", "basis points", [("Software", sp.did, sp.se)]),
    ("Share of new borrowers", "percentage points", [("Software", qd, qse)]),
]
print(f"[fig4] marks tg {r.b_tg:.2f} ({r.se_tg:.2f}), osw {r.b_osw:.2f} ({r.se_osw:.2f}); spreads {sp.did:.1f} ({sp.se:.1f}) n={int(sp.n)}; "
      f"new-borrower share {qd:.1f} pp ({qse:.1f})")
fig, axes = plt.subplots(1, 3, figsize=(10, 4.4), dpi=170)
for ax, (ttl, unit, rows) in zip(axes, panels):
    for j, (lab, est, se) in enumerate(rows):
        y = len(rows) - 1 - j
        sig = abs(est) > 1.96 * se
        ax.plot([est - 1.96 * se, est + 1.96 * se], [y, y], color=ACCENT if sig else GRAY, lw=2.2, solid_capstyle="round")
        ax.scatter([est], [y], s=80, color=ACCENT if sig else "white", edgecolor=ACCENT if sig else INK2, lw=1.8, zorder=3)
        ax.text(est, y + 0.18, f"{est:+.1f}", ha="center", va="bottom", fontsize=12, color=INK, fontweight="bold")
        ax.text(0.0, y - 0.2, lab, transform=ax.get_yaxis_transform(), fontsize=11, color=INK2, va="top")
    ax.axvline(0, color=INK2, lw=1)
    ax.set_ylim(-0.75, len(rows) - 0.3 if len(rows) > 1 else 0.85)
    ax.set_yticks([]); ax.spines["left"].set_visible(False)
    ax.grid(axis="y", visible=False); ax.grid(axis="x", color="#ececec")
    ax.set_title(ttl, loc="left", fontsize=13.5, fontweight="bold", color=INK)
    ax.set_xlabel(unit)
lo = min(r.b_tg - 1.96 * r.se_tg, -0.5); axes[0].set_xlim(lo - 0.3, 0.6)
axes[1].set_xlim(-16, 16); axes[2].set_xlim(-11, 11)
frame(fig, "Marks moved; loan pricing and lending mix did not",
      "Software minus non-software, same BDC, after vs before 2026 Q1. Bars: 95% intervals.",
      "Source: SEC XBRL schedules of investments. Spreads: new tranches; borrowers: 9 BDCs with industry headers.",
      top=0.74, bottom=0.19, tsize=18)
fig.subplots_adjust(wspace=0.25, left=0.04, right=0.97)
fig.savefig(FIG / "fig4_marks_not_prices.png")
plt.close(fig)
# 5. Quoted vs unquoted software loans in the same BDCs (the market benchmark)
import numpy as np
qm = pd.read_csv(OUT / "traded_quoted_means.csv")
qm["q"] = qm.window.str[:6]
qm["lvl"] = np.where(qm.q < "2025Q4", -1, 1) * qm.dmark_w
fig, ax = plt.subplots(figsize=(12, 6.75), dpi=100)
for g, c, lab in [("software_quoted", ACCENT, "Software loans with a market price"), ("software_unquoted", INK, "Software loans without one"),
                  ("non_software_quoted", GRAY, "Other loans with a market price")]:
    z = pd.concat([qm[qm.group == g][["q", "lvl"]], pd.DataFrame([{"q": "2025Q4", "lvl": 0.0}])]).sort_values("q")
    ax.plot(range(len(z)), z.lvl, "-o", color=c, lw=3, ms=7)
    ax.text(len(z) - 0.9, z.lvl.iloc[-1], lab, color=c, fontsize=12, va="center")
    print(f"[fig5] {g}: " + ", ".join(f"{q} {v:+.2f}" for q, v in zip(z.q, z.lvl)))
ax.set_xticks(range(7)); ax.set_xticklabels([s.replace("20", "'", 1).replace("Q", " Q") for s in sorted(qm.q.unique().tolist() + ["2025Q4"])])
ax.set_xlim(-0.3, 9.2)
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:+.0f}" if v else "0"))
_q1 = qm[(qm.group == "software_quoted") & (qm.q == "2026Q1")].lvl.iloc[0]
_u1 = qm[(qm.group == "software_unquoted") & (qm.q == "2026Q1")].lvl.iloc[0]
frame(fig, f"In Q1, quoted software loans fell {abs(_q1):.0f} cents; private ones {abs(_u1):.1f}",
      "Change in BDC marks on first-lien loans since end-2025, cents per dollar of face value",
      "Source: 27 BDCs' SEC filings; market prices from 14 bank-loan funds' Form N-PORT. Same BDC-borrower loans across quarters.",
      top=0.80, bottom=0.10)
fig.savefig(FIG / "fig5_quoted_vs_unquoted.png")
plt.close(fig)

print("wrote", *sorted(x.name for x in FIG.glob("*.png")))

# 6. New headline (1200 x 675): market-wide moves, 2022-2026, quoted fund prices vs BDC marks (non-software)
ag = pd.read_csv(OUT / "long_aggregate.csv")
mw = pd.read_csv(OUT / "long_marketwide.csv").set_index("sample").loc["all 16 quarters"]
lab = ["2022Q3"] + [w[-6:] for w in ag.window]
fund = [0.0] + list(ag.cum_fund_quoted)
mq = [0.0] + list(ag.cum_mark_quoted)
mu = [0.0] + list(ag.cum_mark_unquoted)
print(f"[fig6] cumulative fund {fund[-1]:+.2f}, quoted marks {mq[-1]:+.2f}, unquoted marks {mu[-1]:+.2f}; "
      f"slopes quoted {mw.slope_quoted:.2f}, unquoted {mw.slope_unquoted:.2f}")
fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
x = range(len(lab))
ax.axhline(0, color=GRAY, lw=1)
ax.plot(x, mq, color=GRAY, lw=1.6, ls="--", zorder=2)
ax.plot(x, fund, color=INK, lw=2.0, marker="o", ms=5, mec="white", mew=1.2, zorder=3)
ax.plot(x, mu, color=ACCENT, lw=2.6, marker="o", ms=6, mec="white", mew=1.2, zorder=4)
i_pk = fund.index(max(fund))
ax.text(i_pk, max(fund) + 0.35, "Loan market (fund prices)", ha="center", fontsize=12, color=INK, fontweight="bold")
ax.text(len(lab) - 1.2, mu[-1] - 0.55, "BDC marks, loans\nwith no market price", ha="right", va="top", fontsize=12, color=ACCENT, fontweight="bold")
ax.text(i_pk + 3.5, 3.4, "- - BDC marks, quoted loans", ha="left", va="bottom", fontsize=10.5, color=INK2)
ax.set_xticks(list(x)[::2]); ax.set_xticklabels([s.replace("20", "'", 1).replace("Q", " Q") for s in lab][::2], fontsize=10.5)
ax.set_ylim(-3.6, 4.6); ax.set_xlim(-0.4, len(lab) - 0.6)
ax.set_ylabel("cumulative change, ¢ per $ of par")
frame(fig, "Private loan marks barely follow the market",
      f"Slope of BDC marks on fund prices: {mw.slope_quoted:.2f} with a price, {mw.slope_unquoted:.2f} without",
      "27 BDCs, non-software first-lien loans. Source: SEC XBRL schedules, Form N-PORT.",
      top=0.78, bottom=0.12, tsize=19)
fig.subplots_adjust(left=0.11)
fig.savefig(FIG / "fig0_headline_marks_without_prices.png", dpi=150)
plt.close(fig)
