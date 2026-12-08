"""Write paper/numbers.tex (one LaTeX macro per number quoted in the text) and paper/tab_*.tex from output/.

Run from the repo root after `make results`: python3 code/export_numbers.py
Nothing here is typed by hand: every macro and table cell is read from a file in output/ or data/.
"""
import pathlib, re
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT, PAP = ROOT / "output", ROOT / "paper"
PAP.mkdir(exist_ok=True)
M = {}


def f(x, d=2, sign=False):
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace("-", "$-$") if not sign else s.replace("-", "$-$").replace("+", "$+$")


def num(x, d=2):
    """Plain number for macros used in text and math: minus as en-dash-free hyphen inside math is fine."""
    return f"{x:.{d}f}"


def put(k, v):
    assert re.fullmatch(r"[A-Za-z]+", k), k
    M[k] = v


res = (OUT / "results.md").read_text()

# ---------------- coverage
EXT = {"HLEND", "OCIC", "ADS", "ASIF", "GCRED"}   # non-traded BDCs used only in the heterogeneity test
covall = pd.read_csv(OUT / "coverage.csv")
covall = covall[~covall.ticker.isin(EXT)]
cov = covall[covall.period >= "2025-03-31"]
put("nBDC", str(cov.ticker.nunique()))
put("nBDCQ", str(len(cov)))
put("nBDCQall", str(cov.ticker.nunique() * 7))
m = re.search(r"Position rows with fair value, cost and principal: ([\d,]+) \(per quarter ([\d,]+) to ([\d,]+)\); fair value per quarter \$(\d+)bn to \$(\d+)bn", res)
put("nRows", m.group(1).replace(",", "{,}")); put("fvLo", m.group(4)); put("fvHi", m.group(5))
m = re.search(r"at 2025Q4: ([\d,]+); borrowers ([\d,]+); FV \$(\d+)bn", res)
put("nUnits", m.group(1).replace(",", "{,}")); put("nBorrowers", m.group(2).replace(",", "{,}")); put("fvBase", m.group(3))
m = re.search(r"Software share of first-lien FV at 2025Q4: ([\d.]+)%; targeted share: ([\d.]+)%", res)
put("swShare", m.group(1)); put("tgShare", m.group(2))
grp = {}
for g in ["targeted_sw", "other_sw", "non_sw"]:
    m = re.search(rf"first lien, {g}: ([\d,]+) BDC-borrower units, ([\d,]+) borrowers, FV \$([\d.]+)bn", res)
    grp[g] = (m.group(1).replace(",", "{,}"), m.group(2).replace(",", "{,}"), m.group(3))

# ---------------- K1 raw marks
k1 = pd.read_csv(OUT / "k1_marks_by_quarter.csv", index_col=0)
d1 = k1.loc["2026Q1"] - k1.loc["2025Q4"]
d2 = k1.loc["2026Q2"] - k1.loc["2025Q4"]
d3 = k1.loc["2026Q3"] - k1.loc["2025Q4"]
put("rawSwQone", num(-d1.all_software)); put("rawNonQone", num(-d1.non_sw))
put("rawTgQone", num(-d1.targeted_sw)); put("rawOswQone", num(-d1.other_sw))
put("rawSwQtwo", num(-d2.all_software)); put("rawSwQthree", num(-d3.all_software)); put("rawNonQthree", num(-d3.non_sw))
put("rawTgPre", num(-(k1.loc["2025Q4", "targeted_sw"] - k1.loc["2025Q1", "targeted_sw"])))

# ---------------- K2 within-BDC
k2 = pd.read_csv(OUT / "k2_did.csv").set_index("window")
q1, q2, q3 = k2.loc["2026Q1 vs 2025Q4"], k2.loc["2026Q2 vs 2025Q4"], k2.loc["2026Q3 vs 2025Q4"]
for nm, r in [("Qone", q1), ("Qtwo", q2), ("Qthree", q3)]:
    put("didSw" + nm, num(-r.b_sw)); put("didSwSe" + nm, num(r.se_sw))
put("didSwWins", num(-q1.b_sw_wins)); put("didSwWinsSe", num(q1.se_sw_wins))
put("didTg", num(-q1.b_tg)); put("didTgSe", num(q1.se_tg)); put("didOsw", num(-q1.b_osw)); put("didOswSe", num(q1.se_osw))
put("didTgWithin", num(-q1.b_tg_within_sw)); put("didTgWithinSe", num(q1.se_tg_within_sw))
put("didQonehit", num(-q1.b_q1hit)); put("didLaterhit", num(-q1.b_tg_later))
put("nKtwo", f"{int(q1.n):,}".replace(",", "{,}")); put("nKtwoBorr", f"{int(q1.borrowers):,}".replace(",", "{,}"))
pre = k2.loc[["2025Q1 to 2025Q4", "2025Q2 to 2025Q4", "2025Q3 to 2025Q4"]]
put("didPreMaxAbs", num(pre.b_sw.abs().max())); put("didPreMaxSe", num(pre.se_sw.max()))
m = re.search(r"5 largest negative contributors account for (-?\d+\.\d+)", res)
put("medContribFive", num(-float(m.group(1))))
m = re.search(r"Par-weighted mean change of targeted units, 2025Q4 to 2026Q1: ([-\d.]+) cents", res)
put("tgParMean", num(-float(m.group(1))))
m = re.search(r"medallia\s+crm_support\s+(\d+)\s+([\d.]+)\s+([-\d.]+)\s+([-\d.]+)", res)
put("medalliaDmark", num(-float(m.group(3)), 1)); put("medalliaContrib", num(-float(m.group(4))))
put("medalliaPar", num(float(m.group(2)) / 1000, 1))
m = re.search(r"dropping the 5 most negative targeted borrowers: targeted coefficient ([-\d.]+) \(SE ([\d.]+)\)", res)
put("dropFive", num(-float(m.group(1)))); put("dropFiveSe", m.group(2))
m = re.search(r"non_sw\s+([-\d.]+)\s+([\d.]+)\s+\d+\nother_sw\s+([-\d.]+)\s+([\d.]+)\s+\d+\ntargeted_sw\s+([-\d.]+)\s+([\d.]+)", res)
put("medianOsw", num(-float(m.group(3)))); put("medianTg", num(-float(m.group(5))))
put("shareDownNon", num(100 * float(m.group(2)), 0)); put("shareDownSw", num(100 * float(m.group(6)), 0))

# ---------------- placebos and dispersion
k4 = pd.read_csv(OUT / "k4_placebos.csv").set_index("test")
r = k4.loc["placebo sectors vs other non-software, 2025Q4 to 2026Q1"]
put("plcSector", f(r.b, 2, True)); put("plcSectorSe", num(r.se))
r = k4.loc["second vs first lien, software borrowers, 2025Q4 to 2026Q1"]
put("secondLienSw", num(-r.b, 1)); put("secondLienSwSe", num(r.se, 1))
r = k4.loc["second vs first lien, non-software, 2025Q4 to 2026Q1"]
put("secondLienNon", num(-r.b, 1)); put("secondLienNonSe", num(r.se, 1))
dd = pd.read_csv(OUT / "k2b_dispersion_did.csv").set_index("window")
put("dispTg", num(dd.loc["2025Q4 to 2026Q1", "b_tg"])); put("dispTgSe", num(dd.loc["2025Q4 to 2026Q1", "se_tg"]))
put("dispFake", num(dd.loc["2025Q3 to 2025Q4", "b_tg"])); put("dispFakeSe", num(dd.loc["2025Q3 to 2025Q4", "se_tg"]))

# ---------------- traded benchmark
tr = (OUT / "traded_results.md").read_text()
m = re.search(r"calendar quarter end, 2025Q1-2026Q3: (\d+) of (\d+) downloaded \((\d+) filings", tr)
put("nFunds", m.group(1)); put("nFundsAll", m.group(2)); put("nFundFilings", m.group(3))
fl = pd.read_csv(OUT / "nport_fund_list.csv")
put("fundAssets", num(fl.net_assets_bn.sum(), 0))
m = re.search(r"level 2: ([\d.]+)%", tr); put("fundLevelTwo", num(float(m.group(1)), 0))
m = re.search(r"Distinct fund borrowers \(name key\): ([\d,]+)", tr); put("nFundBorrowers", m.group(1).replace(",", "{,}"))
mr = pd.read_csv(OUT / "traded_match.csv").set_index("sector")
for s, k in [("software", "Sw"), ("non_software", "Non"), ("all", "All")]:
    r = mr.loc[s]
    put(f"match{k}Borr", str(int(r.borrowers_matched))); put(f"match{k}BorrAll", f"{int(r.borrowers):,}".replace(",", "{,}"))
    put(f"match{k}Fv", num(r.fv_matched_bn, 1)); put(f"match{k}FvAll", num(r.fv_bn, 1))
    put(f"match{k}FvShare", num(100 * r.share_fv, 1)); put(f"match{k}BorrShare", num(100 * r.share_borrowers, 1))
m = re.search(r"upper bound on matching with more funds\): (\d+) borrowers, \$([\d.]+)bn", tr)
put("matchAnyBorr", m.group(1)); put("matchAnyFv", m.group(2))
lv = pd.read_csv(OUT / "traded_levels.csv").set_index(["quarter", "group"])
put("withinOneSw", num(100 * lv.loc[("2025Q4", "software"), "share_abs_gap_lt1"], 0))
put("withinOneNon", num(100 * lv.loc[("2025Q4", "non_software"), "share_abs_gap_lt1"], 0))
put("gapSwQone", num(lv.loc[("2026Q1", "software"), "gap_w"])); put("gapNonQone", num(lv.loc[("2026Q1", "non_software"), "gap_w"]))
put("gapMedMax", num(lv.gap_med.abs().max()))
ch = pd.read_csv(OUT / "traded_changes.csv").set_index(["window", "group"])
for w, k in [("2025Q4 to 2026Q1", "Qone"), ("2025Q4 to 2026Q2", "Qtwo"), ("2025Q4 to 2026Q3", "Qthree")]:
    for g, gk in [("software", "Sw"), ("non_software", "Non")]:
        r = ch.loc[(w, g)]
        put(f"sb{gk}Traded{k}", num(-r.d_traded_w)); put(f"sb{gk}Bdc{k}", num(-r.d_bdc_w))
        put(f"sb{gk}Borr{k}", str(int(r.borrowers))); put(f"sb{gk}Units{k}", str(int(r.units)))
pt = pd.read_csv(OUT / "traded_passthrough.csv").set_index("sample")
for lab, k in [("2025Q4 to 2026Q1: software", "PtSwQone"), ("2025Q4 to 2026Q1: non-software", "PtNonQone"),
               ("pooled post windows (2025Q4-2026Q3): all", "PtPost"), ("pooled pre-shock windows (2025Q1-2025Q4): all", "PtPre"),
               ("2025Q1 to 2025Q2: all", "PtQtwoTwentyFive"), ("pooled post windows, traded price >= 80 at start: all", "PtPostPerf")]:
    put(k, num(pt.loc[lab, "b"])); put(k + "Se", num(pt.loc[lab, "se"]))
r = pt.loc["pooled post windows: software interaction"]
put("PtInter", f(r.b_d_traded_x_sw, 2, True)); put("PtInterSe", num(r.se_d_traded_x_sw))
put("nPtPost", str(int(pt.loc["pooled post windows (2025Q4-2026Q3): all", "n"])))
put("nPtPostBorr", str(int(pt.loc["pooled post windows (2025Q4-2026Q3): all", "borrowers"])))
qd = pd.read_csv(OUT / "traded_quoted_did.csv").set_index(["window", "sample"])
for w, k in [("2026Q1 vs 2025Q4", "Qone"), ("2026Q2 vs 2025Q4", "Qtwo"), ("2026Q3 vs 2025Q4", "Qthree")]:
    r = qd.loc[(w, "all")]
    put("qU" + k, num(-r.b_sw_unquoted)); put("qUSe" + k, num(r.se_sw_unquoted))
    put("qQ" + k, num(-r.b_sw_quoted)); put("qQSe" + k, num(r.se_sw_quoted))
    put("qRatio" + k, num(r.ratio_unquoted_to_quoted)); put("qDiff" + k, num(-r.b_diff)); put("qDiffSe" + k, num(r.se_diff))
put("qRatioBins", num(qd.loc[("2026Q1 vs 2025Q4", "with 2025Q4 mark bins"), "ratio_unquoted_to_quoted"]))
put("qRatioPerf", num(qd.loc[("2026Q1 vs 2025Q4", "2025Q4 mark >= 97"), "ratio_unquoted_to_quoted"]))
put("nSwQuotedQone", str(int(qd.loc[("2026Q1 vs 2025Q4", "all"), "n_sw_quoted"])))
pre_q = qd.xs("all", level="sample").loc[["2025Q1 to 2025Q4", "2025Q2 to 2025Q4", "2025Q3 to 2025Q4"]]
put("qPreDiffMaxAbs", num(pre_q.b_diff.abs().max())); put("qPreDiffSeMin", num(pre_q.se_diff.min()))
ci = pd.read_csv(OUT / "traded_ratio_ci.csv").iloc[0]
put("qRatioLo", num(ci.ratio_lo)); put("qRatioHi", num(ci.ratio_hi))
qm = pd.read_csv(OUT / "traded_quoted_means.csv").set_index(["window", "group"])
for g, gk in [("software_quoted", "SwQ"), ("software_unquoted", "SwU"), ("non_software_quoted", "NonQ"), ("non_software_unquoted", "NonU")]:
    put("mean" + gk + "Qone", num(-qm.loc[("2026Q1 vs 2025Q4", g), "dmark_w"]))
    put("mean" + gk + "Qtwo", num(-qm.loc[("2026Q2 vs 2025Q4", g), "dmark_w"]))
    put("mean" + gk + "Qthree", num(-qm.loc[("2026Q3 vs 2025Q4", g), "dmark_w"]))

# ---------------- Merton
put("mertonTg", num(-float(re.search(r"\(unit-weighted, baseline calibration\): ([-\d.]+) cents", res).group(1))))
mk = pd.read_csv(OUT / "k3_merton_vs_actual.csv")
tgc = ["accounting", "analytics", "crm_support", "design", "devtools", "education", "findata", "hr", "legal", "lifesci", "rpa", "security"]
put("mertonRatioMed", num(mk[(mk.quarter == "2026Q1") & mk.category.isin(tgc)].ratio_actual_to_model.median()))
ms = pd.read_csv(OUT / "merton_sensitivity.csv")
put("mertonLo", num(-ms.targeted_basket_2026Q1.max(), 1)); put("mertonHi", num(-ms.targeted_basket_2026Q1.min(), 1))
low = ms[ms.implied_credit_spread_bp.between(50, 80)]
put("mertonLowSpreadLo", num(-low.targeted_basket_2026Q1.max(), 1)); put("mertonLowSpreadHi", num(-low.targeted_basket_2026Q1.min(), 1))
put("mertonBaseSpread", re.search(r"Baseline implied credit spread: (\d+) bp", res).group(1))
pr = pd.read_csv(OUT / "peer_returns.csv", index_col=0)
put("igvQone", num(-100 * pr.loc["IGV", "2026Q1"], 0)); put("spyQone", num(-100 * pr.loc["SPY", "2026Q1"], 1))
put("peerLo", num(-100 * pr.loc["security", "2026Q1"], 0)); put("peerHi", num(-100 * pr.loc["devtools", "2026Q1"], 0))
put("bizdQone", num(-100 * pr.loc["BIZD", "2026Q1"], 1))

# ---------------- BDC price vs NAV
b = pd.read_csv(OUT / "k3_bdc_regressions.csv").set_index("quarter")
r = b.loc["2026Q1"]
put("bdcPriceQone", num(-100 * r.mean_price_tr, 1)); put("bdcNavQone", "0.0" if abs(100 * r.mean_nav_tr) < 0.05 else f(100 * r.mean_nav_tr, 1, True))
put("navSlope", num(-r.b_navtr_sw, 3)); put("navSlopeSe", num(r.se_navtr_sw, 3))
put("navSlopeTen", num(-10 * r.b_navtr_sw, 1))
put("gapSlope", num(-r.b_gap_sw, 3)); put("gapSlopeSe", num(r.se_gap_sw, 3))
put("nBDCprice", str(int(r.n)))

# ---------------- spreads and quantity
sp = pd.read_csv(OUT / "spreads_k1_did.csv").set_index("sample")
put("spreadDid", f(sp.loc["new tranche", "did"], 1, True)); put("spreadDidSe", num(sp.loc["new tranche", "se"], 1))
put("spreadCIHi", num(sp.loc["new tranche", "did"] + 1.96 * sp.loc["new tranche", "se"], 1))
put("nNewTranche", f"{int(sp.loc['new tranche', 'n']):,}".replace(",", "{,}"))
put("spreadNewBorr", f(sp.loc["new borrower at BDC", "did"], 1, True)); put("spreadNewBorrSe", num(sp.loc["new borrower at BDC", "se"], 1))
put("spreadPar", f(sp.loc["new tranche, cost/par 0.95-1.0", "did"], 1, True)); put("spreadParSe", num(sp.loc["new tranche, cost/par 0.95-1.0", "se"], 1))
k2l = (OUT / "spreads_k2.log").read_text()
m = re.search(r"post-2026Q1 change within BDC: (-?[\d.]+) \(se ([\d.]+), BDC-clustered, (\d+) BDCs\), n=(\d+)", k2l)
put("qtyDid", f(100 * float(m.group(1)), 1, True)); put("qtyDidSe", num(100 * float(m.group(2)), 1))
put("nQtyBDC", m.group(3)); put("nQty", m.group(4))
kq = pd.read_csv(OUT / "k2_quantity_by_quarter.csv").set_index(["weights", "quarter"])
for qq_, k in [("2026Q1", "Qone"), ("2026Q2", "Qtwo"), ("2026Q3", "Qthree")]:
    put("qty" + k, f(100 * kq.loc[("count", qq_), "b"], 1, True)); put("qty" + k + "Se", num(100 * kq.loc[("count", qq_), "se"], 1))
    put("qtyPar" + k, f(100 * kq.loc[("par", qq_), "b"], 1, True)); put("qtyPar" + k + "Se", num(100 * kq.loc[("par", qq_), "se"], 1))
k1l = (OUT / "spreads_k1.log").read_text()
m = re.search(r"software pre gap ([-\d.]+) \(se ([\d.]+)\); n=\d+", k1l)
put("spreadPreGap", f(float(m.group(1)), 1, True)); put("spreadPreGapSe", m.group(2))

# ---------------- long panel (long_panel.py)
put("longBDCQ", str(len(covall)))
put("longRows", f"{int(covall.n_positions.sum()):,}".replace(",", "{,}"))
fil = pd.read_csv(ROOT / "data/filings.csv")
fil = fil[~fil.ticker.isin(EXT)]
put("longFilings", str(len(fil))); put("longFilingsOk", str(int(fil.ok.sum())))
lc = pd.read_csv(OUT / "long_coverage.csv", index_col=0)
put("longBDCfirst", str(int(lc.bdcs.iloc[0]))); put("longBDCyrtwo", str(int(lc.loc["2023Q1", "bdcs"])))
put("longFvFirst", num(lc.fv_bn.iloc[0], 0)); put("longFvLast", num(lc.fv_bn.iloc[-1], 0))
nf = pd.read_csv(OUT / "nport_funds.csv")
put("longFundFilings", str(len(nf)))
ag = pd.read_csv(OUT / "long_aggregate.csv").set_index("window")
put("aggFundPeak", num(ag.cum_fund_quoted.max())); put("aggUnqAtPeak", f(ag.cum_mark_unquoted.loc[ag.cum_fund_quoted.idxmax()]))
put("aggPeakQ", ag.cum_fund_quoted.idxmax()[-6:])
put("aggUnqEnd", f(ag.cum_mark_unquoted.iloc[-1])); put("aggFundEnd", f(ag.cum_fund_quoted.iloc[-1]))
for w, k in [("2024Q4-2025Q1", "Tariff"), ("2025Q4-2026Q1", "Qone"), ("2023Q2-2023Q3", "Rally")]:
    r = ag.loc[w]
    put("agg" + k + "Fund", f(r.fund_quoted)); put("agg" + k + "MarkQ", f(r.mark_quoted)); put("agg" + k + "MarkU", f(r.mark_unquoted))
lr = (OUT / "long_results.md").read_text()
m = re.search(r"to 2022Q2 (-?[\d.]+); to 2022Q3 (-?[\d.]+)", lr)
put("fundPreTagQtwo", num(-float(m.group(1)))); put("fundPreTagQthree", f(float(m.group(2))))
mw = pd.read_csv(OUT / "long_marketwide.csv").set_index("sample")
put("mwQuarters", str(int(mw.loc["all 16 quarters", "quarters"])))
put("aggTariffFundAbs", num(-ag.loc["2024Q4-2025Q1", "fund_quoted"], 1)); put("aggQoneFundAbs", num(-ag.loc["2025Q4-2026Q1", "fund_quoted"], 1))
for lab, k in [("all 16 quarters", "All"), ("without 2026Q1", "NoQone"), ("before 2026", "Pre")]:
    r = mw.loc[lab]
    put("mw" + k + "U", num(r.slope_unquoted)); put("mw" + k + "Q", num(r.slope_quoted)); put("mw" + k + "Ratio", num(r.ratio))
    put("mw" + k + "Lo", f(r.ratio_lo)); put("mw" + k + "Hi", num(r.ratio_hi))
    put("mw" + k + "TwoQ", num(r.ratio_two_q)); put("mw" + k + "TwoQLo", f(r.ratio_two_q_lo)); put("mw" + k + "TwoQHi", num(r.ratio_two_q_hi))
    put("mw" + k + "ULag", num(r.unq_lag))
inf = pd.read_csv(OUT / "long_inference.csv")
for i, k in enumerate(["Bor", "Bdc", "Wild", "Pool"]):
    put("inf" + k + "Lo", num(inf.lo.iloc[i])); put("inf" + k + "Hi", num(inf.hi.iloc[i]))
put("poolRatio", num(inf.ratio.iloc[3])); put("poolU", num(-inf.b_unquoted.iloc[3])); put("poolQ", num(-inf.b_quoted.iloc[3]))
rw = pd.read_csv(OUT / "long_reweighted.csv")
for i, k in enumerate(["Rw", "Big", "Sp"]):
    r = rw.iloc[i]
    put(k.lower() + "Ratio", num(r.ratio)); put(k.lower() + "Lo", num(r.lo)); put(k.lower() + "Hi", num(r.hi))
    put(k.lower() + "U", num(-r.b_unquoted)); put(k.lower() + "Q", num(-r.b_quoted)); put(k.lower() + "N", f"{int(r.n):,}".replace(",", "{,}"))
bal = pd.read_csv(OUT / "long_balance.csv").set_index(["sector", "covariate"])
put("balSpreadQ", num(bal.loc[("software", "spread_bp"), "quoted"], 0)); put("balSpreadU", num(bal.loc[("software", "spread_bp"), "unquoted"], 0))
put("balHoldQ", num(bal.loc[("software", "n_holders"), "quoted"], 1)); put("balHoldU", num(bal.loc[("software", "n_holders"), "unquoted"], 1))
put("balPikU", num(100 * bal.loc[("software", "pik0"), "unquoted"], 0)); put("balPikQ", num(100 * bal.loc[("software", "pik0"), "quoted"], 0))
put("balParQ", num(np.exp(bal.loc[("software", "log_par"), "quoted"]) / 1e6, 0)); put("balParU", num(np.exp(bal.loc[("software", "log_par"), "unquoted"]) / 1e6, 0))
ev = pd.read_csv(OUT / "long_event.csv")
pre = ev[ev.p < "2025-12-31"]
put("evNPre", str(len(pre))); put("evPreMaxU", num(pre.b_unquoted.abs().max())); put("evPreMaxQ", num(pre.b_quoted.abs().max()))
put("evPreSigU", str(int(((pre.b_unquoted / pre.se_unquoted).abs() > 1.96).sum())))
put("evPreSigQ", str(int(((pre.b_quoted / pre.se_quoted).abs() > 1.96).sum())))
cwin = pd.read_csv(OUT / "long_windows.csv").set_index("window")
for w, k in [("2026Q1-2026Q2", "Qtwo"), ("2026Q2-2026Q3", "Qthree")]:
    put("winU" + k, f(cwin.loc[w, "b_unquoted"], 2, True)); put("winUSe" + k, num(cwin.loc[w, "se_unquoted"]))
    put("winQ" + k, f(cwin.loc[w, "b_quoted"], 2, True)); put("winQSe" + k, num(cwin.loc[w, "se_quoted"]))
pairs = pd.read_csv(OUT / "long_same_borrower_pairs.csv")
m = re.search(r"another tranche: (\d+) pairs, (\d+) borrowers, of which software (\d+)", lr)
put("sbPairs", m.group(1)); put("sbBorrows", m.group(2)); put("sbSwBorr", m.group(3))
m = re.search(r"fund-priced tranche (-?[\d.]+), of the other tranches (-?[\d.]+) cents; difference (-?[\d.]+) \(SE ([\d.]+)\); ratio of sums (-?[\d.]+)", lr)
put("sbFund", num(-float(m.group(1)))); put("sbOther", num(-float(m.group(2)))); put("sbDiff", f(float(m.group(3)), 2, True))
put("sbDiffSe", m.group(4)); put("sbRatio", m.group(5).rstrip("."))
put("sbSlope", num(np.polyfit(pairs.fund_tranche, pairs.other, 1)[0]))
het = pd.read_csv(OUT / "long_heterogeneity.csv").set_index(["characteristic", "loans"])
for c, k in [("non_traded", "Nt"), ("internal", "Int"), ("sw_share", "Sws"), ("leverage", "Lev"), ("non_traded, without ASIF", "NtNoAsif"),
             ("non_traded, BCRED only", "NtBcred")]:
    r = het.loc[(c, "unquoted")]
    put("het" + k, f(r.b_interaction, 2, True)); put("het" + k + "Se", num(r.se_interaction))
be = pd.read_csv(OUT / "long_bdc_effects.csv").set_index("ticker")
put("asifEff", f(be.loc["ASIF", "b_sw_unquoted"], 2, True)); put("asifEffSe", num(be.loc["ASIF", "se"]))
oc = pd.read_csv(OUT / "long_outcomes.csv").set_index(["q", "bin"])
r5, r1, r0 = oc.loc[(0, "fell 5+ cents")], oc.loc[(0, "fell 1-5")], oc.loc[(0, "fell <1 or rose")]
put("ocFiveN", str(int(r5.units))); put("ocFiveDeep", num(100 * r5.below80_q3, 0)); put("ocOneDeep", num(100 * r1.below80_q3, 0))
put("ocZeroDeep", num(100 * r0.below80_q3, 0)); put("ocFiveExit", num(100 * r5.exit_by_q3, 0)); put("ocOneExit", num(100 * r1.exit_by_q3, 0))
put("ocFiveRebound", f(r5.further_change_q1_q3, 1, True)); put("ocFivePik", num(100 * r5.pik_switch, 0)); put("ocOnePik", num(100 * r1.pik_switch, 0))
ex = pd.read_csv(OUT / "long_exits.csv")
e25 = ex[ex.software & ex.exit_quarter.isin(["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1"])]
e26 = ex[ex.software & ex.exit_quarter.isin(["2026Q2", "2026Q3"])]
put("exitParSwPre", num(100 * np.average(e25.share_last_mark_ge99, weights=e25.n), 0))
put("exitParSwPost", num(100 * np.average(e26.share_last_mark_ge99, weights=e26.n), 0)); put("exitNSwPost", str(int(e26.n.sum())))
n26 = ex[~ex.software & ex.exit_quarter.isin(["2026Q2", "2026Q3"])]
put("exitParNonPost", num(100 * np.average(n26.share_last_mark_ge99, weights=n26.n), 0))
ip = pd.read_csv(OUT / "long_passthrough.csv")
ipq = ip[(ip["sample"] == "before 2026 (no AI shock)") & (ip.group == "quoted") & (ip.cluster == "bkey")].iloc[0]
put("indPreQ", num(abs(ipq.b0)) if abs(ipq.b0) < 0.005 else f(ipq.b0, 2, True)); put("indPreQSe", num(ipq.se0))
ipa = pd.read_csv(OUT / "long_passthrough_ratio.csv").set_index("sample")
put("indAllRatio", num(ipa.loc["all quarters, all industries", "ratio_contemp"])); put("indAllLo", num(ipa.loc["all quarters, all industries", "lo_contemp"]))
put("indAllHi", num(ipa.loc["all quarters, all industries", "hi_contemp"]))
put("indCumRatio", num(ipa.loc["all quarters, all industries", "ratio_cum"]))

# ---------------- robustness (robustness.py, added in the 2026-12-07 audit)
rb = pd.read_csv(OUT / "robust_ratio.csv").set_index("spec")
for lab, k in [("par-weighted", "Par"), ("starting mark >= 98", "Hi"), ("starting mark < 97", "Lo"),
               ("quoted = fund price at any report date 2024-12 to 2026-09", "Any"), ("without BCRED", "NoBcred"), ("BCRED only", "Bcred")]:
    r = rb.loc[lab]
    lo, hi = r.lo, r.hi
    # One run per estimate: where review_tests.py resamples the same specification with more draws (2,000 borrower
    # draws against 1,000 here), its interval is the one reported (final check, 2026-12-08).
    sub = {"Par": ("all 27 BDCs", "par"), "NoBcred": ("without BCRED", "unit"), "Bcred": ("BCRED only", "unit")}
    if k in sub and (OUT / "rv_ratio_subsets.csv").exists():
        rv = pd.read_csv(OUT / "rv_ratio_subsets.csv")
        rr = rv[(rv.spec == sub[k][0]) & (rv.weights == sub[k][1])].iloc[0]
        lo, hi = rr.lo_borrower, rr.hi_borrower
    put("rb" + k + "Ratio", num(r.ratio)); put("rb" + k + "Lo", f(lo)); put("rb" + k + "Hi", num(hi))
    put("rb" + k + "U", num(-r.b_unquoted)); put("rb" + k + "Q", num(-r.b_quoted)); put("rb" + k + "N", str(int(r.n_sw_quoted)))
sm = pd.read_csv(OUT / "robust_startmark.csv").set_index("group")
put("smQBelow", num(100 * sm.loc["software quoted", "share_below_97"], 0)); put("smUBelow", num(100 * sm.loc["software unquoted", "share_below_97"], 0))
pj = pd.read_csv(OUT / "robust_pretrend.csv").set_index("group")
put("pjU", num(pj.loc["unquoted", "p"])); put("pjQ", num(pj.loc["quoted", "p"]))
hl = rb.loc["headline (unweighted, quoted at 2025Q4)"]
put("nSwQuotedBorr", str(int(hl.quoted_borrowers_sw)))
ri = pd.read_csv(OUT / "robust_inference.csv")
put("fiBorLo", num(ri.lo.iloc[0])); put("fiBorHi", num(ri.hi.iloc[0])); put("fiBdcLo", num(ri.lo.iloc[1])); put("fiBdcHi", num(ri.hi.iloc[1]))
put("wcrP", num(ri.p.iloc[2], 3)); put("wcrT", f(ri.t.iloc[2]))
rwr = pd.read_csv(OUT / "robust_reweight.csv").set_index("spec")
for lab, k in [("all covariates (paper)", "All"), ("all covariates, weights capped at 10x mean", "CapTen"),
               ("all covariates, weights capped at 5x mean", "CapFive"), ("all covariates except spread", "NoSp"), ("starting mark only", "Mark")]:
    r = rwr.loc[lab]
    put("eb" + k + "Ratio", num(r.ratio)); put("eb" + k + "Lo", f(r.lo)); put("eb" + k + "Hi", num(r.hi))
    put("eb" + k + "Ess", num(r.ess_sw_unquoted, 0)); put("eb" + k + "MaxW", num(100 * r.max_weight_share_sw, 1))
put("ebNsw", f"{int(rwr.loc['all covariates (paper)', 'n_sw_unquoted']):,}".replace(",", "{,}"))
rm = pd.read_csv(OUT / "robust_marketwide.csv").set_index("spec")
put("mwEqU", num(rm.loc["equal-weighted unquoted, same quarter", "slope"]))
put("mwLagSumU", num(rm.loc["unquoted, sum of slopes on lags 0-2", "slope"])); put("mwLagSumQ", num(rm.loc["quoted, sum of slopes on lags 0-2", "slope"]))
put("mwIvU", num(rm.loc["unquoted, split-sample IV (median of 200 splits)", "slope"]))
v_ = rm.loc["unquoted, split-sample IV, 5th percentile", "slope"]; put("mwIvLo", "0.00" if abs(v_) < 0.005 else f(v_)); put("mwIvHi", num(rm.loc["unquoted, split-sample IV, 95th percentile", "slope"]))
put("aggQuotEnd", f(ag.cum_mark_quoted.iloc[-1]))
m = re.search(r"First-lien other tranches only \(n=(\d+) pairs, (\d+) borrowers\): fund-priced (-?[\d.]+), other (-?[\d.]+); difference (-?[\d.]+) \(SE ([\d.]+)\); median difference (-?[\d.]+)", lr)
put("sbFlPairs", m.group(1)); put("sbFlFund", num(-float(m.group(3)))); put("sbFlOther", num(-float(m.group(4))))
put("sbFlDiff", f(float(m.group(5)), 2, True)); put("sbFlDiffSe", m.group(6)); put("sbFlDiffMed", f(float(m.group(7).rstrip(".")), 2, True))

# ---------------- write numbers.tex
lines = ["% Auto-generated by code/export_numbers.py from output/. Do not edit by hand."]
for k, v in M.items():
    lines.append(f"\\newcommand{{\\{k}}}{{{v}}}")
(PAP / "numbers.tex").write_text("\n".join(lines) + "\n")


# ---------------- tables
def table(name, caption, label, colspec, header, body, notes):
    s = [f"% Auto-generated by code/export_numbers.py. Do not edit by hand.",
         "\\begin{table}[htbp]\\centering\\small", f"\\caption{{{caption}}}\\label{{{label}}}",
         ("\\resizebox{\\linewidth}{!}{" if len(colspec) > 6 else "") + f"\\begin{{tabular}}{{{colspec}}}\\toprule", header + "\\\\\\midrule"]
    s += [r if r.startswith("\\midrule") else r + "\\\\" for r in body]
    s += ["\\bottomrule\\end{tabular}" + ("}" if len(colspec) > 6 else ""), "\\begin{minipage}{.95\\linewidth}\\footnotesize\\vspace{3pt}", notes, "\\end{minipage}\\end{table}"]
    (PAP / f"{name}.tex").write_text("\n".join(s) + "\n")


def cse(b, se, d=2):
    return f"${b:+.{d}f}$ & $({se:.{d}f})$"


# Table 1: sample
body = [f"AI-targeted software & {grp['targeted_sw'][0]} & {grp['targeted_sw'][1]} & {grp['targeted_sw'][2]}",
        f"Other software & {grp['other_sw'][0]} & {grp['other_sw'][1]} & {grp['other_sw'][2]}",
        f"Not software & {grp['non_sw'][0]} & {grp['non_sw'][1]} & {grp['non_sw'][2]}"]
table("tab_sample", "First-lien loans in the BDC panel at the end of 2025", "tab:sample", "lrrr",
      "Group & BDC--borrower units & Borrowers & Fair value (\\$bn)", body,
      "Notes: A unit is one BDC, one borrower and one lien class, with US-dollar par and a mark between 2 and 125 cents. "
      "Software means the word ``software'' appears in the borrower's industry label, description or name in any filing. "
      "AI-targeted software is software in a product category that an early-2026 AI launch named (hand-coded for the 112 largest software borrowers, keyword rule for the rest).")

# Table 2: within-BDC difference by window
rows = []
lab = {"2025Q1 to 2025Q4": "2025Q1 to 2025Q4", "2025Q2 to 2025Q4": "2025Q2 to 2025Q4", "2025Q3 to 2025Q4": "2025Q3 to 2025Q4",
       "2026Q1 vs 2025Q4": "2025Q4 to 2026Q1", "2026Q2 vs 2025Q4": "2025Q4 to 2026Q2", "2026Q3 vs 2025Q4": "2025Q4 to 2026Q3"}
for w, r in k2.iterrows():
    rows.append(f"{lab[w]} & {cse(r.b_sw, r.se_sw)} & {cse(r.b_tg, r.se_tg)} & {cse(r.b_osw, r.se_osw)} & {cse(r.b_tg_within_sw, r.se_tg_within_sw)} & {int(r.n):,}".replace(",", "{,}"))
rows.insert(3, "\\midrule")
table("tab_did", "Change in marks, software against other loans in the same BDC", "tab:did", "lrrrrrrrrr",
      "Window & \\multicolumn{2}{c}{All software} & \\multicolumn{2}{c}{AI-targeted} & \\multicolumn{2}{c}{Other software} & \\multicolumn{2}{c}{Targeted vs other sw.} & Units",
      rows,
      "Notes: Each row is a regression of the change in a BDC--borrower first-lien unit's mark (cents per dollar of par) between the two quarters on group dummies "
      "and BDC fixed effects; the base group is non-software loans, except in the last pair of columns, which uses software loans only. "
      "Standard errors in parentheses are clustered by borrower. The first three rows are pre-shock windows.")

# Table 3: same borrower
rows = []
for w in ["2025Q1 to 2025Q2", "2025Q2 to 2025Q3", "2025Q3 to 2025Q4", "2025Q4 to 2026Q1", "2026Q1 to 2026Q2", "2026Q2 to 2026Q3"]:
    cs, cn = ch.loc[(w, "software")], ch.loc[(w, "non_software")]
    ps, pn = pt.loc[f"{w}: software"], pt.loc[f"{w}: non-software"]
    rows.append(f"{w} & {int(cs.borrowers)} & ${cs.d_traded_w:+.2f}$ & ${cs.d_bdc_w:+.2f}$ & {ps.b:.2f} ({ps.se:.2f}) & {int(cn.borrowers)} & ${cn.d_traded_w:+.2f}$ & ${cn.d_bdc_w:+.2f}$ & {pn.b:.2f} ({pn.se:.2f})")
rows.insert(3, "\\midrule")
table("tab_samebor", "Same borrowers: fund prices and BDC marks", "tab:samebor", "lrrrrrrrr",
      " & \\multicolumn{4}{c}{Software borrowers} & \\multicolumn{4}{c}{Other borrowers}\\\\\\cmidrule(lr){2-5}\\cmidrule(lr){6-9}"
      "Window & Borr. & Fund & BDC & Slope & Borr. & Fund & BDC & Slope",
      rows,
      "Notes: Borrowers held as first-lien loans by a BDC and as loans by at least one of the bank-loan funds at both quarter ends. "
      "Fund: par-weighted change in the price of the same fund's same loan (cents per dollar of par). BDC: par-weighted change in the BDC--borrower unit's mark. "
      "Slope: regression of the BDC change on the fund change with BDC fixed effects, standard errors clustered by borrower.")

# Table 4: quoted vs unquoted
rows = []
for w in ["2025Q1 to 2025Q4", "2025Q2 to 2025Q4", "2025Q3 to 2025Q4", "2026Q1 vs 2025Q4", "2026Q2 vs 2025Q4", "2026Q3 vs 2025Q4"]:
    r = qd.loc[(w, "all")]
    rows.append(f"{lab[w]} & {cse(r.b_sw_unquoted, r.se_sw_unquoted)} & {cse(r.b_sw_quoted, r.se_sw_quoted)} & {cse(r.b_diff, r.se_diff)} & {int(r.n_sw_quoted)} & {int(r.n):,}".replace(",", "{,}"))
rows.insert(3, "\\midrule")
r1, r2 = qd.loc[("2026Q1 vs 2025Q4", "with 2025Q4 mark bins")], qd.loc[("2026Q1 vs 2025Q4", "2025Q4 mark >= 97")]
rows.append("\\midrule")
rows.append(f"2025Q4 to 2026Q1, mark-bin controls & {cse(r1.b_sw_unquoted, r1.se_sw_unquoted)} & {cse(r1.b_sw_quoted, r1.se_sw_quoted)} & {cse(r1.b_diff, r1.se_diff)} & {int(r1.n_sw_quoted)} & {int(r1.n):,}".replace(",", "{,}"))
rows.append(f"2025Q4 to 2026Q1, marked $\\geq 97$ at 2025Q4 & {cse(r2.b_sw_unquoted, r2.se_sw_unquoted)} & {cse(r2.b_sw_quoted, r2.se_sw_quoted)} & {cse(r2.b_diff, r2.se_diff)} & {int(r2.n_sw_quoted)} & {int(r2.n):,}".replace(",", "{,}"))
table("tab_quoted", "Software markdowns on loans with and without a market price", "tab:quoted", "lrrrrrrrr",
      "Window & \\multicolumn{2}{c}{Unquoted} & \\multicolumn{2}{c}{Quoted} & \\multicolumn{2}{c}{Difference} & Quoted sw. & Units",
      rows,
      "Notes: Regression of the change in a BDC--borrower first-lien unit's mark on a software dummy, a quoted dummy (the borrower has a bank-loan fund price at the end of 2025) "
      "and their product, with BDC fixed effects; standard errors clustered by borrower. Unquoted: the software coefficient. Quoted: software plus the product term. "
      "Mark-bin controls add dummies for the 2025Q4 mark ($<$90, 90--95, 95--97, 97--99, $\\geq$99). Quoted sw.: number of quoted software units.")

# Table 5: what else changed
r = q1
body = [f"Loan marks, all software (cents per \\$ of par) & {cse(r.b_sw, r.se_sw)} & {int(r.n):,} units".replace(",", "{,}"),
        f"Spread on new first-lien tranches (bp) & {cse(sp.loc['new tranche', 'did'], sp.loc['new tranche', 'se'], 1)} & {int(sp.loc['new tranche', 'n']):,} tranches".replace(",", "{,}"),
        f"Spread, new tranches issued near par (bp) & {cse(sp.loc['new tranche, cost/par 0.95-1.0', 'did'], sp.loc['new tranche, cost/par 0.95-1.0', 'se'], 1)} & {int(sp.loc['new tranche, cost/par 0.95-1.0', 'n']):,} tranches".replace(",", "{,}"),
        f"Spread on loans to borrowers new to the BDC (bp) & {cse(sp.loc['new borrower at BDC', 'did'], sp.loc['new borrower at BDC', 'se'], 1)} & {int(sp.loc['new borrower at BDC', 'n']):,} tranches".replace(",", "{,}"),
        f"Software share of new borrowers (pp) & {cse(100 * float(re.search(r'within BDC: (-?[\d.]+)', k2l).group(1)), 100 * float(re.search(r'within BDC: -?[\d.]+ \(se ([\d.]+)', k2l).group(1)), 1)} & {M['nQty']} new borrowers"]
table("tab_nulls", "Marks, prices and lending to software after the shock", "tab:nulls", "lrrr",
      "Outcome & \\multicolumn{2}{c}{Software, after vs before} & Sample", body,
      "Notes: Row 1 is the 2025Q4-to-2026Q1 coefficient from Table~\\ref{tab:did}. Rows 2--4: spread (basis points over the base rate) of first-lien tranches that appear in a BDC's schedule "
      "for the first time, regressed on software, software $\\times$ post-2026Q1, and BDC $\\times$ quarter fixed effects; standard errors clustered by borrower. "
      f"Row 5: linear probability that a borrower new to a BDC is software, on a post-2026Q1 dummy and BDC fixed effects, in the {M['nQtyBDC']} BDCs whose filings print industry headers every quarter; standard errors clustered by BDC.")

# Table 6: Merton sensitivity
rows = []
for _, r in ms.iterrows():
    rows.append(f"{r.L:.2f} & {r.sigma_A:.2f} & {r.implied_credit_spread_bp:.0f} & ${r.IGV_2026Q1:+.1f}$ & ${r.targeted_basket_2026Q1:+.1f}$ & ${r.minus30pct:+.1f}$")
table("tab_merton", "Merton markdowns under different calibrations", "tab:merton", "rrrrrr",
      "$L$ & $\\sigma_A$ & Spread (bp) & IGV shock & Targeted basket & $-30\\%$ equity", rows,
      "Notes: Model change in the value of five-year zero-coupon debt, in cents per dollar of par from a starting mark of 98, when asset value falls by 0.9 times the equity return shown. "
      "$L$ is the default-free present value of debt over asset value; $\\sigma_A$ is asset volatility; spread is the credit spread the calibration implies before the shock. "
      "IGV shock: the software ETF's 2026Q1 return. Targeted basket: the mean 2026Q1 return of the listed peer baskets for AI-targeted categories.")

# Table 7: BDC price vs NAV
rows = []
for q, r in b.iterrows():
    rows.append(f"{q} & {int(r.n)} & ${100 * r.mean_price_tr:+.1f}$ & ${100 * r.mean_nav_tr:+.1f}$ & {cse(r.b_navtr_sw, r.se_navtr_sw, 3)} & {cse(r.b_gap_sw, r.se_gap_sw, 3)}")
table("tab_price_nav", "Listed BDC share prices and NAVs", "tab:pricenav", "lrrrrrrr",
      "Quarter & BDCs & Price TR (\\%) & NAV TR (\\%) & \\multicolumn{2}{c}{NAV TR on sw. share} & \\multicolumn{2}{c}{Price $-$ NAV on sw. share}", rows,
      "Notes: Mean quarterly total returns across listed BDCs (price with dividends; NAV per share change plus dividends). "
      "The last four columns are cross-BDC regressions of the NAV total return, and of the price-minus-NAV return, on the BDC's software share of fair value at the end of 2025, with HC1 standard errors.")

# Table A1: fund list
fl = fl.sort_values("net_assets_bn", ascending=False)
rows = [f"{r.fund} & {r.series_name.replace('&', '\\&').replace('(R)', '')} & {r.net_assets_bn:.2f}" for r in fl.itertuples()]
table("tab_funds", "Bank-loan funds used for market prices", "tab:funds", "llr", "Ticker & Fund & Net assets (\\$bn)", rows,
      "Notes: Funds whose Form N-PORT-P reports are public at calendar quarter ends (their fiscal quarters end in March, June, September and December), "
      "with filings for all seven quarter ends from 2025Q1 to 2026Q3. Net assets: largest value in the sample.")

# Table A2: largest matched software borrowers
top = pd.read_csv(OUT / "traded_top_software.csv").head(15)
rows = [f"{r.bkey.title()} & {int(r.n_bdc)} & {r.par_m:.0f} & {r.p_traded_s:.1f} & {r.mark_s:.1f} & ${r.d_traded:+.1f}$ & ${r.d_bdc:+.1f}$" for r in top.itertuples()]
table("tab_topsw", "Largest software borrowers with a fund price, 2025Q4 to 2026Q1", "tab:topsw", "lrrrrrr",
      "Borrower (name key) & BDCs & BDC par (\\$m) & Fund price & BDC mark & $\\Delta$ fund & $\\Delta$ BDC", rows,
      "Notes: Prices and marks at the end of 2025 and their changes to the end of March 2026, in cents per dollar of par. Borrowers are ordered by BDC par.")
# ---------------- long-panel tables
rows = []
for w, r in ag.iterrows():
    rows.append(f"{w.replace('-', '--')} & ${r.fund_quoted:+.2f}$ & ${r.mark_quoted:+.2f}$ & ${r.mark_unquoted:+.2f}$ & {int(r.n_quoted)} & {int(r.n_unquoted):,}".replace(",", "{,}"))
rows.append("\\midrule")
r = mw.loc["all 16 quarters"]
rows.append(f"Slope on the fund price change & & {r.slope_quoted:.2f} & {r.slope_unquoted:.2f} & & ")
rows.append(f"Unquoted / quoted slope [95\\% interval] & \\multicolumn{{3}}{{r}}{{{r.ratio:.2f} [{f(r.ratio_lo)}, {r.ratio_hi:.2f}]}} & & ")
rows.append(f"Same, adding last quarter's fund change & \\multicolumn{{3}}{{r}}{{{r.ratio_two_q:.2f} [{f(r.ratio_two_q_lo)}, {r.ratio_two_q_hi:.2f}]}} & & ")
table("tab_marketwide", "Market-wide moves: fund prices and BDC marks on non-software loans, 2022--2026", "tab:marketwide", "lrrrrr",
      "Quarter & Fund price & \\multicolumn{2}{c}{BDC mark} & \\multicolumn{2}{c}{Units}\\\\\\cmidrule(lr){3-4}\\cmidrule(lr){5-6} & quoted loans & quoted & unquoted & quoted & unquoted", rows,
      "Notes: First-lien loans to non-software borrowers held by the same BDC at both quarter ends. Fund price: par-weighted change in the bank-loan funds' price of the same loans "
      "(same fund, same loan), for borrowers that have one at the start of the quarter (quoted). BDC mark: par-weighted change in the BDC's mark, cents per dollar of par. "
      "Slopes: regression of the quarterly BDC mark change on the quarterly fund price change across the 16 quarters; the interval for the ratio comes from 2,000 draws of quarters with replacement. "
      "The last row adds the previous quarter's fund price change and reports the ratio of the summed coefficients.")

qd1 = qd.loc[("2026Q1 vs 2025Q4", "all")]
rows = [f"Baseline, borrower-cluster bootstrap & ${-qd1.b_sw_unquoted:.2f}$ & ${-qd1.b_sw_quoted:.2f}$ & {inf.ratio.iloc[0]:.2f} & [{inf.lo.iloc[0]:.2f}, {inf.hi.iloc[0]:.2f}] & {int(qd1.n):,}".replace(",", "{,}"),
        f"\\quad BDC-cluster bootstrap & & & & [{inf.lo.iloc[1]:.2f}, {inf.hi.iloc[1]:.2f}] & ",
        f"\\quad Wild cluster bootstrap by BDC & & & & [{inf.lo.iloc[2]:.2f}, {inf.hi.iloc[2]:.2f}] & ",
        f"2026Q1--Q3 pooled & ${-inf.b_unquoted.iloc[3]:.2f}$ & ${-inf.b_quoted.iloc[3]:.2f}$ & {inf.ratio.iloc[3]:.2f} & [{inf.lo.iloc[3]:.2f}, {inf.hi.iloc[3]:.2f}] & ",
        "\\midrule"]
for lab, k in [("Controls for the 2025Q4 mark", "with 2025Q4 mark bins"), ("Loans marked $\\geq 97$ at 2025Q4", "2025Q4 mark >= 97")]:
    r = qd.loc[("2026Q1 vs 2025Q4", k)]
    rows.append(f"{lab} & ${-r.b_sw_unquoted:.2f}$ & ${-r.b_sw_quoted:.2f}$ & {r.ratio_unquoted_to_quoted:.2f} & & {int(r.n):,}".replace(",", "{,}"))
for i, lab in enumerate(["Unquoted loans reweighted to match quoted loans", "Unquoted: large loans held by 2+ BDCs", "Unquoted: spread at or below quoted 75th pct."]):
    r = rw.iloc[i]
    rows.append(f"{lab} & ${-r.b_unquoted:.2f}$ & ${-r.b_quoted:.2f}$ & {r.ratio:.2f} & [{r.lo:.2f}, {r.hi:.2f}] & {int(r.n):,}".replace(",", "{,}"))
rows.append("\\midrule")
for lab, k in [("Par-weighted", "par-weighted"), ("Loans marked $\\geq 98$ at 2025Q4", "starting mark >= 98"), ("Loans marked $< 97$ at 2025Q4", "starting mark < 97"),
               ("Quoted = any fund price, 2024--2026", "quoted = fund price at any report date 2024-12 to 2026-09"), ("Without BCRED", "without BCRED")]:
    r = rb.loc[k]
    rows.append(f"{lab} & ${-r.b_unquoted:.2f}$ & ${-r.b_quoted:.2f}$ & {r.ratio:.2f} & [{f(r.lo)}, {r.hi:.2f}] & {int(r.n):,}".replace(",", "{,}"))
for lab, k in [("Reweighted, weights capped at 10$\\times$ mean", "all covariates, weights capped at 10x mean"), ("Reweighted on all but spread", "all covariates except spread")]:
    r = rwr.loc[k]
    rows.append(f"{lab} & ${-r.b_unquoted:.2f}$ & ${-r.b_quoted:.2f}$ & {r.ratio:.2f} & [{f(r.lo)}, {r.hi:.2f}] & ")
table("tab_ratio", "The software markdown on unquoted loans as a share of that on quoted loans, 2026Q1", "tab:ratio", "lrrrrr",
      "Specification & Unquoted & Quoted & Ratio & 95\\% interval & Units", rows,
      "Notes: Unquoted and Quoted: software minus non-software change in marks from 2025Q4 to 2026Q1 (cents per dollar of par, sign flipped so a markdown is positive) among loans without and with a "
      "bank-loan fund price at 2025Q4, same BDC (BDC fixed effects). Ratio: unquoted over quoted. Intervals: percentile bootstrap, resampling borrowers (2,000 draws in row 1, 1,000 below), BDCs (4,999), "
      "or residuals with Webb weights by BDC (1,999). Pooled: changes to 2026Q1, Q2 and Q3 stacked with BDC-by-quarter effects. "
      "Reweighting: entropy-balancing weights make unquoted loans match quoted loans, separately for software and non-software, on log par, spread, starting mark (and its square), "
      "PIK, quarters held and number of BDC holders; weights are re-estimated in each bootstrap draw. "
      "Last seven rows (code/robustness.py; 1,000 borrower draws): regression weighted by par; loans by their 2025Q4 mark; quoted defined as a price in any of the 41 funds "
      "at any report date from December 2024 to September 2026; BCRED left out; entropy-balancing weights capped at ten times their mean; balancing on every covariate except spread.")

rows = []
nm = {"log_par": "Par held by the BDC (\\$m)", "spread_bp": "Spread (bp)", "mark_0": "Mark at 2025Q4 (cents)", "pik0": "Pays PIK (\\%)",
      "age_q": "Quarters held (from 2022Q3)", "n_holders": "BDCs holding the borrower"}
for c in ["log_par", "spread_bp", "mark_0", "pik0", "age_q", "n_holders"]:
    vals = []
    for sec in ["software", "non_software"]:
        r = bal.loc[(sec, c)]
        tr = (lambda v: np.exp(v) / 1e6) if c == "log_par" else ((lambda v: 100 * v) if c == "pik0" else (lambda v: v))
        vals += [tr(r.quoted), tr(r.unquoted), tr(r.unquoted_reweighted)]
    rows.append(nm[c] + " & " + " & ".join(f"{v:.1f}" for v in vals))
table("tab_balance", "Quoted and unquoted loans before and after reweighting (2025Q4)", "tab:balance", "lrrrrrr",
      " & \\multicolumn{3}{c}{Software} & \\multicolumn{3}{c}{Not software}\\\\\\cmidrule(lr){2-4}\\cmidrule(lr){5-7} & Quoted & Unquoted & Reweighted & Quoted & Unquoted & Reweighted", rows,
      "Notes: Means over BDC--borrower first-lien units held at 2025Q4 and 2026Q1. Par is the geometric mean. Reweighted: unquoted loans with entropy-balancing weights (Table~\\ref{tab:ratio}).")

rows = []
labs = {"non_traded": "Non-traded BDC (6 BDCs)", "non_traded, without ASIF": "\\quad without ASIF", "non_traded, BCRED only": "\\quad BCRED only (main sample)",
        "internal": "Internally managed (3 BDCs)", "sw_share": "Software share of book (1 s.d.)", "leverage": "Liabilities / net assets (1 s.d.)"}
for c in ["non_traded", "non_traded, without ASIF", "non_traded, BCRED only", "internal", "sw_share", "leverage"]:
    r = het.loc[(c, "unquoted")]
    rq = het.loc[(c, "quoted")] if (c, "quoted") in het.index else None
    qtxt = cse(rq.b_interaction, rq.se_interaction) if rq is not None else " & "
    rows.append(f"{labs[c]} & {cse(r.b_sw, r.se_sw)} & {cse(r.b_interaction, r.se_interaction)} & {qtxt} & {int(r.n):,}".replace(",", "{,}"))
table("tab_het", "Which BDCs moved unquoted software marks less", "tab:het", "lrrrrrrr",
      "BDC characteristic & \\multicolumn{2}{c}{Software} & \\multicolumn{2}{c}{Software $\\times$ char.} & \\multicolumn{2}{c}{Quoted: sw. $\\times$ char.} & Units", rows,
      "Notes: Change in marks from 2025Q4 to 2026Q1 on unquoted first-lien loans, regressed on a software dummy and software times the BDC characteristic, with BDC fixed effects; "
      "standard errors clustered by borrower. A positive interaction means a smaller software markdown. The non-traded rows add five non-traded BDCs (HLEND, OCIC, ADS, ASIF, GCRED) to the 27; "
      "continuous characteristics are standardized across the 27 BDCs. The quoted column runs the same regression on quoted loans (blank where too few quoted software loans).")

rows = []
for (q, b_), r in oc.iterrows():
    rows.append(f"{'Quoted' if q else 'Unquoted'}, {b_} & {int(r.units)} & {100 * r.exit_by_q3:.0f} & {100 * r.pik_switch:.0f} & {100 * r.below80_q3:.0f} & ${r.further_change_q1_q3:+.1f}$")
table("tab_outcomes", "What followed a 2026Q1 markdown, software loans", "tab:outcomes", "lrrrrr",
      "Change 2025Q4 to 2026Q1 & Units & Left book by Q3 (\\%) & Turned PIK (\\%) & Mark $<80$ at Q3 (\\%) & Change Q1 to Q3", rows,
      "Notes: BDC--borrower first-lien software units held at 2025Q4 and 2026Q1. Left book: the BDC no longer holds the borrower's first-lien loan at 2026Q3. "
      "Turned PIK: no PIK rate tagged at 2025Q4, one tagged at 2026Q2 or Q3. Change Q1 to Q3: mean change in mark for units still held, cents.")

rows = []
for q, r in lc.iterrows():
    rows.append(f"{q} & {int(r.bdcs)} & {int(r.positions):,} & {r.fv_bn:.0f} & {int(r.fl_units):,} & {int(r.fund_funds)} & {int(r.fund_borrowers):,}".replace(",", "{,}"))
table("tab_coverage", "The long panel by quarter", "tab:coverage", "lrrrrrr",
      "Quarter & BDCs & Positions & Fair value (\\$bn) & First-lien units & Funds & Fund borrowers", rows,
      "Notes: BDCs with an inline-XBRL schedule of investments for the quarter (large BDCs from 2022Q3, smaller ones from 2023Q1). "
      "Funds: calendar-quarter bank-loan funds with an N-PORT report at the quarter end; fund borrowers: distinct borrower name keys in their loan holdings.")

rows = []
slab = {"all quarters, all industries": "All quarters", "before 2026 (no AI shock)": "Before 2026",
        "non-software industries, all quarters": "Non-software, all quarters", "non-software, before 2026": "Non-software, before 2026"}
for sm in slab:
    for g in ["quoted", "unquoted"]:
        r = ip[(ip["sample"] == sm) & (ip.group == g) & (ip.cluster == "bkey")].iloc[0]
        rows.append(f"{slab[sm]}, {g} & " + " & ".join(f"{r[f'b{l}']:.2f} ({r[f'se{l}']:.2f})" for l in range(4)) + f" & {r.cum3:.2f} ({r.cumse3:.2f}) & {int(r.n):,}".replace(",", "{,}"))
table("tab_industry", "Marks on industry moves in quoted loan prices, with lags", "tab:industry", "lrrrrrr",
      "Sample & Same qtr & $-1$ & $-2$ & $-3$ & Sum & Unit-qtrs", rows,
      "Notes: Quarterly change in a BDC--borrower first-lien mark regressed on the mean fund price change of quoted BDC borrowers in its industry (11 groups) in the same and the three previous quarters, "
      "with BDC $\\times$ quarter fixed effects; for quoted loans the index leaves out the borrower itself. Standard errors clustered by borrower. Industry cells need at least five quoted borrowers.")

print(f"wrote {len(M)} macros to paper/numbers.tex and", sorted(p.name for p in PAP.glob("tab_*.tex")))
