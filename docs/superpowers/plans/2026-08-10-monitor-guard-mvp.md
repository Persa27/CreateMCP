# MonitorGuard MVP Master Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

MonitorGuard MVPを開発から公開、市場判定まで、週5時間の制約内で完了させる。

共通Core（OS・外部API非依存）を先行実装し、その後MonitorGuardをUbuntu 22.04/24.04向けに構築する。公開後28日間で市場KPIを観測し、排他的判定に基づき継続・改善・ピボット・撤退を決定する。

- Python 3.12+, uv, Typer, MCP SDK, Pydantic, HTTPX, SQLite, TOML, pytest, Ruff, mypy, GitHub Actions

## Global Constraints

- 週5時間（平日各30分、休日各2時間）を厳守し、繰越・前借り不可。
- 既定はread-only。外部への書込みは`--apply`/`apply:true`のみ。
- 秘密情報（APIキー、URL資格情報、env値）を保存・出力しない。
- Free/Pro境界は既定に固定し、個別サポート・クラウド機能を追加しない。
- LockGuardは市場ゲート成立前に実装しない。
- 全決定をT0基準のUTCで記録する。

## agentic workers

本マスタープランは、4つの実行プラン（`implementation`、`release-sales`、`market-validation`、`operations-lockguard-gate`）を統括する単一の調整成果物である。各実行プランは独立したworkerによって駆動され、本マスタープランはそれらの依存関係、時間枠、成果物、ゲート、handoff条件を定義する。worker構成はsubagent-driven方式を採用し、各プランは専任のfresh DeepSeek V4 Flash workerが担当する。全workerは共通のspec reviewおよびcode-quality reviewプロセスを経てから成果物を確定する。

実行プラン4件の名称と責務は次の通り固定する。

| プラン名 | 責務 | 期間 |
|---|---|---|
| `implementation` | guard-core、MonitorGuard MVP、独立analytics backendの実装、テスト、CI、WSL2統合 | W1〜W4 |
| `release-sales` | 販売アカウント準備、sandbox検証、公開認可、PyPI配布、カタログ登録 | W2〜W4（アカウント準備はW2から並行可） |
| `market-validation` | 公開後28日間のKPI観測、継続・改善・ピボット判定、判定根拠の保存 | W5〜W9 |
| `operations-lockguard-gate` | 保守運用、LockGuard着手 gate、Core再利用評価、判定後24時間以内のgate開始 | W9〜W12 |

依存関係は`implementation → release-sales → market-validation → operations-lockguard-gate`の一方向とする。ただし、外部公開を伴わない`release-sales` Task 1/2のvalidator実装とTask 3の販売アカウント準備だけは`implementation`と並行してW2から開始できる。Task 4のsandbox観測はTask 1/2/3完了後のW3、実公開は`implementation`の受入基準（第20章全項目合格）確認後のW4に限定する。

## Goal

MonitorGuard MVPを開発開始から遅くとも第4週末までに公開し、公開日の翌日をDay 1として28日間市場KPIを観測する。第17章の排他的判定に従い、MonitorGuardの継続、14日改善実験、LockGuardへのピボット、両製品撤退のいずれか一つを確定する。事業上の最終成功基準は、税・決済手数料控除後の月間売上が判定日の為替換算で10,000円以上となることである。

本マスタープランはcoordination artifactであり、TDDタスクや実装コードを含まない。各実行プランが持つべき実装詳細、テスト、手順は各プラン本文に委譲する。本マスタープランは依存関係、スケジュール、handoff、見積り、指摘対応の割当てのみを定義する。

## Architecture

本マスタープランが管理するシステム構成は、`guard-core`、`monitor-guard`、`lock-guard`の3層構造である。`guard-core`はOS・製品・外部APIに依存しない純粋な判定層であり、正規化済みデータだけを受け取り、スナップショット、差分、ポリシー、重大度、履歴イベント、レポートモデルを返す。`monitor-guard`はcron/systemd discovery、Healthchecks adapter、application service、CLI/MCP serverを担う。`lock-guard`は市場ゲート成立後にのみ開発を開始する。

依存方向は`monitor-guard → guard-core`、`lock-guard → guard-core`の一方向とし、`guard-core`は上位層へ依存しない。application serviceを唯一のユースケース入口とし、CLIとMCPは同じメソッドを呼ぶ薄いアダプターとする。ライセンス層はPro機能の権利判定だけを行い、ジョブ、コマンド、チェック内容を販売基盤へ送信しない。

各実行プランの入力/出力artifact、開始条件、完了条件、review gate、次プランhandoffは次の通り。

### implementation

| 項目 | 内容 |
|---|---|
| 入力artifact | 要件定義書（GS-PRD-001）、本マスタープラン、WSL2 Ubuntu環境（`F:\WSL\MonitorGuard-Ubuntu`）、リポジトリ`F:\work\CreateMCP` |
| 出力artifact | guard-core実装、monitor-guard実装、analytics-backend実装、単体/統合テスト一式、CI設定（GitHub Actions 22.04/24.04 matrix）、受入基準合格証跡、README |
| 開始条件 | W1開始時点でリポジトリ骨格、uv/Python 3.12環境、WSL2 Ubuntuが利用可能であること |
| 完了条件 | 第20章の受入基準を全項目合格し、`implementation` acceptance記録を`artifacts/implementation/acceptance.json`へ保存する |
| review gate | W2末: guard-core unit coverage 90%以上、OS/API import 0件。W3末: fixtureとWSL実環境でdiscover/list/unmonitored/status成功。W4末: analytics UTC/保持を含む第20章全項目合格 |
| 次プランhandoff | `acceptance.json`を`release-sales`へ渡し、実公開を許可する |

### release-sales

| 項目 | 内容 |
|---|---|
| 入力artifact | `implementation`のacceptance.json、販売チャネル比較表（第14章）、価格設定（第15章）、ライセンス設計（第8章、第13章） |
| 出力artifact | 販売アカウント設定、sandbox検証結果（3回×候補チャネル）、公開認可記録、PyPI package、カタログ登録（GitHub、公式MCP Registry、Smithery）、T0記録 |
| 開始条件 | W2開始時点で販売アカウント準備タスクを並行開始できる。実公開は`implementation`のacceptance確認後 |
| 完了条件 | 第14章の販売ゲート全項目合格、PyPI packageとproduction checkout/license発行の両方が利用可能になり、T0をUTCで記録する |
| review gate | W3末: sandbox購入3回の実効控除率15%以下、license表示300秒以内、operator manual actions 0。W4末: 公開認可とT0記録 |
| 次プランhandoff | `T0`のUTC時刻と販売ゲート証跡を`market-validation`へ渡す |

### market-validation

| 項目 | 内容 |
|---|---|
| 入力artifact | T0記録、販売台帳、analytics collector設定、補助指標（license activation、issue件数、PyPI download） |
| 出力artifact | Day 1〜28の日次KPI記録、Day 28判定結果（4分岐の排他的1件）、判定根拠値、改善実験記録（該当時） |
| 開始条件 | T0が記録され、`release-sales`からhandoffを受けた時点 |
| 完了条件 | T0+28×24hに初回判定を実行し、結果を`market-validation/artifacts/decision/day28-decision.json`へ保存する。改善実験の場合、I0を記録しI0+14×24hに再判定する |
| review gate | W5末: Day 1〜7 KPI baseline確定。W6末: Day 8〜14 snapshot。W7末: Day 15〜21 snapshot。W8末: Day 22〜28 KPI確定。W9: 排他的判定1件を確定 |
| 次プランhandoff | 判定結果と`MONITOR_CONTINUE_AND_LOCK_START`または`LOCK_PIVOT`の別を`operations-lockguard-gate`へ渡す。`ONE_IMPROVEMENT`の場合、LockGuard着手を保留する |

### operations-lockguard-gate

| 項目 | 内容 |
|---|---|
| 入力artifact | 市場判定結果（`MONITOR_CONTINUE_AND_LOCK_START`または`LOCK_PIVOT`）、guard-core公開API一覧、LockGuard最小スコープ（第21章）、保守運用基準（第22章） |
| 出力artifact | Core再利用評価結果（7ユースケース中5件以上）、LockGuard着手gate判定、保守運用記録、撤退判定記録（該当時） |
| 開始条件 | 市場判定の結果が`MONITOR_CONTINUE_AND_LOCK_START`または`LOCK_PIVOT`であり、判定後24時間以内にgateを開始する |
| 完了条件 | Core再利用率71.4%以上を確認し、LockGuard着手を許可する。または再評価で5件未満の場合、LockGuard実装を停止する。保守運用は週60分以内を継続する |
| review gate | W9: 市場判定の排他性確認。W10: Core再利用率の算出。W11: LockGuard着手の可否。W12: 保守運用の週次実績 |
| 次プランhandoff | 本プランが最終プランであり、後続プランはない。LockGuard着手後の詳細は別プランで定義する |

## Tech Stack

技術スタックはPython 3.12以上、uv、Typer、公式Python MCP SDK、Pydantic、HTTPX、SQLite、TOML、pytest、pytest-asyncio、pytest-httpx、Ruff、mypy、PyPI、GitHub Actionsで固定する。配布経路は`uvx monitor-guard`または`pipx install monitor-guard`とする。Linux統合試験環境は`F:\WSL\MonitorGuard-Ubuntu`とし、Windowsをhostとする。リポジトリは`F:\work\CreateMCP`に置く。

## Global Constraints

- 開発時間は平日各30分以内、休日各2時間以内、週合計5時間以内とする。NFR-010として固定する。
- 安定後の保守時間は2製品合計週60分以内とする。NFR-011として固定する。
- 既存巨大プランを置換するmaster plan本文であり、実装codeや個別stepを再掲しない。
- 曖昧な代替記述を禁止する。実行選択質問を禁止する。subagent-driven既選択方式を採用する。
- LockGuard本体は市場ゲート成立前に実装しない。第21章の着手条件を尊重する。
- `guard-core`はOS・製品・外部APIに依存しない純粋な判定層とする。
- 既定はread-onlyで、外部作成は`--apply`または`apply:true`だけに限定する。
- 設定とDBはWSL distributionのext4内だけに置く。DrvFs配下は設定・DBの保証対象外とする。
- 製品履歴90日、analytics raw 13か月、日次集計24か月、Day 28判定snapshot 36か月の保持期間を固定する。
- 各実行プランは本マスタープランに定義された依存関係に従い、逆方向の依存を発生させない。

---

## 依存関係とスケジュール

### プラン間依存

```text
implementation ──acceptance.json──> release-sales ──T0記録──> market-validation ──判定結果──> operations-lockguard-gate
```

`release-sales` Task 1/2のvalidator実装とTask 3の販売アカウント準備は`implementation`と並行してW2から開始できる。Task 4はそれら3 task完了後のW3に実行する。実公開（PyPI公開、production checkout/license発行）は`implementation`のacceptance確認後でなければ実行しない。市場日程は計画weekよりT0を優先し、`d = T0_actual - T0_planned`の日数だけW5以降の市場観測、初回判定、改善期間、LockGuard着手milestoneを後ろへ移す。市場Day 1〜28の28×24時間とImprovement Day 1〜14の14×24時間を短縮しない。

### 12週スケジュール

週表の記号は次の通り。

- `UAM`: user_active_minutes（週の作業実績、合否判定に使用）
- `AEM`: ai_execution_minutes_estimate（AI実行時間の見積り、合否判定に使用しない）
- `UW`: unattended_wait（待機時間、合否判定に使用しない）
- `HA`: human actions（手動操作数、参考値）
- `Gate`: 週末ゲート

合否は`UAM`だけを使用し、毎週300分以下であることを要求する。`AEM`と`UW`には事業上の上限を置かず、合否へ算入しない。`HA`は販売アカウント操作、sandbox購入、公開認可、KPI確認、backup/archive認可など、ユーザー本人だけが実行できる操作を指す。AIによる生成・テスト・レビュー・CI確認はすべて`AEM`である。

| 週 | プラン | UAM | AEM | UW | HA | Gate |
|---|---:|---:|---:|---:|---:|---|
| W1 | implementation | 15 | 290 | 60 | 1 | WSL起動確認。hello test、Ruff、mypyはAI/CIが確認 |
| W2 | implementation + release-sales（アカウント準備） | 30 | 310 | 90 | 2 | 本人確認と2FAを完了。Core検証はAI/CIが確認 |
| W3 | implementation + release-sales（sandbox検証） | 45 | 330 | 120 | 4 | 明示checkpoint後にsandbox購入3回と証跡確認 |
| W4 | implementation + release-sales（公開） | 105（MCPize fallbackなしは60） | 398 | 150 | 7 | acceptance確認、販売gate判定、条件付きMCPize 3 run、公開認可、PyPI/販売画面操作、T0確認 |
| W5 | market-validation | 120 | 230 | 30 | 1 | Day 1〜7 sanitized KPI確認 |
| W6 | market-validation | 120 | 230 | 30 | 1 | Day 8〜14 sanitized KPI確認 |
| W7 | market-validation | 120 | 230 | 30 | 1 | Day 15〜21 sanitized KPI確認 |
| W8 | market-validation | 120 | 230 | 30 | 1 | Day 22〜28 KPI確認。T0+28×24h以後に固定 |
| W9 | market-validation + operations-lockguard-gate | 45 | 180 | 60 | 2 | 排他的判定の承認とgate開始checkpoint |
| W10 | operations-lockguard-gate | 20 | 240 | 90 | 1 | Core再利用証跡の承認 |
| W11 | operations-lockguard-gate | 20 | 240 | 90 | 1 | 署名済みhandoffの承認 |
| W12 | operations-lockguard-gate | 30 | 210 | 60 | 1 | backupまたはarchiveの明示承認 |

W5〜W8の通常UAMは120分である。contingencyを実際に使った分は同じ週のUAMへ加算し、`通常120分 + contingency実使用分 <= 300分`で合否判定する。contingency上限180分はsecurity critical、data loss、公開済み機能のrelease blockerだけに使い、未使用分は週末に消滅し、前借り・翌週繰越を行わない。

T0遅延が発生した場合、市場期間を同日数移動する。28×24時間の短縮を禁止する。公開基準を下げて計画weekだけを守ることを禁止する。

### AEMの扱い

`AEM`はAI実行時間の見積りであり、合否判定に使用しない。AIが自律実行するコード生成、テスト、レビュー、CI確認はすべて`AEM`へ記録する。`UW`も制限対象外である。

### Human Actionの内訳

`HA`は各週の人的操作の回数を示す。主な操作は次の通り。

| 操作種別 | 想定回数/週 | 備考 |
|---|---|---|
| 販売アカウント設定 | W2: 1回 | Lemon Squeezyアカウント作成、API key取得 |
| sandbox購入 | W3: 3回 | 15 USD×3回、同一チャネル |
| 公開認可 | W4: 1回 | acceptance確認後の明示操作 |
| PyPI/registry登録 | W4: 2回 | PyPI publish、MCP Registry登録 |
| WSL install確認 | W1: 1回、W4: 1回 | クリーン環境での導入試験 |
| ユーザー承認 | 必要週: 1回 | AIレビュー結果の承認だけをUAMへ算入 |
| KPI確認 | W5〜W8: 各週1回 | dashboards確認 |
| backup/archive認可 | W12: 1回 | 撤退判定時のarchive認可 |

### User Effort Table

`UAM`の内訳をプラン別・作業種別ごとに示す。週合計だけを合否判定に使う。

| 週 | プラン | user_active_minutes | ai_execution_minutes_estimate | unattended_wait | 人間操作を含む内訳 |
|---|---|---:|---:|---:|---|
| W1 | implementation | 15 | 290 | 60 | WSL起動・systemd状態確認15 |
| W2 | release-sales | 30 | 310 | 90 | 販売アカウント本人確認・2FA 30 |
| W3 | release-sales | 45 | 330 | 120 | sandbox購入3回とsanitized証跡45 |
| W4 | implementation + release-sales | 105（MCPize fallbackなしは60） | 398 | 150 | acceptance確認15、販売gate確認10、条件付きMCPize 45、公開認可15、PyPI/販売画面操作15、T0確認5 |
| W5 | market-validation | 120 | 230 | 30 | sanitized KPI確認120 |
| W6 | market-validation | 120 | 230 | 30 | sanitized KPI確認120 |
| W7 | market-validation | 120 | 230 | 30 | sanitized KPI確認120 |
| W8 | market-validation | 120 | 230 | 30 | sanitized KPI確認120 |
| W9 | market-validation + operations-lockguard-gate | 45 | 180 | 60 | 判定承認25、gate開始承認20 |
| W10 | operations-lockguard-gate | 20 | 240 | 90 | Core再利用証跡確認20 |
| W11 | operations-lockguard-gate | 20 | 240 | 90 | 署名handoff確認20 |
| W12 | operations-lockguard-gate | 30 | 210 | 60 | backup/archive承認30 |

## 元レビュー17件の対応表

C-1〜C-7、I-1〜I-7、M-1〜M-3を4つの実行プランへ割り当てる。具体的なTaskは各実行プランだけが持つ。

| 指摘ID | 内容 | 対応プラン | 対応項目 |
|---|---|---|---|
| C-1 | fresh cloneでbuild/dev依存/`uv.lock`が再現不能 | implementation Task 1 | build backend、root dev group、tracked lock、`uv sync --all-packages --all-groups --locked` |
| C-2 | application serviceがfixture固定の成功実装 | implementation Task 7/10 | 実adapter DI、型付き`RunResult.data`、同一serviceによるCLI/MCP deep equality |
| C-3 | 任意文字列でProになる署名検証 | implementation Task 8 | 実RSA検証をmonitor-guard境界で実装し、valid/tamper/wrong-key/expiredを検証 |
| C-4 | Free/Pro gateがserviceへ未接続 | implementation Task 7〜9 | 全Pro操作を単一helperでgate、dry-run Free、apply Pro、失効後history read可 |
| C-5 | 実行可能な販売providerが存在しない | release-sales Task 1〜5 | `ObservedSalesGateInput`だけを判定入力とし、人間観測のsanitized証跡を検証 |
| C-6 | W4の368分をユーザー工数と誤集計 | master schedule / 全計画 | UAMを人間能動操作だけへ再分類。W4 UAM最大60分 |
| C-7 | KPI schema/window/dedupeが破綻 | market-validation Task 1〜5 | 単一schema、3キーdedupe、28日窓のpaid集合、fake clock、immutable snapshot |
| I-1 | snapshot/diff契約不一致 | implementation Task 3/4 | `compare(before: Snapshot, after: Snapshot)`だけを公開し入力IDを保持 |
| I-2 | grace計算が次回2回を使わない | implementation Task 5/9 | schedule adapterでUTC次回2回を算出し、不能時はapply対象外 |
| I-3 | clean UbuntuでWSL手順失敗 | implementation Task 1/5/10 | host/distro検査を分離しno-crontabを成功扱い |
| I-4 | unknown/ambiguousがFindingへ到達しない | implementation Task 6/7 | match結果からFindingを作る純粋関数をserviceへ結線 |
| I-5 | analytics backend境界がない | implementation Task 10 / market-validation | client既定OFFと独立`analytics-backend`を分離し、NFR-009をfake clock検証。sanitized manual KPIも同一schemaで使用 |
| I-6 | テストが欠陥を見逃す | implementation Task 10 / release-sales / operations | 正式SARIF schema、CLI/MCP deep equality、注入clock、隔離temp挙動テスト |
| I-7 | 一文書へ独立subsystemを詰め込み | 5計画全体 | master＋4実行計画へ分割済み |
| M-1 | FilesとStep成果物不一致 | 全実行計画 | 各Taskに正確なFiles manifestとmanifest contractを置く |
| M-2 | Registryと型注釈不一致 | implementation全Task | Canonical Interfacesを正本にsignature contract testで照合 |
| M-3 | 依存記述の矛盾 | implementation Task 1 | Python 3.12+、CoreはPydanticのみ、OS/API/製品依存0に固定 |

## 時間管理と合否判定

## 最終独立レビュー10件の修正対応表

| ID | 修正plan / Task | 確定した変更 |
|---|---|---|
| F1 | implementation Task 3 | `guard_core.snapshot`は`guard_core.models.NormalizedResource`だけをimportし、製品層import 0をtestする |
| F2 | implementation Task 7/10 | 未定義fixture factoryを廃止し、CLI/MCPが同じ注入済み`MonitorGuardService`と固定`run_id_factory`を使用する |
| F3 | implementation Task 5/7 | `CronJobSource`、`SystemdTimerSource`、`build_default_sources`、`DiscoveryResult`を一意化し、no-crontab=complete、権限不足=incompleteとする |
| F4 | implementation Task 9 | License/History/Grace/Applyをconstructor DIし、全Pro use caseと具体data modelを`MonitorGuardService`へ結線する |
| F5 | implementation Task 10 | 独立`analytics-backend`でUTC 00:15、48時間、raw 13月、daily 24月、immutable Day 28 36月を実装・検証する |
| F6 | release-sales Task 1〜4 | validator Task 1/2をW2、account Task 3をW2、観測Task 4をW3とするDAGへ修正する |
| F7 | release-sales Task 2/5 | `validate_sales_gate_batch`は3件の`SalesGateRunResult`を含む`SalesGateDecision`を返し、round-trip検証する |
| F8 | market-validation Task 2〜4 | `WindowMetrics`、`DecisionResult`、initial/improvement判定、3 CLI commandを完全な型・実コード・testで固定する |
| F9 | operations-lockguard-gate Task 1/2 | `models.py`、`contract.py`、`gate.py`、`reuse.py`、`artifact.py`とRSA handoffの実コードを定義する |
| F10 | operations-lockguard-gate Task 1 | raw signature文字列を廃止し、parameter名・kind・正規化annotation・returnの`CallableSpec`比較にする |

この表は修正箇所の索引であり、各実行planのCanonical Interfacesと実コードを正本とする。

各週の合否は`UAM`（user_active_minutes）だけを使用する。`UAM <= 300`を毎週満たすことを合格とする。`AEM`と`UW`は合否判定に使用しない。`HA`は操作回数の参考値である。

`UAM`の記録は各プランが週次で`artifacts/time-tracking/{YYYY-Www}.json`へ保存する。記録には日付、操作、分数、プラン名、`performed_by: "user"`を含める。AI作業と待機は別recordへ保存する。週末ゲートではUAMだけを合計し、300分超なら翌週へ前借りせずP1を停止する。

## Handoff Artifacts

本マスタープランが管理する主要な成果物と保存先は次の通り。各プランの詳細な成果物はプラン本文で定義する。

| 成果物 | 保存先 | 生成プラン | 時期 |
|---|---|---|---|
| implementation acceptance.json | `artifacts/implementation/acceptance.json` | implementation | W4末 |
| sales gate証跡 | `artifacts/sales-gate/lemon-squeezy/run-001.json` | release-sales | W3〜W4 |
| sales gate判定 | `artifacts/sales-gate/<selected-channel>/decision.json` | release-sales | W4 |
| T0記録 | `artifacts/release-sales/t0.json` | release-sales | W4末 |
| Day 28判定結果 | `market-validation/artifacts/decision/day28-decision.json` | market-validation | T0+28×24h |
| 改善実験記録 | `market-validation/artifacts/decision/improvement.json` | market-validation | I0+14×24h |
| Core再利用評価 | `artifacts/gate/core-reuse-score.json` | operations-lockguard-gate | W10 |
| RSA署名済みLockGuard handoff | `artifacts/gate/handoff-artifact.json`と`artifacts/gate/public-key.pem` | operations-lockguard-gate | W11 |
| 保守運用記録 | `artifacts/maintenance/maintenance-status.json` | operations-lockguard-gate | 週次 |
| 時間追跡記録 | `artifacts/time-tracking/{YYYY-Www}.json` | 全プラン | 週次 |

## 最終確認事項

本マスタープランは2026-08-10時点の確定事項（第23章）に従う。共通Core、MonitorGuard先行、公開後28日判定、LockGuard展開の順序を変えない。MonitorGuard MVPはUbuntu 22.04/24.04、cron、systemd timer、Healthchecksに限定する。Windowsをhost、`F:\WSL\MonitorGuard-Ubuntu`をLinux統合環境、GitHub Actionsを回帰環境とする。既定はread-onlyで、外部作成は`--apply`または`apply:true`だけに限定する。顧客は個人開発者・小規模セルフホスト運用者とし、セルフサービスで販売する。Free/Pro境界は第13章に固定し、優先サポートやクラウド機能を追加しない。Lemon Squeezyを第一候補とし、GitHub、公式MCP Registry、Smitheryで集客する。月額15 USD、年額120 USDを価格仮説とする。開発は週5時間以内、安定後は2製品合計週1時間以内とする。LockGuardは市場ゲート成立前に実装せず、最小スコープは第21章の5機能に限定する。

本マスタープランはcoordination artifactであり、TDD taskを含まない。各実行プランは本マスタープランの定義に従い、詳細な実装stepを自身のプラン本文として保持する。本マスタープランの変更が必要な場合は、全プランの影響を評価し、依存関係とスケジュールの整合性を確認した上で改訂する。
