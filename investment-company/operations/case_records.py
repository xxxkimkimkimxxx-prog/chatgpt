"""Archive observed Codex cases and independently record user decisions and reviews."""

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import tempfile
from urllib.parse import urlsplit


COMPANY = Path(__file__).resolve().parents[1]
CASE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
RUN_STATES = {"waiting", "running", "completed", "error"}
EVALUATION_POLICY = "investment-company/hr/evaluation-policy.md"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require_text(value, field):
    require(isinstance(value, str) and value.strip(), f"{field} must be nonempty text")


def timestamp(value):
    if value is None:
        return None
    require_text(value, "Timestamp")
    parsed = datetime.fromisoformat(value)
    require(parsed.utcoffset() is not None, f"Timestamp needs a time zone: {value}")
    return parsed.astimezone(timezone.utc)


def iso(value):
    return value.isoformat().replace("+00:00", "Z") if value is not None else None


def source_ref(company, value):
    require_text(value, "Source")
    if value.startswith("https://"):
        url = urlsplit(value)
        require(url.hostname and not url.username and not url.password, f"Invalid public source URL: {value}")
        return
    path = PurePosixPath(value)
    require(
        path.parts and path.parts[0] in {"investment-company", "stock-dashboard"}
        and ".." not in path.parts and "\\" not in value
        and (company.parent / path).is_file(),
        f"Invalid repository source: {value}",
    )


def source_refs(company, values, *, required=True):
    require(isinstance(values, list) and (values or not required), "Expected source references")
    for value in values:
        source_ref(company, value)
    return values


def artifact_present(value):
    return isinstance(value, (dict, list, str)) and bool(value)


def native_evidence(value, native_task):
    if value is None:
        return None
    require(isinstance(value, dict), "nativeEvidence must be an object")
    evidence = {field: value.get(field) for field in ("parentThreadId", "spawnEventLine", "completionEventLine")}
    parent, spawn, completion = evidence.values()
    if parent is not None:
        require_text(parent, "Native evidence parentThreadId")
    require(all(line is None or (type(line) is int and line > 0) for line in (spawn, completion)), "Native evidence line numbers must be positive integers")
    require(spawn is None or completion is None or spawn <= completion, "Native evidence lines are out of order")
    verified = value.get("customRoleVerified", False)
    require(type(verified) is bool, "nativeEvidence.customRoleVerified must be a boolean")
    require(native_task is not None or (spawn is None and completion is None and not verified), "Worker evidence requires a native task")
    return {**evidence, "customRoleVerified": verified}


def normalize_run(company, row, plan_task, stage):
    run_id = row["runId"]
    require_text(run_id, "runId")
    require_text(row["assignedTask"], f"{run_id} assignedTask")
    require(row["stage"] == stage and row["reportsTo"] == plan_task["reportsTo"], f"{run_id} differs from its assigned stage or report route")
    state = row["status"]
    require(state in RUN_STATES, f"{run_id} has an unknown state")
    native_task, artifact, error = (row.get(field) for field in ("nativeTask", "artifact", "error"))
    launch_failure = row.get("launchFailure", False)
    require(type(launch_failure) is bool, f"{run_id} has an invalid launchFailure flag")
    if launch_failure:
        require(state == "error" and native_task is None and artifact is None, f"{run_id} launch failure has unexpected execution evidence")
    elif state != "waiting":
        require_text(native_task, f"{run_id} nativeTask")
    else:
        require(native_task is None, f"{run_id} waiting state has a native task")
    if state == "error":
        require(artifact_present(error), f"{run_id} requires error evidence")
    else:
        require(error is None, f"{run_id} contains unexpected error evidence")
    if state == "completed":
        require(artifact_present(artifact), f"{run_id} requires a submitted artifact")
    sources = source_refs(company, row.get("sources", []), required=state == "completed")
    refs = row["upstreamRunIds"]
    require(isinstance(refs, list) and all(isinstance(ref, str) and ref for ref in refs) and len(refs) == len(set(refs)), f"{run_id} has invalid handoff IDs")

    observed_at = timestamp(row.get("observedAt"))
    started, ended, launch, completion = (
        timestamp(row.get(field))
        for field in ("startedAt", "endedAt", "launchObservedFrom", "completionObservedAt")
    )
    start_bound, end_bound = started or launch, ended or completion
    if launch_failure:
        require(started is None and ended is None and launch is not None and completion is not None, f"{run_id} launch failure requires observation bounds without execution timestamps")
    require(started is None or launch is None or launch <= started, f"{run_id} start precedes its launch observation")
    require(ended is None or completion is None or ended <= completion, f"{run_id} end follows its completion observation")
    if state == "waiting":
        require(start_bound is None and end_bound is None and observed_at is not None, f"{run_id} waiting state needs an observation and no run times")
    elif state == "running":
        require(start_bound is not None and end_bound is None and observed_at is not None, f"{run_id} running state needs a start and observation")
    else:
        require(start_bound is not None and end_bound is not None and start_bound <= end_bound, f"{run_id} terminal state needs ordered start and end times")
    latest = max(value for value in (observed_at, started, ended, launch, completion) if value is not None)
    require(observed_at is None or observed_at == latest, f"{run_id} observation predates its execution evidence")
    retry = row.get("retryOf")
    if retry is not None:
        require_text(retry, f"{run_id} retryOf")
    return {
        "runId": run_id, "employeeId": row["employeeId"], "nativeTask": native_task,
        "stage": stage, "status": state, "assignedTask": row["assignedTask"],
        "artifact": artifact, "error": error, "reportsTo": row["reportsTo"], "upstreamRunIds": refs,
        "startedAt": iso(started), "endedAt": iso(ended), "launchObservedFrom": iso(launch),
        "completionObservedAt": iso(completion), "observedAt": iso(latest), "retryOf": retry, "sources": sources,
        "launchFailure": launch_failure, "nativeEvidence": native_evidence(row.get("nativeEvidence"), native_task),
    }


def case_plan(company, case_type, focus, required_work=None):
    organization = company / "organization"
    staff = runpy.run_path(str(organization / "staff.py"))
    employees, committees = staff["load_organization"]()
    teams = read_json(organization / "case-teams.json")
    return staff["select_plan"](employees, committees, teams, case_type, focus=focus, required_work=required_work)


def run_start(run):
    return timestamp(run["startedAt"] or run["launchObservedFrom"])


def run_completion(run):
    return timestamp(run["completionObservedAt"] or run["endedAt"])


def normalize_record(company, packet, *, plan=None):
    case_id = packet["caseId"]
    require(isinstance(case_id, str) and CASE_ID.fullmatch(case_id), "Invalid caseId")
    require(packet.get("schemaVersion") == 1, "Expected case schema version 1")
    require(packet["kind"] in {"operational", "historical_rehearsal"}, "Invalid case kind")
    require(packet["orderPlaced"] is False, "Operational records never place stock orders")
    require_text(packet["title"], "title")
    require_text(packet["owner"], "owner")
    source_ref(company, packet["source"])
    case_type, focus = packet["caseType"], packet.get("focus")
    required_work = packet.get("requiredWork")
    if plan is None:
        plan = case_plan(company, case_type, focus, required_work)
    require(case_type == plan["caseType"] and (focus is None or focus == plan["focus"])
            and required_work == plan.get("requiredWork"), "A recorded assignment cannot change")
    assignments = {
        task["employeeId"]: (task, phase["stage"], set(phase["dependsOnEmployees"]))
        for phase in plan["stages"]
        for task in phase["tasks"]
    }
    cutoff = timestamp(packet.get("informationCutoff"))
    runs, by_id, latest_run, native_tasks = [], {}, {}, set()
    require(isinstance(packet["runs"], list) and packet["runs"], "At least one observed run is required")
    for row in packet["runs"]:
        employee_id = row["employeeId"]
        require(type(employee_id) is int and employee_id in assignments, f"No case assignment for employee {employee_id}")
        task, stage, required = assignments[employee_id]
        run = normalize_run(company, row, task, stage)
        run_id, native = run["runId"], run["nativeTask"]
        require(run_id not in by_id, f"Duplicate runId: {run_id}")
        require(native is None or native not in native_tasks, f"Reused native task: {native}")
        previous = latest_run.get(employee_id)
        if previous is not None:
            require(previous["status"] == "error" and previous["runId"] == run["retryOf"], f"{run_id} must retry the last failed attempt for its employee")
            require(run_completion(previous) <= (run_start(run) or timestamp(run["observedAt"])), f"{run_id} retry precedes failure evidence")
        else:
            require(run["retryOf"] is None, f"{run_id} has no previous failed attempt")

        if run["status"] == "waiting":
            require(not run["upstreamRunIds"], f"{run_id} waiting state cannot claim a completed handoff")
        else:
            require(all(ref in by_id for ref in run["upstreamRunIds"]), f"{run_id} references a missing or late handoff")
            predecessors = [by_id[ref] for ref in run["upstreamRunIds"]]
            require(len(predecessors) == len(required) and {prior["employeeId"] for prior in predecessors} == required, f"{run_id} has an incorrect set of upstream employees")
            require(all(prior["status"] == "completed" and run_completion(prior) <= run_start(run) for prior in predecessors), f"{run_id} started before its upstream evidence was complete")
            require(cutoff is None or cutoff <= run_start(run), f"{run_id} precedes its case information cutoff")
        runs.append(run)
        by_id[run_id] = run
        latest_run[employee_id] = run
        if native is not None:
            native_tasks.add(native)

    states = {run["status"] for run in latest_run.values()}
    if states == {"completed"} and latest_run.keys() == assignments.keys():
        status = "completed"
    elif "running" in states:
        status = "running"
    elif "error" in states:
        status = "error"
    elif "waiting" in states:
        status = "waiting"
    else:
        status = "partial"
    proposal = packet.get("decision")
    if proposal is not None:
        chair = latest_run.get(1)
        require(status == "completed" and chair and proposal.get("runId") == chair["runId"], "Decision requires the completed chair run")
        require(proposal.get("owner") == "user" and proposal.get("userApproval") == "pending", "The original decision must remain pending user approval")
        require_text(proposal["recommendation"], "decision.recommendation")
    runtime = packet.get("runtime", {})
    require(isinstance(runtime, dict) and runtime.get("provider") == "Codex", "Case requires its Codex runtime provenance")
    return {
        "schemaVersion": 1, "caseId": case_id, "title": packet["title"], "kind": packet["kind"],
        "caseType": case_type, "focus": plan["focus"], "owner": packet["owner"], "source": packet["source"],
        "informationCutoff": iso(cutoff), "status": status,
        "updatedAt": iso(max(timestamp(run["observedAt"]) for run in runs)),
        "orderPlaced": False, "runtime": runtime, "plan": plan, "decision": proposal,
        "outcome": packet.get("outcome"), "runs": runs,
        **({"candidateCodes": packet["candidateCodes"]} if "candidateCodes" in packet else {}),
        **({"requiredWork": required_work} if required_work is not None else {}),
    }


def decision_time(case):
    proposal = case.get("decision")
    require(proposal is not None, "This case has no proposal awaiting user decision")
    chair = next(run for run in case["runs"] if run["runId"] == proposal["runId"])
    return run_completion(chair)


def normalize_approval(company, case, packet):
    require(case["kind"] == "operational", "A rehearsal cannot receive an operational user decision")
    require(packet["status"] in {"approved", "rejected"} and packet["decidedBy"] == "user", "An explicit user decision is required")
    when = timestamp(packet["decidedAt"])
    require(when is not None and decision_time(case) <= when, "Decision timing must follow the chair's submission")
    require_text(packet["reason"], "approval.reason")
    return {
        "status": packet["status"], "decidedBy": "user", "decidedAt": iso(when),
        "reason": packet["reason"], "sources": source_refs(company, packet["sources"]),
    }


def market_observation(company, case, as_of, row):
    require_text(row["code"], "marketObservations.code")
    source_ref(company, row["source"])
    baseline, observed = timestamp(row.get("referenceAt")), timestamp(row.get("observedAt"))
    reference_price, observed_price = row.get("referencePrice"), row.get("observedPrice")
    for price, when in ((reference_price, baseline), (observed_price, observed)):
        if price is not None:
            require(type(price) in (float, int) and math.isfinite(price) and price > 0 and when is not None, "A supplied market price must have a positive finite value and timestamp")
        require(when is None or when <= as_of, "Market observation follows the review")
    change = None
    if reference_price is not None and observed_price is not None:
        cutoff = timestamp(case["informationCutoff"])
        require(cutoff is not None and baseline <= cutoff < observed and decision_time(case) < observed, "Price comparison requires a pre-cutoff reference and post-decision observation")
        change = observed_price / reference_price - 1
        require(math.isfinite(change), "Market change overflow")
    return {
        "code": row["code"], "referenceAt": iso(baseline), "referencePrice": reference_price,
        "observedAt": iso(observed), "observedPrice": observed_price, "source": row["source"],
        "changePct": change,
    }


def normalize_review(company, case, packet):
    require("approval" not in packet, "Use the approve command to record user decisions")
    as_of = timestamp(packet["asOf"])
    require(as_of is not None and as_of >= timestamp(case["updatedAt"]), "Review predates the case evidence")
    sources = source_refs(company, packet["sources"])
    review = packet.get("postReview")
    if review is not None:
        require_text(review["summary"], "postReview.summary")
        observations = [market_observation(company, case, as_of, row) for row in review.get("marketObservations", [])]
        review = {"summary": review["summary"], "findings": review.get("findings"), "marketObservations": observations}
    evaluations = packet.get("evaluations", [])
    require(evaluations or review, "Review requires a post-review finding or evaluation evidence")
    people = {row["id"] for row in read_json(company / "organization" / "agents.json")["agents"]}
    runs = {run["runId"]: run for run in case["runs"]}
    evidence, keys = [], set()
    for row in evaluations:
        employee_id, evaluator_id, run_id = (row[field] for field in ("employeeId", "evaluatorId", "runId"))
        run = runs.get(run_id)
        require(type(employee_id) is int and run and run["employeeId"] == employee_id and run["status"] in {"completed", "error"}, "Evaluation requires its employee's terminal run")
        require(evaluator_id == "user" or (type(evaluator_id) is int and evaluator_id in people and evaluator_id != employee_id), "Evaluation needs an independent reviewer")
        require(employee_id != 31 or evaluator_id in {1, 2}, "Only No.1 and No.2 may review No.31")
        require(not any(key in row for key in ("grade", "score", "formalGrade")), "Case evidence cannot award an HR grade")
        require_text(row["findings"], "Evaluation findings")
        effect = row.get("decisionEffect")
        require(effect is None or effect in ("changed", "confirmed", "blocked", "no_additional_value"), "Invalid documented decision effect")
        if row.get("improvementAction") is not None:
            require_text(row["improvementAction"], "Evaluation improvementAction")
        key = (run_id, evaluator_id)
        require(key not in keys, "Duplicate evaluation evidence")
        keys.add(key)
        entry = {
            "employeeId": employee_id, "runId": run_id, "evaluatorId": evaluator_id,
            "findings": row["findings"], "improvementAction": row.get("improvementAction"),
            "sources": source_refs(company, row.get("sources", sources)),
        }
        if effect is not None:
            entry["decisionEffect"] = effect
        evidence.append(entry)
    for run_id in {row["runId"] for row in evidence if row["employeeId"] == 31}:
        require({(run_id, 1), (run_id, 2)} <= keys, "No.31 needs evidence from both No.1 and No.2")
    return {
        "asOf": iso(as_of), "sources": sources, "postReview": review, "evaluations": evidence,
        "evaluationPolicy": EVALUATION_POLICY, "evaluationKind": "rehearsal_only" if case["kind"] == "historical_rehearsal" else "process_evidence",
    }


def case_path(company, category, case_id):
    require(isinstance(case_id, str) and CASE_ID.fullmatch(case_id), "Invalid caseId")
    return company / "operations" / category / f"{case_id}.json"


def archive(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, prefix=".", delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(data, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
            os.link(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def latest_case(company, case_id):
    original = case_path(company, "records", case_id)
    require(original.is_file(), f"Case does not exist: {case_id}")
    revisions = sorted((company / "operations" / "updates" / case_id).glob("[0-9]*.json"))
    path = revisions[-1] if revisions else original
    case = read_json(path)
    require(case.get("schemaVersion") == 1 and case["caseId"] == case_id, f"Invalid archived case: {path.name}")
    return case, len(revisions)


def normalize_update(company, previous, packet):
    updated = normalize_record(company, packet, plan=previous["plan"])
    mutable = {"runs", "decision", "outcome", "status", "updatedAt"}
    require(updated.get("candidateCodes") == previous.get("candidateCodes")
            and all(updated.get(key) == value for key, value in previous.items() if key not in mutable),
            "An archived case's identity, inputs or runtime cannot change")
    for key in ("decision", "outcome"):
        require(previous[key] is None or updated[key] == previous[key], f"An archived {key} cannot change")
    by_id = {run["runId"]: run for run in updated["runs"]}
    transitions = {"waiting": RUN_STATES, "running": RUN_STATES - {"waiting"}}
    for old in previous["runs"]:
        run_id, state = old["runId"], old["status"]
        new = by_id.get(run_id)
        require(new is not None, f"{run_id} cannot be removed")
        if state in {"completed", "error"}:
            require(new == {"launchFailure": False, "nativeEvidence": None, **old}, f"{run_id} terminal evidence cannot change")
            continue
        require(new["status"] in transitions[state], f"{run_id} cannot move back to waiting")
        assignment_fields = ("employeeId", "stage", "assignedTask", "reportsTo", "retryOf")
        require(all(old[field] == new[field] for field in assignment_fields), f"{run_id} assignment cannot change")
        for field in ("nativeTask", "startedAt", "launchObservedFrom"):
            require(old[field] is None or old[field] == new[field], f"{run_id} recorded {field} cannot change")
        if state == "running":
            require(old["upstreamRunIds"] == new["upstreamRunIds"], f"{run_id} recorded handoffs cannot change")
        for field, value in (old.get("nativeEvidence") or {}).items():
            if value:
                require((new.get("nativeEvidence") or {}).get(field) == value, f"{run_id} native evidence cannot change")
        require(set(old["sources"]) <= set(new["sources"]), f"{run_id} recorded sources cannot be removed")
        require(timestamp(old["observedAt"]) <= timestamp(new["observedAt"]), f"{run_id} observation cannot go back in time")
    require(updated != previous, "The observation contains no new evidence")
    return updated


def load_operations(company):
    """Read each stored case and attach its separately stored decision and review."""
    cases = []
    for path in sorted((company / "operations" / "records").glob("*.json")):
        case, _ = latest_case(company, path.stem)
        review_path = case_path(company, "reviews", path.stem)
        approval_path = case_path(company, "approvals", path.stem)
        review = read_json(review_path) if review_path.is_file() else None
        if approval_path.is_file():
            approval = read_json(approval_path)
            review = {**(review or {}), "approval": approval}
        if review is not None:
            case["updatedAt"] = iso(max(filter(None, (
                timestamp(case["updatedAt"]), timestamp(review.get("asOf")),
                timestamp((review.get("approval") or {}).get("decidedAt")),
            ))))
        case["review"] = review
        cases.append(case)
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    record = commands.add_parser("record", help="Write a new immutable observation of an assigned case")
    record.add_argument("packet", type=Path)
    for command in ("update", "approve", "review"):
        followup = commands.add_parser(command, help=f"Write a new {command} record for a case")
        followup.add_argument("case_id")
        followup.add_argument("packet", type=Path)
    args = parser.parse_args()
    try:
        packet = read_json(args.packet)
        if args.command == "record":
            data = normalize_record(COMPANY, packet)
            path = case_path(COMPANY, "records", data["caseId"])
        else:
            case, revision_count = latest_case(COMPANY, args.case_id)
            if args.command == "update":
                data = normalize_update(COMPANY, case, packet)
                path = COMPANY / "operations" / "updates" / args.case_id / f"{revision_count + 1:06}.json"
            elif args.command == "approve":
                data = normalize_approval(COMPANY, case, packet)
                path = case_path(COMPANY, "approvals", args.case_id)
            else:
                data = normalize_review(COMPANY, case, packet)
                path = case_path(COMPANY, "reviews", args.case_id)
        archive(path, data)
        print(path.relative_to(COMPANY.parent))
    except FileExistsError as error:
        parser.exit(1, f"Case: existing archive was preserved ({error.filename2 or error.filename})\n")
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as error:
        parser.exit(1, f"Case: {error}\n")


if __name__ == "__main__":
    main()
