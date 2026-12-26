"""Simple bracket contenders. Each implements the shared Model interface."""

from __future__ import annotations

import numpy as np
import pandas as pd

from surf_research.evaluate import Task

PERIOD_BINS = [0, 8, 10, 12, 14, 16, 99]
DIRECTION_BIN_DEG = 15


class Climatology:
    """Training-period mean of the target for the valid time's calendar month."""

    name = "climatology"

    def fit(self, train: pd.DataFrame, task: Task) -> None:
        self.target = task.target
        self.by_month = train[task.target].groupby(train.index.month).mean()
        self.overall = float(train[task.target].mean())

    def predict(self, obs: pd.DataFrame, issue_times: pd.DatetimeIndex, lead: int) -> np.ndarray:
        valid = issue_times + pd.Timedelta(hours=lead)
        return self.by_month.reindex(valid.month).fillna(self.overall).to_numpy(dtype=float)


class LinearLag:
    """Ridge regression per lead on recent inner and outer buoy readings."""

    def __init__(
        self,
        outer: str = "46087",
        inner: str = "46267",
        alpha: float = 1.0,
        offshore: tuple[str, ...] = (),
        name: str = "linear_lag",
    ):
        self.outer, self.inner, self.alpha = outer, inner, alpha
        self.offshore, self.name = offshore, name

    def _features(self, obs: pd.DataFrame) -> pd.DataFrame:
        o, i = obs[f"{self.outer}_hs_m"], obs[f"{self.inner}_hs_m"]
        rad = np.deg2rad(obs[f"{self.outer}_mwd_deg"])
        f = pd.DataFrame(index=obs.index)
        for lag in (0, 1, 3):
            f[f"inner_lag{lag}"] = i.shift(lag)
        for lag in (0, 1, 3, 6):
            f[f"outer_lag{lag}"] = o.shift(lag)
        f["outer_period"] = obs[f"{self.outer}_dpd_s"]
        f["outer_dir_sin"] = np.sin(rad)
        f["outer_dir_cos"] = np.cos(rad)
        f["outer_x_cos"] = o * np.cos(rad)  # big swell from the west counts more
        for p in self.offshore:
            hs = obs[f"{p}_hs_m"]
            for lag in (0, 3, 6):
                f[f"{p}_hs_lag{lag}"] = hs.shift(lag)
            swell = obs.get(f"{p}_swell_hs_m")
            if swell is not None:
                f[f"{p}_swell_hs"] = swell
            period = obs.get(f"{p}_swell_tm_s", obs.get(f"{p}_tm_s"))
            if period is not None:
                f[f"{p}_period"] = period
            direction = obs.get(f"{p}_swell_dir_deg", obs.get(f"{p}_dir_deg"))
            if direction is not None:
                prad = np.deg2rad(direction)
                f[f"{p}_dir_sin"] = np.sin(prad)
                f[f"{p}_dir_cos"] = np.cos(prad)
                f[f"{p}_x_cos"] = hs * np.cos(prad)
        return f

    def fit(self, train: pd.DataFrame, task: Task) -> None:
        self.target = task.target
        x_all = self._features(train)
        self.columns = [c for c in x_all.columns if x_all[c].notna().mean() > 0.5]
        x_all = x_all[self.columns]
        self.coef: dict[int, tuple[pd.Series, pd.Series, np.ndarray]] = {}
        for lead in task.leads:
            y = train[task.target].shift(-lead)
            ok = x_all.notna().all(axis=1) & y.notna()
            x, yv = x_all[ok], y[ok].to_numpy()
            mean, std = x.mean(), x.std().replace(0, 1)
            z = ((x - mean) / std).to_numpy()
            z = np.column_stack([np.ones(len(z)), z])
            penalty = self.alpha * np.eye(z.shape[1])
            penalty[0, 0] = 0
            beta = np.linalg.solve(z.T @ z + penalty, z.T @ yv)
            self.coef[lead] = (mean, std, beta)

    def predict(self, obs: pd.DataFrame, issue_times: pd.DatetimeIndex, lead: int) -> np.ndarray:
        mean, std, beta = self.coef[lead]
        x = self._features(obs)[self.columns].reindex(issue_times)
        z = ((x - mean) / std).to_numpy()
        z = np.column_stack([np.ones(len(z)), z])
        return np.clip(z @ beta, 0, None)


class TransferTable:
    """Inner height = outer height x median survival ratio for its direction and period bin."""

    name = "transfer_table"

    def __init__(self, outer: str = "46087", inner: str = "46267", min_count: int = 30):
        self.outer, self.inner, self.min_count = outer, inner, min_count

    def _bins(self, obs: pd.DataFrame) -> pd.Series:
        direction = (obs[f"{self.outer}_mwd_deg"] // DIRECTION_BIN_DEG).astype("Int64")
        period = pd.cut(obs[f"{self.outer}_dpd_s"], PERIOD_BINS, labels=False).astype("Int64")
        return direction.astype(str) + "/" + period.astype(str)

    def fit(self, train: pd.DataFrame, task: Task) -> None:
        self.target = task.target
        outer = train[f"{self.outer}_hs_m"]
        bins = self._bins(train)
        self.tables: dict[int, tuple[pd.Series, float]] = {}
        for lead in task.leads:
            ratio = train[task.target].shift(-lead) / outer.where(outer > 0.1)
            ok = ratio.notna() & ~bins.str.contains("<NA>")
            grouped = ratio[ok].groupby(bins[ok])
            table = grouped.median()[grouped.size() >= self.min_count]
            self.tables[lead] = (table, float(ratio[ok].median()))

    def predict(self, obs: pd.DataFrame, issue_times: pd.DatetimeIndex, lead: int) -> np.ndarray:
        table, fallback = self.tables[lead]
        sub = obs.reindex(issue_times)
        ratio = table.reindex(self._bins(sub).to_numpy()).fillna(fallback).to_numpy(dtype=float)
        return ratio * sub[f"{self.outer}_hs_m"].to_numpy(dtype=float)

    def survival_table(self, lead: int) -> pd.DataFrame:
        """Readable ratio table: rows = direction bin start (deg), columns = period bin."""
        table, _ = self.tables[lead]
        parts = table.index.str.split("/", expand=True)
        frame = pd.DataFrame(
            {
                "dir_deg": [int(d) * DIRECTION_BIN_DEG for d in parts.get_level_values(0)],
                "period_bin": [
                    f"{PERIOD_BINS[int(p)]}-{PERIOD_BINS[int(p) + 1]} s"
                    for p in parts.get_level_values(1)
                ],
                "ratio": table.to_numpy(),
            }
        )
        return frame.pivot(index="dir_deg", columns="period_bin", values="ratio")
