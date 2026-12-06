"""Download Form N-PORT-P filings of bank-loan mutual funds, ETFs and closed-end funds, and parse their loan holdings.

Run from the repo root: python3 code/fetch_nport.py            (download what is missing, then parse)
                        python3 code/fetch_nport.py --offline  (parse the cached files only)
Writes data/raw/nport/<fund>_<accession>.xml.gz (cached), data/raw/nport/filing_list_<fund>.xml (cached),
       data/nport_loans.csv.gz (one row per loan holding: fund, report date, issuer, LEI, title, par, value, price)
       and output/nport_funds.csv (one row per fund filing).

N-PORT-P is public for the last month of each fiscal quarter, 60 days after it ends. Each holding reports its
principal balance and its value in USD, so value / principal is the price the fund used. For loans this is
mostly a dealer quote (fair-value level 2).
SEC asks for a User-Agent with a contact: read from the first line of ~/.config/sec/ua, never printed.
Rate: <= 4 requests per second. Everything is cached; rerunning only fetches what is missing.
"""
import gzip, json, os, pathlib, re, sys, time, urllib.request
import xml.etree.ElementTree as ET
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/nport"


def _sec_user_agent():
    p = pathlib.Path.home() / ".config/sec/ua"
    try:
        line = p.read_text().splitlines()[0].strip()
        return line or "research-pilot/0.1"
    except (OSError, IndexError):
        return "research-pilot/0.1"


UA = {"User-Agent": _sec_user_agent(), "Accept-Encoding": "gzip"}
# Bank-loan funds. Open-end funds and ETFs are found by ticker in company_tickers_mf.json (series id);
# closed-end funds by ticker in company_tickers.json (registrant CIK).
OPEN_END = ["SRLN", "BKLN", "FTSL", "FLBL", "SEIX", "PFRL", "FLRT",               # ETFs
            "FFRHX", "EIBLX", "EIFHX", "EIFAX", "LFRIX", "PRFRX", "HFLIX", "NFRIX", "FDAAX", "FRFZX",
            "AFRYX", "CSHIX", "PLFRX", "SAMBX", "JPHSX", "CFRZX", "GSFRX", "MXFIX", "RSFLX", "TFLIX"]
CLOSED_END = ["EFR", "EFT", "EVF", "VVR", "BGT", "BGX", "BSL", "BGB", "FRA", "JFR", "ARDC", "PHD", "JQC", "XFLT"]
START, END = "2022-02-01", "2026-12-31"   # filing dates; covers report dates 2021-12 to 2026-10
_last = [0.0]
OFFLINE = "--offline" in sys.argv


def get(url):
    if OFFLINE:
        return None
    wait = float(os.environ.get("SEC_WAIT", "0.25")) - (time.time() - _last[0])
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
        except Exception as e:  # noqa: BLE001
            print("retry", url, type(e).__name__)
            time.sleep(3 + 5 * k)
    print("FAILED", url)
    return None


def fund_ids():
    mf = json.load(open(RAW / "company_tickers_mf.json"))["data"]       # fields: cik, seriesId, classId, symbol
    mf = {r[3]: r for r in mf}
    ct = {v["ticker"]: v["cik_str"] for v in json.load(open(ROOT / "data/raw/company_tickers.json")).values()}
    ids = {}
    for t in OPEN_END:
        if t in mf:
            ids[t] = mf[t][1]
    for t in CLOSED_END:
        if t in ct:
            ids[t] = f"{ct[t]:010d}"
    return ids


def filing_list(fund, sid):
    p = RAW / f"filing_list_{fund}.xml"
    if not p.exists():
        b = get(f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={sid}&type=NPORT-P&dateb=&owner=include&count=40&output=atom")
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


NS = {"n": "http://www.sec.gov/edgar/nport"}


def txt(el, tag):
    x = el.find(f"n:{tag}", NS)
    return x.text.strip() if x is not None and x.text else ""


def parse(fund, acc, b):
    root = ET.fromstring(b)
    gi = root.find(".//n:genInfo", NS)
    info = dict(fund=fund, accession=acc, series_name=txt(gi, "seriesName"), series_id=txt(gi, "seriesId"),
                rep_date=txt(gi, "repPdDate"), fy_end=txt(gi, "repPdEnd"))
    fi = root.find(".//n:fundInfo", NS)
    info["net_assets"] = float(txt(fi, "netAssets") or "nan") if fi is not None else float("nan")
    rows = []
    for h in root.iter("{http://www.sec.gov/edgar/nport}invstOrSec"):
        cat = txt(h, "assetCat")
        title = txt(h, "title")
        if cat != "LON" and not re.search(r"term loan|\btl\b|\bloan\b", title, re.I):
            continue
        ds = h.find("n:debtSec", NS)
        rows.append(dict(fund=fund, rep_date=info["rep_date"], name=txt(h, "name"), lei=txt(h, "lei"), title=title,
                         cusip=txt(h, "cusip"), balance=txt(h, "balance"), units=txt(h, "units"), cur=txt(h, "curCd"),
                         val_usd=txt(h, "valUSD"), asset_cat=cat, fv_level=txt(h, "fairValLevel"),
                         maturity=txt(ds, "maturityDt") if ds is not None else "",
                         coupon=txt(ds, "annualizedRt") if ds is not None else "",
                         is_default=txt(ds, "isDefault") if ds is not None else "",
                         pik=txt(ds, "isPaidKind") if ds is not None else ""))
    info["n_loans"] = len(rows)
    return info, rows


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    if not (RAW / "company_tickers_mf.json").exists():
        (RAW / "company_tickers_mf.json").write_bytes(get("https://www.sec.gov/files/company_tickers_mf.json"))
    ids = fund_ids()
    print(f"{len(ids)} funds resolved")
    infos, rows = [], []
    for fund, sid in ids.items():
        for acc, fd, base in filing_list(fund, sid):
            p = RAW / f"{fund}_{acc}.xml.gz"
            if not p.exists():
                b = get(f"{base}/primary_doc.xml")
                if not b:
                    continue
                p.write_bytes(gzip.compress(b))
            try:
                info, r = parse(fund, acc, gzip.decompress(p.read_bytes()))
            except ET.ParseError as e:
                print("parse error", fund, acc, e)
                continue
            info["filed"] = fd
            infos.append(info)
            rows += r
        print(fund, sid, sum(1 for i in infos if i["fund"] == fund), "filings", flush=True)
    fi = pd.DataFrame(infos)
    fi.to_csv(ROOT / "output/nport_funds.csv", index=False)
    d = pd.DataFrame(rows)
    for c in ["balance", "val_usd", "coupon"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d.to_csv(ROOT / "data/nport_loans.csv.gz", index=False)
    print(fi.groupby("rep_date").agg(funds=("fund", "nunique"), loans=("n_loans", "sum")).to_string())


if __name__ == "__main__":
    main()
