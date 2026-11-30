"""Build a model comparison from locked predictions and sourced market results.

Trading metrics cover only dates with verified cash-equity simulations for all
three models under the same protocol. Return is compounded from daily net
portfolio returns, with unallocated capital in cash. Drawdown uses the daily
equity curve. Sharpe uses the sample deviation of those daily returns, zero
risk-free rate and 252 trading days. Expectancy is mean net return per trade.
Reproducibility measures execution classifications agreed with an independently
verified replay across the common candidate set. All rates are fractions.
"""

from datetime import date, datetime, time, timedelta, timezone
import json
import math
from pathlib import Path
from statistics import mean, stdev


JST = timezone(timedelta(hours=9))
MODEL_IDS = {35, 36, 37}
SIMULATION_PROTOCOL = "locked-daytrade-v1"


def read_json(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("JSONのルートがオブジェクトではありません")
    return data


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def documented(value):
    return isinstance(value, str) and bool(value.strip())


def timestamp(value):
    if not documented(value):
        return None
    try:
        instant = datetime.fromisoformat(value.removesuffix(" JST") + "+09:00" if value.endswith(" JST") else value)
    except ValueError:
        return None
    return instant.astimezone(JST) if instant.utcoffset() is not None else None


def indexed(rows, field, expected, reason):
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError(reason)
    ids = [row.get(field) for row in rows]
    if any(type(value) not in (str, int) for value in ids):
        raise ValueError(reason)
    if set(ids) != expected or len(ids) != len(expected):
        raise ValueError(reason)
    return dict(zip(ids, rows))


def sourced_return(row):
    if not isinstance(row, dict) or not documented(row.get("source")):
        raise ValueError("始値・終値の出典が不足")
    opened, closed = row.get("open"), row.get("close")
    if not all(number(price) and price > 0 for price in (opened, closed)):
        raise ValueError("検証済み始値・終値が不足")
    change = (closed - opened) / opened
    if not math.isfinite(change):
        raise ValueError("変動率が無効")
    return change


def verified_predictions(prediction, result, day):
    for record, label in ((prediction, "予測"), (result, "結果")):
        if record.get("date") != day.isoformat():
            raise ValueError(f"{label}の日付が不一致")
        if record.get("benchmarkEligible") is not True:
            raise ValueError(f"{label}がベンチマーク対象外")
        if record.get("independentExecutionVerified") is not True:
            raise ValueError(f"{label}の独立実行が未確認")
        if record.get("backfilled") is True:
            raise ValueError(f"{label}は事後復元")
    lock = timestamp(prediction.get("predictionLockedAt"))
    cutoff = timestamp(prediction.get("informationCutoff"))
    if (not lock or lock != timestamp(result.get("predictionLockedAt"))
            or lock.date() != day or lock.time() >= time(9)):
        raise ValueError("同日寄り前の予測固定時刻が未確認または不一致")
    if not cutoff or cutoff.date() != day or cutoff > lock or cutoff.time() > time(8):
        raise ValueError("8:00 JST以前の情報締切が未確認または不一致")
    codes = prediction.get("commonCandidateSet")
    if (not isinstance(codes, list) or not 3 <= len(codes) <= 5
            or not all(documented(code) for code in codes) or len(set(codes)) != len(codes)):
        raise ValueError("3〜5件の共通候補が未確認")
    common_codes = set(codes)
    models = indexed(prediction.get("modelPredictions"), "agentId", MODEL_IDS, "3モデルの独立予測が不足")
    outcomes = indexed(result.get("models"), "agentId", MODEL_IDS, "3モデルの照合結果が不足")
    by_model = {}
    for model_id, row in models.items():
        calls = indexed(row.get("predictions"), "code", common_codes, "モデル間で共通候補が不一致")
        for call in calls.values():
            if (call.get("direction") not in ("UP", "DOWN", "ABSTAIN")
                    or call.get("relative") not in ("OUTPERFORM", "UNDERPERFORM", "ABSTAIN")):
                raise ValueError("予測の方向または対TOPIX判定が無効")
        by_model[model_id] = calls
    return common_codes, by_model, outcomes


def verify_market(market, day, codes):
    if market.get("date") != day.isoformat() or market.get("verifiedOHLC") != len(codes):
        raise ValueError("当日の全候補の実測が未確認")
    candidates = indexed(market.get("candidates"), "code", codes, "実測と予測の共通候補が不一致")
    topix = market.get("topix")
    if not isinstance(topix, dict) or topix.get("verified") is not True:
        raise ValueError("当日のTOPIX始値・終値が未確認")
    return {code: sourced_return(row) for code, row in candidates.items()}, sourced_return(topix)


def matching_calls(calls, changes, field, above, below, benchmark=0):
    hits = []
    for code, call in calls.items():
        change = changes[code] - benchmark
        if abs(change) < 0.005 and not math.isclose(abs(change), 0.005, rel_tol=0, abs_tol=1e-12):
            continue
        if call[field] != "ABSTAIN":
            hits.append(call[field] == (above if change > 0 else below))
    return hits


def trading_time(instant, day):
    return instant and instant.date() == day and (
        time(9) <= instant.time() <= time(11, 30) or time(12, 30) <= instant.time() <= time(15, 30)
    )


def verified_trade(trade, day, calls):
    if not isinstance(trade, dict) or trade.get("executionVerified") is not True or not documented(trade.get("source")):
        raise ValueError("仮想取引の執行根拠が不足")
    if trade.get("side", "LONG") != "LONG":
        raise ValueError("仮想取引は現物買いの共通ルールに限定")
    code = trade.get("code")
    call = calls.get(code) if isinstance(code, str) else None
    if not call or call.get("tradeability") not in ("TRADEABLE", "WATCH"):
        raise ValueError("事前の執行判断に基づかない仮想取引")
    if not all(documented(call.get(key)) for key in ("entryCondition", "takeProfitCondition", "stopCondition")):
        raise ValueError("事前のエントリー・利確・損切り条件が不足")
    entered, exited = timestamp(trade.get("entryAt")), timestamp(trade.get("exitAt"))
    if not trading_time(entered, day) or not trading_time(exited, day) or entered >= exited:
        raise ValueError("仮想取引の約定時点が無効")
    entry, exit_, weight, cost = (trade.get(key) for key in ("entryPrice", "exitPrice", "capitalWeight", "costBps"))
    if not all(number(value) for value in (entry, exit_, weight, cost)):
        raise ValueError("仮想取引の価格・ウェイト・コストが不足")
    if min(entry, exit_, weight) <= 0 or weight > 1 or cost < 0:
        raise ValueError("仮想取引の価格・ウェイト・コストが無効")
    net = (exit_ - entry) / entry - cost / 10000
    if not math.isfinite(net) or net <= -1:
        raise ValueError("仮想取引損益が無効")
    return code, weight, net


def replay_agreement(replay, codes, executed):
    if not isinstance(replay, dict) or replay.get("verified") is not True or not documented(replay.get("source")):
        return None
    replayed = replay.get("executedCodes")
    if not isinstance(replayed, list) or any(not isinstance(code, str) or code not in codes for code in replayed):
        return None
    replayed_codes = set(replayed)
    if len(replayed) != len(replayed_codes):
        return None
    return [((code in replayed_codes) == (code in executed)) for code in codes]


def verified_simulation(prediction, result, outcomes, model_calls, codes, day):
    if any(record.get("simulationProtocol") != SIMULATION_PROTOCOL for record in (prediction, result)):
        raise ValueError("共通の事前仮想取引ルールが未確認")
    simulations = {}
    for model_id, outcome in outcomes.items():
        row = outcome.get("simulation")
        if not isinstance(row, dict) or row.get("verified") is not True or not documented(row.get("source")):
            raise ValueError("全3モデルの仮想取引検証が未完了")
        trades = row.get("trades")
        if not isinstance(trades, list):
            raise ValueError("仮想取引または現金日の記録が不足")
        verified = [verified_trade(trade, day, model_calls[model_id]) for trade in trades]
        executed = {code for code, _, _ in verified}
        if len(executed) != len(verified) or math.fsum(weight for _, weight, _ in verified) > 1 + 1e-12:
            raise ValueError("重複した仮想取引または総ウェイト超過")
        simulations[model_id] = {
            "dayReturn": math.fsum(weight * net for _, weight, net in verified),
            "trades": [net for _, _, net in verified],
            "replay": replay_agreement(row.get("replay"), codes, executed),
        }
    if any(item["replay"] is None for item in simulations.values()):
        for item in simulations.values():
            item["replay"] = None
    return simulations


def ratio(hits):
    return sum(hits) / len(hits) if hits else None


def summarize(rows):
    direction = [hit for row in rows for hit in row["direction"]]
    relative = [hit for row in rows for hit in row["relative"]]
    simulated = [row["simulation"] for row in rows if row["simulation"] is not None]
    daily = [row["dayReturn"] for row in simulated]
    trades = [net for row in simulated for net in row["trades"]]
    replay = [hit for row in simulated if row["replay"] is not None for hit in row["replay"]]
    equity = peak = 1.0
    drawdown = 0.0
    for daily_return in daily:
        equity *= 1 + daily_return
        peak = max(peak, equity)
        drawdown = max(drawdown, (peak - equity) / peak)
    deviation = stdev(daily) if len(daily) >= 2 else 0
    return {
        "directionCalls": len(direction), "directionHits": sum(direction), "directionHitRate": ratio(direction),
        "relativeCalls": len(relative), "relativeHits": sum(relative), "relativeHitRate": ratio(relative),
        "cumulativeReturn": equity - 1 if simulated else None,
        "winRate": ratio([net > 0 for net in trades]),
        "sharpe": mean(daily) / deviation * math.sqrt(252) if deviation > 0 else None,
        "maxDrawdown": drawdown if simulated else None,
        "expectancy": mean(trades) if trades else None,
        "reproducibility": ratio(replay),
        "replayChecks": len(replay),
        "simulationDays": len(simulated),
        "tradeCount": len(trades),
    }


def split_periods(rows, period):
    groups = {}
    for day, row in rows:
        groups.setdefault(period(day), []).append(row)
    return [{"period": key, **summarize(group)} for key, group in groups.items()]


def weekly_key(day):
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02}"


def build_models(company: Path, *, include_local=False) -> dict:
    root = company / "investor-models"
    scorecard = read_json(root / "scorecard.json")
    roster = indexed(scorecard.get("models"), "agentId", MODEL_IDS, "モデルのスコアカードが無効")
    predictions = {path.stem: path for path in (root / "predictions").glob("????-??-??.json")}
    results = {path.stem: path for path in (root / "results").glob("????-??-??.json")}
    local_results = {}
    if include_local:
        local = company / "operations" / "benchmarks"
        for path in (local / "predictions").glob("????-??-??.json"):
            predictions[path.stem] = path
            results.pop(path.stem, None)
        local_results = {path.stem: path for path in (local / "results").glob("????-??-??.json")}
        results.update(local_results)
    model_rows = {model_id: [] for model_id in roster}
    excluded, simulation_excluded = [], []
    eligible_days = 0
    dates = sorted(predictions.keys() | results.keys())
    for label in dates:
        try:
            day = date.fromisoformat(label)
            if label not in predictions or label not in results:
                raise ValueError("同日の予測と結果の組が不足")
            prediction = read_json(predictions[label])
            result = read_json(results[label])
            codes, calls, outcomes = verified_predictions(prediction, result, day)
            if label in local_results:
                market = result.get("marketEvidence") or {}
            else:
                evidence = company / "market-intelligence" / f"{label}-close-review.json"
                if not evidence.is_file():
                    raise ValueError("当日の引け後実測資料が不足")
                market = read_json(evidence)
            changes, topix = verify_market(market, day, codes)
        except OSError:
            excluded.append({"date": label, "reason": "予測・結果・実測の読み込みに失敗"})
            continue
        except ValueError as error:
            excluded.append({"date": label, "reason": str(error)})
            continue
        eligible_days += 1
        try:
            simulations = verified_simulation(prediction, result, outcomes, calls, codes, day)
        except ValueError as error:
            simulations = {}
            simulation_excluded.append({"date": label, "reason": str(error)})
        for model_id, model_calls in calls.items():
            model_rows[model_id].append((day, {
                "direction": matching_calls(model_calls, changes, "direction", "UP", "DOWN"),
                "relative": matching_calls(model_calls, changes, "relative", "OUTPERFORM", "UNDERPERFORM", topix),
                "simulation": simulations.get(model_id),
            }))
    return {
        "asOf": dates[-1] if dates else scorecard.get("asOf"),
        "source": "investment-company/investor-models/methodology.md",
        "eligibleDays": eligible_days,
        "simulationDays": eligible_days - len(simulation_excluded),
        "excluded": excluded,
        "simulationExcluded": simulation_excluded,
        "models": [
            {
                "id": model_id, "title": row["title"],
                **summarize([result for _, result in model_rows[model_id]]),
                "weekly": split_periods(model_rows[model_id], weekly_key),
                "monthly": split_periods(model_rows[model_id], lambda day: day.strftime("%Y-%m")),
            }
            for model_id, row in roster.items()
        ],
    }
