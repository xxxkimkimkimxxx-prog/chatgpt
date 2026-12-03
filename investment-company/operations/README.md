# AI投資会社の公開・運用手順

経営管理画面は `investment-company/management/`。トップ、組織図、案件、連携、人事、モデル比較、投資委員会をスマートフォンから確認できる。投資リサーチ、株式ダッシュボード、旧仮想オフィスから開ける。画面は記録を参照する。発注と決裁はユーザーが行う。

## 管理画面の確認と公開

Python 3.11 以上と標準ライブラリを使用する。リポジトリルートで実行する。

```sh
python3 -B investment-company/organization/staff.py check
python3 -B investment-company/pilot/check.py investment-company/pilot/runs/pilot-2026-11-30.json
python3 -B -m unittest discover -s investment-company/operations -p '*_test.py'
python3 -B investment-company/operations/export_dashboard.py --check
node --experimental-vm-modules investment-company/management/smoke_test.mjs
python3 -m http.server --bind 127.0.0.1 8000
```

利用するコンピューターで `http://127.0.0.1:8000/investment-company/management/` を開く。画面の「最終観測」は収録した実行記録の観測時刻。保有・確定損益・人事には個別の基準日がある。実行記録がない社員は未観測。履歴中の稼働・待機は当時の観測を示す。再読み込みは配信中のスナップショットを読み直す。

公開版 `snapshot.json` は `python3 -B investment-company/operations/export_dashboard.py` で再作成する。差分、出典と基準日、既存ページからのリンクを確認して作業ブランチにコミットする。レビュー・マージ後は既存のGitHub Pagesの `main` デプロイを確認し、既存サイトの `/investment-company/management/` を開く。問題があれば該当コミットを取り消し、既存のPages経路で再配信する。

公開スナップショットは既存の公開資料と記録済み試験だけを収録する。実行の生ログはリポジトリの外に保持する。運用記録、決裁、事後評価、ローカルの比較資料はGitの対象外。GitHub Pagesの公開範囲と既存定期タスクの入出力は維持する。

## 案件を実行して記録する

1. [既存の配置手順](../organization/README.md)で案件区分と重点を選ぶ。案件JSONには `caseId`、`title`、`caseType`、`informationCutoff`、`evidence` を記入し、必要なら `focus`、`owner` を加える。
2. `evidence` の各項目に一意の `id`、`type`、出典の `source`、渡す内容の `text`、時刻付きの `asOf` を設定する。種類は `publicDisclosure`、`marketSnapshot`、`researchPolicy`、`operationsEvidence`、`employeeEvaluation`、`portfolioHoldings`。必要に応じて `employeeIds` で配布先を限定する。人事評価資料には `subjectEmployeeId` を付ける。時点不明の履歴試験は `rehearsal:true` と `informationCutoff:null` を使う。
3. `--dry-run` で資料の割当を確認する。実行はChatGPTで認証済みのCodex CLI、書き込み可能なCodex実行状態領域、信頼済みのチェックアウトを使う。生ログの保存先はリポジトリ外に作成し、ディレクトリを所有者だけに公開する。
4. ランチャーが同一段階の担当を独立起動する。後段は必要な前段が完了した場合に進む。失敗した場合は終了コードと非公開トレースを確認する。成功・失敗とも、出力された `summary.json` を運用記録に取り込める。子スレッドと完了はネイティブ実行イベントを照合し、カスタムロール名の照合可否は別に記録する。

```sh
python3 -B investment-company/operations/run-case.py /path/to/case.json --dry-run
python3 -B investment-company/operations/run-case.py /path/to/case.json --logs /path/to/private-logs
python3 -B investment-company/operations/case_records.py record /path/to/summary.json
python3 -B investment-company/operations/export_dashboard.py --include-local
```

自分のコンピューターで `/investment-company/management/?local=1` を開くと運用記録が表示される。このスナップショットを公開領域に置かない。現在のCloud環境ではCLIが初期化時に停止する。セッション内のネイティブサブエージェント経由でも、実際に観測したタスクID、時刻、参照資料、成果物、状態を記録して取り込める。起動に到達しなかった失敗には `launchFailure:true` とエラー・観測時刻を記録し、子IDや実開始時刻は補わない。

## 再実行・決裁・事後評価

- 観測更新には `case_records.py update CASE_ID PACKET.json` を使う。案件全体のスナップショットを渡し、完了・失敗した行は原文のまま保持する。失敗の再試行は新しい実行IDを割り当て、`retryOf` で前回を参照する。原本と連番の更新履歴を別々に保管する。
- 付議案は議長の成果物と結び、`userApproval: "pending"` で保存する。ユーザーが決裁したら `case_records.py approve CASE_ID PACKET.json` で `status`（`approved` または `rejected`）、`decidedBy: "user"`、`decidedAt`、`reason`、`sources` を記録する。
- `case_records.py review CASE_ID PACKET.json` に `asOf`、`sources` と `postReview` または `evaluations` を渡す。株価の比較は `postReview.marketObservations` に銘柄、基準・観測の時刻と価格、出典を残す。欠損を維持し、株価変化率を実現損益と分ける。
- 評価証跡は `employeeId`、`runId`、`evaluatorId`、`findings` と必要な改善指示を記録する。当時入手可能だった情報、分析と出典の妥当性、検知したリスク、判断への貢献、失敗の再発、改善への対応、効率を[既存の評価方針](../hr/evaluation-policy.md)で検証する。No.31はNo.1・No.2が共同で評価する。案件の所見は人事画面に表示し、既存スコアや正式人事は独立して管理する。権限や評価方針の変更・教育・配置の記録には理由と変更前後を残す。

## 3モデルを同じ基準で比べる

案件区分 `investorModelBenchmark` に3〜5件の `candidateCodes` と同じ資料を指定する。3モデルの独立したネイティブ証跡がそろい、08:00 JST以前の情報を使った同日09:00 JST前の予測だけを確定する。`benchmark_records.py lock CASE_ID --logs /path/to/original-run` は、元の非公開JSONLにある起動・完了イベントとモデル出力を照合して、現在時刻を記録する。確定予測は更新しない。既存の未検証記録と過去資料の試験は比較対象外。

引け後に `benchmark_records.py reconcile YYYY-MM-DD PACKET.json` を実行する。結果に各モデルの `agentId` と、`marketEvidence` に日付、全候補の検証済み始値・終値と出典、同日の検証済みTOPIXを添える。`marketEvidence` は既存の `market-intelligence/*-close-review.json` と同じ形式で、`verifiedOHLC` は検証済み候補数、`topix.verified` は真偽値。

仮想取引を比較する場合は各モデルの結果に検証済みの `simulation` を添える。共通の `locked-daytrade-v1` は同日・現物ロング、1候補につき1取引、合計配分100%以下。各取引に `code`、`entryAt`、`exitAt`、`entryPrice`、`exitPrice`、`capitalWeight`、`costBps`（往復の元本比）、`executionVerified`、`source` を記録し、現金日は検証済みの空配列を使う。独立した再現検証は `simulation.replay` に `verified`、`source`、`executedCodes` を保存する。

方向は始値→終値と対TOPIXで評価し、±0.5%未満を対象外とする。仮想運用の累積損益率と最大ドローダウンは日次の費用控除後資産曲線から集計する。シャープレシオは日次収益率、年252取引日・無リスク金利ゼロを用い、期待値は取引あたりの平均純リターン。比較可能件数と欠損を確認し、[既存の比較方法論](../investor-models/methodology.md)に従う。

## 日次タスクの短い報告

通知用の要約をリポジトリルートで出力する。

```sh
node investment-company/operations/daytrade-recap.mjs
```

先頭に日付と「上昇銘柄数・条件成立確認」の件数を出し、対象銘柄ごとに「仮説｜始値→終値と騰落率｜条件の確認結果」を1行にまとめる。寄り前は未確認の結果を明示する。引け後は同じ取引日と銘柄コードで元の仮説と照合する。元の引け後記録が欠けていて別途照合できた価格は、出典を添えて `market-intelligence/YYYY-MM-DD-verified-prices.json` に保存できる。売買条件と約定の判定は、その時点の記録を根拠にする。

経営トップは同じ形式で、既存タスクが保存した最新の朝・引け後の資料を読み込む。時計や定期タスクの実行設定に関係なく、次に画面を開くか再読み込みした時点の保存データを使用する。
