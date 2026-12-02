"""Check scoped inputs and the Codex JSONL evidence parser with synthetic events."""

import json
from pathlib import Path
import runpy
import tempfile
import unittest


LAUNCHER = runpy.run_path(str(Path(__file__).with_name("run-case.py")))
MARKER = "CASE_TASK=test-theme:investment_32"


def trace_events():
    return [
        {"type": "thread.started", "thread_id": "thread-root"},
        {
            "type": "item.completed",
            "item": {
                "type": "collab_tool_call", "tool": "spawn_agent", "status": "completed",
                "sender_thread_id": "thread-root", "receiver_thread_ids": ["thread-child"],
                "prompt": MARKER,
            },
        },
        {
            "type": "item.completed",
            "item": {
                "type": "collab_tool_call", "tool": "wait", "status": "completed",
                "sender_thread_id": "thread-root", "receiver_thread_ids": ["thread-child"],
                "agents_states": {"thread-child": {"status": "completed", "message": "成果物の例"}},
            },
        },
        {"type": "turn.completed"},
    ]


class RunCaseTest(unittest.TestCase):
    def read_events(self, events):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.jsonl"
            path.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
            return LAUNCHER["run_event_evidence"](path, MARKER, "investment_32")

    def test_accepts_native_spawn_and_wait(self):
        thread_id, observed, artifact = self.read_events(trace_events())
        self.assertEqual(thread_id, "thread-child")
        self.assertEqual(observed["completionEventLine"], 3)
        self.assertFalse(observed["customRoleVerified"])
        self.assertEqual(artifact, "成果物の例")

    def test_rejects_text_claim_and_wrong_child(self):
        events = trace_events()
        with self.assertRaises(ValueError):
            self.read_events([events[0], {"type": "item.completed", "item": {"type": "agent_message", "text": "spawned and completed"}}, events[-1]])
        events[2]["item"]["agents_states"] = {"unrelated": {"status": "completed", "message": "fake"}}
        with self.assertRaises(ValueError):
            self.read_events(events)

    def test_rejects_any_reported_role_mismatch(self):
        events = trace_events()
        events[1]["item"]["receiver_agents"] = [{"thread_id": "thread-child", "agent_role": "default"}]
        with self.assertRaisesRegex(ValueError, "different role"):
            self.read_events(events)

    def test_rejects_unapproved_tools_and_failed_turns(self):
        events = trace_events()
        events.insert(2, {"type": "item.started", "item": {"type": "command_execution"}})
        with self.assertRaisesRegex(ValueError, "unapproved"):
            self.read_events(events)
        events = trace_events()
        events[-1] = {"type": "turn.failed"}
        with self.assertRaisesRegex(ValueError, "failed turn"):
            self.read_events(events)

    def test_holdings_are_scoped_and_handoff_is_bounded(self):
        packet = {
            "caseId": "test-portfolio", "title": "合成テスト", "caseType": "longterm",
            "focus": "portfolio", "rehearsal": True, "informationCutoff": None,
            "evidence": [{"id": "exposure", "type": "portfolioHoldings", "source": "https://example.invalid/holdings", "text": "合成の保有明細"}],
        }
        plan = LAUNCHER["prepare_case"](packet)
        for phase in plan["stages"]:
            for task in phase["tasks"]:
                selected = LAUNCHER["assigned_evidence"](packet["evidence"], task)
                self.assertEqual(bool(selected), task["employeeId"] == 19)
        handoff = LAUNCHER["safe_handoff"]({
            "employeeId": 19, "runId": "test-run",
            "artifact": {"summary": '{"riskLevel":"high","followUpRequired":true,"confidential":"保有明細"}'},
        })
        self.assertEqual(handoff["artifact"], {"riskLevel": "high", "followUpRequired": True})
        packet["evidence"][0]["employeeIds"] = [19, 1]
        with self.assertRaisesRegex(ValueError, "only go"):
            LAUNCHER["prepare_case"](packet)

    def test_self_evaluation_and_late_data(self):
        packet = {
            "caseId": "test-hr", "title": "合成テスト", "caseType": "performanceReview",
            "informationCutoff": "2026-11-30T09:00:00+09:00",
            "evidence": [{
                "id": "self-review", "type": "employeeEvaluation", "source": "https://example.invalid/review",
                "text": "合成の評価証跡", "subjectEmployeeId": 31, "asOf": "2026-11-29T09:00:00+09:00",
            }],
        }
        plan = LAUNCHER["prepare_case"](packet)
        selected_ids = [
            task["employeeId"] for phase in plan["stages"] for task in phase["tasks"]
            if LAUNCHER["assigned_evidence"](packet["evidence"], task)
        ]
        self.assertEqual(selected_ids, [2, 1])
        packet["evidence"][0]["asOf"] = "2026-11-30T10:00:00+09:00"
        with self.assertRaisesRegex(ValueError, "after the cutoff"):
            LAUNCHER["prepare_case"](packet)

    def test_required_work_removes_unneeded_primary_roles_and_checks_evidence(self):
        packet = {
            "caseId": "test-flow", "title": "合成テスト", "caseType": "marketIntelligence",
            "rehearsal": True, "informationCutoff": None, "requiredWork": ["investment_28"],
            "evidence": [{"id": "flow", "type": "marketSnapshot", "source": "https://example.invalid/flows", "text": "合成資料"}],
        }
        plan = LAUNCHER["prepare_case"](packet)
        self.assertEqual(plan["focus"], "flows")
        self.assertEqual(plan["employeeCount"], 2)
        self.assertEqual(plan["baselineEmployeeCount"], 4)
        self.assertEqual([phase["tasks"][0]["employeeId"] for phase in plan["stages"]], [28, 3])
        self.assertEqual(plan["stages"][1]["dependsOnEmployees"], [28])
        packet["evidence"][0]["employeeIds"] = [3]
        with self.assertRaisesRegex(ValueError, "No usable case evidence for investment_28"):
            LAUNCHER["prepare_case"](packet)
        packet["requiredWork"].append("investment_04")
        with self.assertRaisesRegex(ValueError, "No team covers"):
            LAUNCHER["prepare_case"](packet)

    def test_required_work_preserves_investment_controls_and_benchmark(self):
        packet = {
            "caseId": "test-controls", "title": "合成テスト", "caseType": "daytrade",
            "rehearsal": True, "informationCutoff": None, "requiredWork": ["investment_08"],
            "evidence": [{"id": "ir", "type": "publicDisclosure", "source": "https://example.invalid/ir", "text": "合成資料"}],
        }
        plan = LAUNCHER["prepare_case"](packet)
        self.assertEqual([[task["employeeId"] for task in phase["tasks"]] for phase in plan["stages"]], [[8], [20, 24], [1]])
        packet.update(caseType="investorModelBenchmark", requiredWork=["investment_35"], candidateCodes=["0001", "0002", "0003"])
        plan = LAUNCHER["prepare_case"](packet)
        self.assertEqual([task["employeeId"] for task in plan["stages"][0]["tasks"]], [35, 36, 37])


if __name__ == "__main__":
    unittest.main()
