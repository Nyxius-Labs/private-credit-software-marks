# Private credit marks without market prices

Private credit funds value most of their loans themselves. Business development companies (BDCs), the listed and non-traded funds that make most US direct loans, report a fair value for every loan each quarter, and investors buy, redeem and lend at the resulting net asset value. Most of these loans never trade. So how closely do the values follow the market?

I parsed every loan in 27 BDCs' SEC filings from late 2022 to September 2026, 175,323 position rows, and matched the borrowers to the loan prices that bank-loan mutual funds, ETFs and closed-end funds report to the SEC. About one BDC borrower in nine has such a price. The answer comes in two parts.

- **Where a loan has a market price, BDCs mark close to it.** Quarter after quarter, their marks on these loans move almost one for one with the funds' prices.
- **Where it has none in my fund data, the marks follow the loan market only weakly.** Over 16 quarters, par-weighted marks on loans without a price moved 0.04 cents in the same quarter for each cent that quoted loan prices moved (0.10 weighting unquoted loans equally, about 0.22 counting two quarters of lag).
- **A big sector shock moved them, by about a fifth.** When AI launches knocked a quarter off software stocks in early 2026, unquoted software loans were marked down 0.18 times as much as quoted software loans held by the same lenders (95% interval 0.07 to 0.34), and they had not caught up by September. Weighted by loan size the ratio is 0.26; for loans that started near par it is 0.16.

![Loan prices and BDC marks, 2022 to 2026](figures/portfolio/fig0_headline_marks_without_prices.png)

The chart follows non-software first-lien loans held by the same 27 BDCs. The black line is the funds' price for the loans that have one; the dashed grey line is the BDCs' own marks on those same loans; the blue line is the BDCs' marks on loans with no price. Loan prices rose about 3.3 cents from late 2022 to early 2024 as the market recovered from the 2022 rate shock, fell 1.7 cents in the first quarter of 2025, and fell 2.9 cents in early 2026. The marks on quoted loans followed every move. The marks on unquoted loans drifted slowly down the whole time, ending about 1.7 cents lower, and barely reacted to any of the three moves.

## How I built the data

BDCs file a schedule of investments with every 10-Q and 10-K: one row per loan, with the borrower, the fair value, the cost and the face value. Since late 2022 the schedules are tagged in inline XBRL, which makes them machine-readable.

- **Filings.** 26 of the largest listed BDCs plus BCRED, the largest non-traded one, from EDGAR, every quarter from 2022 Q3 to 2026 Q3: 453 filings with tagged positions. The biggest BDCs are tagged from 2022 Q3 and most of the rest from 2023 Q1.
- **The main trick.** Most BDCs do not tag the borrower's industry, and many do not tag a usable borrower name. The HTML table prints both. So I matched each tagged fact back to its row in the HTML table and read the row's own text and the section headers above it.
- **Units.** A unit is one BDC × borrower × lien class; the mark is 100 × fair value / face value, in cents.
- **Market prices.** Bank-loan funds report every loan they hold on Form N-PORT, with its principal and its value, and 98% of those values are classified Level 2, mostly dealer quotes. I downloaded 781 reports from 41 loan funds and kept the 14 whose quarters end in March, June, September and December, so their prices fall on the same dates as the BDC marks. A price change always compares the same fund's same loan (some funds report a CUSIP of all zeros, which I treat as missing). I matched borrowers by a normalized name.
- **Software.** A borrower is software if "software" appears in its industry label, description or name. The rule uses only text; the repository history starts after the first results, so its timing can't be verified from the repo.

The matches look right: at the end of 2025, matched BDC marks and fund prices are within a cent of each other for 87% of software loans.

## Loans with a price: marks follow it

In the first quarter of 2026, the funds' prices of the software loans they share with BDCs fell 9.41 cents. The BDCs' marks on the same 49 borrowers fell 10.08. The slope of one on the other is 0.93 (SE 0.04). Over the whole 2022 to 2026 panel, quarterly changes in quoted BDC marks have a slope of 1.02 on fund price changes.

Sometimes a BDC holds two loans to the same borrower: a term loan the funds also hold and another loan, such as a delayed-draw tranche or a junior loan, that they don't. In 23 such pairs, the fund-held loan fell 6.55 cents in Q1 and the other loan 8.72. But a few distressed names drive this, many of the other loans are junior loans that may have quotes of their own, and borrower news would move both loans anyway. So I don't draw a conclusion from it.

## Loans without a price: marks barely follow the market

The other nine tenths of the book have no quote in my fund data, so there is no price for the same loan. What I can check is whether their marks move when the loan market moves. Across 16 quarters, barely: the par-weighted slope of unquoted marks on quoted prices is 0.04, against 1.02 for quoted marks (ratio 0.04, 95% interval −0.15 to 0.11). With equal weights it is 0.10. Adding the two previous quarters' price moves brings the sum to 0.22, so the marks catch up a little, but not much. The fund index is an average over a few hundred loans and has some noise; correcting for it with a split-sample instrument gives 0.05. The slope measures co-movement, not levels: over the four years unquoted marks drifted down 1.7 cents, more than fund prices (0.9).

There is a defence of this. Some of what moves syndicated loan prices, such as CLO demand and fund flows, may not matter for a private loan held to maturity. The accounting standard asks for an exit price, which would include those effects, but one can argue about how much. That is why the software shock is useful: it was about the borrowers' business, not the market for their loans.

## The software test

Software was 27.9% of the BDCs' first-lien loans at the end of 2025. In Q1 2026 the IGV software ETF fell 24%. Within the same BDC, software loans were marked down 1.30 cents more than other loans (SE 0.29).

![Quoted vs unquoted software loans](figures/portfolio/fig5_quoted_vs_unquoted.png)

Now split by price. In the same BDCs, net of other loans, the Q1 software markdown was 5.32 cents on quoted loans (SE 0.99) and 0.98 on unquoted loans (SE 0.30). That is a ratio of 0.18. A bootstrap over borrowers gives a 95% interval of 0.07 to 0.34; a Fieller interval with BDC clusters gives 0.09 to 0.30. The quoted side is thin, though: 73 quoted software loans to 55 borrowers, 48 of them held by BCRED. Without BCRED the ratio is 0.20 (0.06 to 0.85). Weighting loans by size gives 0.26. For loans marked at 98 or more at the end of 2025 it is 0.16; for the few quoted loans already below 97 it is much higher and very imprecise. The ratio was 0.15 in June and 0.16 in September. In the 13 quarters before the shock, neither quoted nor unquoted software loans show a significant difference from other loans in any quarter (a joint test over all 13 gives p = 0.10 for unquoted and 0.55 for quoted loans). In Q3, quoted software loans recovered 3.1 cents with the market; unquoted ones moved 0.3. They neither followed the fall nor the rebound.

**Are these comparable loans?** Not exactly. Quoted software loans pay lower spreads (353 bp against 515), never pay PIK interest, and have fewer BDC lenders. Reweighting the unquoted loans to look like quoted ones on size, spread, starting mark, PIK, age and number of lenders gives 0.40, but that number rests on about 43 effectively weighted loans out of 925, and spreads are mismeasured for some of them. Capping extreme weights gives 0.17 to 0.21; balancing on everything but spread gives 0.21. So adjusting for observable differences puts the ratio somewhere between about 0.2 and 0.4. None of these is a bound, and none is close to one.

## Who lagged, and did it matter?

I tested four BDC traits: non-traded or listed, internally or externally managed, software share, and leverage. I can't show from the repo that they were chosen before the results, so treat this as exploratory. To give the non-traded test some power I added five more large non-traded BDCs (HLEND, OCIC, ADS, ASIF, GCRED). None of the four predicts the size of the unquoted software markdown once one fund is set aside: non-traded BDCs look 0.83 cents gentler (SE 0.33), but that is all ASIF, and without it the gap is −0.27 (SE 0.35). The tests have little power. The pattern is consistent with the lag coming from the common valuation method rather than any one manager's incentive, but it doesn't prove it.

The small markdowns were not empty. Of the 51 unquoted software loans marked down five cents or more in Q1, 37% were below 80 cents by September, against 3% of those marked down one to five cents (partly mechanical, since they started closer to 80). And software loans leaving BDC books were less often marked at par on the way out: 55% in Q2 and Q3 2026, against 82% over the previous five quarters.

## What else changed

Less than the stock market, more than the spreads suggest. Spreads on new software loans did not rise relative to other new loans (−8.1 bp, SE 5.0, across 46,513 new tranches). But lenders made fewer of them, with a delay: in the nine BDCs I can follow, software's share of borrowers new to a BDC was about unchanged in Q1 and Q2 2026 and fell 15.5 points in Q3 (SE 2.5, few clusters). So the software loans still being made are a selected group, and their spreads are a weak benchmark for loans made before the shock. The stock market moved faster: in Q1 the average listed BDC's share price returned −8.6% while its NAV returned 0.0%. That fits the loan-level picture. If NAVs follow the market mainly on the quoted tenth of the book, they will move less than share prices.

A Merton model fed with listed software peers' Q1 returns gives a similar ratio (median actual/model 0.16), but only for one calibration; across reasonable calibrations the model markdown ranges from 1.2 to 11.5 cents, so I keep it as a side check.

## Limits

- **Different borrowers, different markets.** The quoted-vs-unquoted comparison is across borrowers, and quoted loans trade in the syndicated market. If part of the fall in syndicated software loan prices came from selling specific to that market, a private loan's right benchmark fell less. I can't test that.
- **Big moves.** The XBRL tags start in 2022 Q3. Parsing the older HTML schedules of eight large BDCs back to 2019 (seven had filings in 2020 and 2022) adds the COVID crash: unquoted marks fell 5.2 cents when fund prices fell 16.7 (quoted BDC marks 9.7). But in 2022 Q2 fund prices and quoted marks fell 6.1 cents and unquoted marks only 0.5. In these two episodes the size of the move didn't decide it; my reading is that 2020 hit borrowers' current earnings and 2022 didn't, but I don't observe earnings. Over 2019 to 2026 the unquoted-to-quoted slope ratio is 0.40, and 0.21 without 2020 Q1.
- **A failed test.** I tried to measure the response of unquoted marks to industry-level price moves across 11 industries. Before 2026 the industry price indexes carry almost no signal (even quoted loans don't load on them), so the test has no power and I don't use it.
- **Name matching.** BDCs don't report CUSIPs. False matches look rare, but missed matches put some quoted loans in the unquoted group. Counting a borrower as quoted if any of 41 funds ever priced it raises the ratio to 0.23.

## Added after outside reviews (7 December 2026)

- **Inference.** Shuffling quote status among loans of the same BDC 10,000 times gives p = 0.0001, the smallest possible; without BCRED p = 0.007. Shuffling by borrower instead, so a loan held by several BDCs moves as one, gives p = 0.0001 and 0.034 without BCRED. BCRED alone gives 0.13, the ten BDCs with quoted software loans 0.22.
- **Comparability.** Among loans with spreads of at most 450 bp, where 63 of the 73 quoted software loans sit, the ratio is 0.21. But 481 first-lien loans (140 unquoted software) sit at exactly 450, and lower cut-offs give higher ratios, noisier below 400 (0.33 at 449, 0.45 at 400). At 400 bp and below without Hercules the intervals include one, so for the lowest-spread loans the gap can't be told from closing. Unquoted software markdowns run from a quarter cent to 1.6 cents with no trend in spread, and barely differ with PIK (no quoted software loan pays PIK). The full reweighting (0.40) leans on a few loans that started low, so I now treat it as a diagnostic.
- **The quote split.** Interval funds that report a fair value level per loan tag 93% of our quoted borrowers they hold as Level 2 and 94% of our unquoted ones as Level 3. BDCs' own reported Level 2 shares are below our quoted shares (BCRED 6.7% vs 12.3%).
- **Level 3 roll-forward.** BDCs' reported Level 3 gains and losses move with the loan market about as much as the parsed marks do when aggregated the same way (slopes 0.21 and 0.25). Across BDCs they imply a larger software share (0.67, or 0.62 controlling for each BDC's other unquoted marks), and the loan panel also gives a larger share across BDCs (0.43), partly because software-heavy BDCs also marked their other loans down more; the within-BDC comparison removes that. Why the roll-forward stays above the loan panel I can't explain.
- **What unquoted marks follow.** Only a little of new-issue spreads: spreads on new software loans didn't widen relative to other new loans after the shock (−8.1 bp, SE 5.0), and across four years the slope of unquoted marks on new-issue spreads times duration is 0.20, with an interval (−0.06 to 0.30) that includes zero, and not detectably across industries. A Merton model calibrated to each loan's own spread matches quoted markdowns on average (6.9 cents vs 8.0 actual), loosely loan by loan, and predicts much larger unquoted ones (9.9 vs 1.8).
- **Dollars.** Against syndicated prices, with par weights, the software gap is about $1.9bn of NAV at end-March 2026 (interval $0.1bn to $4.1bn, 1.5% of the 27 BDCs' NAV) and $3.3bn at end-June. That nets out the quarter's general move, which adds about $4.2bn across all unquoted loans. Six non-traded BDCs paid $16.6bn in tenders at 2026 NAVs; about $355m of that exceeded the syndicated-price value, before netting new subscriptions at the same NAVs.

## Where this sits

Two 2026 papers are close. Daniel, Fang and Nini compare prices that different kinds of funds report for the same loan, using mutual fund and ETF prices as a benchmark too, and find that less liquid vehicles report higher prices on distressed loans. Mählmann builds a direct-lending index from interval funds' N-PORT holdings and finds valuations move with traded loans at less than half their amplitude. What this adds is the split inside each lender's book: marks follow prices closely where a price exists and weakly where it doesn't, which suggests the damping these papers see may come mostly from the unquoted part of the book. On 3 December 2026 Mählmann posted a paper that builds a loan-level panel from the same XBRL filings and releases the code; he also posts an aggregate BDC return index on Zenodo.

## What I take from it

A BDC's NAV is two different numbers added together. On the tenth of the book with a market price, it is the market. On the rest, it is a slower estimate that responds weakly to the loan market and took in about a fifth of a large, sector-specific shock that the syndicated market priced in within a quarter. Anyone who buys, redeems or lends at NAV is trading at that mix.

Code, data and the paper: https://github.com/Nyxius-Labs/private-credit-software-marks
