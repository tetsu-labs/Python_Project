# Pythonジュニア実務マニュアル（改訂版）

15章の教材 `MANUAL.md` と、独立した演習2本を収録しています。

## 目標

仕様を読み、Pythonで小規模な業務機能を実装し、テスト・デバッグ・GitHubレビューまで説明できるジュニアエンジニアを目指します。15章の読了だけでは合格としません。

## 実装状況

| 段階 | 成果物 | 状態 |
| --- | --- | --- |
| 1（第1〜4章） | CSV集計CLI（標準ライブラリ） | 実装・単体テスト済み |
| 2（第6〜8章） | FastAPI + SQLite CRUD API | 実装・単体テスト済み |
| 3（第5・9〜10章） | HTTPクライアント・品質・CI | CI設定追加、実行結果の確認待ち |
| 4（第11〜14章） | 収集・分析・非同期・OCR/ML | 未実装 |
| 5（第15章） | 総合プロジェクト | 未実装 |

ローカルの `python -m pytest -q` は **17 passed**（2026-11-23）。GitHub Actionsの実行結果は別途確認が必要です。

## セットアップ

```powershell
cd python-junior-manual
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

macOS/Linuxでは `python3 -m venv .venv && source .venv/bin/activate` を利用します。

## 演習1：CSV集計

列 `category,amount` を持つUTF-8 CSVを用意します。金額は円の整数値で、負の値は返金として扱います。

```csv
category,amount
書籍,1200
ゲーム,500
書籍,-200
```

```bash
python -m exercises.sales_summary sales.csv
```

期待出力：`{"ゲーム": 500, "書籍": 1000}`（JSON形式）。

## 演習2：FastAPI + SQLite

```bash
python -m uvicorn app.main:app --reload
```

`http://127.0.0.1:8000/docs` でPOST /tasks、GET /tasks、PATCH /tasks/{id}、DELETE /tasks/{id}を操作できます。

Docker環境を使う場合は、演習2のみ `docker compose up --build` で起動できます。Dockerの起動検証は未実施です。

## セキュリティ

このAPIには認証・認可・レート制限がありません。**インターネットへ直接公開しないでください。** SQLiteへのアクセスはパラメータ化クエリを利用しますが、本番利用には追加の設計が必要です。

## ネットワーク障害対応CLI（SQLite + 証跡レポート）

この演習は**障害対応を記録する訓練用ツール**です。実機へのログイン・設定変更・復旧コマンド実行はしません。すべての操作はローカルのSQLiteファイルに保存されます。

```bash
cd python-junior-manual
python -m exercises.incident_cli --db incidents.sqlite init INC-001 --operator alice
python -m exercises.incident_cli --db incidents.sqlite advance INC-001 TRIAGED --operator alice --evidence "show ip ospf neighbor: down"
python -m exercises.incident_cli --db incidents.sqlite advance INC-001 RECOVERY_PENDING --operator alice --evidence "change ticket CHG-001 approved" --approved
python -m exercises.incident_cli --db incidents.sqlite advance INC-001 RECOVERED --operator alice --evidence "neighbor FULL confirmed"
python -m exercises.incident_cli --db incidents.sqlite advance INC-001 CLOSED --operator alice --evidence "monitoring stable" --approved
python -m exercises.incident_cli --db incidents.sqlite report INC-001 --output reports/INC-001.md
python -m pytest -q tests/test_incident_cli.py
```

状態遷移の妥当性・承認フラグ・時刻順を検証し、報告書にSHA-256を記載します。**承認フラグは実際の本人認証・承認ワークフローではありません。** 運用環境への投入には認証、アクセス制御、バックアップ、監査証跡の改ざん対策が必要です。

## CRITICALログの自動チケット化

`incident_report.py`と同じ形式のJSONLから重大障害だけをSQLiteに登録します。入力ファイル全体を先に検証し、同じ日時・機器・重大度・メッセージの重複イベントは再登録しません。

```bash
python -m exercises.incident_import incidents.jsonl --db incidents.sqlite
python -m pytest -q tests/test_incident_import.py
```

生成された`LOG-...`チケットは`incident_cli show`、`advance`、`verify`、`report`で管理できます。イベント同一性は内容のハッシュに基づきます。同じログを再送した場合の重複排除には対応しますが、異なる日時に繰り返された同一障害を同じインシデントに統合する機能はありません。複数プロセスによる同時登録や監査保全については本番用の設計が別途必要です。

## 障害対応KPI（MTTR・未解決件数）

```bash
python -m exercises.incident_metrics --db incidents.sqlite
python -m pytest -q tests/test_incident_metrics.py
```

`mttr_minutes`は、`DETECTED`から最初の`RECOVERED`までの経過分数の算術平均です。復旧していない障害と切り戻しのみの障害はMTTRの分母に含めません。未解決一覧は`CLOSED`、`RECOVERED`、`ROLLED_BACK`以外の状態を対象とします。これは学習用の定義であり、組織ごとのSLAや復旧時間の定義とは異なる可能性があります。再発率・機器別の集計は現行チケットに構造化された機器IDがないため未実装です。

## 機器別・障害分類別の再発イベント集計

重大障害ログを取り込んだチケットには、機器名（`host`）と障害分類（`category`）を別テーブルに保存します。履歴のない既存DBは移行不要で読み取れます。

```bash
python -m exercises.incident_import incidents.jsonl --db incidents.sqlite
python -m exercises.incident_metrics --db incidents.sqlite
python -m pytest -q tests/test_incident_metadata.py tests/test_incident_import.py tests/test_incident_metrics.py
```

`classification.by_host_category`には機器・分類の組ごとの件数、`repeat_events`には各組の2件目以降の件数を記録します。**再発率や障害原因の確定判定ではありません。** 同一インシデントの別ログ、観測期間の違い、機器IDの揺れを補正していないため、実務での再発率算出には正規化と集計期間の設定が必要です。旧チケットには機器・分類を推定して付けません。

## 個人学習版 v1.0：正解・解説付きネットワーク障害演習

追加パッケージは不要。標準ライブラリだけで動くオフライン演習です。問題は現時点で5件（OSPF・VLAN・ACL・DHCP・NAT）で、問題表示では正解を隠し、回答後に判定・根拠・診断用showコマンド・復旧/切り戻しの考え方を表示します。実機操作は行いません。

```powershell
cd python-junior-manual
python -m exercises.incident_training list
python -m exercises.incident_training show OSPF-001
python -m exercises.incident_training answer OSPF-001 1
python -m exercises.incident_training progress
python -m pytest -q tests/test_incident_training.py
```

履歴はカレントディレクトリの`learning.sqlite`に保存されます。別の場所に保存する場合は`--db data/learning.sqlite`を**サブコマンドより前**に付けます。正答時は初回1日後、次回3日後、その次は7日後（以降7日）、誤答時は翌日に復習予定を設定します。予定日を過ぎた問題は`progress`の`due_review`に出ます。復習アルゴリズムは簡易的な学習用のものです。

個人学習用の完了条件：5件の演習の回答・解説、履歴保存、予定日表示、単体テスト。Packet Tracer連携・操作ログ収集・シナリオ自動生成は含みません。
