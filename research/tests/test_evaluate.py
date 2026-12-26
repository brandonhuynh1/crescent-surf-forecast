import numpy as np
import pandas as pd
import pytest

from surf_research.evaluate import Persistence, Task, check_no_lookahead, evaluate, load_obs

TASK = Task(target="b_hs_m", leads=(1, 3))


def make_obs(hours=500, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01", periods=hours, freq="1h", tz="UTC", name="time_utc")
    a = 1.5 + np.sin(np.arange(hours) / 20) + rng.normal(0, 0.05, hours)
    b = 0.5 * np.roll(a, 3)  # b follows a three hours later, at half the height
    return pd.DataFrame({"a_hs_m": a, "b_hs_m": b}, index=idx)


class Oracle:
    """Cheats by reading the future; used to prove the harness and the leak check work."""

    name = "oracle"

    def fit(self, train, task):
        self.target = task.target

    def predict(self, obs, issue_times, lead):
        return obs[self.target].shift(-lead).reindex(issue_times).to_numpy(dtype=float)


class HalfOfA:
    name = "half_of_a"

    def fit(self, train, task):
        pass

    def predict(self, obs, issue_times, lead):
        shift = max(3 - lead, 0)
        return 0.5 * obs["a_hs_m"].shift(shift).reindex(issue_times).to_numpy(dtype=float)


def test_persistence_is_added_and_scored():
    obs = make_obs()
    board = evaluate([HalfOfA()], obs, TASK, obs.index[300])
    assert set(board["model"]) == {"persistence", "half_of_a"}
    persistence = board[board["model"] == "persistence"]
    assert np.allclose(persistence["skill"], 0.0)


def test_better_model_ranks_first_with_positive_skill():
    obs = make_obs()
    board = evaluate([HalfOfA()], obs, TASK, obs.index[300])
    for lead in TASK.leads:
        top = board[board["lead_h"] == lead].iloc[0]
        assert top["model"] == "half_of_a"
        assert top["skill"] > 0.5


def test_scores_only_hours_every_model_can_forecast():
    obs = make_obs()
    obs.loc[obs.index[350:360], "a_hs_m"] = np.nan
    board = evaluate([HalfOfA()], obs, TASK, obs.index[300])
    n = board.groupby("lead_h")["n"].nunique()
    assert (n == 1).all()  # same hours for every model at each lead


def test_no_training_data_from_the_test_period():
    obs = make_obs()
    seen = {}

    class Spy(Persistence):
        name = "spy"

        def fit(self, train, task):
            seen["max"] = train.index.max()
            super().fit(train, task)

    evaluate([Spy()], obs, TASK, obs.index[300])
    assert seen["max"] < obs.index[300]


def test_lookahead_check_catches_cheating():
    obs = make_obs()
    issue = obs.index[300:400]
    check_no_lookahead(Persistence(), obs, TASK, issue, 3)
    check_no_lookahead(HalfOfA(), obs, TASK, issue, 3)
    with pytest.raises(AssertionError):
        check_no_lookahead(Oracle(), obs, TASK, issue, 3)


def test_load_obs_prefixes_and_fills_hours(tmp_path):
    idx = pd.to_datetime(["2024-01-01 00:00", "2024-01-01 02:00"], utc=True)
    pd.DataFrame({"hs_m": [1.0, 2.0]}, index=pd.Index(idx, name="time_utc")).to_csv(
        tmp_path / "x.csv"
    )
    obs = load_obs(tmp_path, ["x"])
    assert list(obs.columns) == ["x_hs_m"]
    assert len(obs) == 3 and np.isnan(obs["x_hs_m"].iloc[1])
