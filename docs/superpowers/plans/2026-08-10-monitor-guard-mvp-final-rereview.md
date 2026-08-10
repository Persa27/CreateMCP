# MonitorGuard MVP 最終スコープ再レビュー

- Model: `deepseek-v4-flash`
- Thinking: `disabled`
- Encoding: `UTF-8`
- Endpoint: DeepSeek official API
- `finish_reason`: `stop`
- Scope: 正式F1〜F10の解消確認と、その修正によって生じたCritical／Important破損だけを対象とする。

## F1〜F10 status

### F1 — ADDRESSED

- **現行箇所:** `2026-08-10-monitor-guard-mvp-implementation.md` Task 3、行572-585・597-634
- **引用:** `from guard_core.models import NormalizedResource`（行572、605）、`assert "monitor_guard" not in source`（行584）
- **判定理由:** `NormalizedResource`をCoreからimportし、製品層への逆依存0をtestで固定した。

### F2 — ADDRESSED

- **現行箇所:** `2026-08-10-monitor-guard-mvp-implementation.md` Task 7、行1594-1614
- **引用:** `CLI/MCPはfixture factoryを持たず、同じ注入済みserviceを受け取る`（行1594）、`def run_cli_command(service: MonitorGuardService, ...)`（行1602）、`def run_mcp_tool(service: MonitorGuardService, ...)`（行1612）
- **判定理由:** 未定義`build_fixture_service`を廃止し、同一serviceを受け取る明示interfaceへ変更した。

### F3 — ADDRESSED

- **現行箇所:** `2026-08-10-monitor-guard-mvp-implementation.md` Task 5、行1041-1093、Task 7、行1486・1507-1519
- **引用:** `class CronJobSource`（行1041）、`class SystemdTimerSource`（行1055）、`sources: Mapping[str, JobSource] | None = None`（行1084）、`resolved_sources = dict(sources or build_default_sources())`（行1086）
- **判定理由:** 具象source、既定factory、統一`DiscoveryResult`を追加し、service側も`jobs`と`incomplete_reasons`を同じcontractで処理する。no-crontab／権限不足testも行934-944に追加された。

### F4 — ADDRESSED

- **現行箇所:** `2026-08-10-monitor-guard-mvp-implementation.md` Task 9、行2389-2501
- **引用:** `Task 9ではTask 7のMonitorGuardServiceに次の実コードを追加`（行2389）、`def _require_pro`（行2402）、`def snapshot`（行2411）、`def suggest_grace`（行2450）、`def create_missing_check`（行2476）
- **判定理由:** License／History／Grace／Applyをconstructor DIし、Pro use caseと具体data modelを`MonitorGuardService`へ結線する実コードが追加された。

### F5 — ADDRESSED

- **現行箇所:** `2026-08-10-monitor-guard-mvp-implementation.md` Task 10、行2543-2563・3082-3237・3348
- **引用:** `analytics-backend`の`models.py`、`store.py`、`aggregate.py`、`retention.py`、`test_analytics_backend.py`（行2543-2547）、`NFR-009 ... 公開gate`（行3348）
- **判定理由:** UTC 00:15、48時間、raw 13か月、daily 24か月、exclusive Day 28 artifactを独立backendとfake-clock testで具体化した。

### F6 — ADDRESSED

- **現行箇所:** `2026-08-10-monitor-guard-release-sales.md` Task 1、行177、Task 2、行215、Task 4、行444-445
- **引用:** `W2前半`（行177）、`W2後半（Task 4より先に完了）`（行215）、`Depends on: Task 1、Task 2、Task 3が全てPASS・commit済み`（行445）
- **判定理由:** validator実装をW2へ移し、W3観測Taskの明示依存より前に完了するDAGへ修正した。

### F7 — ADDRESSED

- **現行箇所:** `2026-08-10-monitor-guard-release-sales.md` Task 2、行347-393
- **引用:** `def validate_sales_gate_batch(...) -> SalesGateDecision`（行358）、`return SalesGateDecision(... runs=run_results, ... total_manual_actions=total_manual, ... decision=...)`（行379-382）
- **判定理由:** canonical schemaの全必須fieldと3件のrun結果を返し、JSON round-trip testを追加した。

### F8 — ADDRESSED

- **現行箇所:** `2026-08-10-monitor-guard-market-validation.md` Task 2〜4、行161-213・405-457・512-560
- **引用:** `class WindowMetrics`（行161）、`class DecisionResult`（行186）、`def evaluate_improvement`（行405）、`@app.command("initial-decision")`（行539）、`@app.command("improvement-decision")`（行546）
- **判定理由:** 必須model、初回／改善pipeline、CLI command、testsを具体コードへ置換した。

### F9 — ADDRESSED

- **現行箇所:** `2026-08-10-monitor-guard-operations-lockguard-gate.md` Task 1、行57-117・161-235
- **引用:** Filesに`models.py`、`contract.py`、`gate.py`、`reuse.py`、`artifact.py`を列挙（行57-63）、`class ReuseScore`（行89）、`def evaluate_gate`（行206）、`def run_gate`（行215）
- **判定理由:** 以前欠落していたmodule、model、gate、artifact writerの実コードを追加した。

### F10 — ADDRESSED

- **現行箇所:** `2026-08-10-monitor-guard-operations-lockguard-gate.md` 行21・51・173-195・247-251
- **引用:** `runtime signatureの表示文字列は比較に使わない`（行21）、`def normalize_signature(value) -> CallableSpec`（行184）、`test_signature_normalization_drops_module_prefixes`（行247）
- **判定理由:** raw文字列比較を廃止し、parameter名・kind・正規化annotation・returnの構造化比較に変更した。

## New breakage from fixes

### Important — Task 9のtest fixtureが改訂後のDiscoveryResult contractに違反

- **現行箇所:** `2026-08-10-monitor-guard-mvp-implementation.md` Task 9 test、行2153-2160、production、行2417-2420
- **引用:** `mock_discover.return_value = []`（行2156）、`snapshot = capture_monitor_snapshot(jobs=discovered.jobs, ... completeness="incomplete" if discovered.incomplete_reasons else "complete")`（行2419-2420）
- **再現理由:** testは`_discover`へlistを返すが、F3/F4修正後のproductionは`DiscoveryResult.jobs`と`DiscoveryResult.incomplete_reasons`を要求する。`test_snapshot_saves_history`は`AttributeError: 'list' object has no attribute 'jobs'`となり、行2506-2507の`20 passed`を再現できない。
- **修正案:** 行2156を`mock_discover.return_value = DiscoveryResult([], [])`へ変更し、test moduleで`DiscoveryResult`をimportする。

## Summary

| ID | Status |
|---|---|
| F1 | ADDRESSED |
| F2 | ADDRESSED |
| F3 | ADDRESSED |
| F4 | ADDRESSED |
| F5 | ADDRESSED |
| F6 | ADDRESSED |
| F7 | ADDRESSED |
| F8 | ADDRESSED |
| F9 | ADDRESSED |
| F10 | ADDRESSED |
| New Important | NOT_ADDRESSED |

F1〜F10は10/10解消済み。週次判定は引き続き`user_active`だけを使い、AI実行・CI・待機時間は算入しない。

## Final verdict

**FAIL / CHANGES REQUIRED**

正式F1〜F10はすべて解消したが、修正による新規Important 1件が残るため、最終承認には至らない。
