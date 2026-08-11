"""Secret-redaction helpers for safe reporting."""


def redact_secrets(text: str, secrets: list[str]) -> str:
    """Replace each non-empty secret with a stable, distinct marker."""
    redacted = text
    for index, secret in enumerate(secrets):
        if secret:
            redacted = redacted.replace(secret, f"[REDACTED_{index}]")
    return redacted
