"""Opt-in analytics boundary with a disabled-by-default transport."""

from collections.abc import Callable
from typing import Any


class AnalyticsClient:
    def __init__(self, sender: Callable[[dict[str, object]], None], *, enabled: bool = False) -> None:
        self._sender = sender
        self._enabled = enabled

    def record(self, payload: dict[str, Any]) -> None:
        if not self._enabled:
            return
        try:
            self._sender({"event": str(payload.get("event", ""))})
        except Exception:
            return
