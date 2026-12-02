import { badge, date, el, empty, heading, link, number, panel, percent } from './ui.js';

const isNumber = Number.isFinite;
const gradeLabels = {
  probation: '試用・観察中',
  new_hire_probation: '試用・観察中',
  tracking_new: '新設・観察中',
  active: '評価対象',
  needs_improvement: '改善観察中',
  pending: '評価保留',
  provisional: '暫定',
};

function sourceLink(path, label = '原資料') {
  if (typeof path !== 'string') return null;
  const normalized = path.replace(/^\.\.\/\.\.\//, '');
  if (!/^(investment-company|stock-dashboard)\/[\w./-]+$/.test(normalized) || normalized.split('/').includes('..')) return null;
  return link(label, `../../${normalized}`);
}

function dataTable(columns, rows) {
  return el('div', { class: 'table-wrap', tabindex: '0', 'aria-label': columns.join('・') },
    el('table', { class: 'data-table' },
      el('thead', {}, el('tr', {}, ...columns.map(label => el('th', { scope: 'col' }, label)))),
      el('tbody', {}, ...rows.map(([title, ...cells]) =>
        el('tr', {}, el('th', { scope: 'row' }, title), ...cells.map(value => el('td', {}, value)))))));
}

function definitionRows(rows) {
  return el('dl', { class: 'detail-grid' }, ...rows.flatMap(([label, value]) =>
    [el('dt', {}, label), el('dd', {}, value ?? '—')]));
}

function employeeLink(employee) {
  return link(`No.${employee.id} ${employee.title}`, `#people?employee=${employee.id}`);
}

function scoreLabel(row) {
  if (!isNumber(row.score)) return badge('未採点');
  if (row.formalGrade) return badge(`${number(row.score)}点・正式 ${row.formalGrade}`, 'success');
  return badge(`${number(row.score)}点・暫定${row.grade ? ` ${row.grade}` : ''}`, 'info');
}

function processObservations(observations) {
  const effects = {
    changed: '判断を変更', confirmed: '判断の根拠を確認', blocked: '根拠不足やリスクのため保留',
    no_additional_value: '新たな寄与は確認できず',
  };
  return el('section', { class: 'stack' },
    el('h3', {}, '案件でのプロセス検証'),
    ...observations.map(observation => el('details', { class: 'item' },
      el('summary', {}, `${date(observation.asOf)} ${observation.caseId}`),
      definitionRows([
        ['実行ID', observation.runId],
        ['所見', Array.isArray(observation.findings) ? observation.findings.join('。') : observation.findings],
        ...(effects[observation.decisionEffect] ? [['判断への影響', effects[observation.decisionEffect]]] : []),
        ['改善指示', observation.improvementAction],
      ]),
      link('案件を確認', `#cases?case=${encodeURIComponent(observation.caseId)}`))));
}

function selectedEmployee(employees, selected) {
  if (!selected) return empty('社員を選択すると、評価推移と改善指示を表示します。');
  const history = selected.weeklyHistory ?? [];
  const selector = el('select', { id: 'review-employee' }, ...employees.map(employee =>
    el('option', { value: String(employee.id) }, `No.${employee.id} ${employee.title}`)));
  selector.value = String(selected.id);
  selector.addEventListener('change', () => {
    location.hash = `people?employee=${encodeURIComponent(selector.value)}`;
  });

  return el('div', { class: 'stack' },
    el('label', { for: 'review-employee' }, '社員を選択'),
    selector,
    el('div', { class: 'cluster' }, scoreLabel(selected),
      selected.status ? badge(gradeLabels[selected.status] ?? selected.status) : null),
    definitionRows([
      ['担当機会', isNumber(selected.opportunityCount) ? number(selected.opportunityCount) : '—'],
      ['評価証拠', isNumber(selected.evidenceCount) ? `${number(selected.evidenceCount)}件` : '—'],
      ['改善指示', selected.improvementAction],
      ['組織上の提案', selected.recommendedAction],
    ]),
    el('h3', {}, '週次評価の推移'),
    history.length ? dataTable(['週', '点数', '評価', '出典'], history.map(row => [
      row.week,
      isNumber(row.score) ? el('div', { class: 'cluster' }, `${number(row.score)}点`,
        el('meter', { min: '0', max: '100', value: String(row.score), 'aria-label': `${row.week}の評価点` })) : '未採点',
      row.grade ?? '—',
      sourceLink(row.source) ?? '—',
    ])) : empty('週次の評価記録はありません。'),
    selected.observations?.length ? processObservations(selected.observations) : null);
}

function departmentResults(departments, employees) {
  return dataTable(['部署', '評価対象', '平均点'], departments.map(department => {
    const scored = employees.filter(employee => department.members.includes(employee.id) && isNumber(employee.score));
    const average = scored.length ? scored.reduce((sum, employee) => sum + employee.score, 0) / scored.length : null;
    return [department.name, `${scored.length} / ${department.members.length}名`, average === null ? '未採点' : number(Math.round(average * 10) / 10)];
  }));
}

function improvementDetails(hr, employees) {
  const improvements = hr.improvements ?? [];
  const displayName = id => {
    const person = employees.find(employee => employee.id === id);
    return person ? employeeLink(person) : `No.${id}`;
  };
  return el('div', { class: 'stack' },
    improvements.length ? el('div', { class: 'stack' }, ...improvements.map(trial =>
      el('details', { class: 'item' },
        el('summary', {}, trial.title, ' ', badge(trial.status === 'active_trial' ? '改善試行中' : trial.status ?? '記録済み')),
        definitionRows([
          ['担当', trial.owners?.length ? el('div', { class: 'cluster' }, ...trial.owners.map(displayName)) : null],
          ['変更内容', trial.change],
          ['根拠', Array.isArray(trial.evidence) ? trial.evidence.join('。') : trial.evidence],
          ['成功基準', trial.successMetric],
        ])))) : empty('組織全体の改善試行は記録されていません。'),
    el('h3', {}, '教育履歴'),
    hr.training?.length ? dataTable(['教育', '対象', '記録日', '状態', '出典'], hr.training.map(item => [
      item.title,
      isNumber(item.employeeId) ? displayName(item.employeeId) : '—',
      item.date ? date(item.date) : '—',
      item.status ?? '—',
      sourceLink(item.source) ?? '—',
    ])) : empty('教育の実施を確認できる記録はありません。'));
}

function personnelProposals(proposals) {
  const types = {
    workflow_not_merger: '業務改善',
    role_boundary: '役割分担',
    oversight: '監督体制',
    formal_reorganization_deferred: '配置・統合の検討は保留',
  };
  return el('div', { class: 'stack' },
    proposals?.length ? el('ul', { class: 'stack' }, ...proposals.map(item =>
      el('li', { class: 'item' },
        el('strong', {}, item.proposal),
        el('div', { class: 'cluster' },
          item.status || item.type ? badge(item.status ?? types[item.type] ?? item.type) : null,
          item.approvalRequired ? badge('ユーザー承認が必要', 'warning') : null,
          sourceLink(item.source))))) : empty('昇格・配置転換の提案記録はありません。'));
}

export function people(data, selection) {
  const hr = data.hr ?? {};
  const organization = data.organization ?? {};
  const reviews = new Map((hr.employees ?? []).map(review => [review.id, review]));
  const employees = (organization.agents ?? []).map(employee => ({ ...employee, ...reviews.get(employee.id) }));
  const scored = employees.filter(employee => isNumber(employee.score)).sort((left, right) => right.score - left.score || left.id - right.id);
  const rankedScores = [...new Set(scored.map(employee => employee.score))];
  const selected = employees.find(employee => String(employee.id) === String(selection)) ?? employees[0];
  return el('div', { class: 'stack' },
    heading('人事管理', '当時入手できた証拠と担当機会をもとに、評価と改善を確認します。'),
    el('div', { class: 'cluster' },
      badge(hr.formalGradesAssigned ? '正式評価あり' : '正式評価未確定', hr.formalGradesAssigned ? 'success' : 'warning'),
      hr.asOf ? el('span', {}, `評価基準日 ${date(hr.asOf)}`) : null,
      sourceLink(hr.source, '評価原本'),
      sourceLink('investment-company/hr/evaluation-policy.md', '評価方針')),
    el('div', { class: 'grid' },
      panel('個人別評価', selectedEmployee(employees, selected)),
      panel('部署別評価',
        departmentResults(organization.departments ?? [], employees),
        el('p', { class: 'muted' }, '平均点は採点済みの社員のみ。評価機会が少ない部署もあります。'))),
    panel('社員評価一覧',
      el('p', { class: 'muted' }, `採点あり ${scored.length}名・未採点 ${employees.length - scored.length}名。暫定点は人事決定にそのまま使用しません。`),
      employees.length ? dataTable(['順位', '社員', '点数・区分', '証拠 / 機会'],
        [...scored, ...employees.filter(employee => !isNumber(employee.score))].map(employee => [
          isNumber(employee.score) ? number(rankedScores.indexOf(employee.score) + 1) : '—',
          employeeLink(employee),
          scoreLabel(employee),
          `${number(employee.evidenceCount)} / ${number(employee.opportunityCount)}`,
        ])) : empty('社員評価を取得できませんでした。')),
    el('div', { class: 'grid' },
      panel('改善指示と教育履歴', improvementDetails(hr, employees)),
      panel('昇格・配置転換の検討', personnelProposals(hr.proposals))));
}

function calls(hits, count) {
  if (!isNumber(count)) return '—';
  return isNumber(hits) ? `${number(hits)} / ${number(count)}` : `— / ${number(count)}`;
}

function modelPeriods(models, key) {
  const rows = models.flatMap(model => (model[key] ?? []).map(row => [
    el('span', {}, row.period, el('small', {}, ` No.${model.id}`)),
    calls(row.directionHits, row.directionCalls),
    percent(row.directionHitRate),
    number(row.tradeCount),
    percent(row.cumulativeReturn),
    percent(row.winRate),
  ]));
  return rows.length ? dataTable(['期間・モデル', '方向の的中 / 対象', '方向的中率', '仮想取引数', '仮想損益率', '仮想勝率'], rows)
    : empty('比較可能な期間別成績はありません。');
}

export function models(data) {
  const benchmark = data.models ?? {};
  const entries = benchmark.models ?? [];
  const sufficient = entries.length === 3 && entries.every(model => isNumber(model.directionCalls) && model.directionCalls >= 5);
  return el('div', { class: 'stack' },
    heading('投資家モデル比較', '同じ情報時点と候補から得た方向予測と、約定条件を確認できる仮想取引を比較します。'),
    el('div', { class: 'cluster' },
      badge('方向検証・仮想取引', 'info'),
      benchmark.asOf ? el('span', {}, `集計基準日 ${date(benchmark.asOf)}`) : null,
      sourceLink(benchmark.source, 'モデル原本'),
      sourceLink('investment-company/investor-models/methodology.md', '比較ルール'),
      link('実績損益を見る', '#overview')),
    panel('方向予測の比較',
      el('p', { class: 'muted' }, sufficient
        ? `採用対象 ${number(benchmark.eligibleDays)}日。同じ取引日の始値から終値までの値動きと、TOPIXとの差で評価します。`
        : `採用対象 ${number(benchmark.eligibleDays)}日。各モデルの比較可能な方向予測が5件に達するまで優劣を保留します。`),
      entries.length ? dataTable(['モデル', '方向の的中 / 対象', '方向的中率', '対TOPIXの的中 / 対象', '対TOPIX的中率'],
        entries.map(model => [
          model.title,
          calls(model.directionHits, model.directionCalls),
          percent(model.directionHitRate),
          calls(model.relativeHits, model.relativeCalls),
          percent(model.relativeHitRate),
        ])) : empty('モデルの比較記録はありません。')),
    panel('仮想取引の成績',
      el('p', { class: 'muted' }, `全3モデルの共通採用日 ${number(benchmark.simulationDays)}日`),
      entries.length ? el('div', { class: 'grid' }, ...entries.map(model =>
        el('section', { class: 'item' },
          el('h3', {}, model.title),
          definitionRows([
            ['仮想取引数', number(model.tradeCount)],
            ['累積損益率', percent(model.cumulativeReturn)],
            ['勝率', percent(model.winRate)],
            ['シャープレシオ', number(model.sharpe)],
            ['最大ドローダウン', percent(model.maxDrawdown)],
            ['期待値（1取引あたり）', percent(model.expectancy)],
            ['判断の再現性', percent(model.reproducibility)],
          ])))) : empty('仮想取引の記録はありません。'),
      el('p', { class: 'muted' }, '— は算定に必要な情報や標本が足りない項目です。'),
      benchmark.simulationExcluded?.length ? el('details', { class: 'item' },
        el('summary', {}, '仮想取引の除外理由'),
        dataTable(['対象日', '除外理由'], benchmark.simulationExcluded.map(row => [date(row.date), row.reason]))) : null),
    el('div', { class: 'grid' },
      panel('週次の成績', modelPeriods(entries, 'weekly')),
      panel('月次の成績', modelPeriods(entries, 'monthly'))),
    panel('比較対象外の記録',
      benchmark.excluded?.length ? dataTable(['対象日', '除外理由'],
        benchmark.excluded.map(row => [date(row.date), Array.isArray(row.reason) ? row.reason.join('、') : row.reason])) :
        empty('比較対象外の記録はありません。')));
}
