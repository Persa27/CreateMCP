# MonitorGuard MVP 最終独立計画レビュー

- Model: `deepseek-v4-flash`
- Thinking: `disabled`
- Encoding: `UTF-8`
- Endpoint: DeepSeek official API
- `finish_reason`: `stop`
- 対象: 承認済みdesignと現行5 planのみ。旧reviewの記述は証拠に使用していない。

## Findings

### Critical

#### F1. guard-coreが製品層へ逆依存し、未import型でロード不能

- **箇所:** `2026-08-10-monitor-guard-mvp-implementation.md` Task 3、行549-566
- **現行引用:** `from monitor_guard.models import Job, Check`（行555）、`resources: list[NormalizedResource]`（行564）
- **再現理由:** `guard_core.snapshot` が `monitor_guard` をimportしてCore独立要件に反するうえ、`NormalizedResource`をimportしていないため、モジュール読込時に`NameError`となる。Task 3のGREENへ到達できない。
- **修正案:** `monitor_guard.models` importを削除し、`from guard_core.models import NormalizedResource`を追加する。Coreから製品層へのruntime依存がないことをimport testで固定する。

#### F2. CLI/MCP parity helperが未定義

- **箇所:** `2026-08-10-monitor-guard-mvp-implementation.md` Task 7、行1433-1440
- **現行引用:** `return build_fixture_service(fixture_data).status()`、`service = build_fixture_service(fixture_data)`
- **再現理由:** `build_fixture_service`のFiles、Interface、テスト、実装が現行計画内にない。Task 10の`run_cli_command`／`run_mcp_tool` deep-equality testは呼出時に`NameError`となる。
- **修正案:** fixture専用service factoryの正確なpath、signature、実コード、RED/GREEN testをTask 7へ追加するか、CLI/MCP両adapterが同じ注入済みserviceを受け取る公開interfaceへ変更する。

#### F3. discovery adapterのsignatureとservice結線が一致せず、no-crontab testも成立しない

- **箇所:** `2026-08-10-monitor-guard-mvp-implementation.md` Task 5、行931-946、およびTask 7、行1288-1305・1341-1355
- **現行引用:** `sources: dict[str, JobSource],`（行939）、`jobs = self._discover(scope=scope, source_filters=source_filters)`（行1354）、`assert result.status == "complete"`（行1302）
- **再現理由:** Task 5の`discover_jobs`は必須keyword-only引数`sources`を要求するが、Task 7は`default_discover`として注入し、`sources`なしで呼ぶ。結果は`TypeError`を捕捉した`status="error"`／exit 2となり、no-crontab testの期待と矛盾する。またcron/systemdの具象`JobSource`実装も示されていない。
- **修正案:** cron/systemd/no-crontabを扱う具象sourceとfactoryを定義し、serviceへ注入する。no-crontabは空Job＋complete、権限不足はincompleteとなる実コードとfixture testを追加する。

#### F4. Task 9のPro service結線コードがなく、記載testsを通せない

- **箇所:** `2026-08-10-monitor-guard-mvp-implementation.md` Task 9、行1862-1885・1925-1995・2005-2164
- **現行引用:** `def snapshot(self, label: str) -> RunResult`（行1866）、`with patch.object(pro_service, '_get_schedule_runner')`（行1952）、Minimal Production Codeは`HistoryService`、`GraceService`、`ApplyService`の独立classのみ（行2008-2164）
- **再現理由:** Interfaceとtestsは`MonitorGuardService.snapshot/history/suggest_grace/_get_schedule_runner`およびPro gate結線を要求するが、production sectionは3つの独立serviceしか実装せず、`MonitorGuardService`を変更していない。`snapshot`や`_get_schedule_runner`で`AttributeError`となり、記載の`20 passed`を再現できない。
- **修正案:** `MonitorGuardService`の変更コードを明示し、License/History/Grace/Apply adapterをconstructorで注入して全Pro操作を`_require_pro`へ結線する。戻り値も`RunResult`の具体data modelとtestsで一致させる。

### Important

#### F5. analytics backendを除外しながらNFR-009を完了扱いしている

- **箇所:** `2026-08-10-monitor-guard-mvp-implementation.md` Task 10、行2749-2758・2848-2857。根拠designは`2026-08-10-guard-suite-design.md`行239-240・440。
- **現行引用:** `analytics backendはMonitorGuard MVPとは別subsystemであり、この計画では構築しない。`（行2751）、`| NFR-009 | ... | ✅ 90日/13月/24月/36月 |`（行2857）
- **再現理由:** designはUTC日次bucket、翌日00:15集計、48時間再集計／超過拒否、raw 13か月、daily 24か月、Day 28 snapshot 36か月不変をfake clockで要求する。一方、計画の`AnalyticsClient`は送信clientだけで、backend・集計・保持削除を実装しない。traceabilityと受入期待が実装範囲に反する。
- **修正案:** backend用の独立planを5 planの依存関係へ追加して全受入testを具体化するか、承認済みdesignを正式変更し、NFR-009を未達／別gateとして公開条件へ反映する。

#### F6. W3の観測TaskがW4実装予定のCLIへ先行依存する

- **箇所:** `2026-08-10-monitor-guard-release-sales.md` Task 1、行175-211、Task 2、行213-335、Task 4、行375-410
- **現行引用:** Task 1 `**Week**: W4`（行177）、Task 4 `**Week**: W3`（行377）、`取得した観測値をvalidate_sales_gate_input CLIでJSONファイルに書き出す`（行397）
- **再現理由:** validatorを作るTask 1/2より前のW3に、Task 4がそのCLIを実行する。空repoではW3時点にCLIが存在せず、3 runの正本artifactを生成できない。
- **修正案:** Task 1/2をTask 4より前の週へ移すか、Task 4をW4へ移し、依存DAGと週表を同時に更新する。

#### F7. SalesGateDecision contractとbatch実装の型・fieldが不一致

- **箇所:** `2026-08-10-monitor-guard-release-sales.md` Canonical Interfaces、行119-139、Task 2、行316-326
- **現行引用:** `class SalesGateDecision`は`channel`、`runs`、`total_manual_actions`、`decision`を必須とする（行119-127）が、実装は`return {"passed": passed, "effective_deduction_rate": rate, "max_duration_seconds": max(durations), "evaluated_at": ...}`（行326）
- **再現理由:** `validate_sales_gate_batch`は宣言した`SalesGateDecision`を返さず、必須fieldとrun別証跡を欠く。Task 5の「SalesGateDecision schemaで保存」をそのまま実行できない。
- **修正案:** 戻り型を`SalesGateDecision`へ固定し、3件の`SalesGateRunResult`、channel、manual合計、selected/failedを構築する具体コードとschema round-trip testを追加する。

#### F8. 市場判定の必須modelと改善／CLI実装が説明文止まり

- **箇所:** `2026-08-10-monitor-guard-market-validation.md` Task 2、行220-250、Task 3、行322-357、Task 4、行384-407
- **現行引用:** ``WindowMetrics`は`schema.py`へ追加し...`（行246）、`DecisionResult.from_metrics(...)`（行346）、`evaluate_improvement...table testを追加する`（行353）、`initial-decisionは...だけを呼ぶ`（行407）
- **再現理由:** `WindowMetrics`と`DecisionResult`の具体class、`DecisionResult.from_metrics`、改善二分岐、CLIのproduction codeが提示されていない。writing-plansのNo Placeholders基準を満たさず、各Task担当が同じ型・artifactを再現できない。
- **修正案:** 全field／validatorを含むPydantic model、`evaluate_improvement`、3 CLI commandの実コードとactual RED tests、正確なFAIL/PASS commandを記載する。

#### F9. LockGuard gateがimportする必須module／modelを作成しない

- **箇所:** `2026-08-10-monitor-guard-operations-lockguard-gate.md` Task 1、行49-57・105-121
- **現行引用:** Filesは`gate.py`、`reuse.py`、test、artifactのみ（行49-53）だが、実装は`from operations.gate_ops.contract import CORE_CONTRACT, USE_CASE_APIS`と`from operations.gate_ops.models import ReuseScore`（行109-110）
- **再現理由:** `contract.py`と`models.py`がFilesにも実装にもなく、`ReuseScore`の定義もない。さらに`gate.py`の`evaluate_gate` production codeも示されないため、RED後のPASS commandは空repoから再現できない。
- **修正案:** `contract.py`、`models.py`をFilesへ追加して完全な型と定数を記載し、`gate.py`の許可／拒否実装とartifact writerをTDD stepsへ追加する。

#### F10. Core再利用gateのraw signature文字列比較はruntime表現と一致しない

- **箇所:** `2026-08-10-monitor-guard-operations-lockguard-gate.md` Canonical Core Contract、行24-31、Task 1、行116-120
- **現行引用:** expectedは`(resources: list[NormalizedResource], ... captured_at: datetime, ...) -> Snapshot`（行25）、observedは`str(inspect.signature(_callable(path), eval_str=True))`（行117）で正規化なしに比較する（行118）
- **再現理由:** Pythonのruntime signatureはclass annotationをmodule-qualified名、`datetime`を`datetime.datetime`として表す。手書きの非修飾expected文字列とは不一致となり、実APIが正しくてもmismatchになる。
- **修正案:** raw表示文字列ではなく、parameter名・kind・正規化済みannotation・return annotationからなる構造化contractを比較する。少なくともmodule prefixとtyping表現を正規化したtable testを追加する。

## Coverage audit

| 検査領域 | 判定 | 根拠 |
|---|---|---|
| design FR/NFR/safety | **Partial** | read-only、明示apply、redaction、5状態licenseの計画はあるが、NFR-009とPro service結線が未達 |
| 12週スケジュール | **Partial** | UAM上限は満たすが、release Taskの週順が依存関係と逆転 |
| user_active週次制約 | **Pass** | 合否はUAMのみ。AEM 368分やCI／待機時間は算入しない。各週UAMは300分以内 |
| 5 plan間artifact/type/path/interface | **Fail** | SalesGateDecision、market model、operations importに不一致／欠落 |
| empty repo実行可能性／TDD | **Fail** | 未定義symbol、必須引数不一致、production code欠落により記載PASSを再現不能 |
| Free/Pro・5状態・RSA | **Partial** | RSA key fixtureと5状態の単体計画はあるが、製品serviceへのPro gate結線が欠落 |
| adapter結線／WSL no-crontab | **Fail** | `sources`必須signatureとservice callが不一致。具象cron/systemd sourceも不足 |
| KPI dedupe/window/fake clock/immutable Day 28 | **Partial** | 3軸dedupe、半開区間、fake clock、exclusive createは示すが、必須model／改善実装が欠落 |
| ObservedSalesGateInput／人間checkpoint | **Partial** | 単一入力schemaと明示checkpointはあるが、batch出力contractと週順が破綻 |
| Core reuse signature | **Fail** | gate module欠落に加え、raw `inspect.signature`文字列比較が環境依存で不一致 |
| stub／placeholder／Expected矛盾 | **Fail** | market／operations／Task 9で説明文のみのproduction stepと再現不能なPASSが残る |

## Final verdict

**FAIL / CHANGES REQUIRED**

10件（Critical 4、Important 6）の現行・再現可能な問題が残る。週次工数の問題ではなく、実装可能性、interface整合、要件網羅の品質ゲート不合格である。
