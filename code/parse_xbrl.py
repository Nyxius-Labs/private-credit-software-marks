"""Parse each BDC XBRL instance into position-level rows (one row per InvestmentIdentifierAxis member at the period end).

Run from the repo root: python3 code/parse_xbrl.py
Input:  data/raw/xbrl/*.xml.gz (from fetch_sec.py)
Output: data/holdings_xbrl.csv.gz, output/parse_coverage_xbrl.csv
"""
import csv, gzip, pathlib, re, sys
import xml.etree.ElementTree as ET
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
XBRLI = "{http://www.xbrl.org/2003/instance}"
XBRLDI = "{http://xbrl.org/2006/xbrldi}"
NUM = {"InvestmentOwnedAtFairValue": "fv", "InvestmentOwnedAtCost": "cost", "InvestmentOwnedBalancePrincipalAmount": "par",
       "InvestmentInterestRate": "rate", "InvestmentBasisSpreadVariableRate": "spread", "InvestmentInterestRatePaidInKind": "pik_rate",
       "InvestmentOwnedBalanceShares": "shares", "InvestmentOwnedPercentOfNetAssets": "pct_nav"}
KEEPDIMS = {"InvestmentIdentifierAxis", "InvestmentTypeAxis", "InvestmentIssuerAffiliationAxis", "EquitySecuritiesByIndustryAxis",
            "InvestmentIssuerNameAxis"}


def parse(path, period):
    ctx, rows, txt = {}, {}, {}
    units = {}
    for ev, el in ET.iterparse(gzip.open(path), events=("end",)):
        tag = el.tag
        if tag == XBRLI + "context":
            inst = el.find(f"{XBRLI}period/{XBRLI}instant")
            dims, ident, other = {}, None, False
            for m in el.iter():
                if m.tag in (XBRLDI + "typedMember", XBRLDI + "explicitMember"):
                    ax = m.get("dimension").split(":")[-1]
                    val = (m.text or "").strip() if m.tag.endswith("explicitMember") else "".join(m.itertext()).strip()
                    if ax == "InvestmentIdentifierAxis":
                        ident = val
                    elif ax in KEEPDIMS:
                        dims[ax] = val.split(":")[-1]
                    else:
                        other = True
            if ident is not None and inst is not None and inst.text.strip() == period:
                ctx[el.get("id")] = (ident, dims, other)
            el.clear()
        elif tag == XBRLI + "unit":
            units[el.get("id")] = "".join(el.itertext()).strip().split(":")[-1]
            el.clear()
        else:
            cref = el.get("contextRef")
            if cref is not None and cref in ctx:
                name = tag.split("}")[-1]
                key = cref
                if name in NUM:
                    r = rows.setdefault(key, {})
                    try:
                        r[NUM[name]] = float(el.text)
                    except (TypeError, ValueError):
                        pass
                    if name == "InvestmentOwnedAtFairValue":
                        r["fv_unit"] = el.get("unitRef")
                    if name == "InvestmentOwnedBalancePrincipalAmount":
                        r["par_unit"] = el.get("unitRef")
                elif el.text and len(el.text.strip()) < 300 and not list(el):
                    txt.setdefault(key, {})[name] = el.text.strip()
            if cref is not None:
                el.clear()
    out = []
    for cid, (ident, dims, other) in ctx.items():
        r = rows.get(cid)
        if not r or "fv" not in r:
            continue
        d = dict(context=cid, identifier=ident, extra_dims=other, inv_type_member=dims.get("InvestmentTypeAxis", ""),
                 affil_member=dims.get("InvestmentIssuerAffiliationAxis", ""), industry_member=dims.get("EquitySecuritiesByIndustryAxis", ""),
                 issuer_member=dims.get("InvestmentIssuerNameAxis", ""))
        d.update(r)
        d["fv_unit"] = units.get(r.get("fv_unit"), r.get("fv_unit"))
        d["par_unit"] = units.get(r.get("par_unit"), r.get("par_unit"))
        d["text_facts"] = "; ".join(f"{k}={v}" for k, v in txt.get(cid, {}).items())[:500]
        out.append(d)
    return out


def main():
    filings = pd.read_csv(ROOT / "data/filings.csv")
    allrows, cov = [], []
    for _, f in filings[filings.ok].iterrows():
        p = ROOT / "data/raw/xbrl" / f"{f.ticker}_{f.period}.xml.gz"
        rows = parse(p, f.period)
        for r in rows:
            r.update(ticker=f.ticker, period=f.period, form=f.form, filed=f.filed)
        allrows += rows
        df = pd.DataFrame(rows)
        base = df[~df.extra_dims] if len(df) else df
        cov.append(dict(ticker=f.ticker, period=f.period, n_rows=len(df), n_rows_nodims=len(base),
                        fv_bn=base.fv.sum() / 1e9 if len(base) else 0, n_par=base["par"].notna().sum() if "par" in base else 0))
        print(f.ticker, f.period, len(df), round(cov[-1]["fv_bn"], 2), flush=True)
    pd.DataFrame(allrows).to_csv(ROOT / "data/holdings_xbrl.csv.gz", index=False)
    pd.DataFrame(cov).to_csv(ROOT / "output/parse_coverage_xbrl.csv", index=False)


if __name__ == "__main__":
    main()
