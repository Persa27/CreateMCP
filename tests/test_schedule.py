from datetime import UTC, datetime
from types import SimpleNamespace

import monitor_guard.schedule_adapter as schedule_adapter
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


def test_parse_cron_recurring_alias_is_ok() -> None:
    assert parse_cron_expression("@daily")["status"] == "ok"


def test_parse_systemd_valid() -> None:
    result = parse_systemd_calendar(
        "Mon *-*-* 00:00:00", runner=lambda _: (0, "Normalized form: Mon *-*-* 00:00:00", "")
    )

    assert result == {"status": "ok", "expression": "Mon *-*-* 00:00:00"}


def test_parse_systemd_unknown_for_unparseable_expression() -> None:
    result = parse_systemd_calendar("Mon 99:99:99", runner=lambda _: (1, "", "invalid calendar"))

    assert result == {"status": "unknown", "expression": "Mon 99:99:99"}


def test_parse_systemd_unknown_when_success_output_is_unparseable() -> None:
    result = parse_systemd_calendar("Mon *-*-* 00:00:00", runner=lambda _: (0, "garbled", ""))

    assert result == {"status": "unknown", "expression": "Mon *-*-* 00:00:00"}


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


def test_next_occurrences_systemd_uses_systemd_analyze_command() -> None:
    seen: list[list[str]] = []

    def runner(argv: list[str]) -> tuple[int, str, str]:
        seen.append(argv)
        return (
            0,
            "Normalized form: *-*-* 12:00:00\n"
            "  Next elapse: Mon 2028-02-29 12:00:00 +09:00\n"
            "  Iter. #2: Tue 2028-03-01 12:00:00 Z\n",
            "",
        )

    base = datetime(2028, 2, 29, 0, 0, tzinfo=UTC)
    occurrences = next_occurrences("*-*-* 12:00:00", "systemd", 2, after=base, systemd_runner=runner)

    assert seen == [
        [
            "systemd-analyze",
            "calendar",
            "--base-time=2028-02-29T00:00:00+00:00",
            "--iterations=2",
            "*-*-* 12:00:00",
        ]
    ]
    assert occurrences == [
        datetime(2028, 2, 29, 3, 0, tzinfo=UTC),
        datetime(2028, 3, 1, 12, 0, tzinfo=UTC),
    ]


def test_systemd_occurrences_exclude_base_time_and_treat_naive_as_utc() -> None:
    base = datetime(2028, 2, 29, 12, 0, tzinfo=UTC)

    result = next_occurrences(
        "*-*-* 12:00:00",
        "systemd",
        1,
        after=base,
        systemd_runner=lambda _: (
            0,
            "  Next elapse: Wed 2028-02-29 12:00:00\n"
            "  Iter. #2: Thu 2028-03-01 12:00:00Z\n",
            "",
        ),
    )

    assert result == [datetime(2028, 3, 1, 12, 0, tzinfo=UTC)]


def test_production_systemd_runner_preserves_environment_and_forces_utc(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}
    monkeypatch.setenv("MONITOR_GUARD_TEST_ENV", "preserved")
    monkeypatch.setattr(
        schedule_adapter.subprocess,
        "run",
        lambda *args, **kwargs: seen.update({"args": args, "kwargs": kwargs})
        or SimpleNamespace(returncode=0, stdout="UTC fixture", stderr=""),
    )

    schedule_adapter._systemd_analyze_runner(["systemd-analyze", "calendar", "*-*-*"])

    environment = seen["kwargs"]["env"]  # type: ignore[index]
    assert environment["MONITOR_GUARD_TEST_ENV"] == "preserved"  # type: ignore[index]
    assert environment["TZ"] == "UTC"  # type: ignore[index]


def test_systemd_named_timezone_output_fails_explicitly() -> None:
    with pytest.raises(ValueError, match="UTC, Z, or numeric-offset"):
        next_occurrences(
            "*-*-* 12:00:00",
            "systemd",
            1,
            systemd_runner=lambda _: (0, "Next elapse: Tue 2028-02-29 12:00:00 JST\n", ""),
        )
