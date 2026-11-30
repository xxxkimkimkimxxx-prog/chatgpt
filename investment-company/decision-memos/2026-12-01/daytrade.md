# 2026-12-01 デイトレ委員会
全候補条件付き監視、最終決裁ユーザー。
1. 146A コロンビア・ワークス: 経常66.7→75.2億円、販売価格上振れ / 不動産売却の時期偏重・金利・板薄 / 初動高値突破、VWAP維持、板厚と不動産同業確認 / 初動安値割れ、VWAP回復不能、板薄・スプレッド拡大、同業不一致
2. 2432 DeNA: データホライゾン株売却益約75億円を28年3月期見込み / 一過性・計上時期遠い・既存事業への寄与不明 / TOPIX比強さ、VWAP維持、初動高値突破 / 初動安値割れ、VWAP回復不能、板薄・スプレッド拡大、同業不一致
3. 285A キオクシア: 前日終値9496、始値8900、米ハイテク高 / 前日12.38%上昇、利益確定・過大GU / 9520前日高値付近の売り吸収、メモリ同業一致、VWAP維持 / 初動安値割れ、VWAP回復不能、板薄・スプレッド拡大、同業不一致
4. 5801 古河電工: 前日終値2033、始値1862、光通信関連の資金流入 / 前日11.58%高、テーマ織込み・受注寄与未確認 / 2059前日高値付近の売り吸収、フジクラ等同業一致、VWAP維持 / 初動安値割れ、VWAP回復不能、板薄・スプレッド拡大、同業不一致

{
  "date": "2026-12-01",
  "candidates": [
    {
      "code": "146A",
      "name": "コロンビア・ワークス",
      "category": "Fresh Catalyst",
      "thesis": "経常66.7→75.2億円、販売価格上振れ",
      "risk": "不動産売却の時期偏重・金利・板薄",
      "condition": "初動高値突破、VWAP維持、板厚と不動産同業確認",
      "rank": 1,
      "confidence": "low",
      "upProbability": null,
      "pts": null,
      "institutionalFlow": null,
      "expectationGap": null,
      "rr": null,
      "expectedProfit": null,
      "maximumLoss": null,
      "skip": "初動安値割れ、VWAP回復不能、板薄・スプレッド拡大、同業不一致"
    },
    {
      "code": "2432",
      "name": "DeNA",
      "category": "Fresh Catalyst",
      "thesis": "データホライゾン株売却益約75億円を28年3月期見込み",
      "risk": "一過性・計上時期遠い・既存事業への寄与不明",
      "condition": "TOPIX比強さ、VWAP維持、初動高値突破",
      "rank": 2,
      "confidence": "low",
      "upProbability": null,
      "pts": null,
      "institutionalFlow": null,
      "expectationGap": null,
      "rr": null,
      "expectedProfit": null,
      "maximumLoss": null,
      "skip": "初動安値割れ、VWAP回復不能、板薄・スプレッド拡大、同業不一致"
    },
    {
      "code": "285A",
      "name": "キオクシア",
      "category": "Continuation Momentum",
      "thesis": "前日終値9496、始値8900、米ハイテク高",
      "risk": "前日12.38%上昇、利益確定・過大GU",
      "condition": "9520前日高値付近の売り吸収、メモリ同業一致、VWAP維持",
      "rank": 3,
      "confidence": "low",
      "upProbability": null,
      "pts": null,
      "institutionalFlow": null,
      "expectationGap": null,
      "rr": null,
      "expectedProfit": null,
      "maximumLoss": null,
      "skip": "初動安値割れ、VWAP回復不能、板薄・スプレッド拡大、同業不一致"
    },
    {
      "code": "5801",
      "name": "古河電工",
      "category": "Sector Alignment",
      "thesis": "前日終値2033、始値1862、光通信関連の資金流入",
      "risk": "前日11.58%高、テーマ織込み・受注寄与未確認",
      "condition": "2059前日高値付近の売り吸収、フジクラ等同業一致、VWAP維持",
      "rank": 4,
      "confidence": "low",
      "upProbability": null,
      "pts": null,
      "institutionalFlow": null,
      "expectationGap": null,
      "rr": null,
      "expectedProfit": null,
      "maximumLoss": null,
      "skip": "初動安値割れ、VWAP回復不能、板薄・スプレッド拡大、同業不一致"
    }
  ],
  "rankDelta": [
    {
      "code": "146A",
      "preWarningRank": 3,
      "postWarningRank": 1,
      "rankDelta": 2
    },
    {
      "code": "2432",
      "preWarningRank": 4,
      "postWarningRank": 2,
      "rankDelta": 2
    },
    {
      "code": "285A",
      "preWarningRank": 1,
      "postWarningRank": 3,
      "rankDelta": -2
    },
    {
      "code": "5801",
      "preWarningRank": 2,
      "postWarningRank": 4,
      "rankDelta": -2
    }
  ],
  "warningDecisions": [
    {
      "agentId": 23,
      "status": "accepted",
      "reason": "急騰後利益確定",
      "rankDelta": [
        {
          "code": "146A",
          "preWarningRank": 3,
          "postWarningRank": 1,
          "rankDelta": 2
        },
        {
          "code": "2432",
          "preWarningRank": 4,
          "postWarningRank": 2,
          "rankDelta": 2
        },
        {
          "code": "285A",
          "preWarningRank": 1,
          "postWarningRank": 3,
          "rankDelta": -2
        },
        {
          "code": "5801",
          "preWarningRank": 2,
          "postWarningRank": 4,
          "rankDelta": -2
        }
      ]
    },
    {
      "agentId": 24,
      "status": "conditional",
      "reason": "一過性利益",
      "conditionChanges": "VWAP・相対強度必須"
    },
    {
      "agentId": 29,
      "status": "conditional",
      "reason": "期待差未確認",
      "conditionChanges": "確率保留"
    }
  ],
  "improvements": [
    {
      "improvementId": "EXP-20261102-01",
      "applied": true,
      "affectedCandidates": [
        "146A",
        "2432",
        "285A",
        "5801"
      ],
      "rankDelta": [
        {
          "code": "146A",
          "preWarningRank": 3,
          "postWarningRank": 1,
          "rankDelta": 2
        },
        {
          "code": "2432",
          "preWarningRank": 4,
          "postWarningRank": 2,
          "rankDelta": 2
        },
        {
          "code": "285A",
          "preWarningRank": 1,
          "postWarningRank": 3,
          "rankDelta": -2
        },
        {
          "code": "5801",
          "preWarningRank": 2,
          "postWarningRank": 4,
          "rankDelta": -2
        }
      ],
      "conditionChanges": "急騰銘柄降格",
      "reason": "反対意見→順位変更の帰属記録"
    },
    {
      "improvementId": "EXP-20261102-02",
      "applied": true,
      "affectedCandidates": [
        "146A",
        "2432",
        "285A",
        "5801"
      ],
      "rankDelta": null,
      "conditionChanges": "方向と執行分離",
      "reason": "売買可能性と方向予測の分離"
    },
    {
      "improvementId": "EXP-20261102-03",
      "applied": true,
      "affectedCandidates": [
        "146A",
        "2432",
        "285A",
        "5801"
      ],
      "rankDelta": null,
      "conditionChanges": "古い入力blocked",
      "reason": "入力データ鮮度ゲート"
    }
  ],
  "evidenceGap": [
    "当日7:30原本・テーマsummary・前日close-review・前日HR日次404",
    "一次IR全文・PTS・機関フロー・コンセンサス未確認",
    "寄り後実測なし、全市場網羅未確認",
    "holdings 10/14、performance 10/5、watchlist 10/2 blocked",
    "モデル独立実行・厳密8時固定未証明"
  ],
  "sources": [
    "https://s.kabutan.jp/news/k202611300011/",
    "https://finance.yahoo.co.jp/news/detail/d255c3f2a95707fc5f4c3811966a5c497529b10d",
    "https://s.kabutan.jp/news/n202612010050/",
    "https://fx.minkabu.jp/news/385800",
    "https://shisan-note.org/rising-stocks-20261201/"
  ],
  "priorReview": {
    "backfilled": true,
    "code": "285A",
    "previousClose": 8450,
    "open": 8900,
    "close": 9496,
    "previousCloseToClose": 0.1237869822485207,
    "openToClose": 0.06696629213483152,
    "executionVerdict": "unverified"
  },
  "independentExecutionVerified": false,
  "activitySaveFailure": false
}