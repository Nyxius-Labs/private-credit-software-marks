"""Copy the source repo's output files used by the figures and reshape them for pgfplots.

No estimation happens here: every value is copied or rearranged from the source repo's output/ files
(this repository's output/). Run from the paper folder:
    python3 scripts/prep_data.py
"""
import shutil
from pathlib import Path

import pandas as pd

SRC = Path(__file__).resolve().parents[2] / "output"
HERE = Path(__file__).resolve().parent.parent
RAW = HERE / "data" / "src"
OUT = HERE / "data"
RAW.mkdir(parents=True, exist_ok=True)

FILES = [
    "long_event.csv", "long_aggregate.csv", "long_marketwide.csv", "long_inference.csv",
    "robust_inference.csv", "robust_ratio.csv", "robust_reweight.csv", "robust_marketwide.csv",
    "robust_pretrend.csv", "robust_startmark.csv", "k2_quantity_by_quarter.csv", "merton_sensitivity.csv",
    "k3_bdc_price_vs_nav.csv", "traded_quoted_means.csv", "k1_marks_by_quarter.csv", "long_exits.csv",
    "traded_match.csv", "traded_levels.csv", "traded_loose_matches.csv", "long_reweighted.csv",
    "long_windows.csv", "traded_passthrough.csv", "traded_changes.csv", "long_coverage.csv",
    "long_balance.csv", "long_heterogeneity.csv", "long_outcomes.csv", "k4_placebos.csv",
    "k2b_dispersion_did.csv", "spreads_k1_did.csv", "k3_merton_vs_actual.csv", "peer_returns.csv",
    # added after the 2026-12-07 review
    "rv_mechanism_series.csv", "rv_mechanism.csv", "rv_merton_summary.csv", "rv_spread_pik.csv", "rv_updown.csv",
    "rv_randomization.csv", "rv_ratio_subsets.csv", "dollar_gap.csv", "dollar_gap_bdc.csv", "dollar_transfer.csv",
    "interval_levels.csv", "interval_did.csv", "interval_marks.csv",
]
for f in FILES:
    shutil.copy(SRC / f, RAW / f)


def r(x, d=4):
    return round(float(x), d)


# 1. Event study: add the 2025Q4 reference quarter (zero by construction).
ev = pd.read_csv(RAW / "long_event.csv")
ev = pd.concat([ev, pd.DataFrame([{"quarter": "2025Q4", "b_unquoted": 0.0, "se_unquoted": 0.0,
                                   "b_quoted": 0.0, "se_quoted": 0.0}])])
ev = ev.sort_values("quarter").reset_index(drop=True)
ev["idx"] = range(len(ev))
ev["lab"] = ev["quarter"].str.replace("20", "", n=1)
ev[["idx", "quarter", "lab", "b_unquoted", "se_unquoted", "b_quoted", "se_quoted"]].round(4).to_csv(
    OUT / "event.csv", index=False)

# 2. Market-wide paths: cumulative changes with a zero at 2022Q3; quarterly changes for the scatter.
ag = pd.read_csv(RAW / "long_aggregate.csv")
ag["end"] = ag["window"].str.split("-").str[1]
cum = pd.DataFrame({"end": ["2022Q3"] + ag["end"].tolist(),
                    "fund": [0.0] + ag["cum_fund_quoted"].tolist(),
                    "quoted": [0.0] + ag["cum_mark_quoted"].tolist(),
                    "unquoted": [0.0] + ag["cum_mark_unquoted"].tolist()})
cum["idx"] = range(len(cum))
cum["lab"] = cum["end"].str.replace("20", "", n=1)
cum.round(4).to_csv(OUT / "aggregate_cum.csv", index=False)
ag[["window", "fund_quoted", "mark_quoted", "mark_unquoted"]].round(4).to_csv(OUT / "aggregate_q.csv", index=False)

# 3. Four groups after the shock: par-weighted change relative to 2025Q4.
m = pd.read_csv(RAW / "traded_quoted_means.csv")
m = m[m["window"].str.contains("vs 2025Q4")]
m["q"] = m["window"].str[:6]
w = m.pivot(index="q", columns="group", values="dmark_w").reset_index()
w = pd.concat([pd.DataFrame([{"q": "2025Q4", **{c: 0.0 for c in w.columns if c != "q"}}]), w])
w["idx"] = range(len(w))
w.round(4).to_csv(OUT / "fourgroups.csv", index=False)

# 4. Raw marks by group, par-weighted levels.
k1 = pd.read_csv(RAW / "k1_marks_by_quarter.csv").rename(columns={"Unnamed: 0": "q"})
k1["idx"] = range(len(k1))
k1[["idx", "q", "non_sw", "all_software", "targeted_sw", "other_sw"]].to_csv(OUT / "rawmarks.csv", index=False)

# 5. Ratio intervals by inference method (2026Q1 headline ratio).
li = pd.read_csv(RAW / "long_inference.csv")
ri = pd.read_csv(RAW / "robust_inference.csv")
rows = [
    ("Borrower bootstrap", li.iloc[0]["ratio"], li.iloc[0]["lo"], li.iloc[0]["hi"]),
    ("BDC bootstrap", li.iloc[1]["ratio"], li.iloc[1]["lo"], li.iloc[1]["hi"]),
    ("Wild bootstrap by BDC", li.iloc[2]["ratio"], li.iloc[2]["lo"], li.iloc[2]["hi"]),
    ("Fieller borrower clusters", li.iloc[0]["ratio"], ri.iloc[0]["lo"], ri.iloc[0]["hi"]),
    ("Fieller BDC clusters", li.iloc[0]["ratio"], ri.iloc[1]["lo"], ri.iloc[1]["hi"]),
]
ci = pd.DataFrame(rows, columns=["method", "ratio", "lo", "hi"])
ci["y"] = range(len(ci), 0, -1)
ci.round(4).to_csv(OUT / "ratio_ci.csv", index=False)

# 6. Ratio under other choices (robustness.py and long_panel.py rows), for a forest figure.
rr = pd.read_csv(RAW / "robust_ratio.csv")
rw = pd.read_csv(RAW / "robust_reweight.csv")
lr = pd.read_csv(RAW / "long_reweighted.csv")
alt = [
    ("Headline", rr.iloc[0]),
    ("Par-weighted", rr.iloc[1]),
    ("Starting mark $\\geq 98$", rr.iloc[2]),
    ("Starting mark $< 97$", rr.iloc[3]),
    ("Quoted at any date", rr.iloc[4]),
    ("Without BCRED", rr.iloc[5]),
    ("BCRED only", rr.iloc[6]),
    ("Reweighted: all covariates", rw.iloc[0]),
    ("Reweighted: cap 10$\\times$", rw.iloc[1]),
    ("Reweighted: cap 5$\\times$", rw.iloc[2]),
    ("Reweighted: no spread", rw.iloc[3]),
    ("Reweighted: start mark only", rw.iloc[4]),
    ("Large shared loans", lr.iloc[1]),
    ("Spread $\\leq$ quoted p75", lr.iloc[2]),
]
fa = pd.DataFrame([(n, s["ratio"], s["lo"], s["hi"]) for n, s in alt], columns=["spec", "ratio", "lo", "hi"])
fa["y"] = range(len(fa), 0, -1)
fa["hic"] = fa["hi"].clip(upper=1.5)
fa.round(4).to_csv(OUT / "ratio_alt.csv", index=False)

# 7. Lending quantity by quarter.
k2 = pd.read_csv(RAW / "k2_quantity_by_quarter.csv")
k2w = k2.pivot(index="quarter", columns="weights", values=["b", "se"])
k2w.columns = [f"{a}_{b}" for a, b in k2w.columns]
k2w = (k2w * 100).reset_index()
k2w["idx"] = range(1, len(k2w) + 1)
k2w.round(3).to_csv(OUT / "quantity.csv", index=False)

# 8. Merton sensitivity, targeted basket shock, sorted by implied spread.
ms = pd.read_csv(RAW / "merton_sensitivity.csv").sort_values("implied_credit_spread_bp")
ms[["L", "sigma_A", "implied_credit_spread_bp", "targeted_basket_2026Q1", "IGV_2026Q1"]].to_csv(
    OUT / "merton.csv", index=False)

# 9. Listed BDCs: mean quarterly price and NAV total return, percent (same means as the source table).
pn = pd.read_csv(RAW / "k3_bdc_price_vs_nav.csv")
g = pn.groupby("quarter")[["price_tr", "nav_tr"]].mean().mul(100).reset_index()
g["idx"] = range(len(g))
g.round(3).to_csv(OUT / "pricenav.csv", index=False)

# 10. Exits of unquoted loans: share whose last mark was 99 or more, by quarter and sector.
ex = pd.read_csv(RAW / "long_exits.csv")
ex = ex[~ex["quoted"]]
e = ex.pivot(index="exit_quarter", columns="software", values="share_last_mark_ge99").mul(100)
e.columns = ["non_sw", "sw"]
e = e.reset_index()
e["idx"] = range(len(e))
e["lab"] = e["exit_quarter"].str.replace("20", "", n=1)
e.round(2).to_csv(OUT / "exits.csv", index=False)

# 11. Private new-issue spread prediction (D = 3) next to non-software mark changes (review_tests.py section e).
ns = pd.read_csv(RAW / "rv_mechanism_series.csv")
ns = ns[ns.group == "non_software"].copy()
ns["t"] = ns.period
mx = ag.merge(ns[["t", "d_spread_bp"]], on="t", how="inner").dropna(subset=["d_spread_bp"]).reset_index(drop=True)
mx["pred"] = -3 * mx.d_spread_bp / 100
mx["idx"] = range(len(mx))
mx["lab"] = mx["window"].str.split("-").str[1].str.replace("20", "", n=1)
mx[["idx", "lab", "window", "pred", "fund_quoted", "mark_quoted", "mark_unquoted"]].round(4).to_csv(OUT / "mech.csv", index=False)

# 12. Loan-by-loan Merton, base and half-spread calibrations, par-weighted markdowns (positive = markdown).
mm = pd.read_csv(RAW / "rv_merton_summary.csv")
base = mm[mm.calibration == "asset vol = 0.9 x peer equity vol"].set_index("group")
half = mm[mm.calibration.str.contains("half of spread")].set_index("group")
pd.DataFrame({"x": [0.5, 2.5], "group": ["quoted", "unquoted"],
              "model": [-base.loc[g, "model_dmark_par"] for g in ["quoted", "unquoted"]],
              "half": [-half.loc[g, "model_dmark_par"] for g in ["quoted", "unquoted"]],
              "actual": [-base.loc[g, "actual_dmark_par"] for g in ["quoted", "unquoted"]]}).round(3).to_csv(OUT / "merton_loans.csv", index=False)

# 13. Tender transfer table rows (dollar_gap.py), written as LaTeX rows for Appendix Table tab:transfer.
tr = pd.read_csv(RAW / "dollar_transfer.csv")
rows = []
for x in tr.itertuples():
    rows.append(f"{x.ticker} & {x.quarter[2:]} & " + f"{x.repurchased_usd_m:,.0f}".replace(",", "{,}")
                + f" & {x.repurchased_pct_nav:.1f} & {x.requests_pct_nav:.1f} & {x.gap_pct_nav:.2f} & {x.transfer_usd_m:.1f}"
                + f" & {x.transfer_lo_usd_m:.1f}--{x.transfer_hi_usd_m:.1f}" + r"\\")
(OUT / "transfer_rows.tex").write_text("\\newcommand{\\transferRows}{%\n" + "\n".join(rows) + "}\n")

print("wrote", sorted(p.name for p in OUT.glob("*.csv")))
print(g)
