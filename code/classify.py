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
PLACEBO = r"health ?care providers|healthcare providers|health care services|healthcare services|consumer|food|restaurant|beverage|machinery|building products|construction|transportation|aerospace|chemicals|containers|packaging|auto(?:mobile|motive)? components"


def main():
    d = pd.read_csv(ROOT / "data/positions.csv.gz", usecols=["bkey", "borrower", "textblob", "hdr1", "cost", "period"], low_memory=False)
    txt = d.groupby("bkey").textblob.apply(lambda s: " ".join(sorted(set(s))).lower()[:20000])
    b = pd.DataFrame({"text": txt})
    b["borrower"] = d.groupby("bkey").borrower.first()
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
    b["broad_saas"] = b.software & (b.category == "broad_saas")
    ev = pd.read_csv(ROOT / "data/events.csv")
    q1 = set(ev[(ev.date >= "2026-01-01") & (ev.date <= "2026-03-31") & (ev.type != "model")].target_category) & TARGETED
    b["hit_2026q1"] = b.targeted & b.category.isin(q1)
    b["placebo_sector"] = ~b.software & b.text.str.contains(PLACEBO)
    b.drop(columns="text").to_csv(ROOT / "data/borrower_class.csv")
    c25 = d[d.period == "2025-12-31"].groupby("bkey").cost.sum()
    b["cost_bn"] = c25.reindex(b.index).fillna(0) / 1e9
    with open(ROOT / "output/classify_summary.txt", "w") as f:
        f.write(f"borrowers {len(b)}; software {b.software.sum()}; targeted {b.targeted.sum()}; broad_saas {b.broad_saas.sum()}; "
                f"hit_2026q1 {b.hit_2026q1.sum()}; placebo_sector {b.placebo_sector.sum()}\n")
        f.write(f"hand-list keys not found in panel: {unmatched}\n")
        f.write(f"Q1-2026 categories: {sorted(q1)}\n\n")
        f.write("cost at 2025-12-31 ($bn) by category and source:\n")
        f.write(b[b.software].groupby(["category", "source"]).agg(n=("cost_bn", "size"), cost_bn=("cost_bn", "sum")).round(2).to_string())
        f.write(f"\n\nall borrowers cost_bn {b.cost_bn.sum():.1f}; software {b[b.software].cost_bn.sum():.1f}; targeted {b[b.targeted].cost_bn.sum():.1f}\n")
    print(open(ROOT / "output/classify_summary.txt").read())


if __name__ == "__main__":
    main()
