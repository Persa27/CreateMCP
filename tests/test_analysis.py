"""Behavioural contracts for deterministic Job-to-Check analysis."""

from guard_core.models import Finding
from monitor_guard.analysis import find_orphaned, find_unmonitored, match_by_name_schedule, match_by_tag
from monitor_guard.models import Check, Job


def _job(*, job_id: str = "backup", parse_status: str = "ok") -> Job:
    return Job(
        id=job_id,
        kind="cron",
        scope="user",
        owner="alice",
        source="crontab",
        schedule="0 * * * *",
        command_redacted="[REDACTED_COMMAND]",
        enabled=True,
        parse_status=parse_status,  # type: ignore[arg-type]
    )


def _check(*, check_id: str = "check-1", name: str = "backup", tags: list[str] | None = None) -> Check:
    return Check(
        id=check_id,
        name=name,
        schedule="0 * * * *",
        grace_seconds=3600,
        status="up",
        last_ping_at=None,
        tags=[] if tags is None else tags,
    )


def test_tag_match_wins_over_name_schedule_match() -> None:
    job = _job()
    tagged = _check(check_id="tagged", tags=["monitorguard:backup"])
    fallback = _check(check_id="fallback")

    assert match_by_tag([job], [tagged, fallback]) == {"backup": "tagged"}
    assert find_unmonitored([job], [tagged, fallback], {}) == []


def test_name_schedule_single_match_monitors_job_without_tag() -> None:
    job = _job()
    check = _check()

    assert match_by_name_schedule([job], [check]) == {"backup": "check-1"}
    assert find_unmonitored([job], [check], {"unmonitored_severity": "high"}) == []


def test_explicit_tag_for_another_job_cannot_be_used_as_name_schedule_fallback() -> None:
    backup = _job()
    other = _job(job_id="other")
    explicitly_owned = _check(tags=["monitorguard:other"])

    assert match_by_name_schedule([backup], [explicitly_owned]) == {}
    findings = find_unmonitored([backup, other], [explicitly_owned], {})

    assert [(finding.type, finding.resource_id) for finding in findings] == [("unmonitored", "backup")]
    assert find_orphaned([backup, other], [explicitly_owned], {}) == []


def test_no_match_produces_unmonitored_finding_with_policy_severity() -> None:
    findings = find_unmonitored([_job()], [_check(name="other")], {"unmonitored_severity": "high"})

    assert [(finding.type, finding.severity, finding.resource_id) for finding in findings] == [
        ("unmonitored", "high", "backup")
    ]
    assert findings[0].finding_key
    assert findings[0].occurrence_id


def test_multiple_tag_candidates_produce_ambiguous_finding_not_unmonitored() -> None:
    findings = find_unmonitored(
        [_job()],
        [
            _check(check_id="first", tags=["monitorguard:backup"]),
            _check(check_id="second", tags=["monitorguard:backup"]),
        ],
        {},
    )

    assert [(finding.type, finding.stable_evidence["candidate_ids"]) for finding in findings] == [
        ("ambiguous_match", ["first", "second"])
    ]


def test_unknown_schedule_is_reported_and_is_not_automatically_matched() -> None:
    findings = find_unmonitored([_job(parse_status="unknown")], [_check(tags=["monitorguard:backup"])], {})

    assert [(finding.type, finding.resource_id) for finding in findings] == [("unknown_schedule", "backup")]


def test_orphaned_returns_only_checks_without_any_job_mapping() -> None:
    findings = find_orphaned(
        [_job()],
        [_check(check_id="mapped", tags=["monitorguard:backup"]), _check(check_id="orphan", name="old-job")],
        {"orphaned_severity": "low"},
    )

    assert [(finding.type, finding.severity, finding.resource_id) for finding in findings] == [
        ("orphaned", "low", "orphan")
    ]


def test_finding_keys_are_stable_but_occurrences_depend_on_snapshot() -> None:
    first = find_unmonitored([_job()], [], {}, snapshot_id="snapshot-a")[0]
    second = find_unmonitored([_job()], [], {}, snapshot_id="snapshot-b")[0]

    assert isinstance(first, Finding)
    assert first.finding_key == second.finding_key
    assert first.occurrence_id != second.occurrence_id
