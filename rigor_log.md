# Rigor log

- 2026-12-07 round 0: branch rigor-audit from main 2dba33b; claims_ledger.md written (A-G, 26 citations, 13 methods); five auditors launched in parallel on clean copies.
- 2026-12-07 round 0 restart: session interrupted, scratchpad wiped, auditor work lost; relaunched all five auditors with work dirs in the repo's gitignored .audit/.
- 2026-12-07 round 1: reports in from all five (no FATAL; MAJOR: CUSIP placeholder pooling, entropy balancing fragile/INVALID as an upper bound, same-borrower claim confounded, market-wide weighting/lag sensitivity, unsupported 'fixed before' claims, citation content errors). Fixed code, reran build_panel..export, rewrote paper; committed e148ae5.
- 2026-12-07 round 2: all five re-run (fresh Skeptic A; Methods, Skeptic B, Claims, Reproducer resumed). Skeptic A found 2 MAJOR (lending quantity hidden by pooling; private-benchmark alternative); fixed with quarter-by-quarter lending test and new paragraph; joint pre-trend test added; recheck: no FATAL/MAJOR open. Reproduction of e148ae5 and the round-2 deltas byte-identical. Verdict PASS.
