"""Leave-one-out checks of the headline 2026Q1 ratio (unquoted / quoted software effect, unit weights, BDC FE):
drop one BDC at a time, and drop one quoted software borrower at a time. Writes output/rv_leave_one_out.csv.
Added in the final check of 2026-12-08, which found the paper's leave-one-out range had no script behind it."""
import sys
import pathlib
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import long_panel as lp  # noqa: E402
from review_tests import q1_frame, BASE, OUT  # noqa: E402


def main():
    fl, d, tc, qkeys = lp.build()
    j = q1_frame(fl, qkeys[BASE])
    bu, bq = lp.ratio_spec(j)
    rows = [dict(drop="none", kind="headline", ratio=bu / bq)]
    for t in sorted(j.ticker.unique()):
        x = j[j.ticker != t]
        if x.sw_q.sum() == 0:
            continue
        u, q = lp.ratio_spec(x)
        rows.append(dict(drop=t, kind="BDC", ratio=u / q))
    for b in sorted(j[j.sw_q == 1].bkey.unique()):
        u, q = lp.ratio_spec(j[~((j.bkey == b) & (j.q == 1))])
        rows.append(dict(drop=b, kind="quoted software borrower", ratio=u / q))
    r = pd.DataFrame(rows)
    r.round(6).to_csv(OUT / "rv_leave_one_out.csv", index=False)
    print(f"Headline ratio {bu / bq:.3f}")
    for k in ["BDC", "quoted software borrower"]:
        s = r[r.kind == k].ratio
        print(f"Leaving out one {k} at a time ({len(s)}): ratio {s.min():.3f} to {s.max():.3f}")


if __name__ == "__main__":
    main()
