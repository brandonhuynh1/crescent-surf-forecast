use std::collections::{BTreeMap, BTreeSet};

use anyhow::{anyhow, bail, Context, Result};
use clap::{Parser, Subcommand};
use serde::Deserialize;
use surf_core::{evaluate, Call, SpotRules, Verdict};
use surf_sources::archive::{Archive, Outcome};
use surf_sources::ndbc;

#[derive(Parser)]
#[command(name = "surf", about = "Strait of Juan de Fuca surf checks")]
struct Cli {
    /// Path to the spot config.
    #[arg(long, default_value = "config/spots.toml")]
    config: String,
    #[command(subcommand)]
    cmd: Cmd,
}

#[derive(Subcommand)]
enum Cmd {
    /// Read the buoys, make a go / maybe / no call, and optionally notify.
    Check {
        /// Spot key in the config file.
        #[arg(long, default_value = "crescent")]
        spot: String,
        /// Send a push notification through ntfy (topic from NTFY_TOPIC).
        #[arg(long)]
        notify: bool,
        /// Also notify on Maybe, not just Go.
        #[arg(long)]
        notify_maybe: bool,
    },
    /// Download raw files for every configured station into the archive.
    Archive {
        /// Archive directory.
        #[arg(long, default_value = "data/raw")]
        out: String,
    },
}

#[derive(Deserialize)]
struct Config {
    spots: BTreeMap<String, SpotRules>,
}

fn main() -> Result<()> {
    let cli = Cli::parse();
    let text =
        std::fs::read_to_string(&cli.config).with_context(|| format!("reading {}", cli.config))?;
    let config: Config = toml::from_str(&text).context("parsing spot config")?;

    match cli.cmd {
        Cmd::Check {
            spot,
            notify,
            notify_maybe,
        } => {
            let rules = config
                .spots
                .get(&spot)
                .ok_or_else(|| anyhow!("no spot {spot:?} in {}", cli.config))?;
            let outer = surf_sources::ndbc::fetch_latest(&rules.outer_station)?;
            let inner = surf_sources::ndbc::fetch_latest(&rules.inner_station)?;
            let verdict = evaluate(rules, &outer, &inner);
            let message = render(rules, &verdict, &outer.observed_at);
            println!("{message}");

            let should_notify = match verdict.call {
                Call::Go => true,
                Call::Maybe => notify_maybe,
                Call::No => false,
            };
            if notify && should_notify {
                send_ntfy(&title(rules, verdict.call), &message)?;
            }
        }
        Cmd::Archive { out } => archive(&config, &out)?,
    }
    Ok(())
}

fn archive(config: &Config, out: &str) -> Result<()> {
    let stations: BTreeSet<&str> = config
        .spots
        .values()
        .flat_map(|s| [s.outer_station.as_str(), s.inner_station.as_str()])
        .collect();
    let mut archive = Archive::open(out)?;
    let mut failed = 0;
    for station in stations {
        let name = format!("{station}.spec");
        let url = ndbc::spec_url(station);
        match ndbc::fetch_raw(station)
            .and_then(|bytes| archive.store("ndbc", station, &name, &url, &bytes))
        {
            Ok(Outcome::Saved(path)) => println!("saved {}", path.display()),
            Ok(Outcome::Skipped) => println!("skipped {station}: already archived"),
            Err(e) => {
                eprintln!("{station}: {e:#}");
                failed += 1;
            }
        }
    }
    if failed > 0 {
        bail!("{failed} station(s) failed");
    }
    Ok(())
}

fn title(rules: &SpotRules, call: Call) -> String {
    match call {
        Call::Go => format!("{}: GO", rules.name),
        Call::Maybe => format!("{}: maybe", rules.name),
        Call::No => format!("{}: no", rules.name),
    }
}

fn render(rules: &SpotRules, v: &Verdict, observed_at: &str) -> String {
    let mut out = format!("{} (buoys at {observed_at} UTC)\n", title(rules, v.call));
    for r in &v.reasons {
        out.push_str("- ");
        out.push_str(r);
        out.push('\n');
    }
    out
}

fn send_ntfy(title: &str, body: &str) -> Result<()> {
    let topic = std::env::var("NTFY_TOPIC").context("NTFY_TOPIC is not set")?;
    ureq::post(&format!("https://ntfy.sh/{topic}"))
        .set("Title", title)
        .set("Tags", "ocean")
        .send_string(body)
        .context("sending ntfy notification")?;
    Ok(())
}
