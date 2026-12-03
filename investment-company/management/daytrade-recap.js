const latestPath = "stock-dashboard/data/daytrade-latest.json";
const dayPattern = /^\d{4}-\d{2}-\d{2}$/;
const codePattern = /^[0-9A-Z]{4}$/;
const levels = new Intl.NumberFormat("ja-JP", { maximumFractionDigits: 2 });
const changes = new Intl.NumberFormat("ja-JP", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const modelLabels = new Map([[35, "初心者"], [36, "玄人"], [37, "機関"]]);
const directionLabels = new Map([["UP", "上昇"], ["DOWN", "下落"], ["ABSTAIN", "保留"]]);

function validSources(values) {
  return (Array.isArray(values) ? values : [values]).filter(value => {
    if (typeof value !== "string") return false;
    try {
      const url = new URL(value);
      return url.protocol === "https:" && !url.username && !url.password;
    } catch {
      return false;
    }
  });
}

function prices(row, sources) {
  if (!row || !Number.isFinite(row.open) || !Number.isFinite(row.close) ||
      row.open <= 0 || row.close <= 0 || sources.length === 0) return null;
  return { open: row.open, close: row.close, change: (row.close - row.open) / row.open, sources };
}

function resultRows(record, day) {
  if (record?.date !== day || !Array.isArray(record.candidates)) return new Map();
  const rows = new Map();
  const duplicates = new Set();
  for (const row of record.candidates) {
    if (!row || typeof row !== "object") continue;
    const code = String(row.code ?? "");
    if (rows.has(code)) duplicates.add(code);
    rows.set(code, row);
  }
  for (const code of duplicates) rows.delete(code);
  return rows;
}

function modelSummary(record, day, codes) {
  if (record?.date !== day || !Array.isArray(record.modelPredictions)) return null;
  const summaries = [];
  for (const [id, label] of modelLabels) {
    const model = record.modelPredictions.find(row => row?.agentId === id);
    const opinions = resultRows({ date: day, candidates: model?.predictions }, day);
    const counts = new Map();
    for (const code of codes) {
      const direction = directionLabels.get(opinions.get(code)?.direction);
      if (direction) counts.set(direction, (counts.get(direction) ?? 0) + 1);
    }
    if (counts.size) summaries.push(`${label} ${[...counts].map(([direction, count]) => `${direction}${count}`).join("・")}`);
  }
  if (!summaries.length) return null;
  const label = record.benchmarkEligible === true && record.predictionLockedAt ? "朝のモデル記録" : "朝のモデル参考記録（正式比較の対象外）";
  return `${label} ${summaries.join(" / ")}`;
}

export async function loadDaytradeRecap(read) {
  const latest = await read(latestPath);
  const day = latest?.date;
  if (!dayPattern.test(day ?? "")) return null;
  const forecastPath = `investment-company/hr/activity/${day}/daytrade.json`;
  const reviewPath = `investment-company/market-intelligence/${day}-close-review.json`;
  const hrReviewPath = `investment-company/hr/activity/${day}/market-close-review.json`;
  const verifiedPath = `investment-company/market-intelligence/${day}-verified-prices.json`;
  const modelPath = `investment-company/investor-models/predictions/${day}.json`;
  const readOptional = path => read(path).catch(() => null);
  const [archive, review, verified, models] = await Promise.all([
    readOptional(forecastPath), readOptional(reviewPath), readOptional(verifiedPath), readOptional(modelPath),
  ]);
  const selectedForecast = archive?.date === day && Array.isArray(archive.candidates) && archive.candidates.length
    ? archive : latest;
  if (!Array.isArray(selectedForecast.candidates)) return null;
  const reviewFallback = review?.date === day ? null : await readOptional(hrReviewPath);
  const selectedReview = review?.date === day ? review : reviewFallback;
  const marketRows = resultRows(selectedReview, day);
  const supplementalRows = resultRows(verified, day);
  const noVerifiedPrices = /^0(?:\/\d+)?$/.test(String(selectedReview?.verifiedOHLC));
  const seenCodes = new Set();
  const candidates = [];
  for (const candidate of selectedForecast.candidates) {
    if (!candidate || typeof candidate !== "object") continue;
    const code = String(candidate.code ?? "");
    if (!codePattern.test(code) || seenCodes.has(code)) continue;
    seenCodes.add(code);
    const market = marketRows.get(code);
    const supplement = supplementalRows.get(code);
    const sources = validSources(market?.source ?? market?.sources);
    const certified = noVerifiedPrices || market?.marketPriceVerified === false
      ? null : prices(market, sources);
    const supplementaryPrices = supplement?.verified === true
      ? prices(supplement, validSources(supplement.sources)) : null;
    // Conflicting observations need a separate review; neither source wins by precedence.
    const conflicts = certified && supplementaryPrices &&
      (certified.open !== supplementaryPrices.open || certified.close !== supplementaryPrices.close);
    candidates.push({
      code, name: typeof candidate.name === "string" ? candidate.name : "",
      hypothesis: typeof candidate.thesis === "string" && candidate.thesis.trim() ? candidate.thesis : "仮説の記録なし",
      condition: candidate.condition || null,
      skip: candidate.skip || null,
      quote: conflicts ? null : certified ?? supplementaryPrices,
      priceStatus: conflicts ? "conflict" : "unverified",
      conditionConfirmed: market?.entryConditionVerified === true,
    });
  }
  if (candidates.length === 0) return null;
  return {
    date: day,
    candidates,
    marketConfirmed: candidates.filter(candidate => candidate.quote).length,
    conditionsConfirmed: candidates.filter(candidate => candidate.conditionConfirmed).length,
    forecastSource: selectedForecast === archive ? forecastPath : latestPath,
    reviewSource: selectedReview?.date === day ? (selectedReview === review ? reviewPath : hrReviewPath) : null,
    verifiedSource: verified?.date === day ? verifiedPath : null,
    models: modelSummary(models, day, seenCodes),
    modelSource: models?.date === day ? modelPath : null,
  };
}

export function priceResult(candidate) {
  if (!candidate.quote) return candidate.priceStatus === "conflict" ? "始値・終値の出典が不一致" : "同日の始値・終値を未確認";
  const { open, close, change } = candidate.quote;
  return `${levels.format(open)}円 → ${levels.format(close)}円（${changes.format(change)}）`;
}

export function recapHeadline(recap) {
  const count = recap.candidates.length;
  const rose = recap.candidates.filter(candidate => candidate.quote?.change > 0).length;
  const result = recap.marketConfirmed ? `確認済み${recap.marketConfirmed}銘柄中${rose}銘柄が上昇` : "同日の価格は未確認";
  return `${result} · 条件成立確認 ${recap.conditionsConfirmed}/${count}銘柄`;
}

export function conditionResult(candidate) {
  return candidate.conditionConfirmed ? "条件成立を確認" : "条件成立は未確認";
}

export function recapMarkdown(recap, sourceBase) {
  const sources = sourceBase ? [
    ["朝の原本", recap.forecastSource], ["引け後の原本", recap.reviewSource], ["追加照合", recap.verifiedSource],
    ["モデル記録", recap.modelSource],
  ].filter(([, path]) => path).map(([label, path]) => `[${label}](${new URL(path, sourceBase)})`) : [];
  return [
    `**${recap.date} デイトレの仮説と結果**`,
    recapHeadline(recap),
    ...(recap.models ? [recap.models] : []),
    "",
    ...recap.candidates.map(row =>
      `- ${row.code} ${row.name}｜仮説 ${row.hypothesis}｜始値→終値 ${priceResult(row)}｜${conditionResult(row)}`),
    "",
    "株価の動きは市場実測。売買の約定・損益は別途確認。",
    ...(sources.length ? ["", sources.join(" · ")] : []),
  ].join("\n");
}
