# Rigor report: "Private Credit Marks Without Market Prices"

Branch `rigor-audit` (local, not pushed). Audit started 2026-12-07 from `main` at 2dba33b.
Auditors: Reproducer, Methods Validator, Skeptic A, Skeptic B, Claims and Citations Auditor. Their reports and scripts are in the
gitignored `.audit/` folder (`.audit/<role>/report.md`). Round log: `rigor_log.md`. Ledger: `claims_ledger.md`.

## Verdict

**PASS** (round 2, commit after b5dea38). Every quantitative claim in the revised paper reproduces from the raw SEC files;
every method is VALID or VALID WITH CONDITIONS with the conditions stated in the paper; no FATAL or MAJOR finding is open;
all 26 citations were checked and are now described correctly.

The original version (main at 2dba33b, and the published blog post) stated several things that were not supported (see
"What changed"): the reweighted 0.41 as an upper bound, "a price for any part of the debt is enough", "after four years
have not converged", "lenders changed little else", "fixed before any mark", "every interval excludes one by a wide
margin", and a wrong description of the Maehlmann dataset. The headline numbers themselves (slope 0.04, ratio 0.18)
survive with small changes; the framing around them is narrower.

## Headline after the audit

- **Quoted loans.** BDC marks follow fund prices almost one for one: 16-quarter slope 1.02 (non-software); software 2026Q1 slope 0.93 (SE 0.04); 2025 pooled 0.83 (SE 0.06).
- **Unquoted loans, market-wide.** The 16-quarter slope of unquoted marks on fund price changes is 0.04 par-weighted (ratio to the quoted slope 0.04, quarter-bootstrap 95% interval -0.15 to 0.11), 0.10 equal-weighted, 0.22 summed over the current and two lagged quarters (quoted 0.91), 0.05 with a split-sample instrument for the fund index (5th-95th percentile over splits -0.00 to 0.11).
- **Software shock.** 2026Q1 software effect 5.32 cents (SE 0.99) on quoted loans, 0.98 (SE 0.30) on unquoted; ratio 0.18 (borrower bootstrap 0.07-0.34; BDC bootstrap 0.08-0.55; wild bootstrap by BDC 0.10-0.30; Fieller 0.07-0.35 borrower clusters, 0.09-0.30 BDC clusters; null-imposed wild cluster bootstrap-t by BDC for equal effects p = 0.028). Par-weighted 0.26 (0.05-0.93); loans marked >= 98 at 2025Q4 0.16 (0.10-0.27); loans < 97: 0.64 (-0.39 to 3.56, 22 quoted units); without BCRED 0.20 (0.06-0.85); quoted = any of 41 funds at any date 0.23 (0.08-0.48). Q2 0.15, Q3 0.16.
- **Reweighting.** Entropy balancing 0.40 (0.18-0.73, 1,000 borrower draws in long_panel.py; robustness.py gives 0.19-0.76 with its own draws) rests on an effective sample of 43 of 925 unquoted software loans (one loan has 9.4% of the weight). Capped weights: 0.21 (10x), 0.17 (5x); without spread 0.21; starting mark only 0.34. Reported as a range, not a bound.

The central qualitative result survives: unquoted marks moved much less than quoted ones, in the market-wide test and in the software shock. What changed is the precision and framing around it.

## What changed and why

| # | Change | Why (auditor, severity) | Effect |
|---|---|---|---|
| 1 | `fund_loans`: all-zero CUSIP treated as missing; tranche key includes borrower key | 27% of fund loan rows carry CUSIP 000000000; all such loans of a fund-date were pooled into one pseudo-loan given to an arbitrary borrower (Methods, Skeptic B; MAJOR code defect) | Quoted borrowers 397 -> 407 (7.4% -> 7.9% of FV); ratio 0.185 -> 0.184; quoted software effect 5.27 -> 5.32; market quoted slope 1.00 -> 1.02 |
| 2 | `build_panel`: deduplicate on XBRL context, not identifier | 27 distinct positions ($1.8bn) dropped (Skeptic B, MINOR) | Rows 175,299 -> 175,323; units 5,827 -> 5,830 |
| 3 | Outputs written unrounded | CSVs rounded to 3 dp then formatted: 0.1853 printed as 0.18 via 0.185 (Claims, MINOR). With unrounded values the ratio is 0.1836 and prints 0.18 | Rounding now correct everywhere |
| 4 | Same-borrower test: unit mark filter, second-lien fund titles dropped, first-lien-only version | Zero-mark tranche and second-lien "fund" tranches in the 20 pairs; junior "other" tranches likely quoted elsewhere (Skeptic A/B, Claims; MAJOR) | 23 pairs, difference -2.17 (1.36); first-lien only 8 pairs, -1.36 (3.14). Claim "a price for any part of the debt is enough" removed |
| 5 | BDC bootstrap relabels the FE for duplicated BDCs; 4,999 draws; reweighting/large-loan/spread bootstraps 1,000 draws; failed draws counted | Duplicate BDCs shared one FE; 300 draws too few, endpoints moved 0.03-0.09 across seeds (Reproducer, Skeptic B; MINOR) | BDC interval 0.07-0.57 -> 0.08-0.55 |
| 6 | New `code/robustness.py` (in `make results`) | Missing checks: par weights, starting-mark split, Fieller, null-imposed wild bootstrap, entropy-balancing diagnostics, EIV/lag/weighting for market-wide slope (Methods, Skeptic A/B; MAJOR) | Numbers above; all reported in paper Table 8 and text |
| 7 | Reweighted ratio no longer called an "upper bound"; reported with ESS and capped-weight versions | Method INVALID as reported: ESS 43/925, mismeasured spreads drive weights; "upper bound" argument contradicted (Methods, Skeptic A; MAJOR) | 0.41 (0.19-0.75) -> range 0.17-0.40 |
| 8 | "Absorbed 0.04 of each cent", "do not catch up", "have not converged" rewritten | Equal-weighted 0.10, lags sum 0.22; unquoted marks end below, not above, the market path (Skeptic A/B; MAJOR) | Text now reports 0.04-0.10 same quarter, ~0.2 with lags, and the downward drift |
| 9 | "Every interval excludes one by a wide margin" rewritten | 48 of 73 quoted software units in BCRED; null-imposed BDC bootstrap p = 0.028 (Methods; MAJOR wording) | Text reports concentration and p-value |
| 10 | "Rule fixed before any mark", "traits fixed before looking" removed | Git history cannot support either; first commit already contains results (Methods, Claims; MAJOR) | Stated as unverifiable; heterogeneity labelled exploratory, multiplicity noted |
| 11 | "Nine in ten dollars has no market price" -> "no price in our fund data"; Level 2/3 relation stated | 14 of 41 funds; split close to Level 2/3, which BDCs report only in totals (Claims, Skeptic A) | Wording |
| 12 | Pre-trend wording; "moved together for 13 quarters" removed | Quoted pre-period coefficients up to 2.61 cents, noisy (Claims, Methods) | Wording |
| 13 | "Tariff quarter" -> "first quarter of 2025"; figure marker relabelled | The -1.7 cent window is 2024Q4-2025Q1; tariff fall was April (Q2) (Skeptic B, Claims) | Wording/figure |
| 14 | Citations: anadu2026 author spelling; maehlmann2026data described as aggregate index, not loan panel; karoui2026 market-wide, soricillo2026 by vertical; avalos2026 finding stated; daniel2026 credited for N-PORT benchmark; msci2026 redemption timing "from late 2025"; refs.bib header corrected | Claims Auditor (MAJOR/MINOR) | refs.bib, main.tex Related work |
| 15 | Setting facts: XBRL compliance dates by short-form eligibility; Level 2 wording for broker quotes; SAMBX date shift; 11 industries | Claims, Skeptic B (MINOR) | Wording |
| 16 | writeup.md, README.md, x_thread.md updated to the corrected numbers and wording | Consistency | |
| 17 | Lending-quantity test reported quarter by quarter (`k2_quantity.py`, `output/k2_quantity_by_quarter.csv`) | Pooled 2026Q1-Q3 estimate (-2.1 pp, SE 3.6) hid a Q3 drop of -15.5 pp (SE 2.5); "lenders changed little else" was wrong (Skeptic A round 2, MAJOR) | Intro, Section 8 and writeup rewritten |
| 18 | New paragraph on new-loan spreads as a private-market benchmark | Spread upper bound +1.7 bp implies almost no markdown; paper had not confronted this (Skeptic A round 2, MAJOR) | Stated, with the selection argument from item 17; ratio described as relative to syndicated prices |
| 19 | Joint pre-trend Wald test (`robust_pretrend.csv`) | Only individual tests before (Methods, MINOR) | p = 0.10 unquoted, 0.55 quoted |

## Reproduction table (round 1, original code at f8b6c8f)

The Reproducer rebuilt everything from `data/raw` (`make build`, `make results`, `make paper-numbers`): positions, borrower classes, N-PORT loans, all 352 macros, all 16 tables and every output CSV were byte-identical to the committed files. Every ledger number in A-E REPRODUCED; A10 and E1 (process claims) UNREPRODUCED by nature. Seed checks (3 extra seeds): all conclusions hold; endpoints of 300-draw intervals moved by up to 0.09 (fixed by more draws).

| Ledger | Status (original) | After fixes |
|---|---|---|
| A1-A9, A11 | REPRODUCED | A2 rows 175,323; A6 407/3,603 borrowers, 7.9% FV; others unchanged or within rounding |
| A10 | UNSUPPORTED (process claim) | removed from paper |
| B1-B4 | REPRODUCED | B4 quoted slope 1.02 |
| B5 | REPRODUCED (but confounded) | 23 pairs, -2.17 (1.36); conclusion withdrawn |
| B6 | UNSUPPORTED | removed |
| C1-C5, C7 | REPRODUCED | C1 3.26 (peak 2024Q1), C2 -1.69, C3 -2.88, C4 0.04, ratio interval -0.15 to 0.11 |
| C6 | REPRODUCED numbers, wrong reading | rewritten |
| D1-D10, D12 | REPRODUCED | D5 5.32 / 0.98, ratio 0.18; D7 BDC 0.08-0.55 |
| D11 | REPRODUCED, method INVALID as an upper bound | reported as fragile range 0.17-0.40 |
| D13 | UNSUPPORTED | removed |
| D14 | overstated | rewritten |
| E1 | UNSUPPORTED (process claim) | removed |
| E2-E13 | REPRODUCED | E2 +0.83 / -0.27; E6 46,513 tranches |
| F citations | 26 checked | 22 verified as described; 4 description or metadata errors fixed (anadu2026, maehlmann2026data, karoui2026, soricillo2026); avalos2026 and msci2026 wording fixed |

## Round 2 reproduction

- Skeptic B rebuilt `positions.csv.gz` and `borrower_class.csv` from the parser intermediates and ran a clean `make results paper-numbers` on e148ae5: all 117 output, paper and figure files byte-identical to the commit.
- The Reproducer reran `build_panel`, `classify`, `bdc_chars` and `make results paper-numbers` on e148ae5 in a fresh copy, then the round-2 changes (`k2_quantity.py`, `robustness.py`, `export_numbers.py`): `k2_quantity_by_quarter.csv`, `robust_pretrend.csv` and all `robust_*.csv` identical to the commit; `numbers.tex` identical except the later formatting fix of one macro (`mwIvLo`, -0.004 printed as 0.00).
- Placebos on the revised headline: shuffled quoted labels within BDC never reach the observed quoted effect (0 of 500); fake shock quarters give quoted effects -0.53 to +0.18; leave-one-BDC-out 0.167-0.209; leave-one-quoted-borrower-out 0.173-0.202.

## Methods table (final)

| ID | Method | Verdict (final) | Conditions, as now stated in the paper |
|---|---|---|---|
| M1 | Name-key matching | VALID WITH CONDITIONS | False matches about 0-1% (all large mark-price gaps are same-entity tranche differences); misses worth about a tenth of matched FV stay unquoted; wide quoted definition reported (0.23). Placeholder-CUSIP bug fixed |
| M2 | Quoted = fund price at window start | VALID | Built only from fund holdings at the start date; no outcome information |
| M3 | Unit = BDC x borrower x lien | VALID | Ratio 0.18-0.21 on units with stable par |
| M4 | Date alignment | VALID | 14 calendar-quarter funds; five SAMBX reports on last business day shifted (stated) |
| M5 | Same-fund same-tranche changes | VALID WITH CONDITIONS | Fixed pooling bug; repricings with new CUSIP drop out |
| M6 | Market-wide time-series slope | VALID WITH CONDITIONS | 16 observations; weighting (0.04/0.10), lags (0.22), EIV (IV 0.05), drift all reported; whether syndicated prices are the right factor is untestable (stated) |
| M7 | Within-BDC DiD ratio | VALID WITH CONDITIONS | 73 quoted software units, 55 borrowers, 10 BDCs, 48 in BCRED (stated); par-weighted 0.26 and starting-mark split reported |
| M8 | Ratio inference | VALID WITH CONDITIONS | Fieller and null-imposed wild bootstrap-t (p = 0.028) added; percentile wild interval labelled as not imposing the null; BDC bootstrap 4,999 draws with correct FE |
| M9 | Entropy balancing | VALID WITH CONDITIONS (was INVALID as an upper bound) | ESS 43/925 and max weight 9.4% reported; capped and partial versions reported; spread mismeasurement and unchecked bootstrap convergence disclosed; presented as a range, not a bound |
| M10 | Software classification | VALID WITH CONDITIONS | Precision about 0.9, recall 85-90% by FV; broader rule gives 0.205; timing of the rule not verifiable (stated) |
| M11 | BDC heterogeneity | VALID WITH CONDITIONS | Exploratory; multiplicity noted; driven by ASIF |
| M12 | Merton benchmark | VALID WITH CONDITIONS | Illustrative only; 1.2-11.5 cent range across calibrations |
| M13 | Pre-trends | VALID WITH CONDITIONS | No single coefficient significant; joint Wald test p = 0.10 (unquoted), 0.55 (quoted); quoted pre-period noisy (stated) |
| new | Lending quantity by quarter | VALID WITH CONDITIONS | Nine BDC clusters; Q3 2026 software share of new borrowers -15.5 pp (SE 2.5) |

## Open MINOR items (not blocking)

- Up/down split of the market-wide slope (Skeptic A round 2): unquoted marks did not rise in rallies and fell by a third to a half of the market after selloffs; not added to the pipeline. The text reports the downward drift instead.
- Two pre-tag lag values in the lag-sum regression are equal-weighted (disclosed; dropping them gives 0.25 vs 0.22).
- Spread mismeasurement for some loans (floors, prime-based venture loans) is disclosed, not fixed.
- Bootstrap draws do not check entropy-balancing convergence (disclosed).

## Not audited / limits of the audit

- E6/E7 (new-loan spreads, lending mix) were reproduced by the Reproducer but not attacked by the skeptics.
- SSRN abstracts were read through Crossref records (SSRN blocks automated access); claims about their content rest on those abstracts.
- The BDC-level Level 2 share comparison (pooled Level 2 share close to the quoted share; correlation 0.94 across BDCs) is from an auditor script (`.audit/skepticA/lv2.py`), not part of the pipeline; the paper states the relation only qualitatively.
- Whether syndicated loan prices are the right benchmark for private loans cannot be tested with these data; the paper states this as a limit.
- The hand-check of missed matches (about a tenth of matched FV) is from the Methods Validator's manual review, not a pipeline output.

## Review round of 2026-12-07/08 (outside reviews of the SSRN paper and BIG.AI abstract)

**Verdict: PASS after fixes.** Reduced audit: Reproducer, Methods Validator, Skeptic A and Claims-and-Citations, then
one re-check round (Claims re-checker, Methods/Skeptic re-checker). No MAJOR finding is open.

**Headline unchanged:** ratio 0.18 (borrower bootstrap 0.07-0.34, BDC bootstrap 0.08-0.55; one run, `output/long_inference.csv`).

**New results (real runs, `output/`):**
- Randomization inference: p = 0.0001 within BDC x sector (minimum for 10,000 draws), 0.007 without BCRED; by borrower 0.0001 and 0.034 without BCRED.
- Spread cut-offs: 0.21 at <=450 bp (481 first-lien units at exactly 450), 0.33 at <=449, 0.45 (0.16-0.84) at <=400; without HTGC intervals at <=400 include one. At the lowest cut-offs the gap cannot be told from closing.
- Early panel (8 BDCs, 7 in 2020-22): 2020Q1 fund -16.7, quoted -9.7, unquoted -5.2 cents; 2022Q2 -6.1/-6.1/-0.5. 2019-26 slope ratio 0.40, 0.21 without 2020Q1.
- New-issue spreads: unquoted slope on the private-spread prediction 0.20 (-0.06 to 0.30), industry 0.01 (-0.03 to 0.06), software spreads -32.9 bp relative in 2026Q1.
- Merton loan by loan: quoted model 6.9 vs actual 8.0 (correlation 0.29); unquoted 9.9 vs 1.8.
- Level 3 roll-forward: market-wide slope 0.21; 2026Q1 cross-BDC ratio 0.67 (0.46-0.87), 0.62 with control, against 0.43 for the loan panel used the same way; the difference is unexplained (not read as a bound).
- Interval-fund level tags: 93% of quoted borrowers Level 2, 94% of unquoted Level 3; tag-based ratio 0.23.
- Dollar gap (par-weighted, par still held): $1.9bn at 2026Q1 (0.1-4.1), 1.5% of NAV; $3.3bn Q2; general move $4.2bn more. Transfer to redeemers $355m (range 62-701), gross of subscriptions.

**Corrected claims:** "calm years" (2022Q2 shows a large move with little response); "do not follow new-issue spreads" (now "only weakly, if at all"); "not explained by spreads" (now "narrows, imprecisely, among low-spread loans"); dollar gap now par-weighted and nets out the general move; transfer is gross; L3 vs loan-panel difference reported as unexplained; the 2020/2022 explanation is an untested reading.

**Reproduction caveat:** `make all` does not run `build`; the build outputs used by `results` (`output/tender_summary.csv`, `output/interval_fund_list.csv`, `output/early_coverage.csv`) are committed.

**Final check (2026-12-08, fresh checker).** MAJOR: two bootstrap runs of the same estimates were cited in different places
(now one run per estimate: the headline from `long_inference.csv`; par, without-BCRED and BCRED-only rows from
`rv_ratio_subsets.csv`, 2,000 draws); the 2020/2022 earnings reading still stated as fact in places; the Level 3
"upper bound" was unsupported (now reported as an unexplained gap); "narrows but does not close" overstated (at the
lowest cut-offs without Hercules the intervals include one). MINOR: seven not eight BDCs in 2020-22; caption 1.7 -> 1.6;
leave-one-out range had no script (now `code/leave_one_out.py`: BDC 0.17-0.21, quoted borrower 0.17-0.20); new-issue
spread wording; README limits on 2022; related-work wording. All fixed.
