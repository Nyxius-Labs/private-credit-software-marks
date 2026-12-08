"""Parse the HTML schedules of investments of 10-Q / 10-K filings with period ends 2019Q4 to 2022Q2 (no XBRL position
tags) into position rows with the columns of data/positions.csv.gz (added 2026-12-07, 2020Q1 extension).

Run from the repo root: python3 code/parse_old_htm.py            (2019Q4-2022Q2 filings from fetch_old_filings.py)
                        python3 code/parse_old_htm.py --overlap  (also parse the 2022Q3 and 2022Q4 inline filings of the
                                                                  same BDCs as a check against the XBRL panel)
Input:  data/raw/htm_old/<T>_<period>.htm.gz, data/filings_old.csv; with --overlap also data/raw/htm/<T>_<period>.htm.gz
Output: data/positions_early.csv.gz, output/early_coverage.csv; with --overlap output/early_overlap_check.csv

Method. Each <table> is laid out on a column grid (colspan respected). A table belongs to the current-period schedule if
the nearest page heading above it that names a "schedule of investments" carries the filing's period date; parsing stops
at the first heading of another date or at the notes. In each schedule table the header row (the row with "fair value"
and "cost") names the columns; every data cell is assigned to the header cell whose column span contains it. A row is a
position if it has a fair value and an instrument (or borrower) cell; rows without either (subtotals) and "total" rows are
skipped. The borrower name is carried down over continuation rows; rows with text but no numbers are borrower rows when
they carry a business description (MAIN style), otherwise section headers (industry or instrument class). Lien class uses
build_panel.lien on the instrument text, then on the section headers. Validation: the sum of parsed fair values is
compared with two reported totals, the schedule's own "Total investments" line and the balance sheet's investments at
fair value; a BDC-quarter is kept (parse_ok) only if it agrees with one of them within 2%.
"""
import gzip, html, pathlib, re, sys
import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_panel import clean_name, name_key, lien  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
TABLE = re.compile(r"<table\b.*?</table>", re.S | re.I)
TR = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
TD = re.compile(r"<t([dh])\b([^>]*)>(.*?)</t[dh]>", re.S | re.I)
TAG = re.compile(r"<[^>]+>")
MONTHS = {"03-31": "March 31", "06-30": "June 30", "09-30": "September 30", "12-31": "December 31"}
DATE = re.compile(r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d\s?\d\s?\d\s?\d)\b", re.I)
SCHED = re.compile(r"schedules?\s+of\s+investments", re.I)
NOTES = re.compile(r"notes\s+to\s+(?:the\s+)?(?:unaudited\s+)?(?:consolidated\s+)?(?:condensed\s+)?financial\s+statements", re.I)
NONUSD = re.compile(r"€|£|\bEUR\b|\bGBP\b|\bCAD\b|C\$|A\$|\bAUD\b|\bNOK\b|\bSEK\b|\bCHF\b|\bNZD\b|\bDKK\b|\bJPY\b|Euribor|SONIA|CDOR|BBSY|"
                    r"STIBOR|NIBOR|BKBM|CIBOR|SARON|TONA|\bE\s*\+|\bSN\s*\+|\bC\s*\+|\bB\s*\+", re.I)


def text(s):
    s = html.unescape(TAG.sub(" ", s)).replace("\xa0", " ").replace("​", " ")
    return re.sub(r"\s+", " ", s).strip()


def grid(tbl):
    """Rows of (start column, colspan, text); cells covered by a rowspan from a row above shift later cells right."""
    rows, carry = [], {}                                       # carry: column -> (rows left, span)
    for m in TR.finditer(tbl):
        col, cells, newcarry = 0, [], {}
        for kind, attrs, body in TD.findall(m.group(1)):
            while col in carry:
                left, sp = carry[col]
                if left > 1:
                    newcarry[col] = (left - 1, sp)
                col += sp
            cs = re.search(r"colspan\s*=\s*[\"']?(\d+)", attrs, re.I)
            rs = re.search(r"rowspan\s*=\s*[\"']?(\d+)", attrs, re.I)
            span = int(cs.group(1)) if cs else 1
            if rs and int(rs.group(1)) > 1:
                newcarry[col] = (int(rs.group(1)) - 1, span)
            t = text(body)
            if t:
                cells.append((col, span, t))
            col += span
        for c, v in carry.items():                             # rowspans at the end of the row
            if c >= col and v[0] > 1:
                newcarry[c] = (v[0] - 1, v[1])
        carry = newcarry
        rows.append(cells)
    return rows


def num(s):
    if re.fullmatch(r"(\(\s*[0-9a-zA-Z]{1,3}\s*\)\s*)+", s.strip()) and not re.fullmatch(r"\(\s*\d+\s*\)", s.strip()):
        return None
    if re.fullmatch(r"\(\s*\d{1,2}\s*\)", s.strip()):
        return None                       # footnote marker such as (2); a negative value prints with a comma, decimal or $
    s = s.replace("$", "").replace(",", "").replace("%", "").strip()
    if s in ("—", "-", "–", "−", "— ", ""):
        return 0.0
    neg = s.startswith("(")
    s = s.strip("()").strip()
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


FIELDS = [("pct", r"percent|% of|net assets"), ("fv", r"fair\s*value"), ("cost", r"cost"),
          ("par", r"principal|par\b|par amount|par value|shares|units|amount|quantity"),
          ("industry", r"industry|business description|description"), ("rate", r"interest|rate|coupon|spread|reference|yield"),
          ("maturity", r"maturity|due"), ("date", r"acquisition|investment date|initial"),
          ("instr", r"type of investment|investment type|investments?\b|security|instrument"),
          ("name", r"compan|issuer|borrower|portfolio")]


def header_map(hrows):
    """Column spans for each field from the header row(s): list of (start, end, field)."""
    spans = {}
    for cells in hrows:
        for c, sp, t in cells:
            if len(t) > 70 or SCHED.search(t):
                continue
            spans.setdefault((c, c + sp), []).append(t)
    out = []
    for (a, b), ts in spans.items():
        lab = " ".join(ts).lower()
        f = None
        if re.search(r"fair\s*value", lab) and not re.search(r"percent|% of", lab):
            f = "fv"
        else:
            for k, rx in FIELDS:
                if k != "fv" and re.search(rx, lab):
                    f = k
                    break
        if f == "par" and re.search(r"cost", lab):
            f = "cost"
        if f:
            out.append((a, b, f, lab))
    return out


def field_of(c, hm, numeric=True):
    for a, b, f, _ in hm:
        if a <= c < b:
            return f
    if not numeric:
        return None
    best = None
    for a, b, f, _ in hm:        # nearest header cell within two columns (numbers often sit just outside the span)
        d = min(abs(c - a), abs(c - (b - 1)))
        if d <= 2 and (best is None or d < best[0]):
            best = (d, f)
    return best[1] if best else None


def _score(hm, rows):
    sc = 0
    for r in rows:
        f = {}
        for c, sp, t in r:
            v = num(t)
            if v is not None and re.search(r"\d", t):
                f.setdefault(field_of(c, hm), []).append(v)
        if f.get("fv") and (f.get("cost") or f.get("par")):
            sc += 1
    return sc


def realign(hm, rows):
    """Some filings print the header row on a column grid shifted against the data rows (e.g. GBDC 2020). If few rows
    find a fair value under the header as printed, shift the header cells from some column on by the offset that lets
    the most rows find a fair value and a cost or principal."""
    numeric_rows = [r for r in rows if sum(1 for _, _, t in r if num(t) is not None and re.search(r"\d", t)) >= 3]
    if not numeric_rows:
        return hm
    base = _score(hm, numeric_rows)
    if base >= 0.6 * len(numeric_rows):
        return hm
    best = (base, 0, hm)
    starts = sorted({a for a, *_ in hm})
    for bp in starts:
        for shift in range(-6, 7):
            if shift == 0:
                continue
            h2 = [(a + shift, b + shift, f, lab) if a >= bp else (a, b, f, lab) for a, b, f, lab in hm]
            sc = _score(h2, numeric_rows)
            if sc > best[0] or (sc == best[0] and abs(shift) < abs(best[1])):
                best = (sc, shift, h2)
    return best[2]


def parse(doc, period, scale_default=1000.0, debug=False):
    y, md = period[:4], period[5:]
    want = (MONTHS[md].lower(), y)
    scale = scale_default
    pos, state, hdrs, name, totals, seen_cur, done = [], None, [], "", [], False, False
    last = 0
    sc = None
    last_hm = None
    lien_hdr = ""
    bs_total = None
    for tm in TABLE.finditer(doc):
        gap = text(doc[last:tm.start()])
        last = tm.end()
        tbl = tm.group(0)
        rows = grid(tbl)
        flat = " ".join(t for r in rows[:6] for _, _, t in r)
        for blob in (gap + " " + flat,):
            for sm in SCHED.finditer(blob):
                if re.search(r"(?i)\b(see|including|to|in|our|of|on|and)\s+(the\s+)?(accompanying\s+)?(unaudited\s+)?(consolidated\s+)?$", blob[max(0, sm.start() - 40):sm.start()]):
                    continue                                   # a reference to the schedule in running text, not a page heading
                dm = DATE.search(blob[sm.end(): sm.end() + 80])
                between = blob[sm.end(): sm.end() + dm.start()] if dm else ""
                if dm and not all(w in ("continued", "unaudited", "as", "of", "at", "condensed", "consolidated", "in", "thousands", "dollars",
                                        "millions", "amounts", "dollar", "except", "share", "and", "per", "data")
                                  for w in re.findall(r"[a-z]+", between.lower())):
                    dm = None
                if dm and not re.match(r"\s*,?\s*and\s", blob[sm.end() + dm.end(): sm.end() + dm.end() + 12]):
                    d = (f"{dm.group(1).lower()} {int(dm.group(2))}", dm.group(3).replace(" ", ""))
                    if seen_cur and d != want:
                        done = True
                    state = d
            if seen_cur and not SCHED.search(blob):
                for nm_ in NOTES.finditer(blob):
                    pre = blob[max(0, nm_.start() - 25):nm_.start()].lower()
                    if not re.search(r"(see|accompanying|the|these|our|in|to)\s*$", pre):
                        done = True                            # a notes heading: the schedule has ended
        if not seen_cur and bs_total is None:
            for r in rows:
                if r and re.match(r"(?i)(total\s+)?investments,?\s+(at\s+)?fair\s+value", r[0][2]):
                    v = [num(t) for _, _, t in r[1:] if num(t) is not None and re.search(r"\d", t)]
                    if v:
                        bs_total = v[0]
                        break
        if debug:
            print("TBL", tm.start(), state, seen_cur, len(pos), flat[:90])
        if done:
            break
        if state != want:
            continue
        hi = [i for i, r in enumerate(rows) if any(re.search(r"fair\s*value", t, re.I) and len(t) < 60 for _, _, t in r)
              and any(re.search(r"cost", t, re.I) and len(t) < 60 for _, _, t in r)]
        has_fv_label = any(re.search(r"fair\s*value", t, re.I) for r in rows[:4] for _, _, t in r)
        if not hi and has_fv_label:
            continue                                           # a table with its own (other) header, e.g. affiliate roll-forwards
        if not hi and last_hm is not None and seen_cur:
            h, hm_reuse = -1, last_hm                          # continuation page without a repeated header row
        elif not hi:
            continue
        else:
            h, hm_reuse = hi[0], None
        hrows = [] if h < 0 else [r for r in rows[max(0, h - 2):h + 1] if r and not any(num(t) is not None and not re.search(r"[a-z]", t, re.I) for _, _, t in r)]
        hm = header_map(hrows) if hm_reuse is None else hm_reuse
        if hm_reuse is None:
            hm = realign(hm, rows[h + 1:])
        htxt = " ".join(t for r in hrows for _, _, t in r)
        if re.search(r"purchases|redemptions|realized|transfers? (in|out)|dividend income|interest income|gross additions|gross reductions|"
                     r"beginning|end of period|as of (?:march|june|september|december)", htxt, re.I):
            continue                                           # affiliate roll-forward and summary tables, not the schedule
        if not any(f == "fv" for *_, f, _ in hm):
            continue
        if not seen_cur:
            ctx = (gap + " " + flat).lower()
            sc = 1e6 if re.search(r"in millions|millions of dollars|\$ in millions", ctx) else 1000.0
        seen_cur = True
        last_hm = hm
        if re.search(r"in millions|\$ in millions", (gap + " " + flat).lower()):
            sc = 1e6
        if not any(f == "name" for *_, f, _ in hm):
            # BXSL / BCRED style: the first column ("Investments") holds the borrower; the instrument is a section header
            c0 = min(hm, key=lambda z: z[0])
            if c0[2] == "instr" and c0[0] <= 1:
                hm = [(a, b, "name" if (a, b) == (c0[0], c0[1]) else f, lab) for a, b, f, lab in hm]
        firstcol = min(a for a, *_ in hm)
        for r in rows[h + 1:]:
            if not r:
                continue
            got = {}
            for c, sp, t in r:
                f = field_of(c, hm, num(t) is not None)
                if f is None and c < max(firstcol, 2) and num(t) is None and not got.get("name"):
                    f = "name"
                if f is None:
                    continue
                got.setdefault(f, []).append(t)
            joined = " | ".join(t for _, _, t in r)
            first = r[0][2]
            if re.match(r"(?i)(grand total|total|subtotal|net\b|net assets|liabilities in excess)", first) or re.search(r"(?i)net assets\s*[—-]", first):
                if re.match(r"(?i)(total\s+(portfolio\s+)?investments|grand total)", first) and got.get("fv"):
                    v = [num(x) for x in got["fv"] if num(x) is not None]
                    if v:
                        totals.append(v[-1])
                    if re.match(r"(?i)(total\s+investments\s*(?:\(|$|-|—|at fair value|,)|grand total)", first):
                        done = True                            # summaries after the grand total are not positions
                        break
                continue
            fvv = [num(x) for x in got.get("fv", []) if num(x) is not None]
            hasnum = any(num(t) is not None and re.search(r"\d", t) for _, _, t in r)
            nm = " ".join(got.get("name", []))
            ins = " ".join(got.get("instr", []))
            if not fvv:
                if not hasnum and r:
                    if got.get("industry") and nm and not got.get("fv"):
                        name, hdrs_cur = nm, None             # borrower row (MAIN style)
                    elif len(r) <= 3 and not got.get("instr"):
                        hdrs.append(joined[:160])
                        if re.search(r"lien|secured|subordinat|unsecured|equity|mezz|structured|debt investments|preferred|common", joined, re.I) and len(joined) < 80:
                            lien_hdr = joined[:160]
                        hdrs = hdrs[-4:]
                    elif nm and not ins:
                        name = nm
                continue
            # a borrower name in the name column (if the column is not really the instrument)
            if nm and ins:
                name = nm
            elif nm and not re.match(r"(?i)(first|second|1st|2nd|senior|subordinat|unsecured|secured|term loan|revolv|delayed|common|preferred|"
                                   r"class |warrant|series|units?\b|membership|equity|limited partnership|lp interest|one stop|unitranche|"
                                   r"junior|mezz|notes?\b|loan)", nm):
                name = nm
            elif nm and not ins:
                ins = nm
            if not (ins or nm):
                continue                                       # subtotal row
            if (pos and not any(got.get(k) for k in ("instr", "rate", "maturity", "industry", "date"))
                    and pos[-1]["name_raw"] == name and abs(pos[-1]["fv"] - fvv[-1] * sc) < 1):
                continue                                       # a company subtotal that repeats the name and value (FSK)
            parv = [num(x) for x in got.get("par", []) if num(x) is not None]
            costv = [num(x) for x in got.get("cost", []) if num(x) is not None]
            par = parv[-1] if parv else np.nan
            rowtxt = " | ".join([ins] + got.get("rate", []) + got.get("maturity", []))
            mpar = re.search(r"\((\$|€|£|C\$|A\$|CAD |EUR |GBP |AUD |NOK |SEK )?\s*([\d,.]+)\s*par", ins)
            if mpar:                                           # ARCC style: par printed inside the instrument text
                par = float(mpar.group(2).replace(",", ""))
            rate_txt = " ".join(got.get("rate", [])) + " " + ins
            spm = re.search(r"(?:\+|plus)\s*(\d+(?:\.\d+)?)\s*%", rate_txt)
            if not spm:                                        # FSK style: L+450 in basis points
                bpm = re.search(r"\+\s*(\d{2,4})\b(?![.%\d])", rate_txt)
                spm = re.match(r"(.*)", str(int(bpm.group(1)) / 100)) if bpm and int(bpm.group(1)) >= 25 else None
            pikm = re.search(r"(\d+(?:\.\d+)?)\s*%\s*PIK", rate_txt, re.I)
            pos.append(dict(name_raw=name, instr=ins, fv=fvv[-1] * sc, cost=(costv[-1] * sc) if costv else np.nan,
                            par=par * sc if par == par else np.nan, rate_txt=rate_txt[:200],
                            spread=float(spm.group(1)) / 100 if spm else np.nan,
                            pik=bool(re.search(r"\bPIK\b", rate_txt, re.I)),
                            pik_rate=float(pikm.group(1)) / 100 if pikm else (np.nan if not re.search(r"\bPIK\b", rate_txt, re.I) else 0.0001),
                            nonusd=bool(NONUSD.search(joined) or (mpar and mpar.group(1) and mpar.group(1).strip() not in ("$",))),
                            row_text=joined[:400], hdrs=list(hdrs[::-1]), lien_hdr=lien_hdr))
    # two reported totals: the schedule's own "total investments" line and the balance sheet's investments at fair value
    ts = totals[-1] * sc if sc and totals and totals[-1] > 0 else np.nan
    tb = bs_total * sc if sc and bs_total else np.nan
    return pos, (ts, tb)


def build(files):
    allrows, cov = [], []
    for t, p, f, form, filed in files:
        doc = gzip.open(f).read().decode("utf8", "ignore")
        pos, (ts, tb) = parse(doc, p)
        fvs = sum(x["fv"] for x in pos)
        # a BDC-quarter passes if the parsed fair values add up, within 2%, to either reported total
        cands = [v for v in (ts, tb) if v == v and v > 0]
        tot = min(cands, key=lambda v: abs(fvs / v - 1)) if cands else np.nan
        ok = bool(tot == tot and abs(fvs / tot - 1) <= 0.02)
        cov.append(dict(ticker=t, period=p, n_rows=len(pos), fv_parsed_bn=fvs / 1e9, fv_total_schedule_bn=ts / 1e9,
                        fv_total_balance_sheet_bn=tb / 1e9, fv_reported_bn=tot / 1e9 if tot == tot else np.nan,
                        ratio=fvs / tot if tot == tot and tot else np.nan, ok=ok))
        print(t, p, len(pos), round(fvs / 1e9, 2), round(tot / 1e9, 2) if tot == tot else None, ok, flush=True)
        for x in pos:
            h = (x["hdrs"] + ["", "", "", ""])[:4]
            ln = lien(x["instr"] + " | " + x["row_text"])
            if ln == "other":
                for hh in h + [x["lien_hdr"]]:
                    if re.search(r"lien|secured|subordinat|unsecured|equity|mezz", hh, re.I):
                        ln = lien(hh)
                        break
            b = clean_name(x["name_raw"])
            allrows.append(dict(ticker=t, period=p, form=form, filed=filed, identifier=(x["name_raw"] + " | " + x["instr"])[:300],
                                borrower=b, bkey=name_key(b), lien=ln, fv=x["fv"], cost=x["cost"], par=x["par"],
                                par_unit="USD" if not x["nonusd"] else "nonUSD", usd_par=not x["nonusd"],
                                fv_par=x["fv"] / x["par"] if x["par"] and x["par"] == x["par"] else np.nan,
                                rate=np.nan, spread=x["spread"], pik_rate=x["pik_rate"],
                                textblob=(x["instr"] + " || " + x["row_text"] + " || " + h[0] + " || " + x["name_raw"])[:900],
                                hdr1=h[0], parse_ok=ok))
    return pd.DataFrame(allrows), pd.DataFrame(cov)


def main():
    fo = pd.read_csv(ROOT / "data/filings_old.csv")
    fo = fo[fo.ok]
    files = [(r.ticker, r.period, ROOT / "data/raw/htm_old" / f"{r.ticker}_{r.period}.htm.gz", r.form, r.filed) for r in fo.itertuples()]
    d, cov = build(files)
    d = d[(d.bkey != "") & ~d.borrower.str.match(r"(?i)total\b")]
    d.to_csv(ROOT / "data/positions_early.csv.gz", index=False)
    cov.to_csv(ROOT / "output/early_coverage.csv", index=False)
    print(cov.groupby("ticker").ok.agg(["sum", "size"]))
    if "--overlap" in sys.argv:
        overlap(sorted(fo.ticker.unique()))


def overlap(tickers):
    """Parse the 2022Q3/2022Q4 inline filings of the same BDCs with this parser and compare with the XBRL panel."""
    fl = pd.read_csv(ROOT / "data/filings.csv")
    fl = fl[fl.ticker.isin(tickers) & fl.period.isin(["2022-09-30", "2022-12-31"]) & fl.ok]
    files = [(r.ticker, r.period, ROOT / "data/raw/htm" / f"{r.ticker}_{r.period}.htm.gz", r.form, r.filed) for r in fl.itertuples()]
    d, cov = build(files)
    x = pd.read_csv(ROOT / "data/positions.csv.gz", low_memory=False)
    x = x[x.ticker.isin(tickers) & x.period.isin(["2022-09-30", "2022-12-31"])]
    out = []

    def units(z):
        z = z[z.usd_par & (z.fv > 0) & (z.par > 0)]
        z = z[(z.fv / z.par).between(0.02, 1.25)]
        u = z.groupby(["ticker", "period", "bkey", "lien"]).agg(fv=("fv", "sum"), par=("par", "sum")).reset_index()
        u["mark"] = 100 * u.fv / u.par
        return u
    ua, ub = units(d), units(x)
    for (t, p), g in ub[ub.lien == "first_lien"].groupby(["ticker", "period"]):
        a = ua[(ua.ticker == t) & (ua.period == p) & (ua.lien == "first_lien")]
        m = g.merge(a, on=["ticker", "period", "bkey", "lien"], suffixes=("_x", "_h"))
        c = cov[(cov.ticker == t) & (cov.period == p)]
        out.append(dict(ticker=t, period=p, parse_ok=bool(c.ok.iloc[0]) if len(c) else False,
                        xbrl_fl_units=len(g), html_fl_units=len(a), matched=len(m),
                        matched_par_share=m.par_x.sum() / g.par.sum() if len(g) else np.nan,
                        median_abs_mark_gap=(m.mark_x - m.mark_h).abs().median() if len(m) else np.nan,
                        share_within_half_cent=((m.mark_x - m.mark_h).abs() < 0.5).mean() if len(m) else np.nan,
                        fv_ratio_html_xbrl=a.fv.sum() / g.fv.sum() if len(g) else np.nan))
    o = pd.DataFrame(out)
    o.to_csv(ROOT / "output/early_overlap_check.csv", index=False)
    print(o.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
