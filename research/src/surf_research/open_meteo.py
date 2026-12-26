"""Offshore wave history from the Open-Meteo marine API (ERA5-Ocean by default).

Points sit west of the Strait entrance, so swell seen there at the issue time
reaches 46087 and 46267 hours later. Raw JSON is archived unchanged under
``data/raw/open-meteo/<point>/``; hourly tables go to
``data/interim/open-meteo/<point>.csv``.

Data: Copernicus Climate Change Service (ERA5-Ocean) via Open-Meteo (open-meteo.com),
free for non-commercial use with attribution.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from surf_research.ndbc_history import Fetcher, archive

ENDPOINT = "https://marine-api.open-meteo.com/v1/marine"
SOURCE = "open-meteo"
POINTS = {
    "west60": (48.5, -125.5),  # about 60 km west of Cape Flattery
    "west130": (48.5, -126.5),  # about 130 km west
}
VARIABLES = {
    "wave_height": "hs_m",
    "wave_period": "tm_s",
    "wave_direction": "dir_deg",
    "swell_wave_height": "swell_hs_m",
    "swell_wave_period": "swell_tm_s",
    "swell_wave_direction": "swell_dir_deg",
    "wind_wave_height": "windsea_hs_m",
}


def request_url(lat: float, lon: float, start: str, end: str, model: str) -> str:
    query = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(VARIABLES),
        "start_date": start,
        "end_date": end,
        "timezone": "GMT",
        "cell_selection": "sea",
        "models": model,
    }
    return f"{ENDPOINT}?{urllib.parse.urlencode(query)}"


def fetch_json(url: str, attempts: int = 4, timeout: int = 180) -> bytes | None:
    """GET with retries on timeouts and rate limits; surfaces the API's reason on a bad request."""
    request = urllib.request.Request(url, headers={"User-Agent": "crescent-surf-forecast"})
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None
            if err.code != 429 and err.code < 500:
                raise RuntimeError(f"{err.code} from Open-Meteo: {err.read()[:300]!r}") from err
            if attempt == attempts:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == attempts:
                raise
        time.sleep(15 * attempt)
    return None


def parse(body: bytes) -> pd.DataFrame:
    """Turns a marine API response into an hourly UTC frame with our column names."""
    hourly = json.loads(body)["hourly"]
    index = pd.DatetimeIndex(pd.to_datetime(hourly["time"], utc=True), name="time_utc")
    out = pd.DataFrame(index=index)
    for key, values in hourly.items():
        base = next((v for v in VARIABLES if key == v or key.startswith(f"{v}_")), None)
        if base and VARIABLES[base] not in out:
            out[VARIABLES[base]] = pd.to_numeric(pd.Series(values, index=index), errors="coerce")
    return out


def download(
    point: str, years: range, root: Path, model: str, fetch: Fetcher = fetch_json
) -> list[Path]:
    lat, lon = POINTS[point]
    today = datetime.now(UTC).date()
    saved = []
    for year in years:
        end = min(pd.Timestamp(f"{year}-12-31").date(), today)
        url = request_url(lat, lon, f"{year}-01-01", end.isoformat(), model)
        body = fetch(url)
        if body is not None:
            saved.append(
                archive(root, point, url, body, source=SOURCE, name=f"{model}_{year}.json")
            )
    return saved


def build_point(point: str, raw_root: Path) -> pd.DataFrame:
    """Latest archived file per year, combined into one hourly table."""
    manifest = raw_root / "manifest.jsonl"
    prefix = f"{SOURCE}/{point}/"
    latest: dict[str, str] = {}
    for line in manifest.read_text().splitlines():
        entry = json.loads(line)
        if entry["path"].startswith(prefix):
            latest[entry["path"].split("_", 1)[-1]] = entry[
                "path"
            ]  # keyed by "<model>_<year>.json"
    if not latest:
        raise FileNotFoundError(f"no archived Open-Meteo files for {point}")
    frames = [parse((raw_root / p).read_bytes()) for _, p in sorted(latest.items())]
    combined = pd.concat(frames)
    combined = combined[~combined.index.duplicated(keep="last")].sort_index()
    return combined.dropna(axis=1, how="all")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--points", nargs="+", default=list(POINTS))
    parser.add_argument("--first-year", type=int, default=2015)
    parser.add_argument("--model", default="era5_ocean")
    parser.add_argument("--raw", type=Path, default=Path("../data/raw"))
    parser.add_argument("--interim", type=Path, default=Path("../data/interim"))
    args = parser.parse_args()

    years = range(args.first_year, datetime.now(UTC).year + 1)
    out_dir = args.interim / SOURCE
    out_dir.mkdir(parents=True, exist_ok=True)
    for point in args.points:
        download(point, years, args.raw, args.model)
        hourly = build_point(point, args.raw)
        hourly.to_csv(out_dir / f"{point}.csv")
        print(f"{point}: {hourly['hs_m'].notna().sum()} hours, columns {list(hourly.columns)}")


if __name__ == "__main__":
    main()
