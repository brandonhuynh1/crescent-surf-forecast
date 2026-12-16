# data

Never committed. Rebuild with the project's data commands.

- `raw/`: files exactly as downloaded, plus a manifest (URL, time, checksum). Never edited.
- `interim/`: parsed per station, missing values as nulls, UTC timestamps.
- `processed/`: hourly analysis-ready tables (Parquet).
