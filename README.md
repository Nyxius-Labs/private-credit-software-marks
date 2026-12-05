# How private credit marked its software loans

A loan-level panel of 27 business development companies (BDCs), built by parsing the XBRL and HTML schedules of investments in their SEC filings, 2025 Q1 to 2026 Q3, matched to the loan prices that bank-loan mutual funds, ETFs and closed-end funds report on SEC Form N-PORT. It asks how private lenders valued their software loans after the early-2026 AI product launches hit software stocks, and benchmarks those marks against market prices of loans.

- Paper: [`paper/main.tex`](paper/main.tex) (LaTeX; compile on Overleaf or with `pdflatex main && bibtex main && pdflatex main && pdflatex main`)
- Article: [`writeup.md`](writeup.md); thread: [`x_thread.md`](x_thread.md)

## Headline result

In 2026 Q1, first-lien software loans were marked down **2.0 cents per dollar of face value**, against **0.5 cents** for other loans, while the IGV software ETF fell 24%.

- **Where a loan had a market price, BDCs used it.** For the 66 software borrowers whose loans bank-loan funds also price, fund prices fell 9.41 cents in Q1 and BDC marks on the same borrowers 10.08; the slope of one on the other is 0.93 (SE 0.04).
- **Where it had none (92% of software lending), marks moved about a fifth as much.** Within the same BDCs, net of non-software loans, the Q1 software markdown was 5.27 cents on quoted loans and 0.98 on unquoted loans: a ratio of 0.18 (bootstrap 95% interval 0.08 to 0.38). It stayed near that level in Q2 (0.15) and Q3 (0.17).
- **Nothing else changed.** Spreads on new software loans and software's share of new borrowers did not move; listed BDC shares fell 8.6% while NAVs were flat.

![Quoted vs unquoted software loans](figures/portfolio/fig5_quoted_vs_unquoted.png)

| Result (2026 Q1 unless noted) | Estimate | Source file |
|---|---|---|
| Software vs non-software mark change, same BDC | −1.30 ¢ (SE 0.29) | `output/k2_did.csv` |
| Same borrower: fund price vs BDC mark, software | −9.41 ¢ vs −10.08 ¢; slope 0.93 (SE 0.04) | `output/traded_changes.csv`, `output/traded_passthrough.csv` |
| Software markdown, quoted vs unquoted loans, same BDC | −5.27 ¢ (SE 0.99) vs −0.98 ¢ (SE 0.30) | `output/traded_quoted_did.csv` |
| BDC software lending with a fund price (end-2025) | 66 of 562 borrowers; 7.9% of value | `output/traded_match.csv` |
| Actual / Merton markdown, median across 12 targeted categories (300 bp calibration; depends on calibration) | 0.16 | `output/k3_merton_vs_actual.csv` |
| Average listed BDC: share price vs NAV total return | −8.6% vs 0.0% | `output/k3_bdc_regressions.csv` |
| New-loan spreads, software vs other (25,771 new tranches) | −4.0 bp (SE 4.4) | `output/spreads_k1_did.csv` |
| Software share of new borrowers (9 BDCs) | −2.1 pp (SE 3.6) | `output/spreads_k2.log` |

## How to reproduce

Requires Python 3.11+ with pandas, numpy, scipy, statsmodels and matplotlib (`pip install pandas numpy scipy statsmodels matplotlib`).

```bash
make results         # all estimates, tables and figures from the derived data in data/ (offline, about 2 minutes)
make paper-numbers   # paper/numbers.tex and paper/tab_*.tex from output/
make fetch           # re-download everything into data/raw/ (network; about 30 minutes the first time)
make build           # re-parse data/raw/ into data/positions.csv.gz, data/borrower_class.csv, data/nport_loans.csv.gz
```

`make results` needs only files that are in the repository; it was checked on 2026-12-05 by running it in a copy without `data/raw/`, which reproduced every file in `output/` and `paper/` byte for byte. `make fetch` and `make build` rebuild the derived data from the SEC; the raw downloads (about 330 MB) are not in the repository.

**SEC User-Agent.** `www.sec.gov` refuses automated requests without a contact in the User-Agent. The fetch scripts read it from the first line of `~/.config/sec/ua` (a project name followed by a contact email address) and fall back to `research-pilot/0.1` if the file is missing; the value is never printed. Requests are capped at 4 per second.

## Method in brief

- **Marks.** A unit is one BDC × borrower × lien class with US-dollar par; the mark is 100 × fair value / par. Borrowers are matched across BDCs and quarters by a normalized name key (`code/build_panel.py`).
- **Software.** "Software" appears in the borrower's industry label, description or name in any filing (`data/CLASSIFY_RULE.md`, fixed before any mark was computed). The 112 largest software borrowers are hand-coded to AI-launch categories (`data/hand_codes.csv`); this "AI-targeted" split is a secondary result and does not separate from other software.
- **Market prices** (`code/fetch_nport.py`, `code/benchmark_traded.py`). N-PORT-P filings of 41 bank-loan funds; the 14 whose fiscal quarters end on calendar quarter-ends give prices on the same dates as the BDC marks. A fund price is value / principal for a US-dollar loan; changes use the same fund's same loan (CUSIP) at both dates. Borrowers are matched to the BDC panel on the same name key.
- **Comparisons.** Changes in marks are regressed on group dummies with BDC fixed effects (one window at a time, so BDC × window), standard errors clustered by borrower.
- **Merton benchmark** (secondary). `D = V − E`, `E = V·N(d1) − F·e^(−rT)·N(d2)`, `F = L·e^(rT)`; markdown `98 × [D(1 + R_A)/D(1) − 1]` with `R_A` = 0.9 × the peer basket's equity return; T = 5, r = 4%, L = 0.45, σ = 0.41. The answer depends on L and σ (`output/merton_sensitivity.csv`).

## Data sources

| Data | Source | Count |
|---|---|---|
| BDC schedules of investments (10-Q, 10-K) | SEC EDGAR: XBRL instances and inline HTML | 189 filings, 188 parsed; 86,463 position rows |
| Loan fund holdings | SEC EDGAR: Form N-PORT-P (`primary_doc.xml`) | 41 funds, 298 filings; 14 funds used |
| NAV per share | SEC XBRL companyconcept (`NetAssetValuePerShare`) | 27 BDCs |
| Listed peer and BDC prices | Yahoo chart endpoint (unofficial) | 63 peers plus IGV, SPY, BIZD, BDC stocks |
| AI launch categories, peer map | `data/events.csv`, `data/exposure_map.csv` | 12 targeted categories |

Only quarter-end prices, dividends and 2025 volatilities derived from the Yahoo data are included (`data/prices_derived.csv`); the daily series are not redistributed.

## Folder map

```
├── Makefile                 make fetch / build / results / paper-numbers
├── code/
│   ├── fetch_sec.py, fetch_nav.py, fetch_prices.py, fetch_nport.py   downloads (network) and N-PORT parsing
│   ├── parse_xbrl.py, parse_htm.py, build_panel.py, classify.py      BDC panel and software classification
│   ├── analysis.py                 marks, within-BDC comparisons, Merton benchmark, BDC price vs NAV
│   ├── benchmark_traded.py         fund-price benchmark: match rates, same-borrower and quoted-vs-unquoted tests
│   ├── k1_new_loan_spreads.py, k2_quantity.py   new-loan spreads and lending mix
│   ├── make_paper_figures.py, make_portfolio_figures.py, export_numbers.py
│   └── scoop_check.py, scoop_check2.py          literature search used to position the paper
├── data/                    derived inputs (positions, classification, fund loans, prices); data/raw/ is not tracked
├── output/                  results.md, traded_results.md and every CSV/log the paper quotes
├── figures/                 working charts; figures/portfolio/ holds the charts used in writeup.md
├── paper/                   main.tex, refs.bib, numbers.tex and tab_*.tex (generated), figs/ (PDF and PNG)
├── writeup.md, x_thread.md
└── LICENSE (MIT, code), LICENSE-text.md (CC BY 4.0, text and figures)
```

## Limits

- One shock and seven quarters; three pre-shock quarters.
- Only 7.9% of BDC software lending has a market price. The "about a fifth" compares quoted and unquoted loans in the same BDCs, not the same loan; they moved together during 2025.
- Matching is by name; BDCs do not report CUSIPs or LEIs for most loans. Matched marks and prices agree to within a cent for 87% of software units, so false matches are rare.
- AI-targeted and other software move alike (medians −1.09 and −1.06 cents); the targeted average leans on a few names.
- The Merton comparison depends on calibration: from −1.2 to −11.5 cents across the 12 calibrations in `output/merton_sensitivity.csv`.
- Non-USD loans excluded; non-accrual status is rarely tagged; about 3% of rows lack a lien class.

## License

Code: MIT (`LICENSE`). Text, figures and derived tables: CC BY 4.0 (`LICENSE-text.md`). SEC filings are public; third-party data keep their own terms.
