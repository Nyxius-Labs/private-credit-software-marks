"""Recover the untagged text around each tagged position in the inline-XBRL schedule of investments:
the row's own text (borrower name, business description, industry column if any) and the nearest
preceding header rows (industry section headers in most BDCs).

Run from the repo root: python3 code/parse_htm.py
Input:  data/raw/htm/*.htm.gz, data/holdings_xbrl.csv.gz (for the context ids)
Output: data/holdings_text.csv.gz  (ticker, period, context, row_name, row_text, hdr1..hdr4)
row_name: first cell of the row, or of the last row whose first cell is not an instrument description (tranche rows inherit the borrower).
"""
import gzip, html, pathlib, re
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
TR = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
TD = re.compile(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", re.S | re.I)
CREF = re.compile(r'<ix:nonFraction\b[^>]*contextRef="([^"]+)"', re.I)
TAG = re.compile(r"<[^>]+>")
INSTR = re.compile(r"^(\(?\d+\)|first|second|1st|2nd|third|senior|subordinated|unitranche|one stop|revolv|term loan|delayed|common|preferred|"
                   r"class |warrant|series|units?\b|membership|equity|lp interest|limited partnership|partnership|secured|unsecured|junior|"
                   r"mezz|structured|notes?\b|bonds?\b|loan|incremental|ddtl|tl\b|sofr|s\s*\+|l\s*\+|prime|fixed|\$|[\d.,%]+$)", re.I)
SKIP_HDR = re.compile(r"^(total|subtotal|\(?continued\)?|see accompanying|the accompanying|company|portfolio company|investments?|"
                      r"\(in thousands|\(dollars|par|principal|cost|fair value|amortized|% of|percentage|maturity|interest|reference|spread|"
                      r"business description|industry|footnotes?|acquisition date|initial acquisition)", re.I)


def cells(tr):
    out = []
    for c in TD.findall(tr):
        s = html.unescape(TAG.sub(" ", c)).replace("\xa0", " ")
        s = re.sub(r"\s+", " ", s).strip()
        if s and s not in ("$", "%", ")", "(", "—", "-"):
            out.append(s)
    return out


def main():
    hx = pd.read_csv(ROOT / "data/holdings_xbrl.csv.gz", usecols=["ticker", "period", "context"])
    want = hx.groupby(["ticker", "period"]).context.apply(set).to_dict()
    rows = []
    for (t, p), ctxs in want.items():
        f = ROOT / "data/raw/htm" / f"{t}_{p}.htm.gz"
        if not f.exists():
            print("missing", f); continue
        doc = gzip.open(f).read().decode("utf8", "ignore")
        hdrs, seen, name = [], set(), ""
        for m in TR.finditer(doc):
            tr = m.group(1)
            crefs = [c for c in CREF.findall(tr) if c in ctxs]
            cs = cells(tr)
            if not crefs:
                if cs and len(cs) <= 3:
                    h = " ".join(cs)[:160]
                    if not SKIP_HDR.match(h) and not re.fullmatch(r"[\d,.$%()\s—-]+", h):
                        hdrs.append(h)
                        hdrs = hdrs[-4:]
                continue
            rt = " | ".join(cs)[:400]
            if cs and not INSTR.match(cs[0]):
                name = cs[0][:160]
            for c in set(crefs):
                if c in seen:
                    continue
                seen.add(c)
                h = (hdrs[::-1] + ["", "", "", ""])[:4]
                rows.append(dict(ticker=t, period=p, context=c, row_name=name, row_text=rt, hdr1=h[0], hdr2=h[1], hdr3=h[2], hdr4=h[3]))
        print(t, p, len(seen), "of", len(ctxs), flush=True)
    pd.DataFrame(rows).to_csv(ROOT / "data/holdings_text.csv.gz", index=False)


if __name__ == "__main__":
    main()
