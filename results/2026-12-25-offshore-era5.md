# Offshore wave history (ERA5-Ocean) as an upstream observation

Same setup as `2026-12-25-simple-contenders.md` (target 46267 bulk height, test
2026), plus ERA5-Ocean wave height, mean period and direction at two points west
of the Strait entrance (about 60 and 130 km), used only at or before the issue
time.

| Lead | linear_lag MAE | linear_lag_offshore MAE | Skill without → with |
| --- | --- | --- | --- |
| 1 h | 0.077 m | 0.077 m | 7% → 7% |
| 6 h | 0.161 m | 0.161 m | 16% → 16% |
| 12 h | 0.193 m | 0.183 m | 15% → 20% |
| 24 h | 0.216 m | 0.204 m | 17% → 22% |

## Findings

- Offshore data adds nothing in the first 6 hours (the swell is already at
  46087) and helps from 12 h on, as expected from travel time.
- Still short of the 24 h target in #43 (MAE 0.18 m).

## Caveats

- ERA5-Ocean through Open-Meteo returns only total height, mean period and
  direction at these points, no swell / wind-sea split.
- ERA5 is a reanalysis; live runs would use ECMWF analysis at the issue time,
  which is close but not identical.
- Offshore values at the valid time (true ECMWF forecasts) are the next step
  (#26) and should help more at 24-48 h.
