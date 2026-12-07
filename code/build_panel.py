"""Clean the parsed holdings into a position panel with borrower names, lien class and an industry text blob.
No fair values are used to make any classification here.

Run from the repo root: python3 code/build_panel.py
Input:  data/holdings_xbrl.csv.gz, data/holdings_text.csv.gz
Output: data/positions.csv.gz, output/coverage.csv
(data/software_borrowers_by_exposure.csv, the hand-coding list, was written by an earlier version and is kept as an input record.)
"""
import html, pathlib, re
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
NAME_FROM_HDR = {"FDUS", "MAIN", "NMFC"}  # these BDCs print the borrower in a header row above its tranches
SUFFIX = re.compile(r"^(.{3,90}?\b(?:inc|llc|l\.l\.c|corp|corporation|ltd|limited|l\.p|lp|plc|gmbh|s\.a\.r\.l|sarl|s\.a|sas|b\.v|bv|ab|a/s|as|aps|pty ltd|co|company|holdings|group|ulc|llp|kft|oy|spa|s\.p\.a|ag|nv|n\.v)\b\.?)", re.I)
STOP = {"inc", "llc", "corp", "corporation", "ltd", "limited", "lp", "plc", "gmbh", "sarl", "sa", "sas", "bv", "ab", "as", "co", "company",
        "the", "and", "of", "llp", "ulc", "l", "p", "pty", "aps", "ag", "nv", "spa"}


def clean_name(s):
    s = html.unescape(str(s or ""))
    s = re.sub(r"\((?:\d+|[a-z]{1,2})\)", " ", s)              # footnote markers (3) (a) (az)
    s = re.sub(r"[\^\+\*#†‡]", " ", s)
    s = re.sub(r"\s+-\s+(unfunded|funded).*$", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" ,;-")
    m = SUFFIX.match(s)
    if m:
        s = m.group(1)
    elif "(" in s:
        s = s.split("(")[0]
    return s.strip(" ,;-")[:90]


def name_key(s):
    s = re.sub(r"\(.*?\)", " ", s.lower())
    s = re.sub(r"\b(f/k/a|fka|dba|d/b/a)\b.*$", " ", s)
    w = [x for x in re.split(r"[^a-z0-9]+", s) if x and x not in STOP]
    return " ".join(w)


def lien(t):
    t = t.lower()
    if re.search(r"second lien|2nd lien|second-lien|\bsecond out\b", t):
        return "second_lien"
    if re.search(r"subordinat|unsecured|mezz|junior|sub debt|senior notes|\bnotes?\b(?!.*secured)", t) and not re.search(r"first lien|1st lien|senior secured|unitranche", t):
        return "sub_unsecured"
    if re.search(r"first lien|first-lien|1st lien|senior secured|unitranche|one stop|secured debt|term loan|revolv|delayed draw|\bddtl\b|senior debt|first out|last out", t):
        return "first_lien"
    if re.search(r"equity|common|preferred|units|warrant|shares|membership|partnership|class [a-z]\b|stock", t):
        return "equity"
    return "other"


def main():
    x = pd.read_csv(ROOT / "data/holdings_xbrl.csv.gz", low_memory=False)
    h = pd.read_csv(ROOT / "data/holdings_text.csv.gz")
    d = x.merge(h, on=["ticker", "period", "context"], how="left")
    n0 = d.groupby(["ticker", "period"]).size().rename("n_tagged_rows")
    # TSLX tags no principal amount; it prints par inside the identifier, e.g. "First-lien loan ($65,091 par, due 9/2031)" ($ thousands)
    m = d.par.isna() & (d.ticker == "TSLX")
    ex = d.loc[m, "identifier"].str.extract(r"\((\$|EUR |GBP |CAD |AUD |SEK |NOK |CHF |NZD )\s*([\d,]+) par")
    d.loc[m, "par"] = pd.to_numeric(ex[1].str.replace(",", ""), errors="coerce") * 1000
    d.loc[m, "par_unit"] = ex[0].str.strip().replace({"$": "USD"})
    # position rows: fair value, cost and principal all present, no extra dimensions (drops subtotals and roll-forward tables)
    d = d[d.fv.notna() & d.cost.notna() & d.par.notna() & ~d.extra_dims.astype(bool)].copy()
    d = d[~d.identifier.str.contains(r"(?:^|[,|]\s*|\s)total\s(?!coupon)|\btotal investments\b|subtotal", case=False, regex=True)]
    for c in ["row_name", "row_text", "hdr1", "hdr2", "hdr3", "hdr4", "identifier"]:
        d[c] = d[c].fillna("").astype(str).map(html.unescape)
    d["name_raw"] = np.where(d.ticker.isin(NAME_FROM_HDR), d.hdr1, d.row_name)
    d["borrower"] = d.name_raw.map(clean_name)
    d["bkey"] = d.borrower.map(name_key)
    d = d[~d.borrower.str.match(r"(?i)total\b") & (d.bkey != "")]
    d["lien"] = (d.identifier + " | " + d.row_text).map(lien)
    # BXSL, BCRED, FSK and a few others print the instrument class only as a section header above the rows
    for hc in ["hdr1", "hdr2", "hdr3", "hdr4"]:
        o = d.lien == "other"
        d.loc[o, "lien"] = d.loc[o, hc].map(lambda s: lien(s) if re.search(r"lien|secured|subordinat|unsecured|equity|mezz", s, re.I) else "other")
    d["textblob"] = (d.identifier + " || " + d.row_text + " || " + d.hdr1 + " || " + d.row_name).str.slice(0, 900)
    d["usd_par"] = d.par_unit.fillna("").str.lower().isin(["usd", "u_iso4217usd"])
    # one row per XBRL context: two contexts can share an identifier and be different positions (27 cases, $1.8bn,
    # e.g. two Peraton tranches at BCRED); no context pair with the same identifier has the same fair value
    d = d.drop_duplicates(["ticker", "period", "context"])
    d["fv_par"] = d.fv / d.par
    keep = ["ticker", "period", "form", "filed", "identifier", "borrower", "bkey", "lien", "fv", "cost", "par", "par_unit", "usd_par",
            "fv_par", "rate", "spread", "pik_rate", "textblob", "hdr1"]
    d[keep].to_csv(ROOT / "data/positions.csv.gz", index=False)
    cov = d.groupby(["ticker", "period"]).agg(n_positions=("fv", "size"), n_borrowers=("bkey", "nunique"), fv_bn=("fv", lambda s: s.sum() / 1e9),
                                             share_first_lien=("lien", lambda s: (s == "first_lien").mean()),
                                             share_usd_par=("usd_par", "mean")).join(n0).reset_index()
    cov.to_csv(ROOT / "output/coverage.csv", index=False)
    print(cov.groupby("period")[["n_positions", "n_borrowers", "fv_bn"]].sum())
    print(d.lien.value_counts())


if __name__ == "__main__":
    main()
