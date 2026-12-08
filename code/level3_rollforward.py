"""ASC 820 Level 3 roll-forwards and fair-value-hierarchy totals of the BDCs, 2019Q4-2026Q3 (added 2026-12-07).

Run from the repo root: python3 code/level3_rollforward.py            (download missing XBRL instances, then parse)
                        python3 code/level3_rollforward.py --offline  (parse the cached files only)
Inputs:  data/raw/xbrl/<T>_<period>.xml.gz (fetch_sec.py) and data/raw/xbrl_old/<T>_<period>.xml.gz (this script:
         10-Q / 10-K XBRL instances for quarters not in data/raw/xbrl/, period ends 2019-12-31 to 2026-09-30).
Output:  data/level3_rollforward.csv  one row per BDC x quarter: Level 3 value at the start and end of the quarter,
         gains and losses on Level 3 assets included in earnings in the quarter (total; realized and unrealized where the
         filing separates them), Level 1/2/3 investment totals and total investments at fair value at the quarter end,
         the concepts used, and validation flags.
         output/l3_coverage.csv  BDC x quarter parse status.

Rules
- Facts are read from the XBRL instance; contexts with a measurement-input, range, statistical-measure axis are dropped;
  a Level 3 member on the hierarchy axis is only a label and is removed; contexts with a Level 1 / 2 member are dropped.
- Gains: us-gaap ...ReconciliationRecurringBasisAssetGainLossIncludedInEarnings and filer extensions whose names contain
  GainLoss / UnrealizedGains / UnrealizedAppreciation inside the Level 3 reconciliation. A fact is "unrealized" if its
  concept or a member name says Unrealized (or it is the ...IncludedInOtherComprehensiveIncome concept, which GSBD and
  BCSF use for the unrealized line), "realized" if it says Realized, else "total".
- Totals across classes: among the facts of one concept/split/period, the slices with the fewest dimensions are used;
  dimensionless if present; otherwise, if one slice equals the sum of the others (within 1.5%), it is the total;
  otherwise the slices are summed.
- Quarter values: a 3-month fact if present; else the year-to-date fact minus the previous quarter's year-to-date fact
  with the same start date (this gives Q4 from the 10-K). Values are taken from the filing for that quarter when it
  has them, else from a later filing's comparative.
- Gain total = total fact if present and no split; = realized + unrealized if both are present; if only an unrealized
  extension sits next to a us-gaap total-like fact, the us-gaap fact is read as realized when the filer's own split shows it
  (checked per filing: the extension is unrealized, the us-gaap fact without a split member is then the realized line,
  as in ADS, MFIC, CCAP, PSEC, SLRC); flagged in `gain_rule`.
- Validation: flag `begin_mismatch` when the start value differs from the previous quarter's end value by more than 1%;
  `l3_gt_total` when Level 3 exceeds total investments by more than 1%; `gain_vs_income` when the Level 3 gain differs
  in sign and by more than 2% of Level 3 value from the BDC's total realized + unrealized gain on investments.
- Quarters before a BDC's first XBRL filing (period ends before 2022Q3: these 10-Qs have no XBRL instance) come from the
  comparative columns of later XBRL filings where those report the quarter, else from the HTML roll-forward table
  (parse_html_rollforward: tables after a "Level 3" sentence with balance, purchase and unrealized rows; the Total column;
  "still held" rows ignored; a 3-month table, or year-to-date minus the previous quarter's year-to-date table). HTML
  documents: data/raw/htm_old/ (fetch_old_filings.py), data/raw/htm_old_l3/ (fetch_html() here), data/raw/htm/.
  Units are set per BDC by matching the order of magnitude of its XBRL Level 3 values.
- Where XBRL and HTML both exist (2022Q3 on) they are compared (output/l3_html_validation.csv); where they disagree, the
  one closer to the BDC's income-statement realized + unrealized gain on investments is kept; without that figure the
  quarter is dropped. MAIN's HTML table is transposed and is not read; PFLT tags its roll-forward as a liability and KBDC
  tags no gain line, so they enter only through HTML where it parses.
SEC User-Agent: first line of ~/.config/sec_ua (else ~/.config/sec/ua); never printed. Rate <= 8 requests/s.
"""
import gzip, json, os, pathlib, pickle, re, sys, time, urllib.request
from collections import defaultdict
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
OLD = RAW / "xbrl_old"
OFFLINE = "--offline" in sys.argv
CIKS_EXTRA = {"BCRED": 1803498, "HLEND": 1838126, "OCIC": 1812554, "ADS": 1837532, "ASIF": 1918712, "GCRED": 1930087}
BDCS = ["ARCC", "OBDC", "FSK", "BXSL", "GBDC", "PSEC", "MAIN", "HTGC", "OCSL", "TSLX", "GSBD", "MFIC", "NMFC",
        "CGBD", "TCPC", "MSDL", "OTF", "BBDC", "SLRC", "CSWC", "KBDC", "PFLT", "FDUS", "CCAP", "BCSF", "NCDL"] + list(CIKS_EXTRA)
QE = [f"{y}-{md}" for y in range(2019, 2027) for md in ("03-31", "06-30", "09-30", "12-31") if "2019-12-31" <= f"{y}-{md}" <= "2026-09-30"]
_last = [0.0]
CACHE = pathlib.Path(os.environ["L3_CACHE"]) if os.environ.get("L3_CACHE") else None   # optional parse cache (scratch)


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
            print("retry", url, type(e).__name__, flush=True)
            time.sleep(3 + 5 * k)
    print("FAILED", url)
    return None


# ----------------------------------------------------------------------------- download
def filings_for(t, cik):
    """All 10-Q / 10-K filings (first filed per period end) from the submissions file and its extra pages."""
    sp = RAW / "submissions" / f"{cik}.json"
    if not sp.exists():
        b = get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
        if b:
            sp.write_bytes(b)
    js = json.load(open(sp))
    tabs = [js["filings"]["recent"]]
    for f in js["filings"].get("files", []):
        p = RAW / "submissions" / f["name"]
        if not p.exists():
            b = get(f"https://data.sec.gov/submissions/{f['name']}")
            if b:
                p.write_bytes(b)
        if p.exists():
            tabs.append(json.load(open(p)))
    rows = []
    for r in tabs:
        for i in range(len(r["form"])):
            if r["form"][i] in ("10-Q", "10-K") and r["reportDate"][i] in QE:
                rows.append((r["reportDate"][i], r["filingDate"][i], r["accessionNumber"][i], r["primaryDocument"][i], r["form"][i]))
    rows.sort(key=lambda x: (x[0], x[1]))
    first = {}
    for per, fd, acc, doc, form in rows:
        first.setdefault(per, (fd, acc, doc, form))
    return first


def fetch_html():
    """Primary HTML documents of 10-Q / 10-K filings with period ends 2020-03-31 to 2022-06-30 (no XBRL instance),
    for BDCs not covered by fetch_old_filings.py, into data/raw/htm_old_l3/."""
    d = RAW / "htm_old_l3"
    d.mkdir(parents=True, exist_ok=True)
    tick = {v["ticker"]: v["cik_str"] for v in json.load(open(RAW / "company_tickers.json")).values()}
    for t in BDCS:
        cik = CIKS_EXTRA.get(t) or tick[t]
        for per, (fd, acc, doc, form) in filings_for(t, cik).items():
            if not ("2020-03-31" <= per <= "2022-06-30"):
                continue
            if (RAW / "htm_old" / f"{t}_{per}.htm.gz").exists() or (RAW / "xbrl" / f"{t}_{per}.xml.gz").exists() or \
                    (OLD / f"{t}_{per}.xml.gz").exists():
                continue
            out = d / f"{t}_{per}.htm.gz"
            if out.exists() or OFFLINE:
                continue
            b = get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}")
            if b:
                out.write_bytes(gzip.compress(b))
                print("htm", t, per, len(b), flush=True)


def fetch():
    OLD.mkdir(parents=True, exist_ok=True)
    tick = {v["ticker"]: v["cik_str"] for v in json.load(open(RAW / "company_tickers.json")).values()}
    ciks = {t: (CIKS_EXTRA.get(t) or tick[t]) for t in BDCS}
    lst = []
    for t, cik in ciks.items():
        for per, (fd, acc, doc, form) in filings_for(t, cik).items():
            lst.append(dict(ticker=t, cik=cik, period=per, filed=fd, accession=acc, form=form))
            if (RAW / "xbrl" / f"{t}_{per}.xml.gz").exists():
                continue
            out = OLD / f"{t}_{per}.xml.gz"
            miss = OLD / f"{t}_{per}.missing"
            if out.exists() or miss.exists() or OFFLINE:
                continue
            a = acc.replace("-", "")
            idx = get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{a}/index.json")
            names = [x["name"] for x in json.loads(idx)["directory"]["item"]] if idx else []
            cand = [n for n in names if n.endswith("_htm.xml")] or \
                   [n for n in names if n.endswith(".xml") and not re.search(r"_(cal|def|lab|pre)\.xml$|FilingSummary|MetaLinks", n)]
            b = get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{a}/{cand[0]}") if cand else None
            if b and len(b) > 5000:
                out.write_bytes(gzip.compress(b))
                print("got", t, per, cand[0], len(b), flush=True)
            else:
                miss.write_text("no XBRL instance in " + acc)
                print("no instance", t, per, flush=True)
    pd.DataFrame(lst).to_csv(OLD / "filing_list.csv", index=False)


# ----------------------------------------------------------------------------- parse one instance
DROP_AXES = ("MeasurementInputTypeAxis", "RangeAxis", "StatisticalMeasurementAxis", "MeasurementInputAxis")
FV_CONCEPTS = ("InvestmentOwnedAtFairValue", "AssetsFairValueDisclosure", "InvestmentsFairValueDisclosure",
               "FairValueInvestments", "InvestmentsFairValue", "AssetsFairValueDisclosureRecurring")
# income-statement gains on all investments, in order of preference (dimensionless facts only)
INC_UNREAL = ("UnrealizedGainLossOnInvestments", "DebtAndEquitySecuritiesUnrealizedGainLoss", "MarketableSecuritiesUnrealizedGainLoss",
              "InvestmentsUnrealizedGainLoss", "DebtSecuritiesUnrealizedGainLoss", "UnrealizedGainLossInvestmentAndDerivativeOperatingBeforeTax",
              "UnrealizedGainLossInvestmentAndDerivativeOperatingAfterTax",
              "UnrealizedGainLossInvestmentDerivativeAndForeignCurrencyTransactionPriceChangeOperatingBeforeTax",
              "UnrealizedGainLossInvestmentDerivativeAndForeignCurrencyTransactionOperatingAfterTax")
INC_REAL = ("RealizedInvestmentGainsLosses", "DebtAndEquitySecuritiesRealizedGainLoss", "MarketableSecuritiesRealizedGainLoss",
            "DebtSecuritiesRealizedGainLoss", "RealizedGainLossOnInvestments", "RealizedGainLossInvestmentAndDerivativeOperatingBeforeTax",
            "RealizedGainLossInvestmentAndDerivativeOperatingAfterTax",
            "RealizedGainLossInvestmentDerivativeAndForeignCurrencyTransactionPriceChangeOperatingBeforeTax",
            "RealizedGainLossInvestmentDerivativeAndForeignCurrencyTransactionOperatingAfterTax",
            "RealizedInvestmentGainsLossAndGainLossOnExtinguishmentOfDebt", "GainLossOnInvestments")


def read_instance(path):
    t = gzip.open(path, "rt", errors="ignore").read()
    ctx = {}
    for cid, body in re.findall(r'<(?:xbrli:)?context\b[^>]*\bid="([^"]+)"[^>]*>(.*?)</(?:xbrli:)?context>', t, re.S):
        per = dict(re.findall(r"<(?:xbrli:)?(startDate|endDate|instant)>\s*([^<\s]+)\s*<", body))
        dims = tuple((a.split(":")[-1], b.strip().split(":")[-1]) for a, b in re.findall(r'dimension="([^"]+)"[^>]*>([^<]+)<', body))
        ctx[cid] = (per.get("startDate"), per.get("endDate", per.get("instant")), "startDate" in per, dims)
    facts = []
    for m in re.finditer(r'<([\w-]+):(\w+)\b([^>]*\bcontextRef="([^"]+)"[^>]*)>([^<]*)<', t):
        pre, el, attrs, cid, val = m.groups()
        if cid not in ctx:
            continue
        try:
            v = float(val.strip())
        except ValueError:
            continue
        s, e, dur, dims = ctx[cid]
        facts.append((pre, el, s, e, dur, dims, v))
    seen, out = set(), []
    for f in facts:
        k = (f[1], f[2], f[3], f[5])
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out


def role_of(el, dims):
    """Classify a fact: ('value'|'gain', split) or None."""
    if "Liabilit" in el or "Reconciliation" not in el and "Level3" not in el:
        return None
    if not re.search(r"UnobservableInputs", el):
        return None
    if re.search(r"AssetValue$|ReconciliationsRecurringBasisAssetValue$", el) and "Liab" not in el:
        return ("value", "na")
    names = el + " " + " ".join(m for _, m in dims)
    if re.search(r"OtherComprehensiveIncome", el):
        return ("gain", "unreal")
    if not re.search(r"GainLoss|Unrealized|Appreciation|RealizedGain|GainsLoss", el):
        return None
    if re.search(r"Unrealized|Appreciation", names):
        return ("gain", "unreal")
    if re.search(r"Realized", names):
        return ("gain", "real")
    return ("gain", "tot")


def clean_dims(dims):
    """Return remaining class dims, or None if the context is to be dropped."""
    out = []
    for a, m in dims:
        if a in DROP_AXES or "Range" in a:
            return None
        if a == "FairValueByFairValueHierarchyLevelAxis":
            if "Level3" not in m:
                return None
            continue
        if a == "IncomeStatementLocationAxis":
            continue
        out.append((a, m))
    return tuple(out)


def total_of(vals, mode="onegroup"):
    """vals: dict dims -> value. Total across classes (see module docstring). mode "allgroups" sums the totals of
    several axis groups at the same depth (filers that break debt down on one axis and equity on another)."""
    if not vals:
        return np.nan, ""
    k = min(len(d) for d in vals)
    sl = {d: v for d, v in vals.items() if len(d) == k}
    if k == 0:
        return list(sl.values())[0], "nodim"
    axes = defaultdict(dict)
    for d, v in sl.items():
        axes[tuple(a for a, _ in d)][d] = v
    if mode == "allgroups" and len(axes) > 1:
        parts = [total_of(g, "onegroup") for g in axes.values()]
        return sum(p[0] for p in parts), f"allgroups{len(axes)}"
    ax = max(axes, key=lambda a: len(axes[a]))
    sl = axes[ax]
    if len(sl) == 1:
        return list(sl.values())[0], "single:" + list(sl)[0][0][1]
    tot_abs = sum(abs(v) for v in sl.values())
    cand = []
    for d, v in sl.items():
        rest = sum(x for dd, x in sl.items() if dd != d)
        if abs(v - rest) <= 0.015 * max(abs(v), 1.0) + 0.002 * tot_abs:
            cand.append((d, v))
    if cand and tot_abs > 0:
        # a member equal to the sum of the others is the total; prefer a member named like a total
        named = [c for c in cand if re.search(r"^(Investments|Total|AllInvestments|InvestmentOwned|Portfolio)", c[0][0][1])]
        d, v = (named or sorted(cand, key=lambda c: -abs(c[1])))[0]
        return v, "totalmember:" + d[0][1]
    return sum(sl.values()), f"sum{len(sl)}:" + ax[0]


def parse_filing(path, period):
    facts = read_instance(path)
    val = defaultdict(dict)          # (role, split, start, end) -> {dims: value}   (gains: also by concept family)
    lev = defaultdict(dict)
    tot_inv = {}
    inc = defaultdict(dict)
    concepts = set()
    for pre, el, s, e, dur, dims, v in facts:
        r = role_of(el, dims)
        if r:
            cd = clean_dims(dims)
            if cd is None:
                continue
            fam = "usgaap" if pre == "us-gaap" else "ext"
            key = (r[0], r[1], fam if r[0] == "gain" else "", s if dur else None, e)
            # same dims from two concepts of the same role: keep the first (avoid double counting)
            val[key].setdefault(cd, v)
            concepts.add(f"{pre}:{el}")
            continue
        if e == period and not dur:
            if el in FV_CONCEPTS:
                dd = dict(dims)
                lv = dd.get("FairValueByFairValueHierarchyLevelAxis")
                other = [(a, m) for a, m in dims if a != "FairValueByFairValueHierarchyLevelAxis"]
                if any(a in DROP_AXES or "Range" in a or "ValuationTechnique" in a or "ValuationApproach" in a for a, _ in other):
                    continue
                if lv is None and not other and el == "InvestmentOwnedAtFairValue":
                    tot_inv.setdefault("nodim", v)
                if lv:
                    m = re.search(r"Level([123])Member$", lv)
                    lab = ("L" + m.group(1)) if m and "And" not in lv else ("NAV" if re.search(r"NetAssetValue", lv) else
                                                                           ("TOT" if re.search(r"Level12And3|Level1Level2AndLevel3", lv) else None))
                    if lab:
                        lev[(el, lab)].setdefault(tuple(other), v)
                elif other and el != "InvestmentOwnedAtFairValue":
                    pass
                elif not other:
                    lev[(el, "TOT")].setdefault((), v)
        if dur and not dims and (el in INC_UNREAL or el in INC_REAL) and pre == "us-gaap":
            inc[("unreal" if el in INC_UNREAL else "real", s, e)].setdefault(el, v)
    # hierarchy totals at the period end: choose the concept with the largest Level 3 + 2 + 1 cover
    best = None
    for el in set(e for e, _ in lev):
        r = {lab: total_of(lev.get((el, lab), {}))[0] for lab in ["L1", "L2", "L3", "NAV", "TOT"]}
        s = np.nansum([r["L1"], r["L2"], r["L3"]])
        if best is None or s > best[1]:
            best = (el, s, r)
    # class-total mode: "allgroups" only if it reconciles the period-end Level 3 value with the hierarchy table and
    # the one-group total does not
    mode = "onegroup"
    endv = val.get(("value", "na", "", None, period))
    l3h = best[2]["L3"] if best else np.nan
    if endv and not np.isnan(l3h) and l3h > 0:
        a, b = total_of(endv, "onegroup")[0], total_of(endv, "allgroups")[0]
        if abs(b - l3h) <= 0.02 * l3h < abs(a - l3h):
            mode = "allgroups"
    totals = {k: total_of(d, mode) for k, d in val.items()}
    incd = {}
    for (kind, s, e), d in inc.items():
        order = INC_UNREAL if kind == "unreal" else INC_REAL
        incd[(kind, s, e)] = d[min(d, key=order.index)]
    return totals, best, tot_inv.get("nodim", np.nan), incd, concepts


# ----------------------------------------------------------------------------- HTML roll-forward (filings without XBRL)
HTML_DIRS = [RAW / "htm_old", RAW / "htm_old_l3", RAW / "htm"]   # htm_old: fetch_old_filings.py (eight largest BDCs);
                                                                   # htm_old_l3: fetch_html() below (the other BDCs)
_TR = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
_TD = re.compile(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")
_NUM = re.compile(r"^\(?-?[\d,]+(\.\d+)?\)?$|^[—–-]$")
BAL = re.compile(r"^(balance|fair value|beginning|ending)\b.*(beginning|as of|at |ending|end of|\d{4})|^(beginning|ending) balance", re.I)


def _cells(tr):
    import html as _h
    out = []
    for c in _TD.findall(tr):
        x = re.sub(r"\s+", " ", _h.unescape(_TAG.sub(" ", c)).replace("\xa0", " ")).strip()
        if x and x not in ("$", "%", ")", "("):
            out.append(x)
    return out


def _num(x):
    x = x.replace("$", "").replace(" ", "").rstrip(")")
    if x in ("—", "–", "-", ""):
        return 0.0
    neg = x.startswith("(")
    v = float(x.strip("(").replace(",", ""))
    return -v if neg else v


def parse_html_rollforward(path):
    """Level 3 roll-forward tables (total column = last number in each row) in a 10-Q / 10-K HTML document.
    Returns a list of dicts (months, begin, end, realized, unrealized, total, unit_hint) in document order."""
    import html as _h
    t = gzip.open(path, "rt", errors="ignore").read()
    out = []
    for m in re.finditer(r"<table\b.*?</table>", t, re.S | re.I):
        tb = m.group(0)
        if not re.search(r"unrealized", tb, re.I) or not re.search(r"purchases|fundings|originations", tb, re.I):
            continue
        pre = re.sub(r"\s+", " ", _h.unescape(_TAG.sub(" ", t[max(0, m.start() - 2500):m.start()])))
        if not re.search(r"Level\s*3|Level III", pre[-1200:] + _TAG.sub(" ", tb)[:600], re.I):
            continue
        if re.search(r"cash flows|operating activities", pre[-400:] + tb[:3000], re.I):
            continue
        rows = [c for c in (_cells(tr) for tr in _TR.findall(tb)) if c]
        bal, real, unreal, both = [], [], [], []
        kend = 1      # position of the Total column counted from the right
        for c in rows[:4]:
            if not any(_NUM.match(x.replace("$", "").replace(" ", "")) for x in c):
                tot = [i for i, x in enumerate(c) if re.match(r"total", x, re.I)]
                if tot and len(c) > 1:
                    kend = len(c) - tot[-1]
                    break
        for c in rows:
            lab = c[0]
            if re.search(r"still held|relating to|attributable|held at|held as of", lab, re.I):
                continue
            nums = [x for x in c[1:] if _NUM.match(x.replace("$", "").replace(" ", ""))]
            if not nums:
                continue
            v = _num(nums[-kend] if len(nums) >= kend else nums[-1])
            if BAL.search(lab):
                bal.append(v)
            elif re.search(r"realized and unrealized|realized/unrealized", lab, re.I) and not re.search(r"still held|relating to|attributable", lab, re.I):
                both.append(v)
            elif re.search(r"unrealized|appreciation|depreciation", lab, re.I) and not re.search(r"still held|relating to|attributable|held at", lab, re.I):
                unreal.append(v)
            elif re.search(r"realized", lab, re.I):
                real.append(v)
        if len(bal) < 2 or not (unreal or both):
            continue
        head = (pre[-600:] + " " + " ".join(" ".join(r) for r in rows[:3])).lower()
        mo = 3
        if re.search(r"nine months", head):
            mo = 9
        elif re.search(r"six months", head):
            mo = 6
        elif re.search(r"year ended|twelve months|years ended", head) and not re.search(r"three months", head):
            mo = 12
        if re.search(r"three months", head):
            mo = 3
        unit = "millions" if re.search(r"in millions", head + pre.lower()) else ("thousands" if re.search(r"in thousands|000s|000’s", head + pre.lower()) else "")
        r_, u_ = sum(real), sum(unreal)
        tot = (r_ + u_) if (real or unreal) else sum(both)      # a combined line is used only without separate lines
        out.append(dict(months=mo, begin=bal[0], end=bal[-1], realized=r_ if real else np.nan, unrealized=u_ if unreal else np.nan,
                        total=tot, unit_hint=unit, pos=m.start()))
    return out


def html_quarters(xb):
    """Quarterly Level 3 begin / end / gains from HTML for BDC-quarters, scaled to dollars by matching the order of
    magnitude of the XBRL Level 3 values of the same BDC (`xb`: the XBRL rows)."""
    rows = []
    files = {}
    for d in HTML_DIRS:
        for p in d.glob("*.htm.gz"):
            tk, per = p.name[:-7].rsplit("_", 1)
            if tk in BDCS and per in QE:
                files.setdefault((tk, per), p)
    for (tk, per), p in sorted(files.items()):
        try:
            cp = CACHE / f"html_{tk}_{per}.pkl" if CACHE else None
            if cp and cp.exists() and cp.stat().st_mtime > p.stat().st_mtime:
                tabs = pickle.loads(cp.read_bytes())
            else:
                tabs = parse_html_rollforward(p)
                if cp:
                    cp.write_bytes(pickle.dumps(tabs))
        except Exception as e:  # noqa: BLE001
            rows.append(dict(ticker=tk, period=per, status=f"html error {type(e).__name__}"))
            continue
        if not tabs:
            rows.append(dict(ticker=tk, period=per, status="no roll-forward table found"))
            continue
        # the first table for the current period: prefer a 3-month table; the first one in the document comes first
        # the first table is the current period; a 3-month table that ends at the same value is preferred over it
        t3 = [x for x in tabs if x["months"] == 3 and abs(x["end"] - tabs[0]["end"]) <= 1e-6 * abs(tabs[0]["end"]) + 0.5]
        first = t3[0] if t3 else tabs[0]
        y = tabs[0]
        rows.append(dict(ticker=tk, period=per, status="ok", months=first["months"], h_begin=first["begin"], h_end=first["end"],
                         h_realized=first["realized"], h_unrealized=first["unrealized"], h_total=first["total"], unit_hint=first["unit_hint"],
                         y_months=y["months"], y_begin=y["begin"], y_end=y["end"], y_realized=y["realized"], y_unrealized=y["unrealized"],
                         y_total=y["total"], n_tables=len(tabs), tabs=tabs))
    h = pd.DataFrame(rows)
    if h.empty:
        return h
    # scale: per BDC, the power of 1000 that brings the HTML end values closest (in logs) to the XBRL Level 3 values
    ref = xb.dropna(subset=["l3_end"]).groupby("ticker").l3_end.median()
    h["scale"] = np.nan
    for tk, g in h[h.status == "ok"].groupby("ticker"):
        if tk not in ref.index:
            continue
        med = g.h_end.abs().median()
        cands = [1.0, 1e3, 1e6]
        h.loc[g.index, "scale"] = min(cands, key=lambda c: abs(np.log(max(med * c, 1) / ref[tk])))
    for c in ["h_begin", "h_end", "h_realized", "h_unrealized", "h_total", "y_begin", "y_end", "y_realized", "y_unrealized", "y_total"]:
        h[c] = h[c] * h.scale
    h["tabs"] = h["tabs"].map(lambda x: x if isinstance(x, list) else [])
    # quarterly values: a 3-month table if the filing has one; else its year-to-date table minus the previous quarter's
    # year-to-date table of the same fiscal year (same starting balance)
    h = h.sort_values(["ticker", "period"]).reset_index(drop=True)
    for c in ["begin", "realized", "unrealized", "total"]:
        h["q_" + c] = np.where(h.months == 3, h["h_" + c], np.nan)
    h["q_rule"] = np.where(h.months == 3, "3m table", "")
    for i, r in h.iterrows():
        if r.get("status") != "ok" or r.months == 3:
            continue
        prev = h[(h.ticker == r.ticker) & (h.period == qstart(r.period)) & (h.status == "ok")]
        if not len(prev):
            continue
        p0 = prev.iloc[0]
        sc = p0.scale
        # any table of the previous filing covering three months less of the same fiscal year (same starting balance)
        m = [x for x in p0.tabs if x["months"] == r.y_months - 3 and abs(x["begin"] * sc - r.y_begin) <= 1e-6 * abs(r.y_begin) + 1]
        if m:
            x = m[0]
            for c in ["realized", "unrealized", "total"]:
                pv = x[c] * sc if not np.isnan(x[c]) else 0
                h.loc[i, "q_" + c] = r["y_" + c] - pv
            h.loc[i, "q_begin"] = x["end"] * sc
            h.loc[i, "q_rule"] = "ytd-diff"
    return h


# ----------------------------------------------------------------------------- assemble quarters
def qstart(e):
    return (pd.Timestamp(e) - pd.offsets.QuarterEnd(1)).strftime("%Y-%m-%d")


def months(s, e):
    a, b = pd.Timestamp(s), pd.Timestamp(e)
    return round((b - a).days / 30.4)


def build():
    files = {}
    for d in [RAW / "xbrl", OLD]:
        for p in d.glob("*.xml.gz"):
            t, per = p.name[:-7].rsplit("_", 1)
            if t in BDCS and per in QE:
                files[(t, per)] = p
    rows, cov = [], []
    for t in BDCS:
        pers = sorted(per for (tt, per) in files if tt == t)
        parsed = {}
        for per in pers:
            try:
                cp = CACHE / f"{t}_{per}.pkl" if CACHE else None
                if cp and cp.exists() and cp.stat().st_mtime > files[(t, per)].stat().st_mtime:
                    parsed[per] = pickle.loads(cp.read_bytes())
                else:
                    parsed[per] = parse_filing(files[(t, per)], per)
                    if cp:
                        cp.write_bytes(pickle.dumps(parsed[per]))
            except Exception as e:  # noqa: BLE001
                cov.append(dict(ticker=t, period=per, status=f"parse error {type(e).__name__}"))
        # pool facts: own filing first, then later filings' comparatives
        pool = {}
        for per in pers[::-1]:
            if per not in parsed:
                continue
            for k, v in parsed[per][0].items():
                if not np.isnan(v[0]):
                    pool[k] = (v[0], v[1], per)        # earlier loop = later filing; own filing overwrites last
        inc_pool = {}
        for per in pers[::-1]:
            if per in parsed:
                inc_pool.update(parsed[per][3])

        def qval(role, split, fam, e):
            s0 = qstart(e)
            # 3-month fact
            for (r, sp, f, s, ee), v in pool.items():
                if r == role and sp == split and f == fam and ee == e and s and abs(months(s, e) - 3) == 0:
                    return v[0], "3m"
            # YTD difference
            ytd = {(s): v for (r, sp, f, s, ee), v in pool.items() if r == role and sp == split and f == fam and ee == e and s and months(s, e) > 3}
            for s, v in ytd.items():
                prev = pool.get((role, split, fam, s, s0))
                if months(s, s0) >= 3 and prev is not None:
                    return v[0] - prev[0], "ytd-diff"
            return np.nan, ""

        def incq(kind, e):
            s0 = qstart(e)
            for (k, s, ee), v in inc_pool.items():
                if k == kind and ee == e and months(s, e) == 3:
                    return v
            for (k, s, ee), v in inc_pool.items():
                if k == kind and ee == e and months(s, e) > 3 and (k, s, s0) in inc_pool and months(s, s0) >= 3:
                    return v - inc_pool[(k, s, s0)]
            return np.nan

        gain_ends = {k[4] for k in pool if k[0] == "gain"}
        for per in QE[1:]:
            if per not in parsed and per not in gain_ends:
                continue
            if per in parsed:
                totals, best, totinv, incd, concepts = parsed[per]
                src = "own filing"
            else:   # quarter before the BDC's first XBRL filing: comparative columns of later filings only
                totals, best, totinv, incd, concepts = {}, None, np.nan, {}, set()
                src = "comparative in a later filing"
            s0 = qstart(per)
            end = pool.get(("value", "na", "", None, per), (np.nan,))[0]
            beg = pool.get(("value", "na", "", None, s0), (np.nan,))[0]
            g = {}
            for split in ["tot", "real", "unreal"]:
                for fam in ["usgaap", "ext"]:
                    g[(split, fam)] = qval("gain", split, fam, per)
            gv = {k: v[0] for k, v in g.items()}
            have = {k for k, v in gv.items() if not np.isnan(v)}
            real = np.nansum([gv[("real", f)] for f in ["usgaap", "ext"]]) if any(("real", f) in have for f in ["usgaap", "ext"]) else np.nan
            unreal = np.nansum([gv[("unreal", f)] for f in ["usgaap", "ext"]]) if any(("unreal", f) in have for f in ["usgaap", "ext"]) else np.nan
            tot_us, tot_ext = gv[("tot", "usgaap")], gv[("tot", "ext")]
            rule = ""
            if not np.isnan(real) and not np.isnan(unreal):
                total, rule = real + unreal, "real+unreal"
            elif not np.isnan(unreal) and not np.isnan(tot_us):
                # an unrealized line next to an unsplit us-gaap gain line: the us-gaap line is the realized one
                real, total, rule = tot_us, tot_us + unreal, "usgaap-as-realized+unreal"
            elif not np.isnan(unreal) and not np.isnan(tot_ext):
                # BCSF: an extension "included in earnings" line next to the unrealized (OCI-labelled) line is realized
                real, total, rule = tot_ext, tot_ext + unreal, "ext-as-realized+unreal"
            elif not np.isnan(real) and not np.isnan(tot_us):
                unreal, total, rule = tot_us, tot_us + real, "usgaap-as-unrealized+real"
            elif not np.isnan(tot_us):
                total, rule = tot_us, "usgaap-total"
            elif not np.isnan(tot_ext):
                total, rule = tot_ext, "ext-total"
            else:
                total = np.nan
            lv = best[2] if best else {}
            tv = totinv if not np.isnan(totinv) else (lv.get("TOT", np.nan) if lv else np.nan)
            if np.isnan(tv) and lv:
                tv = np.nansum([lv.get("L1"), lv.get("L2"), lv.get("L3"), lv.get("NAV")])
            iu, ir = incq("unreal", per), incq("real", per)
            # a single "total" gain line that equals the BDC's realized gain on all investments while the unrealized
            # change is not small is the realized line only (FDUS); it cannot measure the valuation change
            if rule in ("usgaap-total", "ext-total") and not np.isnan(ir) and not np.isnan(iu) and not np.isnan(beg) and \
                    abs(total - ir) <= 0.01 * abs(ir) + 1 and abs(iu) > 0.001 * beg:
                real, total, rule = total, np.nan, rule + ":realized-only(excluded)"
            rows.append(dict(ticker=t, period=per, l3_begin=beg, l3_end=end, l3_gain_total=total, l3_realized=real, l3_unrealized=unreal,
                             gain_rule=rule, lv1=lv.get("L1", np.nan) if lv else np.nan, lv2=lv.get("L2", np.nan) if lv else np.nan,
                             lv3=lv.get("L3", np.nan) if lv else np.nan, lv_nav=lv.get("NAV", np.nan) if lv else np.nan,
                             total_fv=tv, hier_concept=best[0] if best else "", inc_unrealized=iu, inc_realized=ir,
                             source=src, concepts=";".join(sorted(concepts))[:400]))
    d = pd.DataFrame(rows).sort_values(["ticker", "period"]).reset_index(drop=True)
    prev_end = d.groupby("ticker").l3_end.shift(1)
    prev_per = d.groupby("ticker").period.shift(1)
    consec = prev_per == d.period.map(qstart)
    prev_lv3 = d.groupby("ticker").lv3.shift(1)
    d["begin_from_hier"] = d.l3_begin.isna() & consec & prev_lv3.notna()
    d.loc[d.begin_from_hier, "l3_begin"] = prev_lv3[d.begin_from_hier]
    d["begin_mismatch"] = consec & prev_end.notna() & d.l3_begin.notna() & ((d.l3_begin - prev_end).abs() > 0.01 * prev_end.abs())
    d["l3_gt_total"] = d.total_fv.notna() & d.l3_end.notna() & (d.l3_end > 1.01 * d.total_fv)
    incg = d.inc_unrealized.fillna(0) + d.inc_realized.fillna(0)
    d["gain_vs_income"] = d.inc_unrealized.notna() & d.l3_gain_total.notna() & (np.sign(d.l3_gain_total) != np.sign(incg)) & \
        ((d.l3_gain_total - incg).abs() > 0.02 * d.l3_begin.abs())
    inct = d.inc_unrealized + d.inc_realized
    l3sh = d.lv3 / d.total_fv
    d["gain_inconsistent"] = (l3sh >= 0.9) & inct.notna() & d.l3_gain_total.notna() & \
        ((d.l3_gain_total - inct).abs() > 0.004 * d.l3_begin + 0.3 * inct.abs())
    d["l3_vs_hier"] = d.lv3.notna() & d.l3_end.notna() & ((d.l3_end - d.lv3).abs() > 0.02 * d.lv3)
    d["ok"] = d.l3_begin.notna() & d.l3_gain_total.notna() & (d.l3_begin > 0) & ~d.begin_mismatch & ~d.l3_gt_total & ~d.gain_vs_income & ~d.gain_inconsistent
    d["r_total"] = 100 * d.l3_gain_total / d.l3_begin
    d["r_unreal"] = 100 * d.l3_unrealized / d.l3_begin
    return d, pd.DataFrame(cov)


def add_html(d):
    """Fill BDC-quarters without a usable XBRL roll-forward from the HTML tables; report agreement where both exist."""
    h = html_quarters(d)
    if h.empty:
        return d, h
    v = d.merge(h[h.status == "ok"], on=["ticker", "period"], how="inner")
    v = v[v.l3_gain_total.notna() & v.q_total.notna()]
    v["agree_begin"] = (v.q_begin - v.l3_begin).abs() <= 0.01 * v.l3_begin
    v["agree_gain"] = (v.q_total - v.l3_gain_total).abs() <= 0.001 * v.l3_begin + 0.05 * v.l3_gain_total.abs()
    # where both sources exist and disagree, keep the one closer to the BDC's total realized + unrealized gain on all
    # investments in the income statement (Level 3 is most of every book); without that figure, drop the quarter
    v["inc_total"] = v.inc_realized + v.inc_unrealized
    dis = v[~(v.agree_begin & v.agree_gain)]
    use_html, drop = set(), set()
    for r in dis.itertuples():
        if np.isnan(r.inc_total) or not r.agree_begin:
            drop.add((r.ticker, r.period))
        elif abs(r.q_total - r.inc_total) < abs(r.l3_gain_total - r.inc_total):
            use_html.add((r.ticker, r.period))
    v["chosen"] = ["html" if (t, p) in use_html else ("dropped" if (t, p) in drop else "xbrl") for t, p in zip(v.ticker, v.period)]
    v[["ticker", "period", "l3_begin", "q_begin", "l3_gain_total", "q_total", "inc_total", "q_rule", "agree_begin", "agree_gain",
       "chosen"]].to_csv(ROOT / "output/l3_html_validation.csv", index=False, float_format="%.6g")
    dm = [(t, p) in drop for t, p in zip(d.ticker, d.period)]
    d.loc[dm, "ok"] = False
    d.loc[dm, "gain_rule"] = d.loc[dm, "gain_rule"].fillna("") + ";xbrl/html disagree, no income figure (excluded)"
    have = set(zip(d.ticker[d.ok], d.period[d.ok])) - use_html
    add = h[(h.status == "ok") & h.q_total.notna() & h.q_begin.notna()]
    add = add[[(t, p) not in have and (t, p) not in drop for t, p in zip(add.ticker, add.period)]]
    new = pd.DataFrame(dict(ticker=add.ticker, period=add.period, l3_begin=add.q_begin, l3_end=add.h_end, l3_gain_total=add.q_total,
                            l3_realized=add.q_realized, l3_unrealized=add.q_unrealized, gain_rule="html:" + add.q_rule, source="html table"))
    d = pd.concat([d[[(t, p) not in set(zip(new.ticker, new.period)) for t, p in zip(d.ticker, d.period)]], new], ignore_index=True)
    d = d.sort_values(["ticker", "period"]).reset_index(drop=True)
    hr = d.source == "html table"
    prev_end = d.groupby("ticker").l3_end.shift(1)
    consec = d.groupby("ticker").period.shift(1) == d.period.map(qstart)
    mis = consec & prev_end.notna() & ((d.l3_begin - prev_end).abs() > 0.01 * prev_end.abs())
    for c in ["begin_mismatch", "l3_gt_total", "gain_vs_income", "gain_inconsistent", "l3_vs_hier", "begin_from_hier"]:
        d[c] = d[c].fillna(False).astype(bool)
    d.loc[hr, "begin_mismatch"] = mis[hr]
    d.loc[hr, "ok"] = (d.l3_begin > 0) & d.l3_gain_total.notna() & ~mis
    d["ok"] = d.ok.fillna(False).astype(bool)
    d["r_total"] = 100 * d.l3_gain_total / d.l3_begin
    d["r_unreal"] = 100 * d.l3_unrealized / d.l3_begin
    return d, h


def main():
    if not OFFLINE:
        fetch()
        fetch_html()
    d, cov = build()
    d, h = add_html(d)
    d.to_csv(ROOT / "data/level3_rollforward.csv", index=False, float_format="%.6g")
    c = d[["ticker", "period", "ok", "begin_mismatch", "l3_gt_total", "gain_vs_income", "gain_inconsistent", "l3_vs_hier", "begin_from_hier", "gain_rule"]].copy()
    c["status"] = np.where(d.ok, "ok", np.where(d.l3_begin.isna() | (d.l3_begin <= 0), "no Level 3 start value",
                  np.where(d.l3_gain_total.isna(), "no Level 3 gain fact", "failed validation")))
    c = pd.concat([c, cov], ignore_index=True)
    c.to_csv(ROOT / "output/l3_coverage.csv", index=False)
    print(c.status.value_counts().to_string())
    print(c.groupby("ticker").status.apply(lambda s: (s == "ok").sum()).to_string())


if __name__ == "__main__":
    main()
