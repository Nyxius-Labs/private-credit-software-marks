"""Dollar size of the software markdown not passed through to unquoted marks, BDC by BDC, and the transfer to
investors who redeemed from non-traded BDCs at NAV (added after the 2026-12-07 review).

Run from the repo root: python3 code/dollar_gap.py > output/dollar_gap.log   (offline; after long_panel.py, and after
code/fetch_tenders.py has written output/tender_summary.csv for the transfer part)
Outputs: output/dollar_gap_bdc.csv, output/dollar_gap.csv, output/dollar_transfer.csv

Gap, quarter t (2026Q1, Q2, Q3), relative to syndicated loan prices:
  gap_b,t = sum over unquoted first-lien software units of BDC b held at 2025Q4 and still held at t of par_i x (tau_Q,t - tau_U,t) / 100,
where tau_Q,t and tau_U,t are the par-weighted quoted and unquoted software effects (software minus non-software change since 2025Q4,
same BDC, estimated here with long_panel.ratio_spec on the same frame as output/traded_quoted_did.csv). This is what the BDC's NAV would have fallen by in addition if its unquoted
software loans had been marked down, relative to its non-software loans, as much as its quoted software loans were. It
assumes syndicated prices are the right benchmark, which the paper cannot test. A BDC-specific version replaces tau_U,t
with the BDC's own unquoted software effect. Intervals: borrower bootstrap of tau_Q,t - tau_U,t (1,000 draws). The general move (non-software
quoted minus unquoted change) is estimated within BDC, applied to all unquoted first-lien par (software and other) as gen_bn, and is not part of the software gap.
Transfer to redeeming investors in a tender priced at the NAV of quarter end t: amount repurchased x gap_b,t / NAV_b,t.
"""
import pathlib, sys, warnings
import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from analysis import BASE, EXTENSION, load_units  # noqa: E402
import long_panel as lp  # noqa: E402

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
QS = ["2026-03-31", "2026-06-30", "2026-09-30"]
QL = {"2026-03-31": "2026Q1", "2026-06-30": "2026Q2", "2026-09-30": "2026Q3"}
lp.RNG = np.random.default_rng(20261209)


def frame(fl, qset, p):
    b0 = fl[fl.period == BASE].set_index(["ticker", "bkey"])[["mark", "par"]]
    cur = fl[fl.period == p].set_index(["ticker", "bkey"])
    j = cur[["mark", "software"]].join(b0, rsuffix="_0", how="inner").reset_index()
    j["dmark"] = j.mark - j.mark_0
    j["q"] = j.bkey.isin(qset).astype(int)
    j["sw"] = j.software.fillna(False).astype(int)
    j["sw_q"] = j.sw * j.q
    return j


def main():
    fl, d, tc, qkeys = lp.build()
    q = set(qkeys[BASE])
    # BDC chars: net assets at 2025Q4 (data/bdc_chars.csv); NAV at later quarter ends from the XBRL net assets if
    # data/level3_rollforward.csv is not available we keep the 2025Q4 value
    ch = pd.read_csv(ROOT / "data/bdc_chars.csv").set_index("ticker")
    # extension BDCs (non-traded, 2025Q1 on), same unit definitions; their lien class is read more loosely (see paper)
    # As in long_panel.py section 7: HLEND and ASIF print the lien class only in section headers the parser does not
    # reach, so for the five added BDCs unlabelled debt rows (lien "other") are counted with first lien.
    ext = load_units(None, extension=True)
    ext = ext[ext.ticker.isin(EXTENSION) & ext.lien.isin(["first_lien", "other"])]
    ext = ext.groupby(["ticker", "bkey", "period"]).agg(fv=("fv", "sum"), par=("par", "sum"), software=("software", "first")).reset_index()
    ext["mark"] = 100 * ext.fv / ext.par
    ext["software"] = ext.software.fillna(False).astype(bool)
    allfl = pd.concat([fl, ext[fl.columns.intersection(ext.columns)]], ignore_index=True)
    rows, tot = [], []
    for p in QS:
        j = frame(fl, q, p)
        # par-weighted effects, since the gap is applied to par (methods review); unit-weighted kept for reference
        bu, bq = lp.ratio_spec(j, "par")
        gapc = bu - bq                              # cents per dollar of par, positive
        bu_u, bq_u = lp.ratio_spec(j)
        bs = lp.boot_clusters(j, "bkey", 1000, lambda s: (lambda a: a[0] - a[1])(lp.ratio_spec(s, "par")))
        lo, hi = np.percentile(bs, 2.5), np.percentile(bs, 97.5)
        # general move: par-weighted change of unquoted minus quoted non-software loans within BDC (BDC fixed effects, as
        # for the software effects); it is not netted out of the software gap and applies to all unquoted par
        ns = j[j.sw == 0]
        gen_c = -lp.fast_b(ns, "dmark", ["q"], "ticker", "par")[0]
        ja = frame(allfl, q, p)
        # each BDC's own unquoted software effect (software minus non-software among unquoted units, mean difference)
        for t, x in ja.groupby("ticker"):
            u = x[x.q == 0]
            usw = u[u.sw == 1]
            own = usw.dmark.mean() - u[u.sw == 0].dmark.mean() if len(usw) >= 5 else np.nan
            nav = ch.loc[t, "net_assets_bn"] * 1e9 if t in ch.index else np.nan
            # exposure: unquoted software first-lien par held at 2025Q4, the start of every window (so a filing that the
            # parser reads only in part at a later date, such as HLEND's 2026Q1 10-Q, does not shrink it)
            b0x = allfl[(allfl.period == BASE) & (allfl.ticker == t)]
            par_u0 = b0x[b0x.software.astype(bool) & ~b0x.bkey.isin(q)].par.sum()
            # exposure: 2025Q4 par of unquoted software units still held at p (loans that left the book carry no NAV
            # gap). If the filing at p was read only in part (captured 2025Q4-unit par below half, e.g. HLEND 2026Q1),
            # fall back to all 2025Q4 unquoted software par and flag it.
            held_par = x.par.sum() / b0x.par.sum() if b0x.par.sum() else np.nan
            partial = bool(held_par < 0.5)
            par_u = par_u0 if partial else usw.par.sum()
            par_n = x[(x.q == 0) & (x.sw == 0)].par.sum() if not partial else b0x[~b0x.software.astype(bool) & ~b0x.bkey.isin(q)].par.sum()
            rows.append(dict(ticker=t, quarter=QL[p], non_traded=bool(ch.loc[t, "non_traded"]) if t in ch.index else np.nan,
                             in_main_sample=t not in EXTENSION, nav_2025q4_bn=nav / 1e9,
                             unq_sw_units=len(usw), unq_sw_units_2025q4=int((b0x.software.astype(bool) & ~b0x.bkey.isin(q)).sum()), unq_sw_par_bn=par_u / 1e9, unq_sw_par_2025q4_bn=par_u0 / 1e9, partial_filing=partial, unq_nonsw_par_bn=par_n / 1e9, gen_bn=(par_n + par_u) * gen_c / 100 / 1e9, q_sw_units=int(x.sw_q.sum()),
                             gap_cents=gapc, gap_bn=par_u * gapc / 100 / 1e9, gap_pct_nav=100 * par_u * gapc / 100 / nav,
                             gap_bn_lo=par_u * lo / 100 / 1e9, gap_bn_hi=par_u * hi / 100 / 1e9,
                             own_unq_sw_effect=own, gap_own_bn=par_u * (own - bq) / 100 / 1e9 if np.isfinite(own) else np.nan))
        main = [r for r in rows if r["quarter"] == QL[p] and r["in_main_sample"]]
        par_main = sum(r["unq_sw_par_bn"] for r in main)
        nav_main = sum(r["nav_2025q4_bn"] for r in main)
        tot.append(dict(quarter=QL[p], tau_unquoted=-bu, tau_quoted=-bq, tau_unquoted_unitw=-bu_u, tau_quoted_unitw=-bq_u,
                        gen_cents=gen_c, gen_bn=sum(r["gen_bn"] for r in main), gap_cents=gapc, gap_cents_lo=lo, gap_cents_hi=hi,
                        unq_sw_par_bn=par_main, gap_bn=par_main * gapc / 100, gap_bn_lo=par_main * lo / 100, gap_bn_hi=par_main * hi / 100,
                        nav_bn=nav_main, gap_pct_nav=100 * par_main * gapc / 100 / nav_main,
                        gap_own_bn=sum(r["gap_own_bn"] for r in main if np.isfinite(r["gap_own_bn"])),
                        nav_bn_bdcs_with_own=sum(r["nav_2025q4_bn"] for r in main if np.isfinite(r["gap_own_bn"]))))
    bdc = pd.DataFrame(rows)
    bdc.round(6).to_csv(OUT / "dollar_gap_bdc.csv", index=False)
    tot = pd.DataFrame(tot)
    tot.round(6).to_csv(OUT / "dollar_gap.csv", index=False)
    print("# Dollar gap (generated by dollar_gap.py)\n")
    print("Main sample (27 BDCs), par-weighted software effects since 2025Q4 (unit-weighted shown for reference); gap in $bn of NAV "
          "relative to syndicated prices, on 2025Q4 par of unquoted software units still held. gen_*: the general (non-software) "
          "move, quoted minus unquoted non-software par-weighted change within BDC, on all unquoted first-lien par still held:")
    print(tot.round(3).to_string(index=False))
    print("\nBDC by BDC, 2026Q1:")
    print(bdc[bdc.quarter == "2026Q1"].sort_values("gap_bn", ascending=False).round(3).to_string(index=False))
    # ---------------------------------------------------------------- transfer to redeeming investors
    ts = OUT / "tender_summary.csv"
    if not ts.exists():
        print("\noutput/tender_summary.csv not found: run code/fetch_tenders.py first; transfer not computed.")
        return
    t = pd.read_csv(ts)
    t = t[t.quarter.isin(QL.values())]
    out = []
    for r in t.itertuples():
        g = bdc[(bdc.ticker == r.ticker) & (bdc.quarter == r.quarter)]
        if g.empty or not np.isfinite(r.amount_paid):
            continue
        g = g.iloc[0]
        # NAV: XBRL net assets at the quarter end on or after the tender's NAV date (fetch_tenders.py); else 2025Q4
        nav = r.nav_xbrl if np.isfinite(r.nav_xbrl) else g.nav_2025q4_bn * 1e9
        pct = g.gap_bn * 1e9 / nav
        out.append(dict(ticker=r.ticker, quarter=r.quarter, valuation_date=r.valuation_date, repurchased_usd_m=r.amount_paid / 1e6,
                        nav_bn=nav / 1e9, repurchased_pct_nav=100 * r.amount_paid / nav, requests_pct_nav=r.requests_pct_nav,
                        gap_pct_nav=100 * pct, transfer_usd_m=r.amount_paid * pct / 1e6, transfer_pct_nav=100 * r.amount_paid * pct / nav,
                        transfer_lo_usd_m=r.amount_paid * g.gap_bn_lo * 1e9 / nav / 1e6,
                        transfer_hi_usd_m=r.amount_paid * g.gap_bn_hi * 1e9 / nav / 1e6))
    tr = pd.DataFrame(out)
    tr.round(6).to_csv(OUT / "dollar_transfer.csv", index=False)
    print("\nTransfer to investors who redeemed at NAV (tenders priced at the quarter-end NAV), relative to syndicated prices:")
    print(tr.round(3).to_string(index=False))
    print(f"\nTotal over {tr.ticker.nunique()} BDCs and {len(tr)} tenders: ${tr.transfer_usd_m.sum():.0f}m "
          f"(range ${tr.transfer_lo_usd_m.sum():.0f}m to ${tr.transfer_hi_usd_m.sum():.0f}m, summing per-tender 95% bounds); per tender {tr.transfer_pct_nav.min():.3f}% to "
          f"{tr.transfer_pct_nav.max():.3f}% of NAV.")


if __name__ == "__main__":
    main()
