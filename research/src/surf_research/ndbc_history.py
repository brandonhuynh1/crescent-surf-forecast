"""NDBC historical standard meteorological (stdmet) files: download, archive, parse.

Raw files are saved unchanged under ``data/raw/ndbc-stdmet/<station>/`` with the
same ``manifest.jsonl`` format as the Rust ``surf archive`` command. Parsed
hourly tables go to ``data/interim/ndbc-stdmet/<station>.csv``.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

BASE = "https://www.ndbc.noaa.gov/data"
SOURCE = "ndbc-stdmet"
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH_CODES = "123456789abc"

# NDBC column -> (our column, smallest value that means "missing")
COLUMNS = {
    "WVHT": ("hs_m", 99.0),
    "DPD": ("dpd_s", 99.0),
    "APD": ("apd_s", 99.0),
    "MWD": ("mwd_deg", 999.0),
    "WDIR": ("wdir_deg", 999.0),
    "WSPD": ("wspd_ms", 99.0),
    "PRES": ("pres_hpa", 9999.0),
}
DIRECTION_COLUMNS = ("mwd_deg", "wdir_deg")

Fetcher = Callable[[str], bytes | None]


def annual_url(station: str, year: int) -> str:
    return f"{BASE}/historical/stdmet/{station}h{year}.txt.gz"


def monthly_url(station: str, year: int, month: int) -> str:
    name, code = MONTH_NAMES[month - 1], MONTH_CODES[month - 1]
    return f"{BASE}/stdmet/{name}/{station}{code}{year}.txt.gz"


def http_fetch(url: str) -> bytes | None:
    """Returns the body, or None when the file does not exist (404)."""
    request = urllib.request.Request(url, headers={"User-Agent": "crescent-surf-forecast"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        raise


def archive(
    root: Path, station: str, url: str, data: bytes, source: str = SOURCE, name: str | None = None
) -> Path:
    """Saves bytes unchanged and appends a manifest entry, skipping known content."""
    digest = hashlib.sha256(data).hexdigest()
    filename = name or url.rsplit("/", 1)[-1]
    rel = Path(source) / station / f"{digest[:12]}_{filename}"
    manifest = root / "manifest.jsonl"
    known = set()
    if manifest.exists():
        known = {json.loads(line)["path"] for line in manifest.read_text().splitlines() if line}
    if rel.as_posix() not in known:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
        entry = {
            "path": rel.as_posix(),
            "url": url,
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "sha256": digest,
        }
        with manifest.open("a") as f:
            f.write(json.dumps(entry) + "\n")
    return root / rel


def download(
    station: str, years: range, months: list[tuple[int, int]], root: Path, fetch: Fetcher
) -> list[Path]:
    """Downloads annual files for `years` and monthly files for `(year, month)` pairs."""
    urls = [annual_url(station, y) for y in years]
    urls += [monthly_url(station, y, m) for y, m in months]
    saved = []
    for url in urls:
        data = fetch(url)
        if data is not None:
            saved.append(archive(root, station, url, data))
    return saved


def parse_stdmet(text: str) -> pd.DataFrame:
    """Parses a stdmet file into a UTC-indexed frame with missing values as NaN."""
    lines = text.splitlines()
    names = lines[0].lstrip("#").split()
    rows = [line.split() for line in lines if line.strip() and not line.startswith("#")]
    raw = pd.DataFrame(rows, columns=names[: len(rows[0])] if rows else names)
    year_col = "YYYY" if "YYYY" in raw else "YY"
    stamps = (
        raw[year_col]
        + "-"
        + raw["MM"]
        + "-"
        + raw["DD"]
        + " "
        + raw["hh"]
        + ":"
        + raw.get("mm", "00")
    )
    index = pd.to_datetime(stamps, format="%Y-%m-%d %H:%M", utc=True)
    out = pd.DataFrame(index=pd.DatetimeIndex(index, name="time_utc"))
    for ndbc_name, (col, missing) in COLUMNS.items():
        if ndbc_name in raw:
            values = pd.to_numeric(raw[ndbc_name], errors="coerce").to_numpy(dtype=float)
            out[col] = np.where(values >= missing, np.nan, values)
    return out.sort_index()


def to_hourly(df: pd.DataFrame) -> pd.DataFrame:
    """Averages onto whole UTC hours; directions are averaged as unit vectors."""
    keyed = df.copy()
    keyed.index = keyed.index.round("1h")
    scalars = [c for c in keyed.columns if c not in DIRECTION_COLUMNS]
    hourly = keyed[scalars].groupby(level=0).mean()
    for col in DIRECTION_COLUMNS:
        if col in keyed:
            rad = np.deg2rad(keyed[col])
            sin = np.sin(rad).groupby(level=0).mean()
            cos = np.cos(rad).groupby(level=0).mean()
            hourly[col] = np.rad2deg(np.arctan2(sin, cos)) % 360
    full = pd.date_range(hourly.index.min(), hourly.index.max(), freq="1h", name="time_utc")
    return hourly.reindex(full)


def read_text(path: Path) -> str:
    data = path.read_bytes()
    if path.suffix == ".gz":
        data = gzip.decompress(data)
    return data.decode("ascii", errors="replace")


def build_station(station: str, raw_root: Path) -> pd.DataFrame:
    """Combines every archived stdmet file for a station into one hourly table."""
    files = sorted((raw_root / SOURCE / station).glob("*.txt*"))
    if not files:
        raise FileNotFoundError(f"no archived stdmet files for {station} in {raw_root}")
    frames = [parse_stdmet(read_text(p)) for p in files]
    combined = pd.concat(frames)
    combined = combined[~combined.index.duplicated(keep="last")].sort_index()
    return to_hourly(combined)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stations", nargs="+", default=["46087", "46267"])
    parser.add_argument("--first-year", type=int, default=2020)
    parser.add_argument("--current-year", type=int, default=datetime.now(UTC).year)
    parser.add_argument("--raw", type=Path, default=Path("../data/raw"))
    parser.add_argument("--interim", type=Path, default=Path("../data/interim"))
    args = parser.parse_args()

    years = range(args.first_year, args.current_year)
    months = [(args.current_year, m) for m in range(1, 13)]
    out_dir = args.interim / SOURCE
    out_dir.mkdir(parents=True, exist_ok=True)
    for station in args.stations:
        saved = download(station, years, months, args.raw, http_fetch)
        hourly = build_station(station, args.raw)
        hourly.to_csv(out_dir / f"{station}.csv")
        print(f"{station}: {len(saved)} files, {hourly['hs_m'].notna().sum()} hours with Hs")


if __name__ == "__main__":
    main()
