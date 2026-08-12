"""Retention boundaries for analytics data."""

from analytics_backend.store import AnalyticsStore


def apply_retention(store: AnalyticsStore) -> None:
    store.prune_raw(months=13)
    store.prune_daily(months=24)
    store.prune_day_28(months=36)
