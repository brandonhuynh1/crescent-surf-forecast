"""Shared model interface and the one evaluation harness.

Every model sees the full hourly observation table but must only use rows at or
before each issue time; ``check_no_lookahead`` enforces that in tests. Scores
are computed on a time-based split, on the hours where every model and the
truth are available, and compared with persistence.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Task:
    target: str
    """Column to forecast, e.g. ``"46267_hs_m"``."""
    leads: tuple[int, ...] = (1, 3, 6, 12, 24)
    """Lead times in hours."""


class Model(Protocol):
    name: str

    def fit(self, train: pd.DataFrame, task: Task) -> None: ...

    def predict(self, obs: pd.DataFrame, issue_times: pd.DatetimeIndex, lead: int) -> np.ndarray:
        """Forecast of ``task.target`` at ``issue_times + lead`` hours, using rows <= issue time."""
        ...


class Persistence:
    """The next hours equal the latest observation. Every model must beat this."""

    name = "persistence"

    def fit(self, train: pd.DataFrame, task: Task) -> None:
        self.target = task.target

    def predict(self, obs: pd.DataFrame, issue_times: pd.DatetimeIndex, lead: int) -> np.ndarray:
        return obs[self.target].reindex(issue_times).to_numpy(dtype=float)


def load_obs(interim_dir: Path, stations: list[str]) -> pd.DataFrame:
    """Joins per-station hourly tables into one frame with ``<station>_`` column prefixes."""
    frames = []
    for station in stations:
        df = pd.read_csv(interim_dir / f"{station}.csv", index_col="time_utc", parse_dates=True)
        frames.append(df.add_prefix(f"{station}_"))
    obs = pd.concat(frames, axis=1).sort_index()
    full = pd.date_range(obs.index.min(), obs.index.max(), freq="1h", name="time_utc")
    return obs.reindex(full)


def _scores(pred: np.ndarray, truth: np.ndarray) -> dict[str, float]:
    err = pred - truth
    return {
        "rmse": float(np.sqrt(np.mean(err**2))),
        "mae": float(np.mean(np.abs(err))),
        "bias": float(np.mean(err)),
    }


def evaluate(
    models: list[Model],
    obs: pd.DataFrame,
    task: Task,
    test_start: pd.Timestamp,
    test_end: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Fits on hours before ``test_start`` and scores every model at every lead."""
    if not any(m.name == "persistence" for m in models):
        models = [Persistence(), *models]
    train = obs[obs.index < test_start]
    for model in models:
        model.fit(train, task)

    end = test_end if test_end is not None else obs.index.max()
    rows = []
    for lead in task.leads:
        issue = obs.index[(obs.index >= test_start) & (obs.index <= end - pd.Timedelta(hours=lead))]
        truth = obs[task.target].shift(-lead).reindex(issue).to_numpy(dtype=float)
        preds = {m.name: np.asarray(m.predict(obs, issue, lead), dtype=float) for m in models}
        ok = ~np.isnan(truth)
        for p in preds.values():
            ok &= ~np.isnan(p)
        reference = _scores(preds["persistence"][ok], truth[ok])["rmse"] if ok.any() else np.nan
        for name, p in preds.items():
            s = (
                _scores(p[ok], truth[ok])
                if ok.any()
                else dict.fromkeys(("rmse", "mae", "bias"), np.nan)
            )
            rows.append(
                {
                    "model": name,
                    "lead_h": lead,
                    "n": int(ok.sum()),
                    **s,
                    "skill": 1 - s["rmse"] / reference,
                }
            )
    board = pd.DataFrame(rows)
    return board.sort_values(["lead_h", "rmse"]).reset_index(drop=True)


def write_leaderboard(board: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    board.round(4).to_csv(path, index=False)


def check_no_lookahead(
    model: Model, obs: pd.DataFrame, task: Task, issue_times: pd.DatetimeIndex, lead: int
) -> None:
    """Raises if changing data after the last issue time changes any prediction."""
    model.fit(obs[obs.index < issue_times.min()], task)
    before = np.asarray(model.predict(obs, issue_times, lead), dtype=float)
    future = obs.index > issue_times.max()
    tampered = obs.copy()
    numeric = tampered.select_dtypes("number").columns
    tampered.loc[future, numeric] = tampered.loc[future, numeric] * 3 + 7
    after = np.asarray(model.predict(tampered, issue_times, lead), dtype=float)
    if not np.allclose(before, after, equal_nan=True):
        raise AssertionError(f"{model.name} reads data after the issue time")
