"""Download the tender-offer filings (SC TO-I and SC TO-I/A) of six non-traded BDCs, July 2025 to December 2026,
and read the result of each quarterly repurchase offer. (Added 2026-12-07 for the dollar-transfer estimate.)

Run from the repo root: python3 code/fetch_tenders.py            (download what is missing, then parse)
                        python3 code/fetch_tenders.py --offline  (parse the cached files only)
Needs data/raw/submissions/<CIK>.json (written by fetch_sec.py; fetched here if missing).
Writes data/raw/tender/<TICKER>_<accession>.htm.gz (cache) and data/tender_offers.csv:
  one row per BDC x offer, with the offer filing, the final-result amendment, and what was read from each.
How numbers are read (column how_read): from the text of the SC TO-I/A that reports the final result
  ("... shares were validly tendered ... accepted for purchase / purchased ... at a price of $X per share ...").
  Shares and price are read with regular expressions; amount = shares purchased x price unless the amendment
  states an aggregate amount. The offer cap (percent of shares outstanding, or shares) is read from the SC TO-I.
  Every regex match is stored with its surrounding text (column evidence) so that a reader can check it.
SEC User-Agent: first line of ~/.config/sec_ua (else ~/.config/sec/ua); never printed. Rate <= 8 requests/s.
"""
import gzip, html, json, pathlib, re, sys, time, urllib.request
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/tender"
OFFLINE = "--offline" in sys.argv
BDCS = {"BCRED": 1803498, "HLEND": 1838126, "OCIC": 1812554, "ADS": 1837532, "ASIF": 1918712, "GCRED": 1930087}
FROM, TO = "2025-07-01", "2026-12-31"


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
                return gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
        except Exception as e:  # noqa: BLE001
            print("retry", url[:90], type(e).__name__)
            time.sleep(3 + 5 * k)
    return None


def text_of(b):
    s = b.decode("utf-8", "ignore")
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    return re.sub(r"\s+", " ", s)


def filings():
    out = []
    for t, cik in BDCS.items():
        p = ROOT / f"data/raw/submissions/{cik}.json"
        if not p.exists():
            b = get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
            if b:
                p.write_bytes(b)
        r = json.load(open(p))["filings"]["recent"]
        for i in range(len(r["form"])):
            if r["form"][i] in ("SC TO-I", "SC TO-I/A") and FROM <= r["filingDate"][i] <= TO:
                out.append(dict(ticker=t, cik=cik, form=r["form"][i], filed=r["filingDate"][i],
                                accession=r["accessionNumber"][i], doc=r["primaryDocument"][i]))
    return pd.DataFrame(out)


NUM = r"([\d,]+(?:\.\d+)?)"
MONTHS = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
DATE = r"(" + MONTHS + r" \d{1,2}, \d{4})"


def ctx(s, m, w=160):
    return s[max(0, m.start() - w): m.end() + w].strip()


def f(x):
    return float(x.replace(",", ""))


def read_final(s):
    """Result of an offer from the text of a final amendment (SC TO-I/A). Returns a dict, or None if the
    filing does not report a result. Every number keeps the sentence it came from (ev_*)."""
    if not re.search(r"validly tendered and not withdrawn", s, re.I):
        return None
    if not re.search(r"Final Amendment|accepted for purchase|purchased all", s, re.I):
        return None
    o, how = {}, []
    m = re.search(r"as of " + DATE + r"\s*\(the\s*.?\s*Valuation Date", s) \
        or re.search(r"(?:price|prices) per (?:share|Share)[^.]{0,80}?(?:in effect )?as of " + DATE, s) \
        or re.search(r"determined that, as of " + DATE, s)
    if m:
        o["valuation_date"] = pd.to_datetime(m.group(1)).strftime("%Y-%m-%d")
        o["ev_valuation_date"] = ctx(s, m)
    m = re.search(r"Offer expired at[^;]{0,60}? on " + DATE, s)
    if m:
        o["expired"] = pd.to_datetime(m.group(1)).strftime("%Y-%m-%d")
    m = re.search(r"up to " + NUM + r" of its outstanding shares", s)
    if m:
        o["cap_shares"] = f(m.group(1)); o["ev_cap"] = ctx(s, m)
    m = re.search(r"(?:can be (?:purchased|repurchased) with) (?:approximately )?\$" + NUM, s)
    if m and "cap_shares" not in o:
        o["cap_amount"] = f(m.group(1)); o["ev_cap"] = ctx(s, m)
    m = re.search(r"up to " + NUM + r"\s?% of the aggregate number", s)
    if m and "cap_shares" not in o and "cap_amount" not in o:
        o["cap_pct_shares"] = f(m.group(1)); o["ev_cap"] = ctx(s, m)
    # shares tendered
    m = re.search(NUM + r" Shares of the Fund were validly tendered", s)
    if m:
        o["shares_tendered"] = f(m.group(1)); how.append("tendered: 'N Shares ... validly tendered'")
        o["ev_tendered"] = ctx(s, m)
    else:
        m = re.search(r"approximately " + NUM + r" Class S Shares, " + NUM + r" Class D Shares and " + NUM +
                      r" Class I Shares were validly tendered", s)
        if m:
            o["shares_tendered"] = sum(f(g) for g in m.groups()); how.append("tendered: sum of S, D, I classes")
            o["ev_tendered"] = ctx(s, m)
        else:
            m = re.search(r"approximately " + NUM + r" Shares were validly tendered", s)
            if m:
                o["shares_tendered"] = f(m.group(1)); how.append("tendered: 'approximately N Shares were validly tendered'")
                o["ev_tendered"] = ctx(s, m)
    # shares accepted
    m = re.search(r"accepted for purchase " + NUM + r"\.? Shares", s)
    if m:
        o["shares_purchased"] = f(m.group(1)); how.append("purchased: 'accepted for purchase N Shares'")
        o["ev_purchased"] = ctx(s, m)
    else:
        m = re.search(r"accepted for purchase " + NUM + r" Class S Shares, " + NUM + r" Class D Shares and " + NUM + r" Class I Shares", s)
        if m:
            o["shares_purchased"] = sum(f(g) for g in m.groups()); how.append("purchased: sum of S, D, I classes")
            o["ev_purchased"] = ctx(s, m)
        elif re.search(r"accepted for purchase 100% of the Shares|purchased all validly tendered", s) and "shares_tendered" in o:
            o["shares_purchased"] = o["shares_tendered"]; how.append("purchased: all tendered shares accepted (100%)")
    m = re.search(r"pro rata basis[^.]{0,200}", s)
    o["prorated"] = bool(m)
    o["text_says_exceeded"] = bool(re.search(r"exceeded the maximum", s))
    if m:
        o["ev_proration"] = ctx(s, m, 60)
    # amount paid
    m = re.search(r"aggregate purchase price for all Shares repurchased pursuant to the Offer was approximately \$" + NUM, s)
    if m:
        o["amount_paid"] = f(m.group(1)); how.append("amount: 'aggregate purchase price ... approximately $X'")
        o["ev_amount"] = ctx(s, m)
    else:
        m = re.search(r"a total of \$" + NUM, s)
        if m:
            o["amount_paid"] = f(m.group(1)); how.append("amount: 'paid ... a total of $X'")
            o["ev_amount"] = ctx(s, m)
        else:
            m = re.search(r"for approximately \$" + NUM + r", \$" + NUM + r" and \$" + NUM + r", respectively", s)
            if m:
                o["amount_paid"] = sum(f(g) for g in m.groups()); how.append("amount: sum of class amounts")
                o["ev_amount"] = ctx(s, m)
    m = re.search(r"at a price of \$" + NUM + r" per Share", s)
    if m:
        o["price"] = f(m.group(1)); how.append("price: 'at a price of $X per Share'")
    else:
        m = re.search(r"calculated as of the Valuation Date in the amount of \$" + NUM, s)
        if m and f(m.group(1)) < 1000:
            o["price"] = f(m.group(1)); how.append("price: per-share NAV 'in the amount of $X'")
    if "price" not in o and o.get("shares_purchased") and o.get("amount_paid"):
        o["price"] = o["amount_paid"] / o["shares_purchased"]; how.append("price: amount / shares purchased")
    o["how_read"] = "; ".join(how)
    return o if "shares_tendered" in o else None


NAV_TAGS = ["StockholdersEquity", "NetAssets", "AssetsNet"]
REP_TAGS = ["StockRepurchasedDuringPeriodValue", "StockRedeemedOrCalledDuringPeriodValue", "PaymentsForRepurchaseOfCommonStock"]


def xbrl_facts(path, tags, classes=False):
    """Facts for `tags` from an XBRL instance: list of (tag, start, end, value). Undimensioned facts only, or
    (classes=True) only facts dimensioned by share class alone (StatementClassOfStockAxis), to be summed."""
    t = gzip.open(path, "rt", errors="ignore").read()
    ctxs = {}
    for cid, body in re.findall(r'<(?:xbrli:)?context id="([^"]+)">(.*?)</(?:xbrli:)?context>', t, re.S):
        dims = re.findall(r'dimension="([^"]+)"', body)
        if "typedMember" in body or (dims and (classes is False or dims != ["us-gaap:StatementClassOfStockAxis"])):
            continue
        st = re.search(r"<(?:xbrli:)?startDate>([^<]+)<", body)
        en = re.search(r"<(?:xbrli:)?(?:endDate|instant)>([^<]+)<", body)
        ctxs[cid] = (st.group(1) if st else None, en.group(1) if en else None)
    out = []
    for m in re.finditer(r'<(?:us-gaap|[\w-]+):(\w+)\s+([^>]*contextRef="([^"]+)"[^>]*)>([^<]+)<', t):
        el, attrs, cid, val = m.groups()
        if el in tags and cid in ctxs:
            try:
                out.append((el, *ctxs[cid], float(val)))
            except ValueError:
                pass
    return out


def quarter_values(ticker, period):
    """Net assets at `period` (quarter end) and share repurchases in the quarter ending at `period`
    (3-month fact if reported, else year-to-date minus the previous quarter's year-to-date)."""
    p = ROOT / f"data/raw/xbrl/{ticker}_{period}.xml.gz"
    if not p.exists():
        return {}
    fx = xbrl_facts(p, NAV_TAGS + REP_TAGS)
    if not any(x[0] in REP_TAGS for x in fx):     # repurchases tagged by share class only: sum the classes
        cl = pd.DataFrame(xbrl_facts(p, REP_TAGS, classes=True), columns=["tag", "s", "e", "v"])
        if len(cl):
            g = cl.drop_duplicates().groupby(["tag", "s", "e"]).v.sum().reset_index()
            fx += [(r.tag, r.s, r.e, r.v) for r in g.itertuples()]
    o = {}
    for tag in NAV_TAGS:
        v = [x[3] for x in fx if x[0] == tag and x[1] is None and x[2] == period]
        if v:
            o["nav_xbrl"] = max(v); o["nav_tag"] = tag
            break
    end = pd.Timestamp(period)
    for tag in REP_TAGS:
        d = [x for x in fx if x[0] == tag and x[1] and x[2] == period]
        three = [x[3] for x in d if 80 <= (end - pd.Timestamp(x[1])).days <= 100]
        if three:
            o["repurchase_xbrl"] = max(three); o["repurchase_tag"] = tag + " (3 months)"
            break
        ytd = [x for x in d if (end - pd.Timestamp(x[1])).days > 100]
        if ytd:
            prev = (end - pd.offsets.QuarterEnd(1)).strftime("%Y-%m-%d")
            pp = ROOT / f"data/raw/xbrl/{ticker}_{prev}.xml.gz"
            if end.month == 3:
                o["repurchase_xbrl"] = ytd[0][3]; o["repurchase_tag"] = tag + " (YTD = quarter)"
                break
            if pp.exists():
                pf = xbrl_facts(pp, [tag]) or [(r.tag, r.s, r.e, r.v) for r in pd.DataFrame(xbrl_facts(pp, [tag], classes=True),
                     columns=["tag", "s", "e", "v"]).drop_duplicates().groupby(["tag", "s", "e"]).v.sum().reset_index().itertuples()]
                pv = [x for x in pf if x[1] == ytd[0][1] and x[2] == prev]
                if pv:
                    o["repurchase_xbrl"] = ytd[0][3] - pv[0][3]; o["repurchase_tag"] = tag + " (YTD differenced)"
                    break
    return o


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    fl = filings()
    rows = []
    for r in fl.itertuples():
        p = RAW / f"{r.ticker}_{r.accession}.htm.gz"
        if not p.exists():
            b = get(f"https://www.sec.gov/Archives/edgar/data/{r.cik}/{r.accession.replace('-', '')}/{r.doc}")
            if b is None:
                print("FAILED", r.ticker, r.accession)
                continue
            p.write_bytes(gzip.compress(b))
        if r.form != "SC TO-I/A":
            continue
        res = read_final(text_of(gzip.decompress(p.read_bytes())))
        if res:
            rows.append(dict(ticker=r.ticker, final_amendment=r.accession, filed=r.filed, **res))
    d = pd.DataFrame(rows).sort_values(["ticker", "valuation_date", "filed"])
    # an offer can have more than one final amendment (ASIF re-files); keep the latest
    d = d.groupby(["ticker", "valuation_date"]).tail(1).reset_index(drop=True)
    d["quarter"] = pd.PeriodIndex(pd.to_datetime(d.valuation_date), freq="Q").astype(str)
    d["value_tendered"] = d.shares_tendered * d.price
    # NAV and XBRL repurchases at the quarter end on or after the valuation date
    qe = (pd.to_datetime(d.valuation_date) + pd.offsets.QuarterEnd(0)).dt.strftime("%Y-%m-%d")
    xv = pd.DataFrame([quarter_values(t, q) for t, q in zip(d.ticker, qe)], index=d.index)
    d = pd.concat([d.assign(quarter_end=qe), xv], axis=1)
    lead = ["ticker", "quarter", "valuation_date", "expired", "cap_shares", "cap_amount", "cap_pct_shares", "shares_tendered",
            "shares_purchased", "prorated", "price", "amount_paid", "value_tendered", "quarter_end", "nav_xbrl", "nav_tag",
            "repurchase_xbrl", "repurchase_tag", "final_amendment", "filed", "how_read"]
    d = d.reindex(columns=lead + [c for c in d.columns if c not in lead])
    d.to_csv(ROOT / "data/tender_offers.csv", index=False)
    nxt = []
    for t, q in zip(d.ticker, d.quarter_end):
        nq = (pd.Timestamp(q) + pd.offsets.QuarterEnd(1)).strftime("%Y-%m-%d")
        nxt.append(quarter_values(t, nq).get("repurchase_xbrl", float("nan")))
    s = d[["ticker", "quarter", "valuation_date", "amount_paid", "value_tendered", "prorated", "nav_xbrl", "repurchase_xbrl"]].copy()
    s["repurchase_pct_nav"] = 100 * s.amount_paid / s.nav_xbrl
    s["requests_pct_nav"] = 100 * s.value_tendered / s.nav_xbrl
    cap = d.cap_shares * d.price
    cap = cap.fillna(d.cap_amount)
    s["cap_value"] = cap
    s["requests_exceed_cap"] = (d.value_tendered > cap * 1.0001) | d.prorated | d.text_says_exceeded.fillna(False)
    s["repurchase_xbrl_next_q"] = [xv for xv in nxt]
    s["xbrl_vs_tender"] = s.repurchase_xbrl / s.amount_paid
    s["xbrl_next_q_vs_tender"] = s.repurchase_xbrl_next_q / s.amount_paid
    s.to_csv(ROOT / "output/tender_summary.csv", index=False)
    pd.set_option("display.width", 250)
    print(s.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
