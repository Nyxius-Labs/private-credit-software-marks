"""Daily prices from Yahoo Finance's public chart endpoint (no key) for listed software peers
(data/exposure_map.csv, from an earlier project on AI launches and SaaS stocks), ETFs (IGV, SPY, BIZD, HYG, BKLN) and listed BDCs.
Run from the repo root: python3 code/fetch_prices.py   (writes data/raw/daily/<TICKER>.json)
"""
import csv, pathlib, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/daily"
UA = {"User-Agent": "Mozilla/5.0 (research-pilot/0.1)"}
ETF = ["IGV", "SPY", "BIZD", "HYG", "BKLN", "XLV", "XLI", "XLY"]
BDC = ["ARCC", "OBDC", "FSK", "BXSL", "GBDC", "PSEC", "MAIN", "HTGC", "OCSL", "TSLX", "GSBD", "MFIC", "NMFC", "CGBD", "TCPC",
       "MSDL", "OTF", "BBDC", "SLRC", "CSWC", "KBDC", "PFLT", "FDUS", "CCAP", "BCSF", "NCDL"]
P1, P2 = 1704067200, int(time.time())  # 2024-01-01 to now


def get(url, path):
    if path.exists() and path.stat().st_size > 500:
        return
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                path.write_bytes(r.read()); time.sleep(0.4); return
        except Exception as e:
            print("retry", url, e); time.sleep(2 + 3 * k)
    print("FAILED", url)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    tick = sorted(set(r["ticker"] for r in csv.DictReader(open(ROOT / "data/exposure_map.csv"))) | set(ETF) | set(BDC))
    for t in tick:
        get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1={P1}&period2={P2}&interval=1d&events=div%2Csplit", RAW / f"{t}.json")
    (RAW / "DOWNLOADED_AT.txt").write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


if __name__ == "__main__":
    main()
