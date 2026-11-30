"""Freeze prospective model predictions and archive verified market comparisons."""

import argparse
from datetime import date, datetime, time
import json
from pathlib import Path
from runpy import run_path

from case_records import COMPANY, archive, latest_case, require
from model_metrics import (
    JST, MODEL_IDS, SIMULATION_PROTOCOL, documented, indexed, read_json,
    timestamp, verified_predictions, verified_simulation, verify_market,
)


def verify_traces(case, directory):
    directory = directory.resolve(strict=True)
    require(directory.is_dir() and not directory.is_relative_to(COMPANY.parent)
            and directory.stat().st_mode & 0o077 == 0,
            "Use the original private CLI run directory outside the repository")
    read_events = run_path(str(COMPANY / "operations" / "run-case.py"))["run_event_evidence"]
    models = {run["employeeId"]: run for run in case["runs"] if run["employeeId"] in MODEL_IDS}
    for employee_id, run in models.items():
        role = f"investment_{employee_id:02}"
        trace = directory / f"employee-{employee_id:02}.jsonl"
        child, proof, body = read_events(trace, f"CASE_TASK={case['caseId']}:{role}", role)
        require(child == run["nativeTask"] and proof == run.get("nativeEvidence")
                and body == run["artifact"]["summary"], "The forecast does not match the original native trace")


def freeze(case, now):
    now = now.astimezone(JST)
    day = now.date()
    cutoff = timestamp(case.get("informationCutoff"))
    require(case["kind"] == "operational" and case["caseType"] == "investorModelBenchmark", "Requires an operational model benchmark")
    require(cutoff and cutoff.date() == day and cutoff.time() <= time(8) and cutoff <= now and now.time() < time(9),
            "Only same-day forecasts with a cutoff by 08:00 can be frozen before 09:00 JST")
    models = {}
    for run in case["runs"]:
        if run["employeeId"] in MODEL_IDS:
            models[run["employeeId"]] = run
    require(models.keys() == MODEL_IDS, "All three separate investor models are required")
    native_ids, parent_ids = set(), set()
    predictions = []
    for employee_id, run in sorted(models.items()):
        end = timestamp(run.get("completionObservedAt") or run.get("endedAt"))
        proof = run.get("nativeEvidence") or {}
        require(run["status"] == "completed" and not run["upstreamRunIds"] and end and cutoff <= end <= now
                and proof.get("spawnEventLine") and proof.get("completionEventLine"),
                "Each model needs a completed independent native trace before the forecast lock")
        native_ids.add(run["nativeTask"])
        parent_ids.add(proof["parentThreadId"])
        row = json.loads(run["artifact"]["summary"])
        require(isinstance(row, dict) and row.get("agentId") == employee_id, "Invalid model identity in forecast")
        require(all(row.get(key) is None or row[key] in case["candidateCodes"] for key in ("topPick", "avoidPick")),
                "Forecast choices must use the common candidates")
        for call in row["predictions"]:
            require(call.get("tradeability") in {"TRADEABLE", "WATCH", "NO_TRADE"}
                    and call.get("confidence") in {"low", "medium", "high"}
                    and documented(call.get("thesis")) and documented(call.get("invalidation"))
                    and isinstance(call.get("reasonTags"), list)
                    and all(key in call for key in ("entryCondition", "takeProfitCondition", "stopCondition")),
                    "Forecast needs rationale, confidence and execution conditions")
        predictions.append(row)
    require(len(native_ids) == len(parent_ids) == len(MODEL_IDS), "Model native threads must be distinct")
    packet = {
        "date": day.isoformat(), "caseId": case["caseId"],
        "predictionLockedAt": now.isoformat(), "informationCutoff": cutoff.isoformat(),
        "benchmarkEligible": True, "independentExecutionVerified": True, "backfilled": False,
        "simulationProtocol": SIMULATION_PROTOCOL,
        "commonCandidateSet": case["candidateCodes"], "modelPredictions": predictions,
    }
    # Reuse the same coverage, direction and timestamp rules used at comparison.
    verified_predictions(packet, {**packet, "models": [{"agentId": id} for id in MODEL_IDS]}, day)
    return packet


def reconcile(prediction, submitted, now):
    now = now.astimezone(JST)
    day = date.fromisoformat(prediction["date"])
    require(now.date() > day or (now.date() == day and now.time() >= time(15, 30)), "Wait until the trading session has closed")
    rows = indexed(submitted["models"], "agentId", MODEL_IDS, "Expected all three model outcomes")
    result = {
        "date": day.isoformat(), "caseId": prediction["caseId"],
        "predictionLockedAt": prediction["predictionLockedAt"], "asOf": now.isoformat(),
        "benchmarkEligible": True, "independentExecutionVerified": True, "backfilled": False,
        "simulationProtocol": prediction["simulationProtocol"],
        "models": list(rows.values()), "marketEvidence": submitted["marketEvidence"],
    }
    codes, calls, outcomes = verified_predictions(prediction, result, day)
    verify_market(result["marketEvidence"], day, codes)
    if any("simulation" in row for row in rows.values()):
        verified_simulation(prediction, result, outcomes, calls, codes, day)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    lock = commands.add_parser("lock")
    lock.add_argument("case_id")
    lock.add_argument("--logs", required=True, type=Path, help="Original private run directory containing the JSONL logs")
    result = commands.add_parser("reconcile")
    result.add_argument("date", type=date.fromisoformat)
    result.add_argument("packet", type=Path)
    args = parser.parse_args()
    root = COMPANY / "operations" / "benchmarks"
    now = datetime.now(JST)
    try:
        if args.command == "lock":
            case, _ = latest_case(COMPANY, args.case_id)
            verify_traces(case, args.logs)
            now = datetime.now(JST)
            record = freeze(case, now)
            category = "predictions"
        else:
            prediction = read_json(root / "predictions" / f"{args.date.isoformat()}.json")
            record = reconcile(prediction, read_json(args.packet), now)
            category = "results"
        path = root / category / f"{record['date']}.json"
        archive(path, record)
        print(f"Wrote {path.relative_to(COMPANY)}")
    except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(1, f"Benchmark: {error}\n")


if __name__ == "__main__":
    main()
