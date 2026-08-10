# MonitorGuard Operations and LockGuard Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 市場判定後だけLockGuard着手可否を評価し、Core再利用5/7、署名handoff、WSL backup、週60分保守を再現可能な証跡にする。

**Architecture:** 市場decisionを検証してから、実際にimportしたguard-core callableの`inspect.signature`を固定contractと比較する。LockGuard本体は作らず、gate artifactと運用automationだけを実装する。

**Tech Stack:** Python 3.12+, Pydantic v2, cryptography, pytest, PowerShell 7, uv.

## Global Constraints

- `MONITOR_CONTINUE_AND_LOCK_START`または`LOCK_PIVOT`以外ではLockGuard作業を開始しない。市場decisionはexclusive JSONと`raw_input_sha256`で完全性を確認し、gate通過後のhandoffをTask 2でRSA署名する。
- 再利用は7ユースケース中5件以上かつ、Core signature変更0、algorithm複製0の場合だけ合格。
- LockGuardのtool discovery、diff、lock file、CI gate本体はこの計画で実装しない。
- backupの実コピーはユーザーcheckpoint後だけ。`wsl --shutdown`成功、Fドライブ配下の解決済みsource/destination、世代2を必須とする。
- user_activeはgate/backup/archiveの承認だけ。生成、テスト、署名、CIはAI作業。

## Canonical Core Contract

実装計画とこの計画で次の構造化contractを唯一の正本にする。runtime signatureの表示文字列は比較に使わない。

```python
# operations/gate_ops/contract.py
from operations.gate_ops.models import CallableSpec, ParameterSpec

def p(name: str, annotation: str) -> ParameterSpec:
    return ParameterSpec(name=name, kind="POSITIONAL_OR_KEYWORD", annotation=annotation)

CORE_CONTRACT = {
    "guard_core.snapshot.capture": CallableSpec(parameters=[p("resources", "list[NormalizedResource]"), p("label", "str"), p("captured_at", "datetime"), p("completeness", "Literal['complete','incomplete']")], return_annotation="Snapshot"),
    "guard_core.diff.compare": CallableSpec(parameters=[p("before", "Snapshot"), p("after", "Snapshot")], return_annotation="Diff"),
    "guard_core.policy.evaluate": CallableSpec(parameters=[p("resources", "list[NormalizedResource]"), p("policy", "Policy")], return_annotation="list[Finding]"),
    "guard_core.severity.rank": CallableSpec(parameters=[p("finding", "Finding"), p("policy", "Policy")], return_annotation="Literal['low','medium','high']"),
    "guard_core.history.record": CallableSpec(parameters=[p("event", "HistoryEvent")], return_annotation="HistoryEvent"),
    "guard_core.report.render": CallableSpec(parameters=[p("result", "RunResult[Any]"), p("format", "Literal['json','markdown','sarif']")], return_annotation="str"),
    "guard_core.canonical.canonical_json": CallableSpec(parameters=[p("obj", "Any")], return_annotation="str"),
}

USE_CASE_APIS = {
    "mcp_tool_snapshot": ["guard_core.snapshot.capture", "guard_core.canonical.canonical_json"],
    "json_schema_diff": ["guard_core.diff.compare"],
    "permission_diff": ["guard_core.diff.compare", "guard_core.policy.evaluate", "guard_core.severity.rank"],
    "capability_diff": ["guard_core.diff.compare", "guard_core.policy.evaluate", "guard_core.severity.rank"],
    "lock_file_generate": ["guard_core.snapshot.capture", "guard_core.canonical.canonical_json", "guard_core.history.record"],
    "lock_file_verify": ["guard_core.diff.compare", "guard_core.policy.evaluate"],
    "ci_gate_report": ["guard_core.policy.evaluate", "guard_core.severity.rank", "guard_core.report.render"],
}
```

annotation正規化はmodule prefixを落として意味構造を保つ。`typing.get_type_hints(..., include_extras=True)`でforward referenceを解決し、`list[T]`、`RunResult[Any]`、`Literal[...]`を再帰的に同じ表記へ変換する。parameterの順序・名前・`inspect.Parameter.kind.name`とreturn annotationを比較する。

LockGuard adapterはMCP固有入力を`NormalizedResource`へ写像するだけで、Core側へMCP typeを追加しない。

### Task 1: 市場gateと実signatureによる7ユースケース再利用score

**Files:**
- Create: `operations/gate_ops/models.py`
- Create: `operations/gate_ops/contract.py`
- Create: `operations/gate_ops/gate.py`
- Create: `operations/gate_ops/reuse.py`
- Create: `operations/gate_ops/artifact.py`
- Create: `operations/tests/test_gate_reuse.py`
- Create: `artifacts/gate/core-reuse-score.json`

**Interfaces:**
- Consumes: `market-validation/artifacts/decision/day28-decision.json`
- Produces: `evaluate_gate(decision: MarketDecision, gate_started_at: datetime) -> GateDecision`、`score_reuse() -> ReuseScore`、`run_gate(decision_path: Path, gate_started_at: datetime, output: Path) -> ReuseScore`、`write_gate_artifact(path: Path, value: BaseModel) -> None`

```python
# operations/gate_ops/models.py
from datetime import datetime
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict
from market_validation.schema import DecisionResult as MarketDecision

class ParameterSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: str
    kind: Literal["POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD", "VAR_POSITIONAL", "KEYWORD_ONLY", "VAR_KEYWORD"]
    annotation: str

class CallableSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    parameters: list[ParameterSpec]
    return_annotation: str

class ReuseScore(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    total: Literal[7] = 7
    reusable_count: int
    reusable_cases: list[str]
    signature_mismatches: list[str]

class GateDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    allowed: bool
    market_decision: Literal["MONITOR_CONTINUE_AND_LOCK_START", "LOCK_PIVOT"]
    market_evaluated_at: datetime
    gate_started_at: datetime
    reason: str

class HandoffPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    market_decision: Literal["MONITOR_CONTINUE_AND_LOCK_START", "LOCK_PIVOT"]
    reuse_count: int
    total: Literal[7] = 7
    reusable_cases: list[str]
    approved_at: datetime

class SignedHandoff(HandoffPayload):
    signature: str

def load_market_decision(path: Path) -> MarketDecision:
    return MarketDecision.model_validate_json(path.read_text(encoding="utf-8"))
```

```python
# operations/tests/conftest.py
@pytest.fixture
def valid_decision():
    t0 = datetime(2026, 8, 10, tzinfo=timezone.utc)
    return MarketDecision(phase="initial", decision="LOCK_PIVOT", t0=t0,
        window_start=t0, window_end=t0 + timedelta(days=28),
        evaluated_at=t0 + timedelta(days=28), installs=2, wau=1, paid=0,
        retention_count=0, retention_rate=0.0, paid_keys_sha256="a" * 64,
        raw_input_sha256="b" * 64)
```

`MarketDecision = market_validation.schema.DecisionResult`であるため、別schemaや部分dictを作らない。

**Budget:** user_active 20分（証跡承認）/ ai_estimate 90分 / unattended_wait 0分

- [ ] **Step 1: RED testを書く。** (5分)

```python
# operations/tests/test_gate_reuse.py
import pytest
from operations.gate_ops.gate import evaluate_gate
from operations.gate_ops.reuse import score_reuse

def test_improvement_blocks_lockguard(valid_decision):
    with pytest.raises(PermissionError, match="market gate"):
        evaluate_gate(valid_decision.model_copy(update={"decision": "ONE_IMPROVEMENT"}), valid_decision.evaluated_at)

def test_real_signature_inventory_scores_five_or_more():
    score = score_reuse()
    assert score.reusable_count >= 5
    assert score.total == 7
    assert score.signature_mismatches == []
```

- [ ] **Step 2: REDを確認する。** (2分)

Run: `uv run pytest operations/tests/test_gate_reuse.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'operations.gate_ops.gate'`.

- [ ] **Step 3: 実module importとsignature比較を実装する。** (5分)

```python
# operations/gate_ops/reuse.py
import importlib
import inspect
from typing import Any, Literal, get_args, get_origin, get_type_hints
from operations.gate_ops.contract import CORE_CONTRACT, USE_CASE_APIS
from operations.gate_ops.models import CallableSpec, ParameterSpec, ReuseScore

def _callable(path: str):
    module_name, attribute = path.rsplit(".", 1)
    return getattr(importlib.import_module(module_name), attribute)

def normalize_annotation(annotation: Any) -> str:
    if annotation is Any:
        return "Any"
    origin = get_origin(annotation)
    if origin is Literal:
        return "Literal[" + ",".join(repr(value) for value in get_args(annotation)) + "]"
    if origin is not None:
        name = getattr(origin, "__name__", str(origin).removeprefix("typing."))
        return name + "[" + ",".join(normalize_annotation(value) for value in get_args(annotation)) + "]"
    return getattr(annotation, "__name__", str(annotation).split(".")[-1])

def normalize_signature(value) -> CallableSpec:
    signature = inspect.signature(value)
    hints = get_type_hints(value, include_extras=True)
    parameters = [ParameterSpec(name=name, kind=parameter.kind.name,
        annotation=normalize_annotation(hints[name])) for name, parameter in signature.parameters.items()]
    return CallableSpec(parameters=parameters, return_annotation=normalize_annotation(hints["return"]))

def score_reuse() -> ReuseScore:
    observed = {path: normalize_signature(_callable(path)) for path in CORE_CONTRACT}
    mismatches = sorted(path for path, expected in CORE_CONTRACT.items() if observed[path] != expected)
    reusable = [name for name, paths in USE_CASE_APIS.items() if not any(path in mismatches for path in paths)]
    return ReuseScore(total=7, reusable_count=len(reusable), reusable_cases=reusable, signature_mismatches=mismatches)
```

```python
# operations/gate_ops/gate.py
from datetime import datetime, timedelta
from pathlib import Path
from operations.gate_ops.artifact import write_gate_artifact
from operations.gate_ops.models import GateDecision, MarketDecision, ReuseScore, load_market_decision
from operations.gate_ops.reuse import score_reuse

def evaluate_gate(decision: MarketDecision, gate_started_at: datetime) -> GateDecision:
    if decision.decision not in {"MONITOR_CONTINUE_AND_LOCK_START", "LOCK_PIVOT"}:
        raise PermissionError("market gate does not permit LockGuard")
    if gate_started_at < decision.evaluated_at or gate_started_at > decision.evaluated_at + timedelta(hours=24):
        raise ValueError("gate must start within 24 hours after market decision")
    return GateDecision(allowed=True, market_decision=decision.decision,
        market_evaluated_at=decision.evaluated_at, gate_started_at=gate_started_at,
        reason="approved market decision and 24-hour start window")

def run_gate(decision_path: Path, gate_started_at: datetime, output: Path) -> ReuseScore:
    evaluate_gate(load_market_decision(decision_path), gate_started_at)
    score = score_reuse()
    if score.reusable_count < 5:
        raise PermissionError("Core reuse gate requires at least 5 of 7 use cases")
    write_gate_artifact(output, score)
    return score
```

```python
# operations/gate_ops/artifact.py
import os
from pathlib import Path
from pydantic import BaseModel

def write_gate_artifact(path: Path, value: BaseModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(value.model_dump_json())
```

```python
# operations/tests/test_gate_reuse.py（正規化表現の環境非依存性）
from datetime import datetime
from guard_core.models import NormalizedResource
from guard_core.snapshot import Snapshot
from operations.gate_ops.models import CallableSpec, ParameterSpec
from operations.gate_ops.reuse import normalize_signature

def annotated(resources: list[NormalizedResource], captured_at: datetime) -> Snapshot: ...

def test_signature_normalization_drops_module_prefixes():
    assert normalize_signature(annotated) == CallableSpec(parameters=[
        ParameterSpec(name="resources", kind="POSITIONAL_OR_KEYWORD", annotation="list[NormalizedResource]"),
        ParameterSpec(name="captured_at", kind="POSITIONAL_OR_KEYWORD", annotation="datetime"),
    ], return_annotation="Snapshot")
```

`USE_CASE_APIS`は設計第21章の7行をそのまま列挙する。文字列patternや連番API名を生成しない。

- [ ] **Step 4: GREEN、artifact、quality、commit。** (5分)

```bash
uv run pytest operations/tests/test_gate_reuse.py -q
uv run ruff check operations
uv run mypy operations
git add operations/gate_ops operations/tests artifacts/gate/core-reuse-score.json
git commit -m "feat: gate LockGuard on real Core reuse signatures"
```

### Task 2: 実鍵fixtureとRSA署名handoff

**Files:**
- Create: `operations/gate_ops/handoff.py`
- Create: `operations/tests/test_handoff.py`
- Create: `artifacts/gate/handoff-artifact.json`
- Create: `artifacts/gate/public-key.pem`

**Interfaces:**
- Consumes: passing `ReuseScore`, passing market decision
- Produces: `sign_handoff(payload: HandoffPayload, private_key_pem: bytes) -> SignedHandoff`; `verify_handoff(value: SignedHandoff, public_key_pem: bytes) -> bool`

**Budget:** user_active 20分（handoff承認）/ ai_estimate 75分 / unattended_wait 0分

- [ ] **Step 1: valid/tamper/wrong-key RED testを書く。** (5分)

```python
# operations/tests/test_handoff.py
def test_signature_valid_tampered_and_wrong_key(handoff_payload, rsa_key_pairs):
    first, second = rsa_key_pairs
    signed = sign_handoff(handoff_payload, first.private_pem)
    assert verify_handoff(signed, first.public_pem)
    assert not verify_handoff(signed.model_copy(update={"reuse_count": 4}), first.public_pem)
    assert not verify_handoff(signed, second.public_pem)
```

- [ ] **Step 2: REDを確認する。** (2分)

Run: `uv run pytest operations/tests/test_handoff.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'operations.gate_ops.handoff'`.

- [ ] **Step 3: canonical JSONへのRSA-PSS/SHA-256署名を実装する。** (5分)

```python
# operations/gate_ops/handoff.py
import base64
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from guard_core.canonical import canonical_json
from operations.gate_ops.models import HandoffPayload, SignedHandoff

PSS = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH)

def _bytes(value: HandoffPayload | SignedHandoff) -> bytes:
    return canonical_json(value.model_dump(mode="json", exclude={"signature"})).encode("utf-8")

def sign_handoff(payload: HandoffPayload, private_key_pem: bytes) -> SignedHandoff:
    private_key = serialization.load_pem_private_key(private_key_pem, password=None)
    signature = private_key.sign(_bytes(payload), PSS, hashes.SHA256())
    return SignedHandoff(**payload.model_dump(), signature=base64.b64encode(signature).decode("ascii"))

def verify_handoff(value: SignedHandoff, public_key_pem: bytes) -> bool:
    public_key = serialization.load_pem_public_key(public_key_pem)
    try:
        public_key.verify(base64.b64decode(value.signature, validate=True), _bytes(value), PSS, hashes.SHA256())
        return True
    except InvalidSignature:
        return False
```

private keyはartifactへ保存せず、`rsa_key_pairs` fixtureは各testで独立したRSA 2048-bit key pairを2組生成する。`handoff_payload`は合格`ReuseScore(reusable_count=5,total=7)`と許可済み`GateDecision`から作り、再利用4件以下では`sign_handoff`を呼ぶ前にgate側が拒否するtestも追加する。

- [ ] **Step 4: GREEN、quality、commit。** (5分)

```bash
uv run pytest operations/tests/test_handoff.py -q
uv run ruff check operations && uv run mypy operations
git add operations/gate_ops/handoff.py operations/tests/test_handoff.py artifacts/gate/handoff-artifact.json artifacts/gate/public-key.pem
git commit -m "feat: sign LockGuard gate handoff"
```

### Task 3: WSL VHDX世代2 backupの隔離挙動test

**Files:**
- Create: `scripts/backup-wsl-vhdx.ps1`
- Create: `operations/tests/test-backup-wsl-vhdx.ps1`
- Create: `artifacts/wsl-backup-manifest.json`

**Interfaces:**
- Produces: `backup-wsl-vhdx.ps1 -Source 'F:\WSL\MonitorGuard-Ubuntu\ext4.vhdx' -DestinationDirectory 'F:\WSL-Backups\MonitorGuard' -Approved:$true`
- Safety: `-Approved`なしはexit 3、shutdown失敗はcopy 0、source/destination解決後にFドライブ外ならexit 2

**Budget:** user_active 15分（実backup承認）/ ai_estimate 60分 / unattended_wait 15分

- [ ] **Step 1: temp directoryでscript本体を呼ぶRED testを書く。** (5分)

testは`TestDrive:`に3つの小ファイルを順次sourceとして作り、scriptを`-SkipWslShutdownForTest`で3回呼ぶ。`backup-0.vhdx`と`backup-1.vhdx`だけが残り、内容が3回目/2回目であること、未承認では変更0をassertする。script内ロジックをtest側へ複製しない。

- [ ] **Step 2: REDを確認する。** (2分)

Run: `pwsh -NoProfile -File operations/tests/test-backup-wsl-vhdx.ps1`
Expected: FAIL because `scripts/backup-wsl-vhdx.ps1` does not exist.

- [ ] **Step 3: shutdown→copy→rotationを実装する。** (5分)

scriptは`Resolve-Path -LiteralPath`後のsource/destination rootが`F:\`配下であることを`[IO.Path]::GetFullPath`と`StartsWith('F:\', OrdinalIgnoreCase)`で検証する。通常実行は`wsl.exe --shutdown`のexit 0後だけ、`Copy-Item -LiteralPath`で新fileを一時名へコピーしてから2世代をrotateする。

- [ ] **Step 4: GREEN、dry-run、明示checkpoint、commit。** (5分)

```powershell
pwsh -NoProfile -File operations/tests/test-backup-wsl-vhdx.ps1
pwsh -NoProfile -File scripts/backup-wsl-vhdx.ps1 -Source 'F:\WSL\MonitorGuard-Ubuntu\ext4.vhdx' -DestinationDirectory 'F:\WSL-Backups\MonitorGuard' -WhatIf
git add scripts/backup-wsl-vhdx.ps1 operations/tests/test-backup-wsl-vhdx.ps1 artifacts/wsl-backup-manifest.json
git commit -m "ops: add verified two-generation WSL backup"
```

実copyは上記dry-runと解決済みpathをユーザーが承認した後だけ実行する。

### Task 4: 週60分保守、maintenance-only、archive gate

**Files:**
- Create: `operations/gate_ops/maintenance.py`
- Create: `operations/tests/test_maintenance.py`
- Create: `artifacts/maintenance/weekly-minutes.json`
- Create: `artifacts/maintenance/maintenance-status.json`

**Interfaces:**
- Consumes: sanitized weekly user minutes、3か月のnet salesとpaid customers
- Produces: `evaluate_maintenance(records, monthly_ledgers, evaluated_at) -> MaintenanceStatus`

**Budget:** user_active 15分（maintenance/archive承認）/ ai_estimate 75分 / unattended_wait 0分

- [ ] **Step 1: RED table testを書く。** (5分)

3週移動平均`>60`でfeature freeze、3連続月すべて`net_sales_jpy<5000 or paid_customers<2`でmaintenance-only、両製品該当時は3か月売上合計が低い方、同額時はpaid顧客合計が少ない方、それも同じなら製品名昇順を固定する。

- [ ] **Step 2: REDを確認する。** (2分)

Run: `uv run pytest operations/tests/test_maintenance.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'operations.gate_ops.maintenance'`.

- [ ] **Step 3: 純粋判定とsanitized JSON writerを実装する。** (5分)

`weekly-minutes.json`のschema versionは`1.0.0`。入力生成は各週の`artifacts/time-tracking/{YYYY-Www}.json`から`performed_by="user"`だけを集計する。maintenance-only後30日間はcritical security修正だけを許可し、30日後のarchiveはユーザー承認がなければ実行しない。

- [ ] **Step 4: GREEN、quality、commit。** (5分)

```bash
uv run pytest operations/tests/test_maintenance.py -q
uv run ruff check operations && uv run mypy operations
git diff --check
git add operations/gate_ops/maintenance.py operations/tests/test_maintenance.py artifacts/maintenance
git commit -m "ops: enforce maintenance and archive gates"
```

## Final Verification

```bash
uv run pytest operations/tests -q
uv run ruff check operations
uv run mypy operations
pwsh -NoProfile -File operations/tests/test-backup-wsl-vhdx.ps1
git diff --check
```

合格条件は、許可decision以外で着手0、実callable signature mismatch 0、再利用5/7以上、valid/tamper/wrong-key署名test成功、隔離backup rotation成功、user_active最大週70分、LockGuard本体file 0である。
