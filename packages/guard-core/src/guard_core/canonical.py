"""Stable serialisation used by snapshots, hashes, and comparisons."""

import json
from typing import Any


def canonical_json(obj: Any) -> str:
    """Return compact JSON with deterministic object-key ordering."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
