"""Thin CLI adapter that dispatches to an injected application service."""

from typing import Any, cast

from guard_core.models import RunResult

from monitor_guard.service import MonitorGuardService


def run_cli_command(service: MonitorGuardService, command: str, **arguments: Any) -> RunResult[Any]:
    """Run one public service command without constructing a second service."""
    return cast(RunResult[Any], getattr(service, command)(**arguments))
