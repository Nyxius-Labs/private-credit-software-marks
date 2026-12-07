# X thread: private credit marks without market prices

Attach `figures/portfolio/fig0_headline_marks_without_prices.png` (1200×675) to post 1 and `figures/portfolio/fig5_quoted_vs_unquoted.png` to post 4. Every post is under 280 characters, counting each link as 23.

**1/6**

Private credit funds value their own loans. How closely do those values follow the market?

I parsed 175,323 loan positions from 27 BDCs' SEC filings, 2022-2026, and matched them to loan prices that bank-loan funds report.

[image: fig0_headline_marks_without_prices.png]

**2/6**

Where a loan has a market price, BDCs mark close to it. Their marks move almost one for one with the funds' prices (slope 1.02 over 16 quarters).

**3/6**

Where there's no price in the fund data (9 in 10 dollars), marks follow the loan market weakly.

Over 16 quarters the slope of unquoted marks on loan prices is 0.04 (0.10 if unquoted loans are equal-weighted). With two quarters of lag, about 0.2.

**4/6**

The AI selloff in software is a sector test. In the same BDCs, quoted software loans were marked down 5.3 cents more than other loans in Q1 2026; unquoted ones 1.0.

Ratio 0.18 (95% CI 0.07-0.34). 0.26 weighting by loan size. Still ~0.16 in September.

[image: fig5_quoted_vs_unquoted.png]

**5/6**

Quoted and unquoted loans differ. Adjusting for size, spread, PIK and starting mark puts the ratio between about 0.2 and 0.4. Not close to 1.

Caveat: syndicated prices may not be the right benchmark for a private loan.

**6/6**

So a BDC's NAV is close to market prices on a tenth of the book and a slower estimate on the rest.

Write-up: https://nyxius.io/blog/private-credit-software/
Paper, code and data: https://github.com/Nyxius-Labs/private-credit-software-marks
