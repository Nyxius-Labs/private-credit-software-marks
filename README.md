# Private credit marks without market prices

A loan-level panel of 27 business development companies (BDCs), built by parsing the XBRL and HTML schedules of investments in their SEC filings from 2022 Q3 to 2026 Q3, matched to the loan prices that bank-loan mutual funds, ETFs and closed-end funds report on SEC Form N-PORT. It asks how closely BDC loan marks follow the market, for loans with and without a market price, and uses the early-2026 software selloff after AI product launches as a sector test.

- Paper: [`paper/main.tex`](paper/main.tex) and [`paper/main.pdf`](paper/main.pdf) (40 pages; compile with `tectonic main.tex`, or `pdflatex main && bibtex main && pdflatex main && pdflatex main`). The figures read `paper/data/`, which `python3 paper/scripts/prep_data.py` rebuilds from `output/`.
- Article: [`writeup.md`](writeup.md); blog post: https://nyxius.io/blog/private-credit-software/

## Headline result

(Revised on 2026-12-07 and 2026-12-08; the added analyses are listed below.)

- **Where a loan has a market price, BDCs mark close to it.** Quoted BDC marks move almost one for one with the funds' prices of the same loans: slope 1.02 over 16 quarters (non-software), 0.93 (SE 0.04) for software loans in the 2026 shock quarter, 0.83 (SE 0.06) pooled over 2025.
- **Where it has none in the fund data (more than 9 in 10 dollars), marks follow the loan market weakly.** Over 16 quarters the par-weighted slope of unquoted marks on fund price changes is 0.04 (ratio to the quoted slope 0.04, 95% interval −0.15 to 0.11); 0.10 with equal weights; 0.22 summed over the current and two previous quarters.
- **A sector shock moved unquoted marks by about a fifth.** In 2026 Q1, net of other loans in the same BDCs, software loans were marked down 5.32 cents if quoted and 0.98 if unquoted: a ratio of 0.18 (borrower bootstrap 0.07 to 0.34; Fieller with BDC clusters 0.09 to 0.30). It was 0.15 in Q2 and 0.16 in Q3. The ratio is 0.26 with par weights, 0.16 for loans marked at 98 or more, and imprecise for loans already below 97. Reweighting on observables gives 0.17 to 0.40 depending on how extreme weights are handled; it is not a bound.
- **Whether that is a lack of a price or the kind of loan is not settled.** Matching each quoted software loan to similar unquoted ones gives about 0.4 to 0.7 with a few defaulted loans winsorized and 0.63 to 0.98 without (0.79 to 0.93 and a 400 bp ratio of 0.73 without one lender); inside strata of BDC, spread and starting mark the quoted-minus-unquoted gap is 1.36 cents against 4.34 raw (p = 0.38), and that test detects only gaps of about 4.1 cents or more. The ratio is of the same order as the general slope of unquoted marks on loan prices (0.04 to 0.22), so the result need not be specific to AI news. Quoted loans leave the books faster (software 87% against 95% still held at 2026Q1), so estimates use survivors.
- **The dollar figure is conditional.** The software markdown not passed through is $47 billion of unquoted software par times 5.42 cents times one minus the ratio: $1.9 billion at the par-weighted ratio of 0.26 (interval of the gap $0.1 to $4.1 billion), $1.4 billion at 0.45, $0.8 billion at 0.70 and zero at full pass-through. It holds only relative to syndicated prices; new private software loans did not widen in spread.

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

## Added on 2026-12-07

The headline ratio is unchanged (0.18). Analyses added on 2026-12-08 (matched samples, within-stratum randomization, cross-BDC like-for-like, listed-BDC returns, attrition, net tenders) are in `output/r2_*.csv` and `output/r2_results.md`, written by `code/review2_tests.py` (`make review2`). New analyses, each in its own script and wired into the Makefile (`output/rv_results.md`, `output/early_results.md`, `output/l3_results.md`, `output/interval_results.md`, `output/dollar_gap.log`):

| Analysis | Result | Script / output |
|---|---|---|
| Randomization inference, quote status permuted within BDC × sector (10,000 draws) | gap 4.34 ¢, p = 0.0001 (the minimum for 10,000 draws); without BCRED p = 0.007. Permuting whole borrowers within sector: p = 0.0001; without BCRED p = 0.034 | `code/review_tests.py`, `output/rv_randomization.csv` |
| Ratio by sample and weights | BCRED only 0.13; ten BDCs with quoted software 0.22; without BCRED 0.20; par 0.26 (Kish ESS of quoted software 19 of 73); BDC bootstrap 0.08–0.55 (same run as the headline); par 0.05–0.90; without BCRED 0.06–0.96. Unit weights kept as headline | `output/rv_ratio_subsets.csv` |
| Markdown by spread quintile and PIK | spread ≤ 450 bp (63 of 73 quoted software): ratio 0.21; unquoted software markdown flat across own-spread quintiles (slope −0.08 ¢ per 100 bp, SE 0.18); PIK 1.33 vs no PIK 0.96 (no quoted software loan pays PIK) | `output/rv_spread_pik.csv` |
| Spread cut-off grid (350–500 bp) | 481 first-lien units sit at exactly 450 bp; ratio 0.21 at ≤450, 0.33 (0.10–0.58) at ≤449, 0.45 (0.16–0.84) at ≤400; without HTGC 0.73 (0.22–1.33) at ≤400. Among the lowest-spread loans the gap cannot be told from closing | `output/rv_spread_cutoffs.csv` |
| Leave one out | one BDC at a time: 0.17–0.21 (27); one quoted software borrower: 0.17–0.20 (55) | `code/leave_one_out.py`, `output/rv_leave_one_out.csv` |
| Rises vs falls, 16 quarters | unquoted slope 0.00 in rises, 0.06 in falls (8 quarters each, imprecise); quoted 1.12 / 0.97 | `output/rv_updown.csv` |
| Private new-issue spread × duration (D = 3) | new tranche = borrower not held by the BDC in its previous filing. BDC-quarters after a first filing or a parse break dropped. Unquoted marks on the prediction 0.20 (−0.06 to 0.30), 15 quarters; industry panel 0.01 (−0.03 to 0.06); software new-issue spreads moved −32.9 bp relative to others in 2026Q1 (implied markup +0.99 ¢) | `output/rv_mechanism.csv` |
| Merton loan by loan (spread-calibrated leverage) | quoted software: model 6.9 ¢ vs actual 8.0 (slope 1.06, correlation 0.29); unquoted: model 9.9 vs actual 1.8 (slope −0.18); half-spread calibration 6.4 | `output/rv_merton_summary.csv` |
| Panel back to 2019Q4 (HTML, 8 BDCs) | 2020Q1: fund −16.7, quoted marks −9.7, unquoted −5.2 ¢; 2019–2026 unquoted/quoted slope ratio 0.40 (0.13–0.50), 0.21 without 2020Q1; 2022Q2: fund −6.1, quoted −6.1, unquoted −0.5 ¢ (7 BDCs with filings in 2020Q1 and 2022Q2) | `code/early_panel.py`, `output/early_marketwide.csv` |
| Level 3 roll-forward (no name matching; 628 BDC-quarters, 31 BDCs) | market-wide slope 0.21 (panel, same aggregation: 0.25); 2026Q1 across BDCs: ratio 0.67 (0.46–0.87), 0.62 (0.37–0.87) controlling for each BDC's unquoted non-software change; the same cross-BDC design on the loan panel gives 0.43. Both are above the within-BDC 0.18 partly because software-heavy BDCs also marked non-software loans down more; the gap between 0.67/0.62 and 0.43 is unexplained | `code/level3_rollforward.py`, `code/level3_tests.py` |
| Reported Level 2 share vs quoted share | main sample (23 of 27 parsed): correlation 0.68, pooled Level 2 3.5% vs quoted 6.8%; with 4 non-traded BDCs added: 0.93, 7.1% vs 10.0%; BCRED 6.7% vs 12.3% | `output/level2_vs_quoted.csv` |
| N-PORT level tags of 30 interval / tender-offer fund series | quoted borrowers they hold: 93% Level 2; unquoted: 94% Level 3; ratio with the Level 2 tag 0.23 | `code/interval_levels.py`, `output/interval_did.csv` |
| Dollar NAV gap (vs syndicated prices) | par-weighted gap 3.99 ¢ on 2025Q4 par still held: $1.9bn at 2026Q1 (0.1–4.1), 1.5% of NAV; $3.3bn at Q2. The general move is not added: measured in levels it depends on the base date | `code/dollar_gap.py`, `output/dollar_gap.csv` |
| Transfer to redeeming investors (Schedule TO, 6 non-traded BDCs, 18 tenders) | $355m (range 62–701, summing per-tender bounds) on $16.6bn repurchased, gross of subscriptions and reinvested distributions; 0.04–0.22% of NAV per tender | `code/fetch_tenders.py`, `output/dollar_transfer.csv` |

The X thread draft was moved out of this repository.

## How to reproduce

Requires Python 3.11+ with pandas, numpy, scipy, statsmodels and matplotlib (`pip install pandas numpy scipy statsmodels matplotlib`).

```bash
make results         # all estimates, tables and figures from the derived data in data/ (offline, about 40 minutes)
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
├── data/                    derived inputs (positions, classification, fund loans, BDC traits, prices); data/raw/ not tracked
├── output/                  results.md, traded_results.md, long_results.md and every CSV/log the paper quotes
├── figures/                 working charts; portfolio/ for writeup.md, blog/ for the blog SVGs
├── paper/                   main.tex, refs.bib, numbers.tex and tab_*.tex (generated), figs/ (PDF and PNG)
├── writeup.md
└── LICENSE (MIT, code), LICENSE-text.md (CC BY 4.0, text and figures)
```

## Limits

- Quoted and unquoted loans are different borrowers in different markets. Reweighting gives 0.17 to 0.40; the same-borrower evidence (23 pairs) is not conclusive. Among loans with spreads below 450 bp the ratio is higher (0.33 at ≤449, 0.45 at ≤400) and imprecise.
- XBRL tagging starts in 2022 Q3, after most of the 2022 fall in loan prices. The HTML panel of eight BDCs (seven in 2020–22) now covers it: in 2022 Q2 fund prices and quoted marks fell 6.1 cents and unquoted marks 0.5; for the other 19 BDCs the fall is not observed.
- The industry-level pass-through test (`output/long_passthrough*.csv`, appendix) has no power: before 2026 even quoted loans do not load on their industry index (0.00, SE 0.09).
- The non-traded difference comes from one fund (ASIF); no BDC trait explains who lagged.
- Matching is by name; BDCs do not report CUSIPs. Matched marks and prices agree to within a cent for 87% of software units. Missed matches put some quoted loans in the unquoted group; counting any price in any of 41 funds as quoted gives a ratio of 0.23.
- Non-USD loans excluded; non-accrual status is rarely tagged.

## License

Code: MIT (`LICENSE`). Text, figures and derived tables: CC BY 4.0 (`LICENSE-text.md`). SEC filings are public; third-party data keep their own terms.
