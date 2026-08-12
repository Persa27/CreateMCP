"""UTC daily analytics aggregation."""

from collections import Counter

from analytics_backend.store import AnalyticsStore


def aggregate_day(store: AnalyticsStore, day: str) -> dict[str, int]:
    return dict(Counter(store.events_for_day(day)))
