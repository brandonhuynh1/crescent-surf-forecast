//! Shared types and rules. All directions are degrees true, "coming from".

use serde::Deserialize;

/// One buoy reading of the swell part of the spectrum.
#[derive(Debug, Clone, PartialEq)]
pub struct SwellReading {
    pub station: String,
    /// UTC timestamp as "YYYY-MM-DD HH:MM".
    pub observed_at: String,
    /// Swell height, metres.
    pub height_m: Option<f64>,
    /// Swell period, seconds.
    pub period_s: Option<f64>,
    /// Swell direction, degrees true.
    pub direction_deg: Option<f64>,
}

/// Converts a 16-point compass label (e.g. "WNW") to degrees true.
pub fn compass_to_deg(label: &str) -> Option<f64> {
    const POINTS: [&str; 16] = [
        "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW",
        "NW", "NNW",
    ];
    POINTS
        .iter()
        .position(|p| p.eq_ignore_ascii_case(label))
        .map(|i| i as f64 * 22.5)
}

/// True if `deg` falls inside the window from `min` to `max`, walking clockwise.
/// Handles windows that cross north (e.g. 330 to 20).
pub fn in_window(deg: f64, min: f64, max: f64) -> bool {
    let d = deg.rem_euclid(360.0);
    if min <= max {
        d >= min && d <= max
    } else {
        d >= min || d <= max
    }
}

/// Rules for one spot, loaded from `config/spots.toml`.
#[derive(Debug, Clone, Deserialize)]
pub struct SpotRules {
    pub name: String,
    /// Buoy at the Strait entrance.
    pub outer_station: String,
    /// Buoy inside the Strait, nearest the spot.
    pub inner_station: String,
    pub swell_dir_min_deg: f64,
    pub swell_dir_max_deg: f64,
    pub min_period_s: f64,
    pub min_inner_height_m: f64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Call {
    Go,
    Maybe,
    No,
}

#[derive(Debug, Clone)]
pub struct Verdict {
    pub call: Call,
    pub reasons: Vec<String>,
}

/// Rule-based call. Missing data never produces Go.
pub fn evaluate(rules: &SpotRules, outer: &SwellReading, inner: &SwellReading) -> Verdict {
    let mut reasons = Vec::new();

    let dir_ok = match outer.direction_deg {
        Some(d) if in_window(d, rules.swell_dir_min_deg, rules.swell_dir_max_deg) => {
            reasons.push(format!(
                "swell from {d:.0}° at {} is in the window",
                outer.station
            ));
            true
        }
        Some(d) => {
            reasons.push(format!(
                "swell from {d:.0}° at {} is outside {:.0}–{:.0}°",
                outer.station, rules.swell_dir_min_deg, rules.swell_dir_max_deg
            ));
            false
        }
        None => {
            reasons.push(format!("no swell direction at {}", outer.station));
            false
        }
    };

    let period_ok = match outer.period_s {
        Some(p) if p >= rules.min_period_s => {
            reasons.push(format!("period {p:.0} s is long enough"));
            true
        }
        Some(p) => {
            reasons.push(format!(
                "period {p:.0} s is under {:.0} s",
                rules.min_period_s
            ));
            false
        }
        None => {
            reasons.push(format!("no swell period at {}", outer.station));
            false
        }
    };

    let inner_ok = match inner.height_m {
        Some(h) if h >= rules.min_inner_height_m => {
            reasons.push(format!(
                "{} shows {:.1} ft of swell",
                inner.station,
                h * 3.281
            ));
            true
        }
        Some(h) => {
            reasons.push(format!(
                "{} shows only {:.1} ft of swell",
                inner.station,
                h * 3.281
            ));
            false
        }
        None => {
            reasons.push(format!("no swell height at {}", inner.station));
            false
        }
    };

    let call = match (dir_ok && period_ok, inner_ok) {
        (true, true) => Call::Go,
        (true, false) => Call::Maybe, // right swell at the mouth, not inside yet
        _ => Call::No,
    };
    Verdict { call, reasons }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rules() -> SpotRules {
        SpotRules {
            name: "Crescent".into(),
            outer_station: "46087".into(),
            inner_station: "46267".into(),
            swell_dir_min_deg: 270.0,
            swell_dir_max_deg: 315.0,
            min_period_s: 12.0,
            min_inner_height_m: 0.5,
        }
    }

    fn reading(station: &str, h: f64, p: f64, d: f64) -> SwellReading {
        SwellReading {
            station: station.into(),
            observed_at: "2026-12-16 05:40".into(),
            height_m: Some(h),
            period_s: Some(p),
            direction_deg: Some(d),
        }
    }

    #[test]
    fn compass_points() {
        assert_eq!(compass_to_deg("W"), Some(270.0));
        assert_eq!(compass_to_deg("WNW"), Some(292.5));
        assert_eq!(compass_to_deg("nnw"), Some(337.5));
        assert_eq!(compass_to_deg("MM"), None);
    }

    #[test]
    fn window_wraps_north() {
        assert!(in_window(350.0, 330.0, 20.0));
        assert!(in_window(10.0, 330.0, 20.0));
        assert!(!in_window(180.0, 330.0, 20.0));
    }

    #[test]
    fn go_when_everything_lines_up() {
        let v = evaluate(
            &rules(),
            &reading("46087", 2.5, 14.0, 285.0),
            &reading("46267", 0.8, 14.0, 290.0),
        );
        assert_eq!(v.call, Call::Go);
    }

    #[test]
    fn southwest_swell_is_blocked() {
        let v = evaluate(
            &rules(),
            &reading("46087", 3.0, 15.0, 240.0),
            &reading("46267", 0.8, 15.0, 290.0),
        );
        assert_eq!(v.call, Call::No);
    }

    #[test]
    fn maybe_when_swell_not_inside_yet() {
        let v = evaluate(
            &rules(),
            &reading("46087", 2.5, 14.0, 285.0),
            &reading("46267", 0.2, 14.0, 290.0),
        );
        assert_eq!(v.call, Call::Maybe);
    }

    #[test]
    fn missing_data_never_goes() {
        let mut outer = reading("46087", 2.5, 14.0, 285.0);
        outer.direction_deg = None;
        let v = evaluate(&rules(), &outer, &reading("46267", 0.8, 14.0, 290.0));
        assert_eq!(v.call, Call::No);
    }
}
