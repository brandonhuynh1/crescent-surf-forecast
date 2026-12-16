# 1. One repository for research, forecaster and frontend

Date: 2026-12-15

## Decision

Keep the Python research code, the Rust forecaster, the frontend and shared config in one repository.

## Why

One developer; all parts share config, data shapes and CI. A single repo keeps them in step.
Each part keeps its own pinned toolchain and lockfile (`rust-toolchain.toml`, `uv.lock`, the web
lockfile) so dependencies never conflict.

## Revisit when

A part needs its own release cycle or a separate team owns it.
