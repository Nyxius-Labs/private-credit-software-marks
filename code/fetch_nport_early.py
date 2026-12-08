"""Download and parse Form N-PORT-P loan holdings of the 14 calendar-quarter bank-loan funds for report dates
2019Q4 to 2021Q4, the period before data/nport_loans.csv.gz begins (added 2026-12-07 for the 2020Q1 extension).

Run from the repo root: python3 code/fetch_nport_early.py            (download what is missing, then parse)
                        python3 code/fetch_nport_early.py --offline  (parse the cached files only)
Writes data/raw/nport/<fund>_<accession>.xml.gz (cached; same cache as fetch_nport.py),
       data/raw/nport/filing_list_early_<fund>.xml (cached),
       data/nport_loans_early.csv.gz (same columns as data/nport_loans.csv.gz).
The main pipeline does not read this file; code/early_panel.py and code/level3_rollforward.py do.
SEC User-Agent: first line of ~/.config/sec_ua (else ~/.config/sec/ua); never printed. Rate <= 8 requests/s.
"""
import gzip, os, pathlib, re, sys
import xml.etree.ElementTree as ET
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fetch_nport as fn  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/nport"
FUNDS = ["SRLN", "PLFRX", "GSFRX", "SAMBX", "FLBL", "BGB", "XFLT", "FRA", "RSFLX", "BGT", "ARDC", "BSL", "BGX", "EVF"]
START, END = "2019-06-01", "2022-01-31"     # filing dates: report dates 2019-03 to 2021-11


def _ua():
    for p in [pathlib.Path.home() / ".config/sec_ua", pathlib.Path.home() / ".config/sec/ua"]:
        try:
            line = p.read_text().splitlines()[0].strip()
            if line:
                return line
        except (OSError, IndexError):
            pass
    return "research-pilot/0.1"


fn.UA = {"User-Agent": _ua(), "Accept-Encoding": "gzip"}
os.environ.setdefault("SEC_WAIT", "0.13")
fn.OFFLINE = "--offline" in sys.argv


def filing_list(fund, sid):
    p = RAW / f"filing_list_early_{fund}.xml"
    if not p.exists():
        b = fn.get(f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={sid}&type=NPORT-P&dateb=20220201"
                   f"&owner=include&count=40&output=atom")
        if b:
            p.write_bytes(b)
    s = p.read_text(encoding="latin-1") if p.exists() else ""
    out = []
    for e in re.findall(r"<entry>(.*?)</entry>", s, re.S):
        acc = re.search(r"<accession-number>([^<]+)", e).group(1)
        fd = re.search(r"<filing-date>([^<]+)", e).group(1)
        href = re.search(r"<filing-href>([^<]+)", e).group(1)
        typ = re.search(r"<filing-type>([^<]+)", e).group(1)
        if typ == "NPORT-P" and START <= fd <= END:
            out.append((acc, fd, href.rsplit("/", 1)[0]))
    return out


def main():
    ids = {k: v for k, v in fn.fund_ids().items() if k in FUNDS}
    print(f"{len(ids)} of {len(FUNDS)} funds resolved")
    rows, infos = [], []
    for fund, sid in ids.items():
        for acc, fd, base in filing_list(fund, sid):
            p = RAW / f"{fund}_{acc}.xml.gz"
            if not p.exists():
                b = fn.get(f"{base}/primary_doc.xml")
                if not b:
                    continue
                p.write_bytes(gzip.compress(b))
            try:
                info, r = fn.parse(fund, acc, gzip.decompress(p.read_bytes()))
            except ET.ParseError as e:
                print("parse error", fund, acc, e)
                continue
            infos.append(info)
            rows += r
        print(fund, sum(1 for i in infos if i["fund"] == fund), "filings", flush=True)
    d = pd.DataFrame(rows)
    for c in ["balance", "val_usd", "coupon"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d[d.rep_date < "2021-12-31"]          # later dates are in data/nport_loans.csv.gz
    d.to_csv(ROOT / "data/nport_loans_early.csv.gz", index=False)
    print(d.groupby("rep_date").agg(funds=("fund", "nunique"), loans=("title", "size")).to_string())


if __name__ == "__main__":
    main()
