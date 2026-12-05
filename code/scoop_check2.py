"""Follow-up scoop check: abstracts of newer close hits, plus five extra Crossref queries.
Run: python3 scoop_check2.py > output/scoop_raw2.md
"""
import json, re, time, urllib.parse, urllib.request
UA = {"User-Agent": "research-pilot/0.1"}
def get(u):
    for k in range(3):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read())
        except Exception as e: time.sleep(4 + 6 * k)
    return {}
print("# Scoop check 2 (run", time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), ")\n")
for kw in ["SaaS software loans private credit artificial intelligence", "AI risk software lending private credit valuation",
           "business development company software exposure", "private credit marks AI selloff 2026", "loan valuation dispersion lenders same borrower"]:
    for flt in ["prefix:10.2139,from-pub-date:2025-06-01", "from-pub-date:2025-06-01"]:
        d = get("https://api.crossref.org/works?query.bibliographic=" + urllib.parse.quote(kw) + "&filter=" + flt + "&rows=12&select=DOI,title,created,author")
        print(f"\n### '{kw}' [{flt.split(',')[0]}]")
        for it in (d.get("message") or {}).get("items", []):
            au = ", ".join(a.get("family", "") for a in it.get("author", [])[:3])
            print(f"- {it.get('created', {}).get('date-time', '')[:10]} | {(it.get('title') or [''])[0]} | {au} | https://doi.org/{it['DOI']}")
        time.sleep(1)
print("\n## Abstracts\n")
for doi in ["10.2139/ssrn.7675518", "10.2139/ssrn.7479079", "10.2139/ssrn.7533698", "10.2139/ssrn.7349440", "10.2139/ssrn.5126860", "10.2139/ssrn.7143158"]:
    d = (get("https://api.crossref.org/works/" + doi).get("message") or {})
    au = ", ".join(a.get("given", "") + " " + a.get("family", "") for a in d.get("author", []))
    ab = re.sub(r"<[^>]+>|&lt;[^&]*&gt;", " ", d.get("abstract", "(no abstract in Crossref)"))
    print(f"### {doi}\n- title: {(d.get('title') or [''])[0]}\n- authors: {au}\n- created: {d.get('created', {}).get('date-time', '')}\n- abstract: {re.sub(r'\s+', ' ', ab)}\n")
