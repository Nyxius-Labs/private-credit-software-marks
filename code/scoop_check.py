"""Scoop check (live): Crossref with SSRN prefix 10.2139, all Crossref, arXiv, OpenAlex (SSRN), 2025 onward.
Also pulls the Crossref abstracts of the four closest papers named in the brief.
Run: python3 scoop_check.py > output/scoop_raw.md
"""
import json, re, time, urllib.parse, urllib.request

UA = {"User-Agent": "research-pilot/0.1"}


def get(u, js=True):
    for k in range(3):
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read()
            return json.loads(b) if js else b.decode("utf8", "ignore")
        except Exception as e:
            print("<!-- retry", u[:100], e, "-->"); time.sleep(4 + 6 * k)
    return {} if js else ""


KW = ["BDC software loans AI marks", "private credit AI disruption fair value", "software borrowers private credit 2026 markdown",
      "Merton model private loan valuation equity benchmark", "PIK software borrowers AI", "business development company fair value marks equity prices",
      "business development company schedule of investments loan level", "direct lending software exposure artificial intelligence",
      "private credit valuation stale marks", "AI disruption leveraged loans software"]
print("# Scoop check (run", time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), ")\n")
for label, flt in [("Crossref SSRN prefix 10.2139", "prefix:10.2139,from-pub-date:2025-01-01"), ("Crossref all", "from-pub-date:2025-01-01")]:
    print(f"\n## {label}, 2025+\n")
    for kw in KW:
        d = get("https://api.crossref.org/works?query.bibliographic=" + urllib.parse.quote(kw) + "&filter=" + flt +
                "&rows=15&select=DOI,title,created,author")
        print(f"\n### '{kw}'")
        for it in (d.get("message") or {}).get("items", []):
            au = ", ".join(a.get("family", "") for a in it.get("author", [])[:3])
            print(f"- {it.get('created', {}).get('date-time', '')[:10]} | {(it.get('title') or [''])[0]} | {au} | https://doi.org/{it['DOI']}")
        time.sleep(1)

print("\n## arXiv (q-fin and all), any date, newest first\n")
for kw in KW:
    q = urllib.parse.quote(" AND ".join(f'all:"{w}"' if " " in w else f"all:{w}" for w in kw.split()[:4]))
    x = get(f"http://export.arxiv.org/api/query?search_query={q}&sortBy=submittedDate&sortOrder=descending&max_results=10", js=False)
    print(f"\n### '{kw}' (first 4 words ANDed)")
    for e in re.findall(r"<entry>(.*?)</entry>", x, re.S):
        t = re.sub(r"\s+", " ", re.search(r"<title>(.*?)</title>", e, re.S).group(1))
        p = re.search(r"<published>(.*?)</published>", e).group(1)[:10]
        i = re.search(r"<id>(.*?)</id>", e).group(1)
        print(f"- {p} | {t} | {i}")
    time.sleep(3)

print("\n## OpenAlex, SSRN source, 2025+\n")
for kw in KW[:6]:
    d = get(f"https://api.openalex.org/works?search={urllib.parse.quote(kw)}&filter=from_publication_date:2025-01-01,locations.source.id:S4210172589"
            "&per-page=10&select=id,doi,title,publication_date")
    print(f"\n### '{kw}' (count {(d.get('meta') or {}).get('count')})")
    for w in d.get("results", []):
        print(f"- {w['publication_date']} | {w['title']} | {w.get('doi') or w['id']}")
    time.sleep(1)

print("\n## Abstracts of the closest papers (Crossref)\n")
for doi in ["10.2139/ssrn.7744839", "10.2139/ssrn.7057498", "10.2139/ssrn.7292384", "10.2139/ssrn.7328158"]:
    d = (get("https://api.crossref.org/works/" + doi).get("message") or {})
    au = ", ".join(a.get("given", "") + " " + a.get("family", "") for a in d.get("author", []))
    ab = re.sub(r"<[^>]+>", " ", d.get("abstract", "(no abstract in Crossref)"))
    print(f"### {doi}\n- title: {(d.get('title') or [''])[0]}\n- authors: {au}\n- created: {d.get('created', {}).get('date-time', '')}\n- abstract: {re.sub(r'\s+', ' ', ab)}\n")
