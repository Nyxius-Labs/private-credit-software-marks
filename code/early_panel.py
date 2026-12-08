"""Market-wide test on a panel extended back to 2019Q4 for eight large BDCs (added 2026-12-07, review item d).

Run from the repo root: python3 code/early_panel.py   (offline; needs data/positions_early.csv.gz from parse_old_htm.py,
data/positions.csv.gz, data/borrower_class.csv, data/nport_loans_early.csv.gz, data/nport_loans.csv.gz)
Outputs: output/early_aggregate.csv, output/early_marketwide.csv, output/early_results.md

Sample: ARCC, FSK, OBDC, BXSL, GBDC, PSEC, MAIN and BCRED (from 2021Q1, its first quarter with investments).
2019Q4 to 2022Q2 come from the HTML schedules (parse_old_htm.py; a BDC-quarter is used only if its parsed fair values add
up to a reported total within 2%); 2022Q3 on from the XBRL panel (analysis.load_units). Units, marks, the quoted
definition, fund price changes and the aggregation follow long_panel.py exactly:
- unit = BDC x borrower key x lien class with US-dollar par, mark = 100 x fair value / par, 2 < mark <= 125 cents;
- quoted at date s = the borrower key matches a loan that one of the 14 calendar-quarter funds prices at s;
- fund price change of a borrower = par-weighted change in the same fund's price of the same loan (fund_loans filters);
- per window, non-software first-lien units held by the same BDC at both ends: par-weighted fund price change of quoted
  units (clipped to [-30, 15]), par-weighted mark change of the same quoted units, par-weighted mark change of unquoted units.
Slopes: time-series OLS of the quoted and unquoted mark changes on the fund price change; ratio = unquoted / quoted slope;
95% intervals from 2,000 draws of quarters with replacement. Also: equal-weighted unquoted marks, lags 0-2 summed, and an
up/down split dM = a + b_up max(dP, 0) + b_down min(dP, 0).
"""
import pathlib, sys
import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from analysis import load_units  # noqa: E402
from build_panel import clean_name, name_key  # noqa: E402
from benchmark_traded import loose_key  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
BDCS = ["ARCC", "FSK", "OBDC", "BXSL", "GBDC", "PSEC", "MAIN", "BCRED"]
QE = [f"{y}-{md}" for y in range(2019, 2027) for md in ("03-31", "06-30", "09-30", "12-31")]
PER = [p for p in QE if "2019-12-31" <= p <= "2026-09-30"]
PF = ["2019-09-30"] + PER                       # fund prices one quarter earlier, for the first lag
QL = {p: f"{p[:4]}Q{(int(p[5:7]) - 1) // 3 + 1}" for p in PF}
RNG = np.random.default_rng(20261207)
LOG = []


def log(s=""):
    print(s)
    LOG.append(str(s))


def early_units():
    d = pd.read_csv(ROOT / "data/positions_early.csv.gz", low_memory=False)
    d = d[d.parse_ok]
    b = pd.read_csv(ROOT / "data/borrower_class.csv", index_col=0)
    d = d[d.usd_par & (d.fv > 0) & (d.par > 0) & (d.cost > 0)]
    d = d[(d.fv / d.par > 0.02) & (d.fv / d.par <= 1.25)]
    d["pik"] = d.pik_rate.fillna(0) > 0
    u = d.groupby(["ticker", "bkey", "lien", "period"]).agg(fv=("fv", "sum"), par=("par", "sum"), cost=("cost", "sum"),
                                                          pik=("pik", "max")).reset_index()
    u["mark"] = 100 * u.fv / u.par
    u["classified"] = u.bkey.isin(b.index)
    u = u.join(b[["software"]], on="bkey")
    return u


def fund_loans_all(periods):
    """benchmark_traded.fund_loans with the long-panel date rule, applied to the early and the main N-PORT files."""
    d = pd.concat([pd.read_csv(ROOT / "data/nport_loans_early.csv.gz", low_memory=False),
                   pd.read_csv(ROOT / "data/nport_loans.csv.gz", low_memory=False)], ignore_index=True)
    qe = pd.to_datetime(d.rep_date, errors="coerce") + pd.offsets.QuarterEnd(0)
    near = (qe - pd.to_datetime(d.rep_date, errors="coerce")).dt.days.between(1, 3)
    d.loc[near, "rep_date"] = qe[near].dt.strftime("%Y-%m-%d")
    d = d[(d.cur == "USD") & (d.units == "PA") & (d.balance > 0) & d.rep_date.isin(periods)].copy()
    d["price"] = 100 * d.val_usd / d.balance
    d = d[d.price.between(20, 110)]
    d = d[~d.title.fillna("").str.contains(r"2nd lien|second lien|2nd-lien|second-lien", case=False)]
    d["borrower"] = d.name.fillna("").map(clean_name)
    d["bkey"] = d.borrower.map(name_key)
    d["lkey"] = d.bkey.map(loose_key)
    d = d[d.bkey != ""]
    okc = (d.cusip.fillna("").str.len() >= 6) & ~d.cusip.fillna("").astype(str).str.fullmatch(r"0+")
    d["tranche"] = d.cusip.where(okc, d.title.fillna(""))
    d["tranche"] = d.bkey + "#" + d.tranche.astype(str).str.upper().str.strip()
    d = d.groupby(["fund", "tranche", "rep_date"]).agg(bkey=("bkey", "first"), balance=("balance", "sum"),
                                                         val=("val_usd", "sum")).reset_index()
    d["price"] = 100 * d.val / d.balance
    return d


def price_changes(d):
    rows = []
    for s, t in zip(PF[:-1], PF[1:]):
        a = d[d.rep_date == s][["fund", "tranche", "bkey", "price", "balance"]]
        c = d[d.rep_date == t][["fund", "tranche", "price"]]
        m = a.merge(c, on=["fund", "tranche"], suffixes=("_s", "_t"))
        m["wdp"] = (m.price_t - m.price_s) * m.balance
        g = m.groupby("bkey").agg(wdp=("wdp", "sum"), bal=("balance", "sum"))
        g["d_traded"] = g.wdp / g.bal
        g["s"], g["t"] = s, t
        rows.append(g[["d_traded", "s", "t"]].reset_index())
    return pd.concat(rows, ignore_index=True)


def aggregate(fl, qkeys, tc):
    out = []
    for s, t in zip(PER[:-1], PER[1:]):
        a = fl[fl.period == s][["ticker", "bkey", "mark", "par", "software"]]
        c = fl[fl.period == t][["ticker", "bkey", "mark"]]
        m = a.merge(c, on=["ticker", "bkey"], suffixes=("_s", "_t"))
        m = m[~m.software]
        m["dmark"] = m.mark_t - m.mark_s
        m["q"] = m.bkey.isin(qkeys[s])
        m = m.merge(tc[tc.t == t][["bkey", "d_traded"]], on="bkey", how="left")
        xq, xu = m[m.q], m[~m.q]
        xqp = xq[xq.d_traded.notna()]
        if len(xqp) < 10 or len(xu) < 10:
            continue
        out.append(dict(window=f"{QL[s]}-{QL[t]}", s=s, t=t, fund_quoted=np.average(xqp.d_traded.clip(-30, 15), weights=xqp.par),
                        mark_quoted=np.average(xqp.dmark, weights=xqp.par), mark_unquoted=np.average(xu.dmark, weights=xu.par),
                        mark_unquoted_eq=xu.dmark.mean(), n_quoted=len(xqp), n_unquoted=len(xu), bdcs=m.ticker.nunique(),
                        source="html" if t <= "2022-06-30" else ("seam" if s == "2022-06-30" else "xbrl")))
    return pd.DataFrame(out)


def slopes(a, ycol="mark_unquoted"):
    x = a.fund_quoted.values
    bu = np.polyfit(x, a[ycol].values, 1)[0]
    bq = np.polyfit(x, a.mark_quoted.values, 1)[0]
    return bu, bq, bu / bq


def lag_sum(a, lag_vals, ycol):
    """Sum of slopes on the fund change of the same and two previous quarters (lags from the full fund series)."""
    X = np.column_stack([np.ones(len(a)), a.fund_quoted, lag_vals[:, 0], lag_vals[:, 1]])
    b = np.linalg.lstsq(X, a[ycol].values, rcond=None)[0]
    return b[1:].sum()


def updown(a, ycol):
    X = np.column_stack([np.ones(len(a)), np.maximum(a.fund_quoted, 0), np.minimum(a.fund_quoted, 0)])
    b = np.linalg.lstsq(X, a[ycol].values, rcond=None)[0]
    return b[1], b[2]


def boot(a, fn, reps=2000):
    vals = []
    for _ in range(reps):
        s = a.iloc[RNG.integers(0, len(a), len(a))].reset_index(drop=True)
        try:
            v = fn(s)
        except (np.linalg.LinAlgError, ValueError, ZeroDivisionError):
            continue
        vals.append(v)
    return np.array(vals, dtype=float)


def main():
    log("# Extended panel, 2019Q4-2026Q3, eight BDCs (generated by early_panel.py)\n")
    eu = early_units()
    cov = pd.read_csv(OUT / "early_coverage.csv")
    log("## Parsed HTML schedules (2019Q4-2022Q2)\n")
    log(f"BDC-quarters parsed: {len(cov)}; passed the 2% total check: {int(cov.ok.sum())}. Failed or empty:")
    log(cov[~cov.ok][["ticker", "period", "n_rows", "fv_parsed_bn", "fv_reported_bn"]].round(2).to_string(index=False))
    efl = eu[eu.lien == "first_lien"]
    w = efl.groupby("period").apply(lambda g: (g.fv * ~g.classified).sum() / g.fv.sum())
    log("\nShare of early first-lien fair value whose borrower key is not in data/borrower_class.csv (treated as non-software): "
        + ", ".join(f"{QL[p]} {100 * v:.0f}%" for p, v in w.items()))
    late = load_units(None)
    late = late[late.ticker.isin(BDCS)]
    late["classified"] = True
    cols = ["ticker", "bkey", "lien", "period", "fv", "par", "mark", "software"]
    u = pd.concat([eu[cols], late[cols]], ignore_index=True)
    u["software"] = u.software.fillna(False).astype(bool)
    fl = u[u.lien == "first_lien"].copy()
    d = fund_loans_all(PF)
    qkeys = {p: set(d[d.rep_date == p].bkey) for p in PF}
    tc = price_changes(d)
    log("\nFunds with a report at each date: " + ", ".join(f"{QL[p]} {d[d.rep_date == p].fund.nunique()}" for p in PF))

    ag = aggregate(fl, qkeys, tc)
    # fund index for the lags: the window's own quoted-loan index where it exists; otherwise (the window ending 2019Q4, and
    # windows dropped above) the equal-weighted mean change over all fund borrowers, as long_panel.py does before the tags
    own = dict(zip(ag.t, ag.fund_quoted))
    fidx = {t: own.get(t, tc[tc.t == t].d_traded.clip(-30, 15).mean()) for t in PF[1:]}
    prev = {t: PF[PF.index(t) - 1] for t in PF[1:]}
    ag["fund_lag1"] = [fidx.get(s, np.nan) for s in ag.s]
    ag["fund_lag2"] = [fidx.get(prev.get(s), np.nan) for s in ag.s]
    for c in ["fund_quoted", "mark_quoted", "mark_unquoted"]:
        ag["cum_" + c] = ag[c].cumsum()
    ag.round(6).to_csv(OUT / "early_aggregate.csv", index=False)
    log("\n## Quarterly moves, non-software first-lien loans held by the same BDC at both ends (cents per $ of par)\n")
    log(ag[["window", "fund_quoted", "mark_quoted", "mark_unquoted", "mark_unquoted_eq", "n_quoted", "n_unquoted", "bdcs", "source"]]
        .round(2).to_string(index=False))

    res = []
    samples = [("2019Q4-2026Q3, all windows", ag),
               ("2022Q3-2026Q3 only (like-for-like with the main 0.04)", ag[ag.s >= "2022-09-30"]),
               ("2019Q4-2022Q2 only (HTML schedules)", ag[ag.t <= "2022-06-30"]),
               ("all windows without 2020Q1", ag[ag.t != "2020-03-31"])]
    for lab, a in samples:
        a = a.reset_index(drop=True)
        if len(a) < 5:
            continue
        bu, bq, r = slopes(a)
        bs = boot(a, lambda s: slopes(s)[2])
        be, _, re_ = slopes(a, "mark_unquoted_eq")
        bse = boot(a, lambda s: slopes(s, "mark_unquoted_eq")[2])
        aa = a.dropna(subset=["fund_lag1", "fund_lag2"]).reset_index(drop=True)
        L = aa[["fund_lag1", "fund_lag2"]].values
        lu, lq = lag_sum(aa, L, "mark_unquoted"), lag_sum(aa, L, "mark_quoted")
        bl = boot(aa, lambda s: lag_sum(s, s[["fund_lag1", "fund_lag2"]].values, "mark_unquoted") /
                  lag_sum(s, s[["fund_lag1", "fund_lag2"]].values, "mark_quoted"))
        uu, ud = updown(a, "mark_unquoted")
        qu, qd = updown(a, "mark_quoted")
        bud = boot(a, lambda s: np.array(updown(s, "mark_unquoted")) if (s.fund_quoted > 0).sum() >= 2 and (s.fund_quoted < 0).sum() >= 2
                   else np.array([np.nan, np.nan]))
        res.append(dict(sample=lab, quarters=len(a), slope_unquoted=bu, slope_quoted=bq, ratio=r,
                        ratio_lo=np.nanpercentile(bs, 2.5), ratio_hi=np.nanpercentile(bs, 97.5),
                        slope_unquoted_eq=be, ratio_eq=re_, ratio_eq_lo=np.nanpercentile(bse, 2.5), ratio_eq_hi=np.nanpercentile(bse, 97.5),
                        lagsum_quarters=len(aa), lagsum_unquoted=lu, lagsum_quoted=lq, lagsum_ratio=lu / lq,
                        lagsum_ratio_lo=np.nanpercentile(bl, 2.5), lagsum_ratio_hi=np.nanpercentile(bl, 97.5),
                        up_unquoted=uu, down_unquoted=ud, up_quoted=qu, down_quoted=qd,
                        up_unquoted_lo=np.nanpercentile(bud[:, 0], 2.5), up_unquoted_hi=np.nanpercentile(bud[:, 0], 97.5),
                        down_unquoted_lo=np.nanpercentile(bud[:, 1], 2.5), down_unquoted_hi=np.nanpercentile(bud[:, 1], 97.5),
                        n_up=int((a.fund_quoted > 0).sum()), n_down=int((a.fund_quoted < 0).sum())))
    res = pd.DataFrame(res)
    res.round(6).to_csv(OUT / "early_marketwide.csv", index=False)
    log("\n## Slopes on the fund price change; 95% intervals from 2,000 draws of quarters\n")
    for r in res.itertuples():
        log(f"- {r.sample} ({r.quarters} quarters): unquoted {r.slope_unquoted:.3f}, quoted {r.slope_quoted:.3f}, ratio {r.ratio:.3f} "
            f"[{r.ratio_lo:.3f}, {r.ratio_hi:.3f}]; equal-weighted unquoted {r.slope_unquoted_eq:.3f} (ratio {r.ratio_eq:.3f} "
            f"[{r.ratio_eq_lo:.3f}, {r.ratio_eq_hi:.3f}]); lags 0-2 summed ({r.lagsum_quarters} quarters) unquoted {r.lagsum_unquoted:.3f}, "
            f"quoted {r.lagsum_quoted:.3f}, ratio {r.lagsum_ratio:.3f} [{r.lagsum_ratio_lo:.3f}, {r.lagsum_ratio_hi:.3f}]; "
            f"up/down ({r.n_up} up, {r.n_down} down): unquoted up {r.up_unquoted:.3f} [{r.up_unquoted_lo:.3f}, {r.up_unquoted_hi:.3f}], "
            f"down {r.down_unquoted:.3f} [{r.down_unquoted_lo:.3f}, {r.down_unquoted_hi:.3f}]; quoted up {r.up_quoted:.3f}, down {r.down_quoted:.3f}")
    c = ag.set_index("window")
    log("\n## COVID quarters (cents per $ of par; fund = quoted loans' fund price, quoted / unquoted = BDC marks)\n")
    for wnd in ["2019Q4-2020Q1", "2020Q1-2020Q2", "2020Q2-2020Q3", "2020Q3-2020Q4"]:
        if wnd in c.index:
            log(f"- {wnd}: fund {c.loc[wnd, 'fund_quoted']:+.2f}, quoted marks {c.loc[wnd, 'mark_quoted']:+.2f}, "
                f"unquoted marks {c.loc[wnd, 'mark_unquoted']:+.2f} (equal-weighted {c.loc[wnd, 'mark_unquoted_eq']:+.2f}); "
                f"{int(c.loc[wnd, 'n_quoted'])} quoted / {int(c.loc[wnd, 'n_unquoted'])} unquoted units, {int(c.loc[wnd, 'bdcs'])} BDCs")
    rec = ag[ag.t.isin(["2020-06-30", "2020-09-30", "2020-12-31"])][["fund_quoted", "mark_quoted", "mark_unquoted"]].sum()
    log(f"- 2020Q1-2020Q4 summed: fund {rec.fund_quoted:+.2f}, quoted marks {rec.mark_quoted:+.2f}, unquoted marks {rec.mark_unquoted:+.2f}")
    # levels: BDC marks against fund prices for matched (quoted) first-lien units, and the 2020Q1 move by BDC
    lev = d.groupby(["rep_date", "bkey"]).apply(lambda g: np.average(g.price, weights=g.balance)).rename("fprice").reset_index()
    lv = []
    for p in PER:
        x = fl[fl.period == p].merge(lev[lev.rep_date == p], left_on="bkey", right_on="bkey")
        if len(x):
            gap = x.mark - x.fprice
            lv.append(dict(quarter=QL[p], units=len(x), median_gap=gap.median(), share_within_1c=(gap.abs() < 1).mean(),
                           bdc_mark=np.average(x.mark, weights=x.par), fund_price=np.average(x.fprice, weights=x.par)))
    lv = pd.DataFrame(lv)
    lv.round(4).to_csv(OUT / "early_quoted_levels.csv", index=False)
    log("\n## Matched first-lien units: BDC mark against fund price level (par-weighted), by quarter\n")
    log(lv.round(2).to_string(index=False))
    a = fl[fl.period == "2019-12-31"][["ticker", "bkey", "mark", "par"]].merge(
        fl[fl.period == "2020-03-31"][["ticker", "bkey", "mark"]], on=["ticker", "bkey"], suffixes=("_s", "_t"))
    a = a.merge(tc[tc.t == "2020-03-31"][["bkey", "d_traded"]], on="bkey")
    a["dm"] = a.mark_t - a.mark_s
    byb = a.groupby("ticker").apply(lambda g: pd.Series(dict(units=len(g), bdc_mark_change=np.average(g.dm, weights=g.par),
                                                               fund_price_change=np.average(g.d_traded.clip(-30, 15), weights=g.par))))
    byb.round(4).to_csv(OUT / "early_covid_quoted_by_bdc.csv")
    log("\n## 2019Q4-2020Q1, quoted first-lien units (all sectors): BDC mark change vs fund price change by BDC\n")
    log(byb.round(2).to_string())
    (OUT / "early_results.md").write_text("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
