# MonitorGuard MVP 実装計画 独立レビュー

## 判定

- Spec compliance: **FAIL**
- Plan quality: **CHANGES REQUIRED**
- Reviewer model: `deepseek-v4-flash`
- API検証: 7分割レビューと最終統合の全応答で `response.model == "deepseek-v4-flash"`、`finish_reason == "stop"`、`content` 非空を確認。thinkingは無効、UTF-8、timeout 120秒で実行した。

設計要件の表面上のtraceabilityは広いが、記載コードをそのまま実行すると中核機能・販売・市場判定が成立しない。以下を修正するまで実装開始不可と判断する。

## Critical

### C-1 空リポジトリからTask 1を完走できない

- 該当: Task 1（Step 1、3、5、10〜15）、NFR-003/004/012、設計第12章
- 問題: ルートと各packageの`pyproject.toml`にbuild backendがなく、`src` layoutのpackageを確実にinstallする定義がない。pytest、pytest-cov、Ruff、mypy等はmonitor-guardのoptional extraに置かれているだけで、`uv sync --all-packages`では開発依存が入る保証がない。さらに`.gitignore`で`uv.lock`を除外しながらcommit対象にしている。したがってhello test、coverage、静的検査、lock固定がfresh cloneで再現不能。
- 修正: 各packageへ`[build-system]`を追加し、ルートに`[dependency-groups].dev`としてpytest/pytest-cov/pytest-asyncio/pytest-httpx/Ruff/mypy/pip-audit等を固定する。CIとローカルを同じ`uv sync --all-packages --all-groups --locked`へ統一し、`uv.lock`を`.gitignore`から除外する。最初のREDはpackage未作成時に行い、scaffold後のGREENを実際のfresh clone commandで確認する。

### C-2 application serviceが製品機能ではなくfixture固定のダミーである

- 該当: Task 5、Task 14 Step 5〜14、FR-001〜005/008〜015、設計第7〜9章
- 問題: `RunResult`に共通契約の`schema_version`と`data`がなく、Job/Check/status summaryを返せない。`discover_jobs`はscope=`test`で固定Jobを作り、`list_checks`は空、`find_unmonitored`も固定Job、Proメソッド群は空の成功結果を返す。cron/systemd/Healthchecks/matcher/snapshot/history/applyを結線せず、CLI/MCP parityテストも別々のmock値を比べているだけである。このまま全テストがPASSしても実環境のMVPは動かない。
- 修正: `RunResult`に型付き`data`と`schema_version`を定義し、Task 14でTask 10〜13のadapterをdependency injectionして実データを一度だけ収集するapplication serviceを実装する。各CLI/MCPコマンドを同じservice instance・同じfixtureに対して実行し、応答全体を直接比較するacceptance testへ置換する。未実装Proメソッドを成功stubとして置かない。

### C-3 ライセンス検証が実装されず、任意文字列でProになる

- 該当: Task 16 Step 1〜9、設計FR-017、NFR-008、第12・13章
- 問題: `activate()`は任意の非空文字列を受理し、`test-signature-placeholder`を保存する。`validate_signature()`は実公開鍵なら`bool(signature)`を返すだけで、改ざんを検出しない。テストも無効なplaceholder keyに対して常にFalseとなる経路しか検証しない。
- 修正: 販売基盤が返す署名済みentitlementの正式schemaと検証方式を確定し、実暗号検証を実装する。テスト用鍵対でvalid、payload改ざん、signature改ざん、wrong key、期限切れを検証し、署名検証成功後だけcacheを更新する。placeholder定数・署名を全削除する。

### C-4 Free/Pro境界がserviceへ接続されていない

- 該当: Task 14、Task 16 Step 8、Task 17、FR-012/017、第13章
- 問題: Task 14の`snapshot`、`diff`、`find_orphaned`、`suggest_grace`、`create_missing_check`、`history`、`ci_gate`はlicense判定なしで成功する。Task 16は「Task 17で実装」とするが、Task 17のFilesに`service.py`がなく、実装は`apply.py`のみ。Pro失効後の履歴read継続もservice contractとして検証されない。
- 修正: Pro gateを一つのservice helperへ集約し、全Pro操作の5状態をparameterized testで検証する。Task 17のFiles/Interfacesへ`service.py`変更と`ApplyResult -> RunResult`変換を追加し、dry-run Free、apply Pro、失効後history read可を明示する。

### C-5 販売ゲートを実行するproviderが存在しない

- 該当: Task 19、Task 20、設計第14章・第20章
- 問題: `SalesProvider`は抽象メソッドだけで、Lemon Squeezy/MCPize実装がない。テストはFakeProviderだけであり、Filesに列挙した`sales_gate_e2e_test.py`とprovider response fixturesも作成されない。「人間が観測値を渡す」と`run_sales_gate()`がcheckoutを作成する契約も矛盾する。15 USD×3回、license発行、取消後失効のE2Eを再現できない。
- 修正: 外部決済を行わない`ObservedSalesGateInput`入力方式に契約を変更し、人間が取得したsanitized証拠をschema検証するか、provider固有adapterを別計画で実装する。Files/Interfacesを実成果物と一致させ、実sandboxは明示checkpoint後にのみ実行し、その証拠でgateを判定する。

### C-6 W4の時間上限と公開期限を満たせない

- 該当: 12-Week Delivery Map、Task 15〜20、NFR-010、設計第18章
- 問題: Step見積を機械集計するとTask 15〜20は合計368分で、W4上限300分を68分超過する。個別にもTask 15=50>45、Task 18=57>45、Task 19=56>45、Task 20=101>45。Task 9=63>60、Task 14=73>60も割当超過である。これはコード読解、修正、review時間を含まない下限値であり、W4公開を保証できない。
- 修正: Task 20の公開前自動化と人間checkpointを分離し、W4 P0からanalytics backend、marketplace追加掲載、非必須reportを外す。各週のStep合計＋review/修正bufferを300分以内に再配分し、超過時の停止順をTask単位で明記する。

### C-7 KPIデータから正しい市場判定を生成できない

- 該当: Task 21〜27、設計第16〜18章
- 問題: Task 21/22とTask 23で日次JSON schemaが異なる。Task 23は1970年・全0のplaceholderをcommitする。Task 24には`finalized_at_utc=null`をdatetimeとして読むテストがあり、Task 25はpaid/WAU/retentionをDay 28単日値から取り、台帳・直近7日window・3週継続を再計算しない。`improvement_variable="pricing"`も正規値`price_12_99`と不一致。Task 26には「PASSだが特定testは失敗」と矛盾する期待結果がある。
- 修正: 日次schemaを一つに固定し、未観測はfixtureと実artifactを分離する。install ID、scan週、license hashのsanitized入力からinstalls/WAU/paid/retentionを一箇所で重複排除計算する。T0/I0 fake-clock test、4分岐・改善2分岐のtable test、immutable Day 28 snapshotを同じpipelineで検証する。

## Important

### I-1 snapshot/diff契約がTask間で一致しない

- 該当: Task 7〜8、Canonical Interface Registry、FR-008/009
- 問題: Task 7の`diff.compare`は`list[ResourceSnapshot]`を受け、結果のsnapshot IDを`uuid4()`で生成する一方、RegistryとTask 8は`compare(before: Snapshot, after: Snapshot)`で実IDを返す。`snapshot.py`は同Task内でまだ存在しない/異なるsignatureの`guard_core.diff`へ依存する。
- 修正: Task 7はcaptureだけ、Task 8で`compare(Snapshot, Snapshot)`を一度だけ定義する。from/to IDは入力snapshotのIDを使用し、互換wrapperの契約testを追加する。

### I-2 grace計算が仕様を満たさない

- 該当: Task 17 Step 1〜7、FR-011、第8章
- 問題: cron式の先頭fieldだけでintervalを推定し、年次scheduleを固定31,536,000秒にする。calendar timerの「次の2回の差」を計算せず、複雑なcron/systemd scheduleに誤ったgraceを作成し得る。
- 修正: cron/systemdの次回2実行時刻をUTC基準で求めるadapterを定義する。算出不能は`unknown_schedule`としてapply対象外にし、月末・閏年・DST・境界値をfake clockで検証する。

### I-3 WSL検証手順がclean Ubuntuで失敗する

- 該当: Task 2 Step 4〜9、NFR-005
- 問題: crontab未登録時の`crontab -l`は通常非0となるため、可読でも失敗扱いになる。WSL内から`wsl.exe -l`を呼ぶ構造、PowerShellでbash向け`cp F:\...`を実行する記述、未使用`EXPECTED_ROOT`も不整合。
- 修正: host側検査とdistro内検査を分離し、「no crontab」は成功扱いにする。Windows pathと`/mnt/f/...`を混在させず、fixtureは実内容をplanへ記載する。

### I-4 matcherのunknown/ambiguousがFindingへ到達しない

- 該当: Task 13〜14、設計第8・9章
- 問題: matcherは`ambiguous`を返すだけで、serviceは`ambiguous_match`/`unknown_schedule` findingへ変換しない。候補0件も無条件にunmonitoredとなり、parse_status unknownとの区別がない。
- 修正: match結果からFindingを生成する純粋関数を追加し、0件・1件・複数件・unknown scheduleを表形式testで固定する。

### I-5 analytics要件が独立subsystemなのに実装境界がない

- 該当: Task 18、設計第10・16章、writing-plans Scope Check
- 問題: ローカルclient/SQLiteだけで、server側IP即時匿名化、raw 13か月、daily 24か月、48時間再集計、36か月immutable snapshotまで同一Taskで満たす前提である。analytics endpointの所有・hosting・DB・運用がFilesに存在しない。
- 修正: analytics collector/backendを別spec/planへ分割する。MVP planでは既定OFF、payload禁止項目、送信失敗非阻害までに限定し、backendが公開前に用意できない場合のKPI代替を設計書へ戻して確定する。

### I-6 testが実装欠陥を見逃す箇所が複数ある

- 該当: Task 14、18〜20、24、26〜28
- 問題: SARIFはschema URL文字列だけで正式schema validationをしない。CLI/MCP parityは出力比較でない。sales gate時刻はreal clockとfixed fake timestampを混ぜる。README scriptは存在しない`/tmp/README.md`を`|| true`で無視する。WSL backupはscript文字列検査のみで世代rotationを検証しない。
- 修正: `jsonschema`でSARIFを検証し、同一service結果をCLI/MCPから取得してdeep equality比較する。clockを注入し、README clean-installとbackup rotationは隔離temp環境で挙動をassertする。

### I-7 計画が独立subsystemを一文書へ詰め込みすぎている

- 該当: 全体、writing-plans Scope Check
- 問題: 20,000行超の一計画にMCP本体、決済検証、analytics backend、28日運用、LockGuard gate、WSL backup/archiveを含め、workerが必要文脈を保持できない。Taskごとのreview gateも実質的に機能しにくい。
- 修正: 本文を「MVP実装」「販売・公開」「市場観測」「LockGuard gate/運用」の4計画へ分割し、本書は依存関係・週次gate・handoff artifactだけを持つmaster planに縮小する。

## Minor

### M-1 Filesと実Stepの成果物が一致しない

- 該当: Task 2、19、20、21〜24
- 問題: Filesにあるfixture/E2E fileがStepで作られない一方、Stepで生成するartifactやscriptがFilesにない箇所がある。
- 修正: 各Taskの最終Step前にFiles manifest照合を追加し、作らないfileは削除、必要fileは実内容を記載する。

### M-2 型注釈とRegistryに軽微な差がある

- 該当: Task 4、7、17
- 問題: `dict`対`dict[str, Any]`、test helperの`str`対Literal alias、`create_missing_checks`の`apply`引数有無などがRegistryと一致しない。
- 修正: Registryを唯一の正本にし、各TaskのProducesを機械的に照合するcontract testを置く。

### M-3 不要・矛盾した依存記述がある

- 該当: Task 1、File Structure
- 問題: Python 3.12+なのに`tomli; python_version < '3.11'`を記載し、guard-coreを「stdlibのみ」と説明しながらPydanticへ依存する。
- 修正: 不要markerを削除し、「OS・製品・外部API非依存。Pydanticのみ依存」など実態に合わせる。

## Coverage summary

- FR/NFR: traceability表には全IDがあるが、FR-001/002/004/005/008〜017、NFR-003/005/008/010/012は実装内容または実行手順が受入条件を満たさない。
- 安全性: dry-runとDELETE/PATCH/PUT禁止の方向は妥当。一方、署名検証、Pro gate、secretを含む実販売E2E、実service結線が欠落する。
- KPI/12週: T0/I0と排他的分岐の考え方は網羅するが、入力schema・重複排除・時間予算が破綻しており判定証拠を信頼できない。
- LockGuard gate: 7ユースケース・71.4%・body実装禁止は計画に含まれる。ただしMVP Core APIが未確定なままのため、再利用率評価は前提未成立。
- Task品質: 471 Stepは全て2〜5分の表記があるが、TDDのRED→GREENが実挙動では成立しない箇所、placeholder、成功stub、誤ったExpectedがある。

## 修正優先順

1. Task 1のfresh-clone実行基盤とlock固定を修正する。
2. `RunResult`/Core APIとTask 7〜8の契約を確定する。
3. Task 14を実adapter結線へ書き直し、CLI/MCP共通acceptance testを作る。
4. Task 16〜17の署名検証・Pro gate・apply/graceを修正する。
5. Task 19〜20の販売gateを実行可能な人間checkpoint契約へ直す。
6. Task 21〜27のKPI schema・重複排除・fake clock・placeholderを修正する。
7. W4を300分以内へ再配分し、独立subsystemごとに計画を分割する。
8. 修正版を同じDeepSeek検証条件で再レビューし、`PASS / APPROVED`になるまで実装を開始しない。
