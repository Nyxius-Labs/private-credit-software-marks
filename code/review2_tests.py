"""Analyses added after the outside reviews of 2026-12-08 (offline; same inputs as long_panel.py and review_tests.py,
plus the XBRL instances in data/raw/xbrl/ for the subscription netting in (i)).

Run from the repo root: python3 code/review2_tests.py > output/review2_tests.log   (after review_tests.py,
level3_tests.py and dollar_gap.py)
Outputs (output/):
  r2_randomization_strat.csv  (a) randomization inference with quote status permuted within BDC x sector x spread bin x
                                  starting-mark bin
  r2_matched.csv              (b) ratio on matched samples (nearest neighbour and coarsened exact matching on spread,
                                  starting mark and size), with and without Hercules (HTGC)
  r2_software_only.csv        (c) quoted vs unquoted software marks without differencing against non-software loans
  r2_twoway.csv               (d) the headline effects with standard errors clustered two ways (borrower and BDC)
  r2_crossbdc.csv             (e) cross-BDC loan-panel slopes on software share with the same control as the Level 3
                                  roll-forward regression (like-for-like comparison)
  r2_bdc_returns.csv          (f) listed BDC 2026Q1 price, NAV and price-minus-NAV returns on quoted and unquoted
                                  software par per dollar of NAV; market-implied share of the markdown recognised
  r2_merton_ltv.csv           (g) implied loan-to-value (model debt value / asset value) of the loan-by-loan Merton fits
  r2_level_gap.csv            (h) level-based (not change-based) gaps against the syndicated path, by base date
  r2_transfer_net.csv         (i) tender transfers net of shares issued (subscriptions and reinvested distributions)
  r2_attrition.csv            (j) software units held at 2025Q4: share still held, exits near par, by quote status
  r2_general_vs_software.csv  (k) general vs software pass-through compared like for like
  r2_targeted.csv             (l) AI-targeted vs other software: fund prices of quoted loans and listed peer equity
  r2_counts.csv               (m) cell counts for the comparability table (non-software units, loans without a spread)
  r2_results.md               every number above, in one place
"""
import pathlib, sys, warnings
import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from analysis import BASE, EXTENSION, load_units, merton_debt  # noqa: E402
import long_panel as lp  # noqa: E402
from robustness import q1_frame  # noqa: E402
from review_tests import add_covariates  # noqa: E402
from level3_tests import hc1  # noqa: E402
from fetch_tenders import xbrl_facts, quarter_values  # noqa: E402

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
Q1 = "2026-03-31"
RNG = np.random.default_rng(20261208)
lp.RNG = np.random.default_rng(20261210)
LOG = []


def log(s=""):
    print(s)
    LOG.append(str(s))


def ratio(j, w=None):
    bu, bq = lp.ratio_spec(j, w)
    return bu / bq if bq != 0 else np.nan


# ----------------------------------------------------------------------------- (a) stratified randomization inference
def spread_bin(s):
    return np.select([s.isna(), s <= 400, s < 450, s.round(1) == 450, s <= 550], ["na", "le400", "401_449", "450", "451_550"], "gt550")


def mark_bin(m):
    return np.select([m < 97, m < 98], ["lt97", "97_98"], "ge98")


def strat_ri(j, reps=5000):
    log("\n## (a) Randomization inference stratified by BDC x sector x spread bin x starting-mark bin\n")
    log("Sharp null: a loan's 2026Q1 mark change does not depend on its borrower's quote status (equivalently, quoted and "
        "unquoted software effects are equal, a ratio of one). Quote labels are permuted within strata of BDC x software x "
        "2025Q4 spread bin (<=400, 401-449, 450, 451-550, >550, missing) x 2025Q4 mark bin (<97, 97-98, >=98), so permuted "
        "quoted loans match the real ones on spread and starting mark. Statistic: quoted minus unquoted software effect (DiD).")
    log("Two statistics. 'pooled': the quoted minus unquoted software effect of equation (1) with BDC effects; it keeps "
        "the across-stratum composition, so its permutation null is not centred at zero. 'within': the same contrast with "
        "stratum fixed effects (q and software x q on stratum-demeaned changes), which compares quoted and unquoted loans "
        "only inside strata; its null is centred near zero. p-values: centred two-sided (|sim - mean(sim)| >= |obs - "
        "mean(sim)|) and one-sided (sim <= obs, a larger quoted markdown).")
    rows = []
    for lab, x in [("all 27 BDCs", j), ("without BCRED", j[j.ticker != "BCRED"]), ("without HTGC", j[j.ticker != "HTGC"])]:
        x = x.reset_index(drop=True)
        strata = x.ticker + "|" + x.sw.astype(str) + "|" + spread_bin(x.spread_bp) + "|" + mark_bin(x.mark_0)
        codes, _ = pd.factorize(strata)
        x = x.assign(stratum=codes)
        idx = [np.flatnonzero(codes == k) for k in range(codes.max() + 1)]
        idx = [ix for ix in idx if 0 < x.q.values[ix].sum() < len(ix)]       # strata with both quoted and unquoted units
        n_inf = int(sum(x.sw_q.values[ix].sum() for ix in idx))
        sw_mixed = [ix for ix in idx if x.sw.values[ix[0]] == 1]
        n_sw_mixed = len(sw_mixed)
        n_sw_qmajor = int(sum(x.q.values[ix].sum() > (1 - x.q.values[ix]).sum() for ix in sw_mixed))
        q_in_qmajor = int(sum(x.q.values[ix].sum() for ix in sw_mixed if x.q.values[ix].sum() > (1 - x.q.values[ix]).sum()))

        def stat(q):
            y = x.assign(q=q, sw_q=x.sw * q)
            b = lp.fast_b(y, "dmark", ["sw", "q", "sw_q"], "ticker")
            bw = lp.fast_b(y, "dmark", ["q", "sw_q"], "stratum")
            return b[2], bw[1]
        q0 = x.q.values.copy()
        obs = stat(q0)
        sims = np.empty((reps, 2))
        for r in range(reps):
            q = q0.copy()
            for ix in idx:
                q[ix] = RNG.permutation(q0[ix])
            sims[r] = stat(q)
        for k, nm in enumerate(["pooled", "within"]):
            sm, o = sims[:, k], obs[k]
            rows.append(dict(sample=lab, statistic=nm, observed_did=o, null_mean=sm.mean(),
                             p_two_sided=(1 + (np.abs(sm - sm.mean()) >= abs(o - sm.mean())).sum()) / (1 + reps),
                             p_one_sided=(1 + (sm <= o).sum()) / (1 + reps),
                             null_2_5=np.percentile(sm, 2.5), null_97_5=np.percentile(sm, 97.5), reps=reps,
                             quoted_sw_units_in_mixed_strata=n_inf, quoted_sw_units=int(x.sw_q.sum()),
                             mixed_sw_strata=n_sw_mixed, mixed_sw_strata_quoted_majority=n_sw_qmajor,
                             quoted_units_in_quoted_majority_strata=q_in_qmajor))
    rv = pd.DataFrame(rows)
    rv.round(6).to_csv(OUT / "r2_randomization_strat.csv", index=False)
    log(rv.round(4).to_string(index=False))
    log("Quoted software units in strata without an unquoted unit keep their label in every draw (they cannot be permuted).")


# ----------------------------------------------------------------------------- (b) matched samples
def nn_weights(x, k=3):
    """For each quoted software unit with a spread, the k nearest unquoted software units on standardized 2025Q4 spread,
    2025Q4 mark and log par (any BDC, with replacement). Returns weights for unquoted software units (sum of 1/k over the
    quoted units that pick them); non-software and quoted software units keep weight 1; unmatched unquoted software 0."""
    sw = x[x.sw == 1]
    cols = ["spread_bp", "mark_0", "lpar"]
    z = sw[cols].astype(float)
    mu, sd = z.mean(), z.std()
    qs = sw[(sw.q == 1)].dropna(subset=cols)
    us = sw[(sw.q == 0)].dropna(subset=cols)
    Zq = ((qs[cols] - mu) / sd).values
    Zu = ((us[cols] - mu) / sd).values
    w = pd.Series(0.0, index=x.index)
    w[x.sw == 0] = 1.0
    w[qs.index] = 1.0
    d = ((Zq[:, None, :] - Zu[None, :, :]) ** 2).sum(-1)
    nn = np.argsort(d, axis=1)[:, :k]
    for row in nn:
        w[us.index[row]] += 1.0 / k
    dist = np.sqrt(np.take_along_axis(d, nn, 1)).mean()
    return w, dist, len(qs)


def cem_weights(x):
    """Coarsened exact matching on spread bin, mark bin and par tercile among software units; unquoted software units in
    strata with quoted ones get weight (n_q,s / n_u,s) x (N_u,matched / N_q,matched); others 0."""
    sw = x[x.sw == 1]
    terc = pd.qcut(sw.lpar, 3, labels=False)
    key = pd.Series(spread_bin(sw.spread_bp), index=sw.index) + "|" + pd.Series(mark_bin(sw.mark_0), index=sw.index) + "|" + terc.astype(str)
    key[sw.spread_bp.isna()] = np.nan
    t = pd.DataFrame(dict(key=key, q=sw.q))
    c = t.dropna().groupby("key").q.agg(["sum", "count"])
    c["nu"] = c["count"] - c["sum"]
    good = c[(c["sum"] > 0) & (c.nu > 0)]
    w = pd.Series(0.0, index=x.index)
    w[x.sw == 0] = 1.0
    mq = t[t.key.isin(good.index) & (t.q == 1)].index
    mu = t[t.key.isin(good.index) & (t.q == 0)].index
    w[mq] = 1.0
    Nq, Nu = len(mq), len(mu)
    for kk, r in good.iterrows():
        ix = t[(t.key == kk) & (t.q == 0)].index
        w[ix] = (r["sum"] / r.nu) * (Nu / Nq)
    return w, Nq, Nu


def matched(j, reps=1000):
    log("\n## (b) Ratio on matched samples\n")
    log("Nearest neighbour: each quoted software unit with a 2025Q4 spread is matched to its k nearest unquoted software units "
        "on standardized spread, starting mark and log par (any BDC, with replacement); equation (1) is then estimated with "
        "those weights on matched software units and all non-software units (BDC fixed effects). Coarsened exact matching (CEM): "
        "strata of spread bin x mark bin x par tercile. Intervals: borrower bootstrap with the matching redone in each draw. "
        "For nearest-neighbour matching with a fixed number of neighbours this bootstrap is not consistent (Abadie and Imbens "
        "2008), so those intervals are approximate; the CEM intervals do not have this problem.")
    x0 = j.copy()
    x0["lpar"] = np.log(x0.par)
    rows = []
    for lab, x in [("all 27 BDCs", x0), ("without HTGC", x0[x0.ticker != "HTGC"])]:
        x = x.reset_index(drop=True)
        for meth in ["nn1", "nn3", "nn5", "cem"]:
            def est(s, meth=meth):
                s = s.reset_index(drop=True)
                if meth == "cem":
                    w, _, _ = cem_weights(s)
                else:
                    w, _, _ = nn_weights(s, int(meth[2:]))
                s = s.assign(w=w.values)
                s = s[s.w > 0]
                bu, bq = lp.ratio_spec(s, "w")
                return bu, bq
            if meth == "cem":
                w, nq, nu = cem_weights(x)
                info = dict(quoted_matched=nq, unquoted_matched=nu, mean_dist=np.nan)
            else:
                w, dist, nq = nn_weights(x, int(meth[2:]))
                info = dict(quoted_matched=nq, unquoted_matched=int((w[(x.sw == 1) & (x.q == 0)] > 0).sum()), mean_dist=dist)
            bu, bq = est(x)
            bs = lp.boot_clusters(x, "bkey", reps, lambda s: (lambda a: a[0] / a[1] if a[1] != 0 else np.nan)(est(s)))
            xs = x.assign(w=w.values)
            ms = xs[(xs.sw == 1) & (xs.w > 0)]
            bal = {f"{c}_{g}": np.average(ms[ms.q == qq][c].dropna(), weights=ms[ms.q == qq].dropna(subset=[c]).w)
                   for c in ["spread_bp", "mark_0", "lpar"] for g, qq in [("q", 1), ("u", 0)]}
            rows.append(dict(sample=lab, method=meth, unquoted=-bu, quoted=-bq, ratio=bu / bq, lo=np.nanpercentile(bs, 2.5),
                             hi=np.nanpercentile(bs, 97.5), **info, **bal))
    rv = pd.DataFrame(rows)
    rv.round(6).to_csv(OUT / "r2_matched.csv", index=False)
    log(rv.round(3).to_string(index=False))


# ----------------------------------------------------------------------------- (c) software only
def software_only(j):
    log("\n## (c) Quoted vs unquoted software marks without non-software differencing, 2025Q4 to 2026Q1\n")
    s = j[j.sw == 1]
    ten = sorted(j[j.sw_q == 1].ticker.unique())
    rows = []
    for lab, x in [("all 27 BDCs", s), ("ten BDCs with quoted software units", s[s.ticker.isin(ten)])]:
        for wl in ["unit", "par"]:
            w = None if wl == "unit" else "par"
            mu = np.average(x[x.q == 0].dmark, weights=None if w is None else x[x.q == 0].par)
            mq = np.average(x[x.q == 1].dmark, weights=None if w is None else x[x.q == 1].par)
            b = lp.fast_b(x, "dmark", ["q"], "ticker", w)[0]
            rows.append(dict(sample=lab, weights=wl, mean_unquoted=mu, mean_quoted=mq, ratio_raw=mu / mq,
                             within_bdc_quoted_minus_unquoted=b, ratio_within=(mq - b) / mq if False else np.nan))
    # within BDC: BDC-specific unquoted software mean, averaged over quoted software units of that BDC
    x = s[s.ticker.isin(ten)]
    um = x[x.q == 0].groupby("ticker").dmark.mean()
    qq = x[x.q == 1]
    mu_w = qq.ticker.map(um).mean()
    rows.append(dict(sample="ten BDCs, own-BDC unquoted mean matched to each quoted unit", weights="unit", mean_unquoted=mu_w,
                     mean_quoted=qq.dmark.mean(), ratio_raw=mu_w / qq.dmark.mean(), within_bdc_quoted_minus_unquoted=qq.dmark.mean() - mu_w,
                     ratio_within=np.nan))
    rv = pd.DataFrame(rows).drop(columns=["ratio_within"])
    rv.round(6).to_csv(OUT / "r2_software_only.csv", index=False)
    log(rv.round(3).to_string(index=False))


# ----------------------------------------------------------------------------- (d) two-way clustering
def twoway(j):
    log("\n## (d) Two-way clustered standard errors (borrower and BDC), equation (1), 2026Q1\n")
    x = j.assign(uq_sw=(1 - j.q) * j.sw)
    xs = ["uq_sw", "sw_q", "q"]
    rb = lp.fe_ols(x, "dmark", xs, "ticker", "bkey")
    rt = lp.fe_ols(x, "dmark", xs, "ticker", "ticker")
    x["bb"] = x.bkey + "|" + x.ticker
    rbt = lp.fe_ols(x, "dmark", xs, "ticker", "bb")
    V = rb["V"] + rt["V"] - rbt["V"]
    ev = np.linalg.eigvalsh(V)
    if ev.min() < 0:   # Cameron-Gelbach-Miller eigenvalue fix
        w_, U = np.linalg.eigh(V)
        V = U @ np.diag(np.clip(w_, 0, None)) @ U.T
    b = np.array([rb["b"][k] for k in xs])
    bu, bq = b[0], b[1]
    g = np.array([1 / bq, -bu / bq ** 2, 0])
    rows = [dict(effect="unquoted software (beta)", b=bu, se_borrower=rb["se"]["uq_sw"], se_bdc=rt["se"]["uq_sw"], se_twoway=np.sqrt(V[0, 0])),
            dict(effect="quoted software (beta+delta)", b=bq, se_borrower=rb["se"]["sw_q"], se_bdc=rt["se"]["sw_q"], se_twoway=np.sqrt(V[1, 1])),
            dict(effect="ratio (delta method)", b=bu / bq, se_borrower=np.sqrt(g @ rb["V"] @ g), se_bdc=np.sqrt(g @ rt["V"] @ g), se_twoway=np.sqrt(g @ V @ g))]
    rv = pd.DataFrame(rows)
    rv.round(6).to_csv(OUT / "r2_twoway.csv", index=False)
    log(rv.round(3).to_string(index=False))
    log(f"Clusters: {x.bkey.nunique()} borrowers, {x.ticker.nunique()} BDCs.")


# ----------------------------------------------------------------------------- (e) cross-BDC like for like
def crossbdc(qkeys):
    log("\n## (e) Cross-BDC slopes on software share, loan panel with the roll-forward's control (2025Q4 to 2026Q1)\n")
    log("Outcome: each BDC's par-weighted change in marks (loan panel, all liens incl. equity units with USD par) over units "
        "held at both dates; regressor: software share of the BDC's parsed fair value at 2025Q4; control: the BDC's "
        "par-weighted change in unquoted non-software marks, exactly as in the Level 3 roll-forward regression of "
        "level3_tests.py. Ratio = minus slope / quoted software effect (5.32 cents). HC1 SEs; 32 BDCs (27 + 5 non-traded).")
    u = load_units(None, extension=True)
    u["software"] = u.software.fillna(False).astype(bool)
    b0 = u[u.period == BASE].copy()
    b0["q"] = b0.bkey.isin(qkeys[BASE])
    sh = b0.groupby("ticker").apply(lambda x: pd.Series(dict(sw_share=x.fv[x.software].sum() / x.fv.sum())))
    a = u[u.period == BASE][["ticker", "bkey", "lien", "mark", "par", "software"]]
    c = u[u.period == Q1][["ticker", "bkey", "lien", "mark"]]
    mm = a.merge(c, on=["ticker", "bkey", "lien"], suffixes=("_s", "_t"))
    mm["dm"] = mm.mark_t - mm.mark_s
    mm["q"] = mm.bkey.isin(qkeys[BASE])
    fl_ = mm.lien == "first_lien"

    def wavg(g, m):
        return np.average(g.dm[m], weights=g.par[m]) if m.any() else np.nan
    pb = mm.groupby("ticker").apply(lambda g: pd.Series(dict(
        panel_all=wavg(g, g.dm == g.dm), panel_unquoted=wavg(g, ~g.q), panel_unquoted_sw=wavg(g, ~g.q & g.software),
        panel_unquoted_nonsw=wavg(g, ~g.q & ~g.software), panel_unq_fl=wavg(g, ~g.q & (g.lien == "first_lien")),
        panel_unq_nonsw_fl=wavg(g, ~g.q & ~g.software & (g.lien == "first_lien")))))
    x = pb.join(sh, how="inner")
    l3 = pd.read_csv(ROOT / "data/level3_rollforward.csv")
    l3 = l3[l3.ok & (l3.period == Q1)].set_index("ticker")
    x = x.join(l3[["r_total"]], how="left")
    qd = pd.read_csv(OUT / "traded_quoted_did.csv")
    qq = -qd[(qd.p == Q1) & (qd["sample"] == "all")].iloc[0].b_sw_quoted
    rows = []
    for ylab, ycol, ctl in [("loan panel: unquoted units", "panel_unquoted", None),
                            ("loan panel: unquoted units", "panel_unquoted", "panel_unquoted_nonsw"),
                            ("loan panel: all units", "panel_all", None),
                            ("loan panel: all units", "panel_all", "panel_unquoted_nonsw"),
                            ("loan panel: unquoted first-lien units", "panel_unq_fl", "panel_unq_nonsw_fl"),
                            ("Level 3 roll-forward return", "r_total", None),
                            ("Level 3 roll-forward return", "r_total", "panel_unquoted_nonsw")]:
        cols = [ycol, "sw_share"] + ([ctl] if ctl else [])
        z = x.dropna(subset=cols)
        X = np.column_stack([np.ones(len(z)), z.sw_share.values] + ([z[ctl].values] if ctl else []))
        b, se, _ = hc1(X, z[ycol].values)
        rows.append(dict(outcome=ylab, control=ctl or "none", n_bdc=len(z), b=b[1], se=se[1], ratio_to_quoted=-b[1] / qq,
                         ratio_lo=-(b[1] + 1.96 * se[1]) / qq, ratio_hi=-(b[1] - 1.96 * se[1]) / qq))
    # same BDC set as the roll-forward
    z = x.dropna(subset=["r_total", "panel_unquoted", "panel_unquoted_nonsw", "sw_share"])
    for ycol in ["panel_unquoted", "r_total"]:
        X = np.column_stack([np.ones(len(z)), z.sw_share.values, z.panel_unquoted_nonsw.values])
        b, se, _ = hc1(X, z[ycol].values)
        rows.append(dict(outcome=ycol + " (roll-forward BDCs only)", control="panel_unquoted_nonsw", n_bdc=len(z), b=b[1], se=se[1],
                         ratio_to_quoted=-b[1] / qq, ratio_lo=-(b[1] + 1.96 * se[1]) / qq, ratio_hi=-(b[1] - 1.96 * se[1]) / qq))
    rv = pd.DataFrame(rows)
    rv.round(6).to_csv(OUT / "r2_crossbdc.csv", index=False)
    log(rv.round(3).to_string(index=False))
    # roll-forward minus loan panel, BDC by BDC
    z = z.assign(diff=z.r_total - z.panel_unquoted)
    log(f"\nRoll-forward return minus loan-panel unquoted change, 2026Q1, same {len(z)} BDCs: mean {z['diff'].mean():+.2f} cents, "
        f"median {z['diff'].median():+.2f}; correlation of the two across BDCs {np.corrcoef(z.r_total, z.panel_unquoted)[0, 1]:.2f}.")
    pb.join(sh).join(l3[["r_total"]], how="left").round(4).to_csv(OUT / "r2_crossbdc_bdc.csv")


# ----------------------------------------------------------------------------- (f) listed BDC returns
def bdc_returns(fl, qkeys):
    log("\n## (f) Listed BDC 2026Q1 returns on software exposure per dollar of NAV\n")
    log("Exposure: 2025Q4 first-lien software par of unquoted (quoted) borrowers over 2025Q4 NAV. Price TR and NAV TR from "
        "output/k3_bdc_price_vs_nav.csv. If NAV per share falls by m cents per dollar of par on that exposure, the NAV-return "
        "slope is -m/100; a price-return slope of -p/100 means investors priced a markdown of p cents. The ratio of the NAV slope "
        "to the price slope is the share of the price-implied markdown that NAVs recognised. HC1 SEs; BDC bootstrap (4,999) for the ratio.")
    k3 = pd.read_csv(OUT / "k3_bdc_price_vs_nav.csv")
    k3 = k3[k3.quarter == "2026Q1"].set_index("ticker")
    ch = pd.read_csv(ROOT / "data/bdc_chars.csv").set_index("ticker")
    b0 = fl[fl.period == BASE].copy()
    b0["q"] = b0.bkey.isin(qkeys[BASE])
    e = b0.groupby("ticker").apply(lambda x: pd.Series(dict(
        unq_sw_par=x.par[x.software & ~x.q].sum(), q_sw_par=x.par[x.software & x.q].sum(), sw_par=x.par[x.software].sum(),
        fl_par=x.par.sum())))
    x = k3.join(e, how="inner").join(ch[["net_assets_bn"]], how="inner")
    nav = x.net_assets_bn * 1e9
    x["unq_sw_nav"] = x.unq_sw_par / nav
    x["q_sw_nav"] = x.q_sw_par / nav
    x["sw_nav"] = x.sw_par / nav
    x["fl_nav"] = x.fl_par / nav
    rows = []
    specs = [("price_tr", ["sw_nav"]), ("nav_tr", ["sw_nav"]), ("gap", ["sw_nav"]),
             ("price_tr", ["unq_sw_nav", "q_sw_nav"]), ("nav_tr", ["unq_sw_nav", "q_sw_nav"]), ("gap", ["unq_sw_nav", "q_sw_nav"]),
             ("price_tr", ["unq_sw_nav", "q_sw_nav", "fl_nav"]), ("nav_tr", ["unq_sw_nav", "q_sw_nav", "fl_nav"]),
             ("gap", ["unq_sw_nav", "q_sw_nav", "fl_nav"])]
    for y, xs in specs:
        z = x.dropna(subset=[y] + xs)
        X = np.column_stack([np.ones(len(z))] + [z[c].values for c in xs])
        b, se, _ = hc1(X, z[y].values)
        for i, c in enumerate(xs):
            rows.append(dict(outcome=y, regressors="+".join(xs), regressor=c, n_bdc=len(z), b=b[i + 1], se=se[i + 1],
                             cents_per_dollar=-100 * b[i + 1], cents_se=100 * se[i + 1]))
    rv = pd.DataFrame(rows)
    # share of the price-implied markdown on unquoted software that NAVs recognised, and on all software
    z = x.dropna(subset=["price_tr", "nav_tr"]).reset_index()
    out = []
    for c, xs in [("sw_nav", ["sw_nav"]), ("unq_sw_nav", ["unq_sw_nav", "q_sw_nav"])]:
        def r_(zz):
            X = np.column_stack([np.ones(len(zz))] + [zz[k].values for k in xs])
            bp = np.linalg.lstsq(X, zz.price_tr.values, rcond=None)[0][1]
            bn = np.linalg.lstsq(X, zz.nav_tr.values, rcond=None)[0][1]
            return bn / bp, bp, bn
        obs = r_(z)
        bs = []
        for _ in range(4999):
            s = z.iloc[RNG.integers(0, len(z), len(z))]
            try:
                bs.append(r_(s)[0])
            except Exception:  # noqa: BLE001
                pass
        bs = np.array(bs)
        out.append(dict(regressor=c, nav_over_price=obs[0], price_cents=-100 * obs[1], nav_cents=-100 * obs[2],
                        lo=np.nanpercentile(bs, 2.5), hi=np.nanpercentile(bs, 97.5)))
    ro = pd.DataFrame(out)
    rv.round(6).to_csv(OUT / "r2_bdc_returns.csv", index=False)
    ro.round(6).to_csv(OUT / "r2_bdc_returns_ratio.csv", index=False)
    log(rv.round(3).to_string(index=False))
    log("\nShare of the price-implied software markdown recognised in NAV (NAV slope / price slope):")
    log(ro.round(3).to_string(index=False))
    log(f"\nMeans: unquoted software par / NAV {x.unq_sw_nav.mean():.3f}, quoted {x.q_sw_nav.mean():.3f}; first-lien par / NAV "
        f"{x.fl_nav.mean():.2f}; BDCs {len(x)}.")
    x[["price_tr", "nav_tr", "gap", "unq_sw_nav", "q_sw_nav", "sw_nav", "fl_nav"]].round(5).to_csv(OUT / "r2_bdc_returns_data.csv")


# ----------------------------------------------------------------------------- (g) Merton implied LTV
def merton_ltv():
    log("\n## (g) Implied loan-to-value of the loan-by-loan Merton fits (2025Q4): model debt value / asset value\n")
    m = pd.read_csv(OUT / "rv_merton_loans.csv")
    cals = [("asset vol = 0.9 x peer equity vol", lambda r: 0.9 * r.peer_vol),
            ("asset vol 0.25", lambda r: 0.25 + 0 * r.peer_vol), ("asset vol 0.35", lambda r: 0.35 + 0 * r.peer_vol),
            ("asset vol = 0.9 x peer vol, half of spread is credit", lambda r: 0.9 * r.peer_vol)]
    rows = []
    for lab, sig in cals:
        L = m["L_" + lab]
        ok = L.notna()
        d = merton_debt(1.0, L[ok].values, sig(m[ok]).values)
        mm = m[ok].assign(ltv=d)
        for g, s in [("quoted", mm[mm.q == 1]), ("unquoted", mm[mm.q == 0])]:
            rows.append(dict(calibration=lab, group=g, n=len(s), ltv_median=s.ltv.median(), ltv_p25=s.ltv.quantile(.25),
                             ltv_p75=s.ltv.quantile(.75), share_ltv_above_0_6=(s.ltv > 0.6).mean(), L_median=s["L_" + lab].median()))
    rv = pd.DataFrame(rows)
    rv.round(4).to_csv(OUT / "r2_merton_ltv.csv", index=False)
    log(rv.round(3).to_string(index=False))


# ----------------------------------------------------------------------------- (h) level-based gaps
def level_gaps():
    log("\n## (h) Level-based gaps against the syndicated path, by base date\n")
    log("General move: cumulative par-weighted change of unquoted non-software marks minus that of fund prices of quoted "
        "non-software loans (output/long_aggregate.csv, chained quarterly changes), from each base date to 2025Q4 and to 2026Q1. "
        "A positive gap means unquoted marks sat above the syndicated path. Software: software effects (equation 1, unit "
        "weights) from each base date to 2026Q1 = event-study coefficient (base to 2025Q4, output/long_event.csv) plus the "
        "2025Q4-2026Q1 effect; gap = unquoted minus quoted. The change-based figures in the paper use the 2025Q4 base.")
    ag = pd.read_csv(OUT / "long_aggregate.csv")
    ag["q"] = [f"{t[:4]}Q{(int(t[5:7]) - 1) // 3 + 1}" for t in ag.t]
    start = pd.DataFrame([dict(q="2022Q3", cum_fund_quoted=0.0, cum_mark_unquoted=0.0, cum_mark_quoted=0.0)])
    c = pd.concat([start, ag[["q", "cum_fund_quoted", "cum_mark_unquoted", "cum_mark_quoted"]]], ignore_index=True).set_index("q")
    dg = pd.read_csv(OUT / "dollar_gap.csv").set_index("quarter")
    gen_par = dg.loc["2026Q1", "gen_bn"] / (dg.loc["2026Q1", "gen_cents"] / 100)      # $bn unquoted first-lien par behind gen_bn
    ev = pd.read_csv(OUT / "long_event.csv").set_index("quarter")
    q1 = ev.loc["2026Q1"]
    rows = []
    for base in ["2022Q3", "2023Q2", "2023Q4", "2024Q2", "2024Q4", "2025Q2", "2025Q3", "2025Q4"]:
        g4 = (c.loc["2025Q4", "cum_mark_unquoted"] - c.loc[base, "cum_mark_unquoted"]) - (c.loc["2025Q4", "cum_fund_quoted"] - c.loc[base, "cum_fund_quoted"])
        g1 = (c.loc["2026Q1", "cum_mark_unquoted"] - c.loc[base, "cum_mark_unquoted"]) - (c.loc["2026Q1", "cum_fund_quoted"] - c.loc[base, "cum_fund_quoted"])
        if base == "2025Q4":
            su, sq = q1.b_unquoted, q1.b_quoted
        else:
            # long_event: coefficient for the change from `base` to 2025Q4
            su, sq = ev.loc[base, "b_unquoted"] + q1.b_unquoted, ev.loc[base, "b_quoted"] + q1.b_quoted
        rows.append(dict(base=base, general_gap_2025q4=g4, general_gap_2026q1=g1, general_gap_2026q1_bn=max(g1, 0) * gen_par / 100,
                         sw_unquoted_to_2026q1=su, sw_quoted_to_2026q1=sq, sw_gap_2026q1=su - sq,
                         sw_gap_bn_on_par=(su - sq) * dg.loc["2026Q1", "unq_sw_par_bn"] / 100))
    rv = pd.DataFrame(rows)
    rv.round(4).to_csv(OUT / "r2_level_gap.csv", index=False)
    log(f"Unquoted first-lien par behind the general move at 2026Q1: ${gen_par:.0f}bn; unquoted software par ${dg.loc['2026Q1', 'unq_sw_par_bn']:.1f}bn.")
    log(rv.round(2).to_string(index=False))
    log("Software gaps here are unit-weighted (the event study is unit-weighted); the change-based unit-weighted gap is 4.34 cents.")


# ----------------------------------------------------------------------------- (i) tender transfers net of issuance
ISS_TAGS = ["StockIssuedDuringPeriodValueNewIssues", "StockIssuedDuringPeriodValueDividendReinvestmentPlan"]


def quarter_flow(ticker, period, tag):
    """Value of `tag` over the quarter ending at `period` (3-month fact, else YTD differenced); undimensioned, else the sum
    over share classes."""
    p = ROOT / f"data/raw/xbrl/{ticker}_{period}.xml.gz"
    if not p.exists():
        return np.nan
    end = pd.Timestamp(period)

    def facts(path):
        fx = xbrl_facts(path, [tag])
        if not fx:
            cl = pd.DataFrame(xbrl_facts(path, [tag], classes=True), columns=["tag", "s", "e", "v"])
            if len(cl):
                g = cl.drop_duplicates().groupby(["tag", "s", "e"]).v.sum().reset_index()
                fx = [(r.tag, r.s, r.e, r.v) for r in g.itertuples()]
        return fx
    fx = [x for x in facts(p) if x[1] and x[2] == period]
    three = [x[3] for x in fx if 80 <= (end - pd.Timestamp(x[1])).days <= 100]
    if three:
        return max(three)
    ytd = [x for x in fx if (end - pd.Timestamp(x[1])).days > 100]
    if not ytd:
        return np.nan
    if end.month == 3:
        return ytd[0][3]
    prev = (end - pd.offsets.QuarterEnd(1)).strftime("%Y-%m-%d")
    pp = ROOT / f"data/raw/xbrl/{ticker}_{prev}.xml.gz"
    if not pp.exists():
        return np.nan
    pv = [x for x in facts(pp) if x[1] == ytd[0][1] and x[2] == prev]
    return ytd[0][3] - pv[0][3] if pv else np.nan


def transfer_net():
    log("\n## (i) Tender transfers net of shares issued at the same NAVs\n")
    log("Issued = new shares sold plus distributions reinvested (XBRL StockIssuedDuringPeriodValueNewIssues + "
        "...DividendReinvestmentPlan, 3-month values) in the calendar quarter of the tender's NAV date. Non-traded BDCs sell "
        "shares monthly at the prior month-end NAV, so issuance in a quarter is priced partly at the previous quarter-end NAV; "
        "we therefore also show issuance in the following quarter (available for the 2026Q1 and Q2 tenders). Net transfer = "
        "(paid - issued) x gap share of NAV. A negative value means new investors overpaid more than redeeming investors "
        "were overpaid, relative to syndicated prices.")
    tr = pd.read_csv(OUT / "dollar_transfer.csv")
    qend = {"2026Q1": "2026-03-31", "2026Q2": "2026-06-30", "2026Q3": "2026-09-30", "2026Q4": "2026-12-31"}
    nxt = {"2026Q1": "2026Q2", "2026Q2": "2026Q3", "2026Q3": "2026Q4"}
    rows = []
    for r in tr.itertuples():
        iss = {}
        for lab, qq in [("same", r.quarter), ("next", nxt[r.quarter])]:
            v = [quarter_flow(r.ticker, qend[qq], t) for t in ISS_TAGS]
            iss[lab] = np.nansum(v) if np.isfinite(v).any() else np.nan
            iss[lab + "_new"] = v[0]
            iss[lab + "_drip"] = v[1]
        g = r.gap_pct_nav / 100
        rows.append(dict(ticker=r.ticker, quarter=r.quarter, paid_m=r.repurchased_usd_m, issued_same_m=iss["same"] / 1e6,
                         issued_same_new_m=iss["same_new"] / 1e6, issued_same_drip_m=iss["same_drip"] / 1e6,
                         issued_next_m=iss["next"] / 1e6, gap_pct_nav=r.gap_pct_nav, transfer_gross_m=r.transfer_usd_m,
                         transfer_net_same_m=(r.repurchased_usd_m - iss["same"] / 1e6) * g if np.isfinite(iss["same"]) else np.nan,
                         transfer_net_next_m=(r.repurchased_usd_m - iss["next"] / 1e6) * g if np.isfinite(iss["next"]) else np.nan))
    rv = pd.DataFrame(rows)
    rv.round(4).to_csv(OUT / "r2_transfer_net.csv", index=False)
    log(rv.round(1).to_string(index=False))
    ok = rv.dropna(subset=["issued_same_m"])
    log(f"\nTotals over {len(ok)} tenders with issuance data: paid ${ok.paid_m.sum() / 1e3:.1f}bn, issued in the same quarter "
        f"${ok.issued_same_m.sum() / 1e3:.1f}bn; gross transfer ${ok.transfer_gross_m.sum():.0f}m, net ${ok.transfer_net_same_m.sum():.0f}m.")
    ok2 = rv.dropna(subset=["issued_next_m"])
    log(f"Tenders with next-quarter issuance ({len(ok2)}): gross ${ok2.transfer_gross_m.sum():.0f}m, net of next-quarter issuance "
        f"${ok2.transfer_net_next_m.sum():.0f}m (same tenders, net of same-quarter issuance ${ok2.transfer_net_same_m.sum():.0f}m).")
    miss = rv[rv.issued_same_m.isna()]
    if len(miss):
        log("No issuance fact found for: " + ", ".join(f"{a} {b}" for a, b in zip(miss.ticker, miss.quarter)))


# ----------------------------------------------------------------------------- (j) attrition
def attrition(fl, qkeys):
    log("\n## (j) Software first-lien units held at 2025Q4: still held later, and exits near par, by quote status\n")
    b0 = fl[fl.period == BASE].copy()
    b0["q"] = b0.bkey.isin(qkeys[BASE])
    rows = []
    for sw in [True, False]:
        for q in [True, False]:
            s = b0[(b0.software == sw) & (b0.q == q)].set_index(["ticker", "bkey"])
            r = dict(sector="software" if sw else "non-software", group="quoted" if q else "unquoted", units_2025q4=len(s))
            prev = s
            for p, lab in [("2026-03-31", "q1"), ("2026-06-30", "q2"), ("2026-09-30", "q3")]:
                cur = fl[fl.period == p].set_index(["ticker", "bkey"])
                held = s.index.isin(cur.index)
                r[f"held_{lab}_pct"] = 100 * held.mean()
            # exits by 2026Q3 and the last mark before exit
            last = fl[fl.period.isin(["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"])].set_index(["ticker", "bkey"])
            c3 = fl[fl.period == "2026-09-30"].set_index(["ticker", "bkey"]).index
            ex = s.index[~s.index.isin(c3)]
            lm = last.loc[last.index.isin(ex)].reset_index().sort_values("period").groupby(["ticker", "bkey"]).tail(1)
            r["exits_by_q3"] = len(ex)
            r["exits_last_mark_ge99_pct"] = 100 * (lm.mark >= 99).mean() if len(lm) else np.nan
            r["exits_last_mark_lt90_pct"] = 100 * (lm.mark < 90).mean() if len(lm) else np.nan
            rows.append(r)
    rv = pd.DataFrame(rows)
    rv.round(3).to_csv(OUT / "r2_attrition.csv", index=False)
    log(rv.round(1).to_string(index=False))


# ----------------------------------------------------------------------------- (k) general vs software, like for like
def general_vs_software(j):
    log("\n## (k) General vs software pass-through, like for like\n")
    ns = j[j.sw == 0]
    rows = []
    for wl in ["unit", "par"]:
        w = None if wl == "unit" else ns.par
        mq = np.average(ns[ns.q == 1].dmark, weights=None if w is None else ns[ns.q == 1].par)
        mu = np.average(ns[ns.q == 0].dmark, weights=None if w is None else ns[ns.q == 0].par)
        rows.append(dict(measure=f"2026Q1 cross-section, non-software, unquoted / quoted mean change ({wl} weights)", value=mu / mq,
                         unquoted=mu, quoted=mq))
    mw = pd.read_csv(OUT / "robust_marketwide.csv")
    rows.append(dict(measure="16 quarters, sum of lags 0-2, unquoted / quoted slope", value=np.nan, unquoted=np.nan, quoted=np.nan))
    rv = pd.DataFrame(rows)
    rv.round(4).to_csv(OUT / "r2_general_vs_software.csv", index=False)
    log(rv.round(3).to_string(index=False))
    log("robust_marketwide.csv (for the lag sums):")
    log(mw.round(3).to_string(index=False))


# ----------------------------------------------------------------------------- (l) AI-targeted on fund prices and equity
def targeted(tc):
    log("\n## (l) AI-targeted vs other software: fund prices of quoted loans and listed peer equity, 2026Q1\n")
    cl = pd.read_csv(ROOT / "data/borrower_class.csv", index_col=0)
    t = tc[(tc.s == BASE) & (tc.t == Q1)].copy()
    t = t[t.bkey.isin(cl.index)]
    t["software"] = cl.software.reindex(t.bkey).fillna(False).astype(bool).values
    t["targeted"] = cl.targeted.reindex(t.bkey).fillna(False).astype(bool).values
    s = t[t.software]
    rows = []
    for lab, x in [("targeted", s[s.targeted]), ("other software", s[~s.targeted])]:
        rows.append(dict(group=lab, borrowers=len(x), mean_fund_change=x.d_traded.mean(), median_fund_change=x.d_traded.median(),
                         se=x.d_traded.std() / np.sqrt(len(x)) if len(x) > 1 else np.nan))
    a, b = s[s.targeted].d_traded, s[~s.targeted].d_traded
    rows.append(dict(group="targeted minus other", borrowers=len(s), mean_fund_change=a.mean() - b.mean(),
                     median_fund_change=a.median() - b.median(), se=np.sqrt(a.var() / len(a) + b.var() / len(b))))
    pr = pd.read_csv(OUT / "peer_returns.csv", index_col=0)
    em = pd.read_csv(ROOT / "data/exposure_map.csv")
    cats = sorted(set(em.category))
    tg = cl[cl.targeted.fillna(False).astype(bool)].category.value_counts()
    eq_cats = [c for c in cats if c in pr.index]
    rows.append(dict(group="peer equity: mean of category baskets", borrowers=len(eq_cats), mean_fund_change=100 * pr.loc[eq_cats, "2026Q1"].mean(),
                     median_fund_change=100 * pr.loc[eq_cats, "2026Q1"].median(), se=np.nan))
    w = tg.reindex(eq_cats).fillna(0)
    rows.append(dict(group="peer equity: baskets weighted by targeted BDC borrowers", borrowers=int(w.sum()),
                     mean_fund_change=100 * np.average(pr.loc[eq_cats, "2026Q1"], weights=w) if w.sum() else np.nan, median_fund_change=np.nan, se=np.nan))
    rows.append(dict(group="IGV", borrowers=np.nan, mean_fund_change=100 * pr.loc["IGV", "2026Q1"], median_fund_change=np.nan, se=np.nan))
    rv = pd.DataFrame(rows)
    rv.round(4).to_csv(OUT / "r2_targeted.csv", index=False)
    log(rv.round(2).to_string(index=False))
    log("Fund-price rows: cents per dollar of par, per borrower, 2025Q4 to 2026Q1; equity rows: percent.")


# ----------------------------------------------------------------------------- (m) counts
def counts(j):
    log("\n## (m) Cell counts for the comparability table\n")
    rows = []
    for sw in [1, 0]:
        for q in [1, 0]:
            s = j[(j.sw == sw) & (j.q == q)]
            rows.append(dict(sector="software" if sw else "non-software", group="quoted" if q else "unquoted", units=len(s),
                             below97_pct=100 * (s.mark_0 < 97).mean(), between97_98=int(((s.mark_0 >= 97) & (s.mark_0 < 98)).sum()),
                             no_spread=int(s.spread_bp.isna().sum())))
    rv = pd.DataFrame(rows)
    rv.round(3).to_csv(OUT / "r2_counts.csv", index=False)
    log(rv.round(1).to_string(index=False))


# ----------------------------------------------------------------------------- (o) who are the matched unquoted loans?
def matched_diag(j=None, reps=1000):
    """Are the unquoted software units chosen by the nearest-neighbour match loans with a market price that our 14-fund name
    match misses? Checks each against (1) any of the 41 bank-loan funds at any report date from December 2024 (the 'wide'
    quote definition), (2) interval-fund N-PORT level tags at 2025Q4, and re-estimates the matched ratio without the units
    that are quoted under the wide definition."""
    from build_panel import clean_name, name_key
    from interval_levels import holdings
    log("\n## (o) The unquoted software units chosen by the nearest-neighbour match\n")
    if j is None:
        fl, d, tc, qkeys = lp.build()
        j = add_covariates(fl, q1_frame(fl, qkeys[BASE]))
    allf = pd.read_csv(ROOT / "data/nport_loans.csv.gz", usecols=["name", "rep_date"], low_memory=False)
    allf = allf[allf.rep_date >= "2024-12-01"]
    anyk = set(allf.name.fillna("").map(clean_name).map(name_key)) - {""}
    dh, _ = holdings()
    dh["dist"] = (pd.to_datetime(dh.rep_date) - pd.Timestamp(BASE)).dt.days.abs()
    win = dh[dh.rep_date.between("2025-10-01", "2026-01-31")]
    best = win.groupby("series_id").apply(lambda g: g[g.dist == g.dist.min()].rep_date.iloc[0])
    h4 = win[win.rep_date.values == best.reindex(win.series_id).values]
    tag = h4.groupby("bkey").lvl.agg(lambda s_: "L2" if (s_ <= 2).any() else ("L3" if (s_ == 3).all() else "other"))
    x = j.copy()
    x["lpar"] = np.log(x.par)
    x = x.reset_index(drop=True)
    x["wide"] = x.bkey.isin(anyk)
    x["tag"] = x.bkey.map(tag).fillna("not held")
    rows = []
    for k in [1, 3]:
        w, _, _ = nn_weights(x, k)
        m = x[(x.sw == 1) & (x.q == 0) & (w > 0)]
        wm = w[m.index]
        rows.append(dict(match=f"nn{k}", units=len(m), weight=wm.sum(), wide_quoted_pct=100 * np.average(m.wide, weights=wm),
                         interval_L2_pct=100 * np.average(m.tag == "L2", weights=wm), interval_L3_pct=100 * np.average(m.tag == "L3", weights=wm),
                         interval_not_held_pct=100 * np.average(m.tag == "not held", weights=wm),
                         top_bdcs=", ".join(f"{t} {v:.0f}" for t, v in wm.groupby(m.ticker).sum().sort_values(ascending=False).head(4).items())))
    allu = x[(x.sw == 1) & (x.q == 0)]
    rows.append(dict(match="all unquoted software", units=len(allu), weight=len(allu), wide_quoted_pct=100 * allu.wide.mean(),
                     interval_L2_pct=100 * (allu.tag == "L2").mean(), interval_L3_pct=100 * (allu.tag == "L3").mean(),
                     interval_not_held_pct=100 * (allu.tag == "not held").mean(), top_bdcs=""))
    rv = pd.DataFrame(rows)
    # matched ratio after dropping unquoted units quoted under the wide definition
    xx = x[~((x.sw == 1) & (x.q == 0) & x.wide)].reset_index(drop=True)
    out = []
    for k in [1, 3]:
        def est(s_, k=k):
            s_ = s_.reset_index(drop=True)
            w, _, _ = nn_weights(s_, k)
            s_ = s_.assign(w=w.values)
            s_ = s_[s_.w > 0]
            return lp.ratio_spec(s_, "w")
        bu, bq = est(xx)
        bs = lp.boot_clusters(xx, "bkey", reps, lambda s_: (lambda a: a[0] / a[1] if a[1] != 0 else np.nan)(est(s_)))
        out.append(dict(match=f"nn{k}, unquoted units quoted under the wide definition dropped", unquoted=-bu, quoted=-bq, ratio=bu / bq,
                        lo=np.nanpercentile(bs, 2.5), hi=np.nanpercentile(bs, 97.5)))
    # outliers: one matched unit (GSBD, ai titan parent) fell 82 cents; matched weights magnify single loans, so re-estimate
    # with mark changes winsorized at the 1st and 99th percentiles of all 2026Q1 units, and with that unit dropped
    lo_, hi_ = x.dmark.quantile([0.01, 0.99])
    for lab, xv in [("winsorized at 1st/99th pct of all units", x.assign(dmark=x.dmark.clip(lo_, hi_))),
                    ("ai titan parent dropped", x[x.bkey != "ai titan parent"])]:
        xv = xv.reset_index(drop=True)
        for k in [1, 3, 5]:
            def est(s_, k=k):
                s_ = s_.reset_index(drop=True)
                w, _, _ = nn_weights(s_, k)
                s_ = s_.assign(w=w.values)
                s_ = s_[s_.w > 0]
                return lp.ratio_spec(s_, "w")
            bu, bq = est(xv)
            bs = lp.boot_clusters(xv, "bkey", reps, lambda s_: (lambda a: a[0] / a[1] if a[1] != 0 else np.nan)(est(s_)))
            out.append(dict(match=f"nn{k}, {lab}", unquoted=-bu, quoted=-bq, ratio=bu / bq, lo=np.nanpercentile(bs, 2.5), hi=np.nanpercentile(bs, 97.5)))
        if lab.startswith("winsor"):
            bu, bq = lp.ratio_spec(xv)
            out.append(dict(match=f"no matching (headline sample), {lab}", unquoted=-bu, quoted=-bq, ratio=bu / bq, lo=np.nan, hi=np.nan))
            def est_c(s_):
                s_ = s_.reset_index(drop=True)
                wc, _, _ = cem_weights(s_)
                s_ = s_.assign(w=wc.values)
                s_ = s_[s_.w > 0]
                return lp.ratio_spec(s_, "w")
            bu, bq = est_c(xv)
            bs = lp.boot_clusters(xv, "bkey", reps, lambda s_: (lambda a: a[0] / a[1] if a[1] != 0 else np.nan)(est_c(s_)))
            out.append(dict(match=f"cem, {lab}", unquoted=-bu, quoted=-bq, ratio=bu / bq, lo=np.nanpercentile(bs, 2.5), hi=np.nanpercentile(bs, 97.5)))
    log(f"Winsorizing bounds for mark changes: {lo_:.2f} to {hi_:.2f} cents.")
    ro = pd.DataFrame(out)
    rv.round(3).to_csv(OUT / "r2_matched_diag.csv", index=False)
    ro.round(4).to_csv(OUT / "r2_matched_nowide.csv", index=False)
    log(rv.round(1).to_string(index=False))
    log(ro.round(3).to_string(index=False))
    w, _, _ = nn_weights(x, 1)
    m = x[(x.sw == 1) & (x.q == 0) & (w > 0)].assign(w=w[(x.sw == 1) & (x.q == 0) & (w > 0)])
    log("\nNN1-matched unquoted units with the largest weights:")
    log(m.sort_values("w", ascending=False).head(15)[["ticker", "bkey", "spread_bp", "mark_0", "dmark", "wide", "tag", "w"]].round(2).to_string(index=False))


# ----------------------------------------------------------------------------- (n) new-issue slope, leave one quarter out
def mech_loo():
    log("\n## (n) Unquoted marks on the private-spread prediction (D = 3): leave one quarter out\n")
    ag = pd.read_csv(OUT / "long_aggregate.csv")
    s = pd.read_csv(OUT / "rv_mechanism_series.csv")
    ns = s[s.group == "non_software"].set_index("period")
    ag["pred"] = -3 * ns.d_spread_bp.reindex(ag.t).values / 100
    a = ag.dropna(subset=["pred"]).reset_index(drop=True)
    f = lambda z: np.polyfit(z.pred, z.mark_unquoted, 1)[0]  # noqa: E731
    rows = [dict(dropped="none", slope=f(a))] + [dict(dropped=a.window[i], slope=f(a.drop(i))) for i in range(len(a))]
    rv = pd.DataFrame(rows)
    rv.round(4).to_csv(OUT / "r2_mech_loo.csv", index=False)
    log(rv.round(3).to_string(index=False))
    log(f"Leave-one-out range {rv.slope[1:].min():.2f} to {rv.slope[1:].max():.2f}. Duration: at D = 2.5 the full-sample "
        f"slope is {f(a) * 3 / 2.5:.2f}, at D = 3.8 {f(a) * 3 / 3.8:.2f} (the prediction scales with D, so the slope scales with 1/D).")


def main():
    if len(sys.argv) > 1:          # run selected sections only, e.g. python3 code/review2_tests.py mech_loo
        fl, d, tc, qkeys = lp.build()
        j = add_covariates(fl, q1_frame(fl, qkeys[BASE]))
        for name in sys.argv[1:]:
            fn = globals()[name]
            fn(j) if name in ("strat_ri", "matched", "software_only", "twoway", "general_vs_software", "counts") else fn()
        with open(OUT / "r2_results.md", "a") as fh:      # append the rerun sections
            fh.write("\n".join(LOG) + "\n")
        return
    log("# Review analyses, 2026-12-08 (generated by review2_tests.py)\n")
    fl, d, tc, qkeys = lp.build()
    j = q1_frame(fl, qkeys[BASE])
    j = add_covariates(fl, j)
    counts(j)
    general_vs_software(j)
    software_only(j)
    twoway(j)
    targeted(tc)
    merton_ltv()
    level_gaps()
    attrition(fl, qkeys)
    transfer_net()
    bdc_returns(fl, qkeys)
    crossbdc(qkeys)
    matched(j)
    strat_ri(j)
    mech_loo()
    matched_diag(j)
    (OUT / "r2_results.md").write_text("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
