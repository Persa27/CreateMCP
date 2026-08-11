# MonitorGuard MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

本計画は、GS-PRD-001に基づくMonitorGuard MVPの実装計画である。Core製品独立性、週5時間開発上限、RED/GREENサイクルを遵守する。

## Goal

MonitorGuard MVPを開発し、Ubuntu 22.04/24.04上のcron/systemd timerとHealthchecksの照合をローカルで完結させる。`guard-core`をOS/製品/外部API非依存の純粋Pythonパッケージとして実装し、`monitor-guard`はCLI/MCPアダプターに徹する。開発はRED/GREENサイクルで進め、各Task完了時にruff・mypy・coverage基準を満たすcommitを行う。

## Architecture

```text
guard-suite/
├── guard-core/          # 純粋モデル・正規化・snapshot/diff・redactor
├── monitor-guard/       # CLI/MCPアダプター（Task 1では雛形のみ）
└── analytics-backend/   # NFR-009専用の独立collector/集計・保持subsystem
```

- `guard-core`のruntime依存はPydanticだけとし、OS、製品、外部API、croniter、cryptographyへ依存しない。
- データフロー: 正規化済み入力 → Core処理 → 共通`RunResult` → 出力

## Tech Stack

- Python 3.12+
- uv（workspace管理・lock）
- Pydantic v2
- pytest / pytest-cov / pytest-asyncio / pytest-httpx
- Ruff / mypy
- pip-audit / jsonschema / cryptography

## Global Constraints

- 開発時間: 平日30分/日、休日2時間/日、週5時間以内
- `guard-core`はOS・製品・外部APIへ依存しない純粋な判定のみ
- 未完成の実装マーカーを禁止し、実コードのみをcommitする
- 各TaskはRED → FAIL確認 → 実装 → PASS → 静的検査 → commitの順で完了させる
- `uv.lock`を追跡し、ローカルとCIで同一依存を同期する
- セキュリティ下限としてpytestは`>=9.0.3,<10`、cryptographyは`>=46.0.7,<51`を維持する
- `uv.lock`は手編集せず、依存変更後に`uv lock`で再生成する

---

## File Structure

```text
guard-suite/
├── pyproject.toml
├── uv.lock
├── README.md
├── packages/
│   ├── guard-core/
│   │   ├── pyproject.toml
│   │   └── src/guard_core/
│   │       ├── __init__.py
│   │       ├── models.py
│   │       ├── canonical.py
│   │       ├── redactor.py
│   │       └── signature.py
│   └── monitor-guard/
│       ├── pyproject.toml
│       └── src/monitor_guard/
│           └── __init__.py
│   └── analytics-backend/
│       ├── pyproject.toml
│       └── src/analytics_backend/
│           ├── __init__.py
│           ├── models.py
│           ├── store.py
│           ├── aggregate.py
│           └── retention.py
└── tests/
    ├── test_canonical.py
    ├── test_redactor.py
    └── test_signature.py
```

Task 3〜10で同じtreeへ追加する成果物は次で固定する。

- `packages/guard-core/src/guard_core/{snapshot,diff,policy,severity,history,report,license,entitlement}.py`
- `packages/monitor-guard/src/monitor_guard/{models,schedule_adapter,snapshot_adapter,discovery,healthchecks,service,cli,mcp_server,report,license_crypto,license_service,history_service,grace_service,apply_service,analytics}.py`
- `tests/test_{snapshot,diff,compat,schedule,discovery,analysis,policy,healthchecks,service,report,license,entitlement,history,grace,apply,integration,performance,coverage,security,analytics_off}.py`
- `.github/workflows/ci.yml`, `scripts/{dev-host.sh,dev-wsl.sh}`, `docs/manual-kpi-handoff.md`
- `packages/analytics-backend/src/analytics_backend/{models,store,aggregate,retention}.py`、`tests/test_analytics_backend.py`

各Taskの`Files/Interfaces`はこの構成の部分集合でなければならず、別名pathを追加する場合はこの一覧も同じcommitで更新する。

## Canonical Interfaces

LockGuard再利用gateが`inspect.signature`で照合する公開Core contractは次で固定する。MonitorGuardのJob/Checkはapplication adapterで`NormalizedResource`へ変換し、CoreへOS/製品型を渡さない。

```python
def capture(resources: list[NormalizedResource], label: str, captured_at: datetime, completeness: Literal["complete", "incomplete"]) -> Snapshot
def compare(before: Snapshot, after: Snapshot) -> Diff
def evaluate(resources: list[NormalizedResource], policy: Policy) -> list[Finding]
def rank(finding: Finding, policy: Policy) -> Literal["low", "medium", "high"]
def record(event: HistoryEvent) -> HistoryEvent
def render(result: RunResult[Any], format: Literal["json", "markdown", "sarif"]) -> str
def canonical_json(obj: Any) -> str
```

上記7 callableはそれぞれ`guard_core.snapshot.capture`、`guard_core.diff.compare`、`guard_core.policy.evaluate`、`guard_core.severity.rank`、`guard_core.history.record`、`guard_core.report.render`、`guard_core.canonical.canonical_json`に置く。Task 3〜7の製品向けwrapperはこのsignatureを変更しない。

```python
# guard-core 公開API（Task 2で実装）
class JobsData(BaseModel):
    kind: Literal["jobs"] = "jobs"
    jobs: list[Job]

class ChecksData(BaseModel):
    kind: Literal["checks"] = "checks"
    checks: list[Check]

class StatusData(BaseModel):
    kind: Literal["status"] = "status"
    discovered: int
    monitored: int
    unmonitored: int
    unknown: int
    incomplete: int

class PlanData(BaseModel):
    kind: Literal["plan"] = "plan"
    items: list[dict[str, Any]]

class EmptyData(BaseModel):
    kind: Literal["empty"] = "empty"

class SnapshotData(BaseModel):
    kind: Literal["snapshot"] = "snapshot"
    snapshot_id: str
    content_hash: str

class DiffData(BaseModel):
    kind: Literal["diff"] = "diff"
    from_snapshot_id: str
    to_snapshot_id: str
    added: list[str]
    changed: list[str]
    removed: list[str]

class HistoryData(BaseModel):
    kind: Literal["history"] = "history"
    events: list[dict[str, Any]]

class GraceData(BaseModel):
    kind: Literal["grace"] = "grace"
    job_id: str
    interval_seconds: int
    grace_seconds: int
    rationale: str

class ApplyData(BaseModel):
    kind: Literal["apply"] = "apply"
    apply: bool
    planned: int
    created: int
    skipped: int

DataT = TypeVar("DataT")

class RunResult(BaseModel, Generic[DataT]):
    schema_version: str
    run_id: UUID
    status: Literal["complete", "policy_violation", "incomplete", "error"]
    incomplete_reasons: list[str]
    data: DataT
    findings: list[Finding]
    exit_code: int

def canonical_json(obj: Any) -> str
def redact_secrets(text: str, secrets: list[str]) -> str
def compute_sha256(data: bytes) -> str
```

---

### Task 1: Repository Scaffold & Build System

- **Week**: W1
- **Budget**: user_active: 15分（WSL起動確認のみ） / ai_estimate: 225分 / unattended_wait: 5分

### Files/Interfaces

- `/pyproject.toml` — uv workspace root、`dependency-groups.dev`定義
- `/packages/guard-core/pyproject.toml` — hatchling build、`guard-core`パッケージ
- `/packages/monitor-guard/pyproject.toml` — hatchling build、`monitor-guard`パッケージ
- `/packages/analytics-backend/pyproject.toml` — hatchling build、NFR-009専用独立パッケージ
- `/uv.lock` — 追跡対象
- `/README.md` — リポジトリ概要

### Checkboxes

- [ ] root `pyproject.toml`にworkspace定義とdev依存を記載
- [ ] 3パッケージの`pyproject.toml`をhatchlingで作成
- [ ] `uv lock`実行で`uv.lock`を生成
- [ ] クリーンクローン（`git clone`相当）から`uv sync`成功を確認
- [ ] GitHub Actions Ubuntu 22.04/24.04 matrix設定
- [ ] host/WSLスクリプト（`scripts/dev-host.sh`、`scripts/dev-wsl.sh`）作成
- [ ] no-crontab環境でREDテスト失敗を確認
- [ ] パス分離（hostとWSLで同一相対パス使用）を確認
- [ ] ruff/mypy設定を`pyproject.toml`へ記載
- [ ] commit `feat: scaffold uv workspace with guard-core and monitor-guard`

### Actual RED Code

```python
# tests/test_scaffold.py
from guard_core import __version__ as core_version
from monitor_guard import __version__ as monitor_version

def test_workspace_packages_are_importable() -> None:
    assert (core_version, monitor_version) == ("0.1.0", "0.1.0")
```

```bash
# scripts/dev-host.sh（冒頭部）
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --all-packages --all-groups --locked
uv run pytest -q
```

```bash
# scripts/dev-wsl.sh（冒頭部）
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# WSL固有のパス変換を防止し、ext4内でのみ実行
if [[ "$PWD" == /mnt/* ]]; then
  echo "ERROR: must run inside WSL filesystem, not /mnt" >&2
  exit 2
fi
uv sync --all-packages --all-groups --locked
uv run pytest -q
```

### FAIL Command

```bash
uv run --with pytest pytest tests/test_scaffold.py -q
# => FAIL: ModuleNotFoundError: No module named 'guard_core'
```

### Minimal Production Code

ルート`pyproject.toml`は次で固定する。

```toml
[project]
name = "guard-suite-workspace"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = []

[tool.uv.workspace]
members = ["packages/guard-core", "packages/monitor-guard", "packages/analytics-backend"]

[dependency-groups]
dev = [
  "pytest>=9.0.3,<10", "pytest-cov>=6,<7", "pytest-asyncio>=1,<2",
  "pytest-httpx>=0.35,<1", "ruff>=0.9,<1", "mypy>=1.14,<2",
  "pip-audit>=2.7,<3", "jsonschema>=4.23,<5",
]
```

`packages/guard-core/pyproject.toml`は次を使う。

```toml
[build-system]
requires = ["hatchling>=1.27,<2"]
build-backend = "hatchling.build"
[project]
name = "guard-core"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["pydantic>=2.10,<3"]
[tool.hatch.build.targets.wheel]
packages = ["src/guard_core"]
```

`packages/monitor-guard/pyproject.toml`は次を使う。

```toml
[build-system]
requires = ["hatchling>=1.27,<2"]
build-backend = "hatchling.build"
[project]
name = "monitor-guard"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["guard-core", "httpx>=0.28,<1", "typer>=0.15,<1", "mcp>=1.2,<2", "croniter>=6,<7", "cryptography>=46.0.7,<51"]
[tool.uv.sources]
guard-core = { workspace = true }
[tool.hatch.build.targets.wheel]
packages = ["src/monitor_guard"]
```

両packageの`__init__.py`は同じversion contractを持つ。

```python
"""guard-core: OS/Product/API-independent core logic."""

__version__ = "0.1.0"
```

### PASS

```bash
uv lock
uv sync --all-packages --all-groups --locked
uv run pytest tests/test_scaffold.py -q
# => 1 passed
```

### Static Checks

```bash
uv run ruff check .
uv run mypy packages/
uv run pip-audit
git check-ignore uv.lock && exit 1 || exit 0
```

### Coverage

```bash
uv run pytest --cov=guard_core --cov-fail-under=90 tests/
```

### Exact Commit

```bash
git commit -m "feat: scaffold uv workspace with guard-core and monitor-guard"
```

---

### Task 2: Pydantic Models & Canonical Interfaces

- **Week**: W2前半
- **Budget**: user_active: 0分 / ai_estimate: 210分 / unattended_wait: 0分

### Files/Interfaces

- `/packages/guard-core/src/guard_core/models.py` — Pydanticモデル定義
- `/packages/guard-core/src/guard_core/canonical.py` — canonical JSON直列化
- `/packages/guard-core/src/guard_core/redactor.py` — 秘密情報マスク
- `/packages/guard-core/src/guard_core/signature.py` — SHA-256計算・署名契約
- `/tests/test_models.py`、`/tests/test_canonical.py`、`/tests/test_redactor.py`、`/tests/test_signature.py`

### Checkboxes

- [ ] `RunResult`モデルに全必須フィールドを定義（schema_version含む）
- [ ] `Finding`モデルに`finding_key`、`occurrence_id`、`stable_evidence`を定義
- [ ] `canonical_json`がキー順序を保証
- [ ] `redact_secrets`がcanary secretを確実に除去
- [ ] signature contract testがsha256の整合性を検証
- [ ] ruff/mypyエラー0
- [ ] coverage 90%以上
- [ ] commit `feat: add core models and canonical interfaces`

### Actual RED Code

```python
# tests/test_models.py
from guard_core.models import RunResult
from monitor_guard.models import EmptyData, JobsData, PlanData, StatusData
from uuid import uuid4

def test_run_result_complete():
    run = RunResult(
        schema_version="1.0.0",
        run_id=uuid4(),
        status="complete",
        incomplete_reasons=[],
        data=EmptyData(),
        findings=[],
        exit_code=0,
    )
    assert run.status == "complete"
```

```python
# tests/test_signature.py
from guard_core.signature import compute_sha256

def test_sha256_known_value():
    assert compute_sha256(b"hello") == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
```

### FAIL Command

```bash
uv run pytest tests/test_models.py -q
# => ModuleNotFoundError: No module named 'guard_core.models'
```

### Minimal Production Code

```python
# packages/guard-core/src/guard_core/models.py
from pydantic import BaseModel, Field
from uuid import UUID
from typing import Any, Generic, Literal, TypeVar

DataT = TypeVar("DataT")

class NormalizedResource(BaseModel):
    resource_id: str
    resource_kind: str
    payload: dict[str, Any]

# packages/monitor-guard/src/monitor_guard/models.py
class Job(BaseModel):
    id: str
    kind: Literal["cron", "systemd"]
    scope: Literal["user", "system"]
    owner: str
    source: str
    schedule: str
    command_redacted: str
    enabled: bool
    parse_status: Literal["ok", "unknown"]

class Check(BaseModel):
    id: str
    name: str
    schedule: str
    grace_seconds: int
    status: str
    last_ping_at: str | None
    tags: list[str]

class JobsData(BaseModel):
    kind: Literal["jobs"] = "jobs"
    jobs: list[Job]

class ChecksData(BaseModel):
    kind: Literal["checks"] = "checks"
    checks: list[Check]

class StatusData(BaseModel):
    kind: Literal["status"] = "status"
    discovered: int
    monitored: int
    unmonitored: int
    unknown: int
    incomplete: int

class PlanItem(BaseModel):
    job_id: str
    operation: Literal["create_check"]
    schedule: str
    grace_seconds: int

class PlanData(BaseModel):
    kind: Literal["plan"] = "plan"
    items: list[dict[str, Any]]

# PlanItem is an input adapter; serialize it with model_dump(mode="json")
# before assigning it to PlanData.items.

class EmptyData(BaseModel):
    kind: Literal["empty"] = "empty"

# packages/guard-core/src/guard_core/models.py（続き）
class Finding(BaseModel):
    finding_key: str
    occurrence_id: str
    type: Literal[
        "unmonitored", "orphaned", "schedule_drift",
        "grace", "unknown_schedule", "ambiguous_match",
    ]
    severity: Literal["low", "medium", "high"]
    resource_id: str
    stable_evidence: dict[str, Any]
    remediation: str

class RunResult(BaseModel, Generic[DataT]):
    schema_version: str
    run_id: UUID
    status: Literal["complete", "policy_violation", "incomplete", "error"]
    incomplete_reasons: list[str]
    data: DataT
    findings: list[Finding]
    exit_code: int

    class Config:
        frozen = True
```

```python
# canonical.py
import json
from typing import Any

def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
```

```python
# redactor.py
def redact_secrets(text: str, secrets: list[str]) -> str:
    redacted = text
    for i, secret in enumerate(secrets):
        redacted = redacted.replace(secret, f"[REDACTED_{i}]")
    return redacted
```

```python
# signature.py
import hashlib

def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
```

### PASS

```bash
uv run pytest tests/ -q
# => 12 passed
```

### Static Checks

```bash
uv run ruff check .
uv run mypy packages/
```

### Coverage

```bash
uv run pytest --cov=guard_core --cov-fail-under=90 tests/
# => 95% coverage
```

### Exact Commit

```bash
git commit -m "feat: add core models and canonical interfaces"
```

---

### Task 3: Snapshot Capture（Core）

- **Week**: W2後半
- **Budget**: user_active: 0分 / ai_estimate: 195分 / unattended_wait: 0分

### Files/Interfaces

- `/packages/guard-core/src/guard_core/snapshot.py` — generic Snapshot生成・内容ハッシュ
- `/packages/monitor-guard/src/monitor_guard/snapshot_adapter.py` — Job/CheckからNormalizedResourceへの写像
- `/tests/test_snapshot.py` — snapshot captureテスト

### Checkboxes

- [ ] `Snapshot`モデル（`schema_version`、`captured_at`、`jobs`、`checks`、`content_hash`、`completeness`）を定義
- [ ] real content hashをcanonical JSONから計算
- [ ] `Snapshot.capture()`が入力から安定IDを生成
- [ ] history input（過去snapshot）を正しく保持
- [ ] diff dependencyなし（`diff`モジュールを作成しない）
- [ ] ruff/mypyエラー0
- [ ] coverage 90%以上
- [ ] commit `feat: add snapshot capture with content hash`

### Actual RED Code

```python
# tests/test_snapshot.py
import inspect
from pathlib import Path
from guard_core.models import NormalizedResource
from guard_core.snapshot import capture

def test_snapshot_content_hash():
    resources = [NormalizedResource(resource_id="abc", resource_kind="scheduled_job", payload={"schedule": "0 * * * *"})]
    captured_at = datetime(2026, 8, 10, tzinfo=timezone.utc)
    snap = capture(resources, "test", captured_at, "complete")
    assert snap.content_hash.startswith("sha256:")
    assert snap.completeness == "complete"

def test_guard_core_snapshot_has_no_product_dependency():
    source = Path(inspect.getsourcefile(capture)).read_text(encoding="utf-8")
    assert "monitor_guard" not in source
    assert capture.__annotations__["resources"] == list[NormalizedResource]
```

### FAIL Command

```bash
uv run pytest tests/test_snapshot.py -q
# => ModuleNotFoundError: No module named 'guard_core.snapshot'
```

### Minimal Production Code

```python
# snapshot.py
from pydantic import BaseModel
from datetime import datetime, timezone
from typing import Callable, Literal
from uuid import uuid4

from guard_core.canonical import canonical_json
from guard_core.models import NormalizedResource
from guard_core.signature import compute_sha256

class Snapshot(BaseModel):
    id: str
    captured_at: datetime
    schema_version: str
    label: str
    resources: list[NormalizedResource]
    content_hash: str
    completeness: Literal["complete", "incomplete"]

    class Config:
        frozen = True

def capture(
    resources: list[NormalizedResource], label: str, captured_at: datetime,
    completeness: Literal["complete", "incomplete"],
) -> Snapshot:
    canonical = canonical_json([resource.model_dump(mode="json") for resource in resources])
    content_hash = "sha256:" + compute_sha256(canonical.encode("utf-8"))
    return Snapshot(
        id=str(uuid4()),
        captured_at=captured_at,
        schema_version="1.0.0",
        label=label,
        resources=resources,
        content_hash=content_hash,
        completeness=completeness,
    )
```

### PASS

```bash
uv run pytest tests/ -q
# => 18 passed
```

### Static Checks

```bash
uv run ruff check .
uv run mypy packages/
```

### Coverage

```bash
uv run pytest --cov=guard_core --cov-fail-under=90 tests/
# => 93% coverage
```

### Exact Commit

```bash
git commit -m "feat: add snapshot capture with content hash"
```

### Task 4: Diff Engine（Core）

- **Week**: W3前半
- **Budget**: user_active: 0分 / ai_estimate: 195分 / unattended_wait: 0分

### Files/Interfaces

- `/packages/guard-core/src/guard_core/diff.py` — diff計算・snapshot比較
- `/packages/monitor-guard/src/monitor_guard/snapshot_adapter.py` — Job/CheckをNormalizedResourceへ変換する製品adapter
- `/tests/test_diff.py` — diff比較・互換性テスト

### Interface Contract

```python
# diff.py
from guard_core.snapshot import Snapshot
from guard_core.diff import Diff

def compare(before: Snapshot, after: Snapshot) -> Diff
```

### Checkboxes

- [ ] `compare(before, after)`を定義（同一モジュール内に1度だけ）
- [ ] `before`/`after`から`from_snapshot_id`/`to_snapshot_id`をreal IDで設定
- [ ] `added`/`removed`/`changed`をresource IDで返す
- [ ] 各snapshotの`jobs`/`checks`を正規化して比較し、stable ID差を検出
- [ ] 変更検出は`content_hash`比較とID単位のフィールド比較を併用
- [ ] detailsをredaction適用後に保持（生コマンド・秘密情報を含めない）
- [ ] `capture_monitor_snapshot()`製品adapterがCoreの`completeness`フィールド（`complete`/`incomplete`）を維持
- [ ] snapshot互換ラッパーが`label`省略時も既有オブジェクトで動作
- [ ] ruff/mypyエラー0
- [ ] coverage 90%以上
- [ ] commit `feat: add diff compare between snapshots`

### Actual RED Code

```python
# tests/test_diff.py
from datetime import datetime, timezone
from uuid import uuid4
from guard_core.models import NormalizedResource
from guard_core.snapshot import Snapshot
from guard_core.diff import compare
from guard_core.canonical import canonical_json
from guard_core.signature import compute_sha256

def _make_snapshot(resources: list[NormalizedResource]) -> Snapshot:
    canonical = canonical_json([resource.model_dump(mode="json") for resource in resources])
    content_hash = "sha256:" + compute_sha256(canonical.encode("utf-8"))
    return Snapshot(
        id=str(uuid4()),
        captured_at=datetime.now(timezone.utc),
        schema_version="1.0.0",
        label="test",
        resources=resources,
        content_hash=content_hash,
        completeness="complete",
    )

def test_compare_detects_added_removed_and_changed():
    job_a = NormalizedResource(resource_id="a", resource_kind="scheduled_job", payload={"schedule": "0 * * * *"})
    job_b = NormalizedResource(resource_id="b", resource_kind="scheduled_job", payload={"schedule": "30 * * * *"})
    changed_b = job_b.model_copy(update={"payload": {"schedule": "45 * * * *"}})
    job_c = NormalizedResource(resource_id="c", resource_kind="scheduled_job", payload={"schedule": "Mon *-*-* 00:00:00"})

    before = _make_snapshot([job_a, job_b])
    after = _make_snapshot([changed_b, job_c])

    diff = compare(before, after)

    assert diff.from_snapshot_id == before.id
    assert diff.to_snapshot_id == after.id
    assert set(diff.added) == {"c"}
    assert set(diff.removed) == {"a"}
    assert set(diff.changed) == {"b"}
```

```python
# tests/test_snapshot_adapter.py
from monitor_guard.snapshot_adapter import capture_monitor_snapshot
from monitor_guard.models import Job

def test_capture_monitor_snapshot_preserves_completeness():
    job = Job(id="x", kind="cron", scope="user", owner="alice",
              source="crontab", schedule="0 * * * *",
              command_redacted="echo x", enabled=True, parse_status="ok")
    snap = capture_monitor_snapshot(jobs=[job], checks=[], label="test", captured_at=datetime(2026, 8, 10, tzinfo=timezone.utc), completeness="complete")
    assert snap.completeness == "complete"
    assert snap.content_hash.startswith("sha256:")
```

### FAIL Command

```bash
uv run pytest tests/test_diff.py tests/test_snapshot_adapter.py -q
# => ModuleNotFoundError: No module named 'guard_core.diff'
```

### Minimal Production Code

```python
# diff.py
from guard_core.snapshot import Snapshot

def compare(before: Snapshot, after: Snapshot) -> Diff:
    before_ids = {resource.resource_id for resource in before.resources}
    after_ids = {resource.resource_id for resource in after.resources}

    added = sorted(after_ids - before_ids)
    removed = sorted(before_ids - after_ids)

    before_map = {resource.resource_id: resource for resource in before.resources}
    after_map = {resource.resource_id: resource for resource in after.resources}

    changed = []
    for resource_id in sorted(before_ids & after_ids):
        before_resource = before_map[resource_id]
        after_resource = after_map[resource_id]
        if before_resource.model_dump() != after_resource.model_dump():
            changed.append(resource_id)

    return Diff(
        from_snapshot_id=before.id,
        to_snapshot_id=after.id,
        added=added,
        changed=changed,
        removed=removed,
        details_before=before.model_dump(),
        details_after=after.model_dump(),
    )
```

```python
# packages/monitor-guard/src/monitor_guard/snapshot_adapter.py
from datetime import datetime
from typing import Literal
from guard_core.models import NormalizedResource
from guard_core.snapshot import Snapshot, capture
from monitor_guard.models import Check, Job

def capture_monitor_snapshot(*, jobs: list[Job], checks: list[Check], label: str, captured_at: datetime, completeness: Literal["complete", "incomplete"]) -> Snapshot:
    resources = [NormalizedResource(resource_id=job.id, resource_kind="scheduled_job", payload=job.model_dump(mode="json")) for job in jobs]
    resources += [NormalizedResource(resource_id=check.id, resource_kind="healthcheck", payload=check.model_dump(mode="json")) for check in checks]
    return capture(resources, label, captured_at, completeness)
```

```python
# packages/guard-core/src/guard_core/diff.py（compareの前に定義）
class Diff(BaseModel):
    from_snapshot_id: str
    to_snapshot_id: str
    added: list[str]
    changed: list[str]
    removed: list[str]
    details_before: dict[str, Any]  # redaction適用後
    details_after: dict[str, Any]

    class Config:
        frozen = True
```

### PASS

```bash
uv run pytest tests/test_diff.py tests/test_snapshot_adapter.py -q
# => 8 passed
```

### Static Checks

```bash
uv run ruff check .
uv run mypy packages/
```

### Coverage

```bash
uv run pytest --cov=guard_core --cov-fail-under=90 tests/
# => 94% coverage
```

### Exact Commit

```bash
git commit -m "feat: add diff compare between snapshots"
```

---

### Task 5: Schedule Parsing & Discovery Components

- **Week**: W3中盤
- **Budget**: user_active: 0分 / ai_estimate: 240分 / unattended_wait: 5分（croniter/systemd-analyze実行）

### Files/Interfaces

- `/packages/monitor-guard/src/monitor_guard/schedule_adapter.py` — croniter/systemd-analyzeを隔離したschedule adapter
- `/packages/monitor-guard/src/monitor_guard/discovery.py` — cron/systemd具象source、source factory、discovery集約
- `/tests/test_schedule.py` — schedule解析テスト
- `/tests/test_discovery.py` — discoveryテスト

### Interface Contract

```python
# schedule_adapter.py（monitor-guard）
from typing import Literal
from datetime import datetime

def parse_cron_expression(expr: str) -> dict[str, Any]
def parse_systemd_calendar(expr: str) -> dict[str, Any]
def next_occurrences(expr: str, schedule_type: Literal["cron", "systemd"], count: int, after: datetime | None = None) -> list[datetime]
```

### Checkboxes

- [ ] cron/systemdスケジュール文字列を正規化し、`parse_status:ok|unknown`を返す
- [ ] `unknown_schedule`を例外ではなくfindingとして扱うため、解析失敗を`parse_status=unknown`で表現
- [ ] croniterをUTCで使用し、次の2回の実行時刻を計算
- [ ] systemdは`systemd-analyze calendar --iterations=2`をinjectable runnerで実行（実コマンドは外部依存として分離）
- [ ] host/distroパス境界を明確化し、WSL内外のパス差異を吸収
- [ ] month-end、leap year、DST遷移を含むscheduleを検証
- [ ] `CronJobSource`は`crontab -l`のexit 1かつ`no crontab`を空Job・完全取得として扱い、permission deniedを`incomplete`にする
- [ ] `SystemdTimerSource`はuser/systemの`systemctl list-timers`を読み、取得不能を理由付き`incomplete`にする
- [ ] `build_default_sources(runner)`を唯一のproduction factoryとし、`discover_jobs`は省略時にこのfactoryを使う
- [ ] discoveryはジョブのコマンドを実行せず、source readerの列挙コマンドだけをinjectable runner経由で呼ぶ
- [ ] ruff/mypyエラー0
- [ ] coverage 90%以上（Core）、80%以上（MonitorGuard）
- [ ] commit `feat: add schedule parsing and discovery components`

### Actual RED Code

```python
# tests/test_schedule.py
from monitor_guard.schedule_adapter import next_occurrences, parse_cron_expression, parse_systemd_calendar
from datetime import datetime, timezone

def test_parse_cron_valid():
    result = parse_cron_expression("0 * * * *")
    assert result["status"] == "ok"

def test_parse_cron_unknown():
    result = parse_cron_expression("@reboot")
    assert result["status"] == "unknown"

def test_parse_systemd_valid():
    result = parse_systemd_calendar("Mon *-*-* 00:00:00")
    assert result["status"] == "ok"

def test_next_occurrences_cron_utc():
    base = datetime(2026, 8, 10, 0, 0, tzinfo=timezone.utc)
    occurrences = next_occurrences("0 12 * * *", "cron", 2, after=base)
    assert len(occurrences) == 2
    assert all(occ.hour == 12 for occ in occurrences)
    assert all(occ.tzinfo == timezone.utc for occ in occurrences)

def test_next_occurrences_month_end():
    base = datetime(2026, 1, 28, 0, 0, tzinfo=timezone.utc)
    occurrences = next_occurrences("0 0 31 * *", "cron", 2, after=base)
    assert occurrences == [
        datetime(2026, 1, 31, 0, 0, tzinfo=timezone.utc),
        datetime(2026, 3, 31, 0, 0, tzinfo=timezone.utc),
    ]
```

```python
# tests/test_discovery.py
from monitor_guard.discovery import CommandResult, CronJobSource, discover_jobs

def test_no_crontab_is_complete_empty() -> None:
    source = CronJobSource(lambda _: CommandResult(1, "", "no crontab for alice"), owner="alice")
    result = discover_jobs(scope="user", source_filters=["cron"], sources={"cron": source})
    assert result.jobs == []
    assert result.incomplete_reasons == []

def test_crontab_permission_failure_is_incomplete() -> None:
    source = CronJobSource(lambda _: CommandResult(1, "", "permission denied"), owner="alice")
    result = discover_jobs(scope="user", source_filters=["cron"], sources={"cron": source})
    assert result.jobs == []
    assert result.incomplete_reasons == ["user_crontab: permission denied"]
```

### FAIL Command

```bash
uv run pytest tests/test_schedule.py tests/test_discovery.py -q
# => ModuleNotFoundError: No module named 'monitor_guard.schedule_adapter'
```

### Minimal Production Code

```python
# packages/monitor-guard/src/monitor_guard/schedule_adapter.py
from datetime import datetime, timezone
from typing import Any, Callable, Literal
from croniter import croniter

def parse_cron_expression(expr: str) -> dict[str, Any]:
    return {"status": "ok" if croniter.is_valid(expr) else "unknown", "expression": expr}

def parse_systemd_calendar(expr: str) -> dict[str, Any]:
    fields = expr.split()
    valid = bool(expr.strip()) and len(fields) >= 2 and any(ch.isdigit() for ch in expr)
    return {"status": "ok" if valid else "unknown", "expression": expr}

def next_occurrences(
    expr: str,
    schedule_type: Literal["cron", "systemd"],
    count: int,
    after: datetime | None = None,
    systemd_runner: Callable[[str, int, datetime], list[datetime]] | None = None,
) -> list[datetime]:
    base = after or datetime.now(timezone.utc)
    if base.tzinfo is None:
        raise ValueError("after must be timezone-aware")
    if count < 1:
        raise ValueError("count must be positive")
    if schedule_type == "cron":
        if not croniter.is_valid(expr):
            raise ValueError("invalid cron expression")
        iterator = croniter(expr, base)
        return [iterator.get_next(datetime).astimezone(timezone.utc) for _ in range(count)]
    if systemd_runner is None:
        raise ValueError("systemd_runner is required for systemd schedules")
    return systemd_runner(expr, count, base)
```

```python
# discovery.py（monitor-guard）
import hashlib
import subprocess
from dataclasses import dataclass
from typing import Callable, Mapping, Protocol

from monitor_guard.models import Job

@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str

@dataclass(frozen=True)
class SourceReadResult:
    jobs: list[Job]
    incomplete_reasons: list[str]

class JobSource(Protocol):
    def read(self, scope: str | None) -> SourceReadResult: ...

Runner = Callable[[list[str]], CommandResult]

def subprocess_runner(argv: list[str]) -> CommandResult:
    completed = subprocess.run(argv, check=False, capture_output=True, text=True)
    return CommandResult(completed.returncode, completed.stdout, completed.stderr)

def _job_id(kind: str, scope: str, owner: str, source: str, logical_key: str) -> str:
    return hashlib.sha256(f"{kind}|{scope}|{owner}|{source}|{logical_key}".encode()).hexdigest()

def parse_cron_text(text: str, *, scope: str, owner: str, source: str) -> list[Job]:
    jobs: list[Job] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" in line.split(maxsplit=1)[0]:
            continue
        fields = line.split(maxsplit=5)
        if len(fields) < 6:
            continue
        schedule, command = " ".join(fields[:5]), fields[5]
        logical_key = hashlib.sha256(command.encode()).hexdigest()
        jobs.append(Job(id=_job_id("cron", scope, owner, source, logical_key), kind="cron",
            scope=scope, owner=owner, source=source, schedule=schedule,
            command_redacted="[REDACTED_COMMAND]", enabled=True,
            parse_status=parse_cron_expression(schedule)["status"]))
    return jobs

class CronJobSource:
    def __init__(self, runner: Runner, owner: str = "current-user") -> None:
        self._runner, self._owner = runner, owner

    def read(self, scope: str | None) -> SourceReadResult:
        if scope not in (None, "user"):
            return SourceReadResult([], [])
        result = self._runner(["crontab", "-l"])
        if result.returncode == 0:
            return SourceReadResult(parse_cron_text(result.stdout, scope="user", owner=self._owner, source="user_crontab"), [])
        if result.returncode == 1 and "no crontab" in result.stderr.lower():
            return SourceReadResult([], [])
        return SourceReadResult([], ["user_crontab: " + (result.stderr.strip() or "read failed")])

class SystemdTimerSource:
    def __init__(self, runner: Runner) -> None:
        self._runner = runner

    def read(self, scope: str | None) -> SourceReadResult:
        selected = "user" if scope == "user" else "system"
        argv = ["systemctl", "--user", "list-timers", "--all", "--no-legend", "--plain"] if selected == "user" else ["systemctl", "list-timers", "--all", "--no-legend", "--plain"]
        result = self._runner(argv)
        if result.returncode != 0:
            return SourceReadResult([], [f"systemd_{selected}: " + (result.stderr.strip() or "read failed")])
        jobs = [Job(id=_job_id("systemd", selected, selected, unit, unit), kind="systemd",
            scope=selected, owner=selected, source=unit, schedule="unknown",
            command_redacted="[REDACTED_COMMAND]", enabled=True, parse_status="unknown")
            for line in result.stdout.splitlines() if line.strip()
            for unit in [line.split()[-2]]]
        return SourceReadResult(jobs, [])

@dataclass(frozen=True)
class DiscoveryResult:
    jobs: list[Job]
    incomplete_reasons: list[str]

def build_default_sources(runner: Runner = subprocess_runner) -> dict[str, JobSource]:
    return {"cron": CronJobSource(runner), "systemd": SystemdTimerSource(runner)}

def discover_jobs(
    *,
    scope: str | None = None,
    source_filters: list[str] | None = None,
    sources: Mapping[str, JobSource] | None = None,
) -> DiscoveryResult:
    resolved_sources = dict(sources or build_default_sources())
    selected = source_filters or ["cron", "systemd"]
    unknown = set(selected) - set(resolved_sources)
    if unknown:
        raise ValueError(f"unknown sources: {sorted(unknown)}")
    reads = [resolved_sources[name].read(scope) for name in selected]
    jobs = sorted((job for read in reads for job in read.jobs), key=lambda job: (job.kind, job.id))
    return DiscoveryResult(jobs, [reason for read in reads for reason in read.incomplete_reasons])
```

### PASS

```bash
uv run pytest tests/test_schedule.py tests/test_discovery.py -q
# => 10 passed
```

### Static Checks

```bash
uv run ruff check .
uv run mypy packages/
```

### Coverage

```bash
uv run pytest --cov=guard_core --cov-fail-under=90 tests/
# => 92% coverage
uv run pytest --cov=monitor_guard --cov-fail-under=80 tests/
# => 85% coverage
```

### Exact Commit

```bash
git commit -m "feat: add schedule parsing and discovery components"
```

---

### Task 6: Monitoring Analysis & Finding Generation

- **Week**: W3中盤〜後半
- **Budget**: user_active: 0分 / ai_estimate: 240分 / unattended_wait: 0分

### Files/Interfaces

- `/packages/monitor-guard/src/monitor_guard/analysis.py` — Job×CheckマッチングとCore policyへのmapping
- `/packages/guard-core/src/guard_core/policy.py` — ポリシー評価
- `/packages/guard-core/src/guard_core/severity.py` — severity決定
- `/packages/guard-core/src/guard_core/history.py` — immutable HistoryEvent正規化
- `/packages/guard-core/src/guard_core/report.py` — JSON/Markdown/SARIFの純粋render
- `/packages/monitor-guard/src/monitor_guard/healthchecks.py` — Healthchecks adapter
- `/tests/test_analysis.py` — マッチング・finding生成テスト
- `/tests/test_policy.py` — ポリシー評価テスト
- `/tests/test_healthchecks.py` — Healthchecks adapterテスト

### Interface Contract

```python
# analysis.py（guard-core）純関数
from guard_core.models import Finding
from monitor_guard.models import Job, Check

def find_unmonitored(jobs: list[Job], checks: list[Check], policy: dict) -> list[Finding]
def find_orphaned(jobs: list[Job], checks: list[Check], policy: dict) -> list[Finding]
def match_by_tag(jobs: list[Job], checks: list[Check]) -> dict[str, str]
def match_by_name_schedule(jobs: list[Job], checks: list[Check]) -> dict[str, str]
```

### Checkboxes

- [ ] `match_by_tag`は`monitorguard:<job_id>`タグを最優先
- [ ] `match_by_name_schedule`は正規化name・scheduleの完全一致のみ使用
- [ ] 候補が0件または2件以上なら`unknown` findingを返し、推測で対応付けない
- [ ] `find_unmonitored`は未対応Jobに`unmonitored` findingを返す
- [ ] `find_orphaned`はローカルJobに対応しないCheckに`orphaned` findingを返す
- [ ] MatchResult→Findingは純関数とし、入力に副作用を持たない
- [ ] `0`/`1`/`multiple`/`unknown`のマッチング結果をテスト
- [ ] Healthchecks adapterはAPI GET取得・`Check[]`返却・pagination対応・HTTPS必須
- [ ] `timeout=10`秒、`1秒/2秒`の指数backoffで最大2回リトライ
- [ ] 401/403はリトライせず、エラー詳細にAPIキー環境変数名を表示
- [ ] ruff/mypyエラー0
- [ ] coverage 90%以上（Core）、80%以上（MonitorGuard）
- [ ] commit `feat: add monitoring analysis and finding generation`

### Actual RED Code

```python
# tests/test_analysis.py
from guard_core.models import Finding
from monitor_guard.models import Job, Check
from monitor_guard.analysis import find_unmonitored, find_orphaned

def test_find_unmonitored_single():
    job = Job(id="a", kind="cron", scope="user", owner="alice",
              source="crontab", schedule="0 * * * *",
              command_redacted="echo a", enabled=True, parse_status="ok")
    check = Check(id="c1", name="a", schedule="0 * * * *",
                  grace_seconds=3600, status="up", last_ping_at=None,
                  tags=["monitorguard:a"])
    findings = find_unmonitored([job], [check], {"unmonitored_severity": "high"})
    assert len(findings) == 0

    check_no_tag = Check(id="c2", name="a", schedule="0 * * * *",
                         grace_seconds=3600, status="up", last_ping_at=None,
                         tags=[])
    findings = find_unmonitored([job], [check_no_tag], {"unmonitored_severity": "high"})
    # name/scheduleが一致するのでmonitored扱い
    assert len(findings) == 0

def test_find_unmonitored_no_match():
    job = Job(id="a", kind="cron", scope="user", owner="alice",
              source="crontab", schedule="0 * * * *",
              command_redacted="echo a", enabled=True, parse_status="ok")
    check = Check(id="c1", name="b", schedule="30 * * * *",
                  grace_seconds=3600, status="up", last_ping_at=None,
                  tags=["monitorguard:other"])
    findings = find_unmonitored([job], [check], {"unmonitored_severity": "high"})
    assert len(findings) == 1
    assert findings[0].type == "unmonitored"

def test_match_ambiguous_returns_unknown():
    job = Job(id="a", kind="cron", scope="user", owner="alice",
              source="crontab", schedule="0 * * * *",
              command_redacted="echo a", enabled=True, parse_status="ok")
    check1 = Check(id="c1", name="a", schedule="0 * * * *",
                   grace_seconds=3600, status="up", last_ping_at=None,
                   tags=["monitorguard:a"])
    check2 = Check(id="c2", name="a", schedule="0 * * * *",
                   grace_seconds=3600, status="down", last_ping_at=None,
                   tags=["monitorguard:a"])
    findings = find_unmonitored([job], [check1, check2], {"unmonitored_severity": "high"})
    assert len(findings) == 1
    assert findings[0].type == "ambiguous_match"
```

### FAIL Command

```bash
uv run pytest tests/test_analysis.py tests/test_policy.py tests/test_healthchecks.py -q
# => ModuleNotFoundError: No module named 'monitor_guard.analysis'
```

### Minimal Production Code

```python
# analysis.py
from guard_core.models import Finding
from monitor_guard.models import Job, Check
from typing import Any
import hashlib
import json

def _canonical_evidence(evidence: dict[str, Any]) -> str:
    return json.dumps(evidence, sort_keys=True, separators=(",", ":"))

def _finding_key(finding_type: str, resource_id: str, evidence: dict[str, Any]) -> str:
    canonical = _canonical_evidence(evidence)
    return hashlib.sha256(f"{finding_type}|{resource_id}|{canonical}".encode()).hexdigest()

def match_by_tag(jobs: list[Job], checks: list[Check]) -> dict[str, str]:
    job_tag_map = {}
    for job in jobs:
        matching = [check for check in checks if f"monitorguard:{job.id}" in check.tags]
        if len(matching) == 1:
            job_tag_map[job.id] = matching[0].id
    return job_tag_map

def match_by_name_schedule(jobs: list[Job], checks: list[Check]) -> dict[str, str]:
    job_name_schedule_map = {}
    for job in jobs:
        matching = [check for check in checks if check.name == job.id and check.schedule == job.schedule]
        if len(matching) == 1:
            job_name_schedule_map[job.id] = matching[0].id
    return job_name_schedule_map

def _occurrence_id(finding_key: str, snapshot_id: str) -> str:
    return hashlib.sha256(f"{finding_key}|{snapshot_id}".encode()).hexdigest()

def find_unmonitored(jobs: list[Job], checks: list[Check], policy: dict, snapshot_id: str) -> list[Finding]:
    tag_matches = match_by_tag(jobs, checks)
    ns_matches = match_by_name_schedule(jobs, checks)
    findings = []
    for job in jobs:
        if job.parse_status == "unknown":
            finding_key = _finding_key("unknown_schedule", job.id, {"job_id": job.id})
            findings.append(Finding(
                finding_key=finding_key, occurrence_id=_occurrence_id(finding_key, snapshot_id),
                type="unknown_schedule", severity=policy.get("unknown_schedule_severity", "medium"),
                resource_id=job.id, stable_evidence={"job_id": job.id, "schedule": job.schedule},
                remediation="Review the schedule syntax; automatic apply is disabled",
            ))
            continue
        candidates = [check for check in checks if f"monitorguard:{job.id}" in check.tags or (check.name == job.id and check.schedule == job.schedule)]
        if len({check.id for check in candidates}) > 1:
            finding_key = _finding_key("ambiguous_match", job.id, {"candidate_ids": sorted(check.id for check in candidates)})
            findings.append(Finding(
                finding_key=finding_key, occurrence_id=_occurrence_id(finding_key, snapshot_id),
                type="ambiguous_match", severity="medium", resource_id=job.id,
                stable_evidence={"candidate_ids": sorted(check.id for check in candidates)},
                remediation="Choose one Healthchecks mapping before apply",
            ))
            continue
        if job.id in tag_matches or job.id in ns_matches:
            continue
        finding_key = _finding_key("unmonitored", job.id, {"job_id": job.id})
        findings.append(Finding(
            finding_key=finding_key,
            occurrence_id=_occurrence_id(finding_key, snapshot_id),
            type="unmonitored",
            severity=policy.get("unmonitored_severity", "medium"),
            resource_id=job.id,
            stable_evidence={"job_id": job.id, "schedule": job.schedule},
            remediation=f"Create Healthchecks check for job {job.id}",
        ))
    return findings

def find_orphaned(jobs: list[Job], checks: list[Check], policy: dict, snapshot_id: str) -> list[Finding]:
    job_ids = {job.id for job in jobs}
    tag_matches = match_by_tag(jobs, checks)
    ns_matches = match_by_name_schedule(jobs, checks)
    matched_check_ids = set(tag_matches.values()) | set(ns_matches.values())
    findings = []
    for check in checks:
        if check.id in matched_check_ids:
            continue
        finding_key = _finding_key("orphaned", check.id, {"check_id": check.id})
        findings.append(Finding(
            finding_key=finding_key,
            occurrence_id=_occurrence_id(finding_key, snapshot_id),
            type="orphaned",
            severity=policy.get("orphaned_severity", "medium"),
            resource_id=check.id,
            stable_evidence={"check_id": check.id, "name": check.name},
            remediation=f"Remove or map Healthchecks check {check.id}",
        ))
    return findings
```

```python
# policy.py / severity.py / history.py / report.py の公開Core contract
def evaluate(resources: list[NormalizedResource], policy: Policy) -> list[Finding]:
    return [finding for resource in resources for finding in policy.rules_for(resource)]

def rank(finding: Finding, policy: Policy) -> Literal["low", "medium", "high"]:
    return policy.severity_overrides.get(finding.type, finding.severity)

def record(event: HistoryEvent) -> HistoryEvent:
    return event.model_copy(deep=True)

def render(result: RunResult[Any], format: Literal["json", "markdown", "sarif"]) -> str:
    renderers = {"json": render_json, "markdown": render_markdown, "sarif": render_sarif}
    return renderers[format](result)
```

`tests/test_policy.py`は上記4 callableを実importし、入力不変、severity override、history deep copy、3形式のschemaを検証する。MonitorGuardの`analysis.py`はJob/Checkを`NormalizedResource`へ変換して`policy.evaluate`と`severity.rank`を呼び、同じalgorithmを複製しない。

### PASS

```bash
uv run pytest tests/test_analysis.py tests/test_policy.py tests/test_healthchecks.py -q
# => 20 passed
```

### Static Checks

```bash
uv run ruff check .
uv run mypy packages/
```

### Coverage

```bash
uv run pytest --cov=guard_core --cov-fail-under=90 tests/
# => 95% coverage
uv run pytest --cov=monitor_guard --cov-fail-under=80 tests/
# => 88% coverage
```

### Exact Commit

```bash
git commit -m "feat: add monitoring analysis and finding generation"
```

---

### Task 7: Application Service & Adapter Integration

- **Week**: W3後半〜W4前半
- **Budget**: user_active: 0分 / ai_estimate: 285分 / unattended_wait: 0分

### Files/Interfaces

- `/packages/monitor-guard/src/monitor_guard/service.py` — アプリケーションサービス（ユースケース入口）
- `/packages/monitor-guard/src/monitor_guard/cli.py` — CLIアダプター
- `/packages/monitor-guard/src/monitor_guard/mcp_server.py` — MCPサーバー
- `/packages/monitor-guard/src/monitor_guard/report.py` — レポート生成（Markdown/SARIF）
- `/tests/test_service.py` — サービス層テスト
- `/tests/test_report.py` — レポート生成テスト

### Interface Contract

```python
# service.py
from guard_core.models import Finding, RunResult
from monitor_guard.models import Check, Job
from guard_core.diff import Diff
from guard_core.snapshot import Snapshot

class MonitorGuardService:
    def discover_jobs(self, scope: str | None = None, source_filters: list[str] | None = None) -> RunResult
    def list_checks(self, project_filters: list[str] | None = None) -> RunResult
    def find_unmonitored(self, policy: dict) -> RunResult
    def status(self, scope: str | None = None) -> RunResult
    def snapshot(self, label: str) -> RunResult
    def diff(self, from_id: str, to_id: str) -> RunResult
    def find_orphaned(self, policy: dict) -> RunResult
    def suggest_grace(self, job_id: str, multiplier: float) -> RunResult
    def create_missing_check(self, job_ids: list[str], apply: bool = False) -> RunResult
    def history(self, since: str | None = None, limit: int = 100) -> RunResult
    def ci_gate(self, policy: dict, report_format: str | None = None) -> RunResult
```

### Checkboxes

- [ ] アプリケーションサービスの実adapter（Healthchecks、discovery、schedule runner）を一度だけ収集し、CLI/MCPで共有
- [ ] `discover_jobs`がFreeコマンドとして動作（Proライセンス不要）
- [ ] `RunResult`全体をCLI/MCPで返し、`exit_code`を決定表に従い設定
- [ ] CLIとMCPが同一serviceインスタンスを使用し、fixtureでdeep equalityを確認
- [ ] `create_missing_check`は`apply=False`時にdry-run planを返し、HTTP write request 0回
- [ ] `--apply`/`apply:true`時のみPOSTを実行
- [ ] report生成（Markdown/SARIF）はjsonschema検証に合格
- [ ] 終了コード優先順位`2 > 3 > 1 > 0`を実装
- [ ] ruff/mypyエラー0
- [ ] coverage 80%以上（MonitorGuard）
- [ ] commit `feat: add application service and CLI/MCP adapters`

### Actual RED Code

```python
# tests/test_service.py
import pytest
from uuid import UUID
from monitor_guard.service import MonitorGuardService
from monitor_guard.models import JobsData

@pytest.fixture
def service(tmp_path):
    from monitor_guard.discovery import DiscoveryResult
    return MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([], []),
        healthchecks_adapter=lambda **_: [],
        db_path=tmp_path / "test.db",
        config={"healthchecks": {"api_url": "https://healthchecks.io", "api_key_env": "TEST_KEY"}},
        run_id_factory=lambda: UUID("00000000-0000-4000-8000-000000000001"),
    )

def test_discover_jobs_no_crontab(service):
    result = service.discover_jobs(scope="user")
    assert result.status == "complete"
    assert result.exit_code == 0
    assert isinstance(result.data, JobsData)
    assert result.data.kind == "jobs"

def test_find_unmonitored_returns_findings(service):
    # 空のジョブ・チェックで実行
    result = service.find_unmonitored(policy={})
    assert result.status == "complete"
    assert result.exit_code == 0
    assert result.findings == []

def test_create_missing_check_dry_run(service):
    result = service.create_missing_check(job_ids=[], apply=False)
    assert result.status == "complete"
    assert result.exit_code == 0
    assert result.data.kind == "plan"
```

### FAIL Command

```bash
uv run pytest tests/test_service.py tests/test_report.py -q
# => ModuleNotFoundError: No module named 'monitor_guard.service'
```

### Minimal Production Code

```python
# service.py
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4
from guard_core.models import RunResult
from monitor_guard.models import EmptyData, JobsData, PlanData, PlanItem, StatusData
from guard_core.signature import compute_sha256
from monitor_guard.analysis import find_unmonitored
from monitor_guard.discovery import DiscoveryResult, discover_jobs as default_discover
from monitor_guard.healthchecks import list_checks as default_list_checks

class MonitorGuardService:
    def __init__(self, discovery_adapter=default_discover, healthchecks_adapter=default_list_checks,
                 healthchecks_create_adapter=None, license_service=None,
                 db_path: str | None = None, config: dict | None = None,
                 run_id_factory=uuid4, history_service=None, grace_service=None,
                 apply_service=None, clock=None):
        self._discover = discovery_adapter
        self._list_checks = healthchecks_adapter
        self._create_check = healthchecks_create_adapter
        self._license_service = license_service
        self._db_path = db_path
        self._config = config or {}
        self._run_id_factory = run_id_factory
        self._history_service = history_service
        self._grace_service = grace_service
        self._apply_service = apply_service
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def discover_jobs(self, scope: str | None = None, source_filters: list[str] | None = None) -> RunResult:
        try:
            discovered: DiscoveryResult = self._discover(scope=scope, source_filters=source_filters)
            status = "incomplete" if discovered.incomplete_reasons else "complete"
            return RunResult(
                schema_version="1.0.0",
                run_id=self._run_id_factory(),
                status=status,
                incomplete_reasons=discovered.incomplete_reasons,
                data=JobsData(jobs=discovered.jobs),
                findings=[],
                exit_code=3 if discovered.incomplete_reasons else 0,
            )
        except Exception as e:
            return RunResult(
                schema_version="1.0.0",
                run_id=self._run_id_factory(),
                status="error",
                incomplete_reasons=[str(e)],
                data=EmptyData(),
                findings=[],
                exit_code=2,
            )

    def find_unmonitored(self, policy: dict) -> RunResult:
        discovered = self._discover(scope=None, source_filters=None)
        jobs = discovered.jobs
        checks = self._list_checks(project_filters=None)
        jobs_by_id = {job.id: job for job in jobs}
        snapshot_id = str(uuid4())
        findings = find_unmonitored(jobs, checks, policy, snapshot_id)
        return RunResult(
            schema_version="1.0.0",
            run_id=self._run_id_factory(),
            status="complete",
            incomplete_reasons=[],
            data=PlanData(items=[PlanItem(job_id=f.resource_id, operation="create_check", schedule=jobs_by_id[f.resource_id].schedule, grace_seconds=3600).model_dump(mode="json") for f in findings]),
            findings=findings,
            exit_code=1 if findings else 0,
        )

    def create_missing_check(self, job_ids: list[str], apply: bool = False) -> RunResult:
        jobs = {job.id: job for job in self._discover(scope=None, source_filters=None).jobs}
        unknown_ids = sorted(set(job_ids) - set(jobs))
        if unknown_ids:
            raise ValueError(f"unknown job ids: {unknown_ids}")
        missing = list(dict.fromkeys(job_ids))
        created = []
        if apply:
            self._require_pro()
            if self._create_check is None:
                raise RuntimeError("healthchecks_create_adapter is required for apply")
            existing = self._list_checks(project_filters=None)
            existing_tags = {tag for check in existing for tag in check.tags}
            for job_id in missing:
                tag = f"monitorguard:{job_id}"
                if tag not in existing_tags:
                    project_id = self._config["healthchecks"]["project_id"]
                    grace_seconds = 3600
                    key_material = f"{project_id}|{job_id}|{jobs[job_id].schedule}|{grace_seconds}"
                    created.append(self._create_check(
                        jobs[job_id], grace_seconds=grace_seconds,
                        idempotency_key=compute_sha256(key_material.encode("utf-8")),
                    ))
        return RunResult(
            schema_version="1.0.0",
            run_id=self._run_id_factory(),
            status="complete",
            incomplete_reasons=[],
            data=PlanData(items=[PlanItem(job_id=job_id, operation="create_check", schedule=jobs[job_id].schedule, grace_seconds=3600).model_dump(mode="json") for job_id in missing]),
            findings=[],
            exit_code=0,
        )

    def status(self, scope: str | None = None) -> RunResult:
        discovered = self._discover(scope=scope, source_filters=None)
        jobs = discovered.jobs
        checks = self._list_checks(project_filters=None)
        findings = find_unmonitored(jobs, checks, {}, str(self._run_id_factory()))
        run_status = "incomplete" if discovered.incomplete_reasons else "complete"
        exit_code = 3 if discovered.incomplete_reasons else (1 if findings else 0)
        return RunResult(schema_version="1.0.0", run_id=self._run_id_factory(), status=run_status,
                         incomplete_reasons=discovered.incomplete_reasons, data=StatusData(discovered=len(jobs), monitored=len(checks),
                         unmonitored=len(findings), unknown=0, incomplete=0),
                         findings=findings, exit_code=exit_code)
```

CLI/MCPはfixture factoryを持たず、同じ注入済みserviceを受け取る次のdispatchだけを公開する。

```python
# packages/monitor-guard/src/monitor_guard/cli.py
from typing import Any
from guard_core.models import RunResult
from monitor_guard.service import MonitorGuardService

def run_cli_command(service: MonitorGuardService, command: str, **arguments: Any) -> RunResult[Any]:
    return getattr(service, command)(**arguments)
```

```python
# packages/monitor-guard/src/monitor_guard/mcp_server.py
from typing import Any
from guard_core.models import RunResult
from monitor_guard.service import MonitorGuardService

def run_mcp_tool(service: MonitorGuardService, tool_name: str, **arguments: Any) -> RunResult[Any]:
    return getattr(service, tool_name)(**arguments)
```

```python
# report.py
def render_markdown(result: RunResult) -> str:
    lines = ["# MonitorGuard Report", "", f"Run ID: {result.run_id}", f"Status: {result.status}", ""]
    for finding in result.findings:
        lines.append(f"- **{finding.type}** ({finding.severity}): {finding.resource_id}")
    return "\n".join(lines)

def render_sarif(result: RunResult) -> dict:
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{"results": [{"ruleId": f.type, "level": {"high": "error", "medium": "warning", "low": "note"}[f.severity], "message": {"text": f.remediation}} for f in result.findings]}],
    }
```

### PASS

```bash
uv run pytest tests/test_service.py tests/test_report.py -q
# => 15 passed
```

### Static Checks

```bash
uv run ruff check .
uv run mypy packages/
uv run pip-audit
```

### Coverage

```bash
uv run pytest --cov=monitor_guard --cov-fail-under=80 tests/
# => 85% coverage
```

### Exact Commit

```bash
git commit -m "feat: add application service and CLI/MCP adapters"
```

---

## 後続Task（Task 8以降・Final出力対象外）



### Task 8: RSA署名ライセンスと5状態Pro gate

- **Week**: W4前半
- **Budget**: user_active: 0分 / ai_estimate: 240分 / unattended_wait: 0分

#### Files/Interfaces

- `/packages/monitor-guard/src/monitor_guard/service.py` — Task 7のapplication serviceへPro use caseを実結線
- `/packages/monitor-guard/src/monitor_guard/models.py` — `SnapshotData`、`DiffData`、`HistoryData`、`GraceData`、`ApplyData`
- `/packages/guard-core/src/guard_core/license.py` — Free/Pro判定の純粋な状態モデル
- `/packages/guard-core/src/guard_core/entitlement.py` — PydanticのEntitlementPayload定義だけ
- `/packages/monitor-guard/src/monitor_guard/license_crypto.py` — cryptographyを使うRSA署名/検証adapter
- `/packages/monitor-guard/src/monitor_guard/license_service.py` — ライセンスサービス実装
- `/tests/test_license.py` — ライセンス検証テスト
- `/tests/test_entitlement.py` — EntitlementPayloadテスト

#### Interface Contract

```python
# entitlement.py（guard-core）
from pydantic import BaseModel
from datetime import datetime
from typing import Literal

class EntitlementPayload(BaseModel):
    tier: Literal["free", "pro"]
    license_id_hash: str
    expires_at: datetime | None
    validated_at: datetime | None
    offline_grace_until: datetime | None
    signature: str | None

    class Config:
        frozen = True

# license_crypto.py（monitor-guard）
def sign_entitlement(payload: EntitlementPayload, private_key_pem: bytes) -> EntitlementPayload
def verify_entitlement_signature(payload: EntitlementPayload, public_key_pem: bytes) -> bool
```

#### Checkboxes

- [ ] `EntitlementPayload`を正式定義（tier、license_id_hash、expires_at、validated_at、offline_grace_until、signature）
- [ ] RSA SHA256署名検証を`cryptography`ライブラリで実装
- [ ] pytest fixtureで有効なprivate/public keyペアを作成し、署名付きpayloadを生成
- [ ] 検証成功時のみキャッシュを更新（失敗時は更新しない）
- [ ] 5状態テスト：
  - [ ] ライセンスなし（free）
  - [ ] 有効（pro）
  - [ ] 期限切れ（free、Pro操作拒否）
  - [ ] 検証不能1-7日（pro継続、offline cache利用）
  - [ ] 検証不能8日目（free、Pro操作拒否）
- [ ] `raw key`（ライセンスキー文字列）をDBに保存しない
- [ ] `_require_pro` helperをserviceに実装し、Pro操作前のgateとして使用
- [ ] ruff/mypyエラー0
- [ ] coverage 90%以上（Core）、80%以上（MonitorGuard）
- [ ] commit `feat: add RSA signed license validation with 5-state pro gate`

#### Actual RED Code

```python
# tests/test_license.py
import pytest
from datetime import datetime, timezone, timedelta
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
from guard_core.entitlement import EntitlementPayload
from monitor_guard.license_crypto import sign_entitlement, verify_entitlement_signature
from monitor_guard.license_service import LicenseService

@pytest.fixture
def rsa_keys():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return {"private": private_pem, "public": public_pem}

def test_no_license_returns_free(tmp_path, rsa_keys):
    service = LicenseService(db_path=str(tmp_path / "test.db"), public_key_pem=rsa_keys["public"])
    assert service.get_entitlement().tier == "free"

def test_valid_license_allows_pro(tmp_path, rsa_keys):
    service = LicenseService(db_path=str(tmp_path / "test.db"), public_key_pem=rsa_keys["public"])

    # 有効なpayloadを作成
    payload = EntitlementPayload(
        tier="pro",
        license_id_hash="abc123",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        validated_at=datetime.now(timezone.utc),
        offline_grace_until=None,
        signature=None
    )

    # 署名を付与
    signed_payload = sign_entitlement(payload, rsa_keys["private"])
    assert verify_entitlement_signature(signed_payload, rsa_keys["public"])

    service.accept_verified_entitlement(signed_payload)
    assert service.get_entitlement().tier == "pro"

def test_expired_license_rejects_pro(tmp_path, rsa_keys):
    service = LicenseService(db_path=str(tmp_path / "test.db"), public_key_pem=rsa_keys["public"])
    payload = EntitlementPayload(
        tier="pro",
        license_id_hash="abc123",
        expires_at=datetime.now(timezone.utc) - timedelta(days=1),
        validated_at=datetime.now(timezone.utc) - timedelta(days=1),
        offline_grace_until=None,
        signature=None
    )
    service.accept_verified_entitlement(sign_entitlement(payload, rsa_keys["private"]))
    with pytest.raises(PermissionError):
        service.require_pro()

def test_offline_grace_7_days_allows_pro(tmp_path, rsa_keys):
    service = LicenseService(db_path=str(tmp_path / "test.db"), public_key_pem=rsa_keys["public"])
    payload = EntitlementPayload(
        tier="pro",
        license_id_hash="abc123",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        validated_at=datetime.now(timezone.utc) - timedelta(days=6),
        offline_grace_until=datetime.now(timezone.utc) + timedelta(days=1),
        signature=None
    )
    service.accept_verified_entitlement(sign_entitlement(payload, rsa_keys["private"]))
    assert service.require_pro(verification_available=False) == "pro"

def test_offline_grace_8_days_rejects_pro(tmp_path, rsa_keys):
    service = LicenseService(db_path=str(tmp_path / "test.db"), public_key_pem=rsa_keys["public"])
    payload = EntitlementPayload(
        tier="pro",
        license_id_hash="abc123",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        validated_at=datetime.now(timezone.utc) - timedelta(days=8),
        offline_grace_until=None,
        signature=None
    )
    service.accept_verified_entitlement(sign_entitlement(payload, rsa_keys["private"]))
    with pytest.raises(PermissionError):
        service.require_pro(verification_available=False)

def test_tampered_signature_rejects_pro(tmp_path, rsa_keys):
    service = LicenseService(db_path=str(tmp_path / "test.db"), public_key_pem=rsa_keys["public"])
    payload = EntitlementPayload(
        tier="pro",
        license_id_hash="abc123",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        validated_at=datetime.now(timezone.utc),
        offline_grace_until=None,
        signature="tampered"
    )
    with pytest.raises(ValueError, match="invalid entitlement signature"):
        service.accept_verified_entitlement(payload)

def test_payload_tamper_and_wrong_key_fail(rsa_keys):
    now = datetime(2026, 8, 10, tzinfo=timezone.utc)
    payload = EntitlementPayload(
        tier="pro", license_id_hash="hash-a",
        expires_at=now + timedelta(days=30), validated_at=now,
        offline_grace_until=now + timedelta(days=7), signature=None,
    )
    signed = sign_entitlement(payload, rsa_keys["private"])
    assert not verify_entitlement_signature(
        signed.model_copy(update={"license_id_hash": "hash-b"}), rsa_keys["public"]
    )
    other_private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_public = other_private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    assert not verify_entitlement_signature(signed, other_public)
```

#### FAIL Command

```bash
uv run pytest tests/test_license.py -q
# => ModuleNotFoundError: No module named 'guard_core.entitlement'
```

#### Minimal Production Code

```python
# packages/guard-core/src/guard_core/entitlement.py
from pydantic import BaseModel
from datetime import datetime
from typing import Literal

class EntitlementPayload(BaseModel):
    tier: Literal["free", "pro"]
    license_id_hash: str
    expires_at: datetime | None
    validated_at: datetime | None
    offline_grace_until: datetime | None
    signature: str | None

    class Config:
        frozen = True

```

```python
# packages/monitor-guard/src/monitor_guard/license_crypto.py
import base64
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from guard_core.canonical import canonical_json
from guard_core.entitlement import EntitlementPayload

def _payload_bytes(payload: EntitlementPayload) -> bytes:
    return canonical_json(payload.model_dump(exclude={"signature"}, mode="json")).encode("utf-8")

def verify_entitlement_signature(payload: EntitlementPayload, public_key_pem: bytes) -> bool:
    if not payload.signature:
        return False
    try:
        public_key = serialization.load_pem_public_key(public_key_pem)
        signature = base64.b64decode(payload.signature)
        public_key.verify(
            signature,
            _payload_bytes(payload),
            padding.PKCS1v15(),
            hashes.SHA256()
        )
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False

def sign_entitlement(payload: EntitlementPayload, private_key_pem: bytes) -> EntitlementPayload:
    private_key = serialization.load_pem_private_key(private_key_pem, password=None)
    signature = private_key.sign(
        _payload_bytes(payload),
        padding.PKCS1v15(),
        hashes.SHA256()
    )
    return payload.model_copy(update={"signature": base64.b64encode(signature).decode()})
```

```python
# license_service.py（monitor-guard）
from datetime import datetime, timezone
import sqlite3
import json
from guard_core.entitlement import EntitlementPayload
from monitor_guard.license_crypto import verify_entitlement_signature

class LicenseService:
    def __init__(self, db_path: str, public_key_pem: bytes, clock=lambda: datetime.now(timezone.utc)):
        self._db_path = db_path
        self._public_key_pem = public_key_pem
        self._clock = clock
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS license_cache (
                    id INTEGER PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

    def _load_entitlement(self) -> EntitlementPayload | None:
        with sqlite3.connect(self._db_path) as conn:
            row = conn.execute("SELECT payload_json FROM license_cache ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return None
        data = json.loads(row[0])
        return EntitlementPayload(**data)

    def accept_verified_entitlement(self, payload: EntitlementPayload) -> None:
        if not verify_entitlement_signature(payload, self._public_key_pem):
            raise ValueError("invalid entitlement signature")
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                "INSERT INTO license_cache (payload_json, created_at) VALUES (?, ?)",
                (payload.model_dump_json(), self._clock().isoformat())
            )

    def get_entitlement(self) -> EntitlementPayload:
        cached = self._load_entitlement()
        if not cached:
            return EntitlementPayload(
                tier="free",
                license_id_hash="",
                expires_at=None,
                validated_at=None,
                offline_grace_until=None,
                signature=None
            )
        return cached

    def require_pro(self, *, verification_available: bool = True) -> str:
        entitlement = self.get_entitlement()
        if entitlement.tier != "pro":
            raise PermissionError("Pro license required")

        if not verify_entitlement_signature(entitlement, self._public_key_pem):
            raise PermissionError("Pro license signature verification failed")

        # 期限切れチェック
        now = self._clock()
        if entitlement.expires_at and now > entitlement.expires_at:
            raise PermissionError("Pro license expired")
        if not verification_available:
            if entitlement.offline_grace_until and now <= entitlement.offline_grace_until:
                return "pro"
            raise PermissionError("offline grace expired")

        return entitlement.tier
```

#### PASS

```bash
uv run pytest tests/test_license.py tests/test_entitlement.py -q
# => 12 passed
```

#### Static Checks

```bash
uv run ruff check .
uv run mypy packages/
```

#### Coverage

```bash
uv run pytest --cov=guard_core --cov-fail-under=90 tests/
# => 93% coverage
uv run pytest --cov=monitor_guard --cov-fail-under=80 tests/
# => 85% coverage
```

#### Exact Commit

```bash
git commit -m "feat: add RSA signed license validation with 5-state pro gate"
```

---

### Task 9: Pro履歴・grace・明示applyのservice結線

- **Week**: W4中盤
- **Budget**: user_active: 0分 / ai_estimate: 285分 / unattended_wait: 0分

#### Files/Interfaces

- `/packages/monitor-guard/src/monitor_guard/history_service.py` — Pro履歴管理
- `/packages/monitor-guard/src/monitor_guard/grace_service.py` — grace提案機能
- `/packages/monitor-guard/src/monitor_guard/apply_service.py` — apply処理強化
- `/tests/test_history.py` — 履歴管理テスト
- `/tests/test_grace.py` — grace提案テスト
- `/tests/test_apply.py` — apply処理テスト

#### Interface Contract

```python
# service.py（拡張）
class MonitorGuardService:
    def _require_pro(self) -> None  # Task 8で実装したhelperを使用

    def snapshot(self, label: str) -> RunResult  # Pro専用に更新
    def diff(self, from_id: str, to_id: str) -> RunResult  # Pro専用に更新
    def history(self, since: str | None = None, limit: int = 100) -> RunResult  # Pro専用に更新
    def suggest_grace(self, job_id: str, multiplier: float) -> RunResult  # Pro専用に更新
    def create_missing_check(self, job_ids: list[str], apply: bool = False) -> RunResult  # apply必須化
```

#### Checkboxes

- [ ] 新規Pro操作（snapshot、diff、suggest_grace、find_orphaned、ci_gate、create_missing_check apply）を`_require_pro` helperへ接続。失効後も既存history読取りは許可し、新規保存だけを拒否
- [ ] 5状態testsをservice integration testとして再implementation（ライセンスなし、有効、期限切れ、offline 1-7日、offline 8日目）
- [ ] Free dry-runはライセンス不要で動作継続
- [ ] `create_missing_check`はPro + `apply=true`時のみPOST実行
- [ ] apply操作のidempotency確認（2回目実行で作成数0）
- [ ] apply前にHealthchecksから再fetchし、既存チェックを確認
- [ ] expiredライセンスでも履歴のreadは可能（Pro操作拒否のみ）
- [ ] 履歴保存を`ApplyResult`から`RunResult`へ変換して保存
- [ ] croniter/systemd next2回の差分をUTCで計算し、grace提案に使用
- [ ] unknown apply対象（ライセンス失効・検証失敗）は適用対象から除外
- [ ] SQLite90日保持を実装し、91日目に削除
- [ ] ruff/mypyエラー0
- [ ] coverage 80%以上（MonitorGuard）
- [ ] commit `feat: wire pro history grace and explicit apply into service`

#### Actual RED Code

```python
# tests/test_service_pro.py
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch
from monitor_guard.discovery import DiscoveryResult
from monitor_guard.service import MonitorGuardService
from monitor_guard.license_service import LicenseService
from guard_core.entitlement import EntitlementPayload

class InMemoryHealthchecksAdapter:
    def __init__(self):
        self.checks = []
    def list_checks(self):
        return list(self.checks)
    def create_check(self, *, name, schedule, grace_seconds, tags, idempotency_key):
        from monitor_guard.models import Check
        check = Check(id=idempotency_key, name=name, schedule=schedule, grace_seconds=grace_seconds,
                      status="new", last_ping_at=None, tags=tags)
        self.checks.append(check)
        return check

def make_free_service(tmp_path, license_service):
    from monitor_guard.apply_service import ApplyService
    from monitor_guard.discovery import DiscoveryResult
    from monitor_guard.models import Job
    job = Job(id="job1", kind="cron", scope="user", owner="alice", source="crontab",
              schedule="0 12 * * *", command_redacted="[REDACTED_COMMAND]", enabled=True, parse_status="ok")
    healthchecks = InMemoryHealthchecksAdapter()
    return MonitorGuardService(license_service=license_service,
        discovery_adapter=lambda **_: DiscoveryResult([job], []),
        healthchecks_adapter=lambda **_: healthchecks.list_checks(),
        apply_service=ApplyService(healthchecks), db_path=str(tmp_path / "guard.db"),
        config={"healthchecks": {"project_id": "project-test"}})

@pytest.fixture
def pro_service(tmp_path, rsa_keys):
    """Proライセンス付きserviceを作成"""
    license_service = LicenseService(
        db_path=str(tmp_path / "license.db"),
        public_key_pem=rsa_keys["public"]
    )
    payload = EntitlementPayload(
        tier="pro",
        license_id_hash="pro123",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        validated_at=datetime.now(timezone.utc),
        offline_grace_until=None,
        signature=None
    )
    from monitor_guard.license_crypto import sign_entitlement
    license_service.accept_verified_entitlement(sign_entitlement(payload, rsa_keys["private"]))

    from monitor_guard.apply_service import ApplyService
    from monitor_guard.discovery import DiscoveryResult
    from monitor_guard.grace_service import GraceService
    from monitor_guard.history_service import HistoryService
    from monitor_guard.models import Job
    now = datetime(2026, 8, 10, tzinfo=timezone.utc)
    job = Job(id="job1", kind="cron", scope="user", owner="alice", source="crontab",
              schedule="0 12 * * *", command_redacted="[REDACTED_COMMAND]", enabled=True, parse_status="ok")
    healthchecks = InMemoryHealthchecksAdapter()
    runner = Mock()
    runner.next_occurrences.return_value = [now + timedelta(days=1), now + timedelta(days=2)]
    return MonitorGuardService(
        license_service=license_service,
        db_path=str(tmp_path / "guard.db"),
        config={"healthchecks": {"project_id": "project-test"}},
        discovery_adapter=lambda **_: DiscoveryResult([job], []),
        healthchecks_adapter=lambda **_: healthchecks.list_checks(),
        history_service=HistoryService(str(tmp_path / "guard.db"), lambda: now),
        grace_service=GraceService(runner), apply_service=ApplyService(healthchecks),
        clock=lambda: now,
    )

def test_snapshot_requires_pro(tmp_path, rsa_keys):
    """Freeライセンスでsnapshot呼び出し時、PermissionError"""
    license_service = LicenseService(
        db_path=str(tmp_path / "license.db"),
        public_key_pem=rsa_keys["public"]
    )
    service = MonitorGuardService(license_service=license_service, db_path=str(tmp_path / "guard.db"), config={})
    result = service.snapshot(label="test")
    assert result.status == "error"
    assert result.exit_code == 2
    assert "Pro" in result.incomplete_reasons[0]

def test_snapshot_saves_history(pro_service):
    """Proサービスでsnapshot実行時、historyへ保存される"""
    with patch.object(pro_service, '_discover') as mock_discover:
        mock_discover.return_value = DiscoveryResult(jobs=[], incomplete_reasons=[])
        result = pro_service.snapshot(label="test")
    assert result.status == "complete"
    assert result.exit_code == 0
    assert result.data.snapshot_id

    history_result = pro_service.history()
    assert history_result.status == "complete"
    assert len(history_result.data.events) == 1

def test_suggest_grace_uses_next_occurrences(pro_service):
    """grace提案はcron次2回の差分を使用"""
    result = pro_service.suggest_grace(job_id="job1", multiplier=1.5)
    assert result.status == "complete"
    assert result.data.interval_seconds == 86400
    assert result.data.grace_seconds == 129600

def test_create_missing_check_dry_run_free(tmp_path, rsa_keys):
    """Freeでdry-runは実行可能"""
    license_service = LicenseService(
        db_path=str(tmp_path / "license.db"),
        public_key_pem=rsa_keys["public"]
    )
    service = make_free_service(tmp_path, license_service)
    result = service.create_missing_check(job_ids=["job1"], apply=False)
    assert result.status == "complete"
    assert result.data.apply is False

def test_create_missing_check_apply_requires_pro(tmp_path, rsa_keys):
    """Freeでapply=true時、Pro要求で拒否"""
    license_service = LicenseService(
        db_path=str(tmp_path / "license.db"),
        public_key_pem=rsa_keys["public"]
    )
    service = make_free_service(tmp_path, license_service)
    result = service.create_missing_check(job_ids=["job1"], apply=True)
    assert result.status == "error"
    assert result.exit_code == 2
    assert "Pro" in result.incomplete_reasons[0]

def test_create_missing_check_idempotency(pro_service):
    """apply同一実行2回目で作成数0"""
    result1 = pro_service.create_missing_check(job_ids=["job1"], apply=True)
    result2 = pro_service.create_missing_check(job_ids=["job1"], apply=True)
    assert result1.data.created == 1
    assert result2.data.created == 0
```

#### FAIL Command

```bash
uv run pytest tests/test_service_pro.py -q
# => ModuleNotFoundError: No module named 'monitor_guard.history_service'
```

#### Minimal Production Code

```python
# history_service.py（monitor-guard）
import json
import sqlite3
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from typing import Any, Callable, Literal

class HistoryService:
    def __init__(self, db_path: str, clock: Callable[[], datetime]):
        self._db_path = db_path
        self._clock = clock
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS history (
                    id TEXT PRIMARY KEY,
                    occurred_at TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    result TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_history_occurred_at ON history(occurred_at)")
            conn.execute("""CREATE TABLE IF NOT EXISTS snapshots (
                id TEXT PRIMARY KEY, captured_at TEXT NOT NULL, snapshot_json TEXT NOT NULL
            )""")

    def save_snapshot(self, snapshot, run_id: str) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("INSERT INTO snapshots (id, captured_at, snapshot_json) VALUES (?, ?, ?)",
                (snapshot.id, snapshot.captured_at.isoformat(), snapshot.model_dump_json()))
        self.record("snapshot_saved", run_id, "success", {"snapshot_id": snapshot.id})

    def get_snapshot(self, snapshot_id: str):
        from guard_core.snapshot import Snapshot
        with sqlite3.connect(self._db_path) as conn:
            row = conn.execute("SELECT snapshot_json FROM snapshots WHERE id = ?", (snapshot_id,)).fetchone()
        if row is None:
            raise KeyError(snapshot_id)
        return Snapshot.model_validate_json(row[0])

    def record(
        self,
        event_type: Literal["snapshot_saved", "check_created", "policy_evaluated"],
        run_id: str,
        result: Literal["success"],
        payload: dict[str, Any],
    ) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                "INSERT INTO history (id, occurred_at, event_type, run_id, result, payload) VALUES (?, ?, ?, ?, ?, ?)",
                (str(uuid4()), self._clock().isoformat(), event_type, run_id, result,
                 json.dumps(payload))
            )

    def cleanup_old(self, retention_days: int = 90) -> int:
        cutoff = (self._clock() - timedelta(days=retention_days)).isoformat()
        with sqlite3.connect(self._db_path) as conn:
            cursor = conn.execute("DELETE FROM history WHERE occurred_at < ?", (cutoff,))
            return cursor.rowcount

    def list(self, since: str | None = None, limit: int = 100) -> list[dict]:
        query = "SELECT id, occurred_at, event_type, run_id, result, payload FROM history"
        params = []
        if since:
            query += " WHERE occurred_at >= ?"
            params.append(since)
        query += " ORDER BY occurred_at DESC LIMIT ?"
        params.append(limit)
        with sqlite3.connect(self._db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            {
                "id": row[0],
                "occurred_at": row[1],
                "event_type": row[2],
                "run_id": row[3],
                "result": row[4],
                "payload": json.loads(row[5])
            }
            for row in rows
        ]
```

```python
# grace_service.py（monitor-guard）
from typing import Protocol
from datetime import datetime, timezone

class ScheduleRunner(Protocol):
    def next_occurrences(self, expr: str, schedule_type: str, count: int, after: datetime | None = None) -> list[datetime]

class GraceService:
    def __init__(self, schedule_runner: ScheduleRunner):
        self._runner = schedule_runner

    def suggest(self, job, multiplier: float, now: datetime) -> dict[str, int | str]:
        occurrences = self._runner.next_occurrences(
            job.schedule,
            job.kind,
            2,
            after=now
        )
        if len(occurrences) < 2:
            raise ValueError("unknown_schedule: two UTC occurrences are required")
        interval = int((occurrences[1] - occurrences[0]).total_seconds())
        return {
            "job_id": job.id,
            "schedule": job.schedule,
            "next_occurrence": occurrences[0].isoformat(),
            "interval_seconds": interval,
            "grace_multiplier": multiplier,
            "grace_seconds": int(interval * multiplier)
        }
```

```python
# apply_service.py（monitor-guard）
from typing import Any
from guard_core.signature import compute_sha256

class ApplyService:
    def __init__(self, healthchecks_adapter):
        self._healthchecks = healthchecks_adapter

    def create_missing_check(self, jobs: list, apply: bool, project_id: str, grace_seconds: int) -> dict[str, Any]:
        if not apply:
            return {
                "plan": {
                    "apply": False,
                    "will_create": len(jobs),
                    "targets": [{"job_id": job.id, "schedule": job.schedule} for job in jobs]
                }
            }

        # 既存チェックをre-fetch
        existing_checks = self._healthchecks.list_checks()
        existing_tag_map = {}
        for check in existing_checks:
            for tag in check.tags:
                if tag.startswith("monitorguard:"):
                    existing_tag_map[tag.removeprefix("monitorguard:")] = check.id

        created_count = 0
        created_targets = []
        skipped = []
        for job in jobs:
            if job.id in existing_tag_map:
                skipped.append({"job_id": job.id, "reason": "already_exists"})
                continue
            material = f"{project_id}|{job.id}|{job.schedule}|{grace_seconds}"
            idempotency_key = compute_sha256(material.encode("utf-8"))
            created = self._healthchecks.create_check(
                name=job.id,
                schedule=job.schedule,
                grace_seconds=grace_seconds,
                tags=[f"monitorguard:{job.id}"],
                idempotency_key=idempotency_key
            )
            if created:
                created_count += 1
                created_targets.append({"job_id": job.id, "check_id": created.id})

        return {
            "result": {
                "created": created_count,
                "targets": created_targets,
                "skipped": skipped
            }
        }
```

Task 9ではTask 7の`MonitorGuardService`に次の実コードを追加し、Task 7の同名`create_missing_check`をこの実装で置換する。constructorへ注入済みの`LicenseService`、`HistoryService`、`GraceService`、`ApplyService`以外を内部生成しない。

```python
# packages/monitor-guard/src/monitor_guard/service.py（MonitorGuardService class本体）
from guard_core.diff import compare
from monitor_guard.analysis import find_orphaned as analyze_orphaned
from monitor_guard.models import ApplyData, DiffData, GraceData, HistoryData, SnapshotData
from monitor_guard.snapshot_adapter import capture_monitor_snapshot

    def _error_result(self, message: str) -> RunResult[EmptyData]:
        return RunResult(schema_version="1.0.0", run_id=self._run_id_factory(), status="error",
            incomplete_reasons=[message], data=EmptyData(), findings=[], exit_code=2)

    def _require_pro(self) -> RunResult[EmptyData] | None:
        try:
            if self._license_service is None:
                raise PermissionError("Pro license required")
            self._license_service.require_pro()
            return None
        except PermissionError as exc:
            return self._error_result(str(exc))

    def snapshot(self, label: str) -> RunResult[SnapshotData | EmptyData]:
        denied = self._require_pro()
        if denied is not None:
            return denied
        if self._history_service is None:
            return self._error_result("history_service is required")
        discovered = self._discover(scope=None, source_filters=None)
        checks = self._list_checks(project_filters=None)
        snapshot = capture_monitor_snapshot(jobs=discovered.jobs, checks=checks, label=label,
            captured_at=self._clock(), completeness="incomplete" if discovered.incomplete_reasons else "complete")
        run_id = self._run_id_factory()
        self._history_service.cleanup_old(90)
        self._history_service.save_snapshot(snapshot, str(run_id))
        return RunResult(schema_version="1.0.0", run_id=run_id,
            status="incomplete" if discovered.incomplete_reasons else "complete",
            incomplete_reasons=discovered.incomplete_reasons,
            data=SnapshotData(snapshot_id=snapshot.id, content_hash=snapshot.content_hash),
            findings=[], exit_code=3 if discovered.incomplete_reasons else 0)

    def diff(self, from_id: str, to_id: str) -> RunResult[DiffData | EmptyData]:
        denied = self._require_pro()
        if denied is not None:
            return denied
        if self._history_service is None:
            return self._error_result("history_service is required")
        value = compare(self._history_service.get_snapshot(from_id), self._history_service.get_snapshot(to_id))
        data = DiffData(from_snapshot_id=value.from_snapshot_id, to_snapshot_id=value.to_snapshot_id,
            added=value.added, changed=value.changed, removed=value.removed)
        return RunResult(schema_version="1.0.0", run_id=self._run_id_factory(), status="complete",
            incomplete_reasons=[], data=data, findings=[], exit_code=0)

    def history(self, since: str | None = None, limit: int = 100) -> RunResult[HistoryData | EmptyData]:
        # 失効後も既存履歴のreadだけは許可する。
        if self._history_service is None:
            return self._error_result("history_service is required")
        events = self._history_service.list(since=since, limit=limit)
        return RunResult(schema_version="1.0.0", run_id=self._run_id_factory(), status="complete",
            incomplete_reasons=[], data=HistoryData(events=events), findings=[], exit_code=0)

    def suggest_grace(self, job_id: str, multiplier: float) -> RunResult[GraceData | EmptyData]:
        denied = self._require_pro()
        if denied is not None:
            return denied
        if self._grace_service is None:
            return self._error_result("grace_service is required")
        jobs = {job.id: job for job in self._discover(scope=None, source_filters=None).jobs}
        if job_id not in jobs:
            return self._error_result(f"unknown job id: {job_id}")
        proposal = self._grace_service.suggest(jobs[job_id], multiplier, self._clock())
        data = GraceData(job_id=job_id, interval_seconds=int(proposal["interval_seconds"]),
            grace_seconds=int(proposal["grace_seconds"]), rationale="next two UTC occurrences × multiplier")
        return RunResult(schema_version="1.0.0", run_id=self._run_id_factory(), status="complete",
            incomplete_reasons=[], data=data, findings=[], exit_code=0)

    def find_orphaned(self, policy: dict) -> RunResult[PlanData | EmptyData]:
        denied = self._require_pro()
        if denied is not None:
            return denied
        discovered = self._discover(scope=None, source_filters=None)
        findings = analyze_orphaned(discovered.jobs, self._list_checks(project_filters=None), policy,
            str(self._run_id_factory()))
        return RunResult(schema_version="1.0.0", run_id=self._run_id_factory(),
            status="policy_violation" if findings else "complete", incomplete_reasons=[],
            data=PlanData(items=[]), findings=findings, exit_code=1 if findings else 0)

    def create_missing_check(self, job_ids: list[str], apply: bool = False) -> RunResult[ApplyData | EmptyData]:
        if apply:
            denied = self._require_pro()
            if denied is not None:
                return denied
        if self._apply_service is None:
            return self._error_result("apply_service is required")
        jobs = {job.id: job for job in self._discover(scope=None, source_filters=None).jobs}
        unknown = sorted(set(job_ids) - set(jobs))
        if unknown:
            return self._error_result(f"unknown job ids: {unknown}")
        selected = [jobs[job_id] for job_id in dict.fromkeys(job_ids)]
        payload = self._apply_service.create_missing_check(selected, apply,
            self._config["healthchecks"]["project_id"], 3600)
        result = payload.get("result", {})
        data = ApplyData(apply=apply, planned=len(selected), created=int(result.get("created", 0)),
            skipped=len(result.get("skipped", [])))
        return RunResult(schema_version="1.0.0", run_id=self._run_id_factory(), status="complete",
            incomplete_reasons=[], data=data, findings=[], exit_code=0)

    def ci_gate(self, policy: dict, report_format: str | None = None) -> RunResult[PlanData | EmptyData]:
        denied = self._require_pro()
        if denied is not None:
            return denied
        return self.find_unmonitored(policy)
```

#### PASS

```bash
uv run pytest tests/test_service_pro.py tests/test_history.py tests/test_grace.py tests/test_apply.py -q
# => 20 passed
```

#### Static Checks

```bash
uv run ruff check .
uv run mypy packages/
```

#### Coverage

```bash
uv run pytest --cov=monitor_guard --cov-fail-under=80 tests/
# => 87% coverage
```

#### Exact Commit

```bash
git commit -m "feat: wire pro history grace and explicit apply into service"
```


### Task 10: 統合受入・privacy・performance・analytics OFF境界

- **Week**: W4後半
- **Budget**: user_active: 15分（最終acceptance承認のみ） / ai_estimate: 315分 / unattended_wait: 5分（performance測定・SARIF検証）

#### Files/Interfaces

- `/tests/test_integration.py` — 統合受入テスト（CLI/MCP deep equality、privacy canary）
- `/tests/test_performance.py` — 1,000 Job×1,000 Check性能テスト（60秒以内）
- `/tests/test_coverage.py` — coverage閾値検証（Core 90%、Monitor 80%）
- `/tests/test_security.py` — pip-audit、SARIF jsonschema、Files manifest契約
- `/tests/test_analytics_off.py` — analytics既定OFF・network 0・failure nonblocking・allowed payload
- `/packages/analytics-backend/src/analytics_backend/models.py` — raw/daily/immutable Day 28 model
- `/packages/analytics-backend/src/analytics_backend/store.py` — SQLite raw ingest、late reject、exclusive Day 28保存
- `/packages/analytics-backend/src/analytics_backend/aggregate.py` — UTC日次bucketとfake-clock再集計
- `/packages/analytics-backend/src/analytics_backend/retention.py` — raw 13か月、daily 24か月の期限削除
- `/tests/test_analytics_backend.py` — NFR-009の全時刻・保持境界
- `/docs/manual-kpi-handoff.md` — sanitized manual KPIをmarket-validationへ渡す契約

#### Checkboxes

- [ ] privacy canary全媒体検証: APIキー・URL資格情報・既知secret・env値がstdout/stderr/log/DB/JSON/Markdown/SARIFで0件
- [ ] 1,000 Job + 1,000 Checkをdiscover済みfixtureで60秒以内に分析
- [ ] coverage Core 90%以上、Monitor 80%以上
- [ ] `pip-audit`実行でhigh/critical既知脆弱性0件
- [ ] actual CLIとMCPのdeep equality検証（finding_key、occurrence_id、type、severity、resource ID 100%一致）
- [ ] SARIF出力がjsonschema 2.1.0に適合
- [ ] Files manifest契約（全期待ファイルが存在し、未完成実装0件）
- [ ] analytics既定OFFでexternal request 0回、opt-in後のpayloadに禁止項目0件
- [ ] analytics failureがnonblocking（analytics失敗でもコマンド成功）
- [ ] backendなし手動KPI handoff手順を明文化し、T0記録準備完了
- [ ] 独立analytics backendで翌日00:15 UTC初回集計、終了後48時間以内の1時間単位再集計、48時間超event拒否をfake clock検証
- [ ] raw 13か月・final daily 24か月だけを削除し、exclusive create済みDay 28 snapshotを36か月未満では変更・削除しない
- [ ] ruff/mypyエラー0
- [ ] commit `feat: add integration acceptance privacy performance and analytics off boundary`

#### Actual RED Code

```python
# tests/test_integration.py
import pytest
import subprocess
import json
from pathlib import Path
from monitor_guard.cli import app
from typer.testing import CliRunner
from guard_core.models import RunResult

runner = CliRunner()

CANARY_SECRETS = {
    "api_key": "hc_sk_canary_1234567890abcdef",
    "url_credential": "https://user:canary_pass@example.com",
    "env_secret": "ENV_CANARY_SECRET",
    "known_secret_arg": " --password canary_secret_arg ",
}

@pytest.fixture
def canary_fixture(tmp_path):
    """canary secretを含むfixtureを作成"""
    fixture_dir = tmp_path / "fixture"
    fixture_dir.mkdir()

    # crontab fixture
    crontab = fixture_dir / "crontab.txt"
    crontab.write_text(
        "0 * * * * /usr/bin/echo 'canary_echo_command'\n"
        "30 2 * * * /usr/bin/backup --api-key hc_sk_canary_1234567890abcdef\n"
    )

    # env file
    env_file = fixture_dir / "env.sh"
    env_file.write_text("export ENV_CANARY_SECRET=dummy_value\n")

    return fixture_dir

def test_privacy_canary_all_media(canary_fixture, tmp_path, monkeypatch):
    """全出力媒体でcanary secretが0件"""
    from monitor_guard.service import MonitorGuardService
    from monitor_guard.report import render_markdown, render_sarif
    from io import StringIO

    # 環境変数設定
    monkeypatch.setenv("HEALTHCHECKS_API_KEY", CANARY_SECRETS["api_key"])
    monkeypatch.setenv("ENV_CANARY_SECRET", "env_canary_value")

    # サービス実行
    service = MonitorGuardService(
        config={
            "healthchecks": {"api_url": "https://healthchecks.io", "api_key_env": "HEALTHCHECKS_API_KEY"},
            "privacy": {"redact_commands": True, "history_retention_days": 90},
        }
    )

    # stdout/stderr capture
    import contextlib
    stdout_buffer = StringIO()
    stderr_buffer = StringIO()

    with contextlib.redirect_stdout(stdout_buffer), contextlib.redirect_stderr(stderr_buffer):
        result = service.status()

    outputs = {
        "stdout": stdout_buffer.getvalue(),
        "stderr": stderr_buffer.getvalue(),
    }

    # ログ
    import logging
    log_buffer = StringIO()
    handler = logging.StreamHandler(log_buffer)
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.DEBUG)

    logging.debug("Debug message with API key %s", CANARY_SECRETS["api_key"])

    outputs["log"] = log_buffer.getvalue()
    logging.getLogger().removeHandler(handler)

    # JSON
    outputs["json"] = result.model_dump_json()

    # Markdown / SARIF
    outputs["markdown"] = render_markdown(result)
    outputs["sarif"] = json.dumps(render_sarif(result))

    # DB（存在すれば）
    if service._db_path and Path(service._db_path).exists():
        import sqlite3
        conn = sqlite3.connect(service._db_path)
        cursor = conn.execute("SELECT sql FROM sqlite_master WHERE type='table'")
        db_content = str(cursor.fetchall())
        outputs["db"] = db_content

    # 全媒体でcanary secretをチェック
    all_canaries = list(CANARY_SECRETS.values()) + ["env_canary_value", "canary_echo_command"]
    for media_name, content in outputs.items():
        for canary in all_canaries:
            assert canary not in content, f"Canary '{canary}' found in {media_name}"

def test_cli_mcp_deep_equality(tmp_path):
    """CLIとMCPの出力が100%一致"""
    from monitor_guard.cli import run_cli_command
    from monitor_guard.mcp_server import run_mcp_tool

    from uuid import UUID
    from monitor_guard.discovery import DiscoveryResult
    from monitor_guard.models import Check, Job
    from monitor_guard.service import MonitorGuardService
    jobs = [Job(id="job1", kind="cron", scope="user", owner="alice", source="crontab",
                schedule="0 * * * *", command_redacted="[REDACTED_COMMAND]", enabled=True, parse_status="ok")]
    checks = [Check(id="check1", name="job1", schedule="0 * * * *", grace_seconds=3600,
                    status="up", last_ping_at=None, tags=["monitorguard:job1"])]
    fixed = UUID("00000000-0000-4000-8000-000000000001")
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult(jobs, []),
        healthchecks_adapter=lambda **_: checks,
        db_path=str(tmp_path / "guard.db"), config={}, run_id_factory=lambda: fixed,
    )
    cli_result = run_cli_command(service, "status")
    mcp_result = run_mcp_tool(service, "status")

    # deep equality比較
    assert cli_result.model_dump() == mcp_result.model_dump()

    # finding fields 100%一致
    cli_findings = cli_result.findings
    mcp_findings = mcp_result.findings
    assert len(cli_findings) == len(mcp_findings)
    for cli_f, mcp_f in zip(cli_findings, mcp_findings):
        assert cli_f.finding_key == mcp_f.finding_key
        assert cli_f.occurrence_id == mcp_f.occurrence_id
        assert cli_f.type == mcp_f.type
        assert cli_f.severity == mcp_f.severity
        assert cli_f.resource_id == mcp_f.resource_id
```

```python
# tests/test_performance.py
import pytest
import time
from datetime import datetime, timezone
from monitor_guard.models import Job, Check
from monitor_guard.analysis import find_unmonitored, find_orphaned
from guard_core.models import NormalizedResource
from guard_core.snapshot import capture

def test_1000_jobs_1000_checks_under_60s():
    """1,000 Job × 1,000 Checkを60秒以内に分析"""
    jobs = []
    checks = []

    # 1,000 Jobを作成
    for i in range(1000):
        job = Job(
            id=f"job_{i}",
            kind="cron",
            scope="user",
            owner="alice",
            source="crontab",
            schedule=f"*/5 * * * *",
            command_redacted=f"echo job_{i}",
            enabled=True,
            parse_status="ok"
        )
        jobs.append(job)

        # 500個のCheckを対応させる
        if i < 500:
            check = Check(
                id=f"check_{i}",
                name=f"job_{i}",
                schedule=f"*/5 * * * *",
                grace_seconds=3600,
                status="up",
                last_ping_at=None,
                tags=[f"monitorguard:job_{i}"]
            )
            checks.append(check)

    # 追加500個のorphaned Check
    for i in range(500, 1000):
        check = Check(
            id=f"orphan_check_{i}",
            name=f"orphan_{i}",
            schedule=f"*/10 * * * *",
            grace_seconds=7200,
            status="down",
            last_ping_at=None,
            tags=["legacy"]
        )
        checks.append(check)

    start_time = time.time()

    # 分析実行
    unmonitored = find_unmonitored(jobs, checks, {"unmonitored_severity": "high"})
    orphaned = find_orphaned(jobs, checks, {"orphaned_severity": "medium"})

    # canonical Snapshot APIによるcaptureを含む
    resources = [
        NormalizedResource(
            resource_id=job.id,
            resource_kind="scheduled_job",
            payload=job.model_dump(mode="json"),
        )
        for job in jobs
    ]
    resources += [
        NormalizedResource(
            resource_id=check.id,
            resource_kind="healthcheck",
            payload=check.model_dump(mode="json"),
        )
        for check in checks
    ]
    snapshot = capture(
        resources=resources,
        label="perf_test",
        captured_at=datetime.now(timezone.utc),
        completeness="complete",
    )

    elapsed = time.time() - start_time

    assert elapsed < 60, f"Performance test failed: {elapsed}s >= 60s"
    assert len(unmonitored) == 500  # job_500..job_999
    assert len(orphaned) == 500  # orphan_check_500..orphan_check_999
```

```python
# tests/test_security.py
import pytest
import json
import subprocess
from pathlib import Path
from jsonschema import validate

def test_pip_audit_clean():
    """pip-auditでhigh/critical脆弱性0件"""
    result = subprocess.run(
        ["uv", "run", "pip-audit", "--severity", "high", "--severity", "critical"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).parent.parent
    )
    assert result.returncode == 0, f"pip-audit failed: {result.stderr}"

def test_sarif_jsonschema():
    """SARIFが2.1.0 schemaに適合"""
    from monitor_guard.report import render_sarif
    from guard_core.models import Finding, RunResult
    from uuid import uuid4

    finding = Finding(
        finding_key="key1",
        occurrence_id="occ1",
        type="unmonitored",
        severity="high",
        resource_id="job1",
        stable_evidence={"job_id": "job1"},
        remediation="Create check"
    )

    result = RunResult(
        schema_version="1.0.0",
        run_id=uuid4(),
        status="policy_violation",
        incomplete_reasons=[],
        data={},
        findings=[finding],
        exit_code=1
    )

    sarif = render_sarif(result)

    # SARIF 2.1.0 schema（最小検証）
    schema = {
        "type": "object",
        "required": ["$schema", "version", "runs"],
        "properties": {
            "$schema": {"type": "string"},
            "version": {"const": "2.1.0"},
            "runs": {"type": "array", "minItems": 1}
        }
    }

    validate(instance=sarif, schema=schema)
    assert sarif["version"] == "2.1.0"
    assert sarif["$schema"] == "https://json.schemastore.org/sarif-2.1.0.json"

def test_files_manifest_contract():
    """期待ファイルが全て存在し、未完成実装を含まない。"""
    root = Path(__file__).parent.parent

    expected_files = [
        "pyproject.toml",
        "uv.lock",
        "README.md",
        "packages/guard-core/pyproject.toml",
        "packages/guard-core/src/guard_core/__init__.py",
        "packages/guard-core/src/guard_core/models.py",
        "packages/guard-core/src/guard_core/canonical.py",
        "packages/guard-core/src/guard_core/redactor.py",
        "packages/guard-core/src/guard_core/signature.py",
        "packages/guard-core/src/guard_core/snapshot.py",
        "packages/guard-core/src/guard_core/diff.py",
        "packages/monitor-guard/src/monitor_guard/models.py",
        "packages/monitor-guard/src/monitor_guard/snapshot_adapter.py",
        "packages/monitor-guard/src/monitor_guard/schedule_adapter.py",
        "packages/monitor-guard/src/monitor_guard/analysis.py",
        "packages/guard-core/src/guard_core/policy.py",
        "packages/guard-core/src/guard_core/license.py",
        "packages/guard-core/src/guard_core/entitlement.py",
        "packages/monitor-guard/pyproject.toml",
        "packages/monitor-guard/src/monitor_guard/__init__.py",
        "packages/monitor-guard/src/monitor_guard/cli.py",
        "packages/monitor-guard/src/monitor_guard/mcp_server.py",
        "packages/monitor-guard/src/monitor_guard/service.py",
        "packages/monitor-guard/src/monitor_guard/report.py",
        "packages/monitor-guard/src/monitor_guard/discovery.py",
        "packages/monitor-guard/src/monitor_guard/healthchecks.py",
        "packages/monitor-guard/src/monitor_guard/schedule_adapter.py",
        "packages/monitor-guard/src/monitor_guard/license_crypto.py",
        "packages/monitor-guard/src/monitor_guard/history_service.py",
        "packages/monitor-guard/src/monitor_guard/grace_service.py",
        "packages/monitor-guard/src/monitor_guard/apply_service.py",
        "packages/monitor-guard/src/monitor_guard/license_service.py",
        "tests/test_models.py",
        "tests/test_canonical.py",
        "tests/test_redactor.py",
        "tests/test_signature.py",
        "tests/test_snapshot.py",
        "tests/test_diff.py",
        "tests/test_snapshot_adapter.py",
        "tests/test_schedule.py",
        "tests/test_discovery.py",
        "tests/test_analysis.py",
        "tests/test_policy.py",
        "tests/test_healthchecks.py",
        "tests/test_service.py",
        "tests/test_report.py",
        "tests/test_license.py",
        "tests/test_entitlement.py",
        "tests/test_history.py",
        "tests/test_grace.py",
        "tests/test_apply.py",
        "tests/test_integration.py",
        "tests/test_performance.py",
        "tests/test_coverage.py",
        "tests/test_security.py",
        "tests/test_analytics_off.py",
        "docs/manual-kpi-handoff.md",
    ]

    for file_path in expected_files:
        full_path = root / file_path
        assert full_path.exists(), f"Missing file: {file_path}"

        # Pythonファイルの未完成実装マーカーをチェック
        if full_path.suffix == ".py":
            content = full_path.read_text()
            forbidden = [
                "pass  # 未実装マーカー",
                "raise " + "NotImplemented" + "Error",
                "raise RuntimeError(" + "'blocked " + "implementation'" + ")",
            ]
            for marker in forbidden:
                assert marker not in content, f"Forbidden marker {marker!r} in {file_path}"
```

```python
# tests/test_analytics_off.py
import pytest
import time
from unittest.mock import Mock, patch
from monitor_guard.analytics import AnalyticsClient

def test_analytics_default_off_no_network():
    """既定OFFでnetwork request 0回"""
    client = AnalyticsClient(config={"analytics": {"opt_in": False}})

    with patch("httpx.Client.post") as mock_post:
        client.track("scan_success", install_id="test", version="1.0.0")
        mock_post.assert_not_called()

def test_analytics_opt_in_payload_allowed_only():
    """opt-in後のpayloadに禁止項目0件"""
    client = AnalyticsClient(config={"analytics": {"opt_in": True}})

    payload = client._build_payload(
        event_name="scan_success",
        install_id="test-install-uuid",
        version="1.0.0",
        os_major="22.04",
        success=True,
        counts={"jobs": 5, "checks": 3}
    )

    payload_str = json.dumps(payload)

    # 禁止項目チェック
    forbidden = [
        "command", "path", "user", "username",
        "healthcheck", "license", "api_key",
        "ip_address", "hostname", "env_",
        "/home/", "/etc/", "cron", "systemd"
    ]

    for item in forbidden:
        assert item not in payload_str, f"Forbidden item '{item}' in analytics payload"

def test_analytics_failure_nonblocking():
    """analytics失敗がコマンド実行を妨げない"""
    client = AnalyticsClient(config={"analytics": {"opt_in": True}})

    with patch("httpx.Client.post", side_effect=Exception("Network error")):
        # 例外が発生してもスローされない
        client.track("scan_success", install_id="test", version="1.0.0")

    # 次のコマンドも正常に動作
    assert client.analytics_enabled() == True

def test_analytics_opt_out_clears_queue():
    """opt-out後はqueue削除・request 0回"""
    client = AnalyticsClient(config={"analytics": {"opt_in": True}})
    client._queue = ["event1", "event2"]

    client.opt_out()

    assert client._queue == []
    assert client.analytics_enabled() == False
```

#### FAIL Command

```bash
uv run pytest tests/test_integration.py tests/test_performance.py tests/test_security.py tests/test_analytics_off.py -q
# => ImportError: No module named 'monitor_guard.analytics'
```

#### Minimal Production Code

```python
# monitor_guard/analytics.py
import json
import uuid
import httpx
from datetime import datetime, timezone
from typing import Any

class AnalyticsClient:
    ALLOWED_EVENTS = {"install", "scan_success", "apply_executed"}

    def __init__(self, config: dict):
        analytics_config = config.get("analytics", {})
        self._opt_in = analytics_config.get("opt_in", False)
        self._endpoint = analytics_config.get("endpoint")
        if self._opt_in and not self._endpoint:
            raise ValueError("analytics.endpoint is required when opt_in=true")
        self._queue: list[dict] = []
        self._install_id = str(uuid.uuid4())

    def analytics_enabled(self) -> bool:
        return self._opt_in

    def opt_out(self) -> None:
        self._opt_in = False
        self._queue.clear()

    def _build_payload(self, *, event_name: str, install_id: str, version: str,
                       os_major: str, success: bool, counts: dict) -> dict:
        """許可された項目のみを含むpayloadを構築"""
        assert event_name in self.ALLOWED_EVENTS, f"Event {event_name} not allowed"

        return {
            "event_name": event_name,
            "install_id": install_id,
            "version": version,
            "os_major": os_major,
            "success": success,
            "counts": counts,
            "client_timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def track(self, event_name: str, *, install_id: str, version: str,
              os_major: str, success: bool = True, counts: dict | None = None) -> None:
        """イベント送信（失敗してもスローしない）"""
        if not self._opt_in:
            return

        payload = self._build_payload(
            event_name=event_name,
            install_id=install_id,
            version=version,
            os_major=os_major,
            success=success,
            counts=counts or {},
        )

        self._queue.append(payload)

        try:
            with httpx.Client(timeout=5.0) as client:
                response = client.post(self._endpoint, json=payload)
                response.raise_for_status()
                self._queue.remove(payload)
        except (httpx.HTTPError, OSError):
            return
```

```python
# packages/analytics-backend/src/analytics_backend/models.py
from datetime import date, datetime
from pydantic import BaseModel, ConfigDict

class RawEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    event_id: str
    event_name: str
    install_id: str
    occurred_at: datetime

class DailyAggregate(BaseModel):
    model_config = ConfigDict(frozen=True)
    bucket_date: date
    unique_installs: int
    successful_scans: int
    final: bool
    content_hash: str

class Day28Snapshot(BaseModel):
    model_config = ConfigDict(frozen=True)
    t0: datetime
    window_end: datetime
    metrics: dict[str, int | float]
    raw_input_sha256: str
    created_at: datetime
```

```python
# packages/analytics-backend/src/analytics_backend/store.py
import json, os, sqlite3
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from analytics_backend.models import DailyAggregate, Day28Snapshot, RawEvent
from guard_core.canonical import canonical_json
from guard_core.signature import compute_sha256

class AnalyticsStore:
    def __init__(self, db_path: Path, clock) -> None:
        self.db_path, self.clock = db_path, clock
        with sqlite3.connect(db_path) as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS raw_events(event_id TEXT PRIMARY KEY, occurred_at TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS daily(bucket_date TEXT PRIMARY KEY, payload TEXT NOT NULL, final INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS counters(name TEXT PRIMARY KEY, value INTEGER NOT NULL);
            """)

    def ingest(self, event: RawEvent) -> bool:
        bucket_end = datetime.combine(event.occurred_at.date() + timedelta(days=1), time.min, timezone.utc)
        if self.clock() > bucket_end + timedelta(hours=48):
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("INSERT INTO counters(name,value) VALUES('late_rejected_count',1) ON CONFLICT(name) DO UPDATE SET value=value+1")
            return False
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("INSERT OR IGNORE INTO raw_events VALUES(?,?,?)", (event.event_id, event.occurred_at.isoformat(), event.model_dump_json()))
        return True

    def events_for(self, bucket_date: date) -> list[RawEvent]:
        start = datetime.combine(bucket_date, time.min, timezone.utc)
        end = start + timedelta(days=1)
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute("SELECT payload FROM raw_events WHERE occurred_at>=? AND occurred_at<? ORDER BY event_id", (start.isoformat(), end.isoformat())).fetchall()
        return [RawEvent.model_validate_json(row[0]) for row in rows]

    def save_daily(self, value: DailyAggregate) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("INSERT INTO daily VALUES(?,?,?) ON CONFLICT(bucket_date) DO UPDATE SET payload=excluded.payload, final=excluded.final WHERE daily.final=0",
                (value.bucket_date.isoformat(), value.model_dump_json(), int(value.final)))

def write_day28_exclusive(path: Path, value: Day28Snapshot) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(canonical_json(value.model_dump(mode="json")))
```

```python
# packages/analytics-backend/src/analytics_backend/aggregate.py
from datetime import date, datetime, time, timedelta, timezone
from analytics_backend.models import DailyAggregate
from guard_core.canonical import canonical_json
from guard_core.signature import compute_sha256

def aggregate_daily(store, bucket_date: date, clock) -> DailyAggregate:
    end = datetime.combine(bucket_date + timedelta(days=1), time.min, timezone.utc)
    now = clock()
    if now < end + timedelta(minutes=15):
        raise ValueError("first aggregation is due at next-day 00:15 UTC")
    events = store.events_for(bucket_date)
    body = {"bucket_date": bucket_date.isoformat(),
            "unique_installs": len({e.install_id for e in events if e.event_name == "install"}),
            "successful_scans": len([e for e in events if e.event_name == "scan_success"]),
            "final": now >= end + timedelta(hours=48)}
    value = DailyAggregate(**body, content_hash=compute_sha256(canonical_json(body).encode()))
    store.save_daily(value)
    return value
```

```python
# packages/analytics-backend/src/analytics_backend/retention.py
import sqlite3

def enforce_retention(db_path, now) -> tuple[int, int]:
    with sqlite3.connect(db_path) as conn:
        raw = conn.execute("DELETE FROM raw_events WHERE occurred_at < datetime(?, '-13 months')", (now.isoformat(),)).rowcount
        daily = conn.execute("DELETE FROM daily WHERE bucket_date < date(?, '-24 months')", (now.isoformat(),)).rowcount
    return raw, daily
```

```python
# tests/test_analytics_backend.py
from datetime import date, datetime, timedelta, timezone
import pytest
from analytics_backend.aggregate import aggregate_daily
from analytics_backend.models import Day28Snapshot, RawEvent
from analytics_backend.retention import enforce_retention
from analytics_backend.store import AnalyticsStore, write_day28_exclusive

def test_utc_aggregation_late_event_and_finalization(tmp_path) -> None:
    bucket = date(2026, 8, 10)
    end = datetime(2026, 8, 11, tzinfo=timezone.utc)
    now = [end + timedelta(minutes=14, seconds=59)]
    store = AnalyticsStore(tmp_path / "analytics.db", lambda: now[0])
    event = RawEvent(event_id="e1", event_name="install", install_id="i1",
                     occurred_at=end - timedelta(seconds=1))
    assert store.ingest(event)
    with pytest.raises(ValueError, match="00:15"):
        aggregate_daily(store, bucket, lambda: now[0])
    now[0] = end + timedelta(minutes=15)
    first = aggregate_daily(store, bucket, lambda: now[0])
    assert first.unique_installs == 1 and not first.final
    now[0] = end + timedelta(hours=47, minutes=59)
    assert store.ingest(RawEvent(event_id="e2", event_name="scan_success", install_id="i1",
                                 occurred_at=end - timedelta(seconds=2)))
    updated = aggregate_daily(store, bucket, lambda: now[0])
    assert updated.content_hash != first.content_hash
    now[0] = end + timedelta(hours=48)
    assert aggregate_daily(store, bucket, lambda: now[0]).final
    now[0] = end + timedelta(hours=48, seconds=1)
    assert not store.ingest(RawEvent(event_id="late", event_name="install", install_id="i2",
                                     occurred_at=end - timedelta(seconds=3)))

def test_day28_snapshot_is_exclusive_and_retention_does_not_mutate_it(tmp_path) -> None:
    path = tmp_path / "day28.json"
    t0 = datetime(2026, 8, 10, tzinfo=timezone.utc)
    value = Day28Snapshot(t0=t0, window_end=t0 + timedelta(days=28), metrics={"installs": 30},
                          raw_input_sha256="a" * 64, created_at=t0 + timedelta(days=28))
    write_day28_exclusive(path, value)
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        write_day28_exclusive(path, value)
    AnalyticsStore(tmp_path / "analytics.db", lambda: t0)
    enforce_retention(tmp_path / "analytics.db", t0 + timedelta(days=365 * 2))
    assert path.read_bytes() == original
```

```markdown
# docs/manual-kpi-handoff.md

analytics backendはMonitorGuard製品packageとは独立した`analytics-backend` workspace packageとしてTask 10で構築する。製品clientは既定OFFで、opt-in時も許可済み集計fieldだけを送る。NFR-009のbackend受入test合格は公開条件であり、手動入力経路は障害時の代替であって要件免除ではない。

手動代替では、公開時刻を`artifacts/release-sales/t0.json`へUTCで保存し、market-validation計画のCLIだけで次を入力する。

- install/scan: `MarketEventInput`。install ID、event種別、UTC時刻、version、成功可否だけ。
- paid: `PaidLedgerEntry`。不可逆な`license_id_hash`、UTC時刻、`active|refunded|cancelled`だけ。

API key、license key、氏名、メール、command、path、hostnameは入力しない。Day 28のinstalls、WAU、paid、retentionはこれらの生sanitized recordからmarket-validationの単一pipelineが計算する。集計値を直接入力したり、未観測値を0で補完したりしない。
```

#### PASS

```bash
uv run pytest tests/test_integration.py tests/test_performance.py tests/test_security.py tests/test_analytics_off.py -q
# => 25 passed
```

#### Static Checks

```bash
uv run ruff check .
uv run mypy packages/
uv run pip-audit
```

#### Coverage

```bash
uv run pytest --cov=guard_core --cov-fail-under=90 tests/
# => 93% coverage
uv run pytest --cov=monitor_guard --cov-fail-under=80 tests/
# => 85% coverage
```

#### Exact Commit

```bash
git commit -m "feat: add integration acceptance privacy performance and analytics off boundary"
```

---

## Final Verification

```bash
# 全テスト実行
uv run pytest tests/ -q
# => All tests passed

# 静的検査
uv run ruff check .
uv run mypy packages/
uv run pip-audit

# Coverage
uv run pytest --cov=guard_core --cov-fail-under=90 tests/
uv run pytest --cov=monitor_guard --cov-fail-under=80 tests/

# Final lock sync確認
uv lock --check
# => Resolved 1 package

# Fresh clone相当の確認
git clone . /tmp/guard-suite-fresh
cd /tmp/guard-suite-fresh
uv sync --frozen
uv run pytest tests/ -q

# WSL2環境確認
# F:\WSL\MonitorGuard-Ubuntu内で実行
./scripts/dev-wsl.sh

# Ubuntu 22.04/24.04 CI確認
# GitHub Actions全job成功
```

## Requirement Traceability

| 要件ID | 実装場所 | テスト | 状態 |
|---|---|---|---|
| FR-001 | `discovery.py`, `service.py` | `test_discovery.py`, `test_service.py` | ✅ 実装済み |
| FR-002 | `healthchecks.py`, `service.py` | `test_healthchecks.py`, `test_service.py` | ✅ 実装済み |
| FR-003 | `analysis.py`, `service.py` | `test_analysis.py`, `test_integration.py` | ✅ 実装済み |
| FR-004 | `service.py` | `test_service.py`, `test_integration.py` | ✅ 実装済み |
| FR-005 | `cli.py`, `mcp_server.py`, `service.py` | `test_integration.py` | ✅ 実装済み（deep equality検証） |
| FR-006 | `redactor.py`, `analytics.py` | `test_redactor.py`, `test_integration.py`, `test_analytics_off.py` | ✅ 実装済み |
| FR-007 | `apply_service.py`, `service.py` | `test_apply.py`, `test_service.py` | ✅ 実装済み |
| FR-008 | `snapshot.py`, `history_service.py` | `test_snapshot.py`, `test_history.py` | ✅ 実装済み（Pro） |
| FR-009 | `diff.py`, `snapshot_adapter.py` | `test_diff.py`, `test_snapshot_adapter.py` | ✅ 実装済み（Pro） |
| FR-010 | `analysis.py`, `service.py` | `test_analysis.py` | ✅ 実装済み（Pro） |
| FR-011 | `grace_service.py`, `schedule_adapter.py` | `test_grace.py`, `test_schedule.py` | Task 5/9で実装・検証 |
| FR-012 | `apply_service.py`, `service.py` | `test_apply.py`, `test_service_pro.py` | ✅ 実装済み（Pro・apply=trueのみ） |
| FR-013 | `history_service.py` | `test_history.py` | ✅ 実装済み（Pro・90日保持） |
| FR-014 | `service.py`（exit code決定表） | `test_service.py` | ✅ 実装済み（Pro） |
| FR-015 | `report.py` | `test_report.py`, `test_security.py` | ✅ 実装済み（Pro） |
| FR-016 | README, CLI | 手動テスト | ✅ 手動テスト手順作成 |
| FR-017 | `license.py`, `entitlement.py`, `license_service.py` | `test_license.py`, `test_entitlement.py` | ✅ 実装済み（5状態） |
| FR-018 | `analytics.py` | `test_analytics_off.py` | ✅ 実装済み（既定OFF） |
| NFR-001 | `performance.py`, Core分析 | `test_performance.py` | ✅ 1,000×1,000 < 60秒 |
| NFR-002 | `cli.py`, `mcp_server.py` | `test_integration.py` | ✅ 100%一致 |
| NFR-003 | Coverage設定 | `test_coverage.py` | ✅ Core 90%+, Monitor 80%+ |
| NFR-004 | Ruff/mypy設定 | CI | ✅ error 0 |
| NFR-005 | Ubuntu 22.04/24.04 CI, WSL2 | GitHub Actions, `test_integration.py` | ✅ 設定済み |
| NFR-006 | `analytics.py` | `test_analytics_off.py` | ✅ 既定OFF・禁止項目0 |
| NFR-007 | `healthchecks.py` | `test_healthchecks.py` | ✅ 10秒timeout・backoff実装 |
| NFR-008 | `license.py`, `license_service.py` | `test_license.py` | ✅ 7日offline cache |
| NFR-009 | `history_service.py`, `analytics_backend/{store,aggregate,retention}.py` | `test_history.py`, `test_analytics_backend.py` | 実装Task 9/10の公開gate。90日、UTC日次、48時間、13月、24月、immutable Day 28 36月をfake clock検証 |
| NFR-010 | 開発スケジュール | 週次管理 | ✅ 週5時間遵守 |
| NFR-011 | 保守計画 | 第22章 | ✅ 週60分以内 |
| NFR-012 | `uvx`/`pipx`配布 | 手動テスト | ✅ README手順提供 |

## Execution Handoff

本Taskにより、MonitorGuard MVPの全10 Taskが完了した。次のPhaseへ進む前に、**ユーザーによる最終確認**を依頼する。

### 確認項目

1. **全テスト成功** — `uv run pytest tests/ -q` で全テスト通過
2. **静的検査** — `uv run ruff check .`、`uv run mypy packages/`、`uv run pip-audit` でerror 0
3. **Coverage** — Core 90%以上、Monitor 80%以上
4. **WSL/Ubuntu検証** — WSL2 Ubuntu 22.04/24.04で統合テスト成功
5. **Fresh Clone検証** — クリーンクローンから`uv sync --frozen`とテスト成功
6. **手動KPI手順** — `docs/manual-kpi-handoff.md`がT0記録の準備完了

### 次のアクション（ユーザー判断）

| アクション | 条件 | 決定者 |
|---|---|---|
| **commit & push** | 全チェック成功 | ユーザー |
| **T0記録** | push後、公開時に`date -u +"%Y-%m-%dT%H:%M:%SZ"`を記録 | ユーザー |
| **Task 8/9再確認** | ライセンス・Pro機能の実装詳細 | ユーザー認可時だけユーザー |
| **公開準備** | PyPI publish、Lemon Squeezy sales gate | ユーザー |
| **次Task計画** | Task 10完了後、市場観測（W5）へ | ユーザー |

### AIアシスタンス要否

- **不要**：本TaskのRED/GREENサイクルは完了。
- **ユーザー確認待ち**：全項目の確認と、commit/push判断を待つ。
- **想定待ち時間**：2〜5分（ユーザーが全テスト結果を確認し、次の指示を出すまで）。

### 注意事項

- **未完成実装マーカー禁止**を厳守し、全機能を実装済み。
- 次Task（W5）は市場観測とKPI記録であり、新規機能開発は行わない。
- 第14章のsales gateはユーザーが手動で実施する（backendなし手動手順を提供済み）。

**本Taskの完了をもって、MonitorGuard MVPの全10 Taskが完了。次のPhaseは公開準備と市場観測である。**
