# X thread: private credit marks without market prices

Attach `figures/portfolio/fig0_headline_marks_without_prices.png` (1200×675) to post 1 and `figures/portfolio/fig5_quoted_vs_unquoted.png` to post 4. Every post is under 280 characters, counting each link as 23.

**1/6**

Private credit funds value their own loans. How closely do those values follow the market?

I parsed 175,299 loan positions from 27 BDCs' SEC filings, 2022-2026, and matched them to loan prices that bank-loan funds report.

[image: fig0_headline_marks_without_prices.png]

**2/6**

Where a loan has a market price, BDCs use it. Their marks move one for one with the funds' prices (slope 1.00 over 16 quarters).

Even a second loan to the same borrower that doesn't trade moves with the quoted one.

**3/6**

Where there's no price, which is 9 in 10 dollars, marks barely follow the loan market.

Loan prices rose 3.2 cents in 2023-24, fell 1.7 in the 2025 tariff quarter, fell 2.9 in Q1 2026. Unquoted marks: slope 0.04. No catch-up later either.

**4/6**

The AI selloff in software is a sector test. In the same BDCs, quoted software loans were marked down 5.3 cents more than other loans in Q1 2026; unquoted ones 1.0.

Ratio 0.18 (95% CI 0.07-0.34). Still ~0.17 in September.

[image: fig5_quoted_vs_unquoted.png]

**5/6**

Quoted and unquoted loans differ. Reweighted to match on size, spread, PIK and starting mark, the ratio is 0.41 (0.19-0.75). Still far from 1.

Listed vs non-traded, leverage, software share: none explain who lagged.

**6/6**

So a BDC's NAV is market prices on a tenth of the book and a slow estimate on the rest.

Write-up: https://nyxius.io/blog/private-credit-software/
Paper, code and data: https://github.com/Nyxius-Labs/private-credit-software-marks
