"""Exercise the comparison with synthetic evidence held in a temporary directory."""

import copy
import json
from pathlib import Path
import tempfile
import unittest

from model_metrics import build_models, SIMULATION_PROTOCOL


class ModelMetricsTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.company = Path(scratch.name)
        self.day = "2026-11-27"
        self.codes = ["SIM1", "SIM2", "SIM3"]
        self.ids = [35, 36, 37]
        self.write("investor-models/scorecard.json", {
            "asOf": "2026-11-19",
            "models": [{"agentId": agent_id, "title": f"Synthetic model {agent_id}"} for agent_id in self.ids],
        })

    def write(self, relative_path, payload):
        path = self.company / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")

    def records(self, day, exit_price=102):
        metadata = {
            "date": day,
            "predictionLockedAt": f"{day}T08:00:00+09:00",
            "independentExecutionVerified": True,
            "benchmarkEligible": True,
            "simulationProtocol": SIMULATION_PROTOCOL,
        }
        calls = [
            {
                "code": code,
                "direction": direction,
                "relative": relative,
                "tradeability": "WATCH",
                "entryCondition": "Synthetic entry rule",
                "takeProfitCondition": "Synthetic take-profit rule",
                "stopCondition": "Synthetic stop-loss rule",
            }
            for code, direction, relative in zip(self.codes, ["UP", "DOWN", "UP"], ["OUTPERFORM", "UNDERPERFORM", "OUTPERFORM"])
        ]
        simulation = {
            "verified": True,
            "source": "Synthetic working paper",
            "trades": [{
                "code": self.codes[0],
                "entryAt": f"{day}T09:00:00+09:00",
                "exitAt": f"{day}T15:30:00+09:00",
                "entryPrice": 100,
                "exitPrice": exit_price,
                "capitalWeight": 0.5,
                "costBps": 10,
                "executionVerified": True,
                "source": "Synthetic fill evidence",
            }],
            "replay": {"verified": True, "source": "Synthetic independent rerun", "executedCodes": [self.codes[0]]},
        }
        prediction = {
            **metadata,
            "informationCutoff": f"{day} 08:00 JST",
            "commonCandidateSet": self.codes,
            "modelPredictions": [{"agentId": agent_id, "predictions": copy.deepcopy(calls)} for agent_id in self.ids],
        }
        result = {
            **metadata,
            "models": [{"agentId": agent_id, "simulation": copy.deepcopy(simulation)} for agent_id in self.ids],
        }
        market = {
            "date": day,
            "verifiedOHLC": 3,
            "candidates": [
                {"code": code, "open": 100, "close": close, "source": "Synthetic market quotes"}
                for code, close in zip(self.codes, [102, 99.5, 100.1])
            ],
            "topix": {"open": 100, "close": 100.5, "verified": True, "source": "Synthetic TOPIX quotes"},
        }
        return prediction, result, market

    def save_records(self, day, prediction, result, market):
        self.write(f"investor-models/predictions/{day}.json", prediction)
        self.write(f"investor-models/results/{day}.json", result)
        self.write(f"market-intelligence/{day}-close-review.json", market)

    def metrics(self):
        return build_models(self.company)

    def test_verified_common_market_and_compounded_simulated_returns(self):
        monday = "2026-11-30"
        self.save_records(self.day, *self.records(self.day))
        self.save_records(monday, *self.records(monday, exit_price=99))

        data = self.metrics()
        self.assertEqual(data["eligibleDays"], 2)
        self.assertEqual(data["simulationDays"], 2)
        model = data["models"][0]
        self.assertEqual((model["directionCalls"], model["directionHits"], model["directionHitRate"]), (4, 4, 1))
        self.assertEqual((model["relativeCalls"], model["relativeHits"], model["relativeHitRate"]), (4, 4, 1))
        self.assertAlmostEqual(model["cumulativeReturn"], 1.0095 * 0.9945 - 1)
        self.assertAlmostEqual(model["maxDrawdown"], 0.0055)
        self.assertAlmostEqual(model["expectancy"], 0.004)
        self.assertAlmostEqual(model["winRate"], 0.5)
        self.assertGreater(model["sharpe"], 0)
        self.assertEqual((model["replayChecks"], model["reproducibility"]), (6, 1))
        self.assertEqual([period["period"] for period in model["weekly"]], ["2026-W48", "2026-W49"])
        self.assertEqual(model["monthly"][0]["period"], "2026-11")

    def test_missing_topix_provenance_excludes_the_entire_date(self):
        prediction, result, market = self.records(self.day)
        del market["topix"]["source"]
        self.save_records(self.day, prediction, result, market)
        data = self.metrics()
        self.assertEqual(data["eligibleDays"], 0)
        self.assertIn("出典", data["excluded"][0]["reason"])
        self.assertIsNone(data["models"][0]["directionHitRate"])
        self.assertIsNone(data["models"][0]["cumulativeReturn"])

    def test_post_open_lock_and_unverified_independence_are_excluded(self):
        for field, value in (
            ("predictionLockedAt", f"{self.day}T09:00:00+09:00"),
            ("independentExecutionVerified", False),
        ):
            with self.subTest(field=field):
                prediction, result, market = self.records(self.day)
                prediction[field] = result[field] = value
                self.save_records(self.day, prediction, result, market)
                self.assertEqual(self.metrics()["eligibleDays"], 0)

    def test_mismatched_lock_prevents_result_cherry_picking(self):
        prediction, result, market = self.records(self.day)
        result["predictionLockedAt"] = f"{self.day}T08:10:00+09:00"
        self.save_records(self.day, prediction, result, market)
        self.assertIn("固定時刻", self.metrics()["excluded"][0]["reason"])

    def test_future_information_cutoff_and_mismatched_candidates_are_excluded(self):
        prediction, result, market = self.records(self.day)
        prediction["informationCutoff"] = f"{self.day}T08:30:00+09:00"
        self.save_records(self.day, prediction, result, market)
        self.assertIn("情報締切", self.metrics()["excluded"][0]["reason"])

        prediction, result, market = self.records(self.day)
        prediction["modelPredictions"][0]["predictions"][0]["code"] = "OTHER"
        self.save_records(self.day, prediction, result, market)
        self.assertIn("共通候補", self.metrics()["excluded"][0]["reason"])

    def test_one_invalid_simulation_excludes_the_day_for_all_models(self):
        prediction, result, market = self.records(self.day)
        del prediction["modelPredictions"][0]["predictions"][0]["stopCondition"]
        self.save_records(self.day, prediction, result, market)
        data = self.metrics()
        self.assertEqual(data["eligibleDays"], 1)
        self.assertEqual(data["simulationDays"], 0)
        self.assertIn("損切り", data["simulationExcluded"][0]["reason"])
        self.assertTrue(all(model["cumulativeReturn"] is None for model in data["models"]))

    def test_short_trade_is_excluded_from_cash_equity_simulation(self):
        prediction, result, market = self.records(self.day)
        result["models"][0]["simulation"]["trades"][0]["side"] = "SHORT"
        self.save_records(self.day, prediction, result, market)
        data = self.metrics()
        self.assertEqual(data["eligibleDays"], 1)
        self.assertEqual(data["simulationDays"], 0)
        self.assertIn("現物買い", data["simulationExcluded"][0]["reason"])

    def test_confirmed_cash_day_and_incomplete_replay(self):
        prediction, result, market = self.records(self.day)
        for model in result["models"]:
            model["simulation"]["trades"] = []
            model["simulation"]["replay"]["executedCodes"] = []
        del result["models"][0]["simulation"]["replay"]
        self.save_records(self.day, prediction, result, market)
        data = self.metrics()
        self.assertEqual(data["simulationDays"], 1)
        for model in data["models"]:
            self.assertEqual((model["cumulativeReturn"], model["tradeCount"]), (0, 0))
            self.assertIsNone(model["winRate"])
            self.assertIsNone(model["reproducibility"])

    def test_missing_matching_result_never_becomes_an_eligible_prediction(self):
        prediction, _, _ = self.records(self.day)
        self.write(f"investor-models/predictions/{self.day}.json", prediction)
        data = self.metrics()
        self.assertEqual(data["eligibleDays"], 0)
        self.assertEqual(data["asOf"], self.day)
        self.assertIn("組が不足", data["excluded"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
