"""Figures for the paper, as PDF and PNG in paper/figs/. Reads only files in output/; no network.

Run from the repo root (after analysis.py, benchmark_traded.py and the two spreads scripts):
    python3 code/make_paper_figures.py
"""
import pathlib, re
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
FIG = ROOT / "paper/figs"
FIG.mkdir(parents=True, exist_ok=True)
BLUE, RED, ORANGE, GRAY = "#1f5fa8", "#c0392b", "#e67e22", "#7f7f7f"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "axes.grid.axis": "y", "grid.color": "#e6e6e6", "legend.frameon": False, "figure.dpi": 100})
QS = ["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"]


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.pdf", metadata={"CreationDate": None})
    fig.savefig(FIG / f"{name}.png", dpi=200)
    plt.close(fig)


# 1. Raw marks, indexed to 2025Q4
k1 = pd.read_csv(OUT / "k1_marks_by_quarter.csv", index_col=0)
fig, ax = plt.subplots(figsize=(6.5, 3.6))
for col, lab, c, ls in [("all_software", "Software", RED, "-"), ("non_sw", "Not software", BLUE, "-"),
                        ("targeted_sw", "Software, AI-targeted category", ORANGE, "--"), ("other_sw", "Software, other", ORANGE, ":")]:
    ax.plot(k1.index, k1[col] - k1.loc["2025Q4", col], ls, color=c, marker="o", ms=3.5, label=lab)
ax.axvline("2025Q4", color=GRAY, lw=0.8, ls=":")
ax.axhline(0, color="k", lw=0.6)
ax.set_ylabel("Cents per dollar of par,\nrelative to 2025Q4")
ax.legend(fontsize=8.5, loc="lower left")
save(fig, "fig_raw_marks")

# 2. Within-BDC difference, all software vs non-software, by window
k2 = pd.read_csv(OUT / "k2_did.csv")
lab = {"2025Q1 to 2025Q4": "2025Q1", "2025Q2 to 2025Q4": "2025Q2", "2025Q3 to 2025Q4": "2025Q3",
       "2026Q1 vs 2025Q4": "2026Q1", "2026Q2 vs 2025Q4": "2026Q2", "2026Q3 vs 2025Q4": "2026Q3"}
k2["q"] = k2.window.map(lab)
# pre windows are changes from q to 2025Q4; plot as the level at q relative to 2025Q4 (sign flipped)
sign = np.where(k2.q < "2025Q4", -1, 1)
e = pd.DataFrame({"q": k2.q, "b": sign * k2.b_sw, "se": k2.se_sw})
e = pd.concat([e, pd.DataFrame([{"q": "2025Q4", "b": 0.0, "se": 0.0}])]).sort_values("q")
fig, ax = plt.subplots(figsize=(6.5, 3.4))
ax.errorbar(e.q, e.b, yerr=1.96 * e.se, fmt="o-", color=RED, capsize=3)
ax.axhline(0, color="k", lw=0.6); ax.axvline("2025Q4", color=GRAY, lw=0.8, ls=":")
ax.set_ylabel("Software minus non-software,\ncents per dollar of par")
save(fig, "fig_did")

# 3. Same-borrower traded price vs BDC mark
ch = pd.read_csv(OUT / "traded_changes.csv")
fig, axes = plt.subplots(1, 2, figsize=(7.5, 3.4), sharey=True)
for ax, g, ttl in [(axes[0], "software", "Software borrowers"), (axes[1], "non_software", "Other borrowers")]:
    c = ch[(ch.group == g) & ((ch.s == "2025-12-31") | (ch.t == "2025-12-31"))]
    rows = [("2025Q4", 0.0, 0.0)]
    for _, r in c.iterrows():
        if r.s == "2025-12-31":
            q = QS[["2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"].index(r.t)]
            rows.append((q, r.d_traded_w, r.d_bdc_w))
        else:
            q = QS[["2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"].index(r.s)]
            rows.append((q, -r.d_traded_w, -r.d_bdc_w))
    z = pd.DataFrame(rows, columns=["q", "tr", "bd"]).sort_values("q")
    ax.plot(z.q, z.tr, "o-", color=RED, label="Fund price of the same loans")
    ax.plot(z.q, z.bd, "s-", color=BLUE, label="BDC mark")
    ax.axhline(0, color="k", lw=0.6); ax.axvline("2025Q4", color=GRAY, lw=0.8, ls=":")
    ax.set_title(ttl, fontsize=10)
    ax.tick_params(axis="x", labelsize=8, rotation=45)
axes[0].set_ylabel("Cents per dollar of par,\nrelative to 2025Q4")
axes[0].legend(fontsize=8, loc="lower left")
save(fig, "fig_traded")

# 4. Pass-through scatter, 2025Q4 to 2026Q1, by borrower
tp = pd.read_csv(ROOT / "data/traded_pairs.csv")
x = tp[(tp.s == "2025-12-31") & (tp.t == "2026-03-31")]
bb = x.groupby("bkey").agg(dt=("d_traded", "first"), db=("d_bdc", "mean"), sw=("software", "max"), par=("par", "sum"))
fig, ax = plt.subplots(figsize=(5.2, 4.2))
for sw, c, lab in [(False, BLUE, "Other borrowers"), (True, RED, "Software borrowers")]:
    z = bb[bb.sw == sw]
    ax.scatter(z.dt.clip(-30, 10), z.db.clip(-30, 10), s=10 + 40 * np.sqrt(z.par / bb.par.max()), color=c, alpha=0.55, label=lab, lw=0)
lim = [-30, 10]
ax.plot(lim, lim, color=GRAY, lw=0.8, ls="--", label="45-degree line")
ax.set_xlim(lim); ax.set_ylim(lim)
ax.set_xlabel("Change in fund price, 2025Q4 to 2026Q1 (cents)")
ax.set_ylabel("Change in BDC mark (cents)")
ax.grid(True, color="#eeeeee")
ax.legend(fontsize=8, loc="upper left")
save(fig, "fig_passthrough")

# 5. BDC share price vs NAV total return
b = pd.read_csv(OUT / "k3_bdc_regressions.csv")
fig, ax = plt.subplots(figsize=(6.5, 3.2))
xx = np.arange(len(b))
ax.bar(xx - 0.18, 100 * b.mean_price_tr, 0.36, color=RED, label="Share price total return")
ax.bar(xx + 0.18, 100 * b.mean_nav_tr, 0.36, color=BLUE, label="NAV total return")
ax.set_xticks(xx); ax.set_xticklabels(b.quarter)
ax.axhline(0, color="k", lw=0.6)
ax.set_ylabel("Percent, mean across BDCs")
ax.legend(fontsize=8.5, loc="lower left")
save(fig, "fig_price_nav")

# 6. Merton sensitivity
ms = pd.read_csv(OUT / "merton_sensitivity.csv")
k1q1 = (k1.loc["2026Q1"] - k1.loc["2025Q4"])
fig, ax = plt.subplots(figsize=(6.0, 3.6))
for L, mk in zip(sorted(ms.L.unique()), ["o", "s", "^", "D"]):
    z = ms[ms.L == L]
    ax.plot(z.implied_credit_spread_bp, z.targeted_basket_2026Q1, mk + "-", color=GRAY, ms=5, lw=0.8, label=f"L = {L:.2f}")
ax.axhline(k1q1.targeted_sw, color=ORANGE, lw=1.4, label="Actual, AI-targeted software")
ax.axhline(k1q1.all_software, color=RED, lw=1.4, ls="--", label="Actual, all software")
ax.set_xlabel("Credit spread implied by the calibration before the shock (bp)")
ax.set_ylabel("Model markdown, 2026Q1 (cents)")
ax.legend(fontsize=7.5, loc="lower left", ncol=2)
save(fig, "fig_merton")

# 7. Marks moved; spreads and lending mix did not
r = k2.set_index("window").loc["2026Q1 vs 2025Q4"]
sp = pd.read_csv(OUT / "spreads_k1_did.csv").set_index("sample").loc["new tranche"]
m = re.search(r"post-2026Q1 change within BDC: (-?[\d.]+) \(se ([\d.]+)", (OUT / "spreads_k2.log").read_text())
qd, qse = float(m.group(1)) * 100, float(m.group(2)) * 100
panels = [("Loan marks", "cents per dollar of par", r.b_sw, r.se_sw),
          ("Spread on new loans", "basis points", sp.did, sp.se),
          ("Share of new borrowers", "percentage points", qd, qse)]
fig, axes = plt.subplots(1, 3, figsize=(7.5, 2.4))
for ax, (ttl, unit, est, se) in zip(axes, panels):
    sig = abs(est) > 1.96 * se
    ax.plot([est - 1.96 * se, est + 1.96 * se], [0, 0], color=RED if sig else GRAY, lw=2.2)
    ax.scatter([est], [0], s=50, color=RED if sig else "white", edgecolor=RED if sig else "k", zorder=3)
    ax.axvline(0, color="k", lw=0.6)
    ax.set_yticks([]); ax.set_title(ttl, fontsize=9.5); ax.set_xlabel(unit, fontsize=8.5)
    w = max(abs(est) + 2.5 * se, 1)
    ax.set_xlim(-w, w); ax.grid(False)
save(fig, "fig_marks_not_prices")
print("wrote", sorted(p.name for p in FIG.glob("*.pdf")))

# 8. Quoted vs unquoted loans, software vs not, change relative to 2025Q4 (same BDC x borrower units)
qm = pd.read_csv(OUT / "traded_quoted_means.csv")
qm["q"] = qm.window.str[:6]
sign = np.where(qm.q < "2025Q4", -1, 1)
qm["lvl"] = sign * qm.dmark_w
fig, ax = plt.subplots(figsize=(6.5, 3.8))
for g, c, ls, lab in [("software_quoted", RED, "-", "Software, quoted"), ("software_unquoted", RED, "--", "Software, unquoted"),
                      ("non_software_quoted", BLUE, "-", "Not software, quoted"), ("non_software_unquoted", BLUE, "--", "Not software, unquoted")]:
    z = pd.concat([qm[qm.group == g][["q", "lvl"]], pd.DataFrame([{"q": "2025Q4", "lvl": 0.0}])]).sort_values("q")
    ax.plot(z.q, z.lvl, ls, color=c, marker="o" if "_quoted" in g else "s", ms=3.5, label=lab)
ax.axhline(0, color="k", lw=0.6); ax.axvline("2025Q4", color=GRAY, lw=0.8, ls=":")
ax.set_ylabel("BDC mark, cents per dollar of par,\nrelative to 2025Q4")
ax.legend(fontsize=8.5, loc="lower left")
save(fig, "fig_quoted")
print("wrote fig_quoted")
