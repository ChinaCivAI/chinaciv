// City View "分区" (districts of a city in the administrative sense: 区): the district-level section for a city that has
// a detail file (web/data/city_detail_<code>.json, built by pipeline/build/city_detail.py; today 上海, 北京 and Guangdong's 21
// cities; a file may leave a block out: a Guangdong city has no history and, without county tables, no districts, and then no table or
// bars appear; the districts may name their own `title` and `row_label`, "县（市、区）"). Not to be
// confused with districts.js, which holds the US-style industry "districts" that are switched off for China.
//
//   hasQuxian(index, code) → boolean              the index (city_detail.json) lists the city
//   detailName(code) → "city_detail_<code>"       the name for app.loadData
//   fmt(v, d)   → "无数据" | "1,234.50"           numbers; null / NaN is 无数据, never 0
//   sortRows(rows, key, dir) → rows               a copy; null last in either direction; names by Chinese collation
//   econLinks(economy) → links to the original tables
//   tableHtml(doc, sort) / economyHtml / barsHtml / factsHtml / historyHtml / quxianHtml(doc, sort)
//   mountQuxian(host, doc)                        fills `host` and wires the sort buttons and the optional question
//   findMeasures / leaders / questionHtml         the question "哪个区住的人最多？哪个区的老年人口占比最高？" (see below)
//   parseQ / getQ / setQ / onQChange              its state, one URL value: &q=pop | &q=old
//
// Everything printed comes from the file: nothing is computed here except the bar lengths (a bar is a value over the
// largest value), and a sort never changes a number. Every block ends with its own source line.
import { esc } from "../../format.js";
import { bar } from "./charts.js";

const NONE = "无数据";

export const detailName = (code) => `city_detail_${code}`;
export const hasQuxian = (index, code) => !!index && Array.isArray(index.ids) && index.ids.includes(String(code));

/** A number as text, with thousands separators and `d` decimals; null, undefined and NaN are 无数据. */
export function fmt(v, d = 0) {
  if (v == null || typeof v !== "number" || Number.isNaN(v)) return NONE;
  return v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
}

// Decimals shown per column key (the file's own precision); a column may state its own `decimals` (北京's 万人 columns: 1).
const DECIMALS = { share2020: 1, area_km2: 2, pop2023_wan: 2, migrants_wan: 2, revenue: 2, age60: 1 };
const cellText = (key, v, col) => (v == null ? NONE : key === "share2020" || key === "age60" ? `${fmt(v, DECIMALS[key])}%` : fmt(v, col?.decimals ?? DECIMALS[key] ?? 0));

/**
 * Rows sorted by a column key. Missing values (null) go last whichever way it sorts; "name" sorts by Chinese pinyin
 * collation; ties keep the file's order. Returns a new array.
 */
export function sortRows(rows, key, dir = "desc") {
  const sign = dir === "asc" ? 1 : -1;
  const idx = new Map(rows.map((r, i) => [r, i]));
  return [...rows].sort((a, b) => {
    const x = a[key], y = b[key];
    if (x == null && y == null) return idx.get(a) - idx.get(b);
    if (x == null) return 1;
    if (y == null) return -1;
    const c = typeof x === "string" ? x.localeCompare(y, "zh-Hans-CN") : x - y;
    return c ? sign * c : idx.get(a) - idx.get(b);
  });
}

export const DEFAULT_SORT = { key: "pop2020", dir: "desc" };
/** The sort a file opens with: by 七普 population where it has that column, else by its first column, high to low. */
export const defaultSort = (doc) => {
  const cols = doc?.districts?.columns || [];
  return cols.some((c) => c.key === DEFAULT_SORT.key) || !cols.length ? DEFAULT_SORT : { key: cols[0].key, dir: "desc" };
};
const hasPop = (doc) => !!doc?.districts?.columns?.some((c) => c.key === "pop2020");

/** The next sort after a click on a column: the same column flips, a new column starts high-to-low (names A-to-Z). */
export function nextSort(sort, key) {
  if (sort.key === key) return { key, dir: sort.dir === "desc" ? "asc" : "desc" };
  return { key, dir: key === "name" ? "asc" : "desc" };
}

const srcLine = (text) => `<p class="cv-note cv-src">来源：${esc(text)}</p>`;
const notes = (list) => (list || []).map((t) => `<p class="cv-note">${esc(t)}</p>`).join("");

// --- the table of districts ----------------------------------------------------------------------------------------
export function tableHtml(doc, sort = defaultSort(doc), hl = null) {
  const d = doc.districts;
  const rowLabel = d.row_label || "区";
  const rows = sortRows(d.rows, sort.key, sort.dir);
  const arrow = (k) => (sort.key === k ? (sort.dir === "desc" ? "▼" : "▲") : "");
  const on = (k) => (hl && hl.key === k ? " cv-qx-hl" : "");
  const th = (k, label, sub, tip, first) => `<th scope="col"${(first ? "cv-qx-first" : "") + on(k) ? ` class="${((first ? "cv-qx-first" : "") + on(k)).trim()}"` : ""} aria-sort="${
    sort.key === k ? (sort.dir === "desc" ? "descending" : "ascending") : "none"}"><button type="button" class="cv-qx-sort" data-sort="${k}"${
    tip ? ` title="${esc(tip)}"` : ""}><span>${esc(label)}</span>${sub ? `<small>${esc(sub)}</small>` : ""}<i aria-hidden="true">${arrow(k)}</i></button></th>`;
  const head = th("name", rowLabel, "", `按${rowLabel}名排序`, true) + d.columns.map((c) => th(c.key, c.label, c.derived ? `推算 · ${c.unit}` : c.basis ? `${c.basis} · ${c.unit}` : c.unit, c.tip)).join("");
  const body = rows.map((r) => `<tr${hl && hl.leaders.has(r) ? ` class="cv-qx-lead"` : ""}><th scope="row" class="cv-qx-first">${esc(r.name)}</th>${
    d.columns.map((c) => {
      const cls = [r[c.key] == null ? "cv-qx-none" : "", on(c.key).trim()].filter(Boolean).join(" ");
      return `<td${cls ? ` class="${cls}"` : ""}>${cellText(c.key, r[c.key], c)}</td>`;
    }).join("")}</tr>`).join("");
  return `<div class="cv-qx-scroll" tabindex="0" role="region" aria-label="${esc(doc.name)}${d.row_label ? "各" + esc(d.row_label) : "各区"}数据表，可左右滑动，点列名排序">
    <table class="cv-qx-t"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

// --- population bars ----------------------------------------------------------------------------------------------
export function barsHtml(doc) {
  const rows = sortRows(doc.districts.rows, "pop2020", "desc");
  const max = rows.find((r) => r.pop2020 != null)?.pop2020 || 1;
  return `<div class="cv-qx-bars" role="list" aria-label="各区七普常住人口">${rows.map((r) => `<div class="cv-qx-br" role="listitem">
      <span class="cv-qx-bn">${esc(r.name)}</span>${bar(r.pop2020 == null ? 0 : r.pop2020 / max, "var(--sc, #c9a45c)")}
      <span class="cv-qx-bv">${r.pop2020 == null ? NONE : `${fmt(r.pop2020 / 10000, 1)} 万`}</span></div>`).join("")}</div>`;
}

// --- 2023 economy: the districts with a bulletin figure (the budget revenue is a column of the main table) ------------
// a metric may state its own `decimals` (北京's 万元 figures shifted to 亿元 keep every digit: 4); 上海's show 2
function econCell(m, v) {
  if (v.value == null) return `<td class="cv-qx-none">${NONE}${v.held_back ? `<small>未采用</small>` : ""}</td>`;
  return `<td>${fmt(v.value, m.decimals ?? 2)}</td>`;
}
export function economyHtml(doc) {
  const e = doc.economy;
  const head = `<th scope="col" class="cv-qx-first cv-qx-plain">区</th>${e.metrics.map((m) => `<th scope="col" class="cv-qx-plain"${m.tip ? ` title="${esc(m.tip)}"` : ""}>${esc(m.label)}<small>${esc(m.unit)}</small></th>`).join("")}`;
  const body = e.rows.map((r) => `<tr><th scope="row" class="cv-qx-first">${esc(r.name)}</th>${e.metrics.map((m) => econCell(m, r.values[m.key])).join("")}</tr>`).join("");
  return `<div class="cv-qx-scroll" tabindex="0" role="region" aria-label="${esc(doc.name)}部分区的 2023 年经济数字，可左右滑动">
    <table class="cv-qx-t cv-qx-econ"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

// --- city-wide indicators ----------------------------------------------------------------------------------------
export function factsHtml(doc) {
  const stat = (i) => `<div class="cv-stat" title="${esc(i.table)}">
      <div class="cv-stat-top"><span class="sl">${esc(i.label)}</span>
      <span class="sv"><b>${esc(fmtText(i.text))}</b><small>${esc(i.unit)}</small></span>
      <small class="cv-qx-tb">${i.year} 年 · ${esc(i.table_no)}</small></div></div>`;
  const rows = doc.indicators.rows;
  const groups = doc.indicators.groups || [...new Set(rows.map((r) => r.group))];
  return groups.filter((g) => rows.some((r) => r.group === g)).map((g) => `<h5 class="cv-qx-g">${esc(g)}</h5>
    <div class="cv-qx-facts">${rows.filter((r) => r.group === g).map(stat).join("")}</div>`).join("");
}
/** A number given as text keeps its own decimals ("831.00" stays "831.00"), with thousands separators on the integer part. */
export function fmtText(text) {
  const m = /^(-?)(\d+)(\.\d+)?$/.exec(String(text).trim());
  if (!m) return String(text);
  return `${m[1]}${m[2].replace(/\B(?=(\d{3})+(?!\d))/g, ",")}${m[3] || ""}`;
}

// --- population history: 1953-2023, census counts and year-end figures, each in its own unit -------------------------------
/** Bar length only: a 人 figure is divided by 10,000 so both units share one scale. Never printed. */
export const wanForBar = (h) => (h.value == null ? 0 : h.unit === "人" ? h.value / 10000 : h.value);
const histValue = (h) => (h.value == null ? NONE : h.unit === "人" ? fmt(h.value) : fmtText(h.text));
export function historyHtml(doc) {
  const rows = doc.history.rows;
  const max = Math.max(...rows.map(wanForBar)) || 1;
  const split = doc.history.split === true; // 北京: two kinds of point, kept in two groups, each row labelled with the file's 口径
  const row = (r) => `<div class="cv-qx-br${r.census ? " cv-qx-cen" : ""}" role="listitem"${split ? ` title="${esc(r.basis)}"` : ""}>
      <span class="cv-qx-bn">${r.year}<small>${split ? esc(r.basis.split("（")[0]) : r.census ? "人口普查" : "年末常住"}</small></span>
      ${bar(wanForBar(r) / max, r.census ? "var(--sc, #c9a45c)" : "rgba(201,164,92,.45)")}
      <span class="cv-qx-bv">${histValue(r)}<small>${r.value == null ? "" : esc(r.unit)}</small></span></div>`;
  const list = (rs, label) => `<div class="cv-qx-bars cv-qx-hist" role="list" aria-label="${esc(label)}">${rs.map(row).join("")}</div>`;
  const span = `${rows[0]?.year ?? ""} 至 ${Math.max(...rows.map((r) => r.year))} 年`;
  if (split) {
    return `<h5 class="cv-qx-g">人口普查数（普查时点）</h5>${list(rows.filter((r) => r.census), "历次人口普查常住人口")}
      <h5 class="cv-qx-g">年末常住人口</h5>${list(rows.filter((r) => !r.census), "历年年末常住人口")}`;
  }
  return `<p class="cv-note cv-qx-key"><i class="cv-qx-k1"></i>人口普查数 <i class="cv-qx-k2"></i>年末常住人口（年鉴）</p>${list(rows, `${span}常住人口`)}`;
}

/** The years a history covers, for its heading ("1953—2023"). */
export const historySpan = (doc) => {
  const ys = doc.history.rows.map((r) => r.year);
  return `${Math.min(...ys)}—${Math.max(...ys)}`;
};

// --- the optional question ------------------------------------------------------------------------------------------
// "哪个区住的人最多？哪个区的老年人口占比最高？": two buttons switch the table's highlighted measure between the resident
// population and the 60+ share. It is offered only when the file says both columns are from the SAME year (a column's
// own `year`, else the year its tip or label names); a column with no stated year is never guessed, so nothing shows.
// Nothing is computed: a leader is the row holding the largest stored value; the share is the file's own (推算) column.
const POP_KEY = /^pop/;
const OLD_KEY = "age60";
const num = (v) => typeof v === "number" && Number.isFinite(v);

/** The year a column states: its `year`, else the first "2020 年" in its tip, else in its label; null when none. */
export function colYear(c) {
  if (Number.isInteger(c?.year)) return c.year;
  const m = /(\d{4})\s*年/.exec(String(c?.tip || "")) || /(\d{4})\s*年/.exec(String(c?.label || ""));
  return m ? +m[1] : null;
}

/**
 * The two measures of a district table, or null. {pop, old}: each {q, key, col, year}. The share column must state a
 * year and a population column from that same year must exist; both need at least one stored value.
 */
export function findMeasures(doc) {
  const cols = doc?.districts?.columns, rows = doc?.districts?.rows;
  if (!Array.isArray(cols) || !Array.isArray(rows)) return null;
  const has = (k) => rows.some((r) => num(r[k]));
  const oc = cols.find((c) => c.key === OLD_KEY);
  const year = colYear(oc);
  if (!oc || !year || !has(OLD_KEY)) return null;
  const pc = cols.find((c) => POP_KEY.test(c.key) && colYear(c) === year && has(c.key));
  if (!pc) return null;
  return { pop: { q: "pop", key: pc.key, col: pc, year }, old: { q: "old", key: oc.key, col: oc, year } };
}

/** The rows holding the largest value of `key` (all of them on a tie) and how many rows have a value at all. */
export function leaders(rows, key) {
  const have = rows.filter((r) => num(r[key]));
  if (!have.length) return { rows: [], n: 0, value: null };
  const top = Math.max(...have.map((r) => r[key]));
  return { rows: have.filter((r) => r[key] === top), n: have.length, value: top };
}

export const parseQ = (v) => (v === "pop" || v === "old" ? v : null);

// State, kept at module level so a link can set it before the file has loaded. `code` is the city it belongs to.
const qs = { q: null, code: null, mounted: null, subs: new Set() };
/** The chosen measure for the URL, or null (also null for another city's state). */
export const getQ = (code) => (qs.code && code && qs.code !== String(code) ? null : qs.q);
/** Set from the URL: unknown values are ignored (the question is cleared). */
export function setQ(v) {
  qs.q = parseQ(v);
  qs.code = null;
  qs.mounted?.apply(qs.q);
}
export const onQChange = (fn) => (qs.subs.add(fn), () => qs.subs.delete(fn));
const emitQ = () => qs.subs.forEach((f) => f());

const QUESTION = "哪个区住的人最多？哪个区的老年人口占比最高？";
const buttonLabel = (m) => (m.q === "pop" ? `${m.col.label}（${m.year} 年）` : `${m.col.label}占比（${m.year} 年）`);

/** The line above the table for a chosen measure: leader(s), value, unit, year, the column's source, how many have data. */
export function answerHtml(doc, m) {
  const L = leaders(doc.districts.rows, m.key);
  if (!L.rows.length) return "";
  const c = m.col;
  const unit = c.unit === "%" ? "" : ` ${esc(c.unit)}`;
  const val = `${cellText(m.key, L.value, c)}${unit}${c.derived ? "（推算）" : ""}`;
  const what = m.q === "pop" ? `${c.label}最多` : `${c.label}占比最高`;
  return `<p class="cv-note cv-qx-ans" aria-live="polite"><b>${L.rows.map((r) => esc(r.name)).join("、")}</b> · ${esc(what)}：${val} · ${m.year} 年`
    + `${c.tip ? ` · 来源：${esc(c.tip)}` : ""} · 共 ${L.n} 个区有数据${L.n < doc.districts.rows.length ? `（其余 ${doc.districts.rows.length - L.n} 个为无数据）` : ""}</p>`;
}

/** The question block ("" when the file lacks a same-year pair); `q` the chosen measure; `shown` false once dismissed. */
export function questionHtml(doc, q = null, shown = true) {
  const ms = findMeasures(doc);
  if (!ms) return "";
  if (!shown) return `<div class="cv-qx-q cv-qx-qoff"><button type="button" class="btn" data-qshow>问一问</button></div>`;
  const btn = (m) => `<button type="button" class="btn" data-q="${m.q}" aria-pressed="${q === m.q}">${esc(buttonLabel(m))}</button>`;
  return `<div class="cv-qx-q" role="group" aria-label="${QUESTION}"><p class="cv-qx-qt">${QUESTION}</p>
    <div class="cv-qx-qb">${btn(ms.pop)}${btn(ms.old)}<button type="button" class="btn cv-qx-qx" data-qclose>收起</button></div>
    ${q && ms[q] ? answerHtml(doc, ms[q]) : ""}</div>`;
}

/** The table's highlight for a chosen measure: {key, leaders:Set of rows}, or null. */
export function highlightFor(doc, q) {
  const m = findMeasures(doc)?.[q];
  return m ? { key: m.key, leaders: new Set(leaders(doc.districts.rows, m.key).rows) } : null;
}

// --- the whole section ---------------------------------------------------------------------------------------------
export function quxianHtml(doc, sort = defaultSort(doc), q = null, shown = true) {
  const d = doc.districts;
  return `<div class="cv-qx">
    ${d ? `<h4 class="cv-h4">${esc(d.title || `各区一览 · ${d.rows.length} 个区`)}</h4>
    <div data-qx-q>${questionHtml(doc, q, shown)}</div>
    <div data-qx-table>${tableHtml(doc, sort, q ? highlightFor(doc, q) : null)}</div>
    ${notes(d.notes)}${srcLine(d.source)}` : ""}
    ${hasPop(doc) ? `<h4 class="cv-h4">七普常住人口（2020 年）</h4>
    ${barsHtml(doc)}
    ${d.census_source ? srcLine(d.census_source) : ""}` : ""}
    ${doc.economy ? `<h4 class="cv-h4">${esc(doc.economy.title || `2023 年经济 · ${econCount(doc)} 个区有统计公报数字`)}</h4>
    ${economyHtml(doc)}
    ${notes(doc.economy.notes)}${srcLine(doc.economy.source)}${econLinks(doc.economy)}` : ""}
    <h4 class="cv-h4">${esc(doc.indicators.title || "全市主要指标（2023 年）")}</h4>
    ${factsHtml(doc)}
    ${notes(doc.indicators.notes)}${srcLine(doc.indicators.source)}
    ${doc.history ? `<h4 class="cv-h4">常住人口的变化（${historySpan(doc)}）</h4>
    ${historyHtml(doc)}
    ${notes(doc.history.notes)}${srcLine(doc.history.source)}` : ""}
  </div>`;
}
/** Links to the original tables (北京's yearbook: the contents page, then one per table); only http(s) links are shown. */
export function econLinks(e) {
  const a = (u, text) => (/^https?:\/\//.test(u || "") ? `<a href="${esc(encodeURI(u))}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>` : "");
  const list = [a(e.source_url, "年鉴目录 ›"), ...(e.links || []).map((l) => a(l.url, `${l.label} ›`))].filter(Boolean);
  return list.length ? `<p class="cv-note cv-src">原表：${list.join(" ")}</p>` : "";
}
/** Districts with at least one figure (the rest of the rows are shown as 无数据). */
export const econCount = (doc) => doc.economy.rows.filter((r) => Object.values(r.values).some((v) => v.value != null)).length;

/** Fill `host`; wire the sort buttons and the question (one delegated listener; only the question and table are redrawn). */
export function mountQuxian(host, doc) {
  const ms = findMeasures(doc);
  const code = String(doc.code ?? "");
  if (qs.code && qs.code !== code) qs.q = null;
  qs.code = code;
  if (!ms || !ms[qs.q]) qs.q = null; // unknown or unavailable: ignored
  let q = qs.q, shown = true;
  let sort = q ? { key: ms[q].key, dir: "desc" } : defaultSort(doc);
  host.innerHTML = quxianHtml(doc, sort, q, shown);
  const redraw = (focusSel) => {
    if (!host.querySelector("[data-qx-q]")) return; // a file without districts has nothing to redraw
    host.querySelector("[data-qx-q]").innerHTML = questionHtml(doc, q, shown);
    const slot = host.querySelector("[data-qx-table]");
    const keep = slot.querySelector(".cv-qx-scroll")?.scrollLeft || 0;
    slot.innerHTML = tableHtml(doc, sort, q ? highlightFor(doc, q) : null);
    const sc = slot.querySelector(".cv-qx-scroll");
    if (sc) sc.scrollLeft = keep;
    if (focusSel) host.querySelector(focusSel)?.focus({ preventScroll: true });
  };
  const choose = (next, byUser) => {
    q = next && ms?.[next] ? next : null;
    qs.q = q;
    if (q) { sort = { key: ms[q].key, dir: "desc" }; shown = true; }
    redraw(q ? `[data-q="${q}"]` : null);
    if (byUser) emitQ();
  };
  qs.mounted = { apply: (v) => choose(v, false) };
  if (q) host.closest?.("section")?.scrollIntoView?.({ block: "start" });
  if (!doc.districts) return; // nothing to sort or ask about
  host.addEventListener("click", (e) => {
    const t = e.target.closest?.("[data-q],[data-qclose],[data-qshow],[data-sort]");
    if (!t || !host.contains(t)) return;
    if (t.dataset.q) return choose(t.dataset.q, true);
    if (t.hasAttribute("data-qclose")) { // dismiss: the current sort stays
      q = null; qs.q = null; shown = false;
      redraw("[data-qshow]");
      return emitQ();
    }
    if (t.hasAttribute("data-qshow")) { shown = true; return redraw("[data-q]"); }
    sort = nextSort(sort, t.dataset.sort);
    const slot = host.querySelector("[data-qx-table]");
    const keep = slot.querySelector(".cv-qx-scroll")?.scrollLeft || 0;
    slot.innerHTML = tableHtml(doc, sort, q ? highlightFor(doc, q) : null);
    const sc = slot.querySelector(".cv-qx-scroll");
    if (sc) sc.scrollLeft = keep;
    slot.querySelector(`[data-sort="${sort.key}"]`)?.focus({ preventScroll: true });
  });
}
