"""Both tests on the BDCs' own Level 3 roll-forwards, with no borrower name matching; and reported Level 2 shares
against the quoted share (added 2026-12-07).

Run from the repo root: python3 code/level3_tests.py   (offline; after level3_rollforward.py and fetch_nport_early.py)
Inputs:  data/level3_rollforward.csv, data/nport_loans.csv.gz, data/nport_loans_early.csv.gz, output/long_aggregate.csv,
         output/traded_quoted_did.csv, data/positions.csv.gz, data/borrower_class.csv
Outputs: output/fund_index_all.csv     all-loans fund price index, quarter by quarter, 2020Q1-2026Q3
         output/l3_returns.csv         quarterly Level 3 valuation return across BDCs (value- and equal-weighted)
         output/l3_marketwide.csv      slopes of the Level 3 return on fund price indexes, intervals, up/down split
         output/l3_software.csv        cross-BDC regression of the Level 3 return on software share, every quarter
         output/level2_vs_quoted.csv   reported Level 1/2/3 shares vs quoted share, BDC x quarter 2025Q1-2026Q3
         output/l3_results.md          summary

Definitions
- Level 3 valuation return r_bt = 100 x (gains and losses on Level 3 assets included in earnings in quarter t, realized
  plus unrealized) / (Level 3 value at the start of t): cents per dollar of Level 3 value. Realized plus unrealized is
  the change in value against the previous mark for assets sold or repaid, plus the change in value of assets still held.
- All-loans fund index: par-weighted mean change in the same fund's price of the same loan between consecutive quarter
  ends, over every loan of the 14 calendar-quarter bank-loan funds; filters and tranche key as in
  benchmark_traded.fund_loans; changes clipped to [-30, +15] cents. No BDC borrower enters it.
- Software share of a BDC: fair value of its software units / fair value of all its units at 2025Q4 (positions panel,
  software flag from data/borrower_class.csv). Quoted share: fair value of units whose borrower key a calendar-quarter
  fund prices at that date / fair value of all units (all liens, and first lien only).
"""
import pathlib, sys, warnings
import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_panel import clean_name, name_key  # noqa: E402
from analysis import load_units, EXTENSION  # noqa: E402
from benchmark_traded import fund_loans  # noqa: E402
from fetch_sec import PERIODS as PL  # noqa: E402

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
FUNDS = ["SRLN", "PLFRX", "GSFRX", "SAMBX", "FLBL", "BGB", "XFLT", "FRA", "RSFLX", "BGT", "ARDC", "BSL", "BGX", "EVF"]
QE = [f"{y}-{md}" for y in range(2019, 2027) for md in ("03-31", "06-30", "09-30", "12-31") if "2019-12-31" <= f"{y}-{md}" <= "2026-09-30"]
QL = {p: f"{p[:4]}Q{(int(p[5:7]) - 1) // 3 + 1}" for p in QE}
BASE, Q1 = "2025-12-31", "2026-03-31"
RNG = np.random.default_rng(20261207)
LOG = []


def log(s=""):
    print(s)
    LOG.append(str(s))


# ----------------------------------------------------------------------------- fund prices
def fund_rows():
    """Fund loan holdings at calendar quarter ends, same filters and tranche key as benchmark_traded.fund_loans."""
    d = pd.concat([pd.read_csv(ROOT / "data/nport_loans_early.csv.gz", low_memory=False),
                   pd.read_csv(ROOT / "data/nport_loans.csv.gz", low_memory=False)], ignore_index=True)
    qe = pd.to_datetime(d.rep_date, errors="coerce") + pd.offsets.QuarterEnd(0)
    near = (qe - pd.to_datetime(d.rep_date, errors="coerce")).dt.days.between(1, 3)
    d.loc[near, "rep_date"] = qe[near].dt.strftime("%Y-%m-%d")
    d = d[(d.cur == "USD") & (d.units == "PA") & (d.balance > 0) & d.rep_date.isin(QE) & d.fund.isin(FUNDS)].copy()
    d["price"] = 100 * d.val_usd / d.balance
    d = d[d.price.between(20, 110)]
    d = d[~d.title.fillna("").str.contains(r"2nd lien|second lien|2nd-lien|second-lien", case=False)]
    d["bkey"] = d.name.fillna("").map(clean_name).map(name_key)
    d = d[d.bkey != ""]
    okc = (d.cusip.fillna("").str.len() >= 6) & ~d.cusip.fillna("").astype(str).str.fullmatch(r"0+")
    d["tranche"] = d.cusip.where(okc, d.title.fillna(""))
    d["tranche"] = d.bkey + "#" + d.tranche.astype(str).str.upper().str.strip()
    d = d.drop_duplicates(["fund", "tranche", "rep_date", "balance", "val_usd"])  # the two files never overlap in dates
    d = d.groupby(["fund", "tranche", "rep_date"]).agg(bkey=("bkey", "first"), balance=("balance", "sum"),
                                                         val=("val_usd", "sum")).reset_index()
    d["price"] = 100 * d.val / d.balance
    return d


def fund_index(d):
    rows = []
    for s, t in zip(QE[:-1], QE[1:]):
        a = d[d.rep_date == s][["fund", "tranche", "price", "balance"]]
        c = d[d.rep_date == t][["fund", "tranche", "price"]]
        m = a.merge(c, on=["fund", "tranche"], suffixes=("_s", "_t"))
        if len(m) < 50:
            continue
        dp = (m.price_t - m.price_s).clip(-30, 15)
        rows.append(dict(quarter=QL[t], t=t, d_index=np.average(dp, weights=m.balance), d_index_eq=dp.mean(),
                         n_loans=len(m), n_funds=m.fund.nunique()))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- helpers
def slope(x, y):
    X = np.column_stack([np.ones(len(x)), x])
    return np.linalg.lstsq(X, y, rcond=None)[0][1]


def updown(x, y):
    X = np.column_stack([np.ones(len(x)), np.maximum(x, 0), np.minimum(x, 0)])
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    return b[1], b[2]


def qboot(x, y, fn, reps=2000):
    out = []
    n = len(x)
    for _ in range(reps):
        i = RNG.integers(0, n, n)
        if np.ptp(x[i]) == 0:
            continue
        try:
            out.append(fn(x[i], y[i]))
        except np.linalg.LinAlgError:
            pass
    return np.array(out)


def hc1(X, y):
    n, k = X.shape
    inv = np.linalg.inv(X.T @ X)
    b = inv @ X.T @ y
    e = y - X @ b
    V = inv @ (X.T * e ** 2) @ X @ inv * n / (n - k)
    return b, np.sqrt(np.diag(V)), e


def wild(X, y, reps=4999):
    """Wild bootstrap (Webb six-point weights), one draw per BDC, unrestricted; percentile interval of the slope."""
    b, se, e = hc1(X, y)
    fit = X @ b
    webb = np.array([-np.sqrt(1.5), -1, -np.sqrt(.5), np.sqrt(.5), 1, np.sqrt(1.5)])
    inv = np.linalg.inv(X.T @ X)
    bs = np.array([(inv @ X.T @ (fit + e * RNG.choice(webb, len(y))))[1] for _ in range(reps)])
    return np.percentile(bs, 2.5), np.percentile(bs, 97.5), bs


def main():
    log("# Level 3 roll-forward tests (generated by level3_tests.py)\n")
    log("Sources: data/level3_rollforward.csv (code/level3_rollforward.py), output/fund_index_all.csv, output/l3_returns.csv, "
        "output/l3_marketwide.csv, output/l3_software.csv, output/level2_vs_quoted.csv; quoted software effect from "
        "output/traded_quoted_did.csv; loan-panel comparisons from output/long_aggregate.csv and data/positions.csv.gz.\n")
    l3 = pd.read_csv(ROOT / "data/level3_rollforward.csv")
    ok = l3[l3.ok].copy()
    log(f"BDC-quarters parsed: {len(l3)}; passing validation: {len(ok)} ({ok.ticker.nunique()} BDCs, "
        f"{QL[ok.period.min()]} to {QL[ok.period.max()]}). Excluded: {len(l3) - len(ok)} (see output/l3_coverage.csv).")

    # ------------------------------------------------------------------ fund index without name matching
    fd = fund_rows()
    fi = fund_index(fd)
    fi.round(6).to_csv(OUT / "fund_index_all.csv", index=False)
    log("\n## All-loans fund price index (14 calendar-quarter funds, same fund, same loan; cents per $ of par)\n")
    log(fi.drop(columns="t").round(2).to_string(index=False))

    # ------------------------------------------------------------------ Level 3 returns by quarter
    rows = []
    for (per), x in ok.groupby("period"):
        for lab, xx in [("all", x), ("main27", x[~x.ticker.isin(EXTENSION)])]:
            if len(xx) == 0:
                continue
            xu = xx[xx.l3_unrealized.notna()]
            rows.append(dict(t=per, quarter=QL[per], sample=lab, n_bdc=len(xx), r_vw=100 * xx.l3_gain_total.sum() / xx.l3_begin.sum(),
                             r_ew=xx.r_total.mean(), r_unreal_vw=100 * xu.l3_unrealized.sum() / xu.l3_begin.sum() if len(xu) else np.nan,
                             n_unreal=len(xu), l3_begin_bn=xx.l3_begin.sum() / 1e9))
    rr = pd.DataFrame(rows)
    rr.round(6).to_csv(OUT / "l3_returns.csv", index=False)
    log("\n## Level 3 valuation return across BDCs (cents per $ of Level 3 value)\n")
    log(rr[rr["sample"] == "all"].drop(columns=["t", "sample"]).round(2).to_string(index=False))

    # quoted = borrower key priced by a calendar-quarter fund at that date, exactly as in long_panel.build
    dq = fund_loans(["2022-03-31", "2022-06-30"] + PL, quiet=True)
    qk_all = {p: set(dq[dq.rep_date == p].bkey) for p in PL}

    # ------------------------------------------------------------------ (i) market-wide test
    ag = pd.read_csv(OUT / "long_aggregate.csv")
    m = rr.merge(fi[["t", "d_index"]], on="t", how="left").merge(ag[["t", "fund_quoted", "mark_quoted", "mark_unquoted"]], on="t", how="left")
    res = []
    windows = [("2022Q4-2026Q3 (16 quarters, as the loan panel)", lambda z: z.t.between("2022-12-31", "2026-09-30")),
               ("2020Q1-2026Q3 (with COVID)", lambda z: z.t.between("2020-03-31", "2026-09-30")),
               ("2020Q3-2026Q3 (without 2020Q1-Q2)", lambda z: z.t.between("2020-09-30", "2026-09-30")),
               ("2020Q1-2022Q3 (before the loan panel)", lambda z: z.t.between("2020-03-31", "2022-09-30"))]
    for samp in ["all", "main27"]:
        for wlab, f in windows:
            idx = [("all-loans fund index", "d_index")] + ([("quoted BDC borrowers (long_aggregate)", "fund_quoted")] if wlab.startswith("2022Q4") else [])
            for ilab, icol in idx:
                for ylab, ycol in [("Level 3 return, value-weighted", "r_vw"), ("Level 3 return, equal-weighted", "r_ew"),
                                   ("Level 3 unrealized only, value-weighted", "r_unreal_vw")]:
                    z = m[(m["sample"] == samp) & f(m)].dropna(subset=[icol, ycol])
                    if len(z) < 6:
                        continue
                    x, y = z[icol].values, z[ycol].values
                    b = slope(x, y)
                    bs = qboot(x, y, slope)
                    bu, bd = updown(x, y)
                    ud = qboot(x, y, lambda a, c: updown(a, c)) if (x > 0).sum() >= 2 and (x < 0).sum() >= 2 else np.full((1, 2), np.nan)
                    res.append(dict(sample=samp, window=wlab, index=ilab, outcome=ylab, quarters=len(z), slope=b,
                                    lo=np.nanpercentile(bs, 2.5), hi=np.nanpercentile(bs, 97.5),
                                    n_up=int((x > 0).sum()), slope_up=bu, up_lo=np.nanpercentile(ud[:, 0], 2.5), up_hi=np.nanpercentile(ud[:, 0], 97.5),
                                    n_down=int((x < 0).sum()), slope_down=bd, down_lo=np.nanpercentile(ud[:, 1], 2.5),
                                    down_hi=np.nanpercentile(ud[:, 1], 97.5)))
    # loan-panel marks on the all-loans index, for comparison (16 quarters)
    z = m[(m["sample"] == "all")].dropna(subset=["d_index", "mark_quoted"])
    for ylab, ycol in [("loan panel: quoted marks (non-software)", "mark_quoted"), ("loan panel: unquoted marks (non-software)", "mark_unquoted")]:
        x, y = z.d_index.values, z[ycol].values
        bs = qboot(x, y, slope)
        bu, bd = updown(x, y)
        ud = qboot(x, y, lambda a, c: updown(a, c))
        res.append(dict(sample="loan panel", window="2022Q4-2026Q3 (16 quarters, as the loan panel)", index="all-loans fund index",
                        outcome=ylab, quarters=len(z), slope=slope(x, y), lo=np.nanpercentile(bs, 2.5), hi=np.nanpercentile(bs, 97.5),
                        n_up=int((x > 0).sum()), slope_up=bu, up_lo=np.nanpercentile(ud[:, 0], 2.5), up_hi=np.nanpercentile(ud[:, 0], 97.5),
                        n_down=int((x < 0).sum()), slope_down=bd, down_lo=np.nanpercentile(ud[:, 1], 2.5), down_hi=np.nanpercentile(ud[:, 1], 97.5)))
    # bridge: the loan panel aggregated like the roll-forward (every unit held at both quarter ends, all liens and sectors,
    # par-weighted), so the two data sources can be compared on the same index and quarters
    up = load_units(None, extension=False)
    up["q"] = [k in qk_all.get(p, set()) for k, p in zip(up.bkey, up.period)]
    agg = []
    for s_, t_ in zip(PL[:-1], PL[1:]):
        a = up[up.period == s_][["ticker", "bkey", "lien", "mark", "par", "q"]]
        c = up[up.period == t_][["ticker", "bkey", "lien", "mark"]]
        mm = a.merge(c, on=["ticker", "bkey", "lien"], suffixes=("_s", "_t"))
        mm["dm"] = mm.mark_t - mm.mark_s
        row = dict(t=t_, all_units=np.average(mm.dm, weights=mm.par))
        uq = mm[~mm.q]
        row["unquoted_all_liens"] = np.average(uq.dm, weights=uq.par)
        agg.append(row)
    agg = pd.DataFrame(agg).merge(fi[["t", "d_index"]], on="t")
    agg = agg[agg.t >= "2022-12-31"]
    for ylab, ycol in [("loan panel: all units, all liens (par-weighted)", "all_units"),
                       ("loan panel: unquoted units, all liens and sectors", "unquoted_all_liens")]:
        x, y = agg.d_index.values, agg[ycol].values
        bs = qboot(x, y, slope)
        bu, bd = updown(x, y)
        ud = qboot(x, y, lambda a, c: updown(a, c))
        res.append(dict(sample="loan panel", window="2022Q4-2026Q3 (16 quarters, as the loan panel)", index="all-loans fund index",
                        outcome=ylab, quarters=len(agg), slope=slope(x, y), lo=np.nanpercentile(bs, 2.5), hi=np.nanpercentile(bs, 97.5),
                        n_up=int((x > 0).sum()), slope_up=bu, up_lo=np.nanpercentile(ud[:, 0], 2.5), up_hi=np.nanpercentile(ud[:, 0], 97.5),
                        n_down=int((x < 0).sum()), slope_down=bd, down_lo=np.nanpercentile(ud[:, 1], 2.5), down_hi=np.nanpercentile(ud[:, 1], 97.5)))
    res = pd.DataFrame(res)
    res.round(6).to_csv(OUT / "l3_marketwide.csv", index=False)
    log("\n## (i) Market-wide: slope of the Level 3 return on fund price changes (95% interval: 2,000 draws of quarters)\n")
    log(res[res["sample"] != "main27"].round(3).to_string(index=False))

    # ------------------------------------------------------------------ (ii) software shock across BDCs
    u = load_units(None, extension=True)
    u["software"] = u.software.fillna(False).astype(bool)
    qkeys = qk_all
    b0 = u[u.period == BASE].copy()
    b0["q"] = [k in qkeys[BASE] for k in b0.bkey]
    sh = b0.groupby("ticker").apply(lambda x: pd.Series(dict(
        fv_bn=x.fv.sum() / 1e9, sw_share=x.fv[x.software].sum() / x.fv.sum(),
        sw_share_fl=x.fv[x.software & (x.lien == "first_lien")].sum() / x.fv.sum(),
        sw_unq_fv=x.fv[x.software & ~x.q].sum(), quoted_share=x.fv[x.q].sum() / x.fv.sum())))
    l3b = l3[l3.period == BASE].set_index("ticker")
    sh["sw_unq_per_l3"] = sh.sw_unq_fv / l3b.l3_end.reindex(sh.index)
    qd = pd.read_csv(OUT / "traded_quoted_did.csv")
    qrow = qd[(qd.p == Q1) & (qd["sample"] == "all")].iloc[0]
    qq, qse = -qrow.b_sw_quoted, qrow.se_sw_quoted
    sw = []
    for per in sorted(ok.period.unique()):
        x = ok[ok.period == per].set_index("ticker").join(sh, how="inner").dropna(subset=["r_total", "sw_share"])
        for xlab, xcol in [("software share, all units", "sw_share"), ("software share, first lien", "sw_share_fl"),
                           ("unquoted software FV / Level 3 value", "sw_unq_per_l3")]:
            xx = x.dropna(subset=[xcol])
            xx = xx[np.isfinite(xx[xcol])]
            if len(xx) < 8:
                continue
            for ylab, ycol in [("total", "r_total"), ("unrealized", "r_unreal")]:
                z = xx.dropna(subset=[ycol])
                if len(z) < 8:
                    continue
                X = np.column_stack([np.ones(len(z)), z[xcol].values])
                b, se, _ = hc1(X, z[ycol].values)
                lo, hi, bs = wild(X, z[ycol].values, 1999 if per != Q1 else 4999)
                row = dict(t=per, quarter=QL[per], regressor=xlab, outcome=ycol, n_bdc=len(z), b=b[1], se_hc1=se[1], wild_lo=lo, wild_hi=hi)
                if per == Q1:
                    # Level 3 software markdown per $ of software, as a share of the quoted software effect (5.32 cents)
                    rat = -b[1] / qq
                    row.update(ratio_to_quoted=rat, ratio_wild_lo=np.percentile(-bs / qq, 2.5), ratio_wild_hi=np.percentile(-bs / qq, 97.5),
                               ratio_delta_se=np.sqrt(se[1] ** 2 / qq ** 2 + b[1] ** 2 * qse ** 2 / qq ** 4))
                sw.append(row)
    # bridge: the same cross-BDC regression with the loan panel's BDC-level par-weighted mark change, 2025Q4 to 2026Q1
    a = u[u.period == BASE][["ticker", "bkey", "lien", "mark", "par", "software"]]
    c = u[u.period == Q1][["ticker", "bkey", "lien", "mark"]]
    mm = a.merge(c, on=["ticker", "bkey", "lien"], suffixes=("_s", "_t"))
    mm["dm"] = mm.mark_t - mm.mark_s
    mm["q"] = [k in qkeys[BASE] for k in mm.bkey]
    pb = mm.groupby("ticker").apply(lambda g: pd.Series(dict(
        panel_all=np.average(g.dm, weights=g.par),
        panel_unquoted=np.average(g.dm[~g.q], weights=g.par[~g.q]) if (~g.q).any() else np.nan,
        # added in review: the same BDCs' unquoted non-software loans, to show what the cross-BDC slope also picks up
        panel_unquoted_nonsw=np.average(g.dm[~g.q & ~g.software], weights=g.par[~g.q & ~g.software]) if (~g.q & ~g.software).any() else np.nan)))
    x = pb.join(sh, how="inner")
    for ylab, ycol in [("loan panel: all units", "panel_all"), ("loan panel: unquoted units", "panel_unquoted"),
                       ("loan panel: unquoted non-software units", "panel_unquoted_nonsw")]:
        z = x.dropna(subset=[ycol, "sw_share"])
        X = np.column_stack([np.ones(len(z)), z.sw_share.values])
        b, se, _ = hc1(X, z[ycol].values)
        lo, hi, bs = wild(X, z[ycol].values, 4999)
        sw.append(dict(t=Q1, quarter=QL[Q1], regressor="software share, all units", outcome=ycol, n_bdc=len(z), b=b[1], se_hc1=se[1],
                       wild_lo=lo, wild_hi=hi, ratio_to_quoted=-b[1] / qq, ratio_wild_lo=np.percentile(-bs / qq, 2.5),
                       ratio_wild_hi=np.percentile(-bs / qq, 97.5), ratio_delta_se=np.sqrt(se[1] ** 2 / qq ** 2 + b[1] ** 2 * qse ** 2 / qq ** 4)))
    # Level 3 return on software share, controlling for the BDC's change in unquoted non-software marks (added after the
    # methods review: software-heavy BDCs also marked their other loans down more, which the cross-BDC slope picks up)
    xq = ok[ok.period == Q1].set_index("ticker").join(sh, how="inner").join(pb, how="inner").dropna(subset=["r_total", "sw_share", "panel_unquoted_nonsw"])
    X = np.column_stack([np.ones(len(xq)), xq.sw_share.values, xq.panel_unquoted_nonsw.values])
    b, se, _ = hc1(X, xq.r_total.values)
    lo, hi, bs = wild(X, xq.r_total.values, 4999)
    sw.append(dict(t=Q1, quarter=QL[Q1], regressor="software share, all units, controlling for unquoted non-software change", outcome="r_total",
                   n_bdc=len(xq), b=b[1], se_hc1=se[1], wild_lo=lo, wild_hi=hi, ratio_to_quoted=-b[1] / qq,
                   ratio_wild_lo=np.percentile(-bs / qq, 2.5), ratio_wild_hi=np.percentile(-bs / qq, 97.5),
                   ratio_delta_se=np.sqrt(se[1] ** 2 / qq ** 2 + b[1] ** 2 * qse ** 2 / qq ** 4)))
    sw = pd.DataFrame(sw)
    sw.round(6).to_csv(OUT / "l3_software.csv", index=False)
    log("\n## (ii) Software shock: Level 3 return on software share across BDCs (HC1 SE; wild bootstrap by BDC, Webb weights)\n")
    log(f"Quoted software effect, 2026Q1 (output/traded_quoted_did.csv): {qq:.2f} cents (SE {qse:.2f}).")
    log(sw[(sw.outcome == "r_total")].drop(columns=["t", "outcome"]).round(3).to_string(index=False))
    log("\nUnrealized-only:")
    log(sw[(sw.outcome == "r_unreal") & (sw.t == Q1)].drop(columns=["t", "outcome"]).round(3).to_string(index=False))
    log("\nSame regression, 2026Q1, outcome = the loan panel's BDC-level par-weighted mark change (cents), 2025Q4 to 2026Q1:")
    log(sw[sw.outcome.str.startswith("panel")].drop(columns=["t"]).round(3).to_string(index=False))
    log("\nLevel 3 return on software share, controlling for the BDC's unquoted non-software mark change (loan panel), 2026Q1:")
    log(sw[sw.regressor.str.contains("controlling")].drop(columns=["t"]).round(3).to_string(index=False))

    # ------------------------------------------------------------------ (b) reported Level 2 vs quoted share
    lv = []
    for per in ["2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]:
        x = u[u.period == per].copy()
        x["q"] = [k in qkeys[per] for k in x.bkey]
        g = x.groupby("ticker").apply(lambda y: pd.Series(dict(units_fv_bn=y.fv.sum() / 1e9, quoted_share_all=y.fv[y.q].sum() / y.fv.sum(),
                                                               quoted_share_fl=y.fv[y.q & (y.lien == "first_lien")].sum() / y.fv[y.lien == "first_lien"].sum())))
        r = l3[l3.period == per].set_index("ticker")[["lv1", "lv2", "lv3", "lv_nav", "total_fv", "l3_end"]]
        g = g.join(r, how="left")
        tot = g[["lv1", "lv2", "lv3"]].sum(axis=1, min_count=2)
        for k in ["lv1", "lv2", "lv3"]:
            g[k + "_share"] = g[k] / tot
        g["period"] = per
        g["quarter"] = QL[per]
        lv.append(g.reset_index())
    lv = pd.DataFrame(pd.concat(lv, ignore_index=True))
    lv.round(6).to_csv(OUT / "level2_vs_quoted.csv", index=False)
    z = lv[(lv.period == BASE)].dropna(subset=["lv2_share"])
    zz = z[~z.ticker.isin(EXTENSION)]
    pooled_l2 = z.lv2.sum() / z[["lv1", "lv2", "lv3"]].sum(axis=1).sum()
    pooled_q = (z.quoted_share_all * z.units_fv_bn).sum() / z.units_fv_bn.sum()
    pooled_l2m = zz.lv2.sum() / zz[["lv1", "lv2", "lv3"]].sum(axis=1).sum()
    pooled_qm = (zz.quoted_share_all * zz.units_fv_bn).sum() / zz.units_fv_bn.sum()
    log("\n## (b) Reported Level 2 share vs quoted share, 2025Q4\n")
    log(z[["ticker", "units_fv_bn", "quoted_share_all", "quoted_share_fl", "lv1_share", "lv2_share", "lv3_share"]].round(3).to_string(index=False))
    log(f"\nBDCs with a hierarchy table parsed: {len(z)} ({len(zz)} of the main 27).")
    log(f"Correlation across BDCs, Level 2 share vs quoted share (all units): {z.lv2_share.corr(z.quoted_share_all):.2f} (all), "
        f"{zz.lv2_share.corr(zz.quoted_share_all):.2f} (main 27).")
    log(f"Pooled: Level 2 {100 * pooled_l2:.1f}% vs quoted {100 * pooled_q:.1f}% (all); main 27: Level 2 {100 * pooled_l2m:.1f}% vs quoted {100 * pooled_qm:.1f}%.")
    log(f"BDCs whose Level 2 share exceeds their quoted share: {(z.lv2_share > z.quoted_share_all).sum()} of {len(z)}; "
        f"median difference {100 * (z.lv2_share - z.quoted_share_all).median():+.1f} pp.")
    bc = z[z.ticker == "BCRED"]
    if len(bc):
        b = bc.iloc[0]
        log(f"BCRED: Level 1 {100 * b.lv1_share:.1f}%, Level 2 {100 * b.lv2_share:.1f}%, Level 3 {100 * b.lv3_share:.1f}%; quoted share "
            f"{100 * b.quoted_share_all:.1f}% (all units), {100 * b.quoted_share_fl:.1f}% (first lien).")
    allq = lv.dropna(subset=["lv2_share"])
    log(f"All quarters 2025Q1-2026Q3, BDC-quarters {len(allq)}: correlation {allq.lv2_share.corr(allq.quoted_share_all):.2f}; "
        f"mean Level 2 share {100 * allq.lv2_share.mean():.1f}% vs mean quoted share {100 * allq.quoted_share_all.mean():.1f}%.")
    (OUT / "l3_results.md").write_text("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
