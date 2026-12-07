"""Kill test: did BDCs mark down loans to software borrowers that AI launches target?

Run from the repo root: python3 code/analysis.py
Inputs: data/positions.csv.gz (build_panel.py), data/borrower_class.csv (classify.py), data/nav.csv (fetch_nav.py),
        data/raw/daily/*.json (fetch_prices.py), data/exposure_map.csv
Outputs: output/results.md, output/*.csv, figures/*.png
"""
import json, pathlib, warnings
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy.stats import norm
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT, FIG = ROOT / "output", ROOT / "figures"
P = ["2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]
QL = {p: f"{p[:4]}Q{(int(p[5:7]) - 1) // 3 + 1}" for p in P}
BASE = "2025-12-31"
LOG = []


def log(s=""):
    print(s)
    LOG.append(str(s))


# ----------------------------------------------------------------------------- data
EXTENSION = {"HLEND", "OCIC", "ADS", "ASIF", "GCRED"}   # non-traded BDCs used only in long_panel.py, section 7


def load_units(periods=P, extension=False):
    """BDC x borrower x lien units. periods=None keeps every quarter in the panel (2022Q3 on); the default keeps the
    seven quarters 2025Q1-2026Q3 that the main analysis uses."""
    d = pd.read_csv(ROOT / "data/positions.csv.gz", low_memory=False)
    if periods is not None:
        d = d[d.period.isin(periods)]
    if not extension:
        d = d[~d.ticker.isin(EXTENSION)]
    b = pd.read_csv(ROOT / "data/borrower_class.csv", index_col=0)
    d = d[d.usd_par & (d.fv > 0) & (d.par > 0) & (d.cost > 0)]
    d = d[(d.fv_par > 0.02) & (d.fv_par <= 1.25)]
    d["pik"] = d.pik_rate.fillna(0) > 0
    u = d.groupby(["ticker", "bkey", "lien", "period"]).agg(fv=("fv", "sum"), par=("par", "sum"), cost=("cost", "sum"),
                                                          pik=("pik", "max"), n_pos=("fv", "size")).reset_index()
    u["mark"] = 100 * u.fv / u.par            # cents per dollar of par
    u["mark_cost"] = 100 * u.fv / u.cost
    u = u.join(b[["software", "category", "targeted", "broad_saas", "hit_2026q1", "placebo_sector", "source"]], on="bkey")
    u["group"] = np.select([u.targeted, u.software], ["targeted_sw", "other_sw"], "non_sw")
    return u


def _vol2025(s):
    s = s[(s.index > "2024-12-31") & (s.index <= "2025-12-31")]
    return np.log(s).diff().std() * np.sqrt(252)


def prices():
    """Daily Yahoo prices from data/raw/daily/*.json when present; they are also summarised into
    data/prices_derived.csv (quarter-end adjusted and raw closes, dividends, 2025 volatility), which is all the
    analysis needs. Without data/raw/ (a fresh clone), the summary is read instead, so results run offline."""
    out = {}
    files = sorted((ROOT / "data/raw/daily").glob("*.json"))
    if not files:
        d = pd.read_csv(ROOT / "data/prices_derived.csv")
        for t, g in d.groupby("ticker"):
            ser = {k: pd.Series(x.value.values, index=pd.to_datetime(x.date)) for k, x in g.groupby("field")}
            out[t] = dict(adj=ser.get("adj", pd.Series(dtype=float)), close=ser.get("close", pd.Series(dtype=float)),
                          divs=ser.get("div", pd.Series(dtype=float)),
                          vol2025=float(ser["vol2025"].iloc[0]) if "vol2025" in ser else np.nan)
        return out
    rows = []
    for f in files:
        try:
            r = json.load(open(f))["chart"]["result"][0]
        except Exception:
            continue
        ts = pd.to_datetime(r["timestamp"], unit="s").normalize()
        q = r["indicators"]
        adj = q["adjclose"][0]["adjclose"] if "adjclose" in q else q["quote"][0]["close"]
        s = pd.Series(adj, index=ts).dropna()
        s = s[~s.index.duplicated()]
        divs = pd.Series({pd.to_datetime(int(k), unit="s").normalize(): v["amount"] for k, v in (r.get("events", {}).get("dividends", {}) or {}).items()})
        close = pd.Series(q["quote"][0]["close"], index=ts).dropna()
        close = close[~close.index.duplicated()]
        out[f.stem] = dict(adj=s, close=close, divs=divs, vol2025=_vol2025(s))
        for p in P:
            rows += [(f.stem, "adj", p, at(s, p)), (f.stem, "close", p, at(close, p))]
        for dt, v in divs.items():
            if pd.Timestamp(P[0]) < dt <= pd.Timestamp(P[-1]):
                rows.append((f.stem, "div", dt.strftime("%Y-%m-%d"), v))
        rows.append((f.stem, "vol2025", P[0], out[f.stem]["vol2025"]))
    pd.DataFrame(rows, columns=["ticker", "field", "date", "value"]).to_csv(ROOT / "data/prices_derived.csv", index=False, float_format="%.12g")
    return out


def at(s, date):
    s = s[s.index <= pd.Timestamp(date)]
    return s.iloc[-1] if len(s) else np.nan


# ----------------------------------------------------------------------------- Merton
def merton_debt(V, L, sig, T=5.0, r=0.04):
    """Debt value with face F = L*exp(rT) (so L is the default-free PV of debt per unit of asset value at V=1)."""
    F = L * np.exp(r * T)
    d1 = (np.log(V / F) + (r + 0.5 * sig ** 2) * T) / (sig * np.sqrt(T))
    d2 = d1 - sig * np.sqrt(T)
    E = V * norm.cdf(d1) - F * np.exp(-r * T) * norm.cdf(d2)
    return V - E


def merton_markdown(R_A, L, sig, mark0=98.0, T=5.0):
    """Model change in cents per dollar of par when asset value moves by R_A from V=1."""
    return mark0 * (merton_debt(1 + R_A, L, sig, T) / merton_debt(1.0, L, sig, T) - 1)


def fe_reg(df, y, x, fe="ticker", cl="bkey"):
    f = f"{y} ~ {x} + C({fe})"
    m = smf.ols(f, data=df).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(df[cl])[0]})
    return m


def main():
    OUT.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
    u = load_units()
    fl = u[u.lien == "first_lien"].copy()

    # ---------------- coverage
    log("# BDC AI marks pilot: results (generated by analysis.py)\n")
    cov = pd.read_csv(OUT / "coverage.csv")
    cov = cov[cov.period.isin(P) & ~cov.ticker.isin(EXTENSION)]
    log("## Coverage\n")
    log(f"- BDCs: {cov.ticker.nunique()}; BDC-quarters parsed: {len(cov)} of {cov.ticker.nunique() * 7}; quarters {QL[P[0]]} to {QL[P[-1]]}.")
    cq = cov.groupby("period").agg(positions=("n_positions", "sum"), fv_bn=("fv_bn", "sum"))
    log(f"- Position rows with fair value, cost and principal: {int(cq.positions.sum()):,} (per quarter {int(cq.positions.min()):,} to {int(cq.positions.max()):,}); fair value per quarter ${cq.fv_bn.min():.0f}bn to ${cq.fv_bn.max():.0f}bn.")
    ub = u[u.period == BASE]
    log(f"- Analysis units (BDC x borrower x lien, USD par, 2% < FV/par <= 125%) at 2025Q4: {len(ub):,}; borrowers {ub.bkey.nunique():,}; FV ${ub.fv.sum() / 1e9:.0f}bn.")
    fb = fl[fl.period == BASE]
    for g in ["targeted_sw", "other_sw", "non_sw"]:
        x = fb[fb.group == g]
        log(f"  - first lien, {g}: {len(x):,} BDC-borrower units, {x.bkey.nunique():,} borrowers, FV ${x.fv.sum() / 1e9:.1f}bn")
    log(f"- Software share of first-lien FV at 2025Q4: {fb[fb.software].fv.sum() / fb.fv.sum():.1%}; targeted share: {fb[fb.targeted].fv.sum() / fb.fv.sum():.1%}.")

    # ---------------- K1 raw marks
    log("\n## K1. Raw marks by quarter (first lien, par-weighted FV/par, cents)\n")
    def wmark(x):
        return 100 * x.fv.sum() / x.par.sum()
    k1 = fl.groupby(["period", "group"]).apply(wmark).unstack()
    k1["placebo_sector"] = fl[fl.placebo_sector].groupby("period").apply(wmark)
    k1["all_software"] = fl[fl.software].groupby("period").apply(wmark)
    # equal-weighted median, and a balanced panel of units present in every quarter
    bal = fl.groupby(["ticker", "bkey"]).period.transform("nunique") == 7
    k1b = fl[bal].groupby(["period", "group"]).apply(wmark).unstack().add_suffix("_balanced")
    k1 = k1.join(k1b)
    k1.index = [QL[p] for p in k1.index]
    k1.round(2).to_csv(OUT / "k1_marks_by_quarter.csv")
    log(k1.round(2).to_string())
    ch = (k1.loc["2026Q1"] - k1.loc["2025Q4"]).round(2)
    log(f"\nChange 2025Q4 to 2026Q1 (cents): " + "; ".join(f"{k} {v:+.2f}" for k, v in ch.items()))
    ch3 = (k1.loc["2026Q3"] - k1.loc["2025Q4"]).round(2)
    log(f"Change 2025Q4 to 2026Q3 (cents): " + "; ".join(f"{k} {v:+.2f}" for k, v in ch3.items()))

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.6))
    xs = list(k1.index)
    for c, col, lab in [("targeted_sw_balanced", "#c0392b", "Software, AI-targeted category"), ("other_sw_balanced", "#e67e22", "Other software"),
                        ("non_sw_balanced", "#2c3e50", "Not software")]:
        ax[0].plot(xs, k1[c], marker="o", color=col, label=lab)
    ax[0].set_title("First-lien loans: fair value per $ of par (cents)\nbalanced panel, par-weighted", fontsize=10)
    ax[0].axvline(3.5, color="grey", ls=":", lw=1); ax[0].legend(fontsize=8); ax[0].tick_params(axis="x", labelsize=8)
    for c, col, lab in [("targeted_sw", "#c0392b", "Software, AI-targeted"), ("other_sw", "#e67e22", "Other software"), ("non_sw", "#2c3e50", "Not software"),
                        ("placebo_sector", "#7f8c8d", "Placebo sectors")]:
        ax[1].plot(xs, k1[c] - k1.loc["2025Q4", c], marker="o", color=col, label=lab)
    ax[1].axhline(0, color="k", lw=0.5); ax[1].axvline(3.5, color="grey", ls=":", lw=1)
    ax[1].set_title("Change since 2025Q4 (cents per $ of par), all units", fontsize=10); ax[1].legend(fontsize=8); ax[1].tick_params(axis="x", labelsize=8)
    fig.text(0.01, 0.01, "Source: 10-Q/10-K XBRL schedules of investments of 26 BDCs, SEC EDGAR. Dotted line: Claude Cowork / plugins (Jan-Feb 2026).", fontsize=7)
    fig.tight_layout(rect=[0, 0.03, 1, 1]); fig.savefig(FIG / "fig1_raw_marks.png", dpi=150); plt.close(fig)

    # ---------------- K2 within BDC-quarter DiD on changes since 2025Q4
    log("\n## K2. Change in mark since 2025Q4, same BDC-borrower-lien unit (cents per $ par)\n")
    log("OLS of the change on group dummies (base: non-software) with BDC fixed effects (each regression is one quarter, so this is BDC x quarter FE); SE clustered by borrower.\n")
    base = u[u.period == BASE].set_index(["ticker", "bkey", "lien"])[["mark", "mark_cost", "pik"]]
    rows, es = [], []
    for p in P:
        if p == BASE:
            continue
        cur = u[u.period == p].set_index(["ticker", "bkey", "lien"])
        j = cur.join(base, rsuffix="_0", how="inner").reset_index()
        j["dmark"] = (j.mark - j.mark_0) if p > BASE else (j.mark_0 - j.mark)  # pre-periods: change from p to 2025Q4
        j["dmark_cost"] = (j.mark_cost - j.mark_cost_0) if p > BASE else (j.mark_cost_0 - j.mark_cost)
        j["tg"] = j.targeted.astype(int); j["osw"] = (j.software & ~j.targeted).astype(int)
        j["q1hit"] = j.hit_2026q1.astype(int); j["tg_other"] = (j.targeted & ~j.hit_2026q1).astype(int)
        jf = j[j.lien == "first_lien"]
        m = fe_reg(jf, "dmark", "tg + osw")
        mc = fe_reg(jf, "dmark_cost", "tg + osw")
        sw = jf[jf.software]
        ms = fe_reg(sw, "dmark", "tg") if sw.ticker.nunique() > 1 else None
        jf = jf.assign(swd=jf.software.fillna(False).astype(int))
        msw = fe_reg(jf, "dmark", "swd")                      # all software as one treated group
        jw2 = jf.copy(); jw2["dmark"] = jw2.dmark.clip(jw2.dmark.quantile(0.01), jw2.dmark.quantile(0.99))
        msww = fe_reg(jw2, "dmark", "swd")
        mq = fe_reg(jf, "dmark", "q1hit + tg_other + osw")
        jw = jf.copy(); jw["dmark"] = jw.dmark.clip(jw.dmark.quantile(0.01), jw.dmark.quantile(0.99))
        mw = fe_reg(jw, "dmark", "tg + osw")
        rows.append(dict(window=f"{QL[p]} vs 2025Q4" if p > BASE else f"{QL[p]} to 2025Q4", n=len(jf), borrowers=jf.bkey.nunique(),
                         n_tg=int(jf.tg.sum()), n_osw=int(jf.osw.sum()),
                         mean_non=jf[jf.tg + jf.osw == 0].dmark.mean(), mean_tg=jf[jf.tg == 1].dmark.mean(), mean_osw=jf[jf.osw == 1].dmark.mean(),
                         b_tg=m.params["tg"], se_tg=m.bse["tg"], b_osw=m.params["osw"], se_osw=m.bse["osw"],
                         b_tg_wins=mw.params["tg"], se_tg_wins=mw.bse["tg"],
                         b_tg_cost=mc.params["tg"], se_tg_cost=mc.bse["tg"],
                         b_tg_within_sw=ms.params["tg"] if ms is not None else np.nan, se_tg_within_sw=ms.bse["tg"] if ms is not None else np.nan,
                         b_sw=msw.params["swd"], se_sw=msw.bse["swd"], b_sw_wins=msww.params["swd"], se_sw_wins=msww.bse["swd"],
                         n_sw=int(jf.swd.sum()), mean_sw=jf[jf.swd == 1].dmark.mean(),
                         b_q1hit=mq.params["q1hit"], se_q1hit=mq.bse["q1hit"], b_tg_later=mq.params["tg_other"], se_tg_later=mq.bse["tg_other"]))
        es.append((p, m.params["tg"], m.bse["tg"], m.params["osw"], m.bse["osw"]))
        if p == "2026-03-31":
            k2_q1 = jf.copy()
    k2 = pd.DataFrame(rows)
    k2.round(6).to_csv(OUT / "k2_did.csv", index=False)
    show = k2[["window", "n", "borrowers", "n_tg", "mean_non", "mean_tg", "mean_osw", "b_tg", "se_tg", "b_osw", "se_osw", "b_tg_within_sw", "se_tg_within_sw"]]
    log(show.round(2).to_string(index=False))
    log("\nVariants (targeted coefficient, SE): winsorized 1/99; FV/cost instead of FV/par; Q1-2026-hit categories vs later-hit categories")
    log("\nAll software as one treated group (coefficient vs non-software, SE; winsorized 1/99):")
    log(k2[["window", "n_sw", "mean_sw", "b_sw", "se_sw", "b_sw_wins", "se_sw_wins"]].round(2).to_string(index=False))
    log(k2[["window", "b_tg_wins", "se_tg_wins", "b_tg_cost", "se_tg_cost", "b_q1hit", "se_q1hit", "b_tg_later", "se_tg_later"]].round(2).to_string(index=False))

    fig, ax = plt.subplots(figsize=(7.5, 4.3))
    e = pd.DataFrame(es, columns=["p", "b_tg", "se_tg", "b_osw", "se_osw"])
    e = pd.concat([e, pd.DataFrame([[BASE, 0, 0, 0, 0]], columns=e.columns)]).sort_values("p")
    xx = np.arange(len(e))
    ax.errorbar(xx - 0.06, e.b_tg, yerr=1.96 * e.se_tg, fmt="o-", color="#c0392b", capsize=3, label="Software, AI-targeted category")
    ax.errorbar(xx + 0.06, e.b_osw, yerr=1.96 * e.se_osw, fmt="s--", color="#e67e22", capsize=3, label="Other software")
    ax.axhline(0, color="k", lw=0.6); ax.axvline(3.5, color="grey", ls=":", lw=1)
    ax.set_xticks(xx); ax.set_xticklabels([QL[p] for p in e.p], fontsize=8)
    ax.set_ylabel("cents per $ of par, vs non-software"); ax.legend(fontsize=8)
    ax.set_title("Mark change relative to 2025Q4, same lender and borrower\n(BDC fixed effects, 95% CI clustered by borrower)", fontsize=10)
    fig.tight_layout(); fig.savefig(FIG / "fig2_event_study.png", dpi=150); plt.close(fig)

    # ---------------- concentration and attrition
    log("\n## K2c. Which borrowers drive it, and attrition\n")
    j = k2_q1
    tg = j[j.tg == 1].copy()
    tg["contrib"] = tg.dmark * tg.par / tg.par.sum()
    bc = tg.groupby("bkey").agg(category=("category", "first"), n_bdc=("ticker", "nunique"), par_m=("par", lambda x: x.sum() / 1e6),
                                dmark=("dmark", "mean"), contrib=("contrib", "sum")).sort_values("contrib")
    bc.round(2).to_csv(OUT / "k2c_targeted_contributors_2026q1.csv")
    log(f"Par-weighted mean change of targeted units, 2025Q4 to 2026Q1: {tg.contrib.sum():.2f} cents; the 5 largest negative contributors account for {bc.contrib.head(5).sum():.2f}.")
    log(bc.head(10).round(2).to_string())
    for k in [3, 5, 10]:
        drop = set(bc.index[:k])
        m = fe_reg(j[~j.bkey.isin(drop)], "dmark", "tg + osw")
        log(f"- dropping the {k} most negative targeted borrowers: targeted coefficient {m.params['tg']:.2f} (SE {m.bse['tg']:.2f})")
    med = j.groupby(np.select([j.tg == 1, j.osw == 1], ["targeted_sw", "other_sw"], "non_sw")).dmark.agg(["median", lambda x: (x < -1).mean(), "size"])
    med.columns = ["median_dmark", "share_down_more_than_1c", "n"]
    log("\nDistribution of 2026Q1 changes:")
    log(med.round(3).to_string())
    b4 = fl[fl.period == BASE].set_index(["ticker", "bkey", "lien"])
    for p in ["2026-03-31", "2026-09-30"]:
        nxt = set(fl[fl.period == p].set_index(["ticker", "bkey", "lien"]).index)
        b4["survive"] = [i in nxt for i in b4.index]
        sv = b4.groupby("group").survive.mean()
        log(f"- share of 2025Q4 first-lien units still held at {QL[p]}: " + "; ".join(f"{k} {v:.3f}" for k, v in sv.items()))

    # ---------------- K2b dispersion across BDCs for the same borrower
    log("\n## K2b. Do lenders disagree more about targeted borrowers? (first lien, borrowers held by 2+ BDCs)\n")
    g = fl.groupby(["bkey", "period"]).agg(sd=("mark", "std"), n=("mark", "size"), mean=("mark", "mean"), targeted=("targeted", "first"),
                                          software=("software", "first")).reset_index()
    g = g[g.n >= 2]
    g["group"] = np.select([g.targeted, g.software], ["targeted_sw", "other_sw"], "non_sw")
    disp = g.groupby(["period", "group"]).sd.mean().unstack()
    disp["n_targeted"] = g[g.group == "targeted_sw"].groupby("period").size()
    disp["n_other_sw"] = g[g.group == "other_sw"].groupby("period").size()
    disp.index = [QL[p] for p in disp.index]
    disp.round(6).to_csv(OUT / "k2b_dispersion.csv")
    log(disp.round(2).to_string())
    gw = g.pivot_table(index="bkey", columns="period", values="sd")
    gi = g.drop_duplicates("bkey").set_index("bkey")
    dd = []
    for p in ["2026-03-31", "2026-06-30", "2026-09-30", "2025-09-30"]:
        a, bq = (BASE, p) if p > BASE else (p, BASE)
        z = (gw[bq] - gw[a]).dropna().rename("dsd").to_frame().join(gi[["targeted", "software"]])
        z["tg"] = z.targeted.astype(int); z["osw"] = (z.software & ~z.targeted).astype(int)
        m = smf.ols("dsd ~ tg + osw", data=z).fit(cov_type="HC1")
        dd.append(dict(window=f"{QL[a]} to {QL[bq]}", n=len(z), n_tg=int(z.tg.sum()), b_tg=m.params["tg"], se_tg=m.bse["tg"], b_osw=m.params["osw"], se_osw=m.bse["osw"]))
    dd = pd.DataFrame(dd)
    dd.round(6).to_csv(OUT / "k2b_dispersion_did.csv", index=False)
    log("\nChange in cross-BDC SD of marks for the same borrower, regressed on group (base non-software, HC1 SE):")
    log(dd.round(3).to_string(index=False))

    # ---------------- PIK incidence
    log("\n## PIK incidence (share of first-lien units with a PIK rate tagged), by group\n")
    pk = fl.groupby(["period", "group"]).pik.mean().unstack()
    pk.index = [QL[p] for p in pk.index]
    pk.round(6).to_csv(OUT / "pik_by_group.csv")
    log(pk.round(3).to_string())
    # deep markdowns as a non-accrual proxy (non-accrual status is not tagged in XBRL)
    da = fl.assign(deep=fl.mark < 80).groupby(["period", "group"]).deep.mean().unstack()
    da.index = [QL[p] for p in da.index]
    da.round(6).to_csv(OUT / "deep_markdown_share.csv")
    log("\nShare of first-lien units marked below 80 cents (non-accrual proxy):")
    log(da.round(3).to_string())

    # ---------------- K4 placebos
    log("\n## K4. Placebos\n")
    pl = []
    # (a) fake shock 2025Q2 -> 2025Q3, same specification
    for a, bq in [("2025-06-30", "2025-09-30"), ("2025-03-31", "2025-06-30"), ("2025-09-30", BASE)]:
        A = u[u.period == a].set_index(["ticker", "bkey", "lien"])[["mark"]]
        B = u[(u.period == bq) & (u.lien == "first_lien")].set_index(["ticker", "bkey", "lien"])
        j = B.join(A, rsuffix="_0", how="inner").reset_index()
        j["dmark"] = j.mark - j.mark_0; j["tg"] = j.targeted.astype(int); j["osw"] = (j.software & ~j.targeted).astype(int)
        m = fe_reg(j, "dmark", "tg + osw")
        pl.append(dict(test=f"fake shock {QL[a]} to {QL[bq]}", n=len(j), b=m.params["tg"], se=m.bse["tg"], note="targeted vs non-software"))
    # (b) placebo sector vs other non-software, real shock window
    for p in ["2026-03-31", "2026-09-30"]:
        B = u[(u.period == p) & (u.lien == "first_lien")].set_index(["ticker", "bkey", "lien"])
        j = B.join(base[["mark"]], rsuffix="_0", how="inner").reset_index()
        j = j[~j.software]
        j["dmark"] = j.mark - j.mark_0; j["ps"] = j.placebo_sector.astype(int)
        m = fe_reg(j, "dmark", "ps")
        pl.append(dict(test=f"placebo sectors vs other non-software, 2025Q4 to {QL[p]}", n=len(j), b=m.params["ps"], se=m.bse["ps"], note="AI should not touch"))
    # (c) second lien vs first lien among software borrowers
    for p in ["2026-03-31", "2026-09-30"]:
        B = u[(u.period == p) & u.lien.isin(["first_lien", "second_lien"])].set_index(["ticker", "bkey", "lien"])
        j = B.join(base[["mark"]], rsuffix="_0", how="inner").reset_index()
        j["dmark"] = j.mark - j.mark_0; j["sl"] = (j.lien == "second_lien").astype(int)
        jsw = j[j.software]
        m = fe_reg(jsw, "dmark", "sl")
        pl.append(dict(test=f"second vs first lien, software borrowers, 2025Q4 to {QL[p]}", n=len(jsw), b=m.params["sl"], se=m.bse["sl"],
                       note=f"{int(jsw.sl.sum())} second-lien units"))
        mn = fe_reg(j[~j.software], "dmark", "sl")
        pl.append(dict(test=f"second vs first lien, non-software, 2025Q4 to {QL[p]}", n=int((~j.software).sum()), b=mn.params["sl"], se=mn.bse["sl"],
                       note=f"{int(j[~j.software].sl.sum())} second-lien units"))
    pl = pd.DataFrame(pl)
    pl.round(6).to_csv(OUT / "k4_placebos.csv", index=False)
    log(pl.round(2).to_string(index=False))

    # ---------------- listed benchmark and Merton
    log("\n## Listed peers: equity returns since 2025-12-31 (equal-weighted, total return)\n")
    px = prices()
    em = pd.read_csv(ROOT / "data/exposure_map.csv")
    cats = sorted(set(em.category) - {"category"})
    ret = {}
    vol = {}
    for c in cats + ["IGV", "SPY", "BIZD"]:
        tick = [c] if c in ("IGV", "SPY", "BIZD") else [t for t in em[em.category == c].ticker if t in px]
        rr = {}
        for p in P:
            rs = [at(px[t]["adj"], p) / at(px[t]["adj"], BASE) - 1 for t in tick]
            rr[QL[p]] = np.nanmean(rs)
        ret[c] = rr
        vs = []
        for t in tick:
            vs.append(px[t]["vol2025"])
        vol[c] = np.nanmean(vs)
    ret = pd.DataFrame(ret).T
    ret["vol_2025"] = pd.Series(vol)
    ret.round(6).to_csv(OUT / "peer_returns.csv")
    log(ret.round(3).to_string())

    log("\n## Merton benchmark\n")
    log(f"Baseline implied credit spread: {-1e4 * np.log(merton_debt(1.0, 0.45, 0.9 * np.nanmean([vol[c] for c in cats if c not in ('games', 'booking')])) / 0.45) / 5:.0f} bp")
    sw_vol = np.nanmean([vol[c] for c in cats if c not in ("games", "booking")])
    E_V = 0.9
    sigA = sw_vol * E_V
    L0 = 0.45
    log(f"Calibration: 5-year zero-coupon debt, r = 4%, PV of debt / asset value L = {L0} (6.5x debt/EBITDA over ~14.5x EV/EBITDA);"
        f" asset vol = mean 2025 single-stock equity vol of mapped software peers ({sw_vol:.2f}) x E/V of {E_V} = {sigA:.2f};"
        f" asset shock = peer equity return x {E_V}. Starting mark 98 cents.")
    mk = []
    actual = fl.copy()
    for p in ["2026-03-31", "2026-06-30", "2026-09-30"]:
        cur = fl[fl.period == p].set_index(["ticker", "bkey", "lien"])
        j = cur.join(base[["mark"]], rsuffix="_0", how="inner").reset_index()
        j["dmark"] = j.mark - j.mark_0
        for c in cats + ["none", "non_sw"]:
            if c == "none":
                jj = j[j.software & (j.category == "none")]; R = ret.loc["IGV", QL[p]]
            elif c == "non_sw":
                jj = j[~j.software]; R = ret.loc["SPY", QL[p]]
            else:
                jj = j[j.software & (j.category == c)]; R = ret.loc[c, QL[p]]
            if len(jj) < 5:
                continue
            w = jj.par if "par" in jj else None
            mk.append(dict(quarter=QL[p], category=c, n_units=len(jj), n_borrowers=jj.bkey.nunique(), peer_return=R,
                           actual_dmark=np.average(jj.dmark, weights=jj.fv), actual_dmark_median=jj.dmark.median(),
                           merton_dmark=merton_markdown(E_V * R, L0, sigA)))
    mk = pd.DataFrame(mk)
    mk["ratio_actual_to_model"] = mk.actual_dmark / mk.merton_dmark
    mk.round(6).to_csv(OUT / "k3_merton_vs_actual.csv", index=False)
    log(mk.round(2).to_string(index=False))
    sens = []
    for L in [0.3, 0.45, 0.6, 0.75]:
        for s_ in [0.25, 0.35, 0.45]:
            row = dict(L=L, sigma_A=s_)
            for lab, R in [("IGV_2026Q1", ret.loc["IGV", "2026Q1"]), ("targeted_basket_2026Q1", np.nanmean([ret.loc[c, "2026Q1"] for c in cats if c not in ("games", "booking", "broad_saas")])),
                           ("minus30pct", -0.30)]:
                row[lab] = merton_markdown(E_V * R, L, s_)
            row["model_mark_at_V1"] = 100 * merton_debt(1.0, L, s_) / L
            row["implied_credit_spread_bp"] = -1e4 * np.log(merton_debt(1.0, L, s_) / L) / 5
            sens.append(row)
    sens = pd.DataFrame(sens)
    sens.round(2).to_csv(OUT / "merton_sensitivity.csv", index=False)
    log("\nSensitivity: model markdown (cents per $ par) for the 2026Q1 asset shock implied by IGV and by the mean targeted basket, and for a -30% equity shock; "
        "model_mark_at_V1 = debt value / default-free value at origination (cents):")
    log(sens.round(2).to_string(index=False))

    fig, ax = plt.subplots(figsize=(7, 5))
    for q, mkr in [("2026Q1", "o"), ("2026Q2", "s"), ("2026Q3", "^")]:
        z = mk[mk.quarter == q]
        ax.scatter(z.merton_dmark, z.actual_dmark, marker=mkr, label=q, s=12 + 2.5 * np.sqrt(z.n_units), alpha=0.7)
        for _, r in z.iterrows():
            if q == "2026Q1":
                ax.annotate(r.category, (r.merton_dmark, r.actual_dmark), fontsize=7, xytext=(3, 2), textcoords="offset points")
    lo = min(mk.merton_dmark.min(), mk.actual_dmark.min()) - 0.5
    ax.plot([lo, 1], [lo, 1], color="grey", lw=0.8, ls="--", label="marks = model")
    ax.axhline(0, color="k", lw=0.4); ax.axvline(0, color="k", lw=0.4)
    ax.set_xlabel("Merton-implied change since 2025Q4 (cents per $ par)"); ax.set_ylabel("Actual FV-weighted change in BDC marks (cents)")
    ax.set_title("BDC marks vs Merton benchmark, change since 2025Q4\n(first-lien units by category; bubble size = number of loans)", fontsize=10)
    ax.legend(fontsize=8, markerscale=0.6, loc="lower right"); fig.tight_layout(); fig.savefig(FIG / "fig3_merton_vs_marks.png", dpi=150); plt.close(fig)

    # ---------------- K3 BDC price vs NAV
    log("\n## K3b. BDC stock price return minus NAV return, by quarter, against software share\n")
    nav = pd.read_csv(ROOT / "data/nav.csv")
    allu = u[u.period == BASE]
    sh = allu.groupby("ticker").apply(lambda x: pd.Series(dict(sw_share=x[x.software].fv.sum() / x.fv.sum(), tg_share=x[x.targeted].fv.sum() / x.fv.sum())))
    rows = []
    for t in nav.ticker.unique():
        if t not in px:
            continue
        nv = nav[nav.ticker == t].set_index("period").nav_ps
        for a, bq in zip(P[:-1], P[1:]):
            if a not in nv or bq not in nv:
                continue
            divs = px[t]["divs"]
            dv = divs[(divs.index > pd.Timestamp(a)) & (divs.index <= pd.Timestamp(bq))].sum() if len(divs) else 0
            ptr = at(px[t]["adj"], bq) / at(px[t]["adj"], a) - 1
            ntr = (nv[bq] + dv) / nv[a] - 1
            rows.append(dict(ticker=t, quarter=QL[bq], price_tr=ptr, nav_tr=ntr, gap=ptr - ntr,
                             p_to_nav=at(px[t]["close"], bq) / nv[bq]))
    k3 = pd.DataFrame(rows).join(sh, on="ticker")
    k3.round(6).to_csv(OUT / "k3_bdc_price_vs_nav.csv", index=False)
    rr = []
    for q in sorted(k3.quarter.unique()):
        z = k3[k3.quarter == q].dropna()
        m1 = smf.ols("gap ~ sw_share", data=z).fit(cov_type="HC1")
        m2 = smf.ols("gap ~ tg_share", data=z).fit(cov_type="HC1")
        m3 = smf.ols("nav_tr ~ sw_share", data=z).fit(cov_type="HC1")
        rr.append(dict(quarter=q, n=len(z), mean_price_tr=z.price_tr.mean(), mean_nav_tr=z.nav_tr.mean(), b_gap_sw=m1.params["sw_share"], se_gap_sw=m1.bse["sw_share"],
                       b_gap_tg=m2.params["tg_share"], se_gap_tg=m2.bse["tg_share"], b_navtr_sw=m3.params["sw_share"], se_navtr_sw=m3.bse["sw_share"]))
    rr = pd.DataFrame(rr)
    rr.round(6).to_csv(OUT / "k3_bdc_regressions.csv", index=False)
    log(rr.round(3).to_string(index=False))
    log("\nSoftware and targeted shares of each BDC's FV at 2025Q4 (USD-par units):")
    log(sh.sort_values("sw_share", ascending=False).round(3).T.to_string())
    cum = k3[k3.quarter.isin(["2026Q1"])].set_index("ticker")[["price_tr", "nav_tr", "gap", "sw_share", "tg_share"]]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.scatter(cum.sw_share, 100 * cum.price_tr, color="#c0392b", label="Stock total return")
    ax.scatter(cum.sw_share, 100 * cum.nav_tr, color="#2c3e50", marker="s", label="NAV total return")
    for t, r in cum.iterrows():
        ax.annotate(t, (r.sw_share, 100 * r.price_tr), fontsize=6, xytext=(2, 2), textcoords="offset points")
    ax.axhline(0, color="k", lw=0.5)
    ax.set_xlabel("Software share of BDC fair value, 2025Q4"); ax.set_ylabel("2026Q1 return (%)")
    ax.set_title("2026Q1 stock and NAV returns of listed BDCs vs software share", fontsize=10)
    ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(FIG / "fig4_bdc_price_vs_nav.png", dpi=150); plt.close(fig)

    # ---------------- power
    log("\n## Power\n")
    r1 = k2[k2.window == "2026Q1 vs 2025Q4"].iloc[0]
    mde = 2.8 * r1.se_tg
    prior_full = mk[(mk.quarter == "2026Q1") & ~mk.category.isin(["none", "non_sw"])]
    prior = np.average(prior_full.merton_dmark, weights=prior_full.n_units) if len(prior_full) else np.nan
    log(f"- K2 (2026Q1): {int(r1.n):,} first-lien units, {int(r1.borrowers):,} borrowers, {int(r1.n_tg)} targeted units; SE of targeted coefficient {r1.se_tg:.3f} cents -> MDE (80% power, 5%) = 2.8 x SE = {mde:.2f} cents.")
    log(f"- Merton-implied 2026Q1 markdown for targeted categories (unit-weighted, baseline calibration): {prior:.2f} cents; halved prior: {prior / 2:.2f} cents.")
    z = abs(prior / 2) / r1.se_tg
    log(f"- Power at the halved prior: {norm.cdf(z - 1.96) + norm.cdf(-z - 1.96):.2f} (z = {z:.1f}).")
    # retrodesign (Gelman-Carlin) at the halved prior
    D, s = abs(prior / 2), r1.se_tg
    sims = np.random.default_rng(1).normal(D, s, 200000)
    sig = np.abs(sims) > 1.96 * s
    log(f"- Retrodesign at the halved prior: Type S {np.mean(sims[sig] < 0):.3f}, Type M {np.mean(np.abs(sims[sig])) / D:.2f}.")
    none_m = mk[(mk.quarter == "2026Q1") & (mk.category == "none")].merton_dmark.iloc[0]
    gap = (prior - none_m) / 2
    zw = abs(gap) / r1.se_tg_within_sw
    log(f"- Within software (targeted vs other software): Merton gap {prior - none_m:.2f} cents, halved {gap:.2f}; SE {r1.se_tg_within_sw:.2f} -> MDE {2.8 * r1.se_tg_within_sw:.2f}; "
        f"power {norm.cdf(zw - 1.96) + norm.cdf(-zw - 1.96):.2f}. Observed {r1.b_tg_within_sw:.2f}.")
    obs = r1.b_tg
    log(f"- Observed targeted coefficient 2026Q1: {obs:.2f} cents (SE {r1.se_tg:.2f}); 95% CI [{obs - 1.96 * r1.se_tg:.2f}, {obs + 1.96 * r1.se_tg:.2f}].")
    (OUT / "results.md").write_text("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
