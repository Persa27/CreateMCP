#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --all-packages --all-groups --locked
uv run pytest -q
