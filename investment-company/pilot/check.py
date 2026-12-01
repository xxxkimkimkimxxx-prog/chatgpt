"""Select pilot roles from the roster and validate a completed pilot record."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import tomllib


ROOT = Path(__file__).resolve().parents[2]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def role_name(employee_id):
    return f"investment_{employee_id:02}"


def select_roles(roster):
    employees = {employee["id"]: employee for employee in roster["agents"]}
    require(len(employees) == len(roster["agents"]) == roster["headcount"], "Roster IDs or headcount mismatch")
    assignments = roster["committeeAssignments"]
    benchmark = assignments["investorModelBenchmark"]
    models = [
        employee_id for employee_id in benchmark
        if employees[employee_id]["department"] == "投資家思考モデル研究室"
    ]
    require(len(models) == len(set(models)) == 3, "Expected three independent investor models")
    require(1 in benchmark and {20, 24} <= set(assignments["daytrade"]), "Missing pilot oversight roles")
    require(roster["finalDecisionMaker"] == "user", "Final decision maker must be the user")
    for employee_id in [*models, 20, 24, 1]:
        with (ROOT / ".codex" / "agents" / f"{role_name(employee_id)}.toml").open("rb") as file:
            profile = tomllib.load(file)
        require(profile["name"] == role_name(employee_id), f"Invalid profile name for {employee_id}")
        require(employees[employee_id]["title"] in profile["developer_instructions"], f"Missing roster title for {employee_id}")
        require(profile["features"]["shell_tool"] is False, f"Pilot shell enabled for {employee_id}")
    return {"analysis": models, "risk": [20, 24], "committee": [1]}


def observed_time(value):
    instant = datetime.fromisoformat(value)
    require(instant.utcoffset() == timezone.utc.utcoffset(None), "Observation timestamp must be UTC")
    return instant


def validate(record, stages):
    require(record["schemaVersion"] == 1 and record["caseType"] == "historical_rehearsal", "Expected a version 1 rehearsal")
    require(record["benchmarkEligible"] is False and record["informationCutoff"] is None, "Unverified cutoff")
    decision = record["decision"]
    require(record["orderPlaced"] is False, "A rehearsal must not place orders")
    require(decision["owner"] == "user" and decision["userApproval"] == "pending", "Invalid decision authority")
    runs = record["runs"]
    by_employee = {run["employeeId"]: run for run in runs}
    expected = {employee for group in stages.values() for employee in group}
    require(len(by_employee) == len(runs) and set(by_employee) == expected, "Unexpected roster in run record")
    require(len({run["runId"] for run in runs}) == len(runs), "Duplicate execution ID")
    require(len({run["nativeTask"] for run in runs}) == len(runs), "Expected distinct native tasks")
    require(decision["runId"] == by_employee[1]["runId"], "Decision must point to the chair's report")
    require((ROOT / record["input"]).is_file(), "Missing case input")
    candidates = record["candidateCodes"]
    require(3 <= len(candidates) <= 5 and len(set(candidates)) == len(candidates), "Invalid common candidate set")
    upstream = []
    for phase, employee_ids in stages.items():
        for employee_id in employee_ids:
            run = by_employee[employee_id]
            require(run["caseId"] == record["caseId"] and run["stage"] == phase, "Case or stage mismatch")
            require(run["status"] == "completed" and run["error"] is None, "Incomplete execution")
            require(run["nativeTask"] and run["artifact"] and run["sources"], "Missing evidence")
            require(run["reportsTo"] == ("user" if phase == "committee" else 1), "Report destination mismatch")
            require(record["input"] in run["sources"], "Missing shared case input")
            require(all((ROOT / source).is_file() for source in run["sources"]), "Missing artifact source")
            require(set(run["upstreamRunIds"]) == {prior["runId"] for prior in upstream}, "Unexpected handoff")
            if phase == "analysis":
                require(
                    [assessment["code"] for assessment in run["artifact"]["assessments"]] == candidates,
                    "Model did not cover the common candidates",
                )
            launch = observed_time(run["launchObservedFrom"])
            completed = observed_time(run["completionObservedAt"])
            require(launch <= completed, "Observation order mismatch")
            require(all(observed_time(prior["completionObservedAt"]) <= launch for prior in upstream), "Input arrived after launch")
        upstream.extend(by_employee[employee_id] for employee_id in employee_ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--plan", action="store_true", help="Print employee IDs and Codex role names")
    operation.add_argument("record", nargs="?", type=Path, help="Validate a completed rehearsal JSON")
    args = parser.parse_args()
    try:
        stages = select_roles(read_json(ROOT / "investment-company/organization/agents.json"))
        if args.plan:
            print(json.dumps({stage: [role_name(employee_id) for employee_id in ids] for stage, ids in stages.items()}, indent=2))
        else:
            validate(read_json(args.record), stages)
            print(f"Validated {args.record.name}: {sum(map(len, stages.values()))} completed task records")
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.exit(1, f"Pilot check failed: {error}\n")


if __name__ == "__main__":
    main()
