import { badge, date, el, empty, heading, link, number, panel, percent } from "./ui.js";

const STAGES = {
  analysis: "一次分析",
  mapping: "価値連鎖の整理",
  verification: "根拠の検証",
  dataReview: "出典・データ確認",
  risk: "リスク・反証",
  evaluation: "評価・統制",
  committee: "委員会",
};

const STATES = {
  running: ["稼働中", "info"],
  waiting: ["待機中", "warning"],
  completed: ["完了", "success"],
  partial: ["一部記録済み", "neutral"],
  error: ["エラー", "danger"],
  failed: ["エラー", "danger"],
  cancelled: ["中止", "neutral"],
  unobserved: ["未観測", "neutral"],
};

const LABELS = {
  artifact: "成果物",
  assessments: "候補別の分析",
  avoid: "見送り候補",
  code: "銘柄コード",
  confidence: "確信度",
  counterarguments: "反対意見・反証",
  deliberation: "賛否・少数意見の採否",
  direction: "方向",
  entryCondition: "エントリー条件",
  evidence: "根拠",
  evidenceGap: "確認できなかった資料",
  findings: "検証所見",
  focus: "注目候補",
  gaps: "確認できなかった資料",
  owner: "最終決裁者",
  postTradeReview: "事後検証",
  reason: "理由",
  recommendation: "委員会提案",
  relative: "対TOPIX",
  risk: "リスク",
  runId: "付議の実行ID",
  shared: "全候補に共通する条件",
  stopCondition: "損切り条件",
  summary: "要点",
  takeProfitCondition: "利確条件",
  thesis: "根拠",
  tradeability: "売買条件の判定",
  unresolved: "未解消の論点",
  userApproval: "決裁状況",
  verification: "確認条件",
  vote: "意見",
  votes: "担当者の賛否",
};

const VALUES = {
  UP: "上昇",
  DOWN: "下落",
  ABSTAIN: "保留",
  OUTPERFORM: "上回る",
  UNDERPERFORM: "下回る",
  TRADEABLE: "条件成立",
  WATCH: "監視",
  NO_TRADE: "見送り",
  low: "低",
  medium: "中",
  high: "高",
  pending: "ユーザー決裁待ち",
  approved: "承認済み",
  rejected: "却下",
  watch_or_pass: "監視・見送り",
  watch: "監視",
  not_applicable: "対象外",
  user: "ユーザー",
  case_owner: "案件責任者",
};

const localSource = /^(?:investment-company|stock-dashboard)\/[\w./-]+$/;

function stageName(stage) {
  return STAGES[stage] ?? stage ?? "工程未記録";
}

function stateBadge(state) {
  const [label, tone] = STATES[state] ?? ["未観測", "neutral"];
  return badge(label, tone);
}

function employee(data, id) {
  const role = data.organization?.agents?.find((agent) => String(agent.id) === String(id));
  if (role) return `No.${role.id} ${role.title}`;
  if (id == null) return "未記録";
  return VALUES[id] ?? (typeof id === "number" ? `No.${id}` : String(id));
}

function recordKind(caseRecord) {
  const kind = caseRecord.kind;
  if (["historical_rehearsal", "rehearsal", "pilot"].includes(kind)) return "過去資料での試験";
  if (["legacy", "historical"].includes(kind)) return "既存の履歴";
  if (["sample", "demo"].includes(kind)) return "サンプル";
  if (["native", "operational"].includes(kind)) return "運用記録";
  return kind ?? "実行履歴";
}

function caseTitle(caseRecord) {
  return caseRecord.title || caseRecord.caseId;
}

function shownDate(value) {
  return value == null || value === "" ? "未記録" : date(value);
}

function sourceList(sources) {
  const refs = (Array.isArray(sources) ? sources : [sources]).filter(Boolean);
  if (!refs.length) return null;
  return el("ul", { class: "source-list" }, ...refs.map((source) => {
    const path = typeof source === "string" ? source : source.path ?? source.url;
    const label = typeof source === "string" ? source : source.label ?? path ?? "資料";
    if (typeof path !== "string") return el("li", {}, label);
    if (path.startsWith("https://")) return el("li", {}, link(label, path));
    if (localSource.test(path) && !path.split("/").some((part) => part === ".." || part === ".")) {
      return el("li", {}, link(label, `../../${path}`));
    }
    return el("li", {}, label);
  }));
}

function fields(rows) {
  return el("dl", { class: "record-fields" }, ...rows.flatMap(([label, value]) => [
    el("dt", {}, label),
    el("dd", {}, value),
  ]));
}

function evidence(value) {
  if (value == null || value === "") return "未記録";
  if (Array.isArray(value)) {
    if (!value.length) return "記録なし";
    return el("ul", { class: "stack evidence-list" }, ...value.map((row) => el("li", {}, evidence(row))));
  }
  if (typeof value === "object") {
    const entries = Object.entries(value);
    if (!entries.length) return "記録なし";
    return fields(entries.map(([key, entry]) => [LABELS[key] ?? key, evidence(entry)]));
  }
  if (typeof value === "boolean") return value ? "あり" : "なし";
  return VALUES[value] ?? String(value);
}

function casePicker(records, selection, view) {
  const selected = records.find((record) => record.caseId === selection) ?? records[0];
  if (!selected) return { selected, menu: null };
  const menu = el("nav", { class: "case-picker", "aria-label": "案件を選択" }, ...records.map((record) => (
    el("a", {
      href: `#${view}?case=${encodeURIComponent(record.caseId)}`,
      class: "case-option",
      "aria-current": record === selected ? "true" : null,
    }, caseTitle(record))
  )));
  return { selected, menu };
}

function selectedHeader(data, record) {
  const staffing = record.staffing ?? record.plan;
  return el("div", { class: "stack" },
    el("div", { class: "item-header" },
      el("h3", {}, caseTitle(record)),
      stateBadge(record.status),
      badge(recordKind(record)),
    ),
    fields([
      ["案件ID", record.caseId],
      ["案件責任者", employee(data, record.owner)],
      ...(staffing?.baselineEmployeeCount != null ? [
        ["案件編成", `${staffing.employeeCount}名（標準 ${staffing.baselineEmployeeCount}名）`],
      ] : []),
      ["最終観測", shownDate(record.updatedAt)],
    ]),
    sourceList(record.source),
  );
}

function artifact(run) {
  return run.artifact == null ? empty("成果物の記録はありません。") : evidence(run.artifact);
}

function timeRows(run) {
  const rows = [
    ["実行開始", shownDate(run.startedAt)],
    ["実行終了", shownDate(run.endedAt)],
  ];
  if (run.launchObservedFrom || run.completionObservedAt) {
    rows.push(["起動観測", shownDate(run.launchObservedFrom)], ["完了観測", shownDate(run.completionObservedAt)]);
  }
  return rows;
}

function taskCard(data, run) {
  return el("article", { class: "item stack" },
    el("div", { class: "item-header" },
      el("h3", {}, employee(data, run.employeeId)),
      stateBadge(run.status),
    ),
    el("p", {}, run.assignedTask ?? "タスク未記録"),
    fields([
      ["工程", stageName(run.stage)],
      ["実行ID", run.runId ?? "未記録"],
      ["Codexタスク", run.nativeTask ?? "未記録"],
      ...timeRows(run),
      ["報告先", employee(data, run.reportsTo)],
      ...(run.retryOf ? [["再実行元", String(run.retryOf)]] : []),
      ...(run.error ? [["エラー", evidence(run.error)]] : []),
    ]),
    el("details", { class: "artifact" },
      el("summary", {}, "成果物と参照資料"),
      artifact(run),
      sourceList(run.sources),
    ),
  );
}

export function cases(data, selection) {
  const { selected, menu } = casePicker(data.cases ?? [], selection, "cases");
  return el("div", { class: "stack" },
    heading("案件管理", "配置された担当者の実行履歴と提出物を確認できます。"),
    menu,
    selected
      ? panel("案件の概要", selectedHeader(data, selected),
        el("div", { class: "item-header" },
          link("情報伝達を見る", `#flow?case=${encodeURIComponent(selected.caseId)}`),
          selected.decision ? link("投資委員会を見る", `#committee?case=${encodeURIComponent(selected.caseId)}`) : null))
      : empty("案件の実行記録がありません。"),
    selected && panel("担当タスク", (selected.runs ?? []).length
      ? el("div", { class: "grid" }, ...selected.runs.map((run) => taskCard(data, run)))
      : empty("担当タスクの実行記録がありません。")),
  );
}

function handoffCard(data, run, byId) {
  const upstream = (run.upstreamRunIds ?? []).map((id) => {
    const sender = byId.get(id);
    return el("li", {}, sender
      ? el("span", {}, employee(data, sender.employeeId), el("small", {}, `（${id}）`))
      : `参照先の実行記録なし（${id}）`);
  });
  return el("li", { class: "item stack" },
    el("div", { class: "item-header" }, el("h4", {}, employee(data, run.employeeId)), stateBadge(run.status)),
    fields([
      ["起動", shownDate(run.startedAt ?? run.launchObservedFrom)],
      ["完了", shownDate(run.endedAt ?? run.completionObservedAt)],
      ["報告先", employee(data, run.reportsTo)],
      ["受け取った成果物", upstream.length
        ? el("ul", { class: "source-list" }, ...upstream)
        : "前段の成果物なし"],
    ]),
  );
}

export function flow(data, selection) {
  const { selected, menu } = casePicker(data.cases ?? [], selection, "flow");
  const runs = selected?.runs ?? [];
  const byId = new Map(runs.map((run) => [run.runId, run]));
  const phases = new Map();
  for (const run of runs) {
    const key = run.stage ?? "unrecorded";
    if (!phases.has(key)) phases.set(key, []);
    phases.get(key).push(run);
  }
  return el("div", { class: "stack" },
    heading("エージェント連携", "実行記録に残った段階、報告先、参照した成果物を表示します。"),
    menu,
    selected && panel("情報伝達のタイムライン", selectedHeader(data, selected),
      phases.size ? el("ol", { class: "timeline stack" }, ...[...phases].map(([stage, members]) => (
        el("li", { class: "timeline-stage stack" },
          el("div", { class: "item-header" },
            el("h3", {}, stageName(stage)),
            members.length > 1 && members.every((run) => !(run.upstreamRunIds ?? [])
              .some((id) => members.some((other) => other.runId === id))) ? badge("並列配置", "info") : null,
          ),
          el("ul", { class: "grid flow-tasks" }, ...members.map((run) => handoffCard(data, run, byId))),
        )
      ))) : empty("引き継ぎの実行記録がありません。"),
      el("p", { class: "muted" }, "実行時刻が取得されていない項目は、記録に残った観測時刻を表示します。"),
    ),
    !selected && empty("案件の実行記録がありません。"),
  );
}

function committeeArtifact(data, run) {
  return el("details", { class: "item artifact" },
    el("summary", {}, employee(data, run.employeeId)),
    artifact(run),
    sourceList(run.sources),
  );
}

function legacyCommittee(legacy) {
  const records = Object.values(legacy?.committees ?? {}).filter(Boolean);
  const daily = legacy?.latestDaytrade;
  const hasDaily = daily?.date || daily?.status || daily?.evidenceGap?.length;
  return panel("既存の委員会資料",
    records.length || hasDaily ? el("div", { class: "stack" },
      el("p", { class: "muted" }, "旧資料"),
      records.length ? el("p", { class: "muted" }, `委員会資料の時点 ${shownDate(legacy.asOf)}`) : null,
      legacy.status ? el("p", {}, legacy.status) : null,
      hasDaily ? el("details", { class: "item artifact" },
        el("summary", {}, "最新のデイトレ日次記録"),
        fields([
          ["資料日付", shownDate(daily.date)],
          ["判断", evidence(daily.status)],
          ...(daily.evidenceGap?.length ? [["確認できなかった資料", evidence(daily.evidenceGap)]] : []),
        ]),
        sourceList(daily.source ? { path: daily.source, label: "デイトレ日次記録の原本" } : null),
      ) : null,
      el("div", { class: "grid" }, ...records.map((record) =>
        el("details", { class: "item artifact" },
          el("summary", {}, record.title ?? "委員会記録"),
          fields([
            ["資料時点", shownDate(record.asOf ?? legacy.asOf)],
            ["結論", record.conclusion ?? "未記録"],
            ...(record.execution ? [["売買の記録", record.execution]] : []),
            ...(record.gates?.length ? [["確認条件", evidence(record.gates)]] : []),
            ...(record.items?.length ? [["候補", evidence(record.items)]] : []),
          ]),
        ),
      )),
      sourceList(legacy.source),
    ) : empty("既存の委員会資料がありません。"),
  );
}

function decisionDetails(record) {
  const decision = record.decision;
  const approval = record.review?.approval;
  if (!approval) return decision ? evidence(decision) : empty("決裁の記録はありません。");
  const { userApproval, ...proposal } = decision ?? {};
  return el("div", { class: "stack" },
    Object.keys(proposal).length ? evidence(proposal) : null,
    fields([
      ["決裁状況", evidence(approval.status ?? userApproval)],
      ["決裁時刻", shownDate(approval.decidedAt)],
      ["決裁理由", evidence(approval.reason)],
    ]),
    sourceList(approval.sources),
  );
}

function reviewDetails(record) {
  const review = record.review;
  const post = review?.postReview;
  const hasEvaluations = Array.isArray(review?.evaluations) && review.evaluations.length > 0;
  const observations = Array.isArray(post?.marketObservations) ? post.marketObservations : [];
  const isExempt = record.decision?.postTradeReview === "not_applicable";
  return el("div", { class: "stack" },
    post ? fields([
      ["検証時点", shownDate(review.asOf)],
      ["要点", evidence(post.summary)],
      ...(post.findings != null ? [["検証所見", evidence(post.findings)]] : []),
    ]) : empty(isExempt ? "この案件は事後検証の対象外です。" : "事後検証の記録がありません。"),
    observations.length ? el("div", { class: "stack" },
      el("div", { class: "item-header" },
        el("h3", {}, "市場観測と株価騰落率"),
        link("確定取引損益を確認", "../../stock-dashboard/analytics.html"),
      ),
      ...observations.map((item) => el("div", { class: "item stack" },
        el("h4", {}, item.code ?? "銘柄コード未記録"),
        fields([
          ["基準時刻", shownDate(item.referenceAt)],
          ["基準の株価", item.referencePrice == null ? "未記録" : number(item.referencePrice)],
          ["観測時刻", shownDate(item.observedAt)],
          ["観測時の株価", item.observedPrice == null ? "未記録" : number(item.observedPrice)],
          ["株価騰落率", item.changePct == null ? "未記録" : percent(item.changePct)],
        ]),
        sourceList(item.source),
      )),
    ) : null,
    post ? sourceList(review.sources) : null,
    hasEvaluations ? link("評価の証跡を人事管理で確認", "#people") : null,
  );
}

export function committee(data, selection) {
  const records = (data.cases ?? []).filter((record) =>
    record.decision || record.review?.approval || (record.runs ?? []).some((run) => run.stage === "committee"));
  const { selected, menu } = casePicker(records, selection, "committee");
  const runs = selected?.runs ?? [];
  const decisionRun = runs.find((run) => run.runId === selected?.decision?.runId)
    ?? runs.find((run) => run.stage === "committee");
  const opinions = runs.filter((run) => run.stage === "analysis");
  const risks = runs.filter((run) => run.stage === "risk");
  return el("div", { class: "stack" },
    heading("投資委員会", "担当者の意見、反証、委員会の付議、ユーザー決裁を確認できます。"),
    menu,
    selected ? panel("付議と決裁", selectedHeader(data, selected),
      decisionDetails(selected),
      decisionRun ? committeeArtifact(data, decisionRun) : empty("委員会の成果物は未記録です。"),
      link("担当タスクを見る", `#cases?case=${encodeURIComponent(selected.caseId)}`),
    ) : empty("実行履歴のある投資委員会はありません。"),
    selected && panel("担当者の意見",
      opinions.length ? el("div", { class: "stack" }, ...opinions.map((run) => committeeArtifact(data, run)))
        : empty("一次分析の記録はありません。")),
    selected && panel("リスク管理・レッドチームの指摘",
      risks.length ? el("div", { class: "stack" }, ...risks.map((run) => committeeArtifact(data, run)))
        : empty("リスク検証の記録はありません。")),
    selected && panel("事後検証", reviewDetails(selected)),
    legacyCommittee(data.committee),
  );
}
