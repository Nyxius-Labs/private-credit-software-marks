"""Same-borrower benchmark: BDC marks against the prices bank-loan funds report for the same borrowers' loans.

Run from the repo root: python3 code/benchmark_traded.py   (offline; needs data/nport_loans.csv.gz from fetch_nport.py)
Inputs:  data/nport_loans.csv.gz, output/nport_funds.csv, data/positions.csv.gz, data/borrower_class.csv
Outputs: data/traded_prices.csv (borrower x quarter traded price and its within-fund-tranche change),
         output/traded_match.csv, output/traded_changes.csv, output/traded_passthrough.csv,
         output/traded_levels.csv, output/traded_top_software.csv, output/traded_results.md,
         figures/fig5_traded_vs_marks.{png,pdf}

Method
- A fund price is 100 x value / principal for a USD loan held in principal units. Only report dates at calendar
  quarter ends are used, so each fund contributes only in the quarters its fiscal calendar makes public.
- Second-lien fund loans are dropped (the BDC side is first lien). Prices outside 20-110 cents are dropped.
- The traded change for a borrower from quarter s to t is the par-weighted mean change of the same fund's same
  loan (CUSIP, or title if no CUSIP) between s and t. Composition changes therefore do not move it.
- Borrowers are matched on the BDC panel's name key (build_panel.name_key on build_panel.clean_name). A looser key
  that also drops words such as "holdings", "intermediate", "parent", "buyer" is reported as a check.
- The BDC change is the change in a BDC x borrower first-lien unit's mark (as in analysis.py), so a regression of
  it on the traded change with BDC fixed effects compares lenders' marks with the market move for the same
  borrower, within the same lender and window. Standard errors are clustered by borrower.
"""
import pathlib, re, sys, warnings
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_panel import clean_name, name_key  # noqa: E402
from analysis import load_units, P, QL, BASE  # noqa: E402

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT, FIG = ROOT / "output", ROOT / "figures"
GENERIC = {"holdings", "holding", "holdco", "intermediate", "parent", "buyer", "bidco", "topco", "midco", "acquisition",
           "acquisitions", "acquisitionco", "purchaser", "borrower", "finance", "financing", "us", "usa", "i", "ii",
           "iii", "1", "2", "3", "group", "lux", "uk", "merger", "sub", "newco", "opco", "international", "intl",
           "global", "llc", "inc", "corp", "lp", "ltd"}
LOG = []


def log(s=""):
    print(s)
    LOG.append(str(s))


def loose_key(k):
    w = [x for x in str(k).split() if x not in GENERIC]
    s = " ".join(w)
    return s if len(s.replace(" ", "")) >= 4 else ""


def fund_loans(periods=P, quiet=False):
    d = pd.read_csv(ROOT / "data/nport_loans.csv.gz", low_memory=False)
    if periods is P:   # the main analysis uses the filings made from February 2025 on (report dates 2024-12 on)
        d = d[d.rep_date >= "2024-12-01"]
    else:              # long panel: a report dated on the last business day of a quarter (e.g. 2022-12-30) counts for that quarter end
        qe = pd.to_datetime(d.rep_date, errors="coerce") + pd.offsets.QuarterEnd(0)
        near = (qe - pd.to_datetime(d.rep_date, errors="coerce")).dt.days.between(1, 3)
        d.loc[near, "rep_date"] = qe[near].dt.strftime("%Y-%m-%d")
    n0 = len(d)
    d = d[(d.cur == "USD") & (d.units == "PA") & (d.balance > 0) & d.rep_date.isin(periods)].copy()
    d["price"] = 100 * d.val_usd / d.balance
    d = d[d.price.between(20, 110)]
    d = d[~d.title.fillna("").str.contains(r"2nd lien|second lien|2nd-lien|second-lien", case=False)]
    d["borrower"] = d.name.fillna("").map(clean_name)
    d["bkey"] = d.borrower.map(name_key)
    d["lkey"] = d.bkey.map(loose_key)
    d = d[d.bkey != ""]
    # A CUSIP of all zeros is a placeholder (27% of USD-principal rows, over half in some funds): treat it as missing.
    # The tranche key also carries the borrower key, so loans of different issuers are never pooled into one tranche.
    okc = (d.cusip.fillna("").str.len() >= 6) & ~d.cusip.fillna("").astype(str).str.fullmatch(r"0+")
    d["tranche"] = d.cusip.where(okc, d.title.fillna(""))
    d["tranche"] = d.bkey + "#" + d.tranche.astype(str).str.upper().str.strip()
    # one row per fund x tranche x date (some funds split a holding over several rows)
    d = d.groupby(["fund", "tranche", "rep_date"]).agg(bkey=("bkey", "first"), lkey=("lkey", "first"), name=("name", "first"),
                                                         balance=("balance", "sum"), val=("val_usd", "sum"),
                                                         fv_level=("fv_level", "first")).reset_index()
    d["price"] = 100 * d.val / d.balance
    if not quiet:
        log(f"- Fund loan rows read: {n0:,}; USD principal rows at calendar quarter ends after filters: {len(d):,}.")
    return d


def traded_changes(d, key):
    """Borrower x window: par-weighted mean change in price of the same fund-tranche between two report dates."""
    out = []
    windows = [(P[i], P[i + 1]) for i in range(len(P) - 1)] + [(BASE, p) for p in P if p > BASE and p != P[P.index(BASE) + 1]]
    windows += [(p, BASE) for p in P if p < P[P.index(BASE) - 1]]
    for s, t in windows:
        a = d[d.rep_date == s][["fund", "tranche", key, "price", "balance"]]
        b = d[d.rep_date == t][["fund", "tranche", "price"]]
        m = a.merge(b, on=["fund", "tranche"], suffixes=("_s", "_t"))
        m["dp"] = m.price_t - m.price_s
        g = m.groupby(key).apply(lambda x: pd.Series({"d_traded": np.average(x.dp, weights=x.balance),
                                                        "p_traded_s": np.average(x.price_s, weights=x.balance),
                                                        "p_traded_t": np.average(x.price_t, weights=x.balance),
                                                        "n_fund_tranches": len(x)}))
        g = g.reset_index().rename(columns={key: "key"})
        g["s"], g["t"] = s, t
        out.append(g)
    return pd.concat(out, ignore_index=True)


def bdc_changes(u, s, t):
    a = u[u.period == s][["ticker", "bkey", "mark", "par", "fv", "group", "software"]]
    b = u[u.period == t][["ticker", "bkey", "mark"]]
    m = a.merge(b, on=["ticker", "bkey"], suffixes=("_s", "_t"))
    m["d_bdc"] = m.mark_t - m.mark_s
    m["s"], m["t"] = s, t
    return m


def wlab(s, t):
    return f"{QL[s]} to {QL[t]}"


def main():
    log("# Same-borrower benchmark: BDC marks against bank-loan fund prices (generated by benchmark_traded.py)\n")
    fi = pd.read_csv(OUT / "nport_funds.csv")
    fi = fi[fi.filed >= "2025-02-01"]   # the main analysis window; the long panel (long_panel.py) uses the earlier filings
    cal = fi[fi.rep_date.isin(P)]
    log("## Fund sample\n")
    log(f"- Funds with at least one N-PORT-P at a calendar quarter end, 2025Q1-2026Q3: {cal.fund.nunique()} of {fi.fund.nunique()} downloaded "
        f"({len(fi)} filings in all).")
    log("- Funds and loan holdings per calendar quarter end:")
    log(cal.groupby("rep_date").agg(funds=("fund", "nunique"), loan_rows=("n_loans", "sum"), net_assets_bn=("net_assets", lambda x: x.sum() / 1e9)).round(1).to_string())
    cal.groupby("fund").agg(series_name=("series_name", "first"), quarters=("rep_date", "nunique"),
                            net_assets_bn=("net_assets", lambda x: x.max() / 1e9)).round(2).to_csv(OUT / "nport_fund_list.csv")
    d = fund_loans()
    lev = d.fv_level.astype(str).str[:1].value_counts(normalize=True)
    log(f"- Fair-value level of fund loan rows: " + "; ".join(f"level {k}: {v:.1%}" for k, v in lev.sort_index().items()))
    log(f"- Distinct fund borrowers (name key): {d.bkey.nunique():,}.")

    u = load_units()
    fl = u[u.lien == "first_lien"].copy()
    fl["software"] = fl.software.fillna(False).astype(bool)

    # ---------------- match rates at 2025Q4
    log("\n## Match rate (BDC first-lien units at 2025Q4)\n")
    fkeys = set(d.bkey)
    fl_keys_loose = set(d.lkey) - {""}
    base = fl[fl.period == BASE].copy()
    base["lkey"] = base.bkey.map(loose_key)
    base["m_exact"] = base.bkey.isin(fkeys)
    base["m_loose"] = base.m_exact | (base.lkey.isin(fl_keys_loose) & (base.lkey != ""))
    base["sector"] = np.where(base.software, "software", "non_software")
    rows = []
    for sec, x in list(base.groupby("sector")) + [("all", base)]:
        bb = x.groupby("bkey").agg(fv=("fv", "sum"), m_exact=("m_exact", "max"), m_loose=("m_loose", "max"))
        rows.append(dict(sector=sec, borrowers=len(bb), borrowers_matched=int(bb.m_exact.sum()), borrowers_matched_loose=int(bb.m_loose.sum()),
                         fv_bn=x.fv.sum() / 1e9, fv_matched_bn=x[x.m_exact].fv.sum() / 1e9, fv_matched_loose_bn=x[x.m_loose].fv.sum() / 1e9,
                         units=len(x), units_matched=int(x.m_exact.sum())))
    mr = pd.DataFrame(rows)
    mr["share_borrowers"] = mr.borrowers_matched / mr.borrowers
    mr["share_fv"] = mr.fv_matched_bn / mr.fv_bn
    mr["share_fv_loose"] = mr.fv_matched_loose_bn / mr.fv_bn
    mr.round(6).to_csv(OUT / "traded_match.csv", index=False)
    log(mr.round(3).to_string(index=False))

    # loose-key matches that the exact key misses: list for inspection
    lm = base[base.m_loose & ~base.m_exact].drop_duplicates("bkey")[["bkey", "lkey", "software"]]
    fn = d.drop_duplicates("lkey").set_index("lkey").name
    lm["fund_name"] = lm.lkey.map(fn)
    lm.to_csv(OUT / "traded_loose_matches.csv", index=False)

    # ---------------- traded changes and pairing
    tc = traded_changes(d, "bkey")
    tc.to_csv(ROOT / "data/traded_prices.csv", index=False)
    pairs = []
    for (s, t), g in tc.groupby(["s", "t"]):
        b = bdc_changes(fl, s, t)
        m = b.merge(g.drop(columns=["s", "t"]).rename(columns={"key": "bkey"}), on="bkey")
        pairs.append(m)
    pr = pd.concat(pairs, ignore_index=True)
    pr["window"] = [wlab(s, t) for s, t in zip(pr.s, pr.t)]
    pr["sw"] = pr.software.astype(int)
    pr[["ticker", "bkey", "s", "t", "window", "software", "group", "par", "mark_s", "mark_t", "d_bdc", "d_traded",
        "p_traded_s", "p_traded_t", "n_fund_tranches"]].round(6).to_csv(ROOT / "data/traded_pairs.csv", index=False)

    # ---------------- (a) mean changes: traded vs BDC, same borrowers
    log("\n## Same borrowers: change in traded price and in BDC mark (cents per $ par)\n")
    log("Each row: BDC x borrower first-lien units whose borrower has a fund price at both dates. Means weight each unit "
        "by its par at the start date; the traded change is the borrower's same-tranche fund price change.")
    ch = []
    for (w, s, t, sw), x in pr.groupby(["window", "s", "t", "software"]):
        bb = x.groupby("bkey").agg(dt=("d_traded", "first"), db=("d_bdc", "mean"))
        ch.append(dict(window=w, s=s, t=t, group="software" if sw else "non_software", units=len(x), borrowers=x.bkey.nunique(),
                       d_traded_w=np.average(x.d_traded, weights=x.par), d_bdc_w=np.average(x.d_bdc, weights=x.par),
                       d_traded_med=bb.dt.median(), d_bdc_med=bb.db.median(),
                       d_traded_eq=bb.dt.mean(), d_bdc_eq=bb.db.mean()))
    ch = pd.DataFrame(ch).sort_values(["s", "t", "group"])
    ch["ratio_w"] = ch.d_bdc_w / ch.d_traded_w
    ch.round(6).to_csv(OUT / "traded_changes.csv", index=False)
    log(ch.drop(columns=["s", "t"]).round(2).to_string(index=False))

    # ---------------- (c) pass-through: d_bdc on d_traded, BDC FE, cluster borrower
    log("\n## Pass-through: BDC mark change on traded price change, same borrower\n")
    log("OLS with BDC fixed effects (one window at a time, so BDC x window FE), SE clustered by borrower. "
        "Pooled rows use BDC x window FE over consecutive-quarter windows.")
    reg = []

    def fit(x, lab, formula="d_bdc ~ d_traded"):
        if len(x) < 15 or x.bkey.nunique() < 8:
            return
        x = x.copy()
        x["bw"] = x.ticker + "|" + x.window
        mdl = smf.ols(formula + " + C(bw)", data=x).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(x.bkey)[0]})
        r = dict(sample=lab, n=int(mdl.nobs), borrowers=x.bkey.nunique(), b=mdl.params["d_traded"], se=mdl.bse["d_traded"])
        for k in ["d_traded:sw", "sw"]:
            if k in mdl.params:
                r["b_" + k.replace(":", "_x_")] = mdl.params[k]
                r["se_" + k.replace(":", "_x_")] = mdl.bse[k]
        reg.append(r)

    consec = pr[[P.index(t) - P.index(s) == 1 for s, t in zip(pr.s, pr.t)]]
    for w, x in consec.groupby("window", sort=False):
        fit(x, f"{w}: all")
        fit(x[x.software], f"{w}: software")
        fit(x[~x.software], f"{w}: non-software")
    pre = consec[consec.t <= BASE]
    post = consec[consec.s >= BASE]
    fit(pre, "pooled pre-shock windows (2025Q1-2025Q4): all")
    fit(post, "pooled post windows (2025Q4-2026Q3): all")
    fit(post[post.software], "pooled post windows: software")
    fit(post[~post.software], "pooled post windows: non-software")
    fit(pre[pre.software], "pooled pre-shock windows: software")
    fit(pre[~pre.software], "pooled pre-shock windows: non-software")
    fit(post, "pooled post windows: software interaction", "d_bdc ~ d_traded + d_traded:sw + sw")
    for p in P[P.index(BASE) + 1:]:
        x = pr[(pr.s == BASE) & (pr.t == p)]
        fit(x, f"long difference {wlab(BASE, p)}: all")
        fit(x[x.software], f"long difference {wlab(BASE, p)}: software")
        fit(x[~x.software], f"long difference {wlab(BASE, p)}: non-software")
    # drop borrowers whose traded price is below 80 at the start (distressed) as a check
    x = post[post.p_traded_s >= 80]
    fit(x, "pooled post windows, traded price >= 80 at start: all")
    reg = pd.DataFrame(reg)
    reg.round(6).to_csv(OUT / "traded_passthrough.csv", index=False)
    log(reg.round(3).to_string(index=False))

    # ---------------- levels: BDC mark minus traded price, same borrower, same quarter
    log("\n## Level gap: BDC mark minus fund price, same borrower and quarter (cents)\n")
    lv = []
    pq = d.groupby(["bkey", "rep_date"]).apply(lambda x: np.average(x.price, weights=x.balance)).rename("p_traded").reset_index()
    for p in P:
        a = fl[fl.period == p][["ticker", "bkey", "mark", "par", "software"]].merge(pq[pq.rep_date == p], on="bkey")
        a["gap"] = a.mark - a.p_traded
        for sw, x in a.groupby("software"):
            lv.append(dict(quarter=QL[p], group="software" if sw else "non_software", units=len(x), borrowers=x.bkey.nunique(),
                           mark_w=np.average(x.mark, weights=x.par), traded_w=np.average(x.p_traded, weights=x.par),
                           gap_w=np.average(x.gap, weights=x.par), gap_med=x.gap.median(),
                           share_gap_gt2=(x.gap > 2).mean(), share_abs_gap_lt1=(x.gap.abs() < 1).mean()))
    lv = pd.DataFrame(lv)
    lv.round(6).to_csv(OUT / "traded_levels.csv", index=False)
    log(lv.round(2).to_string(index=False))

    # ---------------- largest software names, 2025Q4 -> 2026Q1
    q1 = pr[(pr.s == BASE) & (pr.t == "2026-03-31") & pr.software]
    top = q1.groupby("bkey").agg(n_bdc=("ticker", "nunique"), par_m=("par", lambda x: x.sum() / 1e6), d_traded=("d_traded", "first"),
                                 d_bdc=("d_bdc", "mean"), p_traded_s=("p_traded_s", "first"), mark_s=("mark_s", "mean"))
    top = top.sort_values("par_m", ascending=False)
    top.round(2).to_csv(OUT / "traded_top_software.csv")
    log("\n## Largest matched software borrowers, 2025Q4 to 2026Q1 (by BDC par)\n")
    log(top.head(20).round(2).to_string())

    # ---------------- quoted vs unquoted loans in the same BDC
    log("\n## Quoted and unquoted loans in the same BDC (first lien)\n")
    log("Quoted: the borrower has a bank-loan fund price at 2025Q4 (exact name key). Unquoted: no fund price, which is "
        "almost all private direct lending. The change is the unit's mark change relative to 2025Q4 (pre-shock windows: "
        "change from that quarter to 2025Q4). Means are par-weighted at the start date.")
    allf = pd.read_csv(ROOT / "data/nport_loans.csv.gz", usecols=["name", "rep_date"], low_memory=False)
    allf = allf[allf.rep_date >= "2024-12-01"]
    any_keys = set(allf.name.fillna("").map(clean_name).map(name_key)) - {""}
    qkeys = set(d[d.rep_date == BASE].bkey)
    b0 = fl[fl.period == BASE]
    log(f"- Quoted at 2025Q4: {b0[b0.bkey.isin(qkeys)].bkey.nunique()} BDC borrowers; with a fund price at any month in any of the "
        f"{fi.fund.nunique()} funds (upper bound on matching with more funds): {b0[b0.bkey.isin(any_keys)].bkey.nunique()} "
        f"borrowers, ${b0[b0.bkey.isin(any_keys)].fv.sum() / 1e9:.1f}bn of {b0.bkey.nunique()} borrowers and ${b0.fv.sum() / 1e9:.1f}bn.")
    qrows, qreg = [], []
    b0i = b0.set_index(["ticker", "bkey"])[["mark", "par"]]
    for p in P:
        if p == BASE:
            continue
        cur = fl[fl.period == p].set_index(["ticker", "bkey"])
        j = cur[["mark", "software"]].join(b0i, rsuffix="_0", how="inner").reset_index()
        j["dmark"] = (j.mark - j.mark_0) if p > BASE else (j.mark_0 - j.mark)
        j["mark_s"] = j.mark_0 if p > BASE else j.mark
        j["q"] = j.bkey.isin(qkeys).astype(int)
        j["sw"] = j.software.astype(int)
        j["sw_q"] = j.sw * j.q
        j["mbin"] = pd.cut(j.mark_0, [-1, 90, 95, 97, 99, 200], labels=False)
        w = f"{QL[p]} vs 2025Q4" if p > BASE else f"{QL[p]} to 2025Q4"
        for (sw, q), x in j.groupby(["sw", "q"]):
            qrows.append(dict(window=w, p=p, group=("software" if sw else "non_software") + ("_quoted" if q else "_unquoted"),
                              units=len(x), borrowers=x.bkey.nunique(), dmark_w=np.average(x.dmark, weights=x.par),
                              dmark_med=x.dmark.median()))
        for lab, x, f in [("all", j, "dmark ~ sw + q + sw_q + C(ticker)"),
                          ("with 2025Q4 mark bins", j, "dmark ~ sw + q + sw_q + C(ticker) + C(mbin)"),
                          ("2025Q4 mark >= 97", j[j.mark_0 >= 97], "dmark ~ sw + q + sw_q + C(ticker)")]:
            m = smf.ols(f, data=x).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(x.bkey)[0]})
            b_u, b_q = m.params["sw"], m.params["sw"] + m.params["sw_q"]
            vq = m.cov_params().loc[["sw", "sw_q"], ["sw", "sw_q"]].values.sum()
            qreg.append(dict(window=w, p=p, sample=lab, n=int(m.nobs), n_sw_quoted=int(x.sw_q.sum()),
                             b_sw_unquoted=b_u, se_sw_unquoted=m.bse["sw"], b_sw_quoted=b_q, se_sw_quoted=np.sqrt(vq),
                             b_diff=m.params["sw_q"], se_diff=m.bse["sw_q"], b_quoted=m.params["q"], se_quoted=m.bse["q"],
                             ratio_unquoted_to_quoted=b_u / b_q if abs(b_q) > 1e-9 else np.nan))
    qm = pd.DataFrame(qrows)
    qm.round(6).to_csv(OUT / "traded_quoted_means.csv", index=False)
    log(qm.drop(columns="p").round(2).to_string(index=False))
    qr = pd.DataFrame(qreg)
    # delta-method SE of the ratio b_u / b_q is unreliable when b_q is near zero; a bootstrap over borrowers is used instead
    qr.round(6).to_csv(OUT / "traded_quoted_did.csv", index=False)
    log("\nSoftware minus non-software, separately for unquoted and quoted loans (BDC FE, SE clustered by borrower):")
    log(qr.drop(columns="p").round(2).to_string(index=False))
    # bootstrap the ratio for 2026Q1 (borrower clusters)
    p = "2026-03-31"
    cur = fl[fl.period == p].set_index(["ticker", "bkey"])
    j = cur[["mark", "software"]].join(b0i, rsuffix="_0", how="inner").reset_index()
    j["dmark"] = j.mark - j.mark_0
    j["q"] = j.bkey.isin(qkeys).astype(int); j["sw"] = j.software.astype(int); j["sw_q"] = j.sw * j.q
    rng = np.random.default_rng(0)
    keys = j.bkey.unique(); grp = {k: g for k, g in j.groupby("bkey")}
    ratios = []
    for _ in range(300):
        s = pd.concat([grp[k] for k in rng.choice(keys, len(keys))], ignore_index=True)
        m = smf.ols("dmark ~ sw + q + sw_q + C(ticker)", data=s).fit()
        bq = m.params["sw"] + m.params["sw_q"]
        ratios.append(m.params["sw"] / bq)
    lo, hi = np.percentile(ratios, [2.5, 97.5])
    pd.DataFrame([dict(window="2026Q1 vs 2025Q4", ratio_lo=lo, ratio_hi=hi, reps=300)]).round(6).to_csv(OUT / "traded_ratio_ci.csv", index=False)
    log(f"\nRatio of the unquoted to the quoted software effect, 2026Q1: bootstrap 95% interval [{lo:.2f}, {hi:.2f}] (300 borrower-cluster draws).")

    # ---------------- figure
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3))
    for ax, g, ttl in [(axes[0], "software", "Software borrowers"), (axes[1], "non_software", "Other borrowers")]:
        c = ch[(ch.s == BASE) | (ch.t == BASE)]
        c = c[c.group == g].copy()
        # express each quarter relative to 2025Q4
        qs, tr, bd = [], [], []
        for p in P:
            if p == BASE:
                qs.append(QL[p]); tr.append(0.0); bd.append(0.0); continue
            r = c[((c.s == BASE) & (c.t == p)) | ((c.t == BASE) & (c.s == p))]
            if len(r) == 0:
                continue
            sign = 1 if p > BASE else -1
            qs.append(QL[p]); tr.append(sign * r.d_traded_w.iloc[0]); bd.append(sign * r.d_bdc_w.iloc[0])
        ax.plot(qs, tr, "o-", color="#c0392b", label="Fund price (same loans)")
        ax.plot(qs, bd, "s-", color="#257de0", label="BDC mark (same borrowers)")
        ax.axhline(0, color="#999", lw=0.8); ax.axvline(QL[BASE], color="#bbb", lw=0.8, ls=":")
        ax.set_title(ttl); ax.set_ylabel("cents per $ of par, relative to 2025Q4"); ax.grid(axis="y", color="#eee")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(FIG / "fig5_traded_vs_marks.png", dpi=150)
    plt.close(fig)
    (OUT / "traded_results.md").write_text("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
