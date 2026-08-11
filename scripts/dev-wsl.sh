#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Prevent WSL path translation; run only from the ext4 filesystem.
if [[ "$PWD" == /mnt/* ]]; then
  echo "ERROR: must run inside WSL filesystem, not /mnt" >&2
  exit 2
fi
uv sync --all-packages --all-groups --locked
uv run pytest -q
