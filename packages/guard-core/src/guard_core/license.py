"""Entitlement predicates independent of any license transport or storage."""

from datetime import datetime

from guard_core.entitlement import EntitlementPayload


def is_unexpired_pro(payload: EntitlementPayload, now: datetime) -> bool:
    """Return whether a verified payload currently grants Pro."""
    return payload.tier == "pro" and (payload.expires_at is None or payload.expires_at > now)
