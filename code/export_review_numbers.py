"""Write paper/numbers_review.tex: one LaTeX macro per number from the analyses added after the 2026-12-07 review.

Run from the repo root after review_tests.py, dollar_gap.py and the review scripts of forks A-C:
    python3 code/export_review_numbers.py
Nothing is typed by hand: every macro is read from a file in output/. Files that do not exist yet are skipped with a note.
"""
import pathlib, re
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT, PAP = ROOT / "output", ROOT / "paper"
M = {}


def put(k, v):
    assert re.fullmatch(r"[A-Za-z]+", k), k
    M[k] = v


def n(x, d=2):
    s = f"{x:.{d}f}"
    if s.startswith("-") and float(s) == 0:
        s = s[1:]
    return s.replace("-", "$-$")


def p_txt(p, reps):
    if p == 0:
        return f"$<${1 / reps:.4f}"
    return f"{p:.4f}" if p < 0.001 else n(p, 3)


# ---------------------------------------------------------------- (f) spread quintiles and PIK
sp = pd.read_csv(OUT / "rv_spread_pik.csv")
q = sp[sp["split"] == "spread quintile"].set_index("cell")
put("sqOneHi", f"{q.loc['Q1', 'hi_bp']:.0f}")
put("sqOneNq", f"{int(q.loc['Q1', 'n_sw_quoted'])}")
put("sqOneU", n(-q.loc["Q1", "b_unquoted"])); put("sqOneUSe", n(q.loc["Q1", "se_unquoted"]))
put("sqOneQ", n(-q.loc["Q1", "b_quoted"])); put("sqOneQSe", n(q.loc["Q1", "se_quoted"]))
put("sqOneRatio", n(q.loc["Q1", "b_unquoted"] / q.loc["Q1", "b_quoted"]))
w = sp[sp["split"] == "spread quintile within unquoted software"].set_index("cell")
for k, lab in zip(range(1, 6), ["One", "Two", "Three", "Four", "Five"]):
    put(f"swq{lab}", n(-w.loc[f"Q{k}", "b_unquoted"])); put(f"swq{lab}Se", n(w.loc[f"Q{k}", "se_unquoted"]))
put("swqFiveLo", f"{w.loc['Q5', 'lo_bp']:.0f}"); put("swqOneHi", f"{w.loc['Q1', 'hi_bp']:.0f}")
pk = sp[sp["split"] == "PIK"].set_index("cell")
put("pikU", n(-pk.loc["PIK at 2025Q4", "b_unquoted"])); put("pikUSe", n(pk.loc["PIK at 2025Q4", "se_unquoted"]))
put("pikN", f"{int(pk.loc['PIK at 2025Q4', 'n_sw_unquoted'])}")
put("nopikU", n(-pk.loc["no PIK at 2025Q4", "b_unquoted"])); put("nopikUSe", n(pk.loc["no PIK at 2025Q4", "se_unquoted"]))
log = (OUT / "review_tests.log").read_text()
m = re.search(r"on spread \(per 100 bp\), BDC FE: ([+-][\d.]+) cents \(SE ([\d.]+)\)", log)
put("spSlope", n(float(m.group(1)))); put("spSlopeSe", m.group(2))

# ---------------------------------------------------------------- (g) up / down
ud = pd.read_csv(OUT / "rv_updown.csv").set_index("series")
for key, lab in [("unquoted, rises", "UpU"), ("unquoted, falls", "DnU"), ("quoted, rises", "UpQ"), ("quoted, falls", "DnQ"),
                 ("unquoted, falls minus rises", "DiffU")]:
    put(f"ud{lab}", n(ud.loc[key, "slope"])); put(f"ud{lab}Lo", n(ud.loc[key, "lo"])); put(f"ud{lab}Hi", n(ud.loc[key, "hi"]))

# ---------------------------------------------------------------- (h) ratio subsets and randomization
rs = pd.read_csv(OUT / "rv_ratio_subsets.csv")
def row(spec, w):
    return rs[(rs.spec == spec) & (rs.weights == w)].iloc[0]
for spec, w, lab in [("all 27 BDCs", "unit", "All"), ("all 27 BDCs", "par", "AllPar"), ("all 27 BDCs", "fv0", "AllFv"),
                     ("ten BDCs with quoted software loans", "unit", "Ten"), ("ten BDCs with quoted software loans", "par", "TenPar"),
                     ("BCRED only", "unit", "Bcred"), ("BCRED only", "par", "BcredPar"), ("without BCRED", "unit", "NoBcred")]:
    r = row(spec, w)
    put(f"rs{lab}", n(r.ratio)); put(f"rs{lab}Lo", n(r.lo_borrower)); put(f"rs{lab}Hi", n(r.hi_borrower))
    put(f"rs{lab}U", n(r.b_unquoted)); put(f"rs{lab}Q", n(r.b_quoted))
    if np.isfinite(r.get("lo_bdc", np.nan)):
        put(f"rs{lab}BdcLo", n(r.lo_bdc)); put(f"rs{lab}BdcHi", n(r.hi_bdc))
    put(f"rs{lab}EssQ", f"{r.ess_sw_quoted:.0f}"); put(f"rs{lab}EssU", f"{r.ess_sw_unquoted:.0f}")
# One run per estimate: the headline row (unit weights, all 27 BDCs) uses the same draws as long_panel.py's
# long_inference.csv (2,000 borrower, 4,999 BDC); report that run, not this re-draw (final check, 2026-12-08).
li = pd.read_csv(OUT / "long_inference.csv")
put("rsAllLo", n(li.lo.iloc[0])); put("rsAllHi", n(li.hi.iloc[0])); put("rsAllBdcLo", n(li.lo.iloc[1])); put("rsAllBdcHi", n(li.hi.iloc[1]))
lo1 = pd.read_csv(OUT / "rv_leave_one_out.csv")
for kind, lab in [("BDC", "Bdc"), ("quoted software borrower", "Bor")]:
    x = lo1[lo1.kind == kind].ratio
    put(f"loo{lab}Lo", n(x.min())); put(f"loo{lab}Hi", n(x.max())); put(f"loo{lab}N", str(len(x)))
put("rsTenN", f"{int(row('ten BDCs with quoted software loans', 'unit').n_bdc)}")
m = re.search(r"top 5 borrowers hold (\d+)%", log); put("parTopFive", m.group(1))
ri = pd.read_csv(OUT / "rv_randomization.csv")
for smp, lab in [("all 27 BDCs", "All"), ("BCRED only", "Bcred"), ("without BCRED", "NoBcred")]:
    for st, sl in [("quoted minus unquoted software effect (DiD)", "Did"), ("quoted minus unquoted, software units only", "Sw")]:
        r = ri[(ri["sample"] == smp) & (ri.statistic == st)].iloc[0]
        put(f"ri{lab}{sl}", n(-r.observed)); put(f"ri{lab}{sl}P", p_txt(r.p_two_sided, r.reps))
        put(f"ri{lab}{sl}NullHi", n(-r.null_2_5))
put("riReps", f"{int(ri.reps.iloc[0]):,}".replace(",", "{,}"))

# ---------------------------------------------------------------- (e) mechanism
mc = pd.read_csv(OUT / "rv_mechanism.csv")
ts = mc[mc.test.str.startswith("time series")]
def tsr(y, regs, c):
    return ts[(ts.y == y) & (ts.regressors == regs) & (ts.coef_on == c)].iloc[0]
r = tsr("mark_unquoted", "pred", "pred"); put("mePredU", n(r.coef)); put("mePredULo", n(r.lo)); put("mePredUHi", n(r.hi))
r = tsr("mark_quoted", "pred", "pred"); put("mePredQ", n(r.coef)); put("mePredQLo", n(r.lo)); put("mePredQHi", n(r.hi))
r = tsr("mark_unquoted", "pred+fund_quoted", "pred"); put("meJointPredU", n(r.coef))
r = tsr("mark_unquoted", "pred+fund_quoted", "fund_quoted"); put("meJointFundU", n(r.coef))
r = tsr("mark_quoted", "pred+fund_quoted", "fund_quoted"); put("meJointFundQ", n(r.coef))
r = tsr("mark_quoted", "pred+fund_quoted", "pred"); put("meJointPredQ", n(r.coef))
put("meQuarters", f"{int(ts.n.iloc[0])}")
m = re.search(r"Industry panel, unquoted: slope on -D x d\(industry new-issue spread\) ([+-][\d.]+) \(SE ([\d.]+)\), ([\d,]+) unit", log)
ind = mc[mc.test.str.startswith("industry x quarter") & (mc.y == "mark_unquoted (unit)")].iloc[0]
put("meIndU", n(ind.coef)); put("meIndULo", n(ind.lo)); put("meIndUHi", n(ind.hi))
put("meIndUSe", m.group(2)); put("meIndN", m.group(3).replace(",", "{,}"))
m = re.search(r"Industry panel, quoted: slope on -D x d\(industry new-issue spread\) ([+-][\d.]+) \(SE ([\d.]+)\)", log)
put("meIndQ", n(float(m.group(1)))); put("meIndQSe", m.group(2))
m = re.search(r"Software shock to 2026-03-31: software minus non-software new-issue spread change ([+-][\d.]+) bp -> private-spread prediction ([+-][\d.]+) cents", log)
put("meSwSpread", n(float(m.group(1)), 1)); put("meSwPred", n(float(m.group(2))))
m = re.search(r"median ([\d.]+) years, mean ([\d.]+)", log); put("matMedian", m.group(1))
put("impBpU", re.search(r"unquoted 2026Q1 software effect at D = 3: (\d+) bp", log).group(1))
put("impBpQ", re.search(r"the quoted 2026Q1 software effect at D = 3: (\d+) bp", log).group(1))
se = pd.read_csv(OUT / "rv_mechanism_series.csv")
ns = se[se.group == "non_software"].set_index("period").spread_bp
put("nsSpreadFirst", f"{ns.iloc[0]:.0f}"); put("nsSpreadBase", f"{ns.loc['2025-12-31']:.0f}")
put("nsSpreadPred", n(-3 * (ns.loc["2025-12-31"] - ns.iloc[0]) / 100, 1))

# ---------------------------------------------------------------- (i) Merton loan by loan
mm = pd.read_csv(OUT / "rv_merton_summary.csv")
for cal, lab in [("asset vol = 0.9 x peer equity vol", "Base"), ("asset vol = 0.9 x peer vol, half of spread is credit", "Half"),
                 ("asset vol 0.25", "Low"), ("asset vol 0.35", "Mid")]:
    for g, gl in [("quoted", "Q"), ("unquoted", "U")]:
        r = mm[(mm.calibration == cal) & (mm.group == g)].iloc[0]
        put(f"ml{lab}{gl}", n(-r.model_dmark_par, 1)); put(f"ml{lab}{gl}Slope", n(r.slope_actual_on_model))
        put(f"ml{gl}Actual", n(-r.actual_dmark_par, 1)); put(f"ml{gl}N", f"{int(r.n)}")
        put(f"ml{lab}{gl}L", n(r.L_median))
        put(f"ml{lab}{gl}Ratio", n(r.actual_dmark_par / r.model_dmark_par))

# ---------------------------------------------------------------- (j) dollar gap and transfer
g = pd.read_csv(OUT / "dollar_gap.csv").set_index("quarter")
for qq, lab in [("2026Q1", "One"), ("2026Q2", "Two"), ("2026Q3", "Three")]:
    r = g.loc[qq]
    put(f"gap{lab}", n(r.gap_bn, 1)); put(f"gap{lab}Lo", n(r.gap_bn_lo, 1)); put(f"gap{lab}Hi", n(r.gap_bn_hi, 1))
    put(f"gap{lab}Pct", n(r.gap_pct_nav, 1)); put(f"gap{lab}Cents", n(r.gap_cents))
put("gapParBn", f"{g.loc['2026Q1', 'unq_sw_par_bn']:.0f}"); put("gapNavBn", f"{g.loc['2026Q1', 'nav_bn']:.0f}")
gb = pd.read_csv(OUT / "dollar_gap_bdc.csv")
g1 = gb[(gb.quarter == "2026Q1") & gb.in_main_sample]
put("gapBcred", n(g1[g1.ticker == "BCRED"].gap_bn.iloc[0], 2)); put("gapBcredPct", n(g1[g1.ticker == "BCRED"].gap_pct_nav.iloc[0], 1))
put("gapPctMax", n(g1.gap_pct_nav.max(), 1)); put("gapPctMaxT", g1.loc[g1.gap_pct_nav.idxmax(), "ticker"])
# ---------------------------------------------------------------- (c) N-PORT level tags of interval / tender-offer funds
if (OUT / "interval_levels.csv").exists():
    il = pd.read_csv(OUT / "interval_levels.csv").set_index(["quoted", "interval_tag"])
    qL2, qL3 = il.loc[(1, "L2"), "borrowers"], il.loc[(1, "L3"), "borrowers"]
    uL2, uL3 = il.loc[(0, "L2"), "borrowers"], il.loc[(0, "L3"), "borrowers"]
    put("ivQHeld", f"{int(qL2 + qL3)}"); put("ivQLtwoPct", f"{100 * qL2 / (qL2 + qL3):.0f}")
    put("ivUHeld", f"{int(uL2 + uL3)}"); put("ivULthreePct", f"{100 * uL3 / (uL2 + uL3):.0f}")
    put("ivULtwoFv", n(il.loc[(0, "L2"), "bdc_fv_bn"], 1)); put("ivULthreeFv", n(il.loc[(0, "L3"), "bdc_fv_bn"], 1))
    fl_ = pd.read_csv(OUT / "interval_fund_list.csv")
    idd = pd.read_csv(OUT / "interval_did.csv")
    def ivrow(prefix):
        return idd[idd.spec.str.startswith(prefix)].iloc[0]
    for pre, lab in [("interval-held borrowers, priced = bank-loan", "Sub"), ("interval-held borrowers, priced = N-PORT", "Ltwo"),
                     ("all units, priced = bank-loan fund price or", "Either"), ("quoted vs unquoted that interval funds tag Level 3", "Lthree")]:
        r = ivrow(pre)
        put(f"iv{lab}Ratio", n(r.ratio)); put(f"iv{lab}Lo", n(r.lo)); put(f"iv{lab}Hi", n(r.hi))
        put(f"iv{lab}NQ", f"{int(r.n_sw_priced)}"); put(f"iv{lab}Bdc", f"{int(r.bdcs_sw_priced)}")
    im = pd.read_csv(OUT / "interval_marks.csv").set_index("sample")
    put("ivMarkLthree", n(-im.loc["Level 3 holdings", "b_sw"])); put("ivMarkLthreeSe", n(im.loc["Level 3 holdings", "se_sw"]))
    put("ivMarkLtwo", n(-im.loc["Level 2 holdings", "b_sw"])); put("ivMarkLtwoSe", n(im.loc["Level 2 holdings", "se_sw"]))
    k = "Level 3 holdings, borrower not bank-loan-fund quoted"
    put("ivMarkLthreeU", n(-im.loc[k, "b_sw"])); put("ivMarkLthreeUSe", n(im.loc[k, "se_sw"]))
    put("ivSeries", f"{int(im.loc['Level 3 holdings', 'series'])}")
    pf = fl_[fl_.private_loan_fund.astype(bool)]
    put("ivFunds", f"{pf.series_id.nunique()}"); put("ivLoansBn", n(pf.loans_bn.sum(), 1))
    put("ivLthreeShare", f"{100 * (pf.loans_bn * pf.loans_level3_share).sum() / pf.loans_bn.sum():.0f}")

# ---------------------------------------------------------------- (j) tenders
if (OUT / "dollar_transfer.csv").exists():
    tr = pd.read_csv(OUT / "dollar_transfer.csv")
    put("trTotal", n(tr.transfer_usd_m.sum(), 0)); put("trLo", n(tr.transfer_lo_usd_m.sum(), 0)); put("trHi", n(tr.transfer_hi_usd_m.sum(), 0))
    put("trN", f"{tr.ticker.nunique()}"); put("trTenders", f"{len(tr)}")
    put("trPctMin", n(tr.transfer_pct_nav.min(), 2)); put("trPctMax", n(tr.transfer_pct_nav.max(), 2))
    put("trPctMed", n(tr.transfer_pct_nav.median(), 2))
    put("trRepMin", n(tr.repurchased_pct_nav.min(), 1)); put("trRepMax", n(tr.repurchased_pct_nav.max(), 1))
    put("trReqMax", n(tr.requests_pct_nav.max(), 0))
    put("trRepBn", n(tr.repurchased_usd_m.sum() / 1e3, 1))
    b = tr[tr.ticker == "BCRED"].set_index("quarter")
    put("trBcred", n(b.transfer_usd_m.sum(), 0)); put("trBcredQone", n(b.loc["2026Q1", "transfer_usd_m"], 0))
    put("trBcredQonePct", n(b.loc["2026Q1", "transfer_pct_nav"], 2)); put("trBcredRepQone", n(b.loc["2026Q1", "repurchased_usd_m"] / 1e3, 1))

# ---------------------------------------------------------------- (d) panel back to 2019Q4, eight BDCs (early_panel.py)
if (OUT / "early_marketwide.csv").exists():
    em = pd.read_csv(OUT / "early_marketwide.csv")
    for pre, lab in [("2019Q4-2026Q3", "All"), ("2022Q3-2026Q3", "Late"), ("2019Q4-2022Q2", "Early"), ("all windows without 2020Q1", "NoCovid")]:
        r = em[em["sample"].str.startswith(pre)].iloc[0]
        put(f"ep{lab}Q", f"{int(r.quarters)}")
        put(f"ep{lab}U", n(r.slope_unquoted)); put(f"ep{lab}Qs", n(r.slope_quoted))
        put(f"ep{lab}Ratio", n(r.ratio)); put(f"ep{lab}Lo", n(r.ratio_lo)); put(f"ep{lab}Hi", n(r.ratio_hi))
        put(f"ep{lab}EqRatio", n(r.ratio_eq)); put(f"ep{lab}LagRatio", n(r.lagsum_ratio))
        put(f"ep{lab}UpU", n(r.up_unquoted)); put(f"ep{lab}DnU", n(r.down_unquoted))
        put(f"ep{lab}UpQ", n(r.up_quoted)); put(f"ep{lab}DnQ", n(r.down_quoted))
    ea = pd.read_csv(OUT / "early_aggregate.csv").set_index("window")
    c = ea.loc["2019Q4-2020Q1"]
    put("covFund", n(-c.fund_quoted, 1)); put("covQ", n(-c.mark_quoted, 1)); put("covU", n(-c.mark_unquoted, 1))
    put("covNQ", f"{int(c.n_quoted)}"); put("covNU", f"{int(c.n_unquoted)}")
    rec = ea.loc[["2020Q1-2020Q2", "2020Q2-2020Q3", "2020Q3-2020Q4"]].sum()
    put("covRecFund", n(rec.fund_quoted, 1)); put("covRecQ", n(rec.mark_quoted, 1)); put("covRecU", n(rec.mark_unquoted, 1))
    lv = pd.read_csv(OUT / "early_quoted_levels.csv") if (OUT / "early_quoted_levels.csv").exists() else None
    if lv is not None and "quarter" in lv.columns:
        l = lv.set_index("quarter")
        put("covGap", n(l.loc["2020Q1", "bdc_mark"] - l.loc["2020Q1", "fund_price"], 1))
        put("covWithin", f"{100 * l.loc['2020Q1', 'share_within_1c']:.0f}"); put("covWithinPre", f"{100 * l.loc['2019Q4', 'share_within_1c']:.0f}")
    ec = pd.read_csv(OUT / "early_coverage.csv")
    words = {6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}
    nb = ec[ec.ok.astype(bool)].ticker.nunique()
    put("epBdcs", words.get(nb, str(nb)))
    put("covBdcs", words.get(int(c.bdcs), str(int(c.bdcs))))

# ---------------------------------------------------------------- (a) Level 3 roll-forward, (b) Level 2 shares (level3_tests.py)
if (OUT / "l3_software.csv").exists():
    rmd = (OUT / "l3_results.md").read_text()
    m = re.search(r"BDC-quarters parsed: (\d+); passing validation: (\d+) \((\d+) BDCs", rmd)
    put("lthParsed", m.group(1)); put("lthOk", m.group(2)); put("lthBdcs", m.group(3))
    ls = pd.read_csv(OUT / "l3_software.csv")
    def lsr(reg, out, q="2026Q1"):
        return ls[(ls.quarter == q) & (ls.regressor == reg) & (ls.outcome == out)].iloc[0]
    for lab, reg, out in [("Tot", "software share, all units", "r_total"), ("Unr", "software share, all units", "r_unreal"),
                          ("Fl", "software share, first lien", "r_total"), ("PanAll", "software share, all units", "panel_all"),
                          ("PanU", "software share, all units", "panel_unquoted"), ("PanUN", "software share, all units", "panel_unquoted_nonsw")]:
        r = lsr(reg, out)
        put(f"lth{lab}B", n(-r.b)); put(f"lth{lab}Se", n(r.se_hc1)); put(f"lth{lab}N", f"{int(r.n_bdc)}")
        put(f"lth{lab}Ratio", n(r.ratio_to_quoted)); put(f"lth{lab}Lo", n(r.ratio_wild_lo)); put(f"lth{lab}Hi", n(r.ratio_wild_hi))
    pre = ls[(ls.regressor == "software share, all units") & (ls.outcome == "r_total") & (ls.quarter < "2026Q1") & (ls.quarter >= "2023Q1")]
    put("lthPreSig", f"{int(((pre.wild_lo > 0) | (pre.wild_hi < 0)).sum())}"); put("lthPreN", f"{len(pre)}")
    q2 = lsr("software share, all units", "r_total", "2026Q2"); put("lthQtwoB", n(-q2.b))
    mw = pd.read_csv(OUT / "l3_marketwide.csv")
    def mwr(win, outc):
        return mw[mw.window.str.startswith(win) & (mw.outcome == outc)].iloc[0]
    for lab, win, outc in [("Late", "2022Q4-2026Q3", "Level 3 return, value-weighted"), ("Covid", "2020Q1-2026Q3", "Level 3 return, value-weighted"),
                           ("PanAll", "2022Q4-2026Q3", "loan panel: all units, all liens (par-weighted)"),
                           ("PanU", "2022Q4-2026Q3", "loan panel: unquoted units, all liens and sectors"),
                           ("PanUNS", "2022Q4-2026Q3", "loan panel: unquoted marks (non-software)")]:
        r = mwr(win, outc)
        put(f"lmw{lab}", n(r.slope)); put(f"lmw{lab}Lo", n(r.lo)); put(f"lmw{lab}Hi", n(r.hi)); put(f"lmw{lab}Q", f"{int(r.quarters)}")
    r = mwr("2022Q4-2026Q3", "Level 3 return, value-weighted"); put("lmwLateUp", n(r.slope_up)); put("lmwLateDn", n(r.slope_down))
    m = re.search(r"BDCs with a hierarchy table parsed: (\d+) \((\d+) of the main 27\)", rmd); put("ltwoN", m.group(1)); put("ltwoNMain", m.group(2))
    m = re.search(r"Correlation across BDCs, Level 2 share vs quoted share \(all units\): ([-\d.]+) \(all\), ([-\d.]+) \(main 27\)", rmd)
    put("ltwoCorr", m.group(1)); put("ltwoCorrMain", m.group(2))
    m = re.search(r"Pooled: Level 2 ([\d.]+)% vs quoted ([\d.]+)% \(all\); main 27: Level 2 ([\d.]+)% vs quoted ([\d.]+)%", rmd)
    put("ltwoPool", m.group(1)); put("ltwoPoolQ", m.group(2)); put("ltwoMain", m.group(3)); put("ltwoMainQ", m.group(4))
    m = re.search(r"BDCs whose Level 2 share exceeds their quoted share: (\d+) of (\d+); median difference ([-+\d.]+) pp", rmd)
    put("ltwoAbove", m.group(1)); put("ltwoMedDiff", m.group(3).replace("+", "").replace("-", "$-$"))
    m = re.search(r"BCRED: Level 1 [\d.]+%, Level 2 ([\d.]+)%, Level 3 ([\d.]+)%; quoted share ([\d.]+)% \(all units\), ([\d.]+)% \(first lien\)", rmd)
    put("ltwoBcred", m.group(1)); put("ltwoBcredQ", m.group(3)); put("ltwoBcredQfl", m.group(4))

# ---------------------------------------------------------------- added after the first review round (2026-12-07)
if (OUT / "rv_spread_cutoffs.csv").exists():
    sc = pd.read_csv(OUT / "rv_spread_cutoffs.csv")
    for cut, lab in [(375, "ThreeSevenFive"), (400, "FourHundred"), (449, "FourFourNine"), (450, "FourFifty")]:
        for smp, sl in [("all BDCs", ""), ("without HTGC", "NoH")]:
            r = sc[(sc.cutoff_bp == cut) & (sc["sample"] == smp)]
            if len(r):
                r = r.iloc[0]
                put(f"sc{lab}{sl}", n(r.ratio)); put(f"sc{lab}{sl}Lo", n(r.lo)); put(f"sc{lab}{sl}Hi", n(r.hi))
                put(f"sc{lab}{sl}NU", f"{int(r.n_sw_unquoted)}"); put(f"sc{lab}{sl}NQ", f"{int(r.n_sw_quoted)}")
    m = re.search(r"First-lien units at exactly 450 bp: (\d+), of which unquoted software (\d+)", log)
    put("scAtFifty", m.group(1)); put("scAtFiftyU", m.group(2))
for smp, lab in [("all 27 BDCs, borrower-level permutation", "riBorAll"), ("without BCRED, borrower-level permutation", "riBorNoBcred")]:
    r = ri[(ri["sample"] == smp) & (ri.statistic == "quoted minus unquoted software effect (DiD)")]
    if len(r):
        r = r.iloc[0]
        put(lab, n(-r.observed)); put(lab + "P", p_txt(r.p_two_sided, r.reps))
dg = pd.read_csv(OUT / "dollar_gap.csv").set_index("quarter")
if "gen_bn" in dg.columns:
    put("genOne", n(dg.loc["2026Q1", "gen_bn"], 1)); put("genOneCents", n(dg.loc["2026Q1", "gen_cents"]))
    put("gapOneUnitCents", n(dg.loc["2026Q1", "tau_quoted_unitw"] - dg.loc["2026Q1", "tau_unquoted_unitw"]))
    put("totOne", n(dg.loc["2026Q1", "gen_bn"] + dg.loc["2026Q1", "gap_bn"], 1))
ls2 = pd.read_csv(OUT / "l3_software.csv")
r = ls2[ls2.regressor.str.contains("controlling", na=False)]
if len(r):
    r = r.iloc[0]
    put("lthCtlRatio", n(r.ratio_to_quoted)); put("lthCtlLo", n(r.ratio_wild_lo)); put("lthCtlHi", n(r.ratio_wild_hi)); put("lthCtlN", f"{int(r.n_bdc)}")
ea2 = pd.read_csv(OUT / "early_aggregate.csv").set_index("window")
c2 = ea2.loc["2022Q1-2022Q2"]
put("tzFund", n(-c2.fund_quoted, 1)); put("tzQ", n(-c2.mark_quoted, 1)); put("tzU", n(-c2.mark_unquoted, 1))

# ---------------------------------------------------------------- capped reweighting effects (for tables)
rr = pd.read_csv(OUT / "robust_reweight.csv").set_index("spec")
r = rr.loc["all covariates, weights capped at 10x mean"]
put("rwCapTenU", n(-r.b_unquoted)); put("rwCapTenQ", n(-r.b_quoted))
r = rr.loc["all covariates, weights capped at 5x mean"]
put("rwCapFiveU", n(-r.b_unquoted)); put("rwCapFiveQ", n(-r.b_quoted))
r = rr.loc["all covariates except spread"]
put("rwNoSpU", n(-r.b_unquoted)); put("rwNoSpQ", n(-r.b_quoted))
r = rr.loc["starting mark only"]
put("rwMarkU", n(-r.b_unquoted)); put("rwMarkQ", n(-r.b_quoted))

(PAP / "numbers_review.tex").write_text("% generated by code/export_review_numbers.py from output/; do not edit\n" +
                                       "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in M.items()))
print(f"wrote {len(M)} macros to paper/numbers_review.tex")
