"""Download the primary HTML documents of 10-Q / 10-K filings with period ends 2019-12-31 to 2022-06-30 for the
largest BDCs, before their schedules of investments carry inline-XBRL position tags (added 2026-12-07, 2020Q1 extension).

Run from the repo root: python3 code/fetch_old_filings.py
Writes data/raw/htm_old/<TICKER>_<period>.htm.gz, data/raw/submissions/<CIK>[_<page>].json (cached),
       data/filings_old.csv (one row per BDC x period: form, filed, accession, primary_doc, isXBRL).
None of these filings has an XBRL instance (isXBRL = 0 in EDGAR), so the schedules are parsed from HTML
(code/parse_old_htm.py).
SEC User-Agent: first line of ~/.config/sec_ua (else ~/.config/sec/ua); never printed. Rate <= 8 requests/s; cached.
"""
import csv, gzip, json, pathlib, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
OLD = ["ARCC", "FSK", "OBDC", "BXSL", "GBDC", "PSEC", "MAIN", "BCRED"]
CIK = {"BCRED": 1803498}
PERIODS = ["2019-12-31"] + [f"{y}-{md}" for y in range(2020, 2023) for md in ("03-31", "06-30", "09-30", "12-31") if f"{y}-{md}" <= "2022-06-30"]


def _ua():
    for p in [pathlib.Path.home() / ".config/sec_ua", pathlib.Path.home() / ".config/sec/ua"]:
        try:
            line = p.read_text().splitlines()[0].strip()
            if line:
                return line
        except (OSError, IndexError):
            pass
    return "research-pilot/0.1"


UA = {"User-Agent": _ua(), "Accept-Encoding": "gzip"}
_last = [0.0]


def get(url):
    wait = 0.13 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    for k in range(4):
        try:
            _last[0] = time.time()
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                b = r.read()
                return gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
        except Exception as e:  # noqa: BLE001
            print("retry", url, type(e).__name__)
            time.sleep(3 + 5 * k)
    print("FAILED", url)
    return None


def filings_of(cik):
    sp = RAW / "submissions" / f"{cik}.json"
    if not sp.exists():
        sp.write_bytes(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    j = json.load(open(sp))
    blocks = [j["filings"]["recent"]]
    for f in j["filings"].get("files", []):
        if f["filingTo"] < "2020-01-01":
            continue
        p = RAW / "submissions" / f"{cik}_{f['name']}"
        if not p.exists():
            p.write_bytes(get(f"https://data.sec.gov/submissions/{f['name']}"))
        blocks.append(json.load(open(p)))
    return blocks


def main():
    (RAW / "htm_old").mkdir(parents=True, exist_ok=True)
    tick = {v["ticker"]: v["cik_str"] for v in json.load(open(RAW / "company_tickers.json")).values()}
    rows = []
    for t in OLD:
        cik = CIK.get(t) or tick[t]
        seen = {}
        for r in filings_of(cik):
            for i in range(len(r["form"])):
                per = r["reportDate"][i]
                if r["form"][i] in ("10-Q", "10-K") and per in PERIODS:
                    # keep the first filing for each period (earliest filed; amendments have another form type)
                    if per not in seen or r["filingDate"][i] < seen[per]["filed"]:
                        seen[per] = dict(ticker=t, cik=cik, period=per, form=r["form"][i], filed=r["filingDate"][i],
                                         accession=r["accessionNumber"][i], primary_doc=r["primaryDocument"][i],
                                         is_xbrl=r["isXBRL"][i])
        for per in PERIODS:
            f = seen.get(per)
            if not f:
                continue
            out = RAW / "htm_old" / f"{t}_{per}.htm.gz"
            if not out.exists():
                b = get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{f['accession'].replace('-', '')}/{f['primary_doc']}")
                if b:
                    out.write_bytes(gzip.compress(b))
                    print(t, per, len(b), flush=True)
            f["ok"] = out.exists()
            rows.append(f)
    with open(ROOT / "data/filings_old.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "filings")


if __name__ == "__main__":
    main()
