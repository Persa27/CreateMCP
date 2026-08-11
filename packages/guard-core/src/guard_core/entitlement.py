"""Immutable entitlement payloads shared by license boundaries."""

import json
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class EntitlementPayload(BaseModel):
    """A signed record of the customer's current entitlement."""

    tier: Literal["free", "pro"]
    license_id_hash: str
    expires_at: datetime | None
    validated_at: datetime | None
    offline_grace_until: datetime | None
    signature: str | None

    model_config = ConfigDict(frozen=True)


def canonical_entitlement_bytes(payload: EntitlementPayload) -> bytes:
    """Serialize an entitlement deterministically, excluding its signature."""
    data = payload.model_dump(mode="json", exclude={"signature"})
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
