"""Immutable, secret-free history events."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class HistoryEvent(BaseModel):
    """A completed local action that is safe to retain in history."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    occurred_at: datetime
    event_type: Literal["snapshot_saved", "check_created", "policy_evaluated"]
    run_id: UUID
    result: Literal["success"]


def record(event: HistoryEvent) -> HistoryEvent:
    """Return an independent event suitable for persistence."""
    return event.model_copy(deep=True)
