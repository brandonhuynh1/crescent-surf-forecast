"""Runs every contender through the harness and writes the leaderboard."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from surf_research.evaluate import Persistence, Task, evaluate, load_obs, write_leaderboard
from surf_research.models import Climatology, LinearLag, TransferTable

OUTER, INNER = "46087", "46267"


def contenders() -> list:
    return [Persistence(), Climatology(), LinearLag(OUTER, INNER), TransferTable(OUTER, INNER)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interim", type=Path, default=Path("../data/interim/ndbc-stdmet"))
    parser.add_argument("--test-start", default="2026-01-01")
    parser.add_argument("--results", type=Path, default=Path("../results"))
    args = parser.parse_args()

    obs = load_obs(args.interim, [OUTER, INNER])
    task = Task(target=f"{INNER}_hs_m")
    models = contenders()
    board = evaluate(models, obs, task, pd.Timestamp(args.test_start, tz="UTC"))
    write_leaderboard(board, args.results / "leaderboard.csv")

    transfer = next(m for m in models if isinstance(m, TransferTable))
    transfer.survival_table(3).round(2).to_csv(args.results / "survival_ratio_lead3h.csv")

    coverage = obs[[f"{OUTER}_hs_m", f"{INNER}_hs_m"]].notna()
    print(f"hours with both buoys: {int(coverage.all(axis=1).sum())}")
    print(board.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
