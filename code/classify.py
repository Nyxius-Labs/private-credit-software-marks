"""Apply data/CLASSIFY_RULE.md. Uses only text and the hand list; reads no fair values.

Run from the repo root: python3 code/classify.py
Input:  data/positions.csv.gz (text columns only), data/hand_codes.csv, data/events.csv
Output: data/borrower_class.csv, output/classify_summary.txt
"""
import pathlib, re
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
KW = [("legal", r"\blegal\b|e-?discovery|law firm|litigation|contract (?:lifecycle|management)|compliance software|\bgrc\b|intellectual property"),
      ("security", r"cyber|security (?:software|solutions?|platform|tools)|\bidentity\b|threat|endpoint|firewall|encryption|access management|fraud prevention"),
      ("crm_support", r"\bcrm\b|customer (?:relationship|experience|engagement|support|service)|contact cent|call cent|help ?desk|sales (?:enablement|performance|engagement)|marketing (?:automation|software)"),
      ("hr", r"human capital|\bhr\b|\bhcm\b|payroll|talent|recruit|workforce management|benefits (?:administration|solutions)|employee"),
      ("accounting", r"accounting|\btax\b|spend management|accounts payable|financial (?:close|planning|reporting)|\baudit|expense management|invoic"),
      ("findata", r"financial (?:data|information|analytics)|market data|investment research|wealth management|credit (?:data|rating)|business information"),
      ("design", r"\bdesign\b|creative|website builder|web content|digital experience|\bfonts?\b|graphics|video editing"),
      ("devtools", r"developer|devops|software testing|application development|observability|monitoring|it operations|low-code"),
      ("education", r"education|e-?learning|learning (?:management|platform)|k-12|student|training"),
      ("lifesci", r"clinical|life sciences|pharma|electronic health record|\behr\b|clinician"),
      ("analytics", r"analytics|business intelligence|data (?:management|platform|integration|warehouse)"),
      ("rpa", r"automation|workflow|document management|content management|integration platform")]
TARGETED = {"legal", "security", "crm_support", "hr", "accounting", "findata", "design", "devtools", "education", "lifesci", "analytics",
            "rpa", "games", "booking"}
# Industry buckets for the long-panel tests (added 2026-12-05; text only, first match wins, software first).
INDUSTRY = [("health", r"health|pharma|medical|biotech|life science|clinical|dental|veterinar|hospital|physician|drug"),
            ("finance_insurance", r"insurance|financial|capital markets|banking|bank\b|asset based|specialty finance|lending|mortgage|consumer finance"),
            ("media_telecom", r"media|entertainment|telecom|communications|advertising|broadcast|publishing|interactive|wireless|cable"),
            ("it_hardware_services", r"it services|internet|technology hardware|electronic|semiconductor|high tech|information technology|data processing|computer"),
            ("business_services", r"professional services|commercial services|business services|consulting|staffing|human resource|services: business|outsourc|marketing services|environmental services"),
            ("consumer", r"consumer|retail|restaurant|hotel|leisure|food|beverage|household|apparel|personal|education|textile|durables|gaming|fitness|sports"),
            ("industrials", r"aerospace|defense|machinery|industrial|manufactur|building products|construction|engineering|electrical equipment|capital goods|trading compan|distributor|wholesale"),
            ("transport", r"transport|logistic|freight|marine|airline|automo|auto parts|trucking"),
            ("materials_energy", r"chemical|container|packaging|materials|energy|\boil\b|\bgas\b|utilit|power|metal|mining|paper|forest|renewable"),
            ("real_estate", r"real estate|reit|property")]
PLACEBO = r"health ?care providers|healthcare providers|health care services|healthcare services|consumer|food|restaurant|beverage|machinery|building products|construction|transportation|aerospace|chemicals|containers|packaging|auto(?:mobile|motive)? components"


def main():
    d = pd.read_csv(ROOT / "data/positions.csv.gz", usecols=["ticker", "bkey", "borrower", "textblob", "hdr1", "cost", "period"], low_memory=False)
    # The software rule was fixed on the 2025Q1-2026Q3 filings. Borrowers in those filings keep that text; borrowers seen only
    # in the earlier filings (2022Q3-2024Q4, added for the long panel) use their own text, so the main sample is unchanged.
    ext = {"HLEND", "OCIC", "ADS", "ASIF", "GCRED"}   # non-traded BDCs added for one test; their text does not change the main rule
    late = d[(d.period >= "2025-03-31") & ~d.ticker.isin(ext)]
    txt = late.groupby("bkey").textblob.apply(lambda s: " ".join(sorted(set(s))).lower()[:20000])
    early_only = d[~d.bkey.isin(txt.index)]
    if len(early_only):
        txt = pd.concat([txt, early_only.groupby("bkey").textblob.apply(lambda s: " ".join(sorted(set(s))).lower()[:20000])])
    b = pd.DataFrame({"text": txt})
    b["borrower"] = d.groupby("bkey").borrower.first()
    # industry: the BDCs' own industry headers first (modal bucket across a borrower's rows), then the borrower's full text
    def ind(t):
        for c, rx in INDUSTRY:
            if re.search(rx, t):
                return c
        return ""
    h = d.assign(ib=d.hdr1.fillna("").str.lower().map(ind))
    h = h[h.ib != ""].groupby(["bkey", "ib"]).size().reset_index(name="n").sort_values(["bkey", "n"], ascending=[True, False])
    hm = h.drop_duplicates("bkey").set_index("bkey").ib
    b["software"] = b.text.str.contains("software")
    hand = pd.read_csv(ROOT / "data/hand_codes.csv").set_index("bkey")
    b["hand_category"] = hand.category.reindex(b.index)
    unmatched = sorted(set(hand.index) - set(b.index))

    def kw(t):
        for c, rx in KW:
            if re.search(rx, t):
                return c
        return "none"
    b["kw_category"] = b.text.map(kw)
    use_hand = b.hand_category.notna() & (b.hand_category != "unknown")
    b["category"] = b.kw_category.where(~use_hand, b.hand_category)
    b.loc[~b.software, "category"] = "not_software"
    b["source"] = "keyword"
    b.loc[use_hand, "source"] = "hand"
    b.loc[~b.software, "source"] = ""
    b["targeted"] = b.software & b.category.isin(TARGETED)
    b["industry"] = hm.reindex(b.index)
    miss = b.industry.isna()
    b.loc[miss, "industry"] = b.loc[miss, "text"].map(ind).replace("", "other")
    b.loc[b.software, "industry"] = "software"
    b["broad_saas"] = b.software & (b.category == "broad_saas")
    ev = pd.read_csv(ROOT / "data/events.csv")
    q1 = set(ev[(ev.date >= "2026-01-01") & (ev.date <= "2026-03-31") & (ev.type != "model")].target_category) & TARGETED
    b["hit_2026q1"] = b.targeted & b.category.isin(q1)
    b["placebo_sector"] = ~b.software & b.text.str.contains(PLACEBO)
    b.drop(columns="text").to_csv(ROOT / "data/borrower_class.csv")
    c25 = d[(d.period == "2025-12-31") & ~d.ticker.isin(ext)].groupby("bkey").cost.sum()
    b["cost_bn"] = c25.reindex(b.index).fillna(0) / 1e9
    with open(ROOT / "output/classify_summary.txt", "w") as f:
        f.write(f"borrowers {len(b)}; software {b.software.sum()}; targeted {b.targeted.sum()}; broad_saas {b.broad_saas.sum()}; "
                f"hit_2026q1 {b.hit_2026q1.sum()}; placebo_sector {b.placebo_sector.sum()}\n")
        f.write(f"hand-list keys not found in panel: {unmatched}\n")
        f.write(f"Q1-2026 categories: {sorted(q1)}\n\n")
        f.write("cost at 2025-12-31 ($bn) by category and source:\n")
        f.write(b[b.software].groupby(["category", "source"]).agg(n=("cost_bn", "size"), cost_bn=("cost_bn", "sum")).round(2).to_string())
        f.write("\n\nindustry buckets (all borrowers; cost at 2025-12-31, $bn):\n")
        f.write(b.groupby("industry").agg(n=("cost_bn", "size"), cost_bn=("cost_bn", "sum")).round(1).to_string())
        f.write(f"\n\nall borrowers cost_bn {b.cost_bn.sum():.1f}; software {b[b.software].cost_bn.sum():.1f}; targeted {b[b.targeted].cost_bn.sum():.1f}\n")
    print(open(ROOT / "output/classify_summary.txt").read())


if __name__ == "__main__":
    main()
