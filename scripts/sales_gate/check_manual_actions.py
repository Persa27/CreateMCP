"""Check the no-manual-action requirement for sales evidence."""


def check_operator_manual_actions(actions: int) -> bool:
    """Return whether an observed run needed no operator intervention."""

    if actions < 0:
        raise ValueError("operator manual actions must be non-negative")
    return actions == 0
