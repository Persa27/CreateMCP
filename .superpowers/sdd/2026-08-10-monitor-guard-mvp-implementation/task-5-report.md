# Task 5 Report — Schedule Parsing & Discovery

## Scope

Implemented the MonitorGuard schedule and discovery boundary:

- UTC cron occurrence calculation using `croniter`, including month-end gaps.
- Conservative `ok` / `unknown` statuses for cron and systemd calendars.
- Injected systemd occurrence execution for host-independent tests.
- Read-only cron and systemd timer sources with injectable command runners.
- Non-fatal incomplete-scan diagnostics for access failures; `no crontab` is a
  complete empty result.
- Opaque job identifiers and fully redacted command values.

## TDD evidence

- RED: `uv run pytest tests/test_schedule.py tests/test_discovery.py -q`
  failed during collection because both requested production modules were
  absent (`ModuleNotFoundError`).
- GREEN: after adding the smallest adapters and sources, the focused suite
  passed with `14 passed`.

## Verification

- `uv run ruff check .` — passed
- `uv run mypy packages/` — passed
- `uv run pytest -q` — 43 passed
- `uv run pytest --cov=guard_core --cov-fail-under=90 tests/` — 96.43%
- `uv run pytest --cov=monitor_guard --cov-fail-under=80 tests/` — 94.01%
- `uv build --all` — built all three workspace packages
- `git diff --check` — passed

## Concerns

`systemd-analyze` remains behind the injected `systemd_runner` boundary. This
keeps local Windows tests host-independent; its Linux process adapter and
output parser should be supplied when the WSL integration suite is added.
