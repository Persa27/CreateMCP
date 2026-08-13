"""Validate locally captured sales-channel observations."""

from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from scripts.sales_gate.calculate_effective_rate import calculate_effective_deduction_rate
from scripts.sales_gate.check_manual_actions import check_operator_manual_actions


class LifecycleEvent(BaseModel):
    """One observed entitlement lifecycle event."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    success: bool
    occurred_at: datetime | None

    @model_validator(mode="after")
    def successful_event_requires_time(self) -> "LifecycleEvent":
        if self.success and self.occurred_at is None:
            raise ValueError("successful lifecycle event requires occurred_at")
        return self


class Deductions(BaseModel):
    """Observed deductions from a sales run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    sales_tax_vat: Decimal
    platform_fee: Decimal
    payment_processing_fee: Decimal
    currency_conversion_fee: Decimal
    refunds: Decimal = Decimal("0")
    chargebacks: Decimal = Decimal("0")

    def total(self) -> Decimal:
        return sum(self.model_dump().values(), Decimal("0"))


class EntitlementLifecycle(BaseModel):
    """Required observed state changes for a purchased entitlement."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    activated: LifecycleEvent
    offline_cached: LifecycleEvent
    deactivated: LifecycleEvent
    refund_revoked: LifecycleEvent

    def is_complete(self) -> bool:
        return all(
            event.success
            for event in (self.activated, self.offline_cached, self.deactivated, self.refund_revoked)
        )


class ObservedSalesGateInput(BaseModel):
    """Sanitized evidence for one provider checkout run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    channel: Literal["lemon-squeezy", "mcpize"]
    run_id: UUID
    checkout_started_at: datetime
    license_visible_at: datetime
    gross_usd: Decimal
    deductions: Deductions
    operator_manual_actions: int
    entitlement_lifecycle: EntitlementLifecycle
    observed_at: datetime

    @field_validator("checkout_started_at", "license_visible_at", "observed_at")
    @classmethod
    def utc_only(cls, value: datetime) -> datetime:
        if value.utcoffset() != UTC.utcoffset(value):
            raise ValueError("UTC timestamp required")
        return value

    @field_validator("run_id")
    @classmethod
    def uuid4_only(cls, value: UUID) -> UUID:
        if value.version != 4:
            raise ValueError("run_id must be UUID v4")
        return value

    @model_validator(mode="after")
    def valid_observation(self) -> "ObservedSalesGateInput":
        if self.gross_usd <= 0 or any(value < 0 for value in self.deductions.model_dump().values()):
            raise ValueError("gross must be positive and deductions non-negative")
        if self.license_visible_at < self.checkout_started_at or self.observed_at < self.license_visible_at:
            raise ValueError("timestamp order is invalid")
        if self.operator_manual_actions < 0:
            raise ValueError("operator_manual_actions must be non-negative")
        return self


class SalesGateRunResult(BaseModel):
    """Decision-relevant measurements for one observed run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: UUID
    duration_seconds: int
    gross_usd: Decimal
    total_deductions: Decimal
    effective_deduction_rate: float
    operator_manual_actions: int
    entitlement_ok: bool


class SalesGateDecision(BaseModel):
    """Local decision for exactly three observations from one channel."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    channel: Literal["lemon-squeezy", "mcpize"]
    runs: list[SalesGateRunResult]
    effective_deduction_rate: float
    max_duration_seconds: int
    total_manual_actions: int
    passed: bool
    decision: Literal["selected", "failed"]
    evaluated_at: datetime


def validate_sales_gate_input(data: Mapping[str, Any]) -> ObservedSalesGateInput:
    """Parse one sanitized, locally captured sales observation."""

    return ObservedSalesGateInput.model_validate(data)


def validate_sales_gate_batch(runs: list[ObservedSalesGateInput], evaluated_at: datetime) -> SalesGateDecision:
    """Apply the three-run, five-minute, 15-percent, zero-touch sales gate."""

    if len(runs) != 3 or len({run.run_id for run in runs}) != 3:
        raise ValueError("exactly three unique runs required")
    if len({run.channel for run in runs}) != 1:
        raise ValueError("all runs must use one channel")
    if evaluated_at.utcoffset() != UTC.utcoffset(evaluated_at):
        raise ValueError("UTC timestamp required")

    measured = [_measure(run) for run in runs]
    gross = sum((run.gross_usd for run in runs), Decimal("0"))
    deductions = sum((item.total_deductions for item in measured), Decimal("0"))
    rate = calculate_effective_deduction_rate(gross, deductions)
    max_duration = max(item.duration_seconds for item in measured)
    total_actions = sum(item.operator_manual_actions for item in measured)
    passed = (
        rate <= 0.15
        and max_duration <= 300
        and check_operator_manual_actions(total_actions)
        and all(item.entitlement_ok for item in measured)
    )
    return SalesGateDecision(
        channel=runs[0].channel,
        runs=measured,
        effective_deduction_rate=rate,
        max_duration_seconds=max_duration,
        total_manual_actions=total_actions,
        passed=passed,
        decision="selected" if passed else "failed",
        evaluated_at=evaluated_at,
    )


def _measure(run: ObservedSalesGateInput) -> SalesGateRunResult:
    duration = int((run.license_visible_at - run.checkout_started_at).total_seconds())
    total = run.deductions.total()
    return SalesGateRunResult(
        run_id=run.run_id,
        duration_seconds=duration,
        gross_usd=run.gross_usd,
        total_deductions=total,
        effective_deduction_rate=calculate_effective_deduction_rate(run.gross_usd, total),
        operator_manual_actions=run.operator_manual_actions,
        entitlement_ok=run.entitlement_lifecycle.is_complete(),
    )
