//! NDBC realtime spectral wave summary (`.spec`) files.
//!
//! Format: two `#` header lines (names, then units), then rows newest first.
//! Missing values are written as `MM`. Columns are looked up by name so a
//! column reorder upstream fails loudly instead of silently misreading.

use std::io::Read;

use anyhow::{anyhow, bail, Context, Result};
use surf_core::{compass_to_deg, SwellReading};

const BASE_URL: &str = "https://www.ndbc.noaa.gov/data/realtime2";

/// URL of a station's realtime `.spec` file.
pub fn spec_url(station: &str) -> String {
    format!("{BASE_URL}/{station}.spec")
}

/// Downloads a station's `.spec` file as raw bytes.
pub fn fetch_raw(station: &str) -> Result<Vec<u8>> {
    let url = spec_url(station);
    let mut bytes = Vec::new();
    ureq::get(&url)
        .timeout(std::time::Duration::from_secs(30))
        .call()
        .with_context(|| format!("fetching {url}"))?
        .into_reader()
        .read_to_end(&mut bytes)
        .with_context(|| format!("reading {url}"))?;
    Ok(bytes)
}

/// Downloads and parses the latest swell reading for a station.
pub fn fetch_latest(station: &str) -> Result<SwellReading> {
    let body = String::from_utf8(fetch_raw(station)?)
        .with_context(|| format!("{station}: .spec file is not UTF-8"))?;
    parse_latest(station, &body)
}

/// Parses the newest row of a `.spec` file.
pub fn parse_latest(station: &str, body: &str) -> Result<SwellReading> {
    let mut lines = body.lines();
    let header = lines
        .next()
        .ok_or_else(|| anyhow!("{station}: empty .spec file"))?;
    if !header.starts_with('#') {
        bail!("{station}: expected a '#' header line, got {header:?}");
    }
    let names: Vec<&str> = header.trim_start_matches('#').split_whitespace().collect();
    let col = |name: &str| {
        names
            .iter()
            .position(|n| *n == name)
            .ok_or_else(|| anyhow!("{station}: column {name} missing from header"))
    };
    let (yy, mm, dd, hh, mi) = (col("YY")?, col("MM")?, col("DD")?, col("hh")?, col("mm")?);
    let (swh, swp, swd) = (col("SwH")?, col("SwP")?, col("SwD")?);

    let row = lines
        .find(|l| !l.starts_with('#') && !l.trim().is_empty())
        .ok_or_else(|| anyhow!("{station}: no data rows"))?;
    let f: Vec<&str> = row.split_whitespace().collect();
    if f.len() < names.len() {
        bail!(
            "{station}: row has {} fields, header has {}",
            f.len(),
            names.len()
        );
    }

    let num = |i: usize| -> Option<f64> { f[i].parse::<f64>().ok() };
    Ok(SwellReading {
        station: station.to_string(),
        observed_at: format!("{}-{}-{} {}:{}", f[yy], f[mm], f[dd], f[hh], f[mi]),
        height_m: num(swh),
        period_s: num(swp),
        direction_deg: compass_to_deg(f[swd]),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    const SAMPLE: &str = include_str!("../tests/fixtures/46087.spec");

    #[test]
    fn parses_newest_row() {
        let r = parse_latest("46087", SAMPLE).unwrap();
        assert_eq!(r.observed_at, "2026-12-16 05:40");
        assert_eq!(r.height_m, Some(1.9));
        assert_eq!(r.period_s, Some(14.3));
        assert_eq!(r.direction_deg, Some(292.5));
    }

    #[test]
    fn missing_values_become_none() {
        let body = "#YY  MM DD hh mm WVHT  SwH  SwP  WWH  WWP SwD WWD  STEEPNESS  APD MWD\n\
                    #yr  mo dy hr mn    m    m  sec    m  sec  -  degT     -      sec degT\n\
                    2026 12 16 05 40  MM   MM   MM   MM   MM  MM  MM   N/A       MM  MM\n";
        let r = parse_latest("46087", body).unwrap();
        assert_eq!(r.height_m, None);
        assert_eq!(r.period_s, None);
        assert_eq!(r.direction_deg, None);
    }

    #[test]
    fn missing_column_is_an_error() {
        let body = "#YY MM DD hh mm WVHT\n#yr mo dy hr mn m\n2026 12 16 05 40 2.0\n";
        assert!(parse_latest("46087", body).is_err());
    }
}
