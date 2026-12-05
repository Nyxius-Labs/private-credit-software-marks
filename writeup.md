# How private credit marked its software loans

In the first quarter of 2026, a run of AI product launches aimed at legal, sales, coding and other software knocked about a quarter off listed software stocks: the IGV software ETF fell 24%. Private credit funds lend heavily to the same kind of company. Business development companies (BDCs), listed and non-traded funds that make these loans and report each one to the SEC, had 27.9% of their first-lien book in software at the end of 2025. They also value those loans themselves, once a quarter.

So what did they do? I parsed every loan in 27 BDCs' SEC filings to find out. Software loans were marked down 2.0 cents per dollar of face value in the quarter, against 0.5 cents for everything else.

![First-lien marks, software vs other loans](figures/portfolio/fig1_headline_software_marks.png)

The chart shows the average mark on first-lien loans, set to zero at the end of 2025. Through 2025, software and non-software loans moved together. In 2026 Q1 software fell to −2.0 cents and other loans to −0.5. Software kept falling in Q2, to −3.2 cents, and partly recovered in Q3. The rest of this post asks whether 2 cents is a lot or a little, using the market prices of loans that do trade, and whether lenders did anything besides change the marks.

## How I built the data

BDCs file a schedule of investments with every 10-Q and 10-K: one row per loan, with the borrower, the fair value, the cost and the face value. The schedules are tagged in XBRL, so in principle they are machine-readable.

- **Filings.** I pulled the 26 largest listed BDCs plus BCRED, the largest non-traded one, from EDGAR's submissions API: 189 filings from 2025 Q1 to 2026 Q3, 314 MB compressed. For each filing I downloaded both the XBRL instance and the inline HTML document.
- **Parsing.** From the XBRL I took every position (each fact tagged with an investment identifier) and its fair value, cost, principal, spread and paid-in-kind rate. That gives 86,463 position rows, about $210bn of fair value per quarter. 188 of 189 filings parsed.
- **The main trick.** Most BDCs do not tag the borrower's industry, and many do not tag a usable borrower name. But the HTML table does print them. So I matched each tagged fact back to its row in the HTML table and read the row's own text (the borrower name, and ARCC's business description) and the nearest header rows above it (the industry section, and for some BDCs the lien class). I then dropped subtotal rows and roll-forward tables.
- **Units.** A unit is one BDC × borrower × lien class, with the mark defined as 100 × fair value / face value, in cents. Borrowers are matched across BDCs and quarters by a normalized name. At the end of 2025 there were 5,827 units and 4,042 borrowers.
- **Software.** A borrower is software if the word "software" appears in its industry label, description or name in any filing. I fixed this rule before computing any mark. I also hand-coded the 112 largest software borrowers to the product categories that specific AI launches named, such as legal, HR or developer tools.
- **Market prices.** Bank-loan mutual funds, ETFs and closed-end funds report every loan they hold on SEC Form N-PORT, with its principal and its value, and the report for each fiscal quarter-end becomes public 60 days later. I downloaded 298 of these reports from 41 loan funds and kept the 14 funds whose quarters end in March, June, September and December, so their prices fall on the same dates as the BDC marks. 98% of their loan values are dealer quotes (Level 2). I matched their borrowers to the BDC panel by the same normalized name.

## Was it software, or something else?

The obvious worry with Figure 1 is that software loans differ from other loans in ways that have nothing to do with AI. To deal with that, I compare loans inside the same BDC and quarter, which removes anything about how a given fund marks its book. Within the same lender, software loans fell 1.30 cents more than non-software loans (standard error 0.29). The three windows before the shock show nothing: the gap was +0.39, −0.10 and −0.15 cents, none significant.

Two checks point the same way. Sectors AI should not touch, such as health care services and industrials, moved no differently from other non-software loans (+0.02 cents, SE 0.20). And second-lien software loans, which sit behind first-lien lenders, fell 11.1 cents more than first-lien software loans (SE 2.3, on only 30 units), which is the ordering a structural credit model predicts.

The finding is "software", not "AI-targeted software". Loans to firms in the categories that AI launches named fell 1.76 cents more than non-software loans (SE 0.59), and other software 1.08 (SE 0.30), but the gap between the two (0.60, SE 0.64) is not significant. At the median, targeted loans fell 1.09 cents and other software 1.06. The targeted average is pulled down by a few names: Medallia alone, marked down 19.9 cents on $1.8bn of face value, accounts for 1.33 of the 2.79-cent drop in targeted loans, and it was already sliding during 2025.

## Is 2 cents too little?

Software stocks fell 24%, but loans are senior to equity and should fall less. The right benchmark is the market price of comparable loans. Some BDC borrowers have loans that trade, and bank-loan funds report their prices. 66 of the 562 software borrowers in the BDC panel have such a price at the end of 2025, covering $4.1bn of $52.0bn, or 7.9% of BDC software lending.

**First, the same borrowers.** For these loans the BDC mark and the fund price are the same number: at the end of 2025 they are within a cent of each other for 87% of software loans. In Q1, the funds' prices of these software loans fell 9.41 cents and the BDCs' marks on the same 49 borrowers fell 10.08. A regression of the BDC change on the fund change gives a slope of 0.93 (SE 0.04). Where a market price exists, BDCs use it, and there is no lag to catch up on later.

**Second, loans without a price.** That leaves the other 92% of software lending, private loans with no quote. For these I compare the BDCs' marks on quoted and unquoted loans in the same portfolios.

![Quoted vs unquoted software loans](figures/portfolio/fig5_quoted_vs_unquoted.png)

The chart follows the same BDC-borrower loans over time. Before 2026 all three lines move together. In Q1, software loans with a market price fell 8.0 cents and software loans without one fell 1.7. Other loans with a market price fell 2.6 cents, because loan prices in general dipped in Q1. Netting out that general dip within the same BDC, the software markdown was 5.27 cents on quoted loans (SE 0.99) and 0.98 on unquoted loans (SE 0.30). That is a ratio of 0.18, with a bootstrap interval of 0.08 to 0.38. The ratio was 0.15 at the end of Q2 and 0.17 at the end of Q3, so the private marks did not catch up.

These are different borrowers, so the comparison is not exact. Quoted borrowers are larger and have syndicated debt. Three things suggest the comparison is fair. The two groups moved together through 2025, with differences of at most 0.79 cents, none significant. Comparing loans that started at the same mark gives a ratio of 0.22, and keeping only loans marked at 97 or above gives 0.18. And the private software borrowers are the smaller, more indebted recurring-revenue credits, which one would expect to suffer at least as much from AI, not less.

**A model gives a similar answer, but only for one calibration.** A Merton model treats a firm's equity as a call option on its assets, with the debt's face value as the strike:

```
F  = L × e^(rT)                      face value of debt (L = debt / assets at today's prices)
d1 = [ ln(V/F) + (r + σ²/2) T ] / (σ √T)
d2 = d1 − σ √T
E  = V × N(d1) − F × e^(−rT) × N(d2)  equity value
D  = V − E                            debt value
markdown = 98 × [ D(1 + R_A) / D(1) − 1 ]   cents per dollar of par
```

With five-year debt, r = 4%, L = 0.45 and σ = 0.41 (a 300 bp credit spread), and the listed peer baskets' Q1 returns as the shock, the model says targeted software loans should have fallen 7.65 cents. The median ratio of actual to model is 0.16, close to the 0.18 from loan prices.

![Merton markdown across calibrations](figures/portfolio/fig2_merton_sensitivity.png)

But each grey dot is a different calibration of debt load L and asset volatility σ, and the answer moves a lot. A calibration with low debt and low volatility (L = 0.3, σ = 0.25) predicts only −1.2 cents, and calibrations that imply spreads of 50 to 75 bp predict −3.3 to −3.9 cents, close to the actual marks. The model alone cannot say whether lenders were slow. The loan prices can, and they say the private marks moved about a fifth as much as the market.

## What the stock market thought

There is a second market benchmark that needs no matching: the BDCs' own share prices.

![BDC share price vs NAV total return](figures/portfolio/fig3_bdc_price_vs_nav.png)

In 2026 Q1 the average listed BDC returned −8.6% on its share price, while its NAV total return was 0.0%. The gap was smaller in other quarters, though in 2025 Q3 prices also fell 5.2% while NAVs rose 2.4%. Across 26 BDCs, a 10-point higher software share predicts a 0.8 point lower NAV return in Q1 (slope −0.083, SE 0.018), so the marks did respond to software exposure. But the gap between price and NAV did not line up clearly with software share (slope −0.143, SE 0.091). Two BDCs, FSK and TCPC, fell about 30% for their own credit reasons and dominate the price side. The loan-level result explains why NAVs moved less than prices: only the quoted tenth of the software book followed the market.

## Marks moved; nothing else did

If lenders believed AI had made software borrowers riskier, the markdown would be the least of it. They would also charge more on new software loans and make fewer of them. The same panel tests both (`output/spreads_k1.log` and `output/spreads_k2.log`).

![Marks, spreads and lending mix](figures/portfolio/fig4_marks_not_prices.png)

The left panel repeats the mark result. The middle panel compares spreads on new first-lien tranches, software against non-software, after versus before 2026 Q1, within the same BDC and quarter. Across 25,771 new tranches the difference is −4.0 basis points (SE 4.4): software borrowers did not pay more. The right panel uses the nine BDCs whose filings carry industry headers every quarter. Software's share of new borrowers changed by −2.1 percentage points (SE 3.6), which is not distinguishable from zero.

So private credit responded to AI on marks only. Lenders wrote software loans down by about 2 cents, but kept lending to software at the same price and in the same proportion.

## Limits

- **One shock, seven quarters.** The pre-period is three quarters, and software loans (high-debt, mostly 2021-vintage buyouts, often with paid-in-kind interest) may have been weakening for reasons of their own. Targeted software marks drifted down 0.83 cents over 2025.
- **The "one fifth" compares different borrowers.** Only 7.9% of software lending has a market price. The ratio compares quoted and unquoted loans in the same BDCs, not the same loan.
- **Fund coverage.** I use the 14 funds whose reports fall on calendar quarter-ends. Using all 41 funds at any month would raise the matched borrowers from 397 to 484, at the cost of a timing mismatch.
- **Timing runs the wrong way for a launch story.** Categories first hit by a launch in Q1 fell less in Q1 (−0.92 cents) than categories hit only later (−2.43).
- **Coverage.** Non-USD loans are excluded, non-accrual status is almost never tagged, and about 3% of rows have no lien class.
- **The data are not new.** Another researcher posted a loan-level panel built from the same XBRL schedules on 3 December 2026. What this adds is the software split and the market benchmarks.

## What I take from it

Lenders did mark software down when software stocks fell, and that markdown was the only thing that changed. Whether the markdown was too small depends on the loan. Where a market price existed, BDCs used it, and their software loans fell 8 cents. Where none existed, which is nine dollars in ten, the software markdown was about a fifth of the market's, and it had not caught up by September. Anyone who buys or redeems at NAV is trading at those numbers.

Code, data and the paper: https://github.com/Nyxius-Labs/private-credit-software-marks
