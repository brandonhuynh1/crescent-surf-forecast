# Learned contenders: gradient boosting and random forest

Same setup as before (target 46267 bulk height, test 2026, about 4,800 hours).
Gradient boosting picks its settings on 2025 only, then refits on all training
years. Full table: `leaderboard.csv`.

| Lead | Champion | MAE | Skill vs persistence | Before this PR (best) |
| --- | --- | --- | --- | --- |
| 1 h | gradient_boost | 0.075 m | 9% | 0.077 m, 7% |
| 3 h | gradient_boost_offshore | 0.128 m | 19% | 0.137 m, 12% |
| 6 h | gradient_boost_offshore | 0.146 m | 24% | 0.161 m, 16% |
| 12 h | gradient_boost_offshore | 0.172 m | 24% | 0.183 m, 20% |
| 24 h | gradient_boost_offshore | 0.197 m | 24% | 0.204 m, 22% |

## Findings

- Gradient boosting with offshore inputs is the champion from 3 h to 24 h;
  plain gradient boosting wins at 1 h by a hair.
- Random forest lands between linear_lag and gradient boosting at every lead.
- 24 h MAE is 0.197 m: closer to, but still above, the 0.18 m target in #43.
- Biases stay small (under 0.03 m), growing slightly positive at long leads.

## What should close the remaining gap

1. True ECMWF forecasts at the valid time (#26), not just offshore values at
   the issue time.
2. A swell-band target (#17): bulk height mixes in Strait wind chop that no
   upstream input can predict.
3. Sentinel buoys 46041 and 46088 (#9, #48).

## Caveats

Single test year; differences of 1-2% skill are within noise until the regime
and significance checks (#21, #22) are in.
