"""Find registered closed-end interval and tender-offer funds that hold private (direct) loans, download their
Form N-PORT-P filings for report dates 2025-03 to 2026-09, and parse every debt holding with its fair-value level.
(Added 2026-12-07 in answer to the outside review: N-PORT gives a Level 1/2/3 tag per holding.)

Run from the repo root: python3 code/fetch_interval_nport.py            (download what is missing, then parse)
                        python3 code/fetch_interval_nport.py --offline  (parse the cached files only)

How funds are found (all recorded in output/interval_fund_list.csv, column how_found):
 1. EDGAR full-text search (efts.sec.gov) for the queries in QUERIES, forms N-2, N-2/A, 424B3 and N-CSR filed
    2025-01-01 to 2026-11-30. Every filer whose name matches INCLUDE and not EXCLUDE is a candidate.
 2. SEED: funds named in the review or known private-credit interval funds, added by hand.
 Candidates with no NPORT-P filing (BDCs, which do not file N-PORT) drop out. A candidate counts as a
 private-loan fund ("private_loan_fund" = True) if at its latest report date at least half of the value of its
 loan holdings (asset category LON) is classified Level 3 and those loans are worth at least $100m.

Writes data/raw/nport_interval/ (cache: efts JSON, filing lists, primary_doc.xml.gz),
       data/nport_interval.csv.gz (one row per debt holding: fund, cik, series, report date, issuer, LEI, title,
       CUSIP, balance, units, currency, value in USD, asset category, fair-value level, maturity, coupon, PIK),
       output/interval_fund_list.csv.
SEC User-Agent: first line of ~/.config/sec_ua (else ~/.config/sec/ua); never printed. Rate <= 8 requests/s.
"""
import gzip, json, os, pathlib, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/nport_interval"
OFFLINE = "--offline" in sys.argv
QUERIES = ['"interval fund" "direct lending"', '"interval fund" "private credit"', '"tender offer fund" "private credit"',
           '"senior secured" "direct lending" "repurchase offers"']
FORMS = ["N-2", "424B3", "N-2/A", "N-CSR"]
INCLUDE = re.compile(r"credit|lend|loan|income|debt", re.I)
EXCLUDE = re.compile(r"real estate|asset[- ]backed|asset[- ]based|\bclo\b|infrastructure|equity|venture|royalty|municipal|energy|"
                     r"secondaries|high yield|realty|mortgage", re.I)
SEED = {1735964: "Cliffwater Corporate Lending Fund", 1842754: "Cliffwater Enhanced Lending Fund",
        1725472: "Carlyle Tactical Private Credit Fund", 1676197: "Apollo Diversified Credit Fund"}
REP_FROM, REP_TO = "2025-03-01", "2026-09-30"
NS = "{http://www.sec.gov/edgar/nport}"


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
    if OFFLINE:
        return None
    for k in range(4):
        wait = 0.13 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        try:
            _last[0] = time.time()
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                b = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    b = gzip.decompress(b)
                return b
        except Exception as e:  # noqa: BLE001
            print("retry", url[:90], type(e).__name__)
            time.sleep(3 + 5 * k)
    print("FAILED", url[:120])
    return None


def cached(name, url):
    p = RAW / name
    if not p.exists():
        b = get(url)
        if b is None:
            return None
        p.write_bytes(b)
    return p.read_bytes()


def discover():
    cands = {}
    for qi, q in enumerate(QUERIES):
        for form in FORMS:
            for frm in range(0, 500, 100):
                params = dict(q=q, forms=form, dateRange="custom", startdt="2025-01-01", enddt="2026-11-30")
                if frm:
                    params["from"] = frm
                b = cached(f"efts_{qi}_{form.replace('/', '')}_{frm}.json",
                           "https://efts.sec.gov/LATEST/search-index?" + urllib.parse.urlencode(params))
                if not b:
                    break
                hits = json.loads(b)["hits"]["hits"]
                for h in hits:
                    for n in h["_source"]["display_names"]:
                        m = re.match(r"(.*?)\s+(?:\(([^)]*)\)\s+)?\(CIK (\d+)\)", n)
                        if not m:
                            continue
                        name, cik = m.group(1).strip(), int(m.group(3))
                        if m.group(2):          # has an exchange ticker: listed fund, not interval / tender-offer
                            continue
                        if INCLUDE.search(name) and not EXCLUDE.search(name):
                            cands.setdefault(cik, (name, f"efts: {q} [{form}]"))
                if len(hits) < 100:
                    break
    for cik, name in SEED.items():
        if cik in cands:
            cands[cik] = (cands[cik][0], cands[cik][1] + "; seed list")
        else:
            cands[cik] = (name, "seed list (named in the review or known private-credit interval fund)")
    return cands


def filing_list(cik):
    b = cached(f"filing_list_{cik}.xml", f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}"
                                        f"&type=NPORT-P&dateb=&owner=include&count=40&output=atom")
    s = b.decode("latin-1") if b else ""
    out = []
    for e in re.findall(r"<entry>(.*?)</entry>", s, re.S):
        typ = re.search(r"<filing-type>([^<]+)", e).group(1)
        fd = re.search(r"<filing-date>([^<]+)", e).group(1)
        if typ == "NPORT-P" and "2025-04-01" <= fd <= "2026-12-31":
            out.append((re.search(r"<accession-number>([^<]+)", e).group(1), fd,
                        re.search(r"<filing-href>([^<]+)", e).group(1).rsplit("/", 1)[0]))
    return out


def t(el, tag):
    if el is None:
        return ""
    x = el.find(NS + tag)
    return x.text.strip() if x is not None and x.text else ""


def parse(cik, acc, b):
    root = ET.fromstring(b)
    gi, fi = root.find(f".//{NS}genInfo"), root.find(f".//{NS}fundInfo")
    info = dict(cik=cik, accession=acc, series_name=t(gi, "seriesName"), series_id=t(gi, "seriesId"),
                reg_name=t(gi, "regName"), rep_date=t(gi, "repPdDate"),
                net_assets=pd.to_numeric(t(fi, "netAssets"), errors="coerce"))
    rows = []
    for h in root.iter(NS + "invstOrSec"):
        ds = h.find(NS + "debtSec")
        cat = t(h, "assetCat")
        if cat != "LON" and ds is None:
            continue
        rows.append(dict(cik=cik, series_id=info["series_id"], series_name=info["series_name"], rep_date=info["rep_date"],
                         accession=acc, name=t(h, "name"), lei=t(h, "lei"), title=t(h, "title"), cusip=t(h, "cusip"),
                         balance=t(h, "balance"), units=t(h, "units"), cur=t(h, "curCd"), val_usd=t(h, "valUSD"),
                         asset_cat=cat, fv_level=t(h, "fairValLevel"), maturity=t(ds, "maturityDt"),
                         coupon=t(ds, "annualizedRt"), pik=t(ds, "isPaidKind"), is_default=t(ds, "isDefault")))
    info["n_debt"] = len(rows)
    return info, rows


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    cands = discover()
    print(f"{len(cands)} candidate funds", flush=True)
    infos, rows, flist = [], [], []
    for cik, (name, how) in sorted(cands.items()):
        fl = filing_list(cik)
        n_ok = 0
        for acc, fd, base in fl:
            p = RAW / f"{cik}_{acc}.xml.gz"
            if not p.exists():
                b = get(f"{base}/primary_doc.xml")
                if not b:
                    continue
                p.write_bytes(gzip.compress(b))
            try:
                info, r = parse(cik, acc, gzip.decompress(p.read_bytes()))
            except ET.ParseError as e:
                print("parse error", cik, acc, e)
                continue
            if not (REP_FROM <= info["rep_date"] <= REP_TO):
                continue
            info["filed"] = fd
            infos.append(info)
            rows += r
            n_ok += 1
        flist.append(dict(cik=cik, name=name, how_found=how, nport_filings_in_window=n_ok))
        if n_ok:
            print(cik, name, n_ok, "filings", flush=True)
    d = pd.DataFrame(rows)
    # closed-end registrants have no series id: identify a fund by its series id, else by its CIK
    d["series_id"] = [s if isinstance(s, str) and s else f"CIK{c}" for s, c in zip(d.series_id, d.cik)]
    for c in ["balance", "val_usd", "coupon"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d.to_csv(ROOT / "data/nport_interval.csv.gz", index=False)
    fi = pd.DataFrame(infos)
    fi["series_id"] = [s if isinstance(s, str) and s else f"CIK{c}" for s, c in zip(fi.series_id, fi.cik)]
    fl = pd.DataFrame(flist)
    # private-loan fund flag from the latest report: loans (LON) at least $100m and at least half Level 3 by value
    lon = d[(d.asset_cat == "LON") & (d.cur == "USD")]
    last = fi.sort_values("rep_date").groupby("series_id").tail(1)
    stats = []
    for _, r in last.iterrows():
        x = lon[(lon.series_id == r.series_id) & (lon.rep_date == r.rep_date)]
        v = x.val_usd.sum()
        stats.append(dict(cik=r.cik, series_id=r.series_id, series_name=r.series_name, last_rep_date=r.rep_date,
                          net_assets_bn=r.net_assets / 1e9, loans_bn=v / 1e9,
                          loans_level3_share=x[x.fv_level == "3"].val_usd.sum() / v if v > 0 else float("nan"),
                          n_loans=len(x), report_dates=";".join(sorted(fi[fi.series_id == r.series_id].rep_date.unique()))))
    st = pd.DataFrame(stats)
    st["private_loan_fund"] = (st.loans_bn >= 0.1) & (st.loans_level3_share >= 0.5)
    out = fl.merge(st, on="cik", how="left")
    out.to_csv(ROOT / "output/interval_fund_list.csv", index=False)
    print(out[out.private_loan_fund == True][["cik", "series_name", "last_rep_date", "net_assets_bn", "loans_bn", "loans_level3_share", "report_dates"]].to_string(index=False))  # noqa: E712


if __name__ == "__main__":
    main()
