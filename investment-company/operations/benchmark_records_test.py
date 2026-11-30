from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchmark_records import freeze, reconcile, verify_traces
from run_case_test import trace_events


class BenchmarkRecordsTest(unittest.TestCase):
    def setUp(self):
        self.lock_at = datetime.fromisoformat("2026-11-30T08:20:00+09:00")
        codes = ["1111", "2222", "3333"]
        runs = []
        for employee_id in (35, 36, 37):
            forecasts = [{
                "code": code, "direction": "UP", "relative": "ABSTAIN", "tradeability": "WATCH",
                "confidence": "low", "reasonTags": ["test"], "thesis": "合成テスト",
                "invalidation": "合成条件", "entryCondition": None, "takeProfitCondition": None,
                "stopCondition": None,
            } for code in codes]
            runs.append({
                "employeeId": employee_id, "stage": "analysis", "status": "completed",
                "upstreamRunIds": [], "nativeTask": f"child-{employee_id}",
                "completionObservedAt": "2026-11-30T08:15:00+09:00",
                "nativeEvidence": {"parentThreadId": f"parent-{employee_id}", "spawnEventLine": 3, "completionEventLine": 6},
                "artifact": {"summary": json.dumps({"agentId": employee_id, "predictions": forecasts})},
            })
        self.case = {
            "caseId": "synthetic-test", "kind": "operational", "caseType": "investorModelBenchmark",
            "informationCutoff": "2026-11-30T08:00:00+09:00", "candidateCodes": codes, "runs": runs,
        }
        self.market = {
            "date": "2026-11-30", "verifiedOHLC": 3,
            "candidates": [{"code": code, "open": 100, "close": 101, "source": "synthetic test"} for code in codes],
            "topix": {"open": 1000, "close": 1001, "source": "synthetic test", "verified": True},
        }

    def test_freeze_and_reconcile_use_one_lock(self):
        prediction = freeze(self.case, self.lock_at)
        result = reconcile(prediction, {
            "models": [{"agentId": employee_id} for employee_id in (35, 36, 37)],
            "marketEvidence": self.market,
        }, self.lock_at.replace(hour=16))
        self.assertEqual(prediction["predictionLockedAt"], result["predictionLockedAt"])
        self.assertEqual(result["marketEvidence"]["verifiedOHLC"], 3)
        self.assertTrue(result["independentExecutionVerified"])

    def test_freeze_refuses_replay_after_open_and_shared_threads(self):
        with self.assertRaisesRegex(ValueError, "before 09:00"):
            freeze(self.case, self.lock_at.replace(hour=9))
        rehearse = {**self.case, "kind": "historical_rehearsal"}
        with self.assertRaisesRegex(ValueError, "operational"):
            freeze(rehearse, self.lock_at)
        shared = deepcopy(self.case)
        shared["runs"][0]["nativeTask"] = shared["runs"][1]["nativeTask"]
        with self.assertRaisesRegex(ValueError, "distinct"):
            freeze(shared, self.lock_at)

    def test_review_requires_close_and_verified_market(self):
        prediction = freeze(self.case, self.lock_at)
        submitted = {
            "models": [{"agentId": employee_id} for employee_id in (35, 36, 37)],
            "marketEvidence": self.market,
        }
        with self.assertRaisesRegex(ValueError, "closed"):
            reconcile(prediction, submitted, self.lock_at.replace(hour=15))
        self.market["verifiedOHLC"] = 2
        with self.assertRaises(ValueError):
            reconcile(prediction, submitted, self.lock_at.replace(hour=16))

    def test_trace_rejects_changed_artifact_and_missing_evidence(self):
        with TemporaryDirectory() as directory_name:
            directory = Path(directory_name)
            for run in self.case["runs"]:
                employee_id = run["employeeId"]
                events = trace_events()
                parent = f"parent-{employee_id}"
                child = run["nativeTask"]
                events[0]["thread_id"] = parent
                spawn, wait = events[1]["item"], events[2]["item"]
                spawn.update(sender_thread_id=parent, receiver_thread_ids=[child],
                             prompt=f"CASE_TASK={self.case['caseId']}:investment_{employee_id}")
                wait.update(sender_thread_id=parent, receiver_thread_ids=[child],
                            agents_states={child: {"status": "completed", "message": run["artifact"]["summary"]}})
                run["nativeEvidence"].update(spawnEventLine=2, completionEventLine=3, customRoleVerified=False)
                (directory / f"employee-{employee_id}.jsonl").write_text(
                    "\n".join(map(json.dumps, events)), encoding="utf-8"
                )
            verify_traces(self.case, directory)
            altered = deepcopy(self.case)
            altered["runs"][0]["artifact"]["summary"] = "変造した予測"
            with self.assertRaisesRegex(ValueError, "does not match"):
                verify_traces(altered, directory)
            (directory / "employee-35.jsonl").unlink()
            with self.assertRaises(FileNotFoundError):
                verify_traces(self.case, directory)


if __name__ == "__main__":
    unittest.main()
