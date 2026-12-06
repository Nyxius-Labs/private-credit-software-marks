# Private credit marks without market prices

Private credit funds value most of their loans themselves. Business development companies (BDCs), the listed and non-traded funds that make most US direct loans, report a fair value for every loan each quarter, and investors buy, redeem and lend at the resulting net asset value. Most of these loans never trade. So how closely do the values follow the market?

I parsed every loan in 27 BDCs' SEC filings from late 2022 to September 2026, 175,299 position rows, and matched the borrowers to the loan prices that bank-loan mutual funds and ETFs report to the SEC. About one BDC borrower in nine has such a price. The answer comes in two parts.

- **Where a loan has a market price, BDCs use it.** Quarter after quarter, their marks on these loans move one for one with the funds' prices.
- **Where it has none, the marks barely follow the loan market.** Over 16 quarters, marks on loans without a price moved 0.04 cents for each cent that quoted loan prices moved.
- **A big sector shock moved them, but by about a fifth.** When AI launches knocked a quarter off software stocks in early 2026, unquoted software loans were marked down 0.18 times as much as quoted software loans held by the same lenders, and they had not caught up by September.

![Loan prices and BDC marks, 2022 to 2026](figures/portfolio/fig0_headline_marks_without_prices.png)

The chart follows non-software first-lien loans held by the same 27 BDCs. The black line is the funds' price for the loans that have one; the dashed grey line is the BDCs' own marks on those same loans; the blue line is the BDCs' marks on loans with no price. Loan prices rose 3.2 cents from late 2022 to mid-2024 as the market recovered from the 2022 rate shock, fell 1.7 cents in the tariff quarter of early 2025, and fell 2.9 cents in early 2026. The marks on quoted loans followed every move. The marks on unquoted loans drifted slowly down the whole time and ignored all three.

## How I built the data

BDCs file a schedule of investments with every 10-Q and 10-K: one row per loan, with the borrower, the fair value, the cost and the face value. Since late 2022 the schedules are tagged in inline XBRL, which makes them machine-readable.

- **Filings.** The 26 largest listed BDCs plus BCRED, the largest non-traded one, from EDGAR, every quarter from 2022 Q3 to 2026 Q3: 453 filings with tagged positions. The biggest BDCs are tagged from 2022 Q3 and most of the rest from 2023 Q1.
- **The main trick.** Most BDCs do not tag the borrower's industry, and many do not tag a usable borrower name. The HTML table prints both. So I matched each tagged fact back to its row in the HTML table and read the row's own text and the section headers above it.
- **Units.** A unit is one BDC × borrower × lien class; the mark is 100 × fair value / face value, in cents.
- **Market prices.** Bank-loan funds report every loan they hold on Form N-PORT, with its principal and its value, and 98% of those values are dealer quotes. I downloaded 781 reports from 41 loan funds and kept the 14 whose quarters end in March, June, September and December, so their prices fall on the same dates as the BDC marks. A price change always compares the same fund's same loan. I matched borrowers by a normalized name.
- **Software.** A borrower is software if "software" appears in its industry label, description or name. I fixed this rule before computing any mark.

The match works: at the end of 2025, matched BDC marks and fund prices are within a cent of each other for 87% of software loans.

## Loans with a price: marks copy it

In the first quarter of 2026, the funds' prices of the software loans they share with BDCs fell 9.41 cents. The BDCs' marks on the same 49 borrowers fell 10.08. The slope of one on the other is 0.93 (SE 0.04). Over the whole 2022 to 2026 panel, quarterly changes in quoted BDC marks have a slope of 1.00 on fund price changes.

One more detail says it is about seeing a price, not about the loan itself. Sometimes a BDC holds two loans to the same borrower: a term loan the funds also hold and another loan, such as a delayed-draw tranche or a junior loan, that they don't. In 20 such pairs, the fund-held loan fell 5.57 cents in Q1 and the other loan 6.43. Once the lender sees a market price for the borrower, it uses it for everything it holds.

## Loans without a price: marks ignore the market

The other nine tenths of the book have no quote, so there is no price for the same loan. What I can check is whether their marks move when the loan market moves. Across 16 quarters, they don't: the slope of unquoted marks on quoted prices is 0.04 (95% interval −0.14 to 0.12), against 1.00 for quoted marks. Adding last quarter's price move barely helps (0.16, interval −0.04 to 0.32), so the marks are not just late. After four years they still have not converged to the market's path.

There is a defence of this. Some of what moves syndicated loan prices, such as CLO demand and fund flows, may not matter for a private loan held to maturity. The accounting standard asks for an exit price, which would include those effects, but one can argue about how much. That is why the software shock is useful: it was about the borrowers' business, not the market for their loans.

## The software test

Software was 27.9% of the BDCs' first-lien loans at the end of 2025. In Q1 2026 the IGV software ETF fell 24%. Within the same BDC, software loans were marked down 1.30 cents more than other loans (SE 0.29), after moving together with them for the 13 quarters before.

![Quoted vs unquoted software loans](figures/portfolio/fig5_quoted_vs_unquoted.png)

Now split by price. In the same BDCs, net of other loans, the Q1 software markdown was 5.27 cents on quoted loans (SE 0.99) and 0.98 on unquoted loans (SE 0.30). That is a ratio of 0.18. A bootstrap over borrowers gives a 95% interval of 0.07 to 0.34; a wild bootstrap by BDC gives 0.10 to 0.29. The ratio was 0.15 in June and 0.17 in September. In Q3, quoted software loans recovered 3.1 cents with the market; unquoted ones moved 0.3. They neither followed the fall nor the rebound.

**Are these comparable loans?** Not exactly. Quoted software loans pay lower spreads (353 bp against 515), almost never pay PIK interest, and have fewer BDC lenders. If I reweight the unquoted loans to look like quoted ones on size, spread, starting mark, PIK, age and number of lenders, the ratio rises to 0.41 (interval 0.19 to 0.75). Part of that rise likely comes from syndicated loans that do have dealer quotes but aren't held by my 14 funds, so 0.41 is an upper bound for truly private loans. Either way it is far from one.

## Who lagged, and did it matter?

I fixed four BDC traits before looking: non-traded or listed, internally or externally managed, software share, and leverage. To give the non-traded test some power I added five more large non-traded BDCs (HLEND, OCIC, ADS, ASIF, GCRED). None of the four predicts the size of the unquoted software markdown once one fund is set aside: non-traded BDCs look 0.82 cents gentler (SE 0.33), but that is all ASIF, and without it the gap is −0.28 (SE 0.35). The lag is common to every kind of BDC in the sample, which points to the valuation method rather than any one manager's incentive.

The small markdowns were not empty. Of the 51 unquoted software loans marked down five cents or more in Q1, 37% were below 80 cents by September, against 3% of those marked down one to five cents. And software loans leaving BDC books were less often marked at par on the way out: 55% in Q2 and Q3 2026, against 82% over the previous five quarters.

## What else changed

Not much. Spreads on new software loans did not rise relative to other new loans (−8.1 bp, SE 5.0, across 46,512 new tranches), and software's share of new borrowers did not fall (−2.1 pp, SE 3.6). The stock market moved faster: in Q1 the average listed BDC's share price returned −8.6% while its NAV returned 0.0%. That fits the loan-level picture. If NAVs follow the market only on the quoted tenth of the book, they will move less than share prices.

A Merton model fed with listed software peers' Q1 returns gives a similar ratio (median actual/model 0.16), but only for one calibration; across reasonable calibrations the model markdown ranges from 1.2 to 11.5 cents, so I keep it as a side check.

## Limits

- **Different borrowers.** The quoted-vs-unquoted comparison is across borrowers. Pre-trends over 13 quarters and reweighting limit the worry, and reweighting moves the answer from a fifth to about two fifths.
- **The 2022 selloff itself is missing.** The XBRL tags start in 2022 Q3, after loan prices had already fallen about 5 cents. I see the recovery, not the fall.
- **A failed test.** I tried to measure the response of unquoted marks to industry-level price moves across 12 industries. Before 2026 the industry price indexes carry almost no signal (even quoted loans don't load on them), so the test has no power and I don't use it.
- **Name matching.** BDCs don't report CUSIPs for most loans. False matches are rare, but missed matches put some quoted loans in the unquoted group, which if anything raises the unquoted response.

## Where this sits

Two 2026 papers are close. Daniel, Fang and Nini compare prices that different kinds of funds report for the same loan and find that less liquid vehicles report higher prices on distressed loans. Maehlmann builds a direct-lending index from interval funds' N-PORT holdings and finds valuations move with traded loans at less than half their amplitude. What this adds is the split inside each lender's book: marks follow prices fully where a price exists and hardly at all where it doesn't, so the damping these papers see comes from the unquoted part of the book. Maehlmann also posted an open loan-level BDC panel built from the same XBRL filings on 3 December 2026.

## What I take from it

A BDC's NAV is two different numbers added together. On the tenth of the book with a market price, it is the market. On the rest, it is a slow estimate that barely responds to the loan market and took in about a fifth of a large, sector-specific shock that markets priced in within a quarter. Anyone who buys, redeems or lends at NAV is trading at that mix.

Code, data and the paper: https://github.com/Nyxius-Labs/private-credit-software-marks
