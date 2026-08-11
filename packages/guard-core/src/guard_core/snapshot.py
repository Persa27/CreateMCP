"""Product-independent immutable resource snapshots."""

from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, model_validator

from guard_core.canonical import canonical_json
from guard_core.models import NormalizedResource
from guard_core.signature import compute_sha256


class FrozenDict(dict[str, object]):
    """A recursively frozen JSON object that still serialises as a mapping."""

    def _immutable(self, *_: object, **__: object) -> None:
        raise TypeError("snapshot payload is immutable")

    __delitem__ = _immutable
    __ior__ = _immutable  # type: ignore[assignment]
    __setitem__ = _immutable
    clear = _immutable
    pop = _immutable
    popitem = _immutable  # type: ignore[assignment]
    setdefault = _immutable
    update = _immutable


class FrozenList(list[object]):
    """A recursively frozen JSON array that still serialises as a list."""

    def _immutable(self, *_: object, **__: object) -> None:
        raise TypeError("snapshot payload is immutable")

    __delitem__ = _immutable
    __iadd__ = _immutable  # type: ignore[assignment]
    __imul__ = _immutable  # type: ignore[assignment]
    __setitem__ = _immutable
    append = _immutable
    clear = _immutable
    extend = _immutable
    insert = _immutable
    pop = _immutable
    remove = _immutable
    reverse = _immutable
    sort = _immutable


def _freeze_json(value: object) -> object:
    """Deep-copy JSON-shaped values into mutation-proof built-in subclasses."""
    if isinstance(value, dict):
        return FrozenDict({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return FrozenList([_freeze_json(item) for item in value])
    if isinstance(value, tuple):
        return tuple(_freeze_json(item) for item in value)
    return value


def _freeze_resource(resource: NormalizedResource) -> NormalizedResource:
    """Return an independent resource whose JSON payload cannot be mutated."""
    return resource.model_copy(update={"payload": _freeze_json(resource.payload)})


class Snapshot(BaseModel):
    """An immutable point-in-time collection of normalised resources."""

    model_config = ConfigDict(frozen=True)

    id: str
    captured_at: datetime
    schema_version: str
    label: str
    resources: tuple[NormalizedResource, ...]
    content_hash: str
    completeness: Literal["complete", "incomplete"]

    @model_validator(mode="after")
    def _validate_unique_resource_identities(self) -> "Snapshot":
        """Prevent direct construction from bypassing the snapshot identity invariant."""
        _validate_unique_resource_identities(self.resources)
        return self


def _validate_unique_resource_identities(resources: tuple[NormalizedResource, ...] | list[NormalizedResource]) -> None:
    """Reject duplicate product-neutral resource identities before any map can collapse them."""
    identities = [(resource.resource_kind, resource.resource_id) for resource in resources]
    if len(identities) != len(set(identities)):
        raise ValueError("duplicate resource identity")


def content_hash_for_resources(resources: tuple[NormalizedResource, ...] | list[NormalizedResource]) -> str:
    """Compute the canonical resource hash used to validate a snapshot's provenance."""
    _validate_unique_resource_identities(resources)
    ordered = sorted(
        resources,
        key=lambda resource: (
            resource.resource_kind,
            resource.resource_id,
            canonical_json(resource.payload),
        ),
    )
    canonical_resources = canonical_json([resource.model_dump(mode="json") for resource in ordered])
    return f"sha256:{compute_sha256(canonical_resources.encode('utf-8'))}"


def capture(
    resources: list[NormalizedResource],
    label: str,
    captured_at: datetime,
    completeness: Literal["complete", "incomplete"],
) -> Snapshot:
    """Capture normalised resources with a canonical SHA-256 content hash."""
    _validate_unique_resource_identities(resources)
    frozen_resources = [_freeze_resource(resource) for resource in resources]
    frozen_resources.sort(
        key=lambda resource: (
            resource.resource_kind,
            resource.resource_id,
            canonical_json(resource.payload),
        )
    )
    content_hash = content_hash_for_resources(frozen_resources)
    return Snapshot(
        id=str(uuid4()),
        captured_at=captured_at,
        schema_version="1.0.0",
        label=label,
        resources=tuple(frozen_resources),
        content_hash=content_hash,
        completeness=completeness,
    )
