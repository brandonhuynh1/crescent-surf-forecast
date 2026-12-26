import gzip
import json

import numpy as np
import pytest

from surf_research import ndbc_history as nh

SAMPLE = """\
#YY  MM DD hh mm WDIR WSPD GST  WVHT   DPD   APD MWD   PRES  ATMP  WTMP  DEWP  VIS  TIDE
#yr  mo dy hr mn degT m/s  m/s     m   sec   sec degT   hPa  degC  degC  degC  nmi    ft
2023 01 01 00 20 270  5.0  6.0  1.20 13.00  8.00 280 1012.0  8.0  9.0 999.0 99.0 99.00
2023 01 01 00 50 280  6.0  7.0  1.40 14.00  8.50 290 1011.5  8.0  9.0 999.0 99.0 99.00
2023 01 01 01 50 999 99.0 99.0 99.00 99.00 99.00 999 9999.0 999.0 9.0 999.0 99.0 99.00
2023 01 01 03 20 350  4.0  5.0  0.90 11.00  7.00 350 1010.0  8.0  9.0 999.0 99.0 99.00
2023 01 01 03 40  10  4.0  5.0  1.10 11.00  7.00  10 1010.0  8.0  9.0 999.0 99.0 99.00
"""


def test_urls():
    assert nh.annual_url("46087", 2023).endswith("/historical/stdmet/46087h2023.txt.gz")
    assert nh.monthly_url("46087", 2026, 10).endswith("/stdmet/Oct/46087a2026.txt.gz")


def test_parse_turns_sentinels_into_nan():
    df = nh.parse_stdmet(SAMPLE)
    assert str(df.index.tz) == "UTC"
    assert df["hs_m"].iloc[0] == pytest.approx(1.2)
    assert np.isnan(df["hs_m"].iloc[2])
    assert np.isnan(df["mwd_deg"].iloc[2])
    assert np.isnan(df["pres_hpa"].iloc[2])


def test_hourly_averages_and_keeps_gaps():
    hourly = nh.to_hourly(nh.parse_stdmet(SAMPLE))
    assert list(hourly.index.hour) == [0, 1, 2, 3, 4]
    assert hourly.loc[hourly.index[0], "hs_m"] == pytest.approx(1.2)  # 00:20 only
    assert hourly.loc[hourly.index[1], "hs_m"] == pytest.approx(1.4)  # 00:50 rounds to 01:00
    assert np.isnan(hourly.loc[hourly.index[2], "hs_m"])  # all-missing hour stays a gap


def test_directions_average_across_north():
    hourly = nh.to_hourly(nh.parse_stdmet(SAMPLE))
    mwd = hourly.loc[hourly.index[4], "mwd_deg"]  # 03:40 alone -> 10 deg
    assert mwd == pytest.approx(10.0)
    both = nh.to_hourly(nh.parse_stdmet(SAMPLE.replace("03 40", "03 10")))
    assert min(both.loc[both.index[3], "mwd_deg"], 360 - both.loc[both.index[3], "mwd_deg"]) < 1e-6


def test_download_skips_missing_files_and_duplicate_content(tmp_path):
    bodies = {nh.annual_url("46087", 2022): b"abc", nh.annual_url("46087", 2023): b"abc"}
    saved = nh.download("46087", range(2021, 2024), [], tmp_path, bodies.get)
    assert len(saved) == 2
    entries = [json.loads(line) for line in (tmp_path / "manifest.jsonl").read_text().splitlines()]
    assert [e["url"] for e in entries] == [
        nh.annual_url("46087", 2022),
        nh.annual_url("46087", 2023),
    ]
    nh.download("46087", range(2022, 2023), [], tmp_path, bodies.get)
    assert len((tmp_path / "manifest.jsonl").read_text().splitlines()) == 2


def test_build_station_merges_files(tmp_path):
    url = nh.annual_url("46087", 2023)
    nh.archive(tmp_path, "46087", url, gzip.compress(SAMPLE.encode()))
    hourly = nh.build_station("46087", tmp_path)
    assert hourly["hs_m"].notna().sum() == 4
