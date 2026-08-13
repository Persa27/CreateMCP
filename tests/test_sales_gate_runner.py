import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from scripts.sales_gate.run_sales_gate_validation import run_sales_gate_validation


def _run_payload(offset: int) -> dict[str, object]:
    started = datetime(2026, 8, 14, tzinfo=UTC) + timedelta(minutes=offset)
    event = {"success": True, "occurred_at": (started + timedelta(seconds=5)).isoformat()}
    return {
        "channel": "lemon-squeezy",
        "run_id": str(uuid4()),
        "checkout_started_at": started.isoformat(),
        "license_visible_at": (started + timedelta(seconds=30)).isoformat(),
        "gross_usd": str(Decimal("15.00")),
        "deductions": {
            "sales_tax_vat": "0",
            "platform_fee": "1.00",
            "payment_processing_fee": "0.25",
            "currency_conversion_fee": "0",
        },
        "operator_manual_actions": 0,
        "entitlement_lifecycle": {
            "activated": event,
            "offline_cached": event,
            "deactivated": event,
            "refund_revoked": event,
        },
        "observed_at": (started + timedelta(minutes=1)).isoformat(),
    }


def test_runner_writes_only_derived_decision_for_three_sanitized_runs(tmp_path: Path) -> None:
    inputs: list[Path] = []
    for offset in range(3):
        path = tmp_path / f"run-{offset + 1:03}.json"
        path.write_text(json.dumps(_run_payload(offset)), encoding="utf-8")
        inputs.append(path)
    output = tmp_path / "decision.json"

    run_sales_gate_validation(inputs, output, datetime(2026, 8, 14, 1, 0, tzinfo=UTC))

    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["passed"] is True
    assert saved["decision"] == "selected"
