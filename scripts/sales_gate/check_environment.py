"""Check only whether required sales-environment names are populated."""

from collections.abc import Mapping

REQUIRED_NAMES = ("LEMON_SQUEEZY_API_KEY", "LEMON_SQUEEZY_WEBHOOK_SECRET")


def required_names(env: Mapping[str, str]) -> list[str]:
    """Return missing required names without reading or returning their values."""

    return [name for name in REQUIRED_NAMES if not env.get(name)]
