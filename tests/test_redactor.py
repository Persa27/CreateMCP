from guard_core.redactor import redact_secrets


def test_redact_secrets_removes_every_canary_occurrence() -> None:
    """A secret left in a command or report is a privacy regression."""
    value = "token=canary-one url=https://canary-two@host/canary-one"

    assert redact_secrets(value, ["canary-one", "canary-two"]) == (
        "token=[REDACTED_0] url=https://[REDACTED_1]@host/[REDACTED_0]"
    )


def test_redact_secrets_ignores_an_empty_secret() -> None:
    """An empty configured secret must not inject redaction markers between all characters."""
    assert redact_secrets("safe-value", [""]) == "safe-value"
