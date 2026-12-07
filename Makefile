# Private credit software marks: reproduce everything.
#   make fetch          : download SEC filings (BDC 10-Q/10-K, N-PORT-P), NAVs and prices into data/raw/ (network, ~30 min first time)
#   make build          : parse the raw filings into the position panel, classify borrowers and read BDC balance sheets
#                         (offline, needs data/raw/; writes data/holdings_*.csv.gz, which are not committed)
#   make results        : all estimates, tables and figures from the committed derived data (offline, ~10 min;
#                         long_panel.py runs the bootstraps)
#   make paper-numbers  : write paper/numbers.tex and paper/tab_*.tex from output/
#   make all            : results + paper-numbers
# Python 3.11+ with pandas, numpy, scipy, statsmodels, matplotlib. Override the interpreter with PY=...
PY ?= python3

.PHONY: all fetch build results paper-numbers
all: results paper-numbers

fetch:
	$(PY) code/fetch_sec.py
	$(PY) code/fetch_nav.py
	$(PY) code/fetch_prices.py
	$(PY) code/fetch_nport.py

build:
	$(PY) code/parse_xbrl.py
	$(PY) code/parse_htm.py
	$(PY) code/build_panel.py
	$(PY) code/classify.py
	$(PY) code/fetch_nport.py --offline
	$(PY) code/bdc_chars.py

results:
	$(PY) code/analysis.py
	$(PY) code/benchmark_traded.py
	$(PY) code/k1_new_loan_spreads.py > output/spreads_k1.log
	$(PY) code/k2_quantity.py > output/spreads_k2.log
	$(PY) code/long_panel.py > output/long_panel.log
	$(PY) code/robustness.py > output/robustness.log
	$(PY) code/make_portfolio_figures.py
	$(PY) code/make_paper_figures.py
	$(PY) code/blog_figures.py
	$(PY) code/svg_preview.py figures/blog figures/blog/preview

paper-numbers:
	$(PY) code/export_numbers.py
