"""Calculate the effective deduction rate for sanitized sales observations."""

from decimal import Decimal


def calculate_effective_deduction_rate(gross_usd: Decimal, deductions_usd: Decimal) -> float:
    """Return deductions divided by gross revenue, rejecting invalid amounts."""

    if gross_usd <= 0:
        raise ValueError("gross_usd must be positive")
    if deductions_usd < 0:
        raise ValueError("deductions_usd must be non-negative")
    return float(deductions_usd / gross_usd)
