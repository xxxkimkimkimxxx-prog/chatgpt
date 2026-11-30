// Run with node --experimental-vm-modules investment-company/management/smoke_test.mjs.
import { strict as assert } from "node:assert";
import { readFile } from "node:fs/promises";
import { setImmediate } from "node:timers/promises";
import vm from "node:vm";

class Element {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.attrs = {};
    this.listeners = {};
  }

  append(child) { this.children.push(child); }
  replaceChildren(...children) { this.children = children; }
  setAttribute(key, value) { this.attrs[key] = value; }
  removeAttribute(key) { delete this.attrs[key]; }
  addEventListener(event, listener) { this.listeners[event] = listener; }
  focus() { this.focused = true; }
  get textContent() { return this.children.map(child => child instanceof Element ? child.textContent : child).join(" "); }
  set textContent(text) { this.replaceChildren(text); }
}

const snapshot = JSON.parse(await readFile(new URL("./data/snapshot.json", import.meta.url), "utf-8"));
const saved = JSON.stringify(snapshot);

async function start({ local = false, fail = false } = {}) {
  const nodes = Object.fromEntries(["#view", "#navigation", "#refresh", "#source-status", ".skip-link"]
    .map(selector => [selector, new Element(selector)]));
  const document = { querySelector: selector => nodes[selector], createElement: tag => new Element(tag) };
  const location = new URL(`https://repo.test/investment-company/management/${local ? "?local=1" : ""}`);
  const listeners = {};
  const window = { location, addEventListener: (event, listener) => { listeners[event] = listener; } };
  const context = vm.createContext({
    Node: Element, document, window, location, URL, URLSearchParams, Intl,
    fetch: async path => {
      assert.equal(path, local ? "./data/snapshot.local.json" : "./data/snapshot.json");
      return { ok: !fail, json: async () => JSON.parse(saved) };
    },
  });
  const modules = new Map();
  async function load(url) {
    if (!modules.has(url.href)) {
      modules.set(url.href, (async () => new vm.SourceTextModule(await readFile(url, "utf-8"), {
        context, identifier: url.href,
      }))());
    }
    return modules.get(url.href);
  }
  const app = await load(new URL("./app.js", import.meta.url));
  await app.link((specifier, parent) => load(new URL(specifier, parent.identifier)));
  await app.evaluate();
  await setImmediate();
  return { nodes, location, listeners };
}

const publicApp = await start();
const { nodes, location, listeners } = publicApp;
assert.equal(nodes["#navigation"].children.length, 7);
assert.match(nodes["#source-status"].textContent, /履歴表示.*最終観測/);
if (Number.isFinite(snapshot.portfolio.realizedKnown)) {
  assert.ok(nodes["#view"].textContent.includes(`${snapshot.portfolio.realizedKnown.toLocaleString("ja-JP")}円`));
}
for (const [route, expected] of [
  ["organization", new RegExp(`組織図.*${snapshot.organization.headcount}名`)],
  ["cases?case=pilot-2026-11-30", /案件管理.*投資家モデル比較・協働試験/],
  ["flow?case=pilot-2026-11-30", /エージェント連携.*並列/],
  ["people?employee=31", /人事管理.*2026-W36/],
  ["models", new RegExp(`投資家モデル比較.*${snapshot.models.eligibleDays}日`)],
  ["committee", /投資委員会.*決裁待ち/],
]) {
  location.hash = route;
  listeners.hashchange();
  assert.match(nodes["#view"].textContent, expected, route);
  assert.equal(nodes["#view"].focused, true);
}
await nodes["#refresh"].listeners.click();
assert.equal(nodes["#view"].attrs["aria-busy"], "false");

const localUnavailable = await start({ local: true, fail: true });
assert.match(localUnavailable.nodes["#view"].textContent, /ローカル履歴を出力/);
assert.equal(Object.values(snapshot.metrics.agentStatus).reduce((sum, count) => sum + count, 0), snapshot.organization.headcount);
const observed = new Set(snapshot.cases.flatMap(record => record.runs.map(run => run.employeeId)));
for (const employee of snapshot.organization.agents) {
  if (!observed.has(employee.id)) assert.equal(snapshot.metrics.statuses[employee.id], "unobserved");
}
assert.ok(snapshot.cases.every(record => record.kind === "historical_rehearsal"));
console.log("Seven dashboards, navigation, data refresh, history-only status and local data isolation verified.");
