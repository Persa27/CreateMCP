# MonitorGuard Market Validation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** sanitized manual observationsからT0後28日間の市場KPIを一度だけ集計し、排他的な市場判定と改変不能な証跡を生成する。

**Architecture:** analytics backendは別subsystemとしてMVPから外す。単一の`ObservationBatch`を入力正本にし、純粋集計、注入clock、同一pipelineによる判定とimmutable artifact保存を行う。

**Tech Stack:** Python 3.12+, uv, Pydantic v2, Typer, pytest, Ruff, mypy, JSON.

## Global Constraints

- analytics clientは既定OFF。backendを本計画で実装せず、sanitized manual observationを正式な代替経路にする。
- `ObservationBatch`だけを入力schemaとし、未知field、秘密情報、naive datetimeを拒否する。
- Day 1は`T0 <= occurred_at < T0+24h`、Day 28は`T0+27d <= occurred_at < T0+28d`。初回判定は`clock() >= T0+28d`でのみ許可する。
- installsは28日窓のunique `install_id`、WAUは窓末7日のunique scan install、retentionはT0基準4週のうち3週以上でscanしたunique install、paidは28日窓で最新状態がactiveのunique `(customer_id_hash, license_id_hash)`集合から算出する。
- artifactはexclusive createで一度だけ書き、入力canonical SHA-256、T0、window end、根拠値を36か月保持する。
- `user_active_minutes`はユーザーがsanitized観測値を確認・入力する時間だけ。コード生成、テスト、レビューは`ai_estimate`へ記録する。

## File Structure

```text
market-validation/
├─ pyproject.toml
├─ src/market_validation/
│  ├─ __init__.py
│  ├─ schema.py
│  ├─ ingest.py
│  ├─ aggregate.py
│  ├─ pipeline.py
│  ├─ artifact.py
│  └─ cli.py
├─ scripts/run_market_validation.py
├─ tests/
│  ├─ test_schema_ingest.py
│  ├─ test_aggregate.py
│  ├─ test_pipeline_artifact.py
│  └─ test_cli.py
├─ tests/fixtures/observations-day28.json
└─ artifacts/
   ├─ input/       # 実測sanitized入力。gitignore対象
   └─ decision/    # immutable判定証跡
```

## Canonical Interfaces

- `ingest_observation_batch(path: Path) -> ObservationBatch`
- `compute_window_metrics(batch: ObservationBatch, t0: datetime) -> WindowMetrics`
- `evaluate_initial(metrics: WindowMetrics, t0: datetime, clock: Callable[[], datetime]) -> DecisionResult`
- `evaluate_improvement(metrics: WindowMetrics, initial: DecisionResult, i0: datetime, clock: Callable[[], datetime]) -> DecisionResult`
- `run_initial_pipeline(batch: ObservationBatch, t0: datetime, output: Path, clock: Callable[[], datetime]) -> DecisionResult`
- `run_improvement_pipeline(batch: ObservationBatch, initial_path: Path, i0: datetime, output: Path, clock: Callable[[], datetime]) -> DecisionResult`
- `write_exclusive_json(path: Path, value: BaseModel) -> None`

### Task 1: 単一Observation schemaとsanitized ingest

**Files:**
- Create: `market-validation/src/market_validation/schema.py`
- Create: `market-validation/src/market_validation/ingest.py`
- Create: `market-validation/tests/test_schema_ingest.py`
- Modify: `market-validation/pyproject.toml`

**Interfaces:**
- Produces: `MarketEvent`, `PaidLedgerEntry`, `ObservationBatch`, `ingest_observation_batch(path: Path) -> ObservationBatch`
- Consumes: JSON object `{"schema_version":"1.0.0","events":[],"paid_ledger":[]}`

**Budget:** user_active 0分 / ai_estimate 90分 / unattended_wait 0分

- [ ] **Step 1: RED testを書く。** (5分)

```python
# tests/test_schema_ingest.py
import json
from pathlib import Path
import pytest
from pydantic import ValidationError
from market_validation.ingest import ingest_observation_batch
from market_validation.schema import ObservationBatch

def test_rejects_unknown_secret_and_duplicate_record(tmp_path: Path) -> None:
    path = tmp_path / "input.json"
    path.write_text(json.dumps({
        "schema_version": "1.0.0",
        "events": [{"event_id": "018f0000-0000-7000-8000-000000000001", "event_name": "install", "install_id": "018f0000-0000-7000-8000-000000000002", "occurred_at": "2026-08-11T00:00:00Z", "version": "0.1.0", "api_key": "forbidden"}],
        "paid_ledger": []
    }), encoding="utf-8")
    with pytest.raises(ValidationError):
        ingest_observation_batch(path)

def test_duplicate_event_id_is_rejected() -> None:
    raw = {"schema_version": "1.0.0", "events": [
        {"event_id": "018f0000-0000-7000-8000-000000000001", "event_name": "install", "install_id": "018f0000-0000-7000-8000-000000000002", "occurred_at": "2026-08-11T00:00:00Z", "version": "0.1.0"},
        {"event_id": "018f0000-0000-7000-8000-000000000001", "event_name": "scan_success", "install_id": "018f0000-0000-7000-8000-000000000002", "occurred_at": "2026-08-12T00:00:00Z", "version": "0.1.0"}
    ], "paid_ledger": []}
    with pytest.raises(ValidationError, match="duplicate event_id"):
        ObservationBatch.model_validate(raw)
```

- [ ] **Step 2: REDを確認する。** (2分)

Run: `uv run pytest tests/test_schema_ingest.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'market_validation.schema'`.

- [ ] **Step 3: 最小schemaを実装する。** (5分)

```python
# src/market_validation/schema.py
from datetime import datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from guard_core.canonical import canonical_json

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("*", mode="after")
    @classmethod
    def reject_naive_datetime(cls, value):
        if isinstance(value, datetime) and (value.utcoffset() is None or value.utcoffset().total_seconds() != 0):
            raise ValueError("UTC datetime required")
        return value

class MarketEvent(StrictModel):
    event_id: UUID
    event_name: Literal["install", "scan_success", "apply_executed"]
    install_id: UUID
    occurred_at: datetime
    version: str

class PaidLedgerEntry(StrictModel):
    record_id: UUID
    license_id_hash: str
    customer_id_hash: str
    occurred_at: datetime
    status: Literal["active", "refunded", "cancelled"]

    @field_validator("license_id_hash", "customer_id_hash")
    @classmethod
    def sha256_hex_only(cls, value: str) -> str:
        if len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
            raise ValueError("lowercase SHA-256 hex required")
        return value

class ObservationBatch(StrictModel):
    schema_version: Literal["1.0.0"]
    events: list[MarketEvent]
    paid_ledger: list[PaidLedgerEntry]

    @model_validator(mode="after")
    def unique_record_ids(self):
        event_ids = [item.event_id for item in self.events]
        ledger_ids = [item.record_id for item in self.paid_ledger]
        if len(event_ids) != len(set(event_ids)):
            raise ValueError("duplicate event_id")
        if len(ledger_ids) != len(set(ledger_ids)):
            raise ValueError("duplicate record_id")
        return self

class WindowMetrics(StrictModel):
    window_start: datetime
    window_end: datetime
    installs: int
    wau: int
    paid: int
    paid_keys: list[tuple[str, str]]
    retention_count: int
    retention_rate: float

    @model_validator(mode="after")
    def internally_consistent(self):
        if self.window_end <= self.window_start:
            raise ValueError("window_end must be after window_start")
        if min(self.installs, self.wau, self.paid, self.retention_count) < 0:
            raise ValueError("counts must be non-negative")
        if self.paid != len(self.paid_keys):
            raise ValueError("paid must equal unique paid_keys")
        expected = self.retention_count / self.installs if self.installs else 0.0
        if abs(self.retention_rate - expected) > 1e-12:
            raise ValueError("retention_rate is inconsistent")
        return self

DecisionName = Literal["MONITOR_CONTINUE_AND_LOCK_START", "ONE_IMPROVEMENT", "LOCK_PIVOT"]

class DecisionResult(StrictModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    phase: Literal["initial", "improvement"]
    decision: DecisionName
    t0: datetime
    window_start: datetime
    window_end: datetime
    evaluated_at: datetime
    installs: int
    wau: int
    paid: int
    retention_count: int
    retention_rate: float
    paid_keys_sha256: str
    raw_input_sha256: str

    @classmethod
    def from_metrics(cls, decision: DecisionName, metrics: WindowMetrics, t0: datetime,
                     evaluated_at: datetime, raw_input_sha256: str,
                     phase: Literal["initial", "improvement"] = "initial") -> "DecisionResult":
        paid_hash = sha256(canonical_json(metrics.paid_keys).encode("utf-8")).hexdigest()
        return cls(phase=phase, decision=decision, t0=t0,
            window_start=metrics.window_start, window_end=metrics.window_end,
            evaluated_at=evaluated_at, installs=metrics.installs, wau=metrics.wau,
            paid=metrics.paid, retention_count=metrics.retention_count,
            retention_rate=metrics.retention_rate, paid_keys_sha256=paid_hash,
            raw_input_sha256=raw_input_sha256)
```

```python
# src/market_validation/ingest.py
import json
from pathlib import Path
from market_validation.schema import ObservationBatch

def ingest_observation_batch(path: Path) -> ObservationBatch:
    return ObservationBatch.model_validate(json.loads(path.read_text(encoding="utf-8")))
```

- [ ] **Step 4: GREENとqualityを確認する。** (5分)

Run: `uv run pytest tests/test_schema_ingest.py -q && uv run ruff check src tests && uv run mypy src`
Expected: all tests pass; Ruff/mypy exit 0.

- [ ] **Step 5: commitする。** (2分)

```bash
git add market-validation/src/market_validation/schema.py market-validation/src/market_validation/ingest.py market-validation/tests/test_schema_ingest.py market-validation/pyproject.toml
git commit -m "feat: add canonical market observation schema"
```

### Task 2: T0基準28日window集計と3軸dedupe

**Files:**
- Create: `market-validation/src/market_validation/aggregate.py`
- Create: `market-validation/tests/test_aggregate.py`
- Modify: `market-validation/src/market_validation/schema.py`

**Interfaces:**
- Consumes: `ObservationBatch`, aware UTC `t0`
- Produces: `compute_window_metrics(batch: ObservationBatch, t0: datetime) -> WindowMetrics`

**Budget:** user_active 0分 / ai_estimate 100分 / unattended_wait 0分

- [ ] **Step 1: RED table testを書く。** (5分)

```python
# tests/test_aggregate.py
from datetime import datetime, timezone
from market_validation.aggregate import compute_period_metrics, compute_window_metrics
from market_validation.schema import ObservationBatch

def test_metrics_dedupe_install_scan_week_and_paid_license(four_week_batch: ObservationBatch) -> None:
    metrics = compute_window_metrics(four_week_batch, datetime(2026, 8, 10, tzinfo=timezone.utc))
    assert metrics.installs == 30
    assert metrics.wau == 5
    assert metrics.retention_count == 3
    assert metrics.retention_rate == 0.1
    assert metrics.paid == 1
    assert len(metrics.paid_keys) == 1
```

- [ ] **Step 2: REDを確認する。** (2分)

Run: `uv run pytest tests/test_aggregate.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'market_validation.aggregate'`.

- [ ] **Step 3: 集計を実装する。** (5分)

```python
# src/market_validation/aggregate.py
from datetime import datetime, timedelta
from market_validation.schema import ObservationBatch, WindowMetrics

def compute_period_metrics(batch: ObservationBatch, start: datetime, days: int) -> WindowMetrics:
    end = start + timedelta(days=days)
    events = [event for event in batch.events if start <= event.occurred_at < end]
    installs = {event.install_id for event in events if event.event_name == "install"}
    wau_start = end - timedelta(days=7)
    wau = {event.install_id for event in events if event.event_name == "scan_success" and wau_start <= event.occurred_at < end}
    scan_weeks: dict[object, set[int]] = {}
    for event in events:
        if event.event_name == "scan_success":
            scan_weeks.setdefault(event.install_id, set()).add((event.occurred_at - start).days // 7)
    retained = {install_id for install_id, weeks in scan_weeks.items() if len(weeks) >= 3}
    latest = {}
    for entry in sorted((item for item in batch.paid_ledger if start <= item.occurred_at < end), key=lambda item: (item.occurred_at, str(item.record_id))):
        latest[entry.license_id_hash] = entry
    paid_keys = sorted({(entry.customer_id_hash, entry.license_id_hash) for entry in latest.values() if entry.status == "active"})
    return WindowMetrics(
        window_start=start, window_end=end, installs=len(installs), wau=len(wau),
        paid=len(paid_keys), paid_keys=paid_keys, retention_count=len(retained),
        retention_rate=(len(retained) / len(installs) if installs else 0.0),
    )

def compute_window_metrics(batch: ObservationBatch, t0: datetime) -> WindowMetrics:
    return compute_period_metrics(batch, t0, 28)
```

上の`WindowMetrics`を`schema.py`の正本とする。`paid_keys`はpipeline内部だけで保持し、`DecisionResult.from_metrics`がartifactへ件数とcanonical SHA-256だけを転記する。

- [ ] **Step 4: 境界testを追加する。** (5分)

T0直前/T0ちょうど、T0+28d直前/ちょうど、同一installの重複install、同一週複数scan、active後refund、refund後active、同一customerの異なるlicenseをtable testにし、期待値を固定する。

- [ ] **Step 5: GREEN、quality、commit。** (5分)

```bash
uv run pytest tests/test_aggregate.py -q
uv run ruff check src tests
uv run mypy src
git add market-validation/src/market_validation/schema.py market-validation/src/market_validation/aggregate.py market-validation/tests/test_aggregate.py
git commit -m "feat: aggregate immutable 28-day market metrics"
```

### Task 3: fake clock判定、改善二分岐、immutable artifact

**Files:**
- Create: `market-validation/src/market_validation/pipeline.py`
- Create: `market-validation/src/market_validation/artifact.py`
- Create: `market-validation/tests/test_pipeline_artifact.py`

**Interfaces:**
- Consumes: `ObservationBatch`, `t0`, injected `clock`
- Produces: initial four-way decision; improvement two-way decision; exclusive `day28-decision.json`

**Budget:** user_active 0分 / ai_estimate 110分 / unattended_wait 0分

- [ ] **Step 1: REDの4分岐と時刻境界を書く。** (5分)

```python
# tests/test_pipeline_artifact.py
import pytest
from datetime import datetime, timedelta, timezone
from market_validation.pipeline import run_initial_pipeline

@pytest.mark.parametrize(("demand_ok", "paid", "expected"), [
    (True, 1, "MONITOR_CONTINUE_AND_LOCK_START"),
    (True, 0, "ONE_IMPROVEMENT"),
    (False, 1, "ONE_IMPROVEMENT"),
    (False, 0, "LOCK_PIVOT"),
])
def test_initial_decision_table(batch_factory, tmp_path, demand_ok, paid, expected):
    t0 = datetime(2026, 8, 10, tzinfo=timezone.utc)
    result = run_initial_pipeline(batch_factory(demand_ok, paid), t0, tmp_path / "decision.json", lambda: t0 + timedelta(days=28))
    assert result.decision == expected

def test_rejects_before_day28(batch_factory, tmp_path):
    t0 = datetime(2026, 8, 10, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="T0 plus 28 days"):
        run_initial_pipeline(batch_factory(True, 1), t0, tmp_path / "decision.json", lambda: t0 + timedelta(days=28, seconds=-1))
```

- [ ] **Step 2: REDを確認する。** (2分)

Run: `uv run pytest tests/test_pipeline_artifact.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'market_validation.pipeline'`.

- [ ] **Step 3: 同一pipelineとexclusive writerを実装する。** (5分)

```python
# src/market_validation/artifact.py
import json
import os
from pathlib import Path
from pydantic import BaseModel

def write_exclusive_json(path: Path, value: BaseModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(value.model_dump(mode="json"), stream, sort_keys=True, separators=(",", ":"))
```

```python
# src/market_validation/pipeline.py
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Callable
from guard_core.canonical import canonical_json
from market_validation.aggregate import compute_window_metrics
from market_validation.artifact import write_exclusive_json
from market_validation.schema import DecisionResult, ObservationBatch, WindowMetrics

def evaluate_initial(metrics: WindowMetrics, t0: datetime, clock: Callable[[], datetime],
                     raw_input_sha256: str) -> DecisionResult:
    evaluated_at = clock()
    if evaluated_at < t0 + timedelta(days=28):
        raise ValueError("evaluation requires T0 plus 28 days")
    demand_ok = metrics.installs >= 30 and metrics.wau >= 5 and metrics.retention_count >= 3 and metrics.retention_rate >= 0.20
    if demand_ok and metrics.paid >= 1:
        decision = "MONITOR_CONTINUE_AND_LOCK_START"
    elif demand_ok or metrics.paid >= 1:
        decision = "ONE_IMPROVEMENT"
    else:
        decision = "LOCK_PIVOT"
    return DecisionResult.from_metrics(decision, metrics, t0, evaluated_at, raw_input_sha256)

def evaluate_improvement(metrics: WindowMetrics, initial: DecisionResult, i0: datetime,
                         clock: Callable[[], datetime]) -> DecisionResult:
    if initial.phase != "initial" or initial.decision != "ONE_IMPROVEMENT":
        raise PermissionError("improvement requires ONE_IMPROVEMENT initial artifact")
    evaluated_at = clock()
    if evaluated_at < i0 + timedelta(days=14):
        raise ValueError("evaluation requires I0 plus 14 days")
    decision = "MONITOR_CONTINUE_AND_LOCK_START" if metrics.paid >= 1 else "LOCK_PIVOT"
    return DecisionResult.from_metrics(decision, metrics, initial.t0, evaluated_at,
        initial.raw_input_sha256, phase="improvement")

def run_initial_pipeline(batch: ObservationBatch, t0: datetime, output: Path, clock: Callable[[], datetime]) -> DecisionResult:
    metrics = compute_window_metrics(batch, t0)
    raw_hash = sha256(canonical_json(batch.model_dump(mode="json")).encode("utf-8")).hexdigest()
    result = evaluate_initial(metrics, t0, clock, raw_hash)
    write_exclusive_json(output, result)
    return result

def run_improvement_pipeline(batch: ObservationBatch, initial_path: Path, i0: datetime,
                             output: Path, clock: Callable[[], datetime]) -> DecisionResult:
    initial = DecisionResult.model_validate_json(initial_path.read_text(encoding="utf-8"))
    metrics = compute_period_metrics(batch, i0, 14)
    result = evaluate_improvement(metrics, initial, i0, clock)
    raw_hash = sha256(canonical_json(batch.model_dump(mode="json")).encode("utf-8")).hexdigest()
    result = result.model_copy(update={"raw_input_sha256": raw_hash})
    write_exclusive_json(output, result)
    return result
```

- [ ] **Step 4: 改善二分岐をtest/実装する。** (5分)

```python
# tests/test_pipeline_artifact.py
@pytest.mark.parametrize(("paid", "expected"), [
    (1, "MONITOR_CONTINUE_AND_LOCK_START"),
    (0, "LOCK_PIVOT"),
])
def test_improvement_two_way_only(metrics_factory, initial_improvement, paid, expected):
    i0 = datetime(2026, 9, 7, tzinfo=timezone.utc)
    result = evaluate_improvement(metrics_factory(paid=paid, days=14), initial_improvement,
                                  i0, lambda: i0 + timedelta(days=14))
    assert result.phase == "improvement"
    assert result.decision == expected

def test_improvement_rejects_early_or_wrong_initial(metrics_factory, initial_improvement):
    i0 = datetime(2026, 9, 7, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="I0 plus 14 days"):
        evaluate_improvement(metrics_factory(paid=1, days=14), initial_improvement,
                             i0, lambda: i0 + timedelta(days=14, seconds=-1))
    with pytest.raises(PermissionError, match="ONE_IMPROVEMENT"):
        evaluate_improvement(metrics_factory(paid=1, days=14),
            initial_improvement.model_copy(update={"decision": "LOCK_PIVOT"}),
            i0, lambda: i0 + timedelta(days=14))
```

- [ ] **Step 5: immutable性をtestする。** (5分)

同一pathの2回目書込みが`FileExistsError`、入力1文字変更で`raw_input_sha256`が変化、保存JSONが`paid_keys`原文を含まず`paid_keys_sha256`だけを含むことをassertする。

- [ ] **Step 6: GREEN、quality、commit。** (5分)

```bash
uv run pytest tests/test_pipeline_artifact.py -q
uv run ruff check src tests
uv run mypy src
git add market-validation/src/market_validation/pipeline.py market-validation/src/market_validation/artifact.py market-validation/src/market_validation/schema.py market-validation/tests/test_pipeline_artifact.py
git commit -m "feat: add clocked immutable market decision pipeline"
```

### Task 4: sanitized manual CLIとW5〜W9運用

**Files:**
- Create: `market-validation/src/market_validation/cli.py`
- Create: `market-validation/scripts/run_market_validation.py`
- Create: `market-validation/tests/test_cli.py`
- Create: `market-validation/tests/fixtures/observations-day28.json`
- Modify: `market-validation/pyproject.toml`

**Interfaces:**
- Produces: `monitor-guard-market validate-input`、`weekly-summary`、`initial-decision`、`improvement-decision`
- Consumes: actual `artifacts/input/observations.json`; fixture pathはtestsだけで使用

**Budget:** W5〜W8 user_active各120分（sanitized入力・確認）/ W9 user_active25分（判定承認）/ ai_estimate 120分 / unattended_wait 0分

- [ ] **Step 1: CLIのRED testを書く。** (5分)

```python
# tests/test_cli.py
from typer.testing import CliRunner
from market_validation.cli import app

def test_initial_decision_uses_supplied_clock_and_input(fixture_path, tmp_path):
    result = CliRunner().invoke(app, [
        "initial-decision", "--t0", "2026-08-10T00:00:00Z",
        "--evaluated-at", "2026-09-07T00:00:00Z",
        "--input", str(fixture_path), "--output", str(tmp_path / "decision.json"),
    ])
    assert result.exit_code == 0
```

- [ ] **Step 2: REDを確認する。** (2分)

Run: `uv run pytest tests/test_cli.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'market_validation.cli'`.

- [ ] **Step 3: CLIを実装する。** (5分)

```python
# src/market_validation/cli.py
from datetime import datetime, timezone
from pathlib import Path
import typer
from market_validation.aggregate import compute_window_metrics
from market_validation.ingest import ingest_observation_batch
from market_validation.pipeline import run_improvement_pipeline, run_initial_pipeline

app = typer.Typer(no_args_is_help=True)

def utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None or parsed.utcoffset().total_seconds() != 0:
        raise typer.BadParameter("UTC RFC3339 timestamp required")
    return parsed.astimezone(timezone.utc)

@app.command("validate-input")
def validate_input(input: Path) -> None:
    batch = ingest_observation_batch(input)
    typer.echo(batch.model_dump_json())

@app.command("weekly-summary")
def weekly_summary(input: Path, t0: str) -> None:
    metrics = compute_window_metrics(ingest_observation_batch(input), utc(t0))
    typer.echo(metrics.model_dump_json(exclude={"paid_keys"}))

@app.command("initial-decision")
def initial_decision(input: Path, output: Path, t0: str, evaluated_at: str) -> None:
    evaluated = utc(evaluated_at)
    result = run_initial_pipeline(ingest_observation_batch(input), utc(t0), output,
                                  clock=lambda: evaluated)
    typer.echo(result.model_dump_json())

@app.command("improvement-decision")
def improvement_decision(input: Path, initial: Path, output: Path, i0: str,
                         evaluated_at: str) -> None:
    evaluated = utc(evaluated_at)
    result = run_improvement_pipeline(ingest_observation_batch(input), initial, utc(i0), output,
                                      clock=lambda: evaluated)
    typer.echo(result.model_dump_json())
```

```python
# scripts/run_market_validation.py
from market_validation.cli import app

if __name__ == "__main__":
    app()
```

```python
# tests/test_cli.py（4 commandの実行境界）
def test_validate_input_rejects_unknown_field(bad_fixture_path):
    result = CliRunner().invoke(app, ["validate-input", "--input", str(bad_fixture_path)])
    assert result.exit_code != 0

def test_weekly_summary_writes_no_artifact(fixture_path, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ["weekly-summary", "--input", str(fixture_path),
                                      "--t0", "2026-08-10T00:00:00Z"])
    assert result.exit_code == 0
    assert list(tmp_path.rglob("*.json")) == []

def test_initial_decision_time_gate_and_exclusive_output(fixture_path, tmp_path):
    output = tmp_path / "day28-decision.json"
    early = CliRunner().invoke(app, ["initial-decision", "--input", str(fixture_path),
        "--output", str(output), "--t0", "2026-08-10T00:00:00Z",
        "--evaluated-at", "2026-09-06T23:59:59Z"])
    assert early.exit_code != 0 and not output.exists()
    on_time = CliRunner().invoke(app, ["initial-decision", "--input", str(fixture_path),
        "--output", str(output), "--t0", "2026-08-10T00:00:00Z",
        "--evaluated-at", "2026-09-07T00:00:00Z"])
    assert on_time.exit_code == 0 and output.exists()
    duplicate = CliRunner().invoke(app, ["initial-decision", "--input", str(fixture_path),
        "--output", str(output), "--t0", "2026-08-10T00:00:00Z",
        "--evaluated-at", "2026-09-07T00:00:00Z"])
    assert duplicate.exit_code != 0

def test_improvement_decision_writes_only_after_i0_plus_14_days(improvement_fixture, initial_path, tmp_path):
    output = tmp_path / "improvement.json"
    result = CliRunner().invoke(app, ["improvement-decision", "--input", str(improvement_fixture),
        "--initial", str(initial_path), "--output", str(output),
        "--i0", "2026-09-07T00:00:00Z", "--evaluated-at", "2026-09-21T00:00:00Z"])
    assert result.exit_code == 0 and output.exists()
```

- [ ] **Step 4: fixture/actual path分離をtestする。** (5分)

`.gitignore`へ`market-validation/artifacts/input/*.json`を追加し、fixtureは`tests/fixtures/observations-day28.json`だけに置く。`git check-ignore market-validation/artifacts/input/observations.json`が成功し、fixtureがignoreされないことをtestする。

- [ ] **Step 5: GREEN、全品質gate、commit。** (5分)

```bash
uv run pytest market-validation/tests -q
uv run ruff check market-validation/src market-validation/tests market-validation/scripts
uv run mypy market-validation/src
git diff --check
git add market-validation .gitignore
git commit -m "feat: add sanitized market validation CLI"
```

## Weekly User Effort

| 週 | user_active_minutes | ユーザー本人の操作 |
|---|---:|---|
| W5 | 120 | Day 1〜7のsanitized observation確認・入力 |
| W6 | 120 | Day 8〜14のsanitized observation確認・入力 |
| W7 | 120 | Day 15〜21のsanitized observation確認・入力 |
| W8 | 120 | Day 22〜28のsanitized observation確認・入力 |
| W9 | 25 | immutable decisionの根拠値と分岐を承認 |

通常枠以外の最大180分はsecurity critical、data loss、公開済みrelease blockerだけに使う週次contingencyであり、未使用分は消滅する。通常120分と合わせても週300分を超えない。

## Final Verification

```bash
uv sync --all-packages --all-groups --locked
uv run pytest market-validation/tests -q
uv run ruff check market-validation/src market-validation/tests market-validation/scripts
uv run mypy market-validation/src
git diff --check
```

合格条件は、単一`ObservationBatch`以外の集計入力0、28日window外recordの算入0、3軸dedupe成功、4分岐と改善2分岐の排他性100%、T0+28d前拒否、2回目書込み拒否、analytics backend依存0である。
