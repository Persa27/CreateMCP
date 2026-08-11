"""Product-independent immutable resource snapshots."""

from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict

from guard_core.canonical import canonical_json
from guard_core.models import NormalizedResource
from guard_core.signature import compute_sha256


class Snapshot(BaseModel):
    """An immutable point-in-time collection of normalised resources."""

    model_config = ConfigDict(frozen=True)

    id: str
    captured_at: datetime
    schema_version: str
    label: str
    resources: list[NormalizedResource]
    content_hash: str
    completeness: Literal["complete", "incomplete"]


def capture(
    resources: list[NormalizedResource],
    label: str,
    captured_at: datetime,
    completeness: Literal["complete", "incomplete"],
) -> Snapshot:
    """Capture normalised resources with a canonical SHA-256 content hash."""
    canonical_resources = canonical_json([resource.model_dump(mode="json") for resource in resources])
    content_hash = f"sha256:{compute_sha256(canonical_resources.encode('utf-8'))}"
    return Snapshot(
        id=str(uuid4()),
        captured_at=captured_at,
        schema_version="1.0.0",
        label=label,
        resources=resources,
        content_hash=content_hash,
        completeness=completeness,
    )
