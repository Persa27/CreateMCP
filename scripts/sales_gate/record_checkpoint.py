"""Record an explicit human approval without storing provider details or secrets."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path


def record_checkpoint(scope: str, output: Path, *, approved_at: datetime | None = None) -> None:
    """Exclusively create a checkpoint with a scope and an RFC3339 UTC timestamp."""

    if not scope:
        raise ValueError("scope must not be empty")
    timestamp = approved_at or datetime.now(UTC)
    if timestamp.utcoffset() != UTC.utcoffset(timestamp):
        raise ValueError("approved_at must be UTC")
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {"scope": scope, "approved_at": timestamp.isoformat().replace("+00:00", "Z")}
    with output.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, sort_keys=True)
        handle.write("\n")


def main() -> None:
    """Run the manual checkpoint writer."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record_checkpoint(args.scope, args.output)


if __name__ == "__main__":
    main()
