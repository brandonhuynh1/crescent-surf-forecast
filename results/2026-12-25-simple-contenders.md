# Simple contenders, first bracket run

Target: 46267 bulk wave height (NDBC stdmet). Train: hours before 2026-01-01.
Test: 2026 (about 4,800 hours with every input present). Inputs: 46087 and 46267 only.

| Lead | Best model | RMSE | MAE | Skill vs persistence |
| --- | --- | --- | --- | --- |
| 1 h | linear_lag | 0.108 m | 0.077 m | 7% |
| 3 h | linear_lag | 0.185 m | 0.137 m | 12% |
| 6 h | linear_lag | 0.213 m | 0.161 m | 16% |
| 12 h | linear_lag | 0.252 m | 0.193 m | 15% |
| 24 h | linear_lag | 0.282 m | 0.216 m | 17% |

Full table: `leaderboard.csv`.

## Findings

- **linear_lag beats persistence at every lead**, by more as the lead grows. It
  misses the 24 h target in #43 (MAE 0.216 m vs 0.18 m); no offshore forecast is
  in it yet (#44).
- **transfer_table alone loses to persistence.** It ignores 46267's current state,
  and bulk height at 46267 mixes swell with local wind sea, which makes the ratio
  noisy.
- **The survival ratio supports the 270° rule** (`survival_ratio_lead3h.csv`):
  about 0.18-0.24 for 210-240° swell, rising to 0.29-0.32 at 255° and
  0.38-0.44 at 270-285° (10-14 s). The edge looks gradual from about 255°, not a
  hard line at 270°.
- **Short-period ratios are inflated** (0.4-0.5 under 8 s). That is wind sea made
  inside the Strait, not swell surviving it: the case for the swell-band target in
  #17 and the 46088 reference in #48.

## Caveats

Bulk stdmet only (no spectra yet). 46087 has gaps (2021-22, 2023-24 wave height),
which shrink the training set. The test year is missing Feb-Apr at 46267.
