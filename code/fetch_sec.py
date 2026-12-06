"""Download XBRL instance documents (10-Q / 10-K) for listed BDCs, 2022Q3-2026Q3, from SEC EDGAR.

Run from the repo root: python3 code/fetch_sec.py
Writes data/raw/submissions/<CIK>.json, data/raw/xbrl/<TICKER>_<period>.xml.gz, data/raw/htm/<TICKER>_<period>.htm.gz, data/filings.csv.
Rate: <= 4 requests/s. Everything is cached; rerunning only fetches what is missing.
User-Agent: read from ~/.config/sec/ua (first line), falling back to "research-pilot/0.1".
www.sec.gov refuses requests without a contact in the User-Agent. The value is never printed.
"""
import csv, gzip, json, pathlib, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
def _sec_user_agent():
    """SEC asks for a User-Agent with a contact. Read it from ~/.config/sec/ua (first line); never printed."""
    p = pathlib.Path.home() / ".config/sec/ua"
    try:
        line = p.read_text().splitlines()[0].strip()
        return line or "research-pilot/0.1"
    except (OSError, IndexError):
        return "research-pilot/0.1"


UA = {"User-Agent": _sec_user_agent(), "Accept-Encoding": "gzip"}
# 26 listed BDCs plus one large non-traded BDC (BCRED)
BDCS = ["ARCC", "OBDC", "FSK", "BXSL", "GBDC", "PSEC", "MAIN", "HTGC", "OCSL", "TSLX", "GSBD", "MFIC", "NMFC",
        "CGBD", "TCPC", "MSDL", "OTF", "BBDC", "SLRC", "CSWC", "KBDC", "PFLT", "FDUS", "CCAP", "BCSF", "NCDL"]
EXTRA = {"BCRED": 1803498}
# Five more non-traded BDCs (shares sold and repurchased at NAV), used only in the listed-vs-non-traded comparison
# (long_panel.py, section 7), 2025Q1-2026Q3. They are not part of the main 27-BDC sample.
NON_TRADED_EXTRA = {"HLEND": 1838126, "OCIC": 1812554, "ADS": 1837532, "ASIF": 1918712, "GCRED": 1930087}
# Schedules of investments carry inline-XBRL position tags from 2022Q3 (the 2020 closed-end fund offering reform
# required BDC financial statements in inline XBRL from August 2022); earlier 10-Qs have no XBRL instance.
PERIODS = [f"{y}-{md}" for y in range(2022, 2027) for md in ("03-31", "06-30", "09-30", "12-31")
           if "2022-09-30" <= f"{y}-{md}" <= "2026-09-30"]
_last = [0.0]


def get(url):
    wait = 0.25 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    for k in range(4):
        try:
            _last[0] = time.time()
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                b = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    b = gzip.decompress(b)
                return b
        except Exception as e:
            print("retry", url, e)
            time.sleep(3 + 5 * k)
    print("FAILED", url)
    return None


def main():
    (RAW / "submissions").mkdir(parents=True, exist_ok=True)
    (RAW / "xbrl").mkdir(parents=True, exist_ok=True)
    tick = {v["ticker"]: v["cik_str"] for v in json.load(open(RAW / "company_tickers.json")).values()}
    ciks = {t: tick[t] for t in BDCS}
    ciks.update(EXTRA)
    ciks.update(NON_TRADED_EXTRA)
    rows = []
    for t, cik in ciks.items():
        sp = RAW / "submissions" / f"{cik}.json"
        if not sp.exists():
            sp.write_bytes(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
        r = json.load(open(sp))["filings"]["recent"]
        seen = set()
        pers = [p for p in PERIODS if p >= "2025-03-31"] if t in NON_TRADED_EXTRA else PERIODS
        for i in range(len(r["form"])):
            per = r["reportDate"][i]
            if r["form"][i] not in ("10-Q", "10-K") or per not in pers or per in seen:
                continue  # 'recent' is newest first, so amendments filed later are skipped (10-Q/A has a different form)
            seen.add(per)
            acc = r["accessionNumber"][i].replace("-", "")
            doc = r["primaryDocument"][i]
            out = RAW / "xbrl" / f"{t}_{per}.xml.gz"
            inst = doc.replace(".htm", "_htm.xml")
            if not out.exists():
                b = get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{inst}")
                if b is None or len(b) < 10000:
                    idx = json.loads(get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/index.json"))
                    names = [x["name"] for x in idx["directory"]["item"]]
                    cand = [n for n in names if n.endswith("_htm.xml")] or [n for n in names if n.endswith(".xml") and not any(s in n for s in ["_cal", "_def", "_lab", "_pre", "Summary"])]
                    inst = cand[0] if cand else ""
                    b = get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{inst}") if inst else None
                if b:
                    out.write_bytes(gzip.compress(b))
                    print(t, per, len(b))
            rows.append(dict(ticker=t, cik=cik, period=per, form=r["form"][i], filed=r["filingDate"][i],
                             accession=r["accessionNumber"][i], primary_doc=doc, instance=inst, ok=out.exists()))
        for per in pers:
            if per not in seen:
                rows.append(dict(ticker=t, cik=cik, period=per, form="", filed="", accession="", primary_doc="", instance="", ok=False))
    with open(ROOT / "data/filings.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    # primary inline-XBRL HTML documents: needed for the industry headers and business descriptions,
    # which most BDCs print in the schedule of investments but do not tag
    (RAW / "htm").mkdir(parents=True, exist_ok=True)
    for r in rows:
        out = RAW / "htm" / f"{r['ticker']}_{r['period']}.htm.gz"
        if r["accession"] and not out.exists():
            b = get(f"https://www.sec.gov/Archives/edgar/data/{r['cik']}/{r['accession'].replace('-', '')}/{r['primary_doc']}")
            if b:
                out.write_bytes(gzip.compress(b))
                print("htm", r["ticker"], r["period"], len(b), flush=True)
    (RAW / "SEC_DOWNLOADED_AT.txt").write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


if __name__ == "__main__":
    main()
