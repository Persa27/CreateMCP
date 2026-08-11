"""Thin MCP adapter that dispatches to an injected application service."""

from typing import Any, cast

from guard_core.models import RunResult

from monitor_guard.service import MonitorGuardService


def run_mcp_tool(service: MonitorGuardService, tool_name: str, **arguments: Any) -> RunResult[Any]:
    """Run one public MCP tool against the caller-provided service."""
    return cast(RunResult[Any], getattr(service, tool_name)(**arguments))
