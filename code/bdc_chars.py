"""BDC-level characteristics at the end of 2025 for the heterogeneity tests (pre-specified on 2026-12-05).

Run from the repo root: python3 code/bdc_chars.py   (needs data/raw/xbrl/ from fetch_sec.py)
Output: data/bdc_chars.csv

- leverage: total liabilities / net assets from the balance sheet of the 2025-12-31 10-K (entity-level XBRL facts,
  no dimensions). A BDC must keep asset coverage of at least 150%, i.e. debt / net assets of at most 2.0.
- non_traded: shares are not listed and are sold and repurchased at NAV (BCRED in the main sample; HLEND, OCIC, ADS, ASIF and GCRED added for this test).
- internal: the BDC employs its managers itself instead of paying an outside adviser (HTGC, MAIN, CSWC).
"""
import gzip, pathlib
import xml.etree.ElementTree as ET
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
XBRLI = "{http://www.xbrl.org/2003/instance}"
WANT = {"Assets", "Liabilities"}
NON_TRADED = {"BCRED", "HLEND", "OCIC", "ADS", "ASIF", "GCRED"}
INTERNAL = {"HTGC", "MAIN", "CSWC"}


def entity_facts(path, period):
    plain, vals = set(), {}
    for _, el in ET.iterparse(gzip.open(path), events=("end",)):
        if el.tag == XBRLI + "context":
            inst = el.find(f"{XBRLI}period/{XBRLI}instant")
            if inst is not None and inst.text.strip() == period and el.find(f"{XBRLI}entity/{XBRLI}segment") is None \
                    and el.find(f"{XBRLI}scenario") is None:
                plain.add(el.get("id"))
            el.clear()
            continue
        name = el.tag.split("}")[-1]
        if name in WANT and el.get("contextRef") in plain:
            try:
                vals.setdefault(name, float(el.text))
            except (TypeError, ValueError):
                pass
        if el.get("contextRef") is not None:
            el.clear()
    return vals


def main():
    f = pd.read_csv(ROOT / "data/filings.csv")
    f = f[f.ok & (f.period == "2025-12-31")]
    rows = []
    for _, r in f.iterrows():
        v = entity_facts(ROOT / "data/raw/xbrl" / f"{r.ticker}_{r.period}.xml.gz", r.period)
        na = v.get("Assets", float("nan")) - v.get("Liabilities", float("nan"))   # net assets; equity tags vary across BDCs
        rows.append(dict(ticker=r.ticker, assets_bn=v.get("Assets", float("nan")) / 1e9, liabilities_bn=v.get("Liabilities", float("nan")) / 1e9,
                         net_assets_bn=na / 1e9, non_traded=r.ticker in NON_TRADED, internal=r.ticker in INTERNAL))
        print(rows[-1], flush=True)
    d = pd.DataFrame(rows)
    d["leverage"] = d.liabilities_bn / d.net_assets_bn
    d.round(4).to_csv(ROOT / "data/bdc_chars.csv", index=False)
    print(d.round(2).to_string())


if __name__ == "__main__":
    main()
