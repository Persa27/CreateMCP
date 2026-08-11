"""Pure, redaction-safe comparisons between immutable snapshots."""

import re
from typing import Any, cast

from pydantic import BaseModel, ConfigDict

from guard_core.snapshot import Snapshot


class Diff(BaseModel):
    """The resource-level changes between two snapshots."""

    model_config = ConfigDict(frozen=True)

    from_snapshot_id: str
    to_snapshot_id: str
    added: list[str]
    changed: list[str]
    removed: list[str]
    details_before: dict[str, Any]
    details_after: dict[str, Any]


_SENSITIVE_KEY = re.compile(r"(?:api[_-]?key|credential|password|secret|token)", re.IGNORECASE)
_SENSITIVE_VALUE = re.compile(
    r"(?P<prefix>(?:--)?(?:api[_-]?key|password|secret|token)\s*=\s*)[^\s,;]+",
    re.IGNORECASE,
)


def _redact(value: Any, key: str | None = None) -> Any:
    """Copy JSON-shaped data while replacing recognised credentials with a marker."""
    if key is not None and _SENSITIVE_KEY.search(key):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {item_key: _redact(item_value, item_key) for item_key, item_value in value.items()}
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, tuple):
        return [_redact(item) for item in value]
    if isinstance(value, str):
        return _SENSITIVE_VALUE.sub(r"\g<prefix>[REDACTED]", value)
    return value


def _details(snapshot: Snapshot) -> dict[str, Any]:
    """Return a redacted, serialization-ready snapshot representation."""
    return cast(dict[str, Any], _redact(snapshot.model_dump(mode="json")))


def compare(before: Snapshot, after: Snapshot) -> Diff:
    """Compare snapshot resources by their kind and ID, returning sorted display IDs."""
    before_resources = {(resource.resource_kind, resource.resource_id): resource for resource in before.resources}
    after_resources = {(resource.resource_kind, resource.resource_id): resource for resource in after.resources}
    before_keys = set(before_resources)
    after_keys = set(after_resources)

    added = sorted(resource_id for _, resource_id in after_keys - before_keys)
    removed = sorted(resource_id for _, resource_id in before_keys - after_keys)
    changed = sorted(
        resource_id
        for resource_kind, resource_id in before_keys & after_keys
        if before_resources[(resource_kind, resource_id)].model_dump(mode="json")
        != after_resources[(resource_kind, resource_id)].model_dump(mode="json")
    )

    return Diff(
        from_snapshot_id=before.id,
        to_snapshot_id=after.id,
        added=added,
        changed=changed,
        removed=removed,
        details_before=_details(before),
        details_after=_details(after),
    )
