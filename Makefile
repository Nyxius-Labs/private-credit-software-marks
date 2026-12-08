# Private credit software marks: reproduce everything.
#   make fetch          : download SEC filings (BDC 10-Q/10-K, N-PORT-P), NAVs and prices into data/raw/ (network, ~30 min first time)
#   make build          : parse the raw filings into the position panel, classify borrowers and read BDC balance sheets
#                         (offline, needs data/raw/; writes data/holdings_*.csv.gz, which are not committed)
#   make results        : all estimates, tables and figures from the committed derived data (offline, ~20 min;
#                         long_panel.py runs the bootstraps)
#   make paper-numbers  : write paper/numbers.tex and paper/tab_*.tex from output/
#   make all            : results + paper-numbers
#   make review2        : only the 2026-12-08 review analyses (code/review2_tests.py) and paper/numbers_review2.tex
# Python 3.11+ with pandas, numpy, scipy, statsmodels, matplotlib. Override the interpreter with PY=...
PY ?= python3

.PHONY: all fetch build results paper-numbers review2
all: results paper-numbers

fetch:
	$(PY) code/fetch_sec.py
	$(PY) code/fetch_nav.py
	$(PY) code/fetch_prices.py
	$(PY) code/fetch_nport.py
	# added after the 2026-12-07 review
	$(PY) code/fetch_nport_early.py
	$(PY) code/fetch_old_filings.py
	$(PY) code/fetch_interval_nport.py
	$(PY) code/fetch_tenders.py
	$(PY) code/level3_rollforward.py

build:
	$(PY) code/parse_xbrl.py
	$(PY) code/parse_htm.py
	$(PY) code/build_panel.py
	$(PY) code/classify.py
	$(PY) code/fetch_nport.py --offline
	$(PY) code/bdc_chars.py
	$(PY) code/fetch_nport_early.py --offline
	$(PY) code/parse_old_htm.py --overlap
	$(PY) code/fetch_interval_nport.py --offline
	$(PY) code/fetch_tenders.py --offline
	$(PY) code/level3_rollforward.py --offline

results:
	$(PY) code/analysis.py
	$(PY) code/benchmark_traded.py
	$(PY) code/k1_new_loan_spreads.py > output/spreads_k1.log
	$(PY) code/k2_quantity.py > output/spreads_k2.log
	$(PY) code/long_panel.py > output/long_panel.log
	$(PY) code/robustness.py > output/robustness.log
	# added after the 2026-12-07 review (review_tests.py ~8 min)
	$(PY) code/review_tests.py > output/review_tests.log
	$(PY) code/leave_one_out.py > output/rv_leave_one_out.log
	$(PY) code/early_panel.py > output/early_panel.log
	$(PY) code/interval_levels.py > output/interval_levels.log
	$(PY) code/level3_tests.py > output/level3_tests.log
	$(PY) code/dollar_gap.py > output/dollar_gap.log
	# added after the 2026-12-08 reviews (~45 min: matched-sample bootstraps and stratified permutations)
	$(PY) code/review2_tests.py > output/review2_tests.log
	$(PY) code/make_portfolio_figures.py
	$(PY) code/make_paper_figures.py
	$(PY) code/blog_figures.py
	$(PY) code/svg_preview.py figures/blog figures/blog/preview

paper-numbers:
	$(PY) code/export_numbers.py
	$(PY) code/export_review_numbers.py
	$(PY) code/export_review2_numbers.py

# only the 2026-12-08 review analyses and their macros (needs the outputs of `make results`)
review2:
	$(PY) code/review2_tests.py > output/review2_tests.log
	$(PY) code/export_review2_numbers.py
