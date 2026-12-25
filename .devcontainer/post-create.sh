#!/usr/bin/env bash
# Finishes the toolchain pinned in mise.toml and rust-toolchain.toml.
set -euo pipefail

pipx install uv
pipx install rust-just

# Installs the Rust version from rust-toolchain.toml, then prefetches crates.
cargo --version
cargo fetch

(cd research && uv sync)

just --list
