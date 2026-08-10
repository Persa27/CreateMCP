# MonitorGuard Release and Sales Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** MonitorGuardの公開準備、販売導線構築、市場投入、T0記録をW4末までに完了する。

**Architecture:** 実装acceptanceを入口に、ObservedSalesGateInputと人間checkpointでsales gateを検証し、再現可能なpackage検証、明示公開認可、T0 artifactへ一方向に進める。

**Tech Stack:** Python 3.12+, uv, Pydantic, pytest, Ruff, mypy, PyPI, GitHub Actions, Lemon Squeezy.

## Global Constraints

- 週5時間（平日各30分、休日各2時間）を厳守し、繰越・前借り不可。
- 公開前に第20章の受入基準を全件合格させる。
- 販売gateは実効控除率15%以下、license可視まで300秒以内、手動操作0を3回連続で満たす。
- 市場観測28日を短縮せず、計画weekよりT0を優先する。
- 改善実験は一度に一変数、最大1回に限定する。
- 秘密情報を証跡JSONに含めない。

## writing-plans Header

- **計画ID**: 2026-08-10-monitor-guard-release-sales
- **作成日**: 2026-08-10
- **計画作成者**: 開発者（単独）
- **計画タイプ**: 市場投入・販売ゲート検証
- **状態**: 承認済み
- **対象リポジトリ**: `F:\work\CreateMCP`
- **Linux試験環境**: `F:\WSL\MonitorGuard-Ubuntu`
- **根拠文書**: GS-PRD-001 版1.0（2026-08-10確定）

## Global Constraints

本計画は以下の制約に従う。制約違反が発生した場合は作業を即時停止し、計画の見直しを行う。

| 制約ID | 制約内容 |
|---|---|
| GC-01 | 作業時間は平日30分以内、休日2時間以内、週合計5時間以内を厳守する |
| GC-02 | 本計画の唯一の入力は`ObservedSalesGateInput`（人間が観測した販売ゲート実行結果）とする |
| GC-03 | 販売基盤（Lemon Squeezy/MCPize）のproviderはcheckoutを自動実行しない。人間の操作と観測値入力を必須とする |
| GC-04 | 全タスクで実コードを書き、テストのRED→FAIL→PASSを確認してから次のタスクへ進む。テストを書かずに実装を進めない |
| GC-05 | 各タスク完了時に`git commit`を実行し、コミットメッセージに課題IDを含める |
| GC-06 | 生成する全JSONファイルはsanitized（秘密情報・PII・license tokenを含まない）であること。決済token、個人情報、license文字列を保存しない |
| GC-07 | 外部serviceへのwrite操作（checkout、license発行、activate、deactivate、refund）は人間の明示操作のみで行う |
| GC-08 | 販売ゲート計測は15 USD sandbox購入×3回を基本とし、3回合計の実効控除率が15%以下、各回の`license_visible_at - checkout_started_at <= 300秒`、`operator_manual_actions=0`を必須とする |
| GC-09 | Lemon Squeezyがゲート条件を満たさない場合のみMCPizeを同一条件で評価する。評価対象は第14章の手順に従う |
| GC-10 | release packageの検証は`uv.lock`固定、`uvx`/`pipx`のクリーン一時環境で行う。READMEのactual pathを検証し、シェルの強制成功化演算子を含む自己回避コマンドを禁止する |
| GC-11 | GitHub/PyPI/official registry/Smitheryへの公開・登録はすべて人間の明示的認可を待つ |
| GC-12 | analyticsは既定OFFを維持し、クライアント側からの外部送信を無効化する。KPI計測は人間によるsanitized数値入力で代替する |
| GC-13 | `T0 = max(PyPI package available時刻, checkout/license available時刻)`をUTCで記録する |

## File Structure

```
F:\work\CreateMCP\
├─ artifacts\
│  └─ sales-gate\
│     ├─ lemon-squeezy\
│     │  ├─ run-001.json
│     │  ├─ run-002.json
│     │  └─ run-003.json
│     └─ mcpize\                    # Lemon不合格時のみ作成
│        ├─ run-001.json
│        ├─ run-002.json
│        └─ run-003.json
├─ scripts\
│  ├─ sales_gate\
│  │  ├─ validate_sales_gate.py
│  │  ├─ check_manual_actions.py
│  │  └─ calculate_effective_rate.py
│  └─ release\
│     └─ verify_release_install.py
├─ tests\
│  ├─ test_sales_gate_validator.py
│  └─ test_release_install.py
└─ README.md
```

## Canonical Interfaces

### 1. `ObservedSalesGateInput`（唯一の入力）

```python
class ObservedSalesGateInput(BaseModel):
    """人間が観測した販売ゲート実行結果。全フィールド必須。"""
    channel: Literal["lemon-squeezy", "mcpize"]
    run_id: UUID  # UUID v4、validatorでversion==4を要求
    checkout_started_at: datetime  # UTC, RFC3339
    license_visible_at: datetime  # UTC, RFC3339
    gross_usd: Decimal  # 顧客支払総額
    deductions: Deductions
    operator_manual_actions: int  # 0必須
    entitlement_lifecycle: EntitlementLifecycle
    observed_at: datetime  # UTC, RFC3339

class Deductions(BaseModel):
    sales_tax_vat: Decimal
    platform_fee: Decimal
    payment_processing_fee: Decimal
    currency_conversion_fee: Decimal
    refunds: Decimal = Decimal("0")
    chargebacks: Decimal = Decimal("0")

class EntitlementLifecycle(BaseModel):
    # 各イベントの成否とUTC時刻。秘密情報を含まない。
    activated: LifecycleEvent
    offline_cached: LifecycleEvent
    deactivated: LifecycleEvent
    refund_revoked: LifecycleEvent

class LifecycleEvent(BaseModel):
    success: bool
    occurred_at: datetime | None  # Noneは未実行
    note: str = ""
```

### 2. 検証結果スキーマ

```python
class SalesGateDecision(BaseModel):
    channel: Literal["lemon-squeezy", "mcpize"]
    runs: list[SalesGateRunResult]  # 3件
    effective_deduction_rate: float  # 3回合計
    max_duration_seconds: int  # 3回の最大値。<=300必須
    total_manual_actions: int  # 0必須
    passed: bool
    decision: Literal["selected", "failed"]
    evaluated_at: datetime  # UTC

class SalesGateRunResult(BaseModel):
    run_id: UUID
    checkout_started_at: datetime
    license_visible_at: datetime
    duration_seconds: int
    gross_usd: Decimal
    total_deductions: Decimal
    effective_deduction_rate: float
    operator_manual_actions: int
    entitlement_ok: bool
```

### 3. Pydantic Schema 全体

```python
# 入力・出力とも次に禁止項目を含まない:
# - API key, secret, token
# - 個人情報（名前、メール、住所）
# - license文字列・ライセンスキー本体
# - 決済token・カード情報
```

### 4. 検証ルール

```python
VALIDATION_RULES = {
    "max_duration_seconds": 300,  # license_visible_at - checkout_started_at
    "max_effective_deduction_rate": 0.15,  # 3回合計
    "max_manual_actions_per_run": 0,
    "required_runs": 3,
}
```

### 5. エンタイトルメントライフサイクル検証

```python
LIFECYCLE_REQUIREMENTS = {
    "activate": ["activated.success == True"],
    "offline_cache": ["offline_cached.success == True"],
    "deactivate": ["deactivated.success == True"],
    "refund_revoke": ["refund_revoked.success == True"],
}
```

## Tasks

### Task 1: 販売ゲート検証スクリプトの雛形実装

**Week**: W2前半（Task 3のアカウント準備と並行するread-only実装）
**Budget**:
- user_active: 0分
- ai_estimate: 75分
- unattended_wait: 0分

**Files**:
- `scripts/sales_gate/validate_sales_gate.py`（新規）
- `scripts/sales_gate/check_manual_actions.py`（新規）
- `scripts/sales_gate/calculate_effective_rate.py`（新規）
- `tests/test_sales_gate_validator.py`（新規）

**Interfaces**:
- `ObservedSalesGateInput`の定義を実装
- `SalesGateDecision`の定義を実装
- バリデーション関数 (`validate_sales_gate_input`) を実装
- 入力のsanitization関数を実装

**Checkboxes**:
- [ ] 1. `validate_sales_gate_input`関数を定義し、`ObservedSalesGateInput`のPydanticモデルを作成
- [ ] 2. バリデーションのREDテストを作成（存在しない関数を呼び出す）
- [ ] 3. テストがFAILすることを確認（存在しない関数のためImportError）
- [ ] 4. `validate_sales_gate_input`を実装し、`ObservedSalesGateInput`を正しく検証
- [ ] 5. テストがPASSすることを確認
- [ ] 6. `test_sales_gate_validator.py`でpytestを実行し全件PASSを確認
- [ ] 7. `git commit -m "feat: implement sales gate validator scaffold (2026-08-10-monitor-guard-release-sales)"`

**RED test → FAIL → 実code → PASS → quality → exact commit**:

1. RED: テストコードで`scripts.sales_gate.validate_sales_gate`から`validate_sales_gate_input`をimport。存在しないためImportError
2. FAIL: pytestでImportErrorが発生することを確認
3. 実code: `validate_sales_gate_input`を実装
4. PASS: pytestでテストが通ることを確認
5. quality: `uv run ruff check scripts/sales_gate tests/test_sales_gate_validator.py`と`uv run mypy scripts/sales_gate`でエラー0を確認
6. commit: 上記メッセージでcommit

### Task 2: 販売ゲート検証スクリプトの完全実装

**Week**: W2後半（Task 4より先に完了）
**Budget**:
- user_active: 0分
- ai_estimate: 105分
- unattended_wait: 0分

**Files**:
- `scripts/sales_gate/validate_sales_gate.py`（更新）
- `scripts/sales_gate/check_manual_actions.py`（更新）
- `scripts/sales_gate/calculate_effective_rate.py`（更新）
- `tests/test_sales_gate_validator.py`（更新）

**Interfaces**:
- `validate_sales_gate_run`関数: 単一runの検証
- `validate_sales_gate_batch`関数: 3回分のバッチ検証
- `calculate_effective_deduction_rate`関数: 3回合計の実効控除率
- `check_operator_manual_actions`関数: 手動操作0の検証
- `validate_entitlement_lifecycle`関数: エンタイトルメントライフサイクルの検証

**Checkboxes**:
- [ ] 1. `validate_sales_gate_run`のREDテストを作成（単一runのduration、manual_actionsを検証）
- [ ] 2. テストがFAILすることを確認（検証ロジック未実装）
- [ ] 3. `validate_sales_gate_run`を実装
- [ ] 4. `validate_sales_gate_batch`のREDテストを作成（3回分の集計結果を検証）
- [ ] 5. テストがFAILすることを確認
- [ ] 6. `validate_sales_gate_batch`を実装
- [ ] 7. `calculate_effective_deduction_rate`を実装
- [ ] 8. `check_operator_manual_actions`を実装
- [ ] 9. `validate_entitlement_lifecycle`を実装
- [ ] 10. 全テストがPASSすることを確認
- [ ] 11. 品質チェック（ruff、mypy）を実行
- [ ] 12. `git commit -m "feat: complete sales gate validation logic (2026-08-10-monitor-guard-release-sales)"`

**RED test → FAIL → 実code → PASS → quality → exact commit**:

1. RED: `test_sales_gate_validator.py`に`validate_sales_gate_run`のテストを追加
2. FAIL: テストが失敗（関数未実装）することを確認
3. 実code: `validate_sales_gate_run`を実装
4. PASS: テスト通過を確認
5. RED: 次の関数`validate_sales_gate_batch`のテストを追加
6. FAIL: テストが失敗することを確認
7. 実code: 残りの関数をまとめて実装
8. PASS: 全テスト通過を確認
9. quality: ruff & mypyエラー0を確認
10. commit: 上記メッセージでcommit

Task 2で確定する最小実装は次のとおり。

```python
# scripts/sales_gate/validate_sales_gate.py
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

class LifecycleEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    success: bool
    occurred_at: datetime | None
    note: str = ""

    @model_validator(mode="after")
    def successful_event_has_time(self):
        if self.success and self.occurred_at is None:
            raise ValueError("successful lifecycle event requires occurred_at")
        return self

class Deductions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sales_tax_vat: Decimal
    platform_fee: Decimal
    payment_processing_fee: Decimal
    currency_conversion_fee: Decimal
    refunds: Decimal = Decimal("0")
    chargebacks: Decimal = Decimal("0")

class EntitlementLifecycle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activated: LifecycleEvent
    offline_cached: LifecycleEvent
    deactivated: LifecycleEvent
    refund_revoked: LifecycleEvent

class ObservedSalesGateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: Literal["lemon-squeezy", "mcpize"]
    run_id: UUID
    checkout_started_at: datetime
    license_visible_at: datetime
    gross_usd: Decimal
    deductions: Deductions
    operator_manual_actions: int
    entitlement_lifecycle: EntitlementLifecycle
    observed_at: datetime

    @field_validator("checkout_started_at", "license_visible_at", "observed_at")
    @classmethod
    def utc_only(cls, value: datetime) -> datetime:
        if value.utcoffset() is None or value.utcoffset().total_seconds() != 0:
            raise ValueError("UTC timestamp required")
        return value

    @field_validator("run_id")
    @classmethod
    def uuid4_only(cls, value: UUID) -> UUID:
        if value.version != 4:
            raise ValueError("run_id must be UUID v4")
        return value

    @model_validator(mode="after")
    def valid_money_and_order(self):
        if self.gross_usd <= 0 or any(value < 0 for value in self.deductions.model_dump().values()):
            raise ValueError("gross must be positive and deductions non-negative")
        if self.license_visible_at < self.checkout_started_at or self.observed_at < self.license_visible_at:
            raise ValueError("timestamp order is invalid")
        if self.operator_manual_actions < 0:
            raise ValueError("operator_manual_actions must be non-negative")
        return self

class SalesGateRunResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    run_id: UUID
    checkout_started_at: datetime
    license_visible_at: datetime
    duration_seconds: int
    gross_usd: Decimal
    total_deductions: Decimal
    effective_deduction_rate: float
    operator_manual_actions: int
    entitlement_ok: bool

class SalesGateDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    channel: Literal["lemon-squeezy", "mcpize"]
    runs: list[SalesGateRunResult]
    effective_deduction_rate: float
    max_duration_seconds: int
    total_manual_actions: int
    passed: bool
    decision: Literal["selected", "failed"]
    evaluated_at: datetime

def validate_sales_gate_batch(runs: list[ObservedSalesGateInput], evaluated_at: datetime) -> SalesGateDecision:
    if len(runs) != 3 or len({run.run_id for run in runs}) != 3:
        raise ValueError("exactly three unique runs required")
    if len({run.channel for run in runs}) != 1:
        raise ValueError("all runs must use one channel")
    gross = sum((run.gross_usd for run in runs), Decimal("0"))
    deducted = sum((sum(run.deductions.model_dump().values(), Decimal("0")) for run in runs), Decimal("0"))
    durations = [int((run.license_visible_at - run.checkout_started_at).total_seconds()) for run in runs]
    lifecycle_fields = ("activated", "offline_cached", "deactivated", "refund_revoked")
    lifecycle_ok = all(all(getattr(run.entitlement_lifecycle, name).success for name in lifecycle_fields) for run in runs)
    rate = float(deducted / gross)
    total_manual = sum(run.operator_manual_actions for run in runs)
    run_results = [SalesGateRunResult(run_id=run.run_id,
        checkout_started_at=run.checkout_started_at, license_visible_at=run.license_visible_at,
        duration_seconds=duration, gross_usd=run.gross_usd,
        total_deductions=sum(run.deductions.model_dump().values(), Decimal("0")),
        effective_deduction_rate=float(sum(run.deductions.model_dump().values(), Decimal("0")) / run.gross_usd),
        operator_manual_actions=run.operator_manual_actions,
        entitlement_ok=all(getattr(run.entitlement_lifecycle, name).success for name in lifecycle_fields))
        for run, duration in zip(runs, durations, strict=True)]
    passed = rate <= 0.15 and max(durations) <= 300 and total_manual == 0 and lifecycle_ok
    return SalesGateDecision(channel=runs[0].channel, runs=run_results,
        effective_deduction_rate=rate, max_duration_seconds=max(durations),
        total_manual_actions=total_manual, passed=passed,
        decision="selected" if passed else "failed", evaluated_at=evaluated_at)
```

```python
# tests/test_sales_gate_validator.py（Task 2で追加）
def test_batch_returns_canonical_decision_and_round_trips(three_valid_runs, evaluated_at):
    decision = validate_sales_gate_batch(three_valid_runs, evaluated_at)
    assert isinstance(decision, SalesGateDecision)
    assert decision.channel == "lemon-squeezy"
    assert len(decision.runs) == 3
    assert decision.total_manual_actions == 0
    assert SalesGateDecision.model_validate_json(decision.model_dump_json()) == decision
```

```bash
uv run pytest tests/test_sales_gate_validator.py -q
# => all tests passed
uv run ruff check scripts/sales_gate tests/test_sales_gate_validator.py
uv run mypy scripts/sales_gate
git add scripts/sales_gate tests/test_sales_gate_validator.py
git commit -m "feat: complete sales gate validation logic"
```

### Task 3: 販売ゲート実行準備（Lemon Squeezyアカウント／設定確認）

**Week**: W2
**Budget**:
- user_active: 30分
- ai_estimate: 15分
- unattended_wait: 0分

**Files**:
- `artifacts/sales-gate/lemon-squeezy/human-checkpoint.json`（外部操作前の明示承認、秘密値なし）
- `artifacts/sales-gate/lemon-squeezy/README.md`（新規・検証手順を記録）
- `scripts/sales_gate/check_environment.py`（新規）
- `scripts/sales_gate/record_checkpoint.py`（新規、UTC時刻と承認scopeだけをexclusive create）
- `tests/test_sales_environment.py`（新規）

**Interfaces**:
- Lemon Squeezy sandbox環境の設定確認
- テスト用15 USDのサブスクリプション商品がsandboxで作成済みであることを確認
- sandbox APIキーとwebhook設定が有効であることを確認

**Checkboxes**:
- [ ] 0. 外部sandbox操作の目的・対象・最大3購入を表示し、ユーザーの明示承認時刻を`human-checkpoint.json`へ記録する。承認がない場合はここで停止する
- [ ] 1. Lemon Squeezy sandboxダッシュボードにログインし、15 USD月額サブスクリプション商品が存在することを確認
- [ ] 2. sandbox APIキーが発行済みで、`.env`または環境変数に設定されていることを確認（値は表示しない）
- [ ] 3. webhookシークレットが設定済みであることを確認
- [ ] 4. `artifacts/sales-gate/lemon-squeezy/README.md`にsandbox環境の準備状況を記録
- [ ] 5. `git commit -m "docs: record lemon squeezy sandbox preparation (2026-08-10-monitor-guard-release-sales)"`

**RED test → FAIL → 実code → PASS → quality → exact commit**:

1. RED: `tests/test_sales_environment.py`で`required_names(env)`が不足名だけを返し、値を返さないことを記述する（3分）。
2. FAIL: `uv run pytest tests/test_sales_environment.py -q` → `ModuleNotFoundError: scripts.sales_gate.check_environment`（2分）。
3. 実装: `required_names(env: Mapping[str, str]) -> list[str]`を作り、`LEMON_SQUEEZY_API_KEY`と`LEMON_SQUEEZY_WEBHOOK_SECRET`の存在だけを検査する（5分）。
4. PASS: 同pytest、Ruff、mypyを実行する（5分）。
5. Human checkpoint: 不足0件を確認後、ユーザーがsandbox画面で商品とwebhookの存在だけを確認する。`record_checkpoint.py --scope lemon-squeezy-three-sandbox-purchases --output artifacts/sales-gate/lemon-squeezy/human-checkpoint.json`で承認scopeとUTC時刻だけをexclusive createし、値・URL・IDは保存しない（15分）。
6. Commit: `git add scripts/sales_gate/check_environment.py tests/test_sales_environment.py artifacts/sales-gate/lemon-squeezy/README.md && git commit -m "docs: record lemon squeezy sandbox preparation"`（2分）。

### Task 4: production-like checkout表示と観測値の手動入力

**Week**: W3
**Depends on**: Task 1、Task 2、Task 3が全てPASS・commit済みであること
**Budget**:
- user_active: 45分
- ai_estimate: 65分
- unattended_wait: 0分
- 人間の操作待ち時間を含む

**Files**:
- `artifacts/sales-gate/lemon-squeezy/run-001.json`
- `artifacts/sales-gate/lemon-squeezy/run-002.json`
- `artifacts/sales-gate/lemon-squeezy/run-003.json`

**Interfaces**:
- `ObservedSalesGateInput`を取り込むCLIスクリプト
- 観測値のJSONへの書き出し

**Checkboxes**:
- [ ] 1. production相当のcheckoutページを人間がブラウザで開き、`checkout_started_at`をUTCで記録する
- [ ] 2. 15 USD sandbox購入をブラウザで完了し、`license_visible_at`をUTCで記録する
- [ ] 3. 購入後、エンタイトルメントライフサイクル（activate→offline cache→deactivate→refund）を人間が実行し、各イベントの成否と時刻を記録する
- [ ] 4. 取得した観測値を`validate_sales_gate_input`CLIでJSONファイルに書き出す
- [ ] 5. この操作を3回繰り返し、run-001〜003のJSONを作成する
- [ ] 6. 生成されたJSONがsanitizedであることを確認（grepでAPIキー、token、license文字列が0件）
- [ ] 7. `git commit -m "data: add lemon squeezy sales gate runs (2026-08-10-monitor-guard-release-sales)"`

**RED test → FAIL → 実code → PASS → quality → exact commit**:

本タスクは明示checkpoint後の人間観測であり、判定器へ渡す唯一の業務入力は3件の`ObservedSalesGateInput`である。`operator_manual_actions`は購入者操作ではなく、購入完了からライセンス可視化までに販売者が介入した回数を表す。

1. 人間操作: sandbox checkoutを実施し、`checkout_started_at`を記録
2. 人間操作: 購入完了後に`license_visible_at`を記録
3. 人間操作: エンタイトルメントライフサイクルを実施
4. スクリプト実行: `validate_sales_gate_input`に観測値を渡してJSONを生成
5. 検証: 生成JSONのsanitizationを確認
6. commit: 上記メッセージでcommit

### Task 5: 販売ゲート判定と結果記録

**Week**: W4
**Budget**:
- user_active: 10分（判定確認のみ）
- ai_estimate: 70分
- unattended_wait: 0分

**Files**:
- `artifacts/sales-gate/lemon-squeezy/decision.json`（新規）
- `scripts/sales_gate/run_sales_gate_validation.py`（新規・実行用エントリポイント）

**Interfaces**:
- `validate_sales_gate_batch`を使用して3回分の結果を集計
- 判定結果を`SalesGateDecision`スキーマで保存

**Checkboxes**:
- [ ] 1. 3回分のJSONを読み込み、バッチ検証を実行するスクリプトを作成
- [ ] 2. 実効控除率を計算し、15%以下であることを確認
- [ ] 3. 各runの`duration_seconds`が300以下であることを確認
- [ ] 4. `operator_manual_actions`が全runで0であることを確認
- [ ] 5. エンタイトルメントライフサイクルが全runで成功していることを確認
- [ ] 6. 判定結果を`decision.json`に書き出す
- [ ] 7. 判定結果を人間が確認し、Lemon Squeezy採用の可否を決定する
- [ ] 8. `git commit -m "feat: complete sales gate evaluation for lemon squeezy (2026-08-10-monitor-guard-release-sales)"`

**RED test → FAIL → 実code → PASS → quality → exact commit**:

1. RED: `run_sales_gate_validation.py`のテストを`tests/test_sales_gate_validator.py`に追加（3回分のJSONから判定するロジック）
2. FAIL: テストが失敗することを確認
3. 実code: `run_sales_gate_validation.py`を実装
4. PASS: テストが通ることを確認
5. 実データで実行: 3回分のJSONを読み込み、判定を実行
6. quality: ruff & mypyを実行
7. commit: 上記メッセージでcommit

### Task 6: Lemon不合格時のMCPize評価（条件付き）

**Week**: W4
**Budget**:
- user_active: 45分（条件成立時のみ）
- ai_estimate: 30分
- unattended_wait: 0分

**前提条件**: Task 5でLemon Squeezyが不合格（`decision.json`の`passed=false`）の場合のみ実施

**Files**:
- `artifacts/sales-gate/mcpize/run-001.json`
- `artifacts/sales-gate/mcpize/run-002.json`
- `artifacts/sales-gate/mcpize/run-003.json`
- `artifacts/sales-gate/mcpize/decision.json`

**Interfaces**:
- Task 4で使用したものと同じ`ObservedSalesGateInput`スキーマ
- `validate_sales_gate_batch`を再利用

**Checkboxes**:
- [ ] 1. MCPizeのsandbox環境で15 USDのサブスクリプション商品が作成済みであることを確認
- [ ] 2. Task 4と同一手順でsandbox購入を3回実行し、観測値をJSONに記録
- [ ] 3. `validate_sales_gate_batch`でMCPizeの3回分を検証
- [ ] 4. 判定結果を`artifacts/sales-gate/mcpize/decision.json`に保存
- [ ] 5. 人間がMCPize採用の可否を決定
- [ ] 6. `git commit -m "data: evaluate mcpize as fallback channel (2026-08-10-monitor-guard-release-sales)"`

**RED test → FAIL → 実code → PASS → quality → exact commit**:

1. 人間操作: MCPizeのsandboxで購入を実施し、観測値を記録
2. スクリプト実行: 既存の検証スクリプトでMCPizeの結果を検証
3. 検証: `decision.json`を確認
4. commit: 上記メッセージでcommit

### Task 7: リリースパッケージ検証とT0記録

**Week**: W4
**Budget**:
- user_active: 25分（公開認可と外部画面操作）
- ai_estimate: 40分
- unattended_wait: 5分（pipx/uvxインストール待ち）

**Files**:
- `scripts/release/verify_release_install.py`（新規）
- `tests/test_release_install.py`（新規）
- `artifacts/release-sales/t0.json`（新規）
- `uv.lock`（更新）

**Interfaces**:
- PyPIへの公開状態確認
- `uvx monitor-guard --version`の実行結果
- `pipx install monitor-guard`の実行結果

**Checkboxes**:
- [ ] 1. PyPIに`monitor-guard`パッケージが公開済みであることを`pip index versions monitor-guard`で確認
- [ ] 2. `uv.lock`が最新であることを確認
- [ ] 3. `uvx monitor-guard --version`を一時環境で実行し、バージョンが表示されることを確認
- [ ] 4. `pipx install monitor-guard`を一時環境で実行し、正常にインストールされることを確認
- [ ] 5. `build/sdist`と`build/wheel`が正常に生成されることを確認
- [ ] 6. READMEの手順に従い、実際のパスでコマンドを実行し、エラーが発生しないことを確認（シェルの強制成功化演算子を使用しない）
- [ ] **Step 7: `T0 = max(PyPI package available時刻, checkout/license available時刻)`をUTCで`artifacts/release-sales/t0.json`に記録する。** (5分)
- [ ] 8. `git commit -m "chore: verify release package and record T0 (2026-08-10-monitor-guard-release-sales)"`

**RED test → FAIL → 実code → PASS → quality → exact commit**:

1. RED: `test_release_install.py`にインストール検証のテストを追加
2. FAIL: テストが失敗することを確認（パッケージが存在しない場合）
3. 実code: `verify_release_install.py`を実装
4. PASS: テストが通ることを確認
5. 実際の環境で検証を実行
6. quality: ruff & mypyを実行
7. commit: 上記メッセージでcommit

### Task 8: 最終検証と全体まとめ

**Week**: W4
**Budget**:
- user_active: 10分（最終handoff確認）
- ai_estimate: 30分
- unattended_wait: 0分

**Files**:
- `artifacts/sales-gate/summary.md`（新規）
- 更新されたREADME

**Interfaces**:
- 全タスクの成果物の整合性確認
- 販売ゲート判定結果の最終確認

**Checkboxes**:
- [ ] 1. 全タスクのチェックボックスが完了していることを確認
- [ ] 2. `artifacts/sales-gate/`配下の全JSONがsanitizedであることを最終確認
- [ ] 3. 販売ゲートの最終判定結果を`summary.md`にまとめる
- [ ] 4. READMEに販売チャネル（Lemon or MCPize）とT0を記載
- [ ] 5. 全テスト（pytest）がPASSすることを確認
- [ ] 6. ruff、mypyのエラーが0であることを確認
- [ ] 7. `git commit -m "docs: summarize sales gate results and finalize release (2026-08-10-monitor-guard-release-sales)"`

**RED test → FAIL → 実code → PASS → quality → exact commit**:

1. 検証: 全テストを実行しPASSを確認
2. 検証: ruff、mypyを実行しエラー0を確認
3. 検証: sanitized JSONを最終確認
4. 記録: summary.mdを作成
5. commit: 上記メッセージでcommit

## Final Verification

| 検証項目 | 方法 | 合格基準 |
|---|---|---|
| 販売ゲート条件 | `decision.json`の`passed=true` | 実効控除率<=15%、duration<=300秒、manual=0 |
| エンタイトルメントライフサイクル | `validate_entitlement_lifecycle`の結果 | activate→offline→deactivate→refund revokeが全て成功 |
| sanitized JSON | grepで禁止項目を検索 | APIキー、token、license文字列が0件 |
| リリースパッケージ | `uvx`/`pipx`の一時環境インストール | バージョン表示が成功し、importがエラーなし |
| README検証 | 実際のパスでコマンド実行 | 強制成功化を行わないコマンドでエラーなし |
| テスト品質 | pytest実行 | 全テストPASS、coverage 80%以上 |
| 静的品質 | ruff、mypy実行 | エラー0件 |
| T0記録 | `artifacts/release-sales/t0.json` | UTCで記録済み、PyPI/checkout両方のavailable時刻を確認 |

## Traceability

| 要件 | タスク | 成果物 |
|---|---|---|
| 第14章ゲート1（実効控除率15%以下） | Task 5, 6 | `decision.json`, `calculate_effective_rate.py` |
| 第14章ゲート2（license_visible - checkout_started <= 300秒） | Task 4, 5 | `run-*.json`, `validate_sales_gate.py` |
| 第14章ゲート3（operator_manual_actions=0） | Task 4, 5 | `run-*.json`, `check_manual_actions.py` |
| 第14章ゲート5（sanitized JSON保存） | Task 4 | `run-*.json` |
| 第14章ゲート6（エンタイトルメントE2E） | Task 4 | `run-*.json`（lifecycle events） |
| 第14章ゲート7（Lemon不合格時MCPize評価） | Task 6 | `artifacts/sales-gate/mcpize/` |
| 第14章ゲート8（両方不合格時の対応） | Task 6 | 人間判断記録 |
| 第20章（リリースパッケージ検証） | Task 7 | `verify_release_install.py`, `t0.json` |
| 第20章（T0記録） | Task 7 | `t0.json` |
| 第20章（analytics既定OFF） | Task 8 | 設定確認記録 |
| FR-016（セルフサービス） | Task 7 | README actual path検証 |
| NFR-012（配布） | Task 7 | `uvx`/`pipx`検証結果 |
| R-12（Lemon不合格） | Task 6 | MCPize評価結果 |
| C-5, C-6, I-6, M-1 | 全タスク前提 | 本計画開始前に解消済み |

## Handoff

### 次工程への引き継ぎ事項

| 引き継ぎ項目 | 内容 | 担当 |
|---|---|---|
| 販売ゲート判定結果 | `artifacts/sales-gate/<selected-channel>/decision.json`を確認し、採用チャネルを確定する | 開発者 |
| T0記録 | `artifacts/release-sales/t0.json`を確認し、市場観測期間（Day 1〜28）の開始を公式に記録する | 開発者 |
| 販売チャネル設定 | 採用チャネル（Lemon Squeezy/MCPize）のproduction設定を有効化する | 開発者 |
| リリース状態 | パッケージがPyPIで公開済みであることを`uvx monitor-guard --version`で最終確認 | 開発者 |
| 次計画 | W5市場観測計画（KPI baseline計測）を開始する。定常2h＋予備3hの枠で、KPI確認、匿名error集計、security通知確認を行う | 開発者 |

### 引き継ぎ条件

- [ ] 販売ゲート判定が完了し、採用チャネルが確定している
- [ ] T0がUTCで記録されている
- [ ] リリースパッケージがPyPIで公開され、`uvx`/`pipx`でインストール可能である
- [ ] 全テストがPASSし、静的品質チェックがエラー0である
- [ ] 本計画の全タスクのチェックボックスが完了している

---

**最終更新**: 2026-08-10
**次回レビュー**: 2026-08-17（W5開始時）
