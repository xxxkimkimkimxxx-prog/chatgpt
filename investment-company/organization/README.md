# 社員ロールと案件別配置

37名の社員ID、役職、所属、職責、委員会の参加資格は [agents.json](agents.json) に従う。[role-details.json](role-details.json) は各社員の専門領域、個別指示、使用する資料、成果物、観測指標を補う。社員名の未登録は `null`。最新評価、改善課題と週次履歴は社員IDで [既存人事データ](../hr/) と結合し、対象外・評価保留・暫定評価を保持する。共通の採点基準と正式人事の手続きは既存の [人事評価方針](../hr/evaluation-policy.md) を使う。

## 配置とロールの確認

リポジトリルートで Python 3.11 以上を使用する。

```sh
python3 investment-company/organization/staff.py plan daytrade --focus liquidity
python3 investment-company/organization/staff.py plan marketIntelligence --focus theme
python3 investment-company/organization/staff.py catalog --employee 31
python3 investment-company/organization/staff.py check
```

[case-teams.json](case-teams.json) の6案件区分と重点から、案件責任者が配置を選ぶ。各計画は4〜6名を選び、Codex名、報告先、入力、成果物、前段依存を返す。区分だけを指定すると標準の編成を返す。未定義の区分や重点はエラーとして扱う。投資家モデル比較には、既存の比較委員会に加えデイトレ委員会のNo.20とNo.24を招集する。既存の比較試験の編成を踏襲した。

## 案件を進める手順

1. 案件責任者は情報の締切時点、候補、利用する資料と欠損を固定する。`plan` に従って稼働対象を決め、`catalog` でその担当の指示と改善課題を確認する。過去資料の再検証では、その時点より後の評価や改善指示を一次入力から除く。
2. 同じ段階の担当は個別のCodexサブエージェントとして起動し、それぞれに割当、使用を許可した資料、その段階の依存成果物を渡す。一次分析の間は他担当の意見を共有しない。テーマ調査では発掘、価値連鎖、一次資料による検証の順に渡す。
3. 中長期候補は、対象の日本上場ユニバース全体を同じ基準で絞り込み、保有を伏せて順位を固定する。保有の原本はポートフォリオ重点の後段にいるNo.19へだけ渡し、候補の順位とは別に集中・相関の所見を出す。No.31への人事入力からは自己評価資料を外し、No.1とNo.2がNo.31を評価する。
4. 投資案件はリスク部門とレッドチームの提出を待って議長が統合する。候補ごとの意見、異論、採否、不確実性をユーザーに報告する。依存する作業が失敗したら後段を保留し、状態を記録する。ユーザーが最終決裁する。

計画の出力は割当と入力範囲を示す。Codexの起動と受け渡しは案件責任者が行う。カスタム定義では対応するシェル、アプリ、プラグイン、メモリ、権限要求の機能を無効にし、その他の設定は親セッションから継承される。このCloudセッションで個別指示をネイティブに渡す場合は、案件責任者が入力範囲を守る。

## Codex定義の更新

`.codex/agents/investment_*.toml` は正本と役割データから生成する。定義を変更する際は、理由と変更前後をレビューできるようにGitの差分を残す。

```sh
python3 investment-company/organization/staff.py sync-profiles --write
python3 investment-company/organization/staff.py check
python3 investment-company/pilot/check.py investment-company/pilot/runs/pilot-2026-11-30.json
```

今回の変更では、従来の6件を案件ごとの提出物と報告先に対応させ、残り31件を追加した。議長の受領件数は比較試験に固定せず案件計画に従う。共通の評価基準は既存方針を使い、新しい役割別項目は証拠を残す際の観測指標とした。

Codex CLI 0.172.0-alpha.2は、このCloud環境で読み取り専用のインストール状態領域への書き込みが必要なため初期化が通らない。正式なカスタムロール起動は、プロジェクトを信頼済みとした書き込み可能なCodex環境で検証する。既存の比較試験で実際に起動したネイティブサブエージェントの記録は [Pilot履歴](../pilot/runs/pilot-2026-11-30.json) を参照。

Phase 4では市場情報のテーマ編成を使い、No.32 → 33 → 34 → 3を個別のネイティブサブエージェントとして起動した。過去のAIデータセンター電力資料を用い、価値連鎖の整理からデータ検証までを順に行った。実需と収益寄与は原本・実績不足のため保留。各担当の提出、実行IDと観測時刻は [テーマ調査の実行記録](../pilot/runs/phase4-theme-2026-09-06.json) を参照。
