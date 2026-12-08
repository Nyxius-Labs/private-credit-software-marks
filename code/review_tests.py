"""Analyses added after the outside review of 2026-12-07 (offline; same inputs as long_panel.py).

Run from the repo root: python3 code/review_tests.py > output/review_tests.log
Outputs (output/):
  rv_spread_cutoffs.csv    (f2) ratio by spread cut-off
  rv_spread_pik.csv        (f) 2026Q1 software markdown by 2025Q4 spread quintile and by PIK status, quoted and unquoted
  rv_updown.csv            (g) market-wide slopes separately for fund-price rises and falls (16 quarters)
  rv_randomization.csv     (h) randomization inference within BDC for equal quoted and unquoted software effects
  rv_ratio_subsets.csv     (h) ratio for BCRED only, the ten BDCs that hold quoted software loans, and unit / par / FV
                               weights with Kish effective sample sizes
  rv_mechanism_series.csv  (e) quarterly new-issue spreads on new first-lien tranches (BDC fixed effects)
  rv_mechanism.csv         (e) do unquoted marks track private new-issue spread changes times duration?
  rv_merton_loans.csv      (i) Merton model rebuilt loan by loan (leverage calibrated to each loan's own spread)
  rv_merton_summary.csv    (i) summary of (i)
  rv_results.md            every number above, in one place

Definitions are those of long_panel.py: first-lien BDC x borrower units, mark = 100 x FV / par, quoted = borrower key in
one of the 14 calendar-quarter bank-loan funds at 2025Q4, software effect = software minus non-software change in the
same BDC (equation eq:did), ratio = unquoted / quoted software effect.
"""
import pathlib, sys, warnings
import numpy as np
import pandas as pd
from scipy.optimize import brentq

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from analysis import BASE, merton_debt  # noqa: E402
import long_panel as lp  # noqa: E402
from robustness import q1_frame  # noqa: E402

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
Q1 = "2026-03-31"
RNG = np.random.default_rng(20261208)
LOG = []


def log(s=""):
    print(s)
    LOG.append(str(s))


def add_covariates(fl, j):
    """2025Q4 spread (par-weighted over the unit's positions with a tagged spread of 0.5-20%), PIK flag, remaining
    maturity in years (latest date after the period end in the row text), as in long_panel.py section 5."""
    pos = pd.read_csv(ROOT / "data/positions.csv.gz", usecols=["ticker", "period", "bkey", "lien", "par", "spread", "usd_par", "textblob"],
                      low_memory=False)
    pos = pos[(pos.period == BASE) & (pos.lien == "first_lien") & pos.usd_par]
    pos["sp_w"] = pos.spread.where(pos.spread.between(0.005, 0.2)) * pos.par
    pos["sp_par"] = pos.par.where(pos.spread.between(0.005, 0.2))
    pos["mat"] = [lp.maturity_ym(t, BASE) for t, in zip(pos.textblob)]
    pos["mat_w"] = (pos.mat - (2025 * 12 + 12)) / 12 * pos.par
    pos["mat_par"] = pos.par.where(pos.mat.notna())
    ps = pos.groupby(["ticker", "bkey"]).agg(sp_w=("sp_w", "sum"), sp_par=("sp_par", "sum"), mat_w=("mat_w", "sum"), mat_par=("mat_par", "sum"))
    ps["spread_bp"] = 1e4 * ps.sp_w / ps.sp_par
    ps["mat_years"] = ps.mat_w / ps.mat_par
    pik0 = fl[fl.period == BASE].set_index(["ticker", "bkey"]).pik.rename("pik0")
    j = j.join(ps[["spread_bp", "mat_years"]], on=["ticker", "bkey"]).join(pik0, on=["ticker", "bkey"])
    j["pik0"] = j.pik0.fillna(False).astype(bool)
    return j


def effects(x, w=None):
    """Unquoted and quoted software effects with borrower-clustered SEs (BDC FE)."""
    x = x.assign(uq_sw=(1 - x.q) * x.sw)
    r = lp.fe_ols(x, "dmark", ["uq_sw", "sw_q", "q"], "ticker", "bkey", w)
    return r["b"]["uq_sw"], r["se"]["uq_sw"], r["b"]["sw_q"], r["se"]["sw_q"], r["n"]


# ----------------------------------------------------------------------------- (f) spread quintiles and PIK
def spread_pik(j):
    log("\n## (f) 2026Q1 markdown by 2025Q4 spread quintile and by PIK status\n")
    log("Quintiles of the unit's 2025Q4 spread over all first-lien units with a tagged spread (quoted and unquoted, software and not). "
        "Within each cell: the software effect (software minus non-software change in the same BDC) for unquoted and quoted loans, "
        "and the raw mean change of software units. SE clustered by borrower.")
    x = j[j.spread_bp.notna()].copy()
    x["sq"] = pd.qcut(x.spread_bp, 5, labels=False) + 1
    edges = x.groupby("sq").spread_bp.agg(["min", "max"])
    rows = []
    for k in range(1, 6):
        s = x[x.sq == k]
        bu, su, bq, sq_, n = effects(s)
        sw = s[s.sw == 1]
        rows.append(dict(split="spread quintile", cell=f"Q{k}", lo_bp=edges.loc[k, "min"], hi_bp=edges.loc[k, "max"], n=n,
                         n_sw_unquoted=int(((s.sw == 1) & (s.q == 0)).sum()), n_sw_quoted=int(((s.sw == 1) & (s.q == 1)).sum()),
                         b_unquoted=bu, se_unquoted=su, b_quoted=bq if (s.sw_q.sum() >= 5) else np.nan,
                         se_quoted=sq_ if (s.sw_q.sum() >= 5) else np.nan,
                         mean_dmark_sw_unquoted=sw[sw.q == 0].dmark.mean(), mean_dmark_sw_quoted=sw[sw.q == 1].dmark.mean() if sw.q.sum() else np.nan,
                         mean_dmark_nonsw_unquoted=s[(s.sw == 0) & (s.q == 0)].dmark.mean()))
    for lab, s in [("PIK at 2025Q4", j[j.pik0]), ("no PIK at 2025Q4", j[~j.pik0])]:
        bu, su, bq, sq_, n = effects(s)
        rows.append(dict(split="PIK", cell=lab, n=n, n_sw_unquoted=int(((s.sw == 1) & (s.q == 0)).sum()),
                         n_sw_quoted=int(((s.sw == 1) & (s.q == 1)).sum()), b_unquoted=bu, se_unquoted=su,
                         b_quoted=bq if s.sw_q.sum() >= 5 else np.nan, se_quoted=sq_ if s.sw_q.sum() >= 5 else np.nan,
                         mean_dmark_sw_unquoted=s[(s.sw == 1) & (s.q == 0)].dmark.mean(),
                         mean_dmark_sw_quoted=s[(s.sw == 1) & (s.q == 1)].dmark.mean() if s.sw_q.sum() else np.nan,
                         mean_dmark_nonsw_unquoted=s[(s.sw == 0) & (s.q == 0)].dmark.mean()))
    # unquoted software only: quintiles of spread within unquoted software loans, raw change and change net of the BDC's
    # unquoted non-software mean
    u = x[(x.q == 0)].copy()
    u["bdc_non"] = u.ticker.map(u[u.sw == 0].groupby("ticker").dmark.mean())
    us = u[u.sw == 1].copy()
    us["sqs"] = pd.qcut(us.spread_bp, 5, labels=False) + 1
    for k in range(1, 6):
        s = us[us.sqs == k]
        rows.append(dict(split="spread quintile within unquoted software", cell=f"Q{k}", lo_bp=s.spread_bp.min(), hi_bp=s.spread_bp.max(),
                         n=len(s), n_sw_unquoted=len(s), mean_dmark_sw_unquoted=s.dmark.mean(),
                         b_unquoted=(s.dmark - s.bdc_non).mean(), se_unquoted=(s.dmark - s.bdc_non).std() / np.sqrt(len(s)),
                         share_pik=s.pik0.mean(), mean_mark0=s.mark_0.mean()))
    # PIK within unquoted software
    rv = pd.DataFrame(rows)
    rv.round(6).to_csv(OUT / "rv_spread_pik.csv", index=False)
    log(rv.round(2).to_string(index=False))
    # slope of the unquoted software markdown on spread, within BDC
    us["spread_pct"] = us.spread_bp / 100
    r = lp.fe_ols(us.assign(net=us.dmark - us.bdc_non), "net", ["spread_pct"], "ticker", "bkey")
    log(f"\nUnquoted software loans: change net of the BDC's unquoted non-software mean on spread (per 100 bp), BDC FE: "
        f"{r['b']['spread_pct']:+.3f} cents (SE {r['se']['spread_pct']:.3f}), n = {r['n']}")
    return rv, r


def spread_cutoffs(j, reps=1000):
    """Ratio among loans with spreads at or below a cut-off (added after the skeptic review: 450 bp is a mass point, so the
    bottom-quintile result depends on whether loans at exactly 450 bp are included). Borrower bootstrap."""
    log("\n## (f2) Ratio among loans with spreads at or below a cut-off (2025Q4 spread), borrower bootstrap\n")
    x = j[j.spread_bp.notna()].copy()
    log(f"First-lien units at exactly 450 bp: {int((x.spread_bp.round(1) == 450).sum())}, of which unquoted software "
        f"{int(((x.spread_bp.round(1) == 450) & (x.sw == 1) & (x.q == 0)).sum())}.")
    rows = []
    for cut in [350, 375, 400, 425, 449, 450, 475, 500]:
        for lab, s in [("all BDCs", x[x.spread_bp <= cut + 1e-6]), ("without HTGC", x[(x.spread_bp <= cut + 1e-6) & (x.ticker != "HTGC")])]:
            if s.sw_q.sum() < 5:
                continue
            bu, bq = lp.ratio_spec(s)
            bs = lp.boot_clusters(s, "bkey", reps, lambda t: (lambda a: a[0] / a[1] if a[1] != 0 else np.nan)(lp.ratio_spec(t)))
            rows.append(dict(cutoff_bp=cut, sample=lab, n_sw_unquoted=int(((s.sw == 1) & (s.q == 0)).sum()), n_sw_quoted=int(s.sw_q.sum()),
                             unquoted=-bu, quoted=-bq, ratio=bu / bq, lo=np.nanpercentile(bs, 2.5), hi=np.nanpercentile(bs, 97.5)))
    rv = pd.DataFrame(rows)
    rv.round(6).to_csv(OUT / "rv_spread_cutoffs.csv", index=False)
    log(rv.round(3).to_string(index=False))
    return rv


# ----------------------------------------------------------------------------- (g) up and down moves
def updown():
    log("\n## (g) Market-wide slopes for rises and falls in fund prices (16 quarters, non-software)\n")
    ag = pd.read_csv(OUT / "long_aggregate.csv")

    def fit(a):
        X = np.column_stack([np.ones(len(a)), a.fund_quoted.clip(lower=0), a.fund_quoted.clip(upper=0)])
        bu = np.linalg.lstsq(X, a.mark_unquoted.values, rcond=None)[0]
        bq = np.linalg.lstsq(X, a.mark_quoted.values, rcond=None)[0]
        return [bu[1], bu[2], bq[1], bq[2]]
    est = fit(ag)
    bs = []
    for _ in range(2000):
        a = ag.iloc[RNG.integers(0, len(ag), len(ag))]
        if (a.fund_quoted > 0).sum() >= 2 and (a.fund_quoted < 0).sum() >= 2:
            bs.append(fit(a))
    bs = np.array(bs)
    names = ["unquoted, rises", "unquoted, falls", "quoted, rises", "quoted, falls"]
    rows = [dict(series=n, slope=e, lo=np.percentile(bs[:, i], 2.5), hi=np.percentile(bs[:, i], 97.5),
                 quarters=int((ag.fund_quoted > 0).sum()) if "rises" in n else int((ag.fund_quoted < 0).sum()))
            for i, (n, e) in enumerate(zip(names, est))]
    diff = bs[:, 1] - bs[:, 0]
    rows.append(dict(series="unquoted, falls minus rises", slope=est[1] - est[0], lo=np.percentile(diff, 2.5), hi=np.percentile(diff, 97.5),
                     quarters=len(ag)))
    rv = pd.DataFrame(rows)
    rv.round(6).to_csv(OUT / "rv_updown.csv", index=False)
    log(rv.round(3).to_string(index=False))
    log(f"Quarter bootstrap: {len(bs)} of 2,000 draws with at least two rises and two falls.")
    return rv


# ----------------------------------------------------------------------------- (h) inference and weights
def kish(w):
    w = np.asarray(w, float)
    return w.sum() ** 2 / (w ** 2).sum()


def randomization(j, reps=10000):
    log("\n## (h) Randomization inference within BDC\n")
    log("Sharp null: a loan's 2026Q1 mark change does not depend on whether its borrower had a fund price. Quoted labels are "
        "permuted within each BDC x sector (software / not) stratum, which keeps the number of quoted software and quoted "
        "non-software units in every BDC. Statistics: (1) the difference between the quoted and unquoted software effects "
        "(coefficient on software x quoted, BDC FE); (2) the quoted-minus-unquoted mean change among software units of the "
        "same BDC (BDC FE, software units only).")
    x = j.reset_index(drop=True).copy()
    strata = (x.ticker + "|" + x.sw.astype(str)).values
    codes, _ = pd.factorize(strata)
    idx_by = [np.flatnonzero(codes == k) for k in range(codes.max() + 1)]

    def stats(q):
        y = x.assign(q=q, sw_q=x.sw * q)
        b = lp.fast_b(y, "dmark", ["sw", "q", "sw_q"], "ticker")
        s = y[y.sw == 1]
        b2 = lp.fast_b(s, "dmark", ["q"], "ticker")
        return b[2], b2[0], b[0] / (b[0] + b[2])
    q0 = x.q.values.copy()
    obs = stats(q0)
    sims = []
    for _ in range(reps):
        q = q0.copy()
        for ix in idx_by:
            q[ix] = RNG.permutation(q0[ix])
        sims.append(stats(q))
    sims = np.array(sims)
    rows = []
    for i, lab in enumerate(["quoted minus unquoted software effect (DiD)", "quoted minus unquoted, software units only"]):
        p = (1 + (np.abs(sims[:, i]) >= abs(obs[i])).sum()) / (1 + reps)
        rows.append(dict(sample="all 27 BDCs", statistic=lab, observed=obs[i], p_two_sided=p,
                         null_2_5=np.percentile(sims[:, i], 2.5), null_97_5=np.percentile(sims[:, i], 97.5), reps=reps))
    # within BCRED only (48 of the 73 quoted software units)
    xb = x[x.ticker == "BCRED"].reset_index(drop=True)
    cb, _ = pd.factorize(xb.sw.astype(str))
    ib = [np.flatnonzero(cb == k) for k in range(cb.max() + 1)]

    def stats_b(q):
        y = xb.assign(q=q, sw_q=xb.sw * q)
        X = np.column_stack([np.ones(len(y)), y.sw, y.q, y.sw_q])
        b = np.linalg.lstsq(X, y.dmark.values, rcond=None)[0]
        return b[3], (y[(y.sw == 1) & (y.q == 1)].dmark.mean() - y[(y.sw == 1) & (y.q == 0)].dmark.mean())
    qb0 = xb.q.values.copy()
    ob = stats_b(qb0)
    sb = []
    for _ in range(reps):
        q = qb0.copy()
        for ix in ib:
            q[ix] = RNG.permutation(qb0[ix])
        sb.append(stats_b(q))
    sb = np.array(sb)
    for i, lab in enumerate(["quoted minus unquoted software effect (DiD)", "quoted minus unquoted, software units only"]):
        rows.append(dict(sample="BCRED only", statistic=lab, observed=ob[i], p_two_sided=(1 + (np.abs(sb[:, i]) >= abs(ob[i])).sum()) / (1 + reps),
                         null_2_5=np.percentile(sb[:, i], 2.5), null_97_5=np.percentile(sb[:, i], 97.5), reps=reps))
    # without BCRED
    xo = x[x.ticker != "BCRED"].reset_index(drop=True)
    co, _ = pd.factorize((xo.ticker + "|" + xo.sw.astype(str)).values)
    io = [np.flatnonzero(co == k) for k in range(co.max() + 1)]

    def stats_o(q):
        y = xo.assign(q=q, sw_q=xo.sw * q)
        b = lp.fast_b(y, "dmark", ["sw", "q", "sw_q"], "ticker")
        s = y[y.sw == 1]
        return b[2], lp.fast_b(s, "dmark", ["q"], "ticker")[0]
    qo0 = xo.q.values.copy()
    oo = stats_o(qo0)
    so = []
    for _ in range(reps):
        q = qo0.copy()
        for ix in io:
            q[ix] = RNG.permutation(qo0[ix])
        so.append(stats_o(q))
    so = np.array(so)
    for i, lab in enumerate(["quoted minus unquoted software effect (DiD)", "quoted minus unquoted, software units only"]):
        rows.append(dict(sample="without BCRED", statistic=lab, observed=oo[i], p_two_sided=(1 + (np.abs(so[:, i]) >= abs(oo[i])).sum()) / (1 + reps),
                         null_2_5=np.percentile(so[:, i], 2.5), null_97_5=np.percentile(so[:, i], 97.5), reps=reps))
    # Borrower-level permutation (added after the methods review): quote status is a property of the borrower, so permute
    # it across borrowers within sector (software / not), keeping the number of quoted borrowers in each sector, and give
    # each borrower's draw to all its units. This keeps a borrower's shock common across the BDCs that hold it.
    for smp, xx in [("all 27 BDCs, borrower-level permutation", x), ("without BCRED, borrower-level permutation", xo)]:
        bq = xx.groupby("bkey").agg(sw=("sw", "max"), q=("q", "max"))
        keys_by = [bq.index[bq.sw == v].values for v in (0, 1)]
        q_by = [bq.q[bq.sw == v].values for v in (0, 1)]
        pos = {k: i for i, k in enumerate(bq.index)}
        ui = np.array([pos[k] for k in xx.bkey])
        f = stats if smp.startswith("all") else stats_o
        o = f(xx.q.values.copy()) if smp.startswith("all") else oo
        draws = []
        for _ in range(reps):
            qb = np.zeros(len(bq), int)
            for kk, qq in zip(keys_by, q_by):
                qb[[pos[k] for k in kk]] = RNG.permutation(qq)
            draws.append(f(qb[ui]))
        draws = np.array(draws)
        for i, lab in enumerate(["quoted minus unquoted software effect (DiD)", "quoted minus unquoted, software units only"]):
            rows.append(dict(sample=smp, statistic=lab, observed=o[i], p_two_sided=(1 + (np.abs(draws[:, i]) >= abs(o[i])).sum()) / (1 + reps),
                             null_2_5=np.percentile(draws[:, i], 2.5), null_97_5=np.percentile(draws[:, i], 97.5), reps=reps))
    rv = pd.DataFrame(rows)
    rv.round(6).to_csv(OUT / "rv_randomization.csv", index=False)
    log(rv.round(4).to_string(index=False))
    return rv


def ratio_subsets(j):
    log("\n## (h) Ratio by sample and weighting\n")
    ten = sorted(j[j.sw_q == 1].ticker.unique())
    log(f"BDCs holding quoted software units at 2025Q4 and 2026Q1 ({len(ten)}): {', '.join(ten)}; units per BDC: "
        + ", ".join(f"{t} {int(j[(j.ticker == t)].sw_q.sum())}" for t in ten))
    j = j.assign(fv0=j.par * j.mark_0 / 100)
    rows = []

    def add(lab, x, w=None, reps=2000, bdc_boot=True):
        bu, bq = lp.ratio_spec(x, w)
        rb = lp.boot_clusters(x, "bkey", reps, lambda s: (lambda a: a[0] / a[1])(lp.ratio_spec(s, w)))
        row = dict(spec=lab, weights=w or "unit", n=len(x), n_bdc=x.ticker.nunique(), n_sw_quoted=int(x.sw_q.sum()),
                   quoted_sw_borrowers=x[x.sw_q == 1].bkey.nunique(), b_unquoted=-bu, b_quoted=-bq, ratio=bu / bq,
                   lo_borrower=np.percentile(rb, 2.5), hi_borrower=np.percentile(rb, 97.5))
        if bdc_boot and x.ticker.nunique() > 1:
            rt = lp.boot_clusters(x.assign(bdc=x.ticker), "bdc", 4999,
                                  lambda s: (lambda a: a[0] / a[1])(lp.ratio_spec(s.assign(ticker=s.bdc.astype(str)), w)))
            rt = rt[np.isfinite(rt)]
            row.update(lo_bdc=np.percentile(rt, 2.5), hi_bdc=np.percentile(rt, 97.5), bdc_draws=len(rt))
        if w is not None:
            ww = x[w]
            row.update(ess_sw_quoted=kish(ww[x.sw_q == 1]), ess_sw_unquoted=kish(ww[(x.sw == 1) & (x.q == 0)]))
        else:
            row.update(ess_sw_quoted=float((x.sw_q == 1).sum()), ess_sw_unquoted=float(((x.sw == 1) & (x.q == 0)).sum()))
        rows.append(row)
    add("all 27 BDCs", j)
    add("all 27 BDCs", j, "par")
    add("all 27 BDCs", j, "fv0")
    add("ten BDCs with quoted software loans", j[j.ticker.isin(ten)])
    add("ten BDCs with quoted software loans", j[j.ticker.isin(ten)], "par")
    add("BCRED only", j[j.ticker == "BCRED"], bdc_boot=False)
    add("BCRED only", j[j.ticker == "BCRED"], "par", bdc_boot=False)
    add("without BCRED", j[j.ticker != "BCRED"])
    rv = pd.DataFrame(rows)
    rv.round(6).to_csv(OUT / "rv_ratio_subsets.csv", index=False)
    log(rv.round(3).to_string(index=False))
    # concentration under par weights
    qs = j[j.sw_q == 1]
    top = qs.groupby("bkey").par.sum().sort_values(ascending=False)
    log(f"\nPar of quoted software units: top 5 borrowers hold {100 * top.head(5).sum() / top.sum():.0f}% "
        f"({', '.join(top.head(5).index)}); unquoted software: top 5 hold "
        f"{100 * j[(j.sw == 1) & (j.q == 0)].groupby('bkey').par.sum().sort_values(ascending=False).head(5).sum() / j[(j.sw == 1) & (j.q == 0)].par.sum():.0f}%.")
    return rv


# ----------------------------------------------------------------------------- (e) mechanism: private new-issue spreads
def new_issue_spreads():
    """New first-lien tranches (a borrower the BDC did not hold in its previous filing), spread 1-15%,
    cost/par 0.95-1.0 (issued near par), as in k1_new_loan_spreads.py. Quarter effects from spread on quarter dummies
    with BDC fixed effects, separately for software and non-software, so changes in which BDCs lend do not move them."""
    d = pd.read_csv(ROOT / "data/positions.csv.gz", usecols=["ticker", "period", "identifier", "bkey", "lien", "par", "cost", "spread", "usd_par"],
                    low_memory=False)
    d = d[~d.ticker.isin(["HLEND", "OCIC", "ADS", "ASIF", "GCRED"])]
    # Holdings for the newness test come from all positions (any lien, with or without a spread), so a previous filing
    # with poor lien or spread tagging does not make held borrowers look new.
    allpos = d[d.bkey.notna()]
    per = {t: sorted(g.period.unique()) for t, g in allpos.groupby("ticker")}
    prev = {(t, p): (ps[i - 1] if i else None) for t, ps in per.items() for i, p in enumerate(ps)}
    held = set(zip(allpos.ticker, allpos.period, allpos.bkey))
    keys = {k: set(g.bkey) for k, g in allpos.groupby(["ticker", "period"])}
    # BDC-quarters whose previous filing shares under half of the current borrower keys (a parse break, not lending)
    # are dropped from the new-issue sample.
    bad = set()
    for (t, p), ks in keys.items():
        pp = prev[(t, p)]
        if pp is None or len(ks & keys[(t, pp)]) < 0.5 * len(ks):
            bad.add((t, p))
    d = d[(d.lien == "first_lien") & d.usd_par & d.spread.between(0.01, 0.15) & (d.par > 0)].copy()
    c = pd.read_csv(ROOT / "data/borrower_class.csv", usecols=["bkey", "software", "industry"])
    d = d.merge(c, on="bkey", how="left")
    d["software"] = d.software.fillna(False).astype(bool)
    # A tranche is new if its borrower was not held (any position) by the same BDC in the BDC's previous filing.
    # (Newness by identifier, as first written, counted seasoned loans as new whenever a BDC renamed its identifiers,
    # which several did at 2025Q4; a BDC's first filing has no previous one and contributes no new tranches.
    # Both found in the 2026-12-07 methods reviews.)
    ok = [(t, p) not in bad for t, p in zip(d.ticker, d.period)]
    d["new_borr"] = [o and (t, prev[(t, p)], k) not in held for o, t, p, k in zip(ok, d.ticker, d.period, d.bkey)]
    log(f"New-issue sample: {len(bad)} BDC-quarters dropped (first filing, or previous filing shares < 50% of borrower keys).")
    d = d[d.new_borr & (d.cost / d.par).between(0.95, 1.0)].copy()
    d["sp"] = 1e4 * d.spread
    out = []
    for sw, g in [(False, d[~d.software]), (True, d[d.software]), (None, d)]:
        qs = sorted(g.period.unique())
        X = pd.get_dummies(g.period)[qs[1:]].astype(float)
        X["one"] = 1.0
        dm = pd.concat([g[["sp"]], X], axis=1)
        dm = dm - dm.groupby(g.ticker.values).transform("mean")
        b = np.linalg.lstsq(dm[qs[1:]].values, dm.sp.values, rcond=None)[0]
        lvl = np.concatenate([[0.0], b])
        lvl = lvl - lvl.mean() + g.sp.mean()
        for p, v in zip(qs, lvl):
            out.append(dict(group={False: "non_software", True: "software", None: "all"}[sw], period=p, spread_bp=v,
                            n_new=int((g.period == p).sum()), raw_mean_bp=g[g.period == p].sp.mean()))
    s = pd.DataFrame(out)
    s["d_spread_bp"] = s.groupby("group").spread_bp.diff()
    return s, d


def mechanism(j, fl, qkeys, tc):
    log("\n## (e) Mechanism: do unquoted marks follow private new-issue spreads times duration?\n")
    s, d = new_issue_spreads()
    s.round(4).to_csv(OUT / "rv_mechanism_series.csv", index=False)
    log("New-issue spreads on new first-lien tranches issued at 95-100 cents, quarter effects with BDC fixed effects (bp):")
    log(s.pivot(index="period", columns="group", values="spread_bp").round(0).join(
        s.pivot(index="period", columns="group", values="n_new").add_prefix("n_")).to_string())
    mat = j[j.q == 0].mat_years
    D = 3.0
    log(f"\nRemaining maturity of unquoted first-lien units at 2025Q4 (par-weighted over units with a date in the row text): "
        f"median {mat.median():.1f} years, mean {np.average(mat.dropna(), weights=j.loc[mat.dropna().index, 'par']):.1f}; "
        f"we use a spread duration of D = {D:.0f} years (floating-rate loans, prepayment shortens life), and also report the free slope.")
    ag = pd.read_csv(OUT / "long_aggregate.csv")
    ns = s[s.group == "non_software"].set_index("period")
    ag["d_spread"] = ns.d_spread_bp.reindex(ag.t).values
    ag["pred"] = -D * ag.d_spread / 100          # cents per dollar of par
    a = ag.dropna(subset=["pred"]).reset_index(drop=True)
    rows = []

    def ts(a, y, xs):
        X = np.column_stack([np.ones(len(a))] + [a[c].values for c in xs])
        return np.linalg.lstsq(X, a[y].values, rcond=None)[0][1:]
    for y in ["mark_unquoted", "mark_quoted"]:
        for xs in [["pred"], ["fund_quoted"], ["pred", "fund_quoted"]]:
            est = ts(a, y, xs)
            bs = np.array([ts(a.iloc[RNG.integers(0, len(a), len(a))], y, xs) for _ in range(2000)])
            for k, c in enumerate(xs):
                rows.append(dict(test="time series, non-software, quarters " + f"{a.window.iloc[0]} to {a.window.iloc[-1]}",
                                 y=y, regressors="+".join(xs), coef_on=c, coef=est[k], lo=np.nanpercentile(bs[:, k], 2.5),
                                 hi=np.nanpercentile(bs[:, k], 97.5), n=len(a),
                                 r2=np.corrcoef(a[y], np.column_stack([np.ones(len(a))] + [a[c2] for c2 in xs]) @ np.concatenate([[0], est]))[0, 1] ** 2
                                 if len(xs) else np.nan))
    log("\nQuarterly change in non-software marks (par-weighted, same BDCs) on the private-spread prediction -D x d(spread) "
        "and on the fund price change; 95% intervals from 2,000 draws of quarters:")
    rv = pd.DataFrame(rows)
    log(rv.drop(columns="test").round(3).to_string(index=False))
    log("\nQuarter by quarter (cents): fund price change of quoted loans, private-spread prediction, unquoted and quoted mark changes")
    log(a[["window", "fund_quoted", "d_spread", "pred", "mark_unquoted", "mark_quoted"]].round(2).to_string(index=False))
    # industry x quarter panel: unquoted marks on the industry's new-issue spread change, BDC x quarter FE
    w = lp.consecutive_units(fl, qkeys, tc)
    ind = d.groupby(["industry", "period"]).sp.agg(["mean", "size"]).reset_index()
    ind = ind[ind["size"] >= 15]
    allq = sorted(d.period.unique())
    ind = ind.set_index(["industry", "period"])["mean"].unstack().reindex(columns=allq)   # full grid: a change spans one quarter
    ind = ind.diff(axis=1).stack().rename("d_ind").reset_index().merge(
        d.groupby(["industry", "period"]).sp.size().rename("size").reset_index(), on=["industry", "period"])
    ind = ind.rename(columns={"period": "t"})
    pw = w[w.industry.notna() & (w.industry != "other")].merge(ind[["industry", "t", "d_ind"]], on=["industry", "t"], how="inner")
    pw = pw.dropna(subset=["d_ind"])
    pw["pred"] = -D * pw.d_ind / 100
    for qlab, x in [("unquoted", pw[pw.q == 0]), ("quoted", pw[pw.q == 1])]:
        r = lp.fe_ols(x, "dmark", ["pred"], "bw", "bkey")
        rows.append(dict(test="industry x quarter panel, BDC x quarter FE (industries with >= 15 new tranches in both quarters)",
                         y=f"mark_{qlab} (unit)", regressors="pred", coef_on="pred", coef=r["b"]["pred"],
                         lo=r["b"]["pred"] - 1.96 * r["se"]["pred"], hi=r["b"]["pred"] + 1.96 * r["se"]["pred"], n=r["n"]))
        log(f"Industry panel, {qlab}: slope on -D x d(industry new-issue spread) {r['b']['pred']:+.3f} (SE {r['se']['pred']:.3f}), "
            f"{r['n']:,} unit-quarters, {x.industry.nunique()} industries")
    # software shock: the private-spread prediction for 2026Q1
    sw = s[s.group == "software"].set_index("period").spread_bp
    nn = s[s.group == "non_software"].set_index("period").spread_bp
    dd = {p: (sw[p] - sw[BASE]) - (nn[p] - nn[BASE]) for p in ["2026-03-31", "2026-06-30", "2026-09-30"]}
    ev = pd.read_csv(OUT / "long_event.csv").set_index("p")
    for p, v in dd.items():
        rows.append(dict(test="software shock: software minus non-software new-issue spread change since 2025Q4",
                         y="prediction vs software effects", regressors="", coef_on=p, coef=-D * v / 100, n=np.nan,
                         lo=ev.loc[p, "b_unquoted"], hi=ev.loc[p, "b_quoted"]))
        log(f"Software shock to {p}: software minus non-software new-issue spread change {v:+.1f} bp -> private-spread prediction "
            f"{-D * v / 100:+.2f} cents; actual software effect unquoted {ev.loc[p, 'b_unquoted']:+.2f}, quoted {ev.loc[p, 'b_quoted']:+.2f}")
    log("(For the software rows, 'lo' holds the unquoted and 'hi' the quoted software effect.)")
    for lab, eff in [("unquoted 2026Q1 software effect", ev.loc[Q1, "b_unquoted"]), ("quoted 2026Q1 software effect", ev.loc[Q1, "b_quoted"])]:
        log(f"Spread widening implied by the {lab} at D = {D:.0f}: {-100 * eff / D:.0f} bp")
    rv = pd.DataFrame(rows)
    rv.round(6).to_csv(OUT / "rv_mechanism.csv", index=False)
    return rv


# ----------------------------------------------------------------------------- (i) Merton, loan by loan
def merton_loans(j):
    log("\n## (i) Merton model rebuilt loan by loan\n")
    em = pd.read_csv(ROOT / "data/exposure_map.csv")
    pr = pd.read_csv(OUT / "peer_returns.csv", index_col=0)
    cl = pd.read_csv(ROOT / "data/borrower_class.csv", index_col=0)
    T, r = 5.0, 0.04
    x = j[(j.sw == 1) & j.spread_bp.between(150, 1500)].copy()
    x["category"] = cl.category.reindex(x.bkey).fillna("none").values
    cats = set(pr.index) - {"IGV", "SPY", "BIZD"}
    x["peer_ret"] = [pr.loc[c, "2026Q1"] if c in cats else pr.loc["IGV", "2026Q1"] for c in x.category]
    x["peer_vol"] = [pr.loc[c, "vol_2025"] if c in cats else np.nan for c in x.category]
    sw_vol = np.nanmean([pr.loc[c, "vol_2025"] for c in cats if c not in ("games", "booking")])
    x["peer_vol"] = x.peer_vol.fillna(sw_vol)
    log(f"Software units with a 2025Q4 spread of 150-1,500 bp: {len(x)} of {int(j.sw.sum())} ({int(x.q.sum())} quoted). "
        f"Asset shock = 0.9 x the 2026Q1 return of the loan's AI-category peer basket (IGV for software outside the 12 categories); "
        f"five-year zero-coupon debt, r = 4%. For each loan, leverage L is solved so the model credit spread equals the loan's own "
        f"2025Q4 spread over the base rate. The spread includes an illiquidity premium, so this overstates credit risk for loans "
        f"with high spreads; the 'half spread' version attributes half of the spread to credit risk.")

    def model(row, sig, share=1.0):
        target = share * row.spread_bp / 1e4
        f = lambda L: -np.log(merton_debt(1.0, L, sig, T, r) / L) / T - target  # noqa: E731
        try:
            L = brentq(f, 1e-4, 5.0)
        except ValueError:
            return np.nan, np.nan
        D0 = merton_debt(1.0, L, sig, T, r)
        D1 = merton_debt(1 + 0.9 * row.peer_ret, L, sig, T, r)
        return L, row.mark_0 * (D1 / D0 - 1)
    rows = []
    for lab, sig_fn, share in [("asset vol = 0.9 x peer equity vol", lambda rr: 0.9 * rr.peer_vol, 1.0),
                               ("asset vol 0.25", lambda rr: 0.25, 1.0), ("asset vol 0.35", lambda rr: 0.35, 1.0),
                               ("asset vol = 0.9 x peer vol, half of spread is credit", lambda rr: 0.9 * rr.peer_vol, 0.5)]:
        res = np.array([model(rr, sig_fn(rr), share) for rr in x.itertuples()])
        x["L_" + lab], x["m_" + lab] = res[:, 0], res[:, 1]
        for qlab, s in [("quoted", x[x.q == 1]), ("unquoted", x[x.q == 0])]:
            s = s[np.isfinite(s["m_" + lab])]
            b = np.polyfit(s["m_" + lab], s.dmark, 1)[0] if len(s) > 5 else np.nan
            rows.append(dict(calibration=lab, group=qlab, n=len(s), spread_bp_mean=s.spread_bp.mean(), L_median=s["L_" + lab].median(),
                             model_dmark_par=np.average(s["m_" + lab], weights=s.par), actual_dmark_par=np.average(s.dmark, weights=s.par),
                             model_dmark_mean=s["m_" + lab].mean(), actual_dmark_mean=s.dmark.mean(),
                             slope_actual_on_model=b, corr=np.corrcoef(s["m_" + lab], s.dmark)[0, 1] if len(s) > 5 else np.nan))
    rv = pd.DataFrame(rows)
    rv.round(6).to_csv(OUT / "rv_merton_summary.csv", index=False)
    keep = ["ticker", "bkey", "q", "category", "par", "mark_0", "mark", "dmark", "spread_bp", "peer_ret", "peer_vol"]
    x[keep + [c for c in x.columns if c.startswith(("L_", "m_"))]].round(6).to_csv(OUT / "rv_merton_loans.csv", index=False)
    log(rv.round(2).to_string(index=False))
    # actual non-software change for context (model uses absolute shocks)
    log(f"Actual 2026Q1 change, non-software units (par-weighted): quoted {np.average(j[(j.sw == 0) & (j.q == 1)].dmark, weights=j[(j.sw == 0) & (j.q == 1)].par):+.2f}, "
        f"unquoted {np.average(j[(j.sw == 0) & (j.q == 0)].dmark, weights=j[(j.sw == 0) & (j.q == 0)].par):+.2f} cents.")
    return rv


def main():
    log("# Review analyses, 2026-12-07 (generated by review_tests.py)\n")
    fl, d, tc, qkeys = lp.build()
    j = q1_frame(fl, qkeys[BASE])
    j = add_covariates(fl, j)
    spread_pik(j)
    spread_cutoffs(j)
    updown()
    ratio_subsets(j)
    randomization(j)
    mechanism(j, fl, qkeys, tc)
    merton_loans(j)
    (OUT / "rv_results.md").write_text("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
