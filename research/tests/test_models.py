import numpy as np
import pandas as pd
import pytest

from surf_research.evaluate import Task, check_no_lookahead, evaluate
from surf_research.models import Climatology, GradientBoost, LinearLag, RandomForest, TransferTable

TASK = Task(target="in_hs_m", leads=(1, 3))


def make_obs(hours=3000, seed=1):
    """Outer swell reaches the inner buoy 3 h later: 60% from the west, 15% from the southwest."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01", periods=hours, freq="1h", tz="UTC", name="time_utc")
    outer = 1.5 + np.sin(np.arange(hours) / 30) + rng.normal(0, 0.05, hours)
    direction = np.where((np.arange(hours) // 200) % 2 == 0, 285.0, 230.0)
    period = np.full(hours, 13.0)
    survive = np.where(direction == 285.0, 0.6, 0.15)
    inner = np.roll(outer * survive, 3)
    return pd.DataFrame(
        {"out_hs_m": outer, "out_mwd_deg": direction, "out_dpd_s": period, "in_hs_m": inner},
        index=idx,
    )


@pytest.mark.parametrize(
    "model",
    [Climatology(), LinearLag("out", "in"), TransferTable("out", "in", min_count=10)],
    ids=lambda m: m.name,
)
def test_no_model_reads_the_future(model):
    obs = make_obs()
    check_no_lookahead(model, obs, TASK, obs.index[2000:2400], 3)


def test_transfer_table_learns_survival_by_direction():
    obs = make_obs()
    model = TransferTable("out", "in", min_count=10)
    model.fit(obs, Task("in_hs_m", leads=(3,)))
    table = model.survival_table(3)
    assert table.loc[285 // 15 * 15].iloc[0] == pytest.approx(0.6, abs=0.03)
    assert table.loc[230 // 15 * 15].iloc[0] == pytest.approx(0.15, abs=0.03)


def test_contenders_beat_persistence_when_the_signal_is_upstream():
    obs = make_obs()
    board = evaluate(
        [Climatology(), LinearLag("out", "in"), TransferTable("out", "in", min_count=10)],
        obs,
        TASK,
        obs.index[2000],
    )
    at3 = board[board["lead_h"] == 3].set_index("model")
    assert at3.loc["transfer_table", "skill"] > 0.5
    assert at3.loc["linear_lag", "skill"] > 0.0


def test_climatology_uses_valid_month():
    idx = pd.date_range("2024-01-31 20:00", periods=8, freq="1h", tz="UTC", name="time_utc")
    obs = pd.DataFrame({"in_hs_m": [1.0] * 4 + [3.0] * 4}, index=idx)
    model = Climatology()
    model.fit(obs, Task("in_hs_m", leads=(6,)))
    pred = model.predict(obs, idx[:1], 6)  # valid 2024-02-01 02:00
    assert pred[0] == pytest.approx(3.0)


def test_offshore_features_help_and_do_not_leak():
    obs = make_obs()
    obs["off_hs_m"] = np.roll(obs["out_hs_m"].to_numpy(), -6)  # offshore leads the entrance by 6 h
    obs["off_dir_deg"] = obs["out_mwd_deg"]
    lead12 = Task("in_hs_m", leads=(12,))
    with_off = LinearLag("out", "in", offshore=("off",), name="with_offshore")
    check_no_lookahead(with_off, obs, lead12, obs.index[2000:2400], 12)
    board = evaluate([LinearLag("out", "in"), with_off], obs, lead12, obs.index[2000])
    rmse = board.set_index("model")["rmse"]
    assert rmse["with_offshore"] < rmse["linear_lag"]


@pytest.mark.parametrize("cls", [GradientBoost, RandomForest], ids=lambda c: c.__name__)
def test_learned_models_beat_persistence_without_leaking(cls):
    obs = make_obs()
    model = cls("out", "in")
    check_no_lookahead(model, obs, TASK, obs.index[2000:2200], 3)
    board = evaluate([cls("out", "in")], obs, TASK, obs.index[2000])
    at3 = board[board["lead_h"] == 3].set_index("model")
    assert at3.loc[model.name, "skill"] > 0.3
