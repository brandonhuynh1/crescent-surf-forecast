# Agent and contributor guide

## Purpose

Forecast surf at Crescent Beach by learning how swell changes inside the Strait
of Juan de Fuca. The MVP answers one question: does swell at buoy 46087 predict
swell at 46267, and does the 270° rule hold?

## Scope

- Work only on the current milestone. New ideas become GitHub issues labelled
  `parking-lot` with no milestone, not code.
- Track all tasks in GitHub Issues, not in docs or TODO files. Split unclear
  research into small `research` issues that each answer one question.
- Milestones: v0.1 archive data, v0.2 answer the question with a baseline model,
  v0.3 ship an hourly forecast with a scorecard.

## Layout

- `crates/`: Rust. `core` (types, rules), `sources` (one module per feed),
  `cli` (the `surf` binary).
- `research/`: Python package `surf_research`. Logic lives in `src/`;
  notebooks are for exploration only.
- `data/raw/`: files exactly as downloaded. `data/interim/`: parsed per
  station. `data/processed/`: analysis-ready tables.
- `results/`, `models/`: committed outputs.
- `config/`: spot rules and the active model.
- `web/`: Next.js frontend.

## Commands

Use `just` from the repo root. `just --list` shows everything.

## Rules

- Directions are degrees true, "coming from". Times are UTC. Units are metric
  internally; convert to feet only for display.
- Never edit files in `data/raw/`. Never commit anything under `data/`.
- Every model implements the shared model interface and is scored by the same
  evaluation harness against persistence.
- Split train and test data by time, never randomly.
- No scraping or reverse engineering of Surfline or other services whose terms
  forbid it. Use public NOAA, CDIP, ECCC and ECMWF data.
- Secrets live in gitignored `.env` files or CI secrets, never in code.
- Keep changes small and focused. No speculative abstractions, no commented-out
  code, no comments that restate the code.

## Definition of done

- `just test` passes and lint is clean.
- New behaviour has a test.
- If model scores changed, `results/` has an updated leaderboard and a short note.
