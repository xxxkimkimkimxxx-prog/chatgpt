import { date, el, empty, heading, link } from "./ui.js";
import { overview, organization } from "./overview.js";
import { cases, flow, committee } from "./case-views.js";
import { people, models } from "./analysis-views.js";
import { loadDaytradeRecap } from "./daytrade-recap.js";

const pages = {
  overview: { title: "経営トップ", render: overview },
  organization: { title: "組織図", render: organization },
  cases: { title: "案件管理", render: cases, param: "case" },
  flow: { title: "エージェント連携", shortTitle: "連携", render: flow, param: "case" },
  people: { title: "人事管理", render: people, param: "employee" },
  models: { title: "投資家モデル", shortTitle: "モデル比較", render: models },
  committee: { title: "投資委員会", render: committee, param: "case" },
};

const view = document.querySelector("#view");
const navigation = document.querySelector("#navigation");
const refresh = document.querySelector("#refresh");
const sourceStatus = document.querySelector("#source-status");
const local = new URLSearchParams(location.search).get("local") === "1";
const snapshotPath = local ? "./data/snapshot.local.json" : "./data/snapshot.json";
let snapshot;

const menu = new Map(Object.entries(pages).map(([id, page]) => [
  id,
  el("a", { href: `#${id}` },
    page.shortTitle ? el("span", { class: "nav-label-full" }, page.title) : page.title,
    page.shortTitle ? el("span", { class: "nav-label-short" }, page.shortTitle) : null),
]));
navigation.replaceChildren(...menu.values());

async function readPublicJson(path) {
  const response = await fetch(`../../${path}`, { cache: "no-store" });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

function render(focus = false) {
  const [key, query] = window.location.hash.slice(1).split("?");
  const id = menu.has(key) ? key : "overview";
  const page = pages[id];
  for (const [name, item] of menu) {
    if (name === id) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  }
  document.title = `${page.title} | AI投資会社`;
  if (!snapshot) return;
  const selection = page.param ? new URLSearchParams(query).get(page.param) : null;
  view.replaceChildren(page.render(snapshot, selection));
  if (focus) view.focus();
}

async function refreshSnapshot() {
  const previous = snapshot;
  refresh.disabled = true;
  view.setAttribute("aria-busy", "true");
  sourceStatus.textContent = "履歴を読み込み中";
  try {
    const [response, recap] = await Promise.all([
      fetch(snapshotPath, { cache: "no-store" }),
      loadDaytradeRecap(readPublicJson).catch(() => null),
    ]);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    if (data.schemaVersion !== 1 || data.scope !== (local ? "local" : "repository") ||
        !data.organization || !Array.isArray(data.cases) || !data.metrics || !data.hr || !data.models) {
      throw new Error("Invalid snapshot");
    }
    snapshot = { ...data, recap };
    render();
    sourceStatus.textContent = `${local ? "ローカル履歴" : "履歴表示"} · 最終観測 ${date(snapshot.updatedAt)}`;
  } catch {
    snapshot = previous;
    sourceStatus.textContent = snapshot ? "更新に失敗 · 取得済みの履歴を表示" : "履歴の読み込みに失敗";
    if (!snapshot) {
      view.replaceChildren(heading("管理データを読み込めません"),
        empty(local ? "ローカル履歴を出力してから再読み込みしてください。" : "再読み込みしてください。"),
        local ? link("リポジトリ履歴を開く", "./") : el("p", {}, link("投資リサーチへ", "../")));
    }
  } finally {
    refresh.disabled = false;
    view.setAttribute("aria-busy", "false");
  }
}

document.querySelector(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  view.focus();
});
window.addEventListener("hashchange", () => render(true));
refresh.addEventListener("click", refreshSnapshot);
render();
refreshSnapshot();
