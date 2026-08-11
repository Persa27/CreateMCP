from datetime import UTC, datetime

import pytest
from monitor_guard.schedule_adapter import (
    next_occurrences,
    parse_cron_expression,
    parse_systemd_calendar,
)


def test_parse_cron_valid() -> None:
    result = parse_cron_expression("0 * * * *")

    assert result == {"status": "ok", "expression": "0 * * * *"}


def test_parse_cron_unknown() -> None:
    result = parse_cron_expression("@reboot")

    assert result == {"status": "unknown", "expression": "@reboot"}


def test_parse_systemd_valid() -> None:
    result = parse_systemd_calendar("Mon *-*-* 00:00:00")

    assert result == {"status": "ok", "expression": "Mon *-*-* 00:00:00"}


def test_parse_systemd_unknown_for_unparseable_expression() -> None:
    result = parse_systemd_calendar("not a calendar")

    assert result == {"status": "unknown", "expression": "not a calendar"}


def test_next_occurrences_cron_utc() -> None:
    base = datetime(2026, 8, 10, 0, 0, tzinfo=UTC)

    occurrences = next_occurrences("0 12 * * *", "cron", 2, after=base)

    assert len(occurrences) == 2
    assert all(occ.hour == 12 for occ in occurrences)
    assert all(occ.tzinfo == UTC for occ in occurrences)


def test_next_occurrences_month_end_skips_february() -> None:
    base = datetime(2026, 1, 28, 0, 0, tzinfo=UTC)

    occurrences = next_occurrences("0 0 31 * *", "cron", 2, after=base)

    assert occurrences == [
        datetime(2026, 1, 31, 0, 0, tzinfo=UTC),
        datetime(2026, 3, 31, 0, 0, tzinfo=UTC),
    ]


def test_next_occurrences_rejects_naive_base() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        next_occurrences("0 12 * * *", "cron", 1, after=datetime(2026, 8, 10))


def test_next_occurrences_systemd_delegates_to_injected_runner() -> None:
    base = datetime(2026, 8, 10, 0, 0, tzinfo=UTC)
    expected = [
        datetime(2026, 8, 10, 12, 0, tzinfo=UTC),
        datetime(2026, 8, 11, 12, 0, tzinfo=UTC),
    ]

    def systemd_runner(expression: str, count: int, after: datetime) -> list[datetime]:
        assert expression == "*-*-* 12:00:00"
        assert count == 2
        assert after == base
        return expected

    assert next_occurrences("*-*-* 12:00:00", "systemd", 2, after=base, systemd_runner=systemd_runner) == expected
