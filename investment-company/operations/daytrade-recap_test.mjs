import assert from "node:assert/strict";
import { test } from "node:test";
import { loadDaytradeRecap, priceResult, recapMarkdown } from "../management/daytrade-recap.js";

const day = "2026-12-03";
const morning = { date: day, candidates: [{ code: "285A", name: "銘柄", thesis: "先物高", condition: "寄り高値を突破" }] };
const source = "https://example.test/disclosed-prices";
const read = records => async path => records[path.split("/").at(-1)] ?? null;

test("shows same-day prices but leaves entry unconfirmed for a research-only quote", async () => {
  const recap = await loadDaytradeRecap(read({
    "daytrade-latest.json": morning,
    [`${day}-close-review.json`]: {
      date: day, candidates: [{ code: "285A", open: 100, close: 105, source, entryConditionVerified: false }],
    },
  }));
  assert.equal(priceResult(recap.candidates[0]), "100円 → 105円（+5%）");
  assert.equal(recap.marketConfirmed, 1);
  assert.equal(recap.conditionsConfirmed, 0);
  assert.match(recapMarkdown(recap), /先物高.*\+5%.*条件成立は未確認/);
});

test("refuses wrong date, missing close and unverified aggregate", async () => {
  const recap = await loadDaytradeRecap(read({
    "daytrade-latest.json": morning,
    [`${day}-close-review.json`]: {
      date: day, verifiedOHLC: "0/3",
      candidates: [{ code: "285A", open: 100, close: 105, source }],
    },
    [`${day}-verified-prices.json`]: {
      date: "2026-12-02", candidates: [{ code: "285A", open: 100, close: 110, verified: true, sources: [source] }],
    },
  }));
  assert.equal(recap.marketConfirmed, 0);
  assert.equal(priceResult(recap.candidates[0]), "同日の始値・終値を未確認");
  const partial = await loadDaytradeRecap(read({
    "daytrade-latest.json": morning,
    [`${day}-close-review.json`]: { date: day, candidates: [{ code: "285A", open: 100, close: null, source }] },
  }));
  assert.equal(partial.marketConfirmed, 0);
});

test("supplement fills missing prices and conflicting prices remain unverified", async () => {
  const common = {
    "daytrade-latest.json": morning,
    [`${day}-verified-prices.json`]: {
      date: day, candidates: [{ code: "285A", open: 100, close: 110, verified: true, sources: [source] }],
    },
  };
  const supplemented = await loadDaytradeRecap(read(common));
  assert.equal(supplemented.marketConfirmed, 1);
  assert.equal(supplemented.conditionsConfirmed, 0);
  const conflicting = await loadDaytradeRecap(read({
    ...common,
    [`${day}-close-review.json`]: { date: day, candidates: [{ code: "285A", open: 100, close: 105, source }] },
  }));
  assert.equal(conflicting.marketConfirmed, 0);
  assert.match(priceResult(conflicting.candidates[0]), /不一致/);
});

test("keeps the recap available during a source outage and labels unlocked model calls", async () => {
  const recap = await loadDaytradeRecap(async path => {
    if (path.endsWith("daytrade-latest.json")) return morning;
    if (path.endsWith(`predictions/${day}.json`)) return {
      date: day, predictionLockedAt: null, benchmarkEligible: false,
      modelPredictions: [{ agentId: 35, predictions: [{ code: "285A", direction: "UP" }, { code: "4004", direction: "DOWN" }] }],
    };
    if (path.endsWith("market-close-review.json")) return {
      date: day, candidates: [{ code: "285A", open: 100, close: 102, source, entryConditionVerified: true }],
    };
    throw new Error("Unavailable");
  });
  assert.equal(recap.conditionsConfirmed, 1);
  assert.equal(recap.marketConfirmed, 1);
  assert.match(recap.models, /正式比較の対象外.*初心者 上昇1$/);
});
