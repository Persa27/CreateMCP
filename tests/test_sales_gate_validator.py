from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from scripts.sales_gate.calculate_effective_rate import calculate_effective_deduction_rate
from scripts.sales_gate.check_manual_actions import check_operator_manual_actions
from scripts.sales_gate.validate_sales_gate import (
    Deductions,
    EntitlementLifecycle,
    LifecycleEvent,
    ObservedSalesGateInput,
    validate_sales_gate_batch,
    validate_sales_gate_input,
)


def valid_run(*, offset: int = 0, manual_actions: int = 0, platform_fee: str = "1.00") -> ObservedSalesGateInput:
    started = datetime(2026, 8, 13, 0, 0, tzinfo=UTC) + timedelta(minutes=offset)
    event = LifecycleEvent(success=True, occurred_at=started + timedelta(seconds=10))
    return ObservedSalesGateInput(
        channel="lemon-squeezy",
        run_id=uuid4(),
        checkout_started_at=started,
        license_visible_at=started + timedelta(seconds=30),
        gross_usd=Decimal("15.00"),
        deductions=Deductions(
            sales_tax_vat=Decimal("0"),
            platform_fee=Decimal(platform_fee),
            payment_processing_fee=Decimal("0.25"),
            currency_conversion_fee=Decimal("0"),
        ),
        operator_manual_actions=manual_actions,
        entitlement_lifecycle=EntitlementLifecycle(
            activated=event,
            offline_cached=event,
            deactivated=event,
            refund_revoked=event,
        ),
        observed_at=started + timedelta(minutes=1),
    )


def test_rejects_non_utc_timestamp() -> None:
    raw = valid_run().model_dump()
    raw["checkout_started_at"] = datetime(2026, 8, 13, 9, 0, tzinfo=UTC).astimezone(
        timezone(timedelta(hours=9))
    )

    with pytest.raises(ValidationError, match="UTC timestamp"):
        ObservedSalesGateInput.model_validate(raw)


def test_validate_sales_gate_input_parses_sanitized_mapping() -> None:
    parsed = validate_sales_gate_input(valid_run().model_dump(mode="json"))

    assert isinstance(parsed, ObservedSalesGateInput)


def test_rejects_each_negative_deduction_even_when_total_is_positive() -> None:
    raw = valid_run().model_dump()
    raw["deductions"]["sales_tax_vat"] = Decimal("-1.00")

    with pytest.raises(ValidationError, match="deductions non-negative"):
        ObservedSalesGateInput.model_validate(raw)


def test_batch_selects_three_clean_runs() -> None:
    runs = [valid_run(offset=index) for index in range(3)]

    decision = validate_sales_gate_batch(runs, datetime(2026, 8, 13, 1, 0, tzinfo=UTC))

    assert decision.passed is True
    assert decision.decision == "selected"
    assert decision.max_duration_seconds == 30
    assert decision.total_manual_actions == 0


def test_batch_fails_when_manual_action_or_fee_cap_is_exceeded() -> None:
    runs = [valid_run(offset=index) for index in range(2)] + [
        valid_run(offset=2, manual_actions=1, platform_fee="3.00")
    ]

    decision = validate_sales_gate_batch(runs, datetime(2026, 8, 13, 1, 0, tzinfo=UTC))

    assert decision.passed is False
    assert decision.decision == "failed"


def test_batch_fails_when_combined_deduction_rate_exceeds_cap() -> None:
    runs = [valid_run(offset=index, platform_fee="3.00") for index in range(3)]

    decision = validate_sales_gate_batch(runs, datetime(2026, 8, 13, 1, 0, tzinfo=UTC))

    assert decision.effective_deduction_rate > 0.15
    assert decision.passed is False


def test_rate_and_manual_action_helpers_enforce_gate_values() -> None:
    assert calculate_effective_deduction_rate(Decimal("15"), Decimal("2.25")) == 0.15
    assert check_operator_manual_actions(0) is True
    assert check_operator_manual_actions(1) is False


def test_batch_requires_exactly_three_unique_runs() -> None:
    run = valid_run()

    with pytest.raises(ValueError, match="exactly three unique runs"):
        validate_sales_gate_batch([run, run, valid_run()], datetime(2026, 8, 13, 1, 0, tzinfo=UTC))
