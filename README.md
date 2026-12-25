# crescent-surf-forecast

A Strait-specific surf forecast for Crescent Beach on the Strait of Juan de Fuca.

**Hypothesis:** a model that learns how swell changes between NOAA buoy 46087
(Strait entrance) and 46267 (inside the Strait) forecasts surf more accurately
than ocean-tuned models.

## Layout

| Path | What lives there |
| --- | --- |
| `crates/` | Rust forecaster: data feeds, rules, models in production, `surf` CLI |
| `research/` | Python: download, clean, train and evaluate models |
| `data/` | Local data, never committed (`raw/` → `interim/` → `processed/`) |
| `results/` | Committed outputs: leaderboard, figures, short write-ups |
| `models/` | Committed fitted model parameters (small JSON) |
| `web/` | Next.js frontend |
| `config/` | Spot rules and the active model version |
| `docs/decisions/` | Architecture decision records |

## Setup

Tool versions are pinned in `mise.toml`.

```sh
mise install     # Rust, Python, Node, uv, pnpm, just
just --list      # every project command
```

Or open the repo in GitHub Codespaces (or a VS Code dev container): `.devcontainer/`
installs the same versions, so `just test` works as soon as it opens.

## Status

Pre-MVP. See `AGENTS.md` for scope and rules.
