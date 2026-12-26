import json
from urllib.parse import parse_qs, urlparse

import numpy as np
import pytest

from surf_research import open_meteo as om


def body(times, heights, suffix=""):
    return json.dumps(
        {
            "hourly": {
                "time": times,
                f"wave_height{suffix}": heights,
                f"swell_wave_direction{suffix}": [280.0] * len(times),
                f"wind_wave_height{suffix}": [None] * len(times),
            }
        }
    ).encode()


def test_request_url_has_model_dates_and_variables():
    q = parse_qs(
        urlparse(om.request_url(48.5, -125.5, "2020-01-01", "2020-12-31", "era5_ocean")).query
    )
    assert q["models"] == ["era5_ocean"]
    assert q["start_date"] == ["2020-01-01"] and q["end_date"] == ["2020-12-31"]
    assert "swell_wave_height" in q["hourly"][0]


@pytest.mark.parametrize("suffix", ["", "_era5_ocean"])
def test_parse_maps_names_and_nulls(suffix):
    df = om.parse(body(["2020-01-01T00:00", "2020-01-01T01:00"], [1.5, None], suffix))
    assert str(df.index.tz) == "UTC"
    assert df["hs_m"].iloc[0] == pytest.approx(1.5)
    assert np.isnan(df["hs_m"].iloc[1])
    assert df["swell_dir_deg"].iloc[0] == pytest.approx(280.0)


def test_build_point_keeps_the_latest_file_per_year(tmp_path):
    old = body(["2026-01-01T00:00"], [1.0])
    new = body(["2026-01-01T00:00", "2026-01-01T01:00"], [1.0, 2.0])
    om.download("west60", range(2026, 2027), tmp_path, "era5_ocean", fetch=lambda url: old)
    om.download("west60", range(2026, 2027), tmp_path, "era5_ocean", fetch=lambda url: new)
    hourly = om.build_point("west60", tmp_path)
    assert list(hourly["hs_m"]) == [1.0, 2.0]
    assert "windsea_hs_m" not in hourly  # all-null columns are dropped
