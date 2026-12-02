"""Build the management dashboard snapshot from repository sources."""

import argparse
from datetime import datetime
import json
from pathlib import Path
from runpy import run_path
import tempfile
import os

from case_records import load_operations
from model_metrics import build_models


COMPANY = Path(__file__).resolve().parents[1]
ROOT = COMPANY.parent
MANAGEMENT_DATA = COMPANY / "management" / "data"
HR_SOURCE = "investment-company/hr/agent-scorecard.json"
HOLDINGS_SOURCE = "stock-dashboard/data/holdings.json"
PERFORMANCE_SOURCE = "stock-dashboard/data/performance-summary.json"
LEGACY_SOURCE = "investment-company/committee/dashboard-latest.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def observation(run):
    for field in ("observedAt", "completionObservedAt", "endedAt", "startedAt", "launchObservedFrom"):
        if run.get(field):
            return run[field]
    return None


def latest_timestamp(values):
    return max(filter(None, values), key=datetime.fromisoformat, default=None)


def build_cases(include_local):
    cases = []
    for path in sorted((COMPANY / "pilot" / "runs").glob("*.json")):
        record = read(path)
        if record["caseType"] != "historical_rehearsal" or record.get("orderPlaced") is not False:
            raise ValueError(f"{path.name}: a public pilot must be a historical rehearsal with no orders")
        source = path.relative_to(ROOT).as_posix()
        runs = record["runs"]
        is_committee = bool(record.get("decision"))
        title = "投資家モデル比較・協働試験" if is_committee else record["outcome"]["topic"]
        cases.append({
            "caseId": record["caseId"],
            "title": title,
            "kind": record["caseType"],
            "status": "completed" if all(run["status"] == "completed" for run in runs) else "error",
            "owner": 1 if is_committee else "case_owner",
            "updatedAt": latest_timestamp(map(observation, runs)),
            "source": source,
            "decision": record.get("decision"),
            "outcome": record.get("outcome"),
            "review": None,
            "runs": runs,
            **({"staffing": record["staffing"]} if "staffing" in record else {}),
        })
    if include_local:
        cases.extend(load_operations(COMPANY))
    ids = [case["caseId"] for case in cases]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate case ID in the dashboard")
    return sorted(cases, key=lambda case: datetime.fromisoformat(case["updatedAt"]), reverse=True)


def build_hr(staff, employees, cases):
    scorecard = read(ROOT / HR_SOURCE)
    improvements = read(COMPANY / "hr" / "process-improvements" / "current.json")
    rows = []
    for employee in staff["catalog"](employees):
        employee_id = employee["id"]
        base = employee["evaluation"]["scorecard"] or {}
        history = employee["evaluation"]["weeklyHistory"]
        observations = []
        for case in cases:
            review = case.get("review") or {}
            for entry in review.get("evaluations", []):
                if entry["employeeId"] == employee_id:
                    observation_entry = {
                        "caseId": case["caseId"], "asOf": review.get("asOf"),
                        "runId": entry["runId"], "findings": entry["findings"],
                        "improvementAction": entry.get("improvementAction"),
                    }
                    if entry.get("decisionEffect") is not None:
                        observation_entry["decisionEffect"] = entry["decisionEffect"]
                    observations.append(observation_entry)
        rows.append({
            "id": employee_id,
            **{key: base.get(key) for key in (
                "score", "grade", "formalGrade", "status", "improvementAction",
                "recommendedAction", "evidenceCount", "opportunityCount",
            )},
            "weeklyHistory": [{
                "week": entry["week"], "source": entry["source"],
                "score": entry["result"].get("score"), "grade": entry["result"].get("grade"),
            } for entry in history],
            "observations": observations,
        })
    proposals = []
    reviews = sorted((COMPANY / "hr" / "weekly").glob("*-W*.json"), reverse=True)
    for path in reviews:
        options = read(path).get("organizationalOptions")
        if options:
            proposals = [{**option, "source": path.relative_to(ROOT).as_posix()} for option in options]
            break
    return {
        "asOf": scorecard["asOf"],
        "formalGradesAssigned": scorecard["formalGradesAssigned"],
        "source": HR_SOURCE,
        "employees": rows,
        "improvements": [{
            "id": trial["improvementId"], "title": trial["title"], "status": trial["status"],
            "owners": trial["ownerAgents"], "change": trial["change"],
            "evidence": trial["evidence"], "successMetric": trial["successMetric"],
            "source": "investment-company/hr/process-improvements/current.json",
        } for trial in improvements["activeTrials"]],
        "proposals": proposals,
        "training": [],
    }


def build_portfolio():
    holdings, performance = read(ROOT / HOLDINGS_SOURCE), read(ROOT / PERFORMANCE_SOURCE)
    goal = performance.get("threeMonthGoal") or {}
    return {
        "positionAsOf": holdings.get("positionAsOf") or holdings.get("asOf"),
        "performanceAsOf": performance.get("asOf"),
        "unrealizedAsOf": holdings.get("brokerReportedPortfolioUnrealizedPnlAsOf"),
        "positionCount": len(holdings["positions"]) if "positions" in holdings else None,
        "realizedKnown": performance.get("confirmedCumulativeRealizedPnlKnownSinceAug1"),
        "unrealized": holdings.get("brokerReportedPortfolioUnrealizedPnl"),
        "goal": {key: goal.get(key) for key in ("startDate", "targetDate", "targetRealizedPnl", "progressPctConfirmedKnown")},
        "source": PERFORMANCE_SOURCE,
        "holdingsSource": HOLDINGS_SOURCE,
    }


def build_committee():
    legacy = read(ROOT / LEGACY_SOURCE)
    daily_source = "stock-dashboard/data/daytrade-latest.json"
    day = read(ROOT / daily_source)
    return {
        "asOf": legacy["asOf"],
        "status": legacy["status"],
        "source": LEGACY_SOURCE,
        "committees": {
            name: {key: value.get(key) for key in ("title", "asOf", "conclusion", "execution", "gates")}
            for name, value in legacy["committees"].items()
        },
        "latestDaytrade": {
            "date": day.get("date"), "status": day.get("status"),
            "evidenceGap": day.get("evidenceGap"), "source": daily_source,
        },
    }


def summarize(employees, cases, hr):
    latest = {}
    for case in cases:
        for run in case["runs"]:
            timestamp = observation(run)
            if not timestamp:
                continue
            employee_id = run["employeeId"]
            instant = datetime.fromisoformat(timestamp)
            if employee_id not in latest or latest[employee_id][0] <= instant:
                latest[employee_id] = instant, run["status"]
    counts = dict.fromkeys(("running", "waiting", "completed", "error", "unobserved"), 0)
    statuses = {}
    for employee_id in employees:
        status = latest[employee_id][1] if employee_id in latest else "unobserved"
        if status not in counts:
            raise ValueError(f"Unsupported run status: {status}")
        statuses[employee_id] = status
        counts[status] += 1
    scores = [row["score"] for row in hr["employees"] if row["score"] is not None]
    return {
        "agentStatus": counts,
        "statuses": statuses,
        "activeCases": sum(case["status"] == "running" for case in cases),
        "hrAverage": round(sum(scores) / len(scores), 1) if scores else None,
        "hrScoredCount": len(scores),
    }


def build_snapshot(include_local=False):
    staff = run_path(str(COMPANY / "organization" / "staff.py"))
    employees, _ = staff["load_organization"]()
    assignments = staff["assignment_options"](read(COMPANY / "organization" / "case-teams.json"))
    roster = read(COMPANY / "organization" / "agents.json")
    cases = build_cases(include_local)
    hr = build_hr(staff, employees, cases)
    committee = build_committee()
    portfolio = build_portfolio()
    models = build_models(COMPANY, include_local=include_local)
    risks = [
        {
            "title": "保有と確定損益の基準日",
            "detail": "保有スナップショットと確認済み実現損益の対象時点が異なります。最新の口座状態には原本の確認が必要です。",
            "source": HOLDINGS_SOURCE,
        },
    ]
    if models["excluded"]:
        risks.append({
            "title": "投資家モデルの比較に必要な証拠",
            "detail": f"{len(models['excluded'])}日分を集計から除外。予測の事前固定、独立実行と検証済み株価を確認してください。",
            "source": "investment-company/investor-models/methodology.md",
        })
    for gap in (committee["latestDaytrade"]["evidenceGap"] or [])[:2]:
        risks.append({"title": "既存デイトレ資料の欠損", "detail": gap, "source": committee["latestDaytrade"]["source"]})
    return {
        "schemaVersion": 1, "scope": "local" if include_local else "repository",
        "updatedAt": latest_timestamp(case["updatedAt"] for case in cases),
        "organization": {
            "headcount": roster["headcount"], "departments": roster["departments"],
            "agents": [{
                **{key: employee[key] for key in ("id", "title", "department", "mission", "specialty", "artifact", "kpis", "inputs")},
                "codexRole": employee["codexRole"],
                "assignmentOptions": assignments.get(employee["id"], []),
            } for employee in employees.values()],
        },
        "cases": cases,
        "metrics": summarize(employees, cases, hr),
        "portfolio": portfolio, "hr": hr, "models": models, "committee": committee, "risks": risks,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-local", action="store_true", help="Use local operation records and write a gitignored snapshot")
    parser.add_argument("--check", action="store_true", help="Compare the saved snapshot with its sources")
    args = parser.parse_args()
    path = MANAGEMENT_DATA / ("snapshot.local.json" if args.include_local else "snapshot.json")
    try:
        payload = json.dumps(build_snapshot(args.include_local), ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        if args.check:
            if path.read_text(encoding="utf-8") != payload:
                parser.exit(1, f"Outdated snapshot: {path.name}\n")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False) as pending:
                temp = Path(pending.name)
                try:
                    pending.write(payload)
                    pending.flush()
                    os.replace(temp, path)
                finally:
                    temp.unlink(missing_ok=True)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Dashboard snapshot: {error}\n")
    print(f"{'Verified' if args.check else 'Wrote'} {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
