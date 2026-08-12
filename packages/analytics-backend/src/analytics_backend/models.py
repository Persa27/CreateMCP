"""Sanitized analytics event contracts."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AnalyticsEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    event: str
    occurred_at: datetime
    payload: dict[str, str]
