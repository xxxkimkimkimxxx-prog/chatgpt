function append(parent, children) {
  for (const child of children) {
    if (Array.isArray(child)) append(parent, child);
    else if (child != null && child !== false) parent.append(child instanceof Node ? child : String(child));
  }
}

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value != null && value !== false) node.setAttribute(key, value === true ? "" : String(value));
  }
  append(node, children);
  return node;
}

export function panel(title, ...children) {
  return el("section", { class: "panel stack" }, el("h2", {}, title), ...children);
}

export function heading(title, intro) {
  return el("header", { class: "view-heading" },
    el("h1", {}, title), intro ? el("p", {}, intro) : null);
}

export function badge(text, tone = "neutral") {
  return el("span", { class: `badge badge-${tone}` }, text);
}

export function empty(text) {
  return el("p", { class: "empty" }, text);
}

export function link(text, href) {
  if (typeof href !== "string" || href.startsWith("//") || /[\x00-\x20\\]/.test(href)) return el("span", {}, text);
  let url;
  try {
    url = new URL(href, window.location.href);
  } catch {
    return el("span", {}, text);
  }
  const external = url.origin !== window.location.origin;
  if (url.username || url.password || (external && url.protocol !== "https:")) return el("span", {}, text);
  return el("a", { href, rel: external ? "noopener noreferrer" : null }, text);
}

const jst = new Intl.DateTimeFormat("ja-JP", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Tokyo",
});

export function date(value) {
  if (!value) return "未記録";
  if (!/^\d{4}-\d{2}-\d{2}T.+(?:Z|[+-]\d\d:\d\d)$/.test(value)) return String(value);
  const timestamp = new Date(value);
  return Number.isNaN(timestamp.valueOf()) ? String(value) : `${jst.format(timestamp)} JST`;
}

const numeric = new Intl.NumberFormat("ja-JP", { maximumFractionDigits: 2 });
const percentage = new Intl.NumberFormat("ja-JP", { style: "percent", maximumFractionDigits: 2 });

export function number(value) {
  return Number.isFinite(value) ? numeric.format(value) : "—";
}

export function percent(value) {
  return Number.isFinite(value) ? percentage.format(value) : "—";
}

export function money(value) {
  return Number.isFinite(value) ? `${numeric.format(value)}円` : "—";
}
