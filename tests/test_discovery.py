from monitor_guard.discovery import (
    CommandResult,
    CronJobSource,
    SystemdTimerSource,
    build_default_sources,
    discover_jobs,
    parse_cron_text,
)


def test_no_crontab_is_complete_empty() -> None:
    source = CronJobSource(lambda _: CommandResult(1, "", "no crontab for alice"), owner="alice")

    result = discover_jobs(scope="user", source_filters=["cron"], sources={"cron": source})

    assert result.jobs == []
    assert result.incomplete_reasons == []


def test_crontab_permission_failure_is_incomplete() -> None:
    source = CronJobSource(lambda _: CommandResult(1, "", "permission denied"), owner="alice")

    result = discover_jobs(scope="user", source_filters=["cron"], sources={"cron": source})

    assert result.jobs == []
    assert result.incomplete_reasons == ["user_crontab: permission denied"]


def test_parse_cron_text_emits_redacted_job_with_unknown_schedule() -> None:
    jobs = parse_cron_text(
        "@reboot deploy --token=top-secret\n0 * * * * /usr/bin/backup --password abc",
        scope="user",
        owner="alice",
        source="user_crontab",
    )

    assert len(jobs) == 2
    assert all(job.command_redacted == "[REDACTED_COMMAND]" for job in jobs)
    assert jobs[0].parse_status == "unknown"
    assert jobs[1].parse_status == "ok"
    assert all("top-secret" not in job.model_dump_json() for job in jobs)


def test_systemd_source_reads_user_timers() -> None:
    seen: list[list[str]] = []

    def runner(argv: list[str]) -> CommandResult:
        seen.append(argv)
        return CommandResult(0, "Mon 2026-08-10 12:00:00 UTC  1h left  backup.timer backup.service", "")

    result = SystemdTimerSource(runner).read("user")

    assert seen == [
        ["systemctl", "--user", "list-timers", "--all", "--no-legend", "--plain"],
        ["systemctl", "--user", "is-enabled", "backup.timer"],
    ]
    assert len(result.jobs) == 1
    assert result.jobs[0].source == "backup.timer"
    assert result.jobs[0].parse_status == "unknown"
    assert result.incomplete_reasons == []


def test_systemd_source_reports_system_permission_failure_as_incomplete() -> None:
    source = SystemdTimerSource(lambda _: CommandResult(1, "", "access denied"))

    result = source.read("system")

    assert result.jobs == []
    assert result.incomplete_reasons == ["systemd_system: access denied"]


def test_factory_is_used_when_sources_are_not_supplied() -> None:
    def runner(argv: list[str]) -> CommandResult:
        if argv == ["crontab", "-l"]:
            return CommandResult(1, "", "no crontab for alice")
        return CommandResult(0, "", "")

    sources = build_default_sources(runner)
    result = discover_jobs(scope="user", source_filters=["cron"], sources=sources)

    assert result.jobs == []
    assert result.incomplete_reasons == []


def test_default_scope_reads_user_and_system_scheduler_scopes() -> None:
    seen: list[list[str]] = []

    def runner(argv: list[str]) -> CommandResult:
        seen.append(argv)
        if argv == ["crontab", "-l"]:
            return CommandResult(1, "", "no crontab for alice")
        if argv == ["cat", "/etc/crontab"]:
            return CommandResult(0, "0 * * * * root /usr/bin/backup", "")
        if argv[:2] == ["find", "/etc/cron.d"]:
            return CommandResult(0, "", "")
        if "list-timers" in argv:
            return CommandResult(0, "", "")
        return CommandResult(0, "enabled", "")

    result = discover_jobs(sources=build_default_sources(runner))

    assert len(result.jobs) == 1
    assert result.jobs[0].scope == "system"
    assert ["systemctl", "--user", "list-timers", "--all", "--no-legend", "--plain"] in seen
    assert ["systemctl", "list-timers", "--all", "--no-legend", "--plain"] in seen
    assert ["cat", "/etc/crontab"] in seen


def test_systemd_timer_enabled_state_comes_from_is_enabled() -> None:
    def runner(argv: list[str]) -> CommandResult:
        if "list-timers" in argv:
            return CommandResult(0, "Mon 2026-08-10 12:00:00 UTC  1h left  backup.timer backup.service", "")
        return CommandResult(1, "disabled", "")

    result = SystemdTimerSource(runner).read("system")

    assert result.jobs[0].enabled is False
    assert result.incomplete_reasons == []


def test_systemd_timer_enablement_lookup_failure_is_incomplete() -> None:
    def runner(argv: list[str]) -> CommandResult:
        if "list-timers" in argv:
            return CommandResult(0, "Mon 2026-08-10 12:00:00 UTC  1h left  backup.timer backup.service", "")
        return CommandResult(1, "", "Failed to connect to bus")

    result = SystemdTimerSource(runner).read("system")

    assert result.jobs == []
    assert result.incomplete_reasons == ["systemd_system: backup.timer enablement: Failed to connect to bus"]
