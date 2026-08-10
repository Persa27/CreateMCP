# Guard Suite 製品要件定義・設計書

| 項目 | 内容 |
|---|---|
| 文書ID | GS-PRD-001 |
| 版 | 1.0 |
| 確定日 | 2026-08-10 |
| 対象 | `guard-core`、MonitorGuard、LockGuard |
| 戦略 | 共通Core → MonitorGuard先行公開 → 公開後28日で市場判定 → LockGuard展開 |
| リポジトリ | `F:\work\CreateMCP` |
| Linux試験環境 | `F:\WSL\MonitorGuard-Ubuntu` |

## 1. 目的と成功定義

MonitorGuardは、Linux上のcronジョブとsystemd timerをHealthchecksのチェックと照合し、監視漏れ、孤立チェック、設定ドリフトをローカルで検出するMCP/CLI製品である。対象顧客は個人開発者と小規模セルフホスト運用者とし、購入、導入、ライセンス解除、障害切り分けをREADMEだけで完結させる。

製品開発の順序は次で固定する。

1. OS・製品・外部APIに依存しない`guard-core`を実装する。
2. MonitorGuard MVPを開発開始から遅くとも第4週末までに公開する。
3. 公開日の翌日をDay 1として28日間、市場KPIを観測する。
4. 第17章の排他的判定に従い、MonitorGuardの継続、14日改善実験、LockGuardへのピボット、両製品撤退のいずれか一つを選ぶ。

事業上の最終成功基準は、月次または年次契約の月額換算について、税・決済手数料控除後の月間売上が判定日の為替換算で10,000円以上となることである。開発3〜4週間と公開後28日間の観測期間は別期間として扱う。

## 2. ペルソナとJTBD

### 2.1 主ペルソナ

- Ubuntu 22.04または24.04を1〜10台運用する個人開発者・小規模運用者
- cron/systemd timerを合計10〜1,000件管理し、Healthchecksを利用している、または導入できる
- CLI、環境変数、TOMLを扱える
- 営業面談、導入支援、個別サポートを利用せず購入判断と導入を完了したい

### 2.2 JTBD

1. ローカルの定期ジョブを漏れなく一覧化したい。
2. Healthchecksに対応するチェックがないジョブを特定したい。
3. 実ジョブが存在しないHealthchecksチェックを特定したい。
4. 前回状態からの追加、変更、削除をCIとMCPから同じ結果で把握したい。
5. 作成予定を確認し、明示した場合だけ不足チェックを重複なく作成したい。

## 3. スコープ

### 3.1 MVP対象

- Ubuntu 22.04、Ubuntu 24.04
- ユーザーcrontab、`/etc/crontab`、`/etc/cron.d/*`
- user/systemのsystemd timer
- Healthchecks APIによるチェック取得と不足チェック作成
- CLI、stdio MCP server、JSON、Markdown、SARIF 2.1.0
- PyPI配布と`uvx monitor-guard`または`pipx install monitor-guard`による実行

### 3.2 MVP対象外

- Cronitor、GitHub Actionsジョブ監視、macOS launchd、Windowsタスクスケジューラ
- 常駐エージェント、Web UI、クラウド同期、チーム管理、RBAC
- AIによる曖昧な自動修復
- ジョブ、Healthchecksチェック、既存設定の削除・更新
- cron/systemd定義へのping URL自動挿入
- 単一実行バイナリ、個別導入支援、優先サポート

単一実行バイナリは、Python/PyPI/`uvx`/`pipx`の配布経路を使う方が週5時間の開発上限内で更新・脆弱性対応を自動化できるためMVPから除外する。公開後28日内の明示opt-inクリーンインストール試行が20件以上あり、その失敗率が10%を超えた場合、または単一実行バイナリを求めるunique issueが5件以上になった場合にだけ再評価する。

## 4. 製品構成と責務境界

```text
guard-suite
├─ guard-core
│  ├─ normalized model / snapshot / diff
│  ├─ policy / severity / history / report
│  └─ OS・製品・外部APIへ依存しない純粋な判定
├─ monitor-guard
│  ├─ cron / systemd discovery
│  ├─ Healthchecks adapter / monitoring analysis
│  ├─ application service
│  └─ CLI / MCP server
└─ lock-guard（市場ゲート後）
   ├─ MCP tool snapshot / schema diff
   ├─ permission・capability diff / lock file
   └─ CLI / MCP server / CI gate
```

- `guard-core`は正規化済みデータだけを受け取り、スナップショット、差分、ポリシー、重大度、履歴イベント、レポートモデルを返す。
- `monitor-guard`はOSとHealthchecks固有の入出力を担う。Healthchecks APIキーをCoreへ渡さない。
- application serviceを唯一のユースケース入口とし、CLIとMCPは同じメソッドを呼ぶ薄いアダプターにする。
- ライセンス層はPro機能の権利判定だけを行い、ジョブ、コマンド、チェック内容を販売基盤へ送信しない。
- LockGuardは第21章の着手条件成立前に実装しない。

## 5. 機能要件

| ID | 要件 | Edition | 優先度 | 受入条件 |
|---|---|---|---|---|
| FR-001 | `discover_jobs` | Free | P0 | fixtureと実環境から対象cron/systemd timerを列挙し、`Job[]`を返す。コマンドを実行しない |
| FR-002 | `list_checks` | Free | P0 | Healthchecksの全チェックをページ末尾まで取得し、`Check[]`を返す |
| FR-003 | `find_unmonitored` | Free | P0 | JobとCheckを安定キーで照合し、未対応Jobを`Finding(type=unmonitored)`で返す |
| FR-004 | `status` | Free | P0 | discovered、monitored、unmonitored、unknown、incompleteの件数と最大重大度を返す |
| FR-005 | CLI/MCP/JSON | Free | P0 | 同一fixture・設定・snapshotで`finding_key`、`occurrence_id`、type、severity、resource IDが100%一致する |
| FR-006 | 秘密情報マスク | Free | P0 | APIキー、URL資格情報、既知のsecret引数、環境変数値がlog、DB、JSON、Markdown、SARIFに0件となる |
| FR-007 | dry-run修正案 | Free | P0 | `create_missing_check`をapplyなしで実行した際、予定内容を返し、HTTP write requestを0回にする |
| FR-008 | `snapshot` | Pro | P0 | 正規化Job/Checkとschema version、SHA-256をSQLiteへ保存する |
| FR-009 | `diff` | Pro | P0 | 2 snapshot間の追加、変更、削除を安定ID単位で返す |
| FR-010 | `find_orphaned` | Pro | P1 | ローカルJobに対応しないCheckを`Finding(type=orphaned)`で返す |
| FR-011 | `suggest_grace` | Pro | P1 | interval秒×`grace_multiplier`を秒単位で算出し、根拠とともに返す。calendar timerは次の2回の差をintervalに使う |
| FR-012 | `create_missing_check` | Pro | P0 | CLI `--apply`またはMCP `apply:true`時だけ作成する。同一idempotency keyで2回実行した際、2回目の作成数は0 |
| FR-013 | 差分履歴 | Pro | P0 | 成功したsnapshotとapply結果を90日保持し、91日目以降を次回起動時に削除する |
| FR-014 | CI policy gate | Pro | P1 | findingと検査状態に応じて規定の終了コードを返す |
| FR-015 | SARIF/Markdown | Pro | P1 | SARIF 2.1.0 schema検証に合格し、Markdownに全finding IDとseverityを含める |
| FR-016 | セルフサービス | Free/Pro | P0 | 新規Ubuntu環境でREADMEのみを用い、15分以内に導入、初回scan、購入、activate、deactivate、既知障害の切り分けを再現できる |
| FR-017 | ライセンス境界 | Free/Pro | P0 | ライセンスなし、有効、期限切れ、検証不能1〜7日、検証不能8日目の5状態を自動テストする |
| FR-018 | 明示opt-in分析 | Free/Pro | P1 | 既定で外部analytics requestが0回、opt-in後のみ第16章の匿名イベントを送る |

## 6. 非機能要件

| ID | 項目 | 測定基準 |
|---|---|---|
| NFR-001 | 性能 | 1,000 Jobと1,000 Checkのdiscover済みfixtureを60秒以内に分析する |
| NFR-002 | 一貫性 | CLIとMCPの判定一致率100% |
| NFR-003 | coverage | `guard-core` 90%以上、`monitor-guard` 80%以上 |
| NFR-004 | 静的品質 | `ruff check`エラー0、`mypy`エラー0 |
| NFR-005 | 互換性 | Ubuntu 22.04/24.04のCIマトリクスとWSL2統合試験が全て成功 |
| NFR-006 | privacy | analyticsは明示opt-in・既定OFF。コマンド、パス、ユーザー名、IPをイベントとして保存しない |
| NFR-007 | API耐障害性 | HTTP timeout 10秒、指数バックオフで初回後最大2回再試行。失敗時もローカル検出結果を返す |
| NFR-008 | ライセンス | 署名済み権利情報をキャッシュし、最終成功検証から7日間だけProを許可する |
| NFR-009 | データ保持 | 製品履歴90日、analytics raw 13か月、日次集計24か月、Day 28判定snapshot 36か月。期限超過データを規定処理で削除する |
| NFR-010 | 開発時間 | 平日各30分以内、休日各2時間以内、週合計5時間以内 |
| NFR-011 | 安定後保守 | 2製品合計週60分以内 |
| NFR-012 | 配布 | Python 3.12以上で`uvx`と`pipx`のクリーン導入試験が成功 |

技術スタックはPython 3.12+、uv、Typer、公式Python MCP SDK、Pydantic、HTTPX、SQLite、TOML、pytest、pytest-asyncio、pytest-httpx、Ruff、mypy、PyPI、GitHub Actionsで固定する。

## 7. CLIとMCPツール契約

CLIの基本形は`monitor-guard <command> --format json`、MCP transportはstdioとする。共通レスポンスは`schema_version`、`run_id`、`status`、`incomplete_reasons`、`data`、`findings`を持つ。

| CLI / MCP tool | 入力 | 出力 | 書込み安全性 |
|---|---|---|---|
| `discover-jobs` / `discover_jobs` | scope、source filters | `Job[]` | なし |
| `list-checks` / `list_checks` | project filters | `Check[]` | なし |
| `find-unmonitored` / `find_unmonitored` | policy | `Finding[]` | なし |
| `status` / `status` | scope | summary | なし |
| `snapshot` / `snapshot` | label | `Snapshot` | ローカルSQLiteのみ |
| `diff` / `diff` | from_id、to_id | `Diff` | なし |
| `find-orphaned` / `find_orphaned` | policy | `Finding[]` | なし |
| `suggest-grace` / `suggest_grace` | job_id、multiplier | proposal | なし |
| `create-missing-check` / `create_missing_check` | job_ids、`apply=false` | plan/result | `--apply`または`apply:true`だけPOST |
| `history` / `history` | since、limit | `HistoryEvent[]` | なし |
| `ci-gate` / `ci_gate` | policy、report format | findings/report | report fileのみ |

終了コードは`0=問題なし`、`1=ポリシー違反`、`2=実行・入力・設定エラー`、`3=検査不完全`とする。複数条件では2、3、1、0の優先順位で一つを返す。MCPは同じ数値を`exit_code`として返す。

## 8. データモデル

全日時はUTCのRFC 3339、IDは小文字16進SHA-256またはUUID v4、schema versionはSemVer文字列とする。

| Entity | 必須フィールドと型 | 制約・秘密処理 |
|---|---|---|
| `Job` | `id:str, kind:cron\|systemd, scope:user\|system, owner:str, source:str, schedule:str, command_redacted:str, enabled:bool, parse_status:ok\|unknown` | `id=sha256(kind|scope|owner|source|logical_key)`。cronの`logical_key`は正規化コマンドfingerprintで、行番号を含めない。生コマンドと環境変数値は保存しない |
| `Check` | `id:str, name:str, schedule:str, grace_seconds:int, status:new\|paused\|up\|down\|grace, last_ping_at:datetime? , tags:list[str]` | ping URLとAPIキーを保存しない。Coreはprovider中立の非負整数として保持し、上限を固定しない。Healthchecks adapterは60〜31,536,000秒を検証する |
| `Snapshot` | `id:UUID, captured_at:datetime, schema_version:str, jobs:list[Job], checks:list[Check], content_hash:str, completeness:complete\|incomplete` | `content_hash`はcanonical JSONのSHA-256 |
| `Finding` | `finding_key:str, occurrence_id:str, type:unmonitored\|orphaned\|schedule_drift\|grace\|unknown_schedule\|ambiguous_match, severity:low\|medium\|high, resource_id:str, stable_evidence:dict, remediation:str` | `finding_key=sha256(type|resource_id|canonical(stable_evidence))`、`occurrence_id=sha256(finding_key|snapshot_id)`。stable evidenceはredaction後の判定入力だけを持ち、時刻、列挙順、表示messageを含めない |
| `Diff` | `from_snapshot_id:UUID, to_snapshot_id:UUID, added:list[str], changed:list[str], removed:list[str]` | 配列要素はresource ID。詳細はredaction済みbefore/after |
| `HistoryEvent` | `id:UUID, occurred_at:datetime, event_type:snapshot_saved\|check_created\|policy_evaluated, run_id:UUID, result:success` | 失敗した外部書込みを成功イベントとして記録しない。秘密を含むpayloadを持たない |
| `LicenseEntitlement` | `tier:free\|pro, license_id_hash:str?, expires_at:datetime?, validated_at:datetime?, offline_grace_until:datetime?, signature:str?` | 生ライセンスキーをDBへ保存しない。署名不正はFree扱い |
| `RunResult` | `run_id:UUID, status:complete\|policy_violation\|incomplete\|error, incomplete_reasons:list[str], findings:list[Finding], exit_code:int` | CLI/MCP共通schema |

JobとCheckの自動照合は、明示タグ`monitorguard:<job_id>`を最優先し、次に正規化name・scheduleの完全一致を使う。候補が0件または2件以上なら自動対応付けせず`unknown` findingを返す。

Healthchecks Management API v3の公式仕様では、`grace`は60〜31,536,000秒である（[公式Management API v3](https://healthchecks.io/docs/api/)、確認日2026-08-10）。Healthchecks adapterは59と31,536,001をHTTP送信前に拒否し、60と31,536,000を許可する。sandbox contract testでは境界2値についてHTTP 201または200のresponse `grace`がrequest値と一致することを検証する。contract test失敗時はapplyを停止し、read-only機能だけを継続する。

## 9. 状態とデータフロー

```text
cron/systemd discovery
  → redaction・normalize
  → HealthchecksからCheck取得
  → deterministic match
  → snapshot・diff・policy・severity
  → 共通RunResult
  → CLI / MCP / JSON / Markdown / SARIF
  → 明示apply時だけ不足CheckをHealthchecksへ作成
```

1. discoveryは`enabled scopes`だけを収集し、各scopeを`required_scopes`またはoptionalに分類する。disabled scopeは判定対象にしない。
2. normalizeは保存前に秘密をマスクする。未対応構文は破棄せず`parse_status=unknown`として残す。
3. Healthchecks adapterはCheckを取得する。API障害時はローカルJobを保持し、外部比較を`unavailable`、runを`incomplete`にする。
4. matchは第8章の決定的規則だけを使用する。推測で一対一対応を作らない。
5. Proではsnapshot、diff、policy結果を保存する。Freeでは永続履歴を作らない。
6. CLI/MCPは同一RunResultを形式変換するだけとする。
7. applyなしでは変更予定を返す。applyありでは作成対象ごとに`sha256(project_id|job_id|schedule|grace)`をidempotency keyとし、既存タグを再取得してからPOSTする。対話プロンプトは出さず、applyフラグ自体を明示同意とする。

Run状態は次の決定表で固定し、上から優先度`2 > 3 > 1 > 0`を適用する。

| 条件 | 状態 | 終了コード |
|---|---|---:|
| enabled scopeが0件、入力/設定不正、required scopeの全resource取得失敗 | `error` | 2 |
| enabled scope内の一部resource取得失敗、またはoptional scopeの全resource取得失敗 | `incomplete` | 3 |
| 全enabled scope取得成功、閾値以上のfindingあり | `policy_violation` | 1 |
| 全enabled scope取得成功、ポリシー違反なし | `complete` | 0 |

同一runで複数条件が成立した場合は最も高い優先コードだけを返す。required scopeでも一部resourceを取得できた場合はcode 3とし、全resourceを取得できない場合だけcode 2とする。Healthchecks比較失敗はローカルdiscoveryの成否と独立にcode 3とする。CLIとMCPはこの決定関数を共有する。

## 10. 設定、保存、プライバシー

設定先は`~/.config/monitor-guard/config.toml`、SQLiteは`~/.local/share/monitor-guard/guard.db`とする。

```toml
[healthchecks]
api_url = "https://healthchecks.io"
api_key_env = "HEALTHCHECKS_API_KEY"

[discovery]
user_crontab = true
system_crontab = true
systemd_user = true
systemd_system = true
required_scopes = ["user_crontab", "systemd_user"]

[policy]
unmonitored_severity = "high"
orphaned_severity = "medium"
grace_multiplier = 1.5

[privacy]
redact_commands = true
history_retention_days = 90

[analytics]
opt_in = false
endpoint = "https://telemetry.monitorguard.dev/v1/events"
```

- 優先順位はCLI引数、環境変数、TOML、組込み既定値の順とする。
- APIキーは`api_key_env`が指す環境変数だけから読み、生値を設定、DB、log、reportへ保存しない。
- 設定とDBはWSL distributionのext4内だけに置く。FドライブにはWSL VHDXを置くが、製品からはLinux filesystemとしてアクセスする。`/mnt/c`、`/mnt/f`を含むDrvFs配下は設定・DBの保証対象外とし、READMEに明記する。
- 設定ファイルは通常fileかつsymlinkでないこと、`os.stat().st_uid == os.geteuid()`、`stat.S_IMODE(st_mode) & 0o077 == 0`を起動時に検証する。推奨modeは`0600`とし、違反時は外部通信前にcode 2で停止する。DB directoryにも同じowner条件とgroup/other権限0を要求する。
- SQLiteのPro履歴は90日を超えた行を起動時に`DELETE`する。Freeは履歴テーブルへsnapshotを保存しない。
- analyticsは既定OFFで、opt-in時だけ匿名install IDと集計値を送る。コマンド、パス、ユーザー名、Healthchecks ID、ライセンスID、IPをevent payloadへ含めない。サーバー側access logでは送信元IPを即時匿名化し、原値を保存しない。
- event timeと集計timezoneはUTCとする。日次bucketは`[00:00:00, 翌日00:00:00)`、初回集計は翌日00:15 UTC、bucket終了後48時間までは遅延event到着ごとに1時間単位で再集計し、終了+48時間でfinalにする。48時間を超えたeventは保存せず、識別子なしの`late_rejected_count`だけを加算する。
- analytics raw eventは13か月、final日次集計は24か月、Day 28判定snapshotは36か月保持する。Day 28 snapshotはimmutableとし、raw/dailyの期限削除で変更しない。
- ローカルジョブ情報の外部送信先はHealthchecks API、署名済み権利検証、明示opt-in analyticsの3種類に限定する。

## 11. エラー処理

| 条件 | 動作 | 状態 / code |
|---|---|---|
| required scopeの全resource取得失敗 | 対象と理由を返し、他scopeを継続 | error / 2 |
| optional scopeの全resource取得失敗 | 取得済み結果を返し、対象を列挙 | incomplete / 3 |
| enabled scopeの一部resource取得失敗 | required/optionalにかかわらず取得済み結果を返す | incomplete / 3 |
| disabled scope | discoveryも状態評価も行わない | 他条件で決定 |
| Healthchecks timeout、5xx、429 | 10秒timeout、1秒・2秒の指数backoffで最大2回再試行。ローカル結果を返す | incomplete / 3 |
| Healthchecks 401/403 | 再試行せずAPIキー環境変数名を示す。キー値は表示しない | incomplete / 3 |
| TOML構文、型、範囲不正 | ファイル、キー、期待型を示して外部通信前に停止 | error / 2 |
| 未知の設定キー | キー名を示して停止 | error / 2 |
| cron構文未対応 | `unknown_schedule` findingとして保持 | finding重大度に従い1、検査欠落時3 |
| systemd間接参照を解決不能 | 元unit名と理由を保持 | incomplete / 3 |
| SQLite書込み失敗 | 成功扱いのHistoryEventを作らず、RunResultを返す | error / 2 |
| apply POST失敗 | 作成済み件数と失敗対象を分離し、失敗をhistoryのsuccessへ記録しない | error / 2 |
| license検証不能1〜7日 | cache署名と期限を確認しProを継続 | 通常判定 |
| license検証不能8日目、期限切れ、署名不正 | Pro操作を拒否しFree機能は継続 | error / 2（Pro要求時） |

## 12. セキュリティと安全性

| 脅威 | 制御 | 検証 |
|---|---|---|
| コマンド経由の任意コード実行 | discovery結果を文字列として解析し、shell/subprocessへ渡さない | 悪意ある`$()`、backtick、redirect fixtureで実行0回 |
| secret漏洩 | 保存・log・report前の一元redactor、生APIキー非保存 | canary secretを全出力とDBで検索し0件 |
| 意図しない外部変更 | 既定dry-run、明示apply、作成専用adapter | applyなしHTTP write 0回、DELETE/PATCH/PUT 0回 |
| 重複作成 | idempotency keyと作成直前再照合 | 2回目作成0件 |
| 権限昇格 | root必須処理を作らず、読めないsystem範囲をincomplete化 | 非root統合試験 |
| MITM | HTTPS必須、証明書検証無効化オプションを提供しない | HTTP URL設定を起動時拒否 |
| supply chain | uv lock、hash固定、GitHub Actionsで依存監査 | release gateでhigh/critical既知脆弱性0件 |
| license改ざん | 署名検証、license IDはhashだけ保存 | 改ざんcacheでPro拒否 |

## 13. Free / Pro境界

| 機能 | Free | Pro |
|---|---:|---:|
| `discover_jobs`、`list_checks`、`find_unmonitored`、`status` | ✓ | ✓ |
| CLI、MCP、JSON出力、redaction、dry-run修正案 | ✓ | ✓ |
| `snapshot`、`diff`、90日履歴 | － | ✓ |
| `find_orphaned`、`suggest_grace` | － | ✓ |
| `create_missing_check --apply` / `apply:true` | － | ✓ |
| CI gate、SARIF、Markdown report | － | ✓ |

Freeにホスト数、scan回数、MCP利用回数の制限を設けない。Pro失効時もFree機能と既存ローカル履歴の読取りは維持し、新規Pro操作だけを拒否する。個別サポート、優先応答、クラウド機能を有料価値に含めない。

## 14. 販売チャネル比較と選定ゲート

採点は100点満点とし、各軸を5段階評価して`重み×評価/5`を合算する。

| 軸 | 重み | Lemon Squeezy | MCPize | 完全OSS＋支援 |
|---|---:|---:|---:|---:|
| 税・決済・license自動化 | 30 | 5 | 3 | 1 |
| セルフサービス導線 | 25 | 5 | 4 | 2 |
| 手取り率 | 20 | 4 | 3 | 5 |
| platform lock-inの低さ | 15 | 4 | 2 | 5 |
| MCP内の発見性 | 10 | 2 | 5 | 2 |
| 加重点 | 100 | **84** | **65** | **52** |

第一候補はLemon Squeezyとし、GitHub、公式MCP Registry、Smitheryを集客導線にする。MCPizeは追加チャネル候補とする。

公開前に次のゲートを全て満たす。

1. `G`を顧客支払総額、`D`を販売税/VAT、platform fee、payment processing fee、currency conversion fee、返金、chargebackの合計とし、`実効控除率 = ΣD / ΣG`で算出する。所得税、hosting費、開発費はDに含めない。
2. 各候補channelで同一の15 USD月額sandbox購入を3回行う。3回合計の実効控除率が15%以下であることを必須とする。
3. `checkout_started_at`はproduction相当checkout pageの表示完了UTC時刻、`license_visible_at`は購入者画面またはemail APIでlicense文字列を取得したUTC時刻とし、3回全てで`license_visible_at - checkout_started_at <= 300秒`を満たす。
4. `operator_manual_actions`はcheckout表示後に販売者が行った操作数とし、購入者による決済情報入力を数えない。3回全てで0とする。
5. 各runのchannel、run ID、2時刻、duration、G、Dの内訳、実効控除率、operator manual actions、entitlement状態を、決済token、個人情報、license文字列を除いた`artifacts/sales-gate/<channel>/<run-id>.json`へ保存する。
6. sandbox購入、license発行、activate、offline cache、deactivate、返金/取消後の権利失効をE2Eで成功させる。
7. Lemon Squeezyが1〜6を全て満たさない場合だけMCPizeを同じ手順で測定し、全件合格時にMCPizeを主販売先にする。
8. 両方が不合格ならFree版だけを公開し、有料公開を最大7日延期する。7日以内にいずれも合格しなければ販売機能を除いて公開し、第17章の`paid=0`判定を適用する。

## 15. 価格と収益仮説

初期価格はPro月額15 USD、年額120 USD、Free 0 USDとする。cron/background job監視に約20 USD/月を支払う既存市場を支払意思の基準とし、その75%の月額で参入摩擦を下げる。年額は初期月額の8か月分である。

gross MRRは次で算出する。

```text
gross MRR USD = 15 × active monthly contracts + (120 / 12) × active annual contracts
```

net MRR JPYは、各契約の月額換算grossから第14章のDを控除し、判定日に採用する銀行公表USDJPY終値で換算する。判定日までに処理済みの返金・chargebackは控除し、未処理requestは控除しない。

月1万円に必要な月次顧客数は次で求める。

```text
ceiling(10,000 / (USD価格 × 判定日のUSDJPY × (1 - 実効控除率)))
```

USDJPY=150、実効控除率10%では、`ceiling(10000 / (15×150×0.9))=5`人である。最終目標はnet MRR 10,000円以上である。

14日改善で価格を検証する場合は、月額12 USD・年額99 USDの組合せだけを使い、価格以外のlisting、onboarding、機能、Free/Pro境界を同時変更しない。価格以外の改善を選んだ場合は初期価格を維持する。改善実験は一度に一変数、全体で1回に限定する。実験価格のgross MRRは`12 × monthly + 99/12 × annual`で計算する。

## 16. 市場KPIと計測

| KPI / event | 定義 | 計測方法 |
|---|---|---|
| installs | 初回ローカル起動後、明示opt-inで`install`を送った匿名install IDのunique数 | PyPI downloadを分子に使わない |
| WAU | 直近7日windowに1回以上成功scanし、`scan_success`を送ったunique install ID数 | 日次unique集計 |
| paid | 有効なPro entitlementのunique license ID hash数 | 販売基盤台帳と重複排除 |
| 継続利用 | 28日内の異なる3週以上で成功scanしたinstall ID数と、installsに対する割合 | 人数3以上かつ割合20%以上で達成 |
| `apply_executed` | 不足Check作成の成功件数 | install ID、version、件数だけ送信 |

公開後28日の初期継続基準は`installs>=30 AND WAU>=5 AND paid>=1 AND 継続人数>=3 AND 継続率>=20%`である。analytics opt-inが少なくても判定不能とはせず、観測KPIは実測値のままとし、継続条件未達として扱う。license activation、匿名issue件数、PyPI downloadは補助値として記録し、主要条件の代替にしない。

analytics payloadは`event_name`、ランダムUUID v4のinstall ID、製品version、OS major、成功/失敗分類、集計件数、client timestampだけとする。opt-out後はローカルqueueを削除し、外部requestを0回にする。保持・UTC bucket・遅延再集計・final条件は第10章に従い、同じraw eventから再実行した日次集計hashが一致することを受入条件にする。

## 17. 継続・改善・ピボット・撤退判定

`T0`はPyPI packageとproduction checkout/license発行の両方が利用可能になった遅い方のUTC timestampとする。`Day n = [T0 + (n-1)×24h, T0 + n×24h)`（n=1..28）とし、初回判定はDay 28終了直後の`T0+28×24h`に行う。計画日でなくT0を全日程の基準にする。

```text
demand_ok = installs >= 30
         AND WAU >= 5
         AND retention_count >= 3
         AND retention_rate >= 0.20

if paid >= 1:
    if demand_ok:
        result = MONITOR_CONTINUE_AND_LOCK_START
    else:
        result = ONE_IMPROVEMENT
else:  # paid == 0
    if demand_ok:
        result = ONE_IMPROVEMENT
    else:
        result = LOCK_PIVOT
```

これにより、`paid=0 AND demand_ok`の場合だけ改善へ進み、それ以外のpaid=0は全て即時ピボットとなる。paid>=1はdemand_okで成功、未達で改善となり、4分岐は相互排他的である。

改善開始時刻`I0`は初回判定直後の`T0+28×24h`とする。改善期間は`[I0, I0+14×24h)`で、再判定は終了直後に行う。改善再判定は`paid>=1ならMONITOR_CONTINUE_AND_LOCK_START、paid=0ならLOCK_PIVOT`の二分岐とし、2回目の改善を行わない。改善はonboarding、listing説明、Free/Pro境界表示、または第15章の価格のうち一つだけを変更し、機能、architecture、対応OS/APIを変更しない。

`MONITOR_CONTINUE_AND_LOCK_START`と`LOCK_PIVOT`はいずれも判定後24時間以内に第21章のCore再利用gateを開始する。前者はMonitorGuardの小改善を維持し、後者はMonitorGuard新機能を停止する。

LockGuard公開後28日で`paid=0 AND WAU<5`なら両製品から撤退する。撤退は、新規開発と有料販売を停止し、Free版へcritical security修正だけを30日提供した後、リポジトリをarchiveすることを意味する。

## 18. 12週間スケジュール

各週の最大時間は平日5日×30分と休日2日×75分の合計5時間とする。休日1日当たりの上限2時間も同時に守る。未消化時間の翌週繰越と、超過分の前借りを認めない。

| 週 | 最大時間 | 成果物 | 週末ゲート |
|---|---:|---|---|
| W1 | 5h | 要件定義確定、リポジトリ骨格、uv/Python、WSL2 Ubuntu、GitHub Actions 22.04/24.04 matrix | hello test、Ruff、mypyがCIで成功。WSL systemd/cronを読める |
| W2 | 5h | guard-coreのmodel、snapshot、diff、policy、severity、redactor | Core unit test coverage>=90%、OS/API import 0件 |
| W3 | 5h | cron/systemd discovery、Healthchecks GET adapter、match、Free CLI/MCP | fixtureとWSL実環境でdiscover/list/unmonitored/statusが成功 |
| W4 | 5h | Pro機能、license、apply冪等、README、PyPI、販売・Registry導線、匿名telemetry collector | 第20章を全件合格し、W4末までにMonitorGuard公開してT0を記録 |
| W5 | 定常2h＋予備3h | Market Day 1〜7 KPI baseline、導入失敗の匿名集計 | 大規模変更0、計測event欠損率0% |
| W6 | 定常2h＋予備3h | Market Day 8〜14 KPI snapshot、README/onboarding変更は最大1件 | 変更前後のversionと時刻を記録 |
| W7 | 定常2h＋予備3h | Market Day 15〜21 KPI snapshot、Free/Pro説明変更は最大1件 | 新機能commit 0件 |
| W8 | 定常2h＋予備3h | Market Day 22〜28 KPI確定、売上台帳、補助指標 | T0+28×24hでKPIを重複排除して固定 |
| W9 | 3h | 初回判定。成功/pivot時はCore再利用gate、改善時はI0を記録して実験開始 | 排他的判定1件、根拠値、UTC時刻を記録 |
| W10 | 5h | 成功/pivot時: LockGuard snapshot/diff。改善時: Improvement Day 1〜7 | Core再利用率>=71.4%、または変更変数1件 |
| W11 | 5h | 成功/pivot時: schema・permission/capability diff。改善時: Day 8〜14とI0+14×24h再判定 | fixture差分100%、または改善の二分岐判定を確定 |
| W12 | 5h | LockGuard lock file/CI gate/alpha、またはMonitorGuard改善版とLockGuard設計 | 同時フル開発0。週次保守見積合計<=60分 |

市場日程は計画weekよりT0を優先する。`d = T0_actual - T0_planned`の日数だけ、W5以降の市場観測、初回判定、改善期間、LockGuard着手milestoneを後ろへ移す。市場Day 1〜28の28×24時間とImprovement Day 1〜14の14×24時間を短縮しない。公開基準を下げて計画weekだけを守ることは禁止する。

W5〜W8の定常枠は平日4日×30分=2時間とし、KPI確認、匿名error集計、security通知確認に使う。予備枠は残る平日1日×30分と休日2日×75分の合計3時間で、security critical、data loss、公開済み機能のrelease blockerだけに使う。予備枠は未使用なら週末に消滅し、前借り・翌週繰越を行わない。各休日の利用上限は75分で、全作業を含む週上限は5時間である。

## 19. リスク台帳

| ID | リスク | 確率 | 影響 | 軽減 | 発動条件 | 対応 |
|---|---|---:|---:|---|---|---|
| R-01 | installs不足 | 50% | 高 | 3つの無料掲載先、15分README | Day 14でinstalls<15 | README先頭とlisting文を1回変更 |
| R-02 | WAU/継続不足 | 40% | 高 | scanを1 command化、actionable finding | Day 21でWAU<3または継続人数<2 | onboardingを1回変更 |
| R-03 | paid=0 | 60% | 高 | Pro価値を履歴・apply・CIへ限定 | Day 21でpaid=0 | 14日実験案とLockGuard pivotを準備 |
| R-04 | 週5時間超過 | 50% | 高 | WIP 1、MVP外一覧を固定 | 週4時間到達時にP0未完がある | P1作業を停止しP0だけ完了 |
| R-05 | Ubuntu版差 | 30% | 中 | 22.04/24.04 CIとWSL fixture | 同fixtureのJob IDまたは件数が不一致 | releaseを止めparserを修正 |
| R-06 | Healthchecks API変更 | 20% | 高 | adapter隔離、contract test | schema/HTTP contract test失敗 | applyを無効化しread-only patchを公開 |
| R-07 | license誤判定 | 20% | 高 | 5状態test、7日cache | 有効顧客がPro拒否、または失効後Pro許可 | Pro gateをfail-openせず検証patchを公開 |
| R-08 | secret漏洩 | 10% | 致命 | 一元redactor、canary test | output/DBでcanary 1件以上 | 公開停止、key rotation案内、critical patch |
| R-09 | Fドライブ切断 | 30% | 中 | 取外し前`wsl --shutdown`を手順化 | WSL VHDX I/O error | WSL停止、F接続確認、VHDX backupから復旧 |
| R-10 | analytics opt-in不足 | 60% | 中 | 収集項目を画面とREADMEで明示 | Day 14 opt-in unique<15 | 説明を1回改善し、未達はgate未達扱い |
| R-11 | 2製品保守超過 | 40% | 高 | Core共通化、外部依存を限定 | 3週移動平均が60分超 | 新機能凍結、第22章の売上・顧客閾値でmaintenance-onlyを判定 |
| R-12 | Lemon Squeezy gate不合格 | 25% | 高 | W4前にsandbox E2E | 第14章条件を1つ以上未達 | MCPizeを同条件評価、両方未達なら有料公開延期 |

## 20. MonitorGuard MVP受入基準

公開には以下の全項目合格が必要である。

- [ ] Ubuntu 22.04/24.04 CIとWSL2 Ubuntuでcron/systemd fixtureを検出する。
- [ ] enabled scope 0件、required scope全失敗、optional scope全失敗、一部resource失敗、policy違反、正常の6 fixtureで終了コードが順に2、2、3、3、1、0となり、CLI/MCPが一致する。
- [ ] fixtureと実環境の双方でunmonitored、orphaned、diffを期待件数どおり判定する。
- [ ] dry-run前後でHealthchecks状態が不変で、write requestは0回である。
- [ ] applyを2回実行し、2回目の作成数が0である。
- [ ] CLI/MCPの`finding_key`、`occurrence_id`、type、severity、resource ID一致率が100%である。同一findingを2 snapshotで評価し、finding keyは同一、occurrence IDは異なる。
- [ ] ライセンスなし、有効、期限切れ、offline 1〜7日、offline 8日目を期待Editionどおり判定する。
- [ ] GitHub Actions全jobが成功し、Core coverage>=90%、MonitorGuard>=80%、Ruff/mypy error 0である。
- [ ] 1,000 Jobと1,000 Checkを60秒以内に分析する。
- [ ] canary API key、URL credential、env secretがstdout、stderr、log、SQLite、JSON、Markdown、SARIFに0件である。
- [ ] Healthchecks timeout後もローカルJobを全件返し、code 3にする。
- [ ] READMEだけを使うクリーン環境試験で、導入、初回scan、購入、activate、deactivate、代表的な401・権限不足の解決を15分以内に完了する。
- [ ] Lemon Squeezyまたは第14章で選ばれた販売先のE2E gateを全件合格する。
- [ ] analytics既定OFFで外部request 0回、opt-in後のpayloadに禁止項目0件である。
- [ ] 設定とDBがWSL ext4内にある場合だけ起動する。DrvFs、owner不一致、mode `0640`、symlinkで各code 2となり、mode `0600`の通常fileで起動する。
- [ ] sales gateを候補channelごとに15 USD×3回実行し、実効控除率、3つのduration、operator manual actions、sanitized JSON証跡を再計算できる。
- [ ] analyticsの日次UTC境界、翌日00:15初回集計、48時間内再集計、48時間超拒否、raw 13か月・daily 24か月削除、Day 28 snapshot 36か月不変をfake clockで検証する。
- [ ] Healthchecks adapterはgrace 59と31,536,001をHTTP request 0回で拒否し、60と31,536,000のsandbox responseがrequest値と一致する。
- [ ] T0、T0+28×24h、I0、I0+14×24hをUTCで記録し、fake clockで初回・改善判定が期間終了前に実行されない。

## 21. LockGuard展開条件と最小スコープ

LockGuard着手は第17章の判定結果が`MONITOR_CONTINUE_AND_LOCK_START`または`LOCK_PIVOT`になった時だけ許可する。`ONE_IMPROVEMENT`の14日間は着手しない。

着手前レビューでは次の7つを受入ユースケースの計算単位にする。

| # | LockGuard受入ユースケース | 変更せず使うCore公開API |
|---:|---|---|
| 1 | MCP tool snapshot取得 | `snapshot.capture(normalized_resources)`、canonical serializer |
| 2 | JSON Schema diff | `diff.compare(before, after)` |
| 3 | permission diff | `diff.compare`、`policy.evaluate`、`severity.rank` |
| 4 | capability diff | `diff.compare`、`policy.evaluate`、`severity.rank` |
| 5 | lock file生成 | snapshot canonical serializer、`history.record` |
| 6 | lock file検証 | `diff.compare`、`policy.evaluate` |
| 7 | CI gate/report | `policy.evaluate`、`severity.rank`、`report.render` |

各ユースケースは、既存Core公開APIの署名変更0、snapshot/diff/policy/severity/history/report algorithmのLockGuard層での重複0、追加実装がinput adapter・normalization mapping・policy configuration・output adapterに限定される場合だけ再利用1件と数える。`再利用件数/7 >= 5/7 = 71.4%`を着手gateとする。5件未満ならMonitorGuard固有logicをCoreへ移さず、Core境界を1回だけ再設計して同じ7件を再評価する。再評価でも5件未満ならLockGuard実装を停止する。

最小スコープは次の5機能に固定する。

1. MCP tool snapshot
2. JSON Schema diff
3. permission/capability diff
4. 承認済み状態を保持するlock file
5. 差分重大度に基づくCI gate

対象はMCP開発者で、cloud、Web UI、チーム管理、runtime proxyを追加しない。MonitorGuardとLockGuardの同時フル開発は禁止し、MonitorGuard側はcritical修正と市場判定で許可された小変更だけにする。

## 22. 運用・保守上限

安定後のMonitorGuardとLockGuardの合計保守時間は週60分以内とし、標準配分を次に固定する。

| 作業 | 週上限 | 自動化 |
|---|---:|---|
| CI・dependency/security結果確認 | 15分 | 週次scanと失敗通知 |
| critical/high bug triage・修正 | 30分 | issue form、再現情報テンプレート |
| release・文書更新 | 15分 | changelog、build、publish |

- 通常の質問へ個別回答するSLAを設けず、README/FAQへ再現可能な回答を反映する。
- secret漏洩、任意コード実行、データ破損、applyによる重複大量作成をcriticalとし、検知後24時間以内に配布停止、7日以内に修正版を公開する。
- 3週移動平均が60分を超えたら新機能を凍結する。さらに3連続暦月で控除後売上が各月5,000円未満、または各月末の有料顧客が2人未満の製品をmaintenance-onlyへ移す。両製品が該当する場合は3か月の控除後売上合計が低い方を先に移す。
- maintenance-only判定は販売台帳から月次自動実行し、対象月、控除後売上、有料顧客数、決定時刻をsanitized JSONへ保存する。移行後30日間はcritical security修正だけを提供し、その後archiveする。
- 外付けHDDを外す前に`wsl --shutdown`を実行する。WSL VHDXは週1回、別のFドライブ内backup directoryへ世代数2で複製し、複製中はWSLを停止する。
- 月1回を超える通常releaseを行わない。critical patchはこの制限外とする。

## 23. 確定事項

1. 共通Core、MonitorGuard先行、公開後28日判定、LockGuard展開の順序を変えない。
2. MonitorGuard MVPはUbuntu 22.04/24.04、cron、systemd timer、Healthchecksに限定する。
3. Windowsをhost、`F:\WSL\MonitorGuard-Ubuntu`をLinux統合環境、GitHub Actionsを回帰環境とする。
4. 既定はread-onlyで、外部作成は`--apply`または`apply:true`だけに限定する。
5. 顧客は個人開発者・小規模セルフホスト運用者とし、セルフサービスで販売する。
6. Free/Pro境界は第13章に固定し、優先サポートやクラウド機能を追加しない。
7. Lemon Squeezyを第一候補とし、GitHub、公式MCP Registry、Smitheryで集客する。MCPizeは第14章の条件で評価する。
8. 月額15 USD、年額120 USDを価格仮説とする。
9. 開発は週5時間以内、安定後は2製品合計週1時間以内とする。
10. LockGuardは市場ゲート成立前に実装せず、最小スコープは第21章の5機能に限定する。
