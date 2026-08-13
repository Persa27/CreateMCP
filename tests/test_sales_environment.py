from pathlib import Path

import pytest

from scripts.sales_gate.check_environment import required_names
from scripts.sales_gate.record_checkpoint import record_checkpoint


def test_required_names_returns_only_missing_names_without_values() -> None:
    missing = required_names({"LEMON_SQUEEZY_API_KEY": "present-but-private"})

    assert missing == ["LEMON_SQUEEZY_WEBHOOK_SECRET"]
    assert "present-but-private" not in missing


def test_record_checkpoint_exclusively_stores_scope_and_utc_timestamp(tmp_path: Path) -> None:
    output = tmp_path / "human-checkpoint.json"

    record_checkpoint("lemon-squeezy-three-sandbox-purchases", output)

    content = output.read_text(encoding="utf-8")
    assert "lemon-squeezy-three-sandbox-purchases" in content
    assert '"approved_at"' in content
    with pytest.raises(FileExistsError):
        record_checkpoint("lemon-squeezy-three-sandbox-purchases", output)
