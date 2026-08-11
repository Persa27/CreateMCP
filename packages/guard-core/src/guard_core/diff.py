"""Pure, redaction-safe comparisons between immutable snapshots."""

import re
from typing import Any, cast

from pydantic import BaseModel, ConfigDict

from guard_core.snapshot import Snapshot, content_hash_for_resources


class Diff(BaseModel):
    """The resource-level changes between two snapshots."""

    model_config = ConfigDict(frozen=True)

    from_snapshot_id: str
    to_snapshot_id: str
    added: list["ResourceRef"]
    changed: list["ResourceRef"]
    removed: list["ResourceRef"]
    details_before: dict[str, Any]
    details_after: dict[str, Any]


class ResourceRef(BaseModel):
    """A stable public reference that retains both parts of a resource identity."""

    model_config = ConfigDict(frozen=True)

    resource_kind: str
    resource_id: str


_PUBLIC_PAYLOAD_KEYS = frozenset(
    {
        "enabled",
        "grace_seconds",
        "id",
        "kind",
        "last_ping_at",
        "name",
        "owner",
        "parse_status",
        "schedule",
        "scope",
        "source",
        "status",
        "tags",
    }
)
_URL_USERINFO = re.compile(r"(?P<scheme>https?://)[^\s/@]+@", re.IGNORECASE)
_SECRET_ARGUMENT = re.compile(
    r"(?P<flag>--?(?:api[_-]?key|credential|password|secret|token)\b)(?:\s+|=)[^\s,;]+",
    re.IGNORECASE,
)
_BEARER_VALUE = re.compile(r"\bBearer\s+[^\s,;]+", re.IGNORECASE)
_ENV_ASSIGNMENT = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\s*=\s*[^\s,;]+")
_SECRET_LABEL = re.compile(
    r"\b(?:api[_-]?key|credential|leak|password|secret|token)[-_][A-Za-z0-9_-]+\b",
    re.IGNORECASE,
)


def _redact_string(value: str) -> str:
    """Mask credential-bearing syntax that could survive a public safe field."""
    value = _URL_USERINFO.sub(r"\g<scheme>[REDACTED]@", value)
    value = _SECRET_ARGUMENT.sub(r"\g<flag>=[REDACTED]", value)
    value = _BEARER_VALUE.sub("Bearer [REDACTED]", value)
    value = _ENV_ASSIGNMENT.sub("[REDACTED]", value)
    return _SECRET_LABEL.sub("[REDACTED]", value)


def _public_label(value: str) -> str:
    """Return a secret-safe representation for every public label or identifier."""
    return _redact_string(value)


def _redact(value: Any) -> Any:
    """Copy JSON-shaped safe values while masking secret-bearing string syntax."""
    if isinstance(value, dict):
        return {item_key: _redact(item_value) for item_key, item_value in value.items()}
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, tuple):
        return [_redact(item) for item in value]
    if isinstance(value, str):
        return _redact_string(value)
    return value


def _public_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Project an adapter payload onto fields allowed in public diff details."""
    return {key: _redact(payload[key]) for key in sorted(_PUBLIC_PAYLOAD_KEYS & payload.keys())}


def _details(snapshot: Snapshot) -> dict[str, Any]:
    """Return a redacted, serialization-ready snapshot representation."""
    return cast(
        dict[str, Any],
        {
            "id": _public_label(snapshot.id),
            "captured_at": snapshot.captured_at.isoformat(),
            "schema_version": snapshot.schema_version,
            "label": _public_label(snapshot.label),
            "resources": [
                {
                    "resource_kind": _public_label(resource.resource_kind),
                    "resource_id": _public_label(resource.resource_id),
                    "payload": _public_payload(resource.payload),
                }
                for resource in snapshot.resources
            ],
            "content_hash": snapshot.content_hash,
            "completeness": snapshot.completeness,
        },
    )


def compare(before: Snapshot, after: Snapshot) -> Diff:
    """Compare snapshot resources by their kind and ID, returning sorted display IDs."""
    before_hash = content_hash_for_resources(before.resources)
    after_hash = content_hash_for_resources(after.resources)
    if before.content_hash != before_hash or after.content_hash != after_hash:
        raise ValueError("snapshot content_hash does not match resources")
    if before_hash == after_hash:
        return Diff(
            from_snapshot_id=_public_label(before.id),
            to_snapshot_id=_public_label(after.id),
            added=[],
            changed=[],
            removed=[],
            details_before=_details(before),
            details_after=_details(after),
        )

    before_resources = {(resource.resource_kind, resource.resource_id): resource for resource in before.resources}
    after_resources = {(resource.resource_kind, resource.resource_id): resource for resource in after.resources}
    before_keys = set(before_resources)
    after_keys = set(after_resources)

    added = [
        ResourceRef(resource_kind=_public_label(kind), resource_id=_public_label(resource_id))
        for kind, resource_id in sorted(after_keys - before_keys)
    ]
    removed = [
        ResourceRef(resource_kind=_public_label(kind), resource_id=_public_label(resource_id))
        for kind, resource_id in sorted(before_keys - after_keys)
    ]
    changed = sorted(
        [
            ResourceRef(resource_kind=_public_label(resource_kind), resource_id=_public_label(resource_id))
            for resource_kind, resource_id in before_keys & after_keys
            if before_resources[(resource_kind, resource_id)].model_dump(mode="json")
            != after_resources[(resource_kind, resource_id)].model_dump(mode="json")
        ],
        key=lambda resource: (resource.resource_kind, resource.resource_id),
    )

    return Diff(
        from_snapshot_id=_public_label(before.id),
        to_snapshot_id=_public_label(after.id),
        added=added,
        changed=changed,
        removed=removed,
        details_before=_details(before),
        details_after=_details(after),
    )
