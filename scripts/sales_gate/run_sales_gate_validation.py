"""Aggregate three locally captured sales observations into one decision."""

import argparse
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from scripts.sales_gate.validate_sales_gate import (
    ObservedSalesGateInput,
    validate_sales_gate_batch,
    validate_sales_gate_input,
)


def run_sales_gate_validation(
    input_paths: Sequence[Path], output_path: Path, evaluated_at: datetime
) -> None:
    """Read sanitized observations and exclusively write their derived decision."""

    runs = [_read_run(path) for path in input_paths]
    decision = validate_sales_gate_batch(runs, evaluated_at)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("x", encoding="utf-8") as handle:
        json.dump(decision.model_dump(mode="json"), handle, sort_keys=True)
        handle.write("\n")


def _read_run(path: Path) -> ObservedSalesGateInput:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"sales observation must be a JSON object: {path.name}")
    return validate_sales_gate_input(data)


def main() -> None:
    """Run the local sales gate from three input JSON files."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", action="append", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--evaluated-at", type=datetime.fromisoformat)
    args = parser.parse_args()
    run_sales_gate_validation(args.input, args.output, args.evaluated_at or datetime.now(UTC))


if __name__ == "__main__":
    main()
