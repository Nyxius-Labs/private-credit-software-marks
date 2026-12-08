"""Write paper/numbers_review2.tex from the outputs of code/review2_tests.py (and a few existing outputs it combines).

Run from the repo root: python3 code/export_review2_numbers.py   (after review2_tests.py)
Every macro starts with \\rr so that it cannot collide with numbers.tex or numbers_review.tex.
"""
import pathlib
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
M = {}


def f(x, d=2, sign=False):
    if x is None or not np.isfinite(x):
        return "n/a"
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace("-", "$-$").replace("+", "$+$") if sign else s.replace("-", "$-$")


def put(k, v):
    assert k.startswith("rr") and k.isalpha(), k
    M[k] = v


def main():
    # (b) matched samples
    m = pd.read_csv(OUT / "r2_matched.csv")
    for smp, suf in [("all 27 BDCs", ""), ("without HTGC", "NoH")]:
        for meth, nm in [("nn1", "NnOne"), ("nn3", "NnThree"), ("nn5", "NnFive"), ("cem", "Cem")]:
            r = m[(m["sample"] == smp) & (m.method == meth)].iloc[0]
            put(f"rr{nm}{suf}Ratio", f(r.ratio)); put(f"rr{nm}{suf}Lo", f(r.lo)); put(f"rr{nm}{suf}Hi", f(r.hi))
            put(f"rr{nm}{suf}U", f(r.unquoted)); put(f"rr{nm}{suf}Q", f(r.quoted))
            put(f"rr{nm}{suf}NU", str(int(r.unquoted_matched))); put(f"rr{nm}{suf}NQ", str(int(r.quoted_matched)))
    for meth, nm in [("nn1", "NnOne"), ("nn3", "NnThree"), ("cem", "Cem")]:
        r = m[(m["sample"] == "all 27 BDCs") & (m.method == meth)].iloc[0]
        put(f"rr{nm}SpQ", f(r.spread_bp_q, 0)); put(f"rr{nm}SpU", f(r.spread_bp_u, 0))
        put(f"rr{nm}MkQ", f(r.mark_0_q, 1)); put(f"rr{nm}MkU", f(r.mark_0_u, 1))
    # (o) matched ratios: winsorized mark changes, one outlier dropped, wide-quoted unquoted units dropped
    mw_ = pd.read_csv(OUT / "r2_matched_nowide.csv").set_index("match")
    for nm, key in [("WinOne", "nn1, winsorized at 1st/99th pct of all units"), ("WinThree", "nn3, winsorized at 1st/99th pct of all units"),
                    ("WinFive", "nn5, winsorized at 1st/99th pct of all units"), ("WinCem", "cem, winsorized at 1st/99th pct of all units"),
                    ("WinHead", "no matching (headline sample), winsorized at 1st/99th pct of all units"),
                    ("DropOne", "nn1, ai titan parent dropped"), ("DropThree", "nn3, ai titan parent dropped"), ("DropFive", "nn5, ai titan parent dropped"),
                    ("NoWideOne", "nn1, unquoted units quoted under the wide definition dropped"),
                    ("NoWideThree", "nn3, unquoted units quoted under the wide definition dropped")]:
        r = mw_.loc[key]
        put(f"rr{nm}Ratio", f(r.ratio)); put(f"rr{nm}Lo", f(r.lo)); put(f"rr{nm}Hi", f(r.hi))
        put(f"rr{nm}U", f(r.unquoted)); put(f"rr{nm}Q", f(r.quoted))
    md = pd.read_csv(OUT / "r2_matched_diag.csv").set_index("match")
    put("rrMdWide", f(md.loc["nn1", "wide_quoted_pct"], 0)); put("rrMdLtwo", f(md.loc["nn1", "interval_L2_pct"], 0))
    put("rrMdLthree", f(md.loc["nn1", "interval_L3_pct"], 0)); put("rrMdWideAll", f(md.loc["all unquoted software", "wide_quoted_pct"], 0))
    # (a) stratified randomization inference
    ri0 = pd.read_csv(OUT / "r2_randomization_strat.csv")
    for stat_, sfx in [("pooled", ""), ("within", "W")]:
        ri = ri0[ri0.statistic == stat_].set_index("sample")
        for smp, nm in [("all 27 BDCs", ""), ("without BCRED", "NoBcred"), ("without HTGC", "NoH")]:
            for col, tag in [("p_two_sided", "P"), ("p_one_sided", "POne")]:
                p = ri.loc[smp, col]
                put(f"rrRi{sfx}{nm}{tag}", f(p, 4) if p < 0.001 else f(p, 2))
            put(f"rrRi{sfx}{nm}Obs", f(-ri.loc[smp, "observed_did"]))
            put(f"rrRi{sfx}{nm}NullMean", f(-ri.loc[smp, "null_mean"]))
    ri = ri0[ri0.statistic == "pooled"].set_index("sample")
    a_ = ri.loc["all 27 BDCs"]
    put("rrRiReps", f"{int(a_.reps):,}".replace(",", "{,}"))
    put("rrRiMixed", str(int(a_.quoted_sw_units_in_mixed_strata)))
    put("rrRiSwStrata", str(int(a_.mixed_sw_strata))); put("rrRiSwStrataQmaj", str(int(a_.mixed_sw_strata_quoted_majority)))
    put("rrRiQinQmaj", str(int(a_.quoted_units_in_quoted_majority_strata)))
    # (c) software only
    so = pd.read_csv(OUT / "r2_software_only.csv")
    a = so[(so["sample"] == "all 27 BDCs") & (so.weights == "unit")].iloc[0]
    b = so[(so["sample"] == "all 27 BDCs") & (so.weights == "par")].iloc[0]
    put("rrSwOnlyU", f(-a.mean_unquoted)); put("rrSwOnlyQ", f(-a.mean_quoted)); put("rrSwOnlyRatio", f(a.ratio_raw))
    put("rrSwOnlyParRatio", f(b.ratio_raw)); put("rrSwOnlyDiff", f(-a.within_bdc_quoted_minus_unquoted))
    put("rrSwOnlyParU", f(-b.mean_unquoted)); put("rrSwOnlyParQ", f(-b.mean_quoted))
    # (d) two-way clustering
    tw = pd.read_csv(OUT / "r2_twoway.csv")
    put("rrTwSeU", f(tw.se_twoway[0])); put("rrTwSeQ", f(tw.se_twoway[1])); put("rrTwSeRatio", f(tw.se_twoway[2]))
    put("rrTwBdcSeQ", f(tw.se_bdc[1]))
    # (e) cross-BDC
    cb = pd.read_csv(OUT / "r2_crossbdc.csv")

    def cbr(outcome, ctl):
        return cb[(cb.outcome == outcome) & (cb.control == ctl)].iloc[0]
    for nm, o, c in [("UnqCtl", "loan panel: unquoted units", "panel_unquoted_nonsw"), ("Unq", "loan panel: unquoted units", "none"),
                     ("AllCtl", "loan panel: all units", "panel_unquoted_nonsw"), ("FlCtl", "loan panel: unquoted first-lien units", "panel_unq_nonsw_fl"),
                     ("UnqCtlRf", "panel_unquoted (roll-forward BDCs only)", "panel_unquoted_nonsw"),
                     ("RfCtl", "Level 3 roll-forward return", "panel_unquoted_nonsw")]:
        r = cbr(o, c)
        put(f"rrCb{nm}", f(r.ratio_to_quoted)); put(f"rrCb{nm}Lo", f(r.ratio_lo)); put(f"rrCb{nm}Hi", f(r.ratio_hi))
        put(f"rrCb{nm}N", str(int(r.n_bdc)))
    # (f) listed BDC returns
    br = pd.read_csv(OUT / "r2_bdc_returns.csv")
    bo = pd.read_csv(OUT / "r2_bdc_returns_ratio.csv").set_index("regressor")

    def brr(y, regs, reg):
        return br[(br.outcome == y) & (br.regressors == regs) & (br.regressor == reg)].iloc[0]
    for nm, y in [("Price", "price_tr"), ("Nav", "nav_tr"), ("Gap", "gap")]:
        r = brr(y, "sw_nav", "sw_nav")
        put(f"rrBr{nm}C", f(r.cents_per_dollar, 1)); put(f"rrBr{nm}CSe", f(r.cents_se, 1))
        r = brr(y, "unq_sw_nav+q_sw_nav", "unq_sw_nav")
        put(f"rrBrU{nm}C", f(r.cents_per_dollar, 1)); put(f"rrBrU{nm}CSe", f(r.cents_se, 1))
    for nm, reg in [("", "sw_nav"), ("U", "unq_sw_nav")]:
        put(f"rrBr{nm}Share", f(bo.loc[reg, "nav_over_price"])); put(f"rrBr{nm}ShareLo", f(bo.loc[reg, "lo"])); put(f"rrBr{nm}ShareHi", f(bo.loc[reg, "hi"]))
    qq = 5.32045
    put("rrBrNavRatio", f(brr("nav_tr", "sw_nav", "sw_nav").cents_per_dollar / qq))
    put("rrBrN", str(int(brr("nav_tr", "sw_nav", "sw_nav").n_bdc)))
    # (g) Merton LTV
    lt = pd.read_csv(OUT / "r2_merton_ltv.csv")
    for nm, c in [("Base", "asset vol = 0.9 x peer equity vol"), ("Low", "asset vol 0.25"), ("Mid", "asset vol 0.35"),
                  ("Half", "asset vol = 0.9 x peer vol, half of spread is credit")]:
        for g, gg in [("Q", "quoted"), ("U", "unquoted")]:
            put(f"rrLtv{nm}{g}", f(lt[(lt.calibration == c) & (lt.group == gg)].ltv_median.iloc[0]))
    # (h) level gaps
    lv = pd.read_csv(OUT / "r2_level_gap.csv").set_index("base")
    put("rrLvGenFirstQfour", f(lv.loc["2022Q3", "general_gap_2025q4"], 2, True))
    put("rrLvGenFirstQone", f(lv.loc["2022Q3", "general_gap_2026q1"]))
    put("rrLvGenFirstBn", f(lv.loc["2022Q3", "general_gap_2026q1_bn"], 1))
    put("rrLvGenMin", f(lv.general_gap_2026q1.min())); put("rrLvGenMax", f(lv.general_gap_2026q1.max()))
    put("rrLvGenBnMin", f(lv.general_gap_2026q1_bn.min(), 1)); put("rrLvGenBnMax", f(lv.general_gap_2026q1_bn.max(), 1))
    put("rrLvGenBaseQfour", f(lv.loc["2025Q4", "general_gap_2026q1"]))
    put("rrLvSwMin", f(lv.sw_gap_2026q1.min())); put("rrLvSwMax", f(lv.sw_gap_2026q1.max()))
    put("rrLvSwBnMin", f(lv.sw_gap_bn_on_par.min(), 1)); put("rrLvSwBnMax", f(lv.sw_gap_bn_on_par.max(), 1))
    put("rrLvSwFirst", f(lv.loc["2022Q3", "sw_gap_2026q1"]))
    # equal-weighted dollar gap at 2026Q1 (unit-weighted gap on the same par)
    dg = pd.read_csv(OUT / "dollar_gap.csv").set_index("quarter")
    unit_gap = dg.loc["2026Q1", "tau_quoted_unitw"] - dg.loc["2026Q1", "tau_unquoted_unitw"]
    put("rrGapUnitBn", f(unit_gap * dg.loc["2026Q1", "unq_sw_par_bn"] / 100, 1))
    put("rrGenParBn", f(dg.loc["2026Q1", "gen_bn"] / (dg.loc["2026Q1", "gen_cents"] / 100), 0))
    # (i) transfers net of issuance
    tn = pd.read_csv(OUT / "r2_transfer_net.csv")
    put("rrTrIssBn", f(tn.issued_same_m.sum() / 1e3, 1)); put("rrTrNet", f(tn.transfer_net_same_m.sum(), 0))
    nx = tn.dropna(subset=["issued_next_m"])
    put("rrTrNextGross", f(nx.transfer_gross_m.sum(), 0)); put("rrTrNextNet", f(nx.transfer_net_next_m.sum(), 0))
    put("rrTrNextNetSame", f(nx.transfer_net_same_m.sum(), 0)); put("rrTrNextN", str(len(nx)))
    bq1 = tn[(tn.ticker == "BCRED") & (tn.quarter == "2026Q1")].iloc[0]
    put("rrTrBcredIssBn", f(bq1.issued_same_m / 1e3, 1))
    tr = pd.read_csv(OUT / "dollar_transfer.csv")
    put("rrTrPctPaid", f(100 * tr.transfer_usd_m.sum() / tr.repurchased_usd_m.sum(), 1))
    # (j) attrition
    at = pd.read_csv(OUT / "r2_attrition.csv")

    def atr(sec, g):
        return at[(at.sector == sec) & (at.group == g)].iloc[0]
    for nm, g in [("Q", "quoted"), ("U", "unquoted")]:
        r = atr("software", g)
        put(f"rrAt{nm}HeldTwo", f(r.held_q2_pct, 0)); put(f"rrAt{nm}HeldThree", f(r.held_q3_pct, 0))
        put(f"rrAt{nm}ParExit", f(r.exits_last_mark_ge99_pct, 0)); put(f"rrAt{nm}Exits", str(int(r.exits_by_q3)))
        put(f"rrAt{nm}Units", str(int(r.units_2025q4)))
    # (k) general vs software
    gv = pd.read_csv(OUT / "r2_general_vs_software.csv")
    put("rrGvsUnit", f(gv.value[0])); put("rrGvsPar", f(gv.value[1]))
    mw = pd.read_csv(OUT / "robust_marketwide.csv").set_index("spec")
    put("rrLagRatio", f(mw.loc["unquoted, sum of slopes on lags 0-2", "slope"] / mw.loc["quoted, sum of slopes on lags 0-2", "slope"]))
    # (l) targeted
    tg = pd.read_csv(OUT / "r2_targeted.csv").set_index("group")
    put("rrTgFund", f(tg.loc["targeted", "mean_fund_change"], 1, True)); put("rrTgFundOther", f(tg.loc["other software", "mean_fund_change"], 1, True))
    put("rrTgFundDiff", f(tg.loc["targeted minus other", "mean_fund_change"], 1, True)); put("rrTgFundDiffSe", f(tg.loc["targeted minus other", "se"], 1))
    put("rrTgFundN", str(int(tg.loc["targeted", "borrowers"]))); put("rrTgFundNOther", str(int(tg.loc["other software", "borrowers"])))
    put("rrTgEq", f(-tg.loc["peer equity: mean of category baskets", "mean_fund_change"], 1))
    put("rrTgEqW", f(-tg.loc["peer equity: baskets weighted by targeted BDC borrowers", "mean_fund_change"], 1))
    put("rrIgv", f(-tg.loc["IGV", "mean_fund_change"], 1))
    # (m) counts
    ct = pd.read_csv(OUT / "r2_counts.csv")

    def ctr(sec, g):
        return ct[(ct.sector == sec) & (ct.group == g)].iloc[0]
    put("rrNsQUnits", f"{int(ctr('non-software', 'quoted').units):,}".replace(",", "{,}"))
    put("rrNsUUnits", f"{int(ctr('non-software', 'unquoted').units):,}".replace(",", "{,}"))
    put("rrNsQBelow", f(ctr("non-software", "quoted").below97_pct, 1)); put("rrNsUBelow", f(ctr("non-software", "unquoted").below97_pct, 1))
    put("rrSwUNoSpread", str(int(ctr("software", "unquoted").no_spread)))
    put("rrSwQBand", str(int(ctr("software", "quoted").between97_98)))
    # (n) new-issue slope
    lo = pd.read_csv(OUT / "r2_mech_loo.csv")
    put("rrMeLooLo", f(lo.slope[1:].min())); put("rrMeLooHi", f(lo.slope[1:].max()))
    put("rrMeDShort", f(lo.slope[0] * 3 / 2.5)); put("rrMeDLong", f(lo.slope[0] * 3 / 3.8))
    for nm, D in [("Short", 2.5), ("Long", 3.8)]:
        put(f"rrImpBpU{nm}", f(100 * 0.976938 / D, 0)); put(f"rrImpBpQ{nm}", f(100 * 5.32045 / D, 0))
    # pass-through rates in the 2020Q1 and 2022Q2 episodes (output/early_aggregate.csv, as covQ etc. in numbers_review.tex)
    ea = pd.read_csv(OUT / "early_aggregate.csv").set_index("window")
    c, t = ea.loc["2019Q4-2020Q1"], ea.loc["2022Q1-2022Q2"]
    put("rrCovQPass", f(c.mark_quoted / c.fund_quoted)); put("rrCovUPass", f(c.mark_unquoted / c.fund_quoted))
    put("rrTzUPass", f(t.mark_unquoted / t.fund_quoted))
    # one-quarter placebo windows of the main contrast, 2025 (output/long_windows.csv)
    lw = pd.read_csv(OUT / "long_windows.csv").set_index("window")
    for nm, w in [("One", "2024Q4-2025Q1"), ("Two", "2025Q1-2025Q2"), ("Three", "2025Q2-2025Q3"), ("Four", "2025Q3-2025Q4")]:
        r = lw.loc[w]
        put(f"rrPlU{nm}", f(r.b_unquoted, 2, True)); put(f"rrPlUSe{nm}", f(r.se_unquoted))
        put(f"rrPlQ{nm}", f(r.b_quoted, 2, True)); put(f"rrPlQSe{nm}", f(r.se_quoted))
    lines = ["% Generated by code/export_review2_numbers.py from output/r2_*.csv; do not edit by hand."]
    lines += [f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in M.items()]
    (ROOT / "paper/numbers_review2.tex").write_text("\n".join(lines) + "\n")
    print(f"wrote {len(M)} macros to paper/numbers_review2.tex")


if __name__ == "__main__":
    main()
