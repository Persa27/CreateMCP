# Guard Suite 設計書 再レビュー

## 判定

- spec compliance: **PASS**
- quality: **APPROVED**

## 指摘対応状況

### C-01: ADDRESSED

（第17章「継続・改善・ピボット・撤退判定」）

第17章に明示的な決定木（疑似コード）が追加され、`paid >= 1` と `paid == 0` の分岐、および `demand_ok` の定義（`installs >= 30 AND WAU >= 5 AND retention_count >= 3 AND retention_rate >= 0.20`）が明確化された。`paid=0 AND demand_ok` の場合のみ `ONE_IMPROVEMENT`、それ以外の `paid=0` は全て `LOCK_PIVOT` となることが明記され、4分岐が相互排他的であることが保証された。判定ロジックが一意に定まる。

### C-02: ADDRESSED

（第14章「販売チャネル比較と選定ゲート」）

実効控除率の算出式が `実効控除率 = ΣD / ΣG` として定義され、`D` に含める項目（販売税/VAT、platform fee、payment processing fee、currency conversion fee、返金、chargeback）と除外する項目（所得税、hosting費、開発費）が明記された。計測の開始・終了イベントも `checkout_started_at`（production相当checkout pageの表示完了UTC時刻）と `license_visible_at`（購入者画面またはemail APIでlicense文字列を取得したUTC時刻）として定義され、証跡の保存方法（`artifacts/sales-gate/<channel>/<run-id>.json`）も第20章の受入基準に追加された。

### C-03: ADDRESSED

（第17章、第18章「12週間スケジュール」）

第18章に「市場日程は計画weekよりT0を優先する。`d = T0_actual - T0_planned` の日数だけ、W5以降の市場観測、初回判定、改善期間、LockGuard着手milestoneを後ろへ移す」と明記され、公開遅延時のスケジュール再計算方法が定義された。また、第17章で `T0` が「PyPI packageとproduction checkout/license発行の両方が利用可能になった遅い方のUTC timestamp」と定義され、`Day n = [T0 + (n-1)×24h, T0 + n×24h)` として公開日基準の判定が明確化された。改善期間も `[I0, I0+14×24h)` として定義され、再判定は `I0+14×24h` と明記された。

### I-01: ADDRESSED

（第8章「データモデル」）

`Finding` エンティティが `finding_key` と `occurrence_id` に分離され、`finding_key=sha256(type|resource_id|canonical(stable_evidence))`、`occurrence_id=sha256(finding_key|snapshot_id)` と定義された。`stable_evidence` は「redaction後の判定入力だけを持ち、時刻、列挙順、表示messageを含めない」とされ、安定IDと発生IDの役割が明確に分離された。FR-005の一致要件（`finding_key`、`occurrence_id` がCLI/MCPで100%一致）も維持されている。

### I-02: ADDRESSED

（第10章「設定、保存、プライバシー」）

設定ファイルの検証方法が具体的に定義された。「設定ファイルは通常fileかつsymlinkでないこと、`os.stat().st_uid == os.geteuid()`、`stat.S_IMODE(st_mode) & 0o077 == 0` を起動時に検証する。推奨modeは `0600` とし、違反時は外部通信前にcode 2で停止する」と明記された。DB directoryにも同じowner条件とgroup/other権限0が要求された。また、DrvFs配下（`/mnt/c`、`/mnt/f`）は保証対象外とREADMEに明記することが追記された。第20章の受入基準にも「DrvFs、owner不一致、mode `0640`、symlinkで各code 2となり、mode `0600` の通常fileで起動する」が追加された。

### I-03: ADDRESSED

（第10章、第16章「市場KPIと計測」）

analyticsの保持仕様が詳細化された。第10章で「analytics raw eventは13か月、final日次集計は24か月、Day 28判定snapshotは36か月保持する」と、原イベントと集計値の保持期間が区別して定義された。日次bucketは `[00:00:00, 翌日00:00:00)`、初回集計は翌日00:15 UTC、bucket終了後48時間までは遅延event到着ごとに1時間単位で再集計し、終了+48時間でfinalにすることが明記された。48時間を超えたeventは保存せず `late_rejected_count` だけを加算する仕様も追加された。第16章には「同じraw eventから再実行した日次集計hashが一致することを受入条件にする」と再現性の検証方法も追記された。

### I-04: ADDRESSED

（第21章「LockGuard展開条件と最小スコープ」）

Core再利用率の計算単位が明確化された。7つの受入ユースケース（MCP tool snapshot取得、JSON Schema diff、permission diff、capability diff、lock file生成、lock file検証、CI gate/report）が具体的に列挙され、各ユースケースが「既存Core公開APIの署名変更0、snapshot/diff/policy/severity/history/report algorithmのLockGuard層での重複0、追加実装がinput adapter・normalization mapping・policy configuration・output adapterに限定される場合だけ再利用1件と数える」と判定条件が定義された。`再利用件数/7 >= 5/7 = 71.4%` を着手gateとし、5件未満ならCore境界を再設計して再評価することが明記された。

### I-05: ADDRESSED

（第9章「状態とデータフロー」、第11章「エラー処理」）

第9章に状態決定表が追加され、`error / 2`、`incomplete / 3`、`policy_violation / 1`、`complete / 0` の条件が明確に定義された。「required scopeでも一部resourceを取得できた場合はcode 3とし、全resourceを取得できない場合だけcode 2とする」と、部分失敗と全失敗の区別が明記された。また、「Healthchecks比較失敗はローカルdiscoveryの成否と独立にcode 3とする」と、外部API障害時の扱いも明確化された。第11章のエラー処理表もこの決定表と整合する形で整理された。

### M-01: ADDRESSED

（第3.2節「MVP対象外」）

単一実行バイナリをMVPから除外する理由が「Python/PyPI/`uvx`/`pipx`の配布経路を使う方が週5時間の開発上限内で更新・脆弱性対応を自動化できるため」と明記された。再評価条件も「公開後28日内の明示opt-inクリーンインストール試行が20件以上あり、その失敗率が10%を超えた場合、または単一実行バイナリを求めるunique issueが5件以上になった場合」と具体的に定義された。

### M-02: ADDRESSED

（第15章「価格と収益仮説」）

価格設定の根拠が「cron/background job監視に約20 USD/月を支払う既存市場を支払意思の基準とし、その75%の月額で参入摩擦を下げる」と明記された。年額120 USDは「初期月額の8か月分」としてMRR換算方法（`gross MRR USD = 15 × active monthly contracts + (120 / 12) × active annual contracts`）も定義された。14日改善実験での価格変更は「月額12 USD・年額99 USDの組合せだけ」に限定され、価格以外の変更と同時に行わないことが明記された。

### M-03: ADDRESSED

（第22章「運用・保守上限」）

低売上製品の定義が「3連続暦月で控除後売上が各月5,000円未満、または各月末の有料顧客が2人未満の製品」と具体的な閾値で定義された。両製品が該当する場合の優先順位（「3か月の控除後売上合計が低い方を先に移す」）も明記された。maintenance-only判定は「販売台帳から月次自動実行」され、対象月、控除後売上、有料顧客数、決定時刻をsanitized JSONへ保存することが追記された。

### M-04: ADDRESSED

（第18章「12週間スケジュール」）

W5〜W8の時間配分が明確化された。「W5〜W8の定常枠は平日4日×30分=2時間とし、KPI確認、匿名error集計、security通知確認に使う。予備枠は残る平日1日×30分と休日2日×75分の合計3時間で、security critical、data loss、公開済み機能のrelease blockerだけに使う」と、定常作業と予備枠が分離された。予備枠は「未使用なら週末に消滅し、前借り・翌週繰越を行わない」と管理方法も定義された。

### M-05: ADDRESSED

（第8章「データモデル」）

`Check.grace_seconds` の上限根拠がHealthchecks公式Management API v3の仕様（60〜31,536,000秒）に基づき確認され、設計書に明記された（確認日2026-08-10）。「Healthchecks adapterは59と31,536,001をHTTP送信前に拒否し、60と31,536,000を許可する」と境界値の扱いが定義され、sandbox contract testで境界2値についてHTTP 201または200のresponse `grace` がrequest値と一致することを検証することが第20章の受入基準に追加された。Coreモデルは「provider中立の非負整数として保持し、上限を固定しない」とされ、adapter層で検証する設計に変更された。

## 新規Critical

なし

## 新規Important

なし

## 総括

本再レビューでは、元レビューで指摘したCritical 3件、Important 5件、Minor 5件の全13件が、最新設計書において適切に修正されていることを確認した。

特に、C-01（第17章の決定木の明確化）、C-02（第14章の実効控除率の定式化と計測イベント定義）、C-03（第18章のT0基準の相対日程への変更）は、市場判定とスケジュール管理の一意性を確保する上で重要な改善である。I-01（finding_keyとoccurrence_idの分離）、I-04（Core再利用率の計算単位の具体化）、I-05（状態決定表の追加）も、実装時の曖昧さを排除する十分な詳細度で修正されている。

また、修正によって新たなCriticalまたはImportantの矛盾は発生していない。第17章の決定木と第16章のKPI定義の整合性、第9章の状態決定表と第11章のエラー処理の整合性、第14章の販売ゲートと第20章の受入基準の整合性を確認したが、いずれも矛盾はない。

製品戦略、MVPスコープ、セキュリティ、プライバシー、販売、KPI、スケジュール、リスク管理、LockGuard展開条件まで、実装と市場判定を一意に行うために必要な定義が揃ったと判断する。

**spec compliance: PASS**、**quality: APPROVED** とする。
