# Private credit marks without market prices

A loan-level panel of 27 business development companies (BDCs), built by parsing the XBRL and HTML schedules of investments in their SEC filings from 2022 Q3 to 2026 Q3, matched to the loan prices that bank-loan mutual funds, ETFs and closed-end funds report on SEC Form N-PORT. It asks how closely BDC loan marks follow the market, for loans with and without a market price, and uses the early-2026 software selloff after AI product launches as a sector test.

- Paper: [`paper/main.tex`](paper/main.tex) (LaTeX; compile on Overleaf or with `pdflatex main && bibtex main && pdflatex main && pdflatex main`)
- Article: [`writeup.md`](writeup.md); thread: [`x_thread.md`](x_thread.md); blog post: https://nyxius.io/blog/private-credit-software/

## Headline result

(Revised in the 2026-12-07 rigor audit; see `rigor_report.md` for what changed and why.)

- **Where a loan has a market price, BDCs mark close to it.** Quoted BDC marks move almost one for one with the funds' prices of the same loans: slope 1.02 over 16 quarters (non-software), 0.93 (SE 0.04) for software loans in the 2026 shock quarter, 0.83 (SE 0.06) pooled over 2025.
- **Where it has none in the fund data (more than 9 in 10 dollars), marks follow the loan market weakly.** Over 16 quarters the par-weighted slope of unquoted marks on fund price changes is 0.04 (ratio to the quoted slope 0.04, 95% interval −0.15 to 0.11); 0.10 with equal weights; 0.22 summed over the current and two previous quarters.
- **A sector shock moved unquoted marks by about a fifth.** In 2026 Q1, net of other loans in the same BDCs, software loans were marked down 5.32 cents if quoted and 0.98 if unquoted: a ratio of 0.18 (borrower bootstrap 0.07 to 0.34; Fieller with BDC clusters 0.09 to 0.30). It was 0.15 in Q2 and 0.16 in Q3. The ratio is 0.26 with par weights, 0.16 for loans marked at 98 or more, and imprecise for loans already below 97. Reweighting on observables gives 0.17 to 0.40 depending on how extreme weights are handled; it is not a bound.

![Loan prices and BDC marks, 2022 to 2026](figures/portfolio/fig0_headline_marks_without_prices.png)

| Result | Estimate | Source file |
|---|---|---|
| Quoted BDC marks on fund price, 16 quarters (non-software) | slope 1.02 | `output/long_marketwide.csv` |
| Unquoted BDC marks on fund price, 16 quarters | slope 0.04 (ratio interval −0.15 to 0.11); 0.10 with unquoted loans equal-weighted; lags 0–2 summed 0.22; split-sample IV 0.05 | `output/long_marketwide.csv`, `output/robust_marketwide.csv` |
| Same borrower, 2026 Q1 software: fund price vs BDC mark | −9.41 ¢ vs −10.08 ¢; slope 0.93 (SE 0.04) | `output/traded_passthrough.csv` |
| Software markdown, quoted vs unquoted, same BDC, 2026 Q1 | −5.32 ¢ (SE 0.99) vs −0.98 ¢ (SE 0.30); ratio 0.18 | `output/traded_quoted_did.csv`, `output/long_inference.csv` |
| Ratio: par-weighted / mark ≥ 98 / mark < 97 / without BCRED | 0.26 / 0.16 / 0.64 (imprecise) / 0.20 | `output/robust_ratio.csv` |
| Ratio, reweighted (entropy balancing; effective n 43 of 925) | 0.40; capped weights 0.17–0.21 | `output/long_reweighted.csv`, `output/robust_reweight.csv` |
| Pre-trends, 13 quarters back to 2022 Q3 | none individually significant (quoted estimates noisy) | `output/long_event.csv` |
| Non-traded / internal / software share / leverage interactions | +0.83 (ASIF only; −0.27 without), +0.55, +0.08, −0.01; exploratory | `output/long_heterogeneity.csv` |
| Unquoted software loans down ≥5 ¢ in Q1: below 80 ¢ by Q3 | 37% (vs 3% for 1–5 ¢) | `output/long_outcomes.csv` |
| Software vs non-software mark change, same BDC | −1.30 ¢ (SE 0.29) | `output/k2_did.csv` |
| New-loan spreads, software vs other (46,513 new tranches) | −8.1 bp (SE 5.0) | `output/spreads_k1_did.csv` |
| Listed BDC share price vs NAV total return, 2026 Q1 | −8.6% vs 0.0% | `output/k3_bdc_regressions.csv` |
| Actual / Merton markdown (secondary; depends on calibration) | median 0.16 | `output/k3_merton_vs_actual.csv` |

## How to reproduce

Requires Python 3.11+ with pandas, numpy, scipy, statsmodels and matplotlib (`pip install pandas numpy scipy statsmodels matplotlib`).

```bash
make results         # all estimates, tables and figures from the derived data in data/ (offline, about 30 minutes)
make paper-numbers   # paper/numbers.tex and paper/tab_*.tex from output/
make fetch           # re-download everything into data/raw/ (network; about an hour the first time)
make build           # re-parse data/raw/ into data/positions.csv.gz, borrower_class.csv, nport_loans.csv.gz, bdc_chars.csv
```

`make results` needs only files in the repository (`data/positions.csv.gz`, `data/borrower_class.csv`, `data/nport_loans.csv.gz`, `data/bdc_chars.csv`, `data/prices_derived.csv` and the small hand-made files in `data/`). The parser intermediates `data/holdings_*.csv.gz` and the raw downloads in `data/raw/` (about 800 MB) are not committed; `make fetch && make build` rebuilds them. Bootstraps use fixed seeds; `code/robustness.py` holds the checks added in the audit.

**SEC User-Agent.** `www.sec.gov` refuses automated requests without a contact in the User-Agent. The fetch scripts read it from the first line of `~/.config/sec/ua` (a project name followed by a contact email address) and fall back to `research-pilot/0.1` if the file is missing; the value is never printed. Requests are capped at 4 per second.

## Method in brief

- **Marks.** A unit is one BDC × borrower × lien class with US-dollar par; the mark is 100 × fair value / par. Borrowers are matched across BDCs and quarters by a normalized name key (`code/build_panel.py`).
- **Software.** "Software" appears in the borrower's industry label, description or name (`data/CLASSIFY_RULE.md`; text only, its timing is not verifiable from the repository history). The 112 largest software borrowers are hand-coded to AI-launch categories (`data/hand_codes.csv`); this "AI-targeted" split does not separate from other software.
- **Market prices** (`code/fetch_nport.py`, `code/benchmark_traded.py`). N-PORT-P filings of 41 bank-loan funds, 2022 to 2026; the 14 whose fiscal quarters end on calendar quarter-ends give prices on the same dates as the BDC marks. A price change always uses the same fund's same loan at both dates. A borrower is quoted if a fund prices it at the start of the window.
- **Comparisons** (`code/benchmark_traded.py`, `code/long_panel.py`). Mark changes on software × quoted dummies with BDC fixed effects, standard errors clustered by borrower; ratio = unquoted / quoted software effect. Intervals from borrower, BDC and wild (Webb) bootstraps. Market-wide test: time-series slope of par-weighted quarterly mark changes on fund price changes, non-software loans, same BDCs. Reweighting by entropy balancing on size, spread, starting mark, PIK, age and number of lenders.
- **BDC traits** (`code/bdc_chars.py`). Non-traded, internal management, software share, leverage (liabilities / net assets at 2025 Q4). Five more non-traded BDCs (HLEND, OCIC, ADS, ASIF, GCRED; 2025 Q1 to 2026 Q3) are used only for this test.
- **Merton benchmark** (secondary). `D = V − E`, `E = V·N(d1) − F·e^(−rT)·N(d2)`, `F = L·e^(rT)`; markdown `98 × [D(1 + R_A)/D(1) − 1]`; T = 5, r = 4%, L = 0.45, σ = 0.41.

## Data sources

| Data | Source | Count |
|---|---|---|
| BDC schedules of investments (10-Q, 10-K) | SEC EDGAR: XBRL instances and inline HTML | 459 filings, 453 parsed; 175,323 position rows (27 BDCs, 2022 Q3 to 2026 Q3) plus 5 non-traded BDCs for 2025–2026 |
| Loan fund holdings | SEC EDGAR: Form N-PORT-P (`primary_doc.xml`) | 41 funds, 781 filings; 14 funds used |
| NAV per share, balance sheets | SEC XBRL | 27 BDCs (+5) |
| Listed peer and BDC prices | Yahoo chart endpoint (unofficial) | 63 peers plus IGV, SPY, BIZD, BDC stocks |
| AI launch categories, peer map | `data/events.csv`, `data/exposure_map.csv` | 12 targeted categories |

Only quarter-end prices, dividends and 2025 volatilities derived from the Yahoo data are included (`data/prices_derived.csv`); the daily series are not redistributed.

## Folder map

```
├── Makefile                 make fetch / build / results / paper-numbers
├── code/
│   ├── fetch_sec.py, fetch_nav.py, fetch_prices.py, fetch_nport.py   downloads (network) and N-PORT parsing
│   ├── parse_xbrl.py, parse_htm.py, build_panel.py, classify.py      BDC panel and software classification
│   ├── bdc_chars.py                BDC balance sheets and traits
│   ├── analysis.py                 marks, within-BDC comparisons, Merton benchmark, BDC price vs NAV (2025-2026)
│   ├── benchmark_traded.py         fund-price benchmark: match rates, same-borrower and quoted-vs-unquoted tests
│   ├── long_panel.py               2022-2026 panel: market-wide test, event study, inference, reweighting,
│   │                               same-borrower tranches, BDC traits, outcomes, industry test (appendix)
│   ├── k1_new_loan_spreads.py, k2_quantity.py   new-loan spreads and lending mix
│   ├── make_paper_figures.py, make_portfolio_figures.py, export_numbers.py
│   ├── blog_figures.py, svg_preview.py         dark inline SVGs for the blog, with PNG previews
│   └── scoop_check.py, scoop_check2.py          literature search used to position the paper
├── data/                    derived inputs (positions, classification, fund loans, BDC traits, prices); data/raw/ not tracked
├── output/                  results.md, traded_results.md, long_results.md and every CSV/log the paper quotes
├── figures/                 working charts; portfolio/ for writeup.md, blog/ for the blog SVGs
├── paper/                   main.tex, refs.bib, numbers.tex and tab_*.tex (generated), figs/ (PDF and PNG)
├── writeup.md, x_thread.md
└── LICENSE (MIT, code), LICENSE-text.md (CC BY 4.0, text and figures)
```

## Limits

- Quoted and unquoted loans are different borrowers in different markets. Reweighting gives 0.17 to 0.40; the same-borrower evidence (23 pairs) is not conclusive.
- XBRL tagging starts in 2022 Q3, after most of the 2022 fall in loan prices (about 5 cents in 2022 Q2), so the fall itself is not observed.
- The industry-level pass-through test (`output/long_passthrough*.csv`, appendix) has no power: before 2026 even quoted loans do not load on their industry index (0.00, SE 0.09).
- The non-traded difference comes from one fund (ASIF); no BDC trait explains who lagged.
- Matching is by name; BDCs do not report CUSIPs. Matched marks and prices agree to within a cent for 87% of software units. Missed matches put some quoted loans in the unquoted group; counting any price in any of 41 funds as quoted gives a ratio of 0.23.
- Non-USD loans excluded; non-accrual status is rarely tagged.

## License

Code: MIT (`LICENSE`). Text, figures and derived tables: CC BY 4.0 (`LICENSE-text.md`). SEC filings are public; third-party data keep their own terms.
