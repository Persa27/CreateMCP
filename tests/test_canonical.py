from guard_core.canonical import canonical_json


def test_canonical_json_is_key_order_independent_and_compact() -> None:
    """Equivalent payloads must yield one stable representation for hashes and diffs."""
    left = {"z": [2, 1], "name": "監視"}
    right = {"name": "監視", "z": [2, 1]}

    assert canonical_json(left) == canonical_json(right) == '{"name":"監視","z":[2,1]}'
