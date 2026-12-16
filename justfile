# Project commands. Run `just --list` to see them all.

default:
    @just --list

# Run every test suite that exists
test:
    if [ -f Cargo.toml ]; then cargo test --all; fi
    if [ -d research/src ]; then cd research && uv run pytest -q; fi

# Format and lint
lint:
    if [ -f Cargo.toml ]; then cargo fmt --all --check && cargo clippy --all-targets -- -D warnings; fi
    if [ -d research/src ]; then cd research && uv run ruff check . && uv run ruff format --check .; fi
