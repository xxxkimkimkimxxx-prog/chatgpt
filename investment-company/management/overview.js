import { badge, date, el, empty, heading, link, money, number, panel, percent } from "./ui.js";

const statuses = {
  running: ["稼働中", "info"],
  waiting: ["待機中", "warning"],
  completed: ["完了", "success"],
  error: ["エラー", "danger"],
  unobserved: ["未観測", "neutral"],
};

const caseLabels = {
  marketIntelligence: "市場情報", daytrade: "デイトレ", swing: "スイング", longterm: "中長期",
  performanceReview: "成績レビュー", investorModelBenchmark: "モデル比較",
};

const focusLabels = {
  default: "標準", crossMarket: "海外市場", flows: "需給", theme: "テーマ", earnings: "決算",
  liquidity: "流動性", bearCase: "弱気ケース", portfolio: "ポートフォリオ", financial: "財務", strategy: "事業戦略",
};

function statusBadge(status) {
  const kind = Object.hasOwn(statuses, status) ? status : "unobserved";
  return badge(...statuses[kind]);
}

function caseLink(record) {
  return link(record.title ?? record.caseId, `#cases?case=${encodeURIComponent(record.caseId)}`);
}

function sourceLink(source, label) {
  if (typeof source !== "string" || !/^(?:investment-company|stock-dashboard)\/[\w./-]+$/.test(source)) return null;
  if (source.split("/").some(part => part === ".." || part === ".")) return null;
  return link(label, `../../${source}`);
}

function summaryCard(label, value, note, tone = "", primary = false) {
  return el("article", { class: `summary-card${primary ? " primary" : ""}` },
    el("p", { class: "summary-label" }, label),
    el("p", { class: `summary-value ${tone}` }, value),
    el("p", { class: "summary-note" }, note));
}

function observations(metrics) {
  const counts = metrics.agentStatus ?? {};
  const list = Object.keys(statuses).map(status => ({
    status,
    count: Number.isInteger(counts[status]) && counts[status] >= 0 ? counts[status] : null,
  }));
  return panel("社員の実行状態",
    el("div", { class: "status-strip", "aria-hidden": "true" },
      ...list.filter(({ count }) => count > 0).map(({ status, count }) =>
        el("span", { class: status, style: `flex-grow: ${count}` }))),
    el("dl", { class: "status-counts" },
      ...list.map(({ status, count }) => el("div", { class: "status-count" },
        el("dt", {}, statusBadge(status)),
        el("dd", {}, number(count))))),
    el("p", { class: "muted small" }, "未観測は実行記録がない状態です。担当できる案件と成果物は組織図で確認できます。",
      " ", link("組織図", "#organization")));
}

function caseRows(cases) {
  if (!cases.length) return empty("表示できる実行記録がありません。");
  return el("ul", { class: "list" }, ...cases.map(record =>
    el("li", { class: "case-row" },
      el("div", {},
        caseLink(record),
        el("p", { class: "muted small" }, date(record.updatedAt))),
      statusBadge(record.status))));
}

function riskRows(risks) {
  if (!risks.length) return empty("記録された重要なリスク情報がありません。");
  return el("ul", { class: "list" }, ...risks.map(risk =>
    el("li", { class: "risk-row" },
      el("span", { class: "risk-mark", "aria-hidden": "true" }),
      el("div", {},
        el("strong", {}, risk.title),
        el("p", {}, risk.detail),
        sourceLink(risk.source, "出典")))));
}

function performance(portfolio) {
  const goal = portfolio.goal;
  const progress = Number.isFinite(goal?.progressPctConfirmedKnown) ? goal.progressPctConfirmedKnown / 100 : null;
  return panel("全社投資成績",
    el("dl", { class: "detail-grid" },
      el("dt", {}, "確定損益"),
      el("dd", {}, `${money(portfolio.realizedKnown)} · ${date(portfolio.performanceAsOf)}時点の確認済み累計`),
      el("dt", {}, "含み損益"),
      el("dd", {}, `${money(portfolio.unrealized)} · ${date(portfolio.unrealizedAsOf ?? portfolio.positionAsOf)}`),
      el("dt", {}, "保有銘柄数"),
      el("dd", {}, `${number(portfolio.positionCount)}銘柄 · ${date(portfolio.positionAsOf)}`),
      goal?.targetRealizedPnl != null ? el("dt", {}, "当時の目標") : null,
      goal?.targetRealizedPnl != null
        ? el("dd", {}, `${money(goal.targetRealizedPnl)} · 確認済み進捗 ${percent(progress)}`)
        : null),
    el("div", { class: "panel-actions" },
      link("株式ダッシュボード", "../../stock-dashboard/dashboard.html"),
      sourceLink(portfolio.source ?? "stock-dashboard/data/performance-summary.json", "投資成績の出典"),
      sourceLink(portfolio.holdingsSource ?? "stock-dashboard/data/holdings.json", "保有の出典")));
}

export function overview(data) {
  const metrics = data.metrics ?? {};
  const portfolio = data.portfolio ?? {};
  const cases = data.cases ?? [];
  const active = cases.filter(record => record.status === "running" || record.status === "waiting");
  const activeCount = Array.isArray(metrics.activeCases) ? metrics.activeCases.length : metrics.activeCases;
  const riskList = data.risks ?? [];

  return el("div", { class: "overview" },
    heading("経営トップ", "案件、組織の活動と投資成績を確認できます。"),
    el("div", { class: "summary-grid" },
      summaryCard("総社員数", number(data.organization?.headcount), `${number(data.organization?.departments?.length)}部署`, "", true),
      summaryCard("進行中の案件", number(activeCount ?? active.length), "記録上の稼働・待機"),
      summaryCard("確認済み累計損益", money(portfolio.realizedKnown),
        date(portfolio.performanceAsOf), portfolio.realizedKnown > 0 ? "positive" : portfolio.realizedKnown < 0 ? "negative" : ""),
      summaryCard("組織評価", metrics.hrAverage == null ? "—" : `${number(metrics.hrAverage)}点`,
        data.hr?.formalGradesAssigned
          ? `採点済み ${number(metrics.hrScoredCount)}人`
          : `暫定評価 · ${number(metrics.hrScoredCount)}人`)),
    el("div", { class: "split overview-columns" },
      observations(metrics),
      panel("重要なリスク情報", riskRows(riskList))),
    el("div", { class: "split overview-columns" },
      panel("進行中の案件", active.length ? caseRows(active) : empty("進行中の案件は記録されていません。"),
        el("h3", {}, "最近の実行記録"),
        caseRows(cases.slice(0, 3)),
        el("div", { class: "panel-actions" }, link("案件管理", "#cases"))),
      performance(portfolio)));
}

function latestRuns(cases) {
  const runs = new Map();
  for (const record of cases) {
    for (const run of record.runs ?? []) {
      const observedAt = run.endedAt ?? run.completionObservedAt ?? run.startedAt ?? run.launchObservedFrom ?? record.updatedAt ?? "";
      const instant = Date.parse(observedAt);
      const previous = runs.get(run.employeeId);
      if (!previous || instant > previous.instant || (Number.isFinite(instant) && !Number.isFinite(previous.instant))) {
        runs.set(run.employeeId, { run, record, observedAt, instant });
      }
    }
  }
  return runs;
}

function reportLabel(receiver, employees) {
  if (receiver === "user") return "ユーザー（最終決裁者）";
  if (receiver === "case_owner") return "案件責任者";
  const employee = employees.get(Number(receiver));
  return employee ? `No.${employee.id} ${employee.title}` : null;
}

function member(employee, status, last, employees) {
  const receiver = last ? reportLabel(last.run.reportsTo, employees) : null;
  const assignments = employee.assignmentOptions ?? [];
  const detail = el("div", { class: "org-member-body" },
    el("h3", {}, "職務と担当範囲"),
    el("p", {}, employee.mission),
    el("dl", { class: "detail-grid" },
      employee.name ? el("dt", {}, "氏名") : null,
      employee.name ? el("dd", {}, employee.name) : null,
      employee.specialty ? el("dt", {}, "専門領域") : null,
      employee.specialty ? el("dd", {}, employee.specialty) : null,
      employee.artifact ? el("dt", {}, "成果物") : null,
      employee.artifact ? el("dd", {}, employee.artifact) : null,
      employee.inputs?.length ? el("dt", {}, "使用資料") : null,
      employee.inputs?.length ? el("dd", {}, employee.inputs.join("、")) : null,
      employee.kpis?.length ? el("dt", {}, "評価指標") : null,
      employee.kpis?.length ? el("dd", {}, employee.kpis.join("、")) : null),
    assignments.length ? el("details", { class: "item" },
      el("summary", {}, "担当できる案件"),
      el("p", { class: "muted small" }, `配置指定 ${employee.codexRole}`),
      el("ul", { class: "list" }, ...assignments.map(({ caseType, focus }) =>
        el("li", {}, `${caseLabels[caseType] ?? caseType} · ${focusLabels[focus] ?? focus}`)))) : null,
    el("div", { class: "org-report" },
      el("h3", {}, "最新記録の報告先"),
      receiver ? el("p", {}, `No.${employee.id} → ${receiver}`) : el("p", {}, "報告経路の実行証跡はありません。"),
      last ? el("p", { class: "small" }, caseLink(last.record), " · ", date(last.observedAt)) : null));

  return el("details", { class: "org-member" },
    el("summary", {},
      el("span", { class: "org-member-title" }, el("small", {}, `No.${employee.id}`), employee.title),
      statusBadge(status)),
    detail);
}

export function organization(data) {
  const org = data.organization ?? {};
  const statusesByEmployee = data.metrics?.statuses ?? {};
  const runs = latestRuns(data.cases ?? []);
  const employees = new Map((org.agents ?? []).map(employee => [employee.id, employee]));
  const departments = (org.departments ?? []).map((department, index) => {
    const members = department.members.map(id => employees.get(id)).filter(Boolean);
    return el("details", { class: "org-department", ...(index === 0 ? { open: "" } : {}) },
      el("summary", {}, department.name, el("span", { class: "org-department-count" }, `${members.length}名`)),
      el("div", { class: "org-members" }, ...members.map(employee =>
        member(employee, statusesByEmployee[employee.id], runs.get(employee.id), employees))));
  });

  return el("div", { class: "organization" },
    heading("組織図", "部署と社員を開くと、職務や実行記録の報告先を確認できます。"),
    el("p", { class: "org-guide" },
      el("strong", {}, `${number(org.headcount)}名 · ${number(org.departments?.length)}部署`),
      "ユーザーが最終決裁し、投資委員会議長が審議結果を報告します。"),
    el("div", { class: "org-guide", "aria-label": "実行状態の凡例" },
      ...Object.keys(statuses).map(statusBadge)),
    departments.length ? el("div", { class: "org-departments" }, ...departments) : empty("社員データを参照できません。"));
}
