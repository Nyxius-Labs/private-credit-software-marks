"""NAV per share by quarter for each BDC from SEC XBRL companyconcept (us-gaap:NetAssetValuePerShare).
Run: python3 fetch_nav.py   (writes data/raw/nav/<TICKER>.json and data/nav.csv)
"""
import csv, json, pathlib, time, urllib.request
import pandas as pd
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
ROOT = pathlib.Path(__file__).resolve().parent.parent
def _sec_user_agent():
    """SEC asks for a User-Agent with a contact. Read it from ~/.config/sec/ua (first line); never printed."""
    p = pathlib.Path.home() / ".config/sec/ua"
    try:
        line = p.read_text().splitlines()[0].strip()
        return line or "research-pilot/0.1"
    except (OSError, IndexError):
        return "research-pilot/0.1"


UA = {"User-Agent": _sec_user_agent()}
from fetch_sec import PERIODS  # noqa: E402


def main():
    (ROOT / "data/raw/nav").mkdir(parents=True, exist_ok=True)
    f = pd.read_csv(ROOT / "data/filings.csv")[["ticker", "cik"]].drop_duplicates()
    rows = []
    for t, cik in f.values:
        p = ROOT / "data/raw/nav" / f"{t}.json"
        if not p.exists():
            try:
                b = urllib.request.urlopen(urllib.request.Request(
                    f"https://data.sec.gov/api/xbrl/companyconcept/CIK{int(cik):010d}/us-gaap/NetAssetValuePerShare.json", headers=UA), timeout=60).read()
                p.write_bytes(b)
            except Exception as e:
                print(t, e); continue
            time.sleep(0.3)
        d = json.load(open(p))
        for u in d.get("units", {}).values():
            for x in u:
                if x.get("end") in PERIODS and "start" not in x and x.get("form") in ("10-Q", "10-K"):
                    rows.append(dict(ticker=t, period=x["end"], nav_ps=x["val"], filed=x["filed"], accn=x["accn"]))
    n = pd.DataFrame(rows).sort_values("filed").drop_duplicates(["ticker", "period"], keep="first")
    n.to_csv(ROOT / "data/nav.csv", index=False)
    print(n.pivot(index="ticker", columns="period", values="nav_ps"))


if __name__ == "__main__":
    main()
