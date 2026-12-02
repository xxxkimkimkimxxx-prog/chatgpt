"""Tests use generated rehearsal data and temporary private operation folders."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import tempfile
import unittest

from case_records import (
    COMPANY,
    archive,
    case_path,
    case_plan,
    iso,
    latest_case,
    load_operations,
    normalize_approval,
    normalize_record,
    normalize_review,
    normalize_update,
)


START = datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc)
SOURCE = "investment-company/organization/agents.json"


class CaseRecordsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.company = Path(directory.name) / "investment-company"
        shutil.copytree(COMPANY / "organization", self.company / "organization")

    def packet(self, case_type="daytrade", kind="operational", *, required_work=None):
        plan = case_plan(self.company, case_type, None, required_work)
        runs = []
        upstream = []
        for index, phase in enumerate(plan["stages"]):
            phase_start = START + timedelta(hours=index + 1)
            phase_runs = []
            for task in phase["tasks"]:
                employee_id = task["employeeId"]
                phase_runs.append({
                    "runId": f"attempt-{employee_id}", "nativeTask": f"test-thread-{employee_id}",
                    "employeeId": employee_id, "stage": phase["stage"], "status": "completed",
                    "reportsTo": task["reportsTo"], "upstreamRunIds": [run["runId"] for run in upstream],
                    "launchObservedFrom": iso(phase_start),
                    "completionObservedAt": iso(phase_start + timedelta(minutes=5)),
                    "assignedTask": "Test input comparison", "artifact": {"summary": "Test output"},
                    "sources": [SOURCE],
                })
            runs.extend(phase_runs)
            upstream.extend(phase_runs)
        return {
            "schemaVersion": 1, "caseId": "test-case", "kind": kind,
            "title": "Synthetic fixture", "caseType": case_type, "owner": "test-owner",
            "source": SOURCE, "orderPlaced": False, "runtime": {"provider": "Codex"},
            "informationCutoff": iso(START), "runs": runs,
            **({"requiredWork": required_work} if required_work is not None else {}),
            "decision": ({
                "runId": "attempt-1", "owner": "user", "recommendation": "hold",
                "userApproval": "pending",
            } if any(row["employeeId"] == 1 for row in runs) else None),
        }

    def approval(self):
        return {
            "status": "approved", "decidedBy": "user", "decidedAt": iso(START + timedelta(hours=5)),
            "reason": "Synthetic user record", "sources": [SOURCE],
        }

    def review(self):
        return {"asOf": iso(START + timedelta(days=1)), "sources": [SOURCE]}

    def test_retry_must_follow_failed_native_attempt_and_preserves_observation(self):
        packet = self.packet()
        retried = packet["runs"][0]
        failure = deepcopy(retried)
        failure.update(
            runId="failed-first", nativeTask="test-thread-failed-first", status="error",
            completionObservedAt=iso(START + timedelta(minutes=59)), error={"summary": "timeout"},
            launchObservedFrom=iso(START + timedelta(minutes=55)), artifact=None,
        )
        retried["retryOf"] = failure["runId"]
        packet["runs"].insert(0, failure)
        record = normalize_record(self.company, packet)
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["runs"][0]["status"], "error")
        self.assertIsNone(record["runs"][0]["startedAt"])
        self.assertEqual(record["runs"][1]["retryOf"], "failed-first")
        retried["nativeTask"] = failure["nativeTask"]
        with self.assertRaisesRegex(ValueError, "Reused native task"):
            normalize_record(self.company, packet)

    def test_parallel_analysis_cannot_read_peer_and_risk_waits_for_all_results(self):
        packet = self.packet()
        packet["runs"][1]["upstreamRunIds"] = [packet["runs"][0]["runId"]]
        with self.assertRaisesRegex(ValueError, "upstream employees"):
            normalize_record(self.company, packet)
        packet = self.packet()
        next(row for row in packet["runs"] if row["stage"] == "risk")["launchObservedFrom"] = iso(START + timedelta(hours=1))
        with self.assertRaisesRegex(ValueError, "before its upstream"):
            normalize_record(self.company, packet)

    def test_running_and_partial_are_observations_not_inferred_waiting(self):
        packet = self.packet()
        packet["decision"] = None
        packet["runs"] = packet["runs"][:1]
        self.assertEqual(normalize_record(self.company, packet)["status"], "partial")
        row = packet["runs"][0]
        row.update(status="running", completionObservedAt=None, artifact=None)
        with self.assertRaisesRegex(ValueError, "needs a start and observation"):
            normalize_record(self.company, packet)
        row["observedAt"] = iso(START + timedelta(hours=1, minutes=1))
        self.assertEqual(normalize_record(self.company, packet)["status"], "running")

    def test_required_work_and_documented_decision_effect_are_preserved(self):
        packet = self.packet("marketIntelligence", required_work=["investment_28"])
        record = normalize_record(self.company, packet)
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["focus"], "flows")
        self.assertEqual(record["requiredWork"], ["investment_28"])
        packet["requiredWork"] = ["investment_09"]
        with self.assertRaisesRegex(ValueError, "assignment cannot change"):
            normalize_update(self.company, record, packet)
        review = {**self.review(), "evaluations": [{
            "employeeId": 28, "runId": "attempt-28", "evaluatorId": 3,
            "findings": "合成テストの所見", "decisionEffect": "blocked",
        }]}
        result = normalize_review(self.company, record, review)
        self.assertEqual(result["evaluations"][0]["decisionEffect"], "blocked")
        review["evaluations"][0]["decisionEffect"] = "unsupported"
        with self.assertRaisesRegex(ValueError, "decision effect"):
            normalize_review(self.company, record, review)

    def test_launch_failure_has_observation_without_native_worker_or_start(self):
        packet = self.packet()
        packet["decision"] = None
        packet["runs"] = packet["runs"][:1]
        row = packet["runs"][0]
        row.update(status="error", launchFailure=True, nativeTask=None, artifact=None, error={"summary": "read-only startup state"})
        stored = normalize_record(self.company, packet)["runs"][0]
        self.assertTrue(stored["launchFailure"])
        self.assertIsNone(stored["nativeTask"])
        self.assertIsNone(stored["startedAt"])
        row["startedAt"] = row["launchObservedFrom"]
        with self.assertRaisesRegex(ValueError, "without execution timestamps"):
            normalize_record(self.company, packet)
        row.update(startedAt=None, launchFailure=False)
        with self.assertRaisesRegex(ValueError, "nativeTask"):
            normalize_record(self.company, packet)

    def test_normalized_native_evidence_has_only_auditable_event_references(self):
        packet = self.packet()
        row = packet["runs"][0]
        row["nativeEvidence"] = {
            "parentThreadId": "test-root", "spawnEventLine": 2, "completionEventLine": 19, "customRoleVerified": True,
            "rawLog": "should stay in the raw archive",
        }
        evidence = normalize_record(self.company, packet)["runs"][0]["nativeEvidence"]
        self.assertEqual(evidence, {key: value for key, value in row["nativeEvidence"].items() if key != "rawLog"})
        row["nativeEvidence"]["customRoleVerified"] = "yes"
        with self.assertRaisesRegex(ValueError, "must be a boolean"):
            normalize_record(self.company, packet)

    def test_update_progresses_immutable_snapshots_and_preserves_failed_retry(self):
        all_runs = self.packet()
        initial = deepcopy(all_runs)
        initial["decision"] = None
        initial["runs"] = initial["runs"][:1]
        row = initial["runs"][0]
        row.update(
            status="waiting", nativeTask=None, artifact=None, launchObservedFrom=None,
            completionObservedAt=None, observedAt=iso(START),
        )
        original = normalize_record(self.company, initial)
        record_path = case_path(self.company, "records", original["caseId"])
        archive(record_path, original)
        baseline = record_path.read_bytes()

        failed = deepcopy(initial)
        failed_run = failed["runs"][0]
        failed_run.update(
            status="error", launchFailure=True,
            launchObservedFrom=iso(START + timedelta(minutes=14)),
            completionObservedAt=iso(START + timedelta(minutes=15)),
            observedAt=None, error={"summary": "Could not start"},
        )
        revision_dir = self.company / "operations" / "updates" / original["caseId"]
        next_record = normalize_update(self.company, original, failed)
        archive(revision_dir / "000001.json", next_record)
        self.assertEqual(latest_case(self.company, original["caseId"]), (next_record, 1))
        self.assertEqual(load_operations(self.company)[0]["status"], "error")

        retry = all_runs["runs"][0]
        failed_id = failed_run["runId"]
        retry["runId"] = "recovered-run"
        retry["retryOf"] = failed_id
        for pending in all_runs["runs"]:
            pending["upstreamRunIds"] = [retry["runId"] if ref == failed_id else ref for ref in pending["upstreamRunIds"]]
        all_runs["runs"].insert(0, failed_run)
        updated = normalize_update(self.company, next_record, all_runs)
        archive(revision_dir / "000002.json", updated)
        self.assertEqual(load_operations(self.company)[0]["status"], "completed")
        self.assertEqual(record_path.read_bytes(), baseline)
        self.assertEqual(normalize_approval(self.company, updated, self.approval())["status"], "approved")
        damaged = deepcopy(all_runs)
        damaged["runs"][0]["error"]["summary"] = "Different failure"
        with self.assertRaisesRegex(ValueError, "terminal evidence"):
            normalize_update(self.company, updated, damaged)
        damaged["owner"] = "different-owner"
        with self.assertRaisesRegex(ValueError, "identity"):
            normalize_update(self.company, updated, damaged)

    def test_historical_rehearsal_cannot_be_approved_or_score_people(self):
        case = normalize_record(self.company, self.packet(kind="historical_rehearsal"))
        with self.assertRaisesRegex(ValueError, "rehearsal"):
            normalize_approval(self.company, case, self.approval())
        evaluation = {"employeeId": 15, "evaluatorId": 31, "runId": "attempt-15", "findings": "Improve data freshness"}
        review = {**self.review(), "evaluations": [evaluation]}
        result = normalize_review(self.company, case, review)
        self.assertEqual(result["evaluationKind"], "rehearsal_only")
        self.assertIsNone(result["evaluations"][0]["improvementAction"])
        evaluation["score"] = 90
        with self.assertRaisesRegex(ValueError, "HR grade"):
            normalize_review(self.company, case, review)

    def test_hr_employee_requires_two_other_reviewers(self):
        case = normalize_record(self.company, self.packet(case_type="performanceReview"))
        evaluation = {"employeeId": 31, "evaluatorId": 31, "runId": "attempt-31", "findings": "Test evidence"}
        review = {**self.review(), "evaluations": [evaluation]}
        with self.assertRaisesRegex(ValueError, "independent reviewer"):
            normalize_review(self.company, case, review)
        evaluation["evaluatorId"] = 1
        with self.assertRaisesRegex(ValueError, "both"):
            normalize_review(self.company, case, review)
        review["evaluations"].append({**evaluation, "evaluatorId": 2})
        self.assertEqual(len(normalize_review(self.company, case, review)["evaluations"]), 2)

    def test_price_comparison_requires_known_pre_cutoff_and_post_decision_values(self):
        case = normalize_record(self.company, self.packet())
        observation = {
            "code": "TEST", "referenceAt": iso(START), "referencePrice": 100,
            "observedAt": iso(START + timedelta(hours=6)), "observedPrice": 110, "source": SOURCE,
        }
        post_review = {"summary": "Test market comparison", "marketObservations": [observation]}
        review = {**self.review(), "postReview": post_review}
        result = normalize_review(self.company, case, review)
        self.assertAlmostEqual(result["postReview"]["marketObservations"][0]["changePct"], 0.1)
        observation["observedPrice"] = None
        self.assertIsNone(normalize_review(self.company, case, review)["postReview"]["marketObservations"][0]["changePct"])
        observation.update(observedPrice=105, observedAt=iso(START + timedelta(hours=1)))
        with self.assertRaisesRegex(ValueError, "post-decision"):
            normalize_review(self.company, case, review)

    def test_append_approval_then_review_without_replacing_case(self):
        case = normalize_record(self.company, self.packet())
        record_path = case_path(self.company, "records", case["caseId"])
        approval_path = case_path(self.company, "approvals", case["caseId"])
        review_path = case_path(self.company, "reviews", case["caseId"])
        archive(record_path, case)
        original = record_path.read_bytes()
        with self.assertRaises(FileExistsError):
            archive(record_path, {**case, "status": "error"})
        self.assertEqual(record_path.read_bytes(), original)
        archive(approval_path, normalize_approval(self.company, case, self.approval()))
        self.assertEqual(load_operations(self.company)[0]["review"]["approval"]["status"], "approved")
        review = {**self.review(), "postReview": {"summary": "The synthetic decision is unchanged"}}
        archive(review_path, normalize_review(self.company, case, review))
        [combined] = load_operations(self.company)
        self.assertEqual(combined["decision"]["userApproval"], "pending")
        self.assertEqual(combined["review"]["approval"]["status"], "approved")
        self.assertEqual(combined["review"]["postReview"]["summary"], review["postReview"]["summary"])
        self.assertEqual(combined["updatedAt"], review["asOf"])
        self.assertEqual(record_path.read_bytes(), original)
        self.assertEqual(sorted(path.name for path in record_path.parent.glob("*")), [record_path.name])


if __name__ == "__main__":
    unittest.main()
