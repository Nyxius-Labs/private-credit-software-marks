"""Long panel, 2022Q3-2026Q3: pre-trends, general pass-through of quoted loan prices into unquoted marks, lags,
reweighted comparisons, same-borrower tranches, BDC heterogeneity, later outcomes and inference for the headline ratio.

Run from the repo root: python3 code/long_panel.py   (offline; needs data/positions.csv.gz, data/borrower_class.csv,
data/nport_loans.csv.gz, data/bdc_chars.csv)
Outputs: output/long_results.md and output/long_*.csv, figures/long_*.png

Definitions (same as benchmark_traded.py unless stated)
- Unit: BDC x borrower first-lien position, mark = 100 x fair value / par.
- Quoted at date p: the borrower's name key matches a loan that one of the 14 calendar-quarter bank-loan funds prices at p.
- Fund price change of a borrower over a window: par-weighted change of the same fund's same loan.
- Industry quoted index I(k, w): equal-weighted mean fund price change over window w of the quoted BDC borrowers in
  industry k (changes clipped to [-30, +15] cents), computed only when at least 5 borrowers are quoted.
  For a quoted borrower's own regression the index leaves the borrower out.
- Pass-through regressions: change in mark on I(k, w) and its three lags, with BDC x window fixed effects (so only
  differences across industries within a BDC and quarter count), SE clustered by borrower.
"""
import pathlib, sys, warnings
import numpy as np
import pandas as pd
from scipy.optimize import minimize
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from analysis import load_units, BASE, EXTENSION  # noqa: E402
from benchmark_traded import fund_loans  # noqa: E402
from fetch_sec import PERIODS as PL  # noqa: E402

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT, FIG = ROOT / "output", ROOT / "figures"
PF = ["2022-03-31", "2022-06-30"] + PL          # fund prices start two quarters before the BDC tags, for lags
QL = {p: f"{p[:4]}Q{(int(p[5:7]) - 1) // 3 + 1}" for p in PF}
Q1 = "2026-03-31"
LAGS = 4
MIN_Q = 5
RNG = np.random.default_rng(12345)
LOG = []


def log(s=""):
    print(s)
    LOG.append(str(s))


# ----------------------------------------------------------------------------- fast fixed-effects OLS
def fe_ols(df, y, xs, fe, cl, w=None):
    """OLS of y on xs absorbing fixed effects `fe` (column name), cluster-robust (CR1) by `cl`. Optional weights."""
    df = df.dropna(subset=[y] + xs)
    cols = [y] + xs
    ww = np.ones(len(df)) if w is None else df[w].values.astype(float)
    W = pd.Series(ww, index=df.index)
    g = df[fe]
    sw = W.groupby(g).transform("sum")
    m = df[cols].mul(W, axis=0).groupby(g).transform("sum").div(sw, axis=0)
    dm = df[cols] - m
    X, Y = dm[xs].values, dm[y].values
    XtX = X.T @ (X * ww[:, None])
    inv = np.linalg.pinv(XtX)
    b = inv @ (X.T @ (ww * Y))
    e = Y - X @ b
    S = pd.DataFrame(X * (ww * e)[:, None]).groupby(df[cl].values).sum().values
    G, N, K = len(S), len(df), len(xs) + g.nunique()
    V = inv @ (S.T @ S) @ inv * G / (G - 1) * (N - 1) / max(N - K, 1)
    return dict(b=dict(zip(xs, b)), se=dict(zip(xs, np.sqrt(np.diag(V)))), V=V, n=N, clusters=G, xs=xs, resid=e, fitted=Y - e,
                X=X, inv=inv, w=ww, idx=df.index)


def fast_b(df, y, xs, fe, w=None):
    cols = [y] + xs
    if w is None:
        dm = df[cols] - df.groupby(fe)[cols].transform("mean")
        ww = np.ones(len(df))
    else:
        ww = df[w].values
        W = pd.Series(ww, index=df.index)
        dm = df[cols] - df[cols].mul(W, axis=0).groupby(df[fe]).transform("sum").div(W.groupby(df[fe]).transform("sum"), axis=0)
    X, Y = dm[xs].values, dm[y].values
    return np.linalg.lstsq(X * np.sqrt(ww)[:, None], Y * np.sqrt(ww), rcond=None)[0]


def ratio_spec(j, w=None):
    """dmark ~ sw + q + sw_q | BDC FE: software effect among unquoted (b_sw) and quoted (b_sw + b_swq) loans."""
    b = fast_b(j, "dmark", ["sw", "q", "sw_q"], "ticker", w)
    return b[0], b[0] + b[2]


def boot_clusters(j, cl, reps, fn):
    """Cluster bootstrap: draw clusters with replacement; a cluster drawn twice counts as two clusters."""
    j = j.reset_index(drop=True)
    codes, keys = pd.factorize(j[cl])
    rows = [np.flatnonzero(codes == k) for k in range(len(keys))]
    out = []
    for _ in range(reps):
        pick = RNG.integers(0, len(keys), len(keys))
        idx = np.concatenate([rows[k] for k in pick])
        s = j.iloc[idx].reset_index(drop=True)
        s[cl] = np.repeat(np.arange(len(pick)), [len(rows[k]) for k in pick])
        try:
            out.append(fn(s))
        except Exception:  # noqa: BLE001
            pass
    if len(out) < reps:
        log(f"  [bootstrap on {cl}: {reps - len(out)} of {reps} draws failed and were dropped]")
    return np.array(out)


# ----------------------------------------------------------------------------- data
def build():
    u = load_units(None)
    b = pd.read_csv(ROOT / "data/borrower_class.csv", index_col=0)
    u["industry"] = b.industry.reindex(u.bkey).values
    fl = u[u.lien == "first_lien"].copy()
    fl["software"] = fl.software.fillna(False).astype(bool)
    d = fund_loans(PF, quiet=True)
    # borrower x consecutive window: same fund, same loan
    rows = []
    for s, t in zip(PF[:-1], PF[1:]):
        a = d[d.rep_date == s][["fund", "tranche", "bkey", "price", "balance"]]
        c = d[d.rep_date == t][["fund", "tranche", "price"]]
        m = a.merge(c, on=["fund", "tranche"], suffixes=("_s", "_t"))
        m["dp"] = m.price_t - m.price_s
        m["wdp"] = m.dp * m.balance
        m["wps"] = m.price_s * m.balance
        g = m.groupby("bkey").agg(wdp=("wdp", "sum"), wps=("wps", "sum"), bal=("balance", "sum"))
        g["d_traded"] = g.wdp / g.bal
        g["p_s"] = g.wps / g.bal
        g["s"], g["t"] = s, t
        rows.append(g[["d_traded", "p_s", "s", "t"]].reset_index())
    tc = pd.concat(rows, ignore_index=True)
    qkeys = {p: set(d[d.rep_date == p].bkey) for p in PF}
    return fl, d, tc, qkeys


def consecutive_units(fl, qkeys, tc):
    """Unit x consecutive window changes, 2022Q3 -> 2026Q3."""
    out = []
    for s, t in zip(PL[:-1], PL[1:]):
        a = fl[fl.period == s][["ticker", "bkey", "mark", "par", "fv", "software", "industry", "pik"]]
        c = fl[fl.period == t][["ticker", "bkey", "mark", "pik"]]
        m = a.merge(c, on=["ticker", "bkey"], suffixes=("_s", "_t"))
        m["dmark"] = m.mark_t - m.mark_s
        m["s"], m["t"] = s, t
        m["q"] = m.bkey.isin(qkeys[s]).astype(int)
        out.append(m)
    w = pd.concat(out, ignore_index=True)
    w = w.merge(tc, on=["bkey", "s", "t"], how="left")
    w["sw"] = w.software.astype(int)
    w["bw"] = w.ticker + "|" + w.t
    return w


def main():
    log("# Long panel, 2022Q3-2026Q3 (generated by long_panel.py)\n")
    fl, d, tc, qkeys = build()
    cov = pd.read_csv(OUT / "coverage.csv")
    cov = cov[~cov.ticker.isin(EXTENSION)]
    cq = cov.groupby("period").agg(bdcs=("ticker", "nunique"), positions=("n_positions", "sum"), fv_bn=("fv_bn", "sum"))
    cq["fl_units"] = fl.groupby("period").size()
    cq["fund_funds"] = d.groupby("rep_date").fund.nunique().reindex(cq.index)
    cq["fund_borrowers"] = d.groupby("rep_date").bkey.nunique().reindex(cq.index)
    cq.index = [QL[p] for p in cq.index]
    cq.round(1).to_csv(OUT / "long_coverage.csv")
    log("## Coverage\n")
    log(cq.round(1).to_string())
    log(f"\nFund report dates used: {QL[PF[0]]} to {QL[PF[-1]]}; funds per date {d.groupby('rep_date').fund.nunique().min()} to "
        f"{d.groupby('rep_date').fund.nunique().max()}.")

    # ------------------------------------------------------------------ 1. long event study relative to 2025Q4
    log("\n## 1. Software minus non-software, change relative to 2025Q4, quoted and unquoted loans in the same BDC\n")
    log("Quoted = fund price at 2025Q4. For quarters before 2025Q4 the change runs from that quarter to 2025Q4, so a pre-trend shows "
        "up as a non-zero coefficient. BDC FE, SE clustered by borrower.")
    b0 = fl[fl.period == BASE].set_index(["ticker", "bkey"])[["mark", "par"]]
    ev = []
    for p in PL:
        if p == BASE:
            continue
        cur = fl[fl.period == p].set_index(["ticker", "bkey"])
        j = cur[["mark", "software", "par"]].join(b0, rsuffix="_0", how="inner").reset_index()
        j["dmark"] = (j.mark - j.mark_0) if p > BASE else (j.mark_0 - j.mark)
        j["q"] = j.bkey.isin(qkeys[BASE]).astype(int)
        j["sw"] = j.software.astype(int)
        j["sw_q"] = j.sw * j.q
        j["uq_sw"] = (1 - j.q) * j.sw
        r = fe_ols(j, "dmark", ["uq_sw", "sw_q", "q"], "ticker", "bkey")
        ev.append(dict(quarter=QL[p], p=p, n=r["n"], n_sw_q=int(j.sw_q.sum()), b_unquoted=r["b"]["uq_sw"], se_unquoted=r["se"]["uq_sw"],
                       b_quoted=r["b"]["sw_q"], se_quoted=r["se"]["sw_q"]))
    ev = pd.DataFrame(ev)
    ev.round(6).to_csv(OUT / "long_event.csv", index=False)
    log(ev.drop(columns="p").round(2).to_string(index=False))
    pre = ev[ev.p < BASE]
    log(f"\nPre-shock quarters ({len(pre)}): largest |unquoted| {pre.b_unquoted.abs().max():.2f}, largest |quoted| {pre.b_quoted.abs().max():.2f} cents.")

    # consecutive windows: software effect per quarter, unquoted / quoted marks and fund prices
    w = consecutive_units(fl, qkeys, tc)
    cw = []
    for t, x in w.groupby("t"):
        x = x.copy()
        x["sw_q"] = x.sw * x.q
        x["uq_sw"] = (1 - x.q) * x.sw
        r = fe_ols(x, "dmark", ["uq_sw", "sw_q", "q"], "ticker", "bkey")
        xp = x[x.q.astype(bool) & x.d_traded.notna()]
        rp = fe_ols(xp.assign(d=xp.d_traded.clip(-30, 15)), "d", ["sw"], "ticker", "bkey") if xp.sw.sum() >= 5 else None
        cw.append(dict(window=f"{QL[x.s.iloc[0]]}-{QL[t]}", t=t, b_unquoted=r["b"]["uq_sw"], se_unquoted=r["se"]["uq_sw"],
                       b_quoted=r["b"]["sw_q"], se_quoted=r["se"]["sw_q"],
                       b_fund=rp["b"]["sw"] if rp else np.nan, se_fund=rp["se"]["sw"] if rp else np.nan, n=r["n"]))
    cw = pd.DataFrame(cw)
    cw["cum_unquoted"] = cw.b_unquoted.cumsum()
    cw["cum_quoted"] = cw.b_quoted.cumsum()
    cw["cum_fund"] = cw.b_fund.fillna(0).cumsum()
    cw.round(6).to_csv(OUT / "long_windows.csv", index=False)
    log("\nConsecutive quarters: software minus non-software change in the quarter (BDC FE); fund = same comparison for fund prices of quoted borrowers.")
    log(cw.drop(columns="t").round(2).to_string(index=False))

    # ------------------------------------------------------------------ 2. aggregate moves, non-software
    log("\n## 2. Market-wide moves: quoted fund prices against quoted and unquoted BDC marks, non-software first lien\n")
    ag = []
    for t, x in w[~w.software].groupby("t"):
        xq, xu = x[x.q == 1], x[x.q == 0]
        xqp = xq[xq.d_traded.notna()]
        ag.append(dict(window=f"{QL[x.s.iloc[0]]}-{QL[t]}", t=t, fund_quoted=np.average(xqp.d_traded.clip(-30, 15), weights=xqp.par),
                       mark_quoted=np.average(xqp.dmark, weights=xqp.par), mark_unquoted=np.average(xu.dmark, weights=xu.par),
                       n_quoted=len(xq), n_unquoted=len(xu)))
    ag = pd.DataFrame(ag)
    for c in ["fund_quoted", "mark_quoted", "mark_unquoted"]:
        ag["cum_" + c] = ag[c].cumsum()
    # fund price moves before the BDC tags begin (2022Q1 -> 2022Q3), for context
    early = tc[(tc.t <= PL[0])]
    early_mean = early.groupby("t").d_traded.apply(lambda s: s.clip(-30, 15).mean())
    ag.round(6).to_csv(OUT / "long_aggregate.csv", index=False)
    log(ag.drop(columns="t").round(2).to_string(index=False))
    log("\nFund price change of BDC-held borrowers before the XBRL tags start (equal-weighted): " +
        "; ".join(f"to {QL[k]} {v:+.2f}" for k, v in early_mean.items()))
    xx = ag.fund_quoted.values
    for c in ["mark_quoted", "mark_unquoted"]:
        yy = ag[c].values
        bb = np.polyfit(xx, yy, 1)[0]
        log(f"- Time-series slope of {c} on fund price change across {len(ag)} quarters: {bb:.2f}")
    # slopes of quarterly mark changes on the fund price change of the same quarter and the one before, and their ratio
    ag["fund_lag"] = ag.fund_quoted.shift(1)
    ag.loc[0, "fund_lag"] = tc[(tc.t == PL[0])].d_traded.clip(-30, 15).mean()   # 2022Q2-Q3 fund change, from the earlier reports

    def mw(a):
        X = np.column_stack([np.ones(len(a)), a.fund_quoted, a.fund_lag])
        bu = np.linalg.lstsq(X, a.mark_unquoted.values, rcond=None)[0]
        bq = np.linalg.lstsq(X, a.mark_quoted.values, rcond=None)[0]
        b1u = np.polyfit(a.fund_quoted, a.mark_unquoted, 1)[0]
        b1q = np.polyfit(a.fund_quoted, a.mark_quoted, 1)[0]
        return [b1u, b1q, b1u / b1q, bu[1], bu[2], bq[1], bq[2], (bu[1] + bu[2]) / (bq[1] + bq[2])]
    mres = []
    for lab, a in [("all 16 quarters", ag), ("without 2026Q1", ag[ag.t != Q1]), ("before 2026", ag[ag.t <= BASE])]:
        a = a.reset_index(drop=True)
        est = mw(a)
        bs = np.array([mw(a.iloc[RNG.integers(0, len(a), len(a))]) for _ in range(2000)])
        mres.append(dict(sample=lab, quarters=len(a), slope_unquoted=est[0], slope_quoted=est[1], ratio=est[2],
                         ratio_lo=np.nanpercentile(bs[:, 2], 2.5), ratio_hi=np.nanpercentile(bs[:, 2], 97.5),
                         unq_same=est[3], unq_lag=est[4], q_same=est[5], q_lag=est[6], ratio_two_q=est[7],
                         ratio_two_q_lo=np.nanpercentile(bs[:, 7], 2.5), ratio_two_q_hi=np.nanpercentile(bs[:, 7], 97.5)))
    mres = pd.DataFrame(mres)
    mres.round(6).to_csv(OUT / "long_marketwide.csv", index=False)
    log("\nQuarterly slopes of mark changes on the fund price change (non-software), and their ratio, 95% interval from 2,000 "
        "draws of quarters; the two-quarter version adds the previous quarter's fund change:")
    log(mres.round(2).to_string(index=False))

    # ------------------------------------------------------------------ 3. industry pass-through with lags
    log("\n## 3. Pass-through of industry quoted-price moves into marks, with lags\n")
    bw = fl.drop_duplicates(["bkey"]).set_index("bkey").industry
    held = fl.groupby("period").bkey.apply(set)
    ti = tc.copy()
    ti["industry"] = bw.reindex(ti.bkey).values
    ti = ti[ti.industry.notna() & (ti.industry != "other")]
    ti = ti[[k in held.get(s, held.iloc[0]) if s in held.index else True for k, s in zip(ti.bkey, ti.s)]]
    ti["dc"] = ti.d_traded.clip(-30, 15)
    ix = ti.groupby(["industry", "t"]).agg(I=("dc", "mean"), nI=("dc", "size"), sI=("dc", "sum")).reset_index()
    ix.loc[ix.nI < MIN_Q, "I"] = np.nan
    ix.round(6).to_csv(OUT / "long_industry_index.csv", index=False)
    tpos = {p: i for i, p in enumerate(PF)}
    ixd = {(k, t): (I, n, s) for k, t, I, n, s in zip(ix.industry, ix.t, ix.I, ix.nI, ix.sI)}
    own = {(k, t): v for k, t, v in zip(ti.bkey, ti.t, ti.dc)}

    def lagged(row_ind, t, bkey, loo):
        vals = []
        for L in range(LAGS):
            tt = PF[tpos[t] - L]
            I, n, s = ixd.get((row_ind, tt), (np.nan, 0, 0))
            if loo and (bkey, tt) in own and n - 1 >= MIN_Q - 1 and not np.isnan(I):
                I = (s - own[(bkey, tt)]) / (n - 1)
            vals.append(I)
        return vals

    pw = w[w.industry.notna() & (w.industry != "other")].copy()
    L = np.array([lagged(k, t, b, bool(q)) for k, t, b, q in zip(pw.industry, pw.t, pw.bkey, pw.q)])
    xs = [f"I{l}" for l in range(LAGS)]
    for l in range(LAGS):
        pw[xs[l]] = L[:, l]
    pw["cell"] = pw.industry + "|" + pw.t
    pw = pw.dropna(subset=xs)
    pw.to_csv(OUT / "long_passthrough_panel.csv.gz", index=False, compression="gzip", float_format="%.4f")
    samples = [("all quarters, all industries", pw),
               ("before 2026 (no AI shock)", pw[pw.t <= BASE]),
               ("non-software industries, all quarters", pw[pw.industry != "software"]),
               ("non-software, before 2026", pw[(pw.industry != "software") & (pw.t <= BASE)])]
    pt = []
    for lab, x in samples:
        for qlab, xq in [("unquoted", x[x.q == 0]), ("quoted", x[x.q == 1])]:
            for cl in ["bkey", "cell"]:
                r = fe_ols(xq, "dmark", xs, "bw", cl)
                cum = np.cumsum([r["b"][v] for v in xs])
                Vc = [np.sqrt(np.ones(k + 1) @ r["V"][:k + 1, :k + 1] @ np.ones(k + 1)) for k in range(LAGS)]
                pt.append(dict(sample=lab, group=qlab, cluster=cl, n=r["n"], clusters=r["clusters"],
                               **{f"b{l}": r["b"][xs[l]] for l in range(LAGS)}, **{f"se{l}": r["se"][xs[l]] for l in range(LAGS)},
                               **{f"cum{l}": cum[l] for l in range(LAGS)}, **{f"cumse{l}": Vc[l] for l in range(LAGS)}))
    pt = pd.DataFrame(pt)
    pt.round(6).to_csv(OUT / "long_passthrough.csv", index=False)
    log(f"Industry cells with at least {MIN_Q} quoted borrowers: {ix.I.notna().sum()} of {len(ix)}. Panel: {len(pw):,} unit-quarters.")
    log(pt[pt.cluster == "bkey"].drop(columns="cluster").round(3).to_string(index=False))

    # ratio of unquoted to quoted pass-through, with a borrower bootstrap (both regressions resampled together)
    def pt_ratio(x):
        bu = fast_b(x[x.q == 0], "dmark", xs, "bw")
        bq = fast_b(x[x.q == 1], "dmark", xs, "bw")
        return [bu[0] / bq[0], bu.sum() / bq.sum(), bu[0], bq[0], bu.sum(), bq.sum()]
    pr = []
    for lab, x in samples:
        est = pt_ratio(x)
        bs = boot_clusters(x[["bkey", "bw", "q", "dmark"] + xs], "bkey", 200, pt_ratio)
        bc = boot_clusters(x[["cell", "bw", "q", "dmark"] + xs], "cell", 200, pt_ratio)
        pr.append(dict(sample=lab, ratio_contemp=est[0], lo_contemp=np.percentile(bs[:, 0], 2.5), hi_contemp=np.percentile(bs[:, 0], 97.5),
                       ratio_cum=est[1], lo_cum=np.percentile(bs[:, 1], 2.5), hi_cum=np.percentile(bs[:, 1], 97.5),
                       lo_cum_cell=np.percentile(bc[:, 1], 2.5), hi_cum_cell=np.percentile(bc[:, 1], 97.5),
                       b0_u=est[2], b0_q=est[3], cum_u=est[4], cum_q=est[5]))
    pr = pd.DataFrame(pr)
    pr.round(6).to_csv(OUT / "long_passthrough_ratio.csv", index=False)
    log("\nRatio of unquoted to quoted pass-through (contemporaneous, and cumulative over the quarter and three lags), "
        "95% interval from 200 borrower-cluster draws (and from 200 industry-quarter-cell draws for the cumulative ratio):")
    log(pr.round(2).to_string(index=False))

    # ------------------------------------------------------------------ 4. headline ratio: inference
    log("\n## 4. Headline ratio, 2026Q1: inference\n")
    cur = fl[fl.period == Q1].set_index(["ticker", "bkey"])
    j = cur[["mark", "software"]].join(b0, rsuffix="_0", how="inner").reset_index()
    j["dmark"] = j.mark - j.mark_0
    j["q"] = j.bkey.isin(qkeys[BASE]).astype(int)
    j["sw"] = j.software.astype(int)
    j["sw_q"] = j.sw * j.q
    bu, bq = ratio_spec(j)
    rat = bu / bq
    rb = boot_clusters(j, "bkey", 2000, lambda s: (lambda a: a[0] / a[1])(ratio_spec(s)))
    # a BDC drawn twice gets its own fixed effect (the resampled cluster id replaces the ticker)
    rt = boot_clusters(j.assign(bdc=j.ticker), "bdc", 4999, lambda s: (lambda a: a[0] / a[1])(ratio_spec(s.assign(ticker=s.bdc.astype(str)))))
    # wild cluster bootstrap by BDC (Webb six-point weights), unrestricted residuals
    r = fe_ols(j, "dmark", ["sw", "q", "sw_q"], "ticker", "bkey")
    tick = j.loc[r["idx"], "ticker"].values
    ut = np.unique(tick)
    webb = np.array([-np.sqrt(1.5), -1, -np.sqrt(.5), np.sqrt(.5), 1, np.sqrt(1.5)])
    Xw, inv = r["X"], r["inv"]
    wild = []
    for _ in range(1999):
        v = dict(zip(ut, RNG.choice(webb, len(ut))))
        ys = r["fitted"] + r["resid"] * np.array([v[t] for t in tick])
        bb = inv @ (Xw.T @ ys)
        wild.append(bb[0] / (bb[0] + bb[2]))
    wild = np.array(wild)
    # pooled 2026Q1-Q3 (stacked, unit clusters by borrower)
    st = []
    for p in ["2026-03-31", "2026-06-30", "2026-09-30"]:
        c = fl[fl.period == p].set_index(["ticker", "bkey"])
        x = c[["mark", "software"]].join(b0, rsuffix="_0", how="inner").reset_index()
        x["dmark"] = x.mark - x.mark_0
        x["q"] = x.bkey.isin(qkeys[BASE]).astype(int); x["sw"] = x.software.astype(int); x["sw_q"] = x.sw * x.q
        x["ticker"] = x.ticker + "|" + p
        st.append(x)
    st = pd.concat(st, ignore_index=True)
    su, sq = ratio_spec(st)
    sb = boot_clusters(st, "bkey", 1000, lambda s: (lambda a: a[0] / a[1])(ratio_spec(s)))
    inf = pd.DataFrame([
        dict(method="borrower-cluster bootstrap (2,000 draws)", ratio=rat, lo=np.percentile(rb, 2.5), hi=np.percentile(rb, 97.5)),
        dict(method="BDC-cluster bootstrap (4,999 draws)", ratio=rat, lo=np.percentile(rt, 2.5), hi=np.percentile(rt, 97.5)),
        dict(method="wild cluster bootstrap by BDC, Webb weights (1,999 draws)", ratio=rat, lo=np.percentile(wild, 2.5), hi=np.percentile(wild, 97.5)),
        dict(method="2026Q1-Q3 pooled, borrower-cluster bootstrap (1,000 draws)", ratio=su / sq, lo=np.percentile(sb, 2.5), hi=np.percentile(sb, 97.5))])
    inf["b_unquoted"] = [bu, bu, bu, su]
    inf["b_quoted"] = [bq, bq, bq, sq]
    inf.round(6).to_csv(OUT / "long_inference.csv", index=False)
    log(inf.round(3).to_string(index=False))

    # ------------------------------------------------------------------ 5. reweighted comparison (entropy balancing)
    log("\n## 5. Quoted and unquoted loans made comparable on observables, 2026Q1\n")
    pos = pd.read_csv(ROOT / "data/positions.csv.gz", usecols=["ticker", "period", "bkey", "lien", "par", "spread", "pik_rate", "usd_par"], low_memory=False)
    pos = pos[(pos.period == BASE) & (pos.lien == "first_lien") & pos.usd_par]
    pos["sp_w"] = pos.spread.where(pos.spread.between(0.005, 0.2)) * pos.par
    pos["sp_par"] = pos.par.where(pos.spread.between(0.005, 0.2))
    ps = pos.groupby(["ticker", "bkey"]).agg(sp_w=("sp_w", "sum"), sp_par=("sp_par", "sum"))
    ps["spread_bp"] = 1e4 * ps.sp_w / ps.sp_par
    first = fl.groupby(["ticker", "bkey"]).period.min()
    nh = fl[fl.period == BASE].groupby("bkey").ticker.nunique()
    pik0 = fl[fl.period == BASE].set_index(["ticker", "bkey"]).pik
    j = j.join(ps.spread_bp, on=["ticker", "bkey"]).join(first.rename("first"), on=["ticker", "bkey"])
    j = j.join(pik0.rename("pik0"), on=["ticker", "bkey"])
    j["log_par"] = np.log(j.par)
    j["age_q"] = [(pd.Period(BASE, "Q") - pd.Period(f, "Q")).n for f in j["first"]]
    j["n_holders"] = j.bkey.map(nh)
    j["pik0"] = j.pik0.astype(float)
    j["spread_bp"] = j.spread_bp.fillna(j.groupby("ticker").spread_bp.transform("median")).fillna(j.spread_bp.median())
    covs = ["log_par", "spread_bp", "mark_0", "pik0", "age_q", "n_holders"]

    def ebal(x):
        """Entropy-balancing weights for unquoted units so their covariate means (and the variance of mark_0 and
        log_par) equal those of the quoted units, separately within software and non-software."""
        x = x.copy()
        x["wt"] = 1.0
        for s in [0, 1]:
            tq = x[(x.sw == s) & (x.q == 1)]
            uq = x[(x.sw == s) & (x.q == 0)]
            Z = uq[covs].assign(m2=uq.mark_0 ** 2, p2=uq.log_par ** 2).values
            T = tq[covs].assign(m2=tq.mark_0 ** 2, p2=tq.log_par ** 2).values.mean(0)
            mu, sd = Z.mean(0), Z.std(0) + 1e-9
            Zs, Ts = (Z - mu) / sd, (T - mu) / sd
            f = lambda lam: np.log(np.exp(Zs @ lam).sum()) - lam @ Ts  # noqa: E731
            gr = lambda lam: (np.exp(Zs @ lam) / np.exp(Zs @ lam).sum()) @ Zs - Ts  # noqa: E731
            res = minimize(f, np.zeros(Zs.shape[1]), jac=gr, method="BFGS")
            wu = np.exp(Zs @ res.x)
            x.loc[uq.index, "wt"] = wu / wu.sum() * len(uq)
        return x
    jb = ebal(j)
    bal = []
    for s in [0, 1]:
        for c in covs:
            tq = jb[(jb.sw == s) & (jb.q == 1)][c]
            uq = jb[(jb.sw == s) & (jb.q == 0)]
            bal.append(dict(sector="software" if s else "non_software", covariate=c, quoted=tq.mean(), unquoted=uq[c].mean(),
                            unquoted_reweighted=np.average(uq[c], weights=uq.wt)))
    bal = pd.DataFrame(bal)
    bal.round(6).to_csv(OUT / "long_balance.csv", index=False)
    log(bal.round(2).to_string(index=False))
    rr = []
    bu_w, bq_w = ratio_spec(jb, "wt")
    bsw = boot_clusters(j, "bkey", 1000, lambda s: (lambda a: a[0] / a[1])(ratio_spec(ebal(s), "wt")))
    rr.append(dict(sample="reweighted (entropy balancing)", n=len(jb), b_unquoted=bu_w, b_quoted=bq_w, ratio=bu_w / bq_w,
                   lo=np.percentile(bsw, 2.5), hi=np.percentile(bsw, 97.5)))
    big = j[(j.q == 1) | ((j.par >= j[j.q == 1].par.quantile(0.25)) & (j.n_holders >= 2))]
    b1, b2 = ratio_spec(big)
    bsg = boot_clusters(big, "bkey", 1000, lambda s: (lambda a: a[0] / a[1])(ratio_spec(s)))
    rr.append(dict(sample="unquoted limited to large loans shared by 2+ BDCs", n=len(big), b_unquoted=b1, b_quoted=b2, ratio=b1 / b2,
                   lo=np.percentile(bsg, 2.5), hi=np.percentile(bsg, 97.5)))
    hi_sp = j[(j.q == 1) | (j.spread_bp <= j[j.q == 1].spread_bp.quantile(0.75))]
    b1, b2 = ratio_spec(hi_sp)
    bsh = boot_clusters(hi_sp, "bkey", 1000, lambda s: (lambda a: a[0] / a[1])(ratio_spec(s)))
    rr.append(dict(sample="unquoted limited to spreads at or below the quoted 75th percentile", n=len(hi_sp), b_unquoted=b1, b_quoted=b2,
                   ratio=b1 / b2, lo=np.percentile(bsh, 2.5), hi=np.percentile(bsh, 97.5)))
    rr = pd.DataFrame(rr)
    rr.round(6).to_csv(OUT / "long_reweighted.csv", index=False)
    log("\n" + rr.round(2).to_string(index=False))

    # ------------------------------------------------------------------ 6. same borrower, quoted and unquoted tranches
    log("\n## 6. Same borrower: a fund-priced tranche and a tranche the funds do not hold\n")
    same_borrower(fl, d, qkeys)

    # ------------------------------------------------------------------ 7. heterogeneity across BDCs
    log("\n## 7. Which BDCs moved unquoted software marks least (pre-specified: non-traded, internal management, software share, leverage)\n")
    ch = pd.read_csv(ROOT / "data/bdc_chars.csv").set_index("ticker")
    fb = fl[fl.period == BASE]
    ch["sw_share"] = fb[fb.software].groupby("ticker").fv.sum() / fb.groupby("ticker").fv.sum()
    # main sample plus the five non-traded BDCs added for this test
    ux = load_units([BASE, Q1], extension=True)
    # HLEND and ASIF print the lien class only in section headers that the parser does not reach; their unlabelled debt
    # rows (lien "other") are counted with first lien here
    ux = ux[ux.lien.isin(["first_lien", "other"]) & ux.ticker.isin(EXTENSION)].copy()
    ux = ux.groupby(["ticker", "bkey", "period"]).agg(fv=("fv", "sum"), par=("par", "sum"), software=("software", "first")).reset_index()
    ux["mark"] = 100 * ux.fv / ux.par
    ux["software"] = ux.software.fillna(False).astype(bool)
    fbx = ux[ux.period == BASE]
    for t_, x_ in fbx.groupby("ticker"):
        if t_ in ch.index:
            ch.loc[t_, "sw_share"] = x_[x_.software].fv.sum() / x_.fv.sum()
    jx = ux[ux.period == Q1].set_index(["ticker", "bkey"])[["mark", "software"]].join(
        fbx.set_index(["ticker", "bkey"])[["mark", "par"]], rsuffix="_0", how="inner").reset_index()
    jx["dmark"] = jx.mark - jx.mark_0
    jx["q"] = jx.bkey.isin(qkeys[BASE]).astype(int); jx["sw"] = jx.software.astype(int); jx["sw_q"] = jx.sw * jx.q
    log(f"Added non-traded BDCs with 2025Q4 and 2026Q1 marks: {sorted(jx.ticker.unique())}; {len(jx):,} first-lien units.")
    j2 = pd.concat([j, jx], ignore_index=True).join(ch[["sw_share", "leverage", "non_traded", "internal"]], on="ticker")
    het = []
    per = []
    for t, x in j2[j2.q == 0].groupby("ticker"):
        if x.sw.sum() >= 5:
            xx_ = x.assign(c=1)
            r_ = fe_ols(xx_, "dmark", ["sw"], "c", "bkey")
            per.append(dict(ticker=t, n_sw=int(x.sw.sum()), b_sw_unquoted=r_["b"]["sw"], se=r_["se"]["sw"]))
    per = pd.DataFrame(per).set_index("ticker").join(ch[["sw_share", "leverage", "non_traded", "internal"]])
    per.round(6).to_csv(OUT / "long_bdc_effects.csv")
    for var in ["non_traded", "internal", "sw_share", "leverage"]:
        for qlab, qq in [("unquoted", 0), ("quoted", 1)]:
            x = j2[j2.q == qq].copy()
            z = x[var].astype(float)
            if var in ("sw_share", "leverage"):
                cm = ch.loc[~ch.index.isin(EXTENSION), var]
                z = (z - cm.mean()) / cm.std()
            if var != "non_traded":
                x = x[~x.ticker.isin(EXTENSION)]
            x["swX"] = x.sw * z
            if x[x.sw == 1][var].astype(float).nunique() < 2:
                continue
            r_ = fe_ols(x, "dmark", ["sw", "swX"], "ticker", "bkey")
            het.append(dict(characteristic=var, loans=qlab, n=r_["n"], b_sw=r_["b"]["sw"], se_sw=r_["se"]["sw"],
                            b_interaction=r_["b"]["swX"], se_interaction=r_["se"]["swX"]))
    x = j2[(j2.q == 0) & (j2.ticker != "ASIF")].copy()
    x["swX"] = x.sw * x.non_traded.astype(float)
    r_ = fe_ols(x, "dmark", ["sw", "swX"], "ticker", "bkey")
    het.append(dict(characteristic="non_traded, without ASIF", loans="unquoted", n=r_["n"], b_sw=r_["b"]["sw"], se_sw=r_["se"]["sw"],
                    b_interaction=r_["b"]["swX"], se_interaction=r_["se"]["swX"]))
    x = j2[(j2.q == 0) & ~j2.ticker.isin(EXTENSION)].copy()
    x["swX"] = x.sw * x.non_traded.astype(float)
    r_ = fe_ols(x, "dmark", ["sw", "swX"], "ticker", "bkey")
    het.append(dict(characteristic="non_traded, BCRED only", loans="unquoted", n=r_["n"], b_sw=r_["b"]["sw"], se_sw=r_["se"]["sw"],
                    b_interaction=r_["b"]["swX"], se_interaction=r_["se"]["swX"]))
    het = pd.DataFrame(het)
    het.round(6).to_csv(OUT / "long_heterogeneity.csv", index=False)
    log("Software coefficient and its interaction with the BDC characteristic (continuous ones in standard deviations across the 27 BDCs), 2026Q1 vs 2025Q4:")
    log(het.round(2).to_string(index=False))
    log("\nUnquoted software effect by BDC (2026Q1 vs 2025Q4, BDCs with 5+ unquoted software units):")
    log(per.sort_values("b_sw_unquoted").round(2).to_string())
    cc = per[["b_sw_unquoted", "sw_share", "leverage"]].corr().round(2)
    log(f"\nCorrelation across BDCs of the unquoted software effect with software share {cc.loc['b_sw_unquoted', 'sw_share']}, leverage {cc.loc['b_sw_unquoted', 'leverage']}.")

    # ------------------------------------------------------------------ 8. later outcomes
    log("\n## 8. Do larger 2026Q1 markdowns predict what happened next? (software first lien held at 2025Q4)\n")
    outcomes(fl, j, qkeys)

    # ------------------------------------------------------------------ figures
    figs(ev, ag, pt, cw)
    (OUT / "long_results.md").write_text("\n".join(LOG) + "\n")


def maturity_ym(text, period):
    """Latest date in the row text after the period end, as year*12+month (BDC rows print maturity as m/d/yyyy, mm/yyyy, Month yyyy)."""
    import re
    t = str(text)
    out = []
    for m in re.finditer(r"\b(\d{1,2})/(?:\d{1,2}/)?(\d{4}|\d{2})\b", t):
        mo, y = int(m.group(1)), int(m.group(2))
        y = y + 2000 if y < 100 else y
        if 1 <= mo <= 12 and 2020 <= y <= 2040:
            out.append(y * 12 + mo)
    for m in re.finditer(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{4})\b", t):
        mo = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"].index(m.group(1)) + 1
        out.append(int(m.group(2)) * 12 + mo)
    p = int(period[:4]) * 12 + int(period[5:7])
    out = [x for x in out if x > p]
    return max(out) if out else np.nan


def same_borrower(fl, d, qkeys):
    pos = pd.read_csv(ROOT / "data/positions.csv.gz", usecols=["ticker", "period", "bkey", "lien", "fv", "par", "usd_par", "textblob"], low_memory=False)
    pos = pos[pos.period.isin([BASE, Q1]) & pos.usd_par & (pos.par > 0) & pos.bkey.isin(qkeys[BASE]) & ~pos.ticker.isin(EXTENSION)]
    pos = pos[(pos.fv / pos.par > 0.02) & (pos.fv / pos.par <= 1.25)]   # same mark filter as the units (audit fix)
    pos["mat"] = [maturity_ym(t, p) for t, p in zip(pos.textblob, pos.period)]
    nl = pd.read_csv(ROOT / "data/nport_loans.csv.gz", usecols=["rep_date", "name", "maturity", "cusip", "fund", "balance", "val_usd", "cur", "units", "title"], low_memory=False)
    nl = nl[nl.rep_date.isin([BASE, Q1]) & (nl.cur == "USD") & (nl.units == "PA") & (nl.balance > 0)]
    nl = nl[~nl.title.fillna("").str.contains(r"2nd lien|second lien|2nd-lien|second-lien", case=False)]   # as in fund_loans (audit fix)
    from build_panel import clean_name, name_key
    nl["bkey"] = nl.name.fillna("").map(clean_name).map(name_key)
    nl = nl[nl.bkey.isin(qkeys[BASE])]
    nl["mat"] = pd.to_datetime(nl.maturity, errors="coerce")
    nl["mat"] = nl.mat.dt.year * 12 + nl.mat.dt.month
    fm = nl[nl.rep_date == BASE].groupby("bkey").mat.apply(lambda s: set(s.dropna().astype(int)))
    pos["fund_tranche"] = [(not np.isnan(m)) and any(abs(m - x) <= 2 for x in fm.get(b, set())) for b, m in zip(pos.bkey, pos.mat)]
    pos["tkey"] = pos.ticker + "|" + pos.bkey + "|" + pos.lien + "|" + pos.mat.astype(str)
    g = pos.groupby(["tkey", "period"]).agg(fv=("fv", "sum"), par=("par", "sum"), ticker=("ticker", "first"), bkey=("bkey", "first"),
                                            lien=("lien", "first"), fund_tranche=("fund_tranche", "max")).reset_index()
    g["mark"] = 100 * g.fv / g.par
    a = g[g.period == BASE].merge(g[g.period == Q1][["tkey", "mark"]], on="tkey", suffixes=("_0", "_1"))
    a["dmark"] = a.mark_1 - a.mark_0
    a["kind"] = np.where(a.fund_tranche, "fund-priced tranche", np.where(a.lien == "first_lien", "other first-lien tranche", "junior tranche"))
    both = a.groupby(["ticker", "bkey"]).kind.apply(lambda s: s.eq("fund-priced tranche").any() and s.ne("fund-priced tranche").any())
    both = both[both].index
    sb = a.set_index(["ticker", "bkey"]).loc[both].reset_index() if len(both) else a.iloc[:0]
    sw = pd.read_csv(ROOT / "data/borrower_class.csv", index_col=0).software
    sb["software"] = sb.bkey.map(sw)
    sb.round(6).to_csv(OUT / "long_same_borrower.csv", index=False)
    log(f"- Quoted borrowers' BDC positions with a maturity date read from the row: {pos.mat.notna().mean():.0%} of rows.")
    log(f"- BDC-borrower pairs holding both a tranche whose maturity matches a fund-held loan (within 2 months) and another tranche: "
        f"{len(both)} pairs, {sb.bkey.nunique()} borrowers, of which software {sb[sb.software == True].bkey.nunique()}.")
    if len(sb):
        s = sb.groupby(["kind"]).agg(n=("dmark", "size"), borrowers=("bkey", "nunique"), mean_dmark=("dmark", "mean"),
                                    median_dmark=("dmark", "median"), mark_0=("mark_0", "mean"))
        log(s.round(2).to_string())
        sw_ = sb[sb.software == True]
        if len(sw_):
            log("Software borrowers only:")
            log(sw_.groupby("kind").agg(n=("dmark", "size"), borrowers=("bkey", "nunique"), mean_dmark=("dmark", "mean"),
                                        median_dmark=("dmark", "median")).round(2).to_string())
        # within pair: other tranche change minus fund-priced tranche change
        pv = sb.assign(fp=sb.kind.eq("fund-priced tranche")).groupby(["ticker", "bkey", "fp"]).apply(
            lambda x: np.average(x.dmark, weights=x.par_x if "par_x" in x else x.par)).unstack()
        pv = pv.dropna()
        if len(pv):
            diff = pv[False] - pv[True]
            ratio = pv[False].sum() / pv[True].sum() if abs(pv[True].sum()) > 1e-9 else np.nan
            log(f"- Within the same BDC and borrower (n={len(pv)}): mean change of the fund-priced tranche {pv[True].mean():.2f}, of the other "
                f"tranches {pv[False].mean():.2f} cents; difference {diff.mean():.2f} (SE {diff.std() / np.sqrt(len(diff)):.2f}); ratio of sums {ratio:.2f}.")
            pd.DataFrame(dict(fund_tranche=pv[True], other=pv[False])).round(6).to_csv(OUT / "long_same_borrower_pairs.csv")
        # other tranche restricted to first lien (junior tranches of syndicated borrowers often have quotes of their own)
        f1 = sb[sb.kind.isin(["fund-priced tranche", "other first-lien tranche"])]
        pv1 = f1.assign(fp=f1.kind.eq("fund-priced tranche")).groupby(["ticker", "bkey", "fp"]).apply(
            lambda x: np.average(x.dmark, weights=x.par)).unstack().dropna()
        if len(pv1):
            d1 = pv1[False] - pv1[True]
            log(f"- First-lien other tranches only (n={len(pv1)} pairs, {pv1.index.get_level_values(1).nunique()} borrowers): fund-priced "
                f"{pv1[True].mean():.2f}, other {pv1[False].mean():.2f}; difference {d1.mean():.2f} (SE {d1.std() / np.sqrt(len(d1)):.2f}); "
                f"median difference {d1.median():.2f}.")
            pd.DataFrame(dict(fund_tranche=pv1[True], other=pv1[False])).round(6).to_csv(OUT / "long_same_borrower_pairs_fl.csv")


def outcomes(fl, j, qkeys):
    sw = j[j.sw == 1].copy()
    later = {p: fl[fl.period == p].set_index(["ticker", "bkey"]) for p in ["2026-06-30", "2026-09-30"]}
    k = list(zip(sw.ticker, sw.bkey))
    sw["exit_by_q3"] = [i not in later["2026-09-30"].index for i in k]
    pik0 = fl[fl.period == BASE].set_index(["ticker", "bkey"]).pik
    sw["pik0"] = [bool(pik0.get(i, False)) for i in k]
    pk = lambda p, i: bool(later[p].pik.get(i, False)) if i in later[p].index else False  # noqa: E731
    sw["pik_on"] = [(not a) and (pk("2026-06-30", i) or pk("2026-09-30", i)) for a, i in zip(sw.pik0, k)]
    m3 = later["2026-09-30"].mark
    sw["mark_q3"] = [m3.get(i, np.nan) for i in k]
    sw["d_q1_q3"] = sw.mark_q3 - sw.mark
    sw["below80_q3"] = sw.mark_q3 < 80
    sw["bin"] = pd.cut(sw.dmark, [-200, -5, -1, 200], labels=["fell 5+ cents", "fell 1-5", "fell <1 or rose"])
    t = sw.groupby(["q", "bin"]).agg(units=("dmark", "size"), exit_by_q3=("exit_by_q3", "mean"), pik_switch=("pik_on", "mean"),
                                     below80_q3=("below80_q3", "mean"), further_change_q1_q3=("d_q1_q3", "mean"))
    t.round(6).to_csv(OUT / "long_outcomes.csv")
    log(t.round(3).to_string())
    # what exits look like: last mark before leaving the book, by period, all first-lien units
    pl = sorted(fl.period.unique())
    ex = []
    for s, nxt in zip(pl[:-1], pl[1:]):
        a = fl[fl.period == s].set_index(["ticker", "bkey"])
        gone = a.loc[~a.index.isin(fl[fl.period == nxt].set_index(["ticker", "bkey"]).index)]
        for swf, x in gone.groupby("software"):
            q = x.index.get_level_values(1).isin(qkeys.get(s, set()))
            ex.append(dict(exit_quarter=QL[nxt], software=bool(swf), quoted=False, n=int((~q).sum()),
                           share_last_mark_ge99=(x.mark[~q] >= 99).mean(), share_last_mark_lt90=(x.mark[~q] < 90).mean()))
    ex = pd.DataFrame(ex)
    ex.round(6).to_csv(OUT / "long_exits.csv", index=False)
    log("\nUnquoted first-lien units leaving a BDC's book: share whose last mark was 99 or more (consistent with repayment at par) and below 90:")
    log(ex[ex.n > 0].round(2).to_string(index=False))
    q1u = sw[(sw.q == 0) & sw.exit_by_q3]
    log(f"\nUnquoted software units that left by 2026Q3: {len(q1u)}; their 2026Q1 mark >= 99 for {(q1u.mark >= 99).mean():.0%}; "
        f"2026Q1 change {q1u.dmark.mean():.2f} cents on average vs {sw[(sw.q == 0) & ~sw.exit_by_q3].dmark.mean():.2f} for those still held.")


def figs(ev, ag, pt, cw):
    fig, ax = plt.subplots(figsize=(9, 4.2))
    e = pd.concat([ev, pd.DataFrame([dict(quarter="2025Q4", p=BASE, b_unquoted=0, se_unquoted=0, b_quoted=0, se_quoted=0)])]).sort_values("p")
    xx = np.arange(len(e))
    ax.errorbar(xx - 0.1, e.b_quoted, yerr=1.96 * e.se_quoted, fmt="o-", color="#c0392b", capsize=2, label="Quoted software loans")
    ax.errorbar(xx + 0.1, e.b_unquoted, yerr=1.96 * e.se_unquoted, fmt="s-", color="#257de0", capsize=2, label="Unquoted software loans")
    ax.axhline(0, color="#888", lw=0.7); ax.axvline(list(e.p).index(BASE) + 0.5, color="#bbb", ls=":")
    ax.set_xticks(xx); ax.set_xticklabels(e.quarter, fontsize=7, rotation=45)
    ax.set_ylabel("cents per $ of par, vs non-software,\nrelative to 2025Q4"); ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(FIG / "long_event.png", dpi=150); fig.savefig(ROOT / "paper/figs/fig_event.pdf", metadata={"CreationDate": None}); fig.savefig(ROOT / "paper/figs/fig_event.png", dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4.2))
    lab = ["start"] + list(ag.window.str[-6:])
    for c, col, l in [("cum_fund_quoted", "#c0392b", "Fund prices, quoted loans"), ("cum_mark_quoted", "#e67e22", "BDC marks, quoted loans"),
                      ("cum_mark_unquoted", "#257de0", "BDC marks, unquoted loans")]:
        ax.plot(range(len(lab)), [0] + list(ag[c]), "o-", color=col, label=l, ms=3)
    ax.set_xticks(range(len(lab))); ax.set_xticklabels(["2022Q3"] + lab[1:], fontsize=7, rotation=45)
    for k, txt in [(list(ag.t).index("2025-03-31") + 1, "2025Q1"), (list(ag.t).index(Q1) + 1, "2026Q1")]:
        ax.axvline(k, color="#ddd", lw=0.8, ls=":"); ax.text(k, ax.get_ylim()[1], txt, fontsize=7, ha="center", va="bottom", color="#666")
    ax.axhline(0, color="#888", lw=0.7); ax.set_ylabel("cumulative change since 2022Q3,\ncents per $ of par"); ax.legend(frameon=False, fontsize=8, loc="lower left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(FIG / "long_aggregate.png", dpi=150); fig.savefig(ROOT / "paper/figs/fig_aggregate.pdf", metadata={"CreationDate": None}); fig.savefig(ROOT / "paper/figs/fig_aggregate.png", dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(6.5, 4))
    for (s, g), col, mk in [(("non-software industries, all quarters", "quoted"), "#c0392b", "o"), (("non-software industries, all quarters", "unquoted"), "#257de0", "s")]:
        r = pt[(pt["sample"] == s) & (pt.group == g) & (pt.cluster == "bkey")].iloc[0]
        cum = [r[f"cum{l}"] for l in range(LAGS)]
        se = [r[f"cumse{l}"] for l in range(LAGS)]
        ax.errorbar(range(LAGS), cum, yerr=1.96 * np.array(se), fmt=mk + "-", color=col, capsize=3, label=f"{g.capitalize()} loans")
    ax.axhline(0, color="#888", lw=0.7); ax.axhline(1, color="#ccc", lw=0.7, ls=":")
    ax.set_xticks(range(LAGS)); ax.set_xticklabels(["same quarter", "+1 quarter", "+2 quarters", "+3 quarters"])
    ax.set_ylabel("cumulative mark change per cent\nof industry fund-price change"); ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(FIG / "long_lags.png", dpi=150); fig.savefig(ROOT / "paper/figs/fig_lags.pdf", metadata={"CreationDate": None}); fig.savefig(ROOT / "paper/figs/fig_lags.png", dpi=150); plt.close(fig)


if __name__ == "__main__":
    main()
