"""Issue-time features for learned models. Every feature uses rows at or before its own hour."""

from __future__ import annotations

import numpy as np
import pandas as pd


def _direction(f: pd.DataFrame, prefix: str, degrees: pd.Series, height: pd.Series) -> None:
    rad = np.deg2rad(degrees)
    f[f"{prefix}_dir_sin"] = np.sin(rad)
    f[f"{prefix}_dir_cos"] = np.cos(rad)
    f[f"{prefix}_x_cos"] = height * np.cos(rad)  # big swell from the west counts more


def build_features(
    obs: pd.DataFrame, outer: str, inner: str, offshore: tuple[str, ...] = ()
) -> pd.DataFrame:
    f = pd.DataFrame(index=obs.index)

    i = obs[f"{inner}_hs_m"]
    for lag in (0, 1, 2, 3):
        f[f"inner_lag{lag}"] = i.shift(lag)
    f["inner_trend3"] = i - i.shift(3)
    f["inner_trend6"] = i - i.shift(6)
    f["inner_mean24"] = i.rolling(24, min_periods=12).mean()
    f["inner_max24"] = i.rolling(24, min_periods=12).max()
    f["inner_std24"] = i.rolling(24, min_periods=12).std()

    o = obs[f"{outer}_hs_m"]
    for lag in (0, 1, 2, 3, 6):
        f[f"outer_lag{lag}"] = o.shift(lag)
    f["outer_trend3"] = o - o.shift(3)
    f["outer_trend6"] = o - o.shift(6)
    f["outer_period"] = obs[f"{outer}_dpd_s"]
    f["outer_mean_period"] = obs.get(f"{outer}_apd_s")
    _direction(f, "outer", obs[f"{outer}_mwd_deg"], o)

    if f"{outer}_wspd_ms" in obs:
        wind = np.deg2rad(obs[f"{outer}_wdir_deg"])
        f["wind_speed"] = obs[f"{outer}_wspd_ms"]
        f["wind_u"] = -obs[f"{outer}_wspd_ms"] * np.sin(wind)
        f["wind_v"] = -obs[f"{outer}_wspd_ms"] * np.cos(wind)
    if f"{outer}_pres_hpa" in obs:
        pres = obs[f"{outer}_pres_hpa"]
        f["pressure_trend6"] = pres - pres.shift(6)

    for p in offshore:
        hs = obs[f"{p}_hs_m"]
        for lag in (0, 3, 6, 12):
            f[f"{p}_hs_lag{lag}"] = hs.shift(lag)
        for col in ("swell_hs_m", "windsea_hs_m"):
            if f"{p}_{col}" in obs:
                f[f"{p}_{col}"] = obs[f"{p}_{col}"]
        period = obs.get(f"{p}_swell_tm_s", obs.get(f"{p}_tm_s"))
        if period is not None:
            f[f"{p}_period"] = period
        direction = obs.get(f"{p}_swell_dir_deg", obs.get(f"{p}_dir_deg"))
        if direction is not None:
            _direction(f, p, direction, hs)

    hour = obs.index.hour.to_numpy()
    day = obs.index.day_of_year.to_numpy()
    f["hour_sin"], f["hour_cos"] = np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24)
    f["day_sin"], f["day_cos"] = np.sin(2 * np.pi * day / 365.25), np.cos(2 * np.pi * day / 365.25)
    return f.dropna(axis=1, how="all")
