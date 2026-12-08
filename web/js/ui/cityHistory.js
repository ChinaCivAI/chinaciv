// 历年数据 of a 地级市 whose figures come from its provincial yearbook (today: the 21 cities of 广东, 《广东统计年鉴2025》 and 2019, and the 13 units of 湖北).
// Sibling of provinceHistory.js (which reads a 直辖市's slice of province_history.json) and written in the same style, with the
// same table classes. The block (pipeline/build/city_pages.py, load_city_history):
//   {indicators: [{key, label, unit, source, series: [{year, value}]}], notes: [..]}
// Nothing is computed: a value is the printed string, a year an indicator does not print shows "—" (never 0), and the sources and
// the yearbook's own notes are always on the page, never behind a toggle.
import { esc } from "../format.js";

export const TITLE = "历年数据";
export const DASH = "—";

/** True for this block's shape (the 直辖市 block has an object, not an array, in `indicators`). */
export const isCityHistory = (h) => !!h && Array.isArray(h.indicators);

export const MARK = "＊"; // beside a figure its source calls 初步核算; explained under the table

/** [{year, cells: [{value, note} | null, ...]}], newest year first, one cell per indicator; `note` is the words the point carries (初步核算), "" for none. */
export function cityHistoryRows(h) {
  if (!isCityHistory(h)) return [];
  const maps = h.indicators.map((i) => new Map((i.series || []).map((p) => [p.year, { value: p.value, note: p.note || "" }])));
  const years = [...new Set(maps.flatMap((m) => [...m.keys()]))].sort((a, b) => b - a);
  return years.map((year) => ({ year, cells: maps.map((m) => (m.has(year) ? m.get(year) : null)) }));
}

/** The sources that have an address, as links: "2023：<a>title</a>"; each (years, title, url) once. "" when none. */
export function sourceLinksHtml(h) {
  const seen = new Map();
  for (const i of h.indicators) for (const l of i.source_links || []) seen.set(`${l.years}\n${l.title}\n${l.url}`, l);
  if (!seen.size) return "";
  const lis = [...seen.values()].map((l) => `${esc(l.years)}：<a href="${esc(encodeURI(l.url))}" target="_blank" rel="noopener noreferrer">${esc(l.title)}</a>`);
  return `<p class="muted">来源链接：${lis.join("；")}</p>`;
}

/** The section body ("" when there is nothing to show): the table, then every source and note as plain text. */
export function cityHistoryHtml(h, name = "") {
  const rows = cityHistoryRows(h);
  if (!rows.length) return "";
  const label = `${name}历年数据`;
  const head = h.indicators.map((i) => `<th scope="col" class="cv-qx-plain">${esc(i.label)}（${esc(i.unit)}）</th>`).join("");
  const body = rows.map((r) => `<tr><th scope="row" class="cv-qx-first">${r.year}</th>${r.cells.map((c) => (c == null ? `<td class="cv-qx-none">${DASH}</td>` : `<td>${esc(c.value)}${c.note ? MARK : ""}</td>`)).join("")}</tr>`).join("");
  const marks = [...new Set(rows.flatMap((r) => r.cells.map((c) => c?.note).filter(Boolean)))];
  const table = `<div class="cv-qx-scroll" tabindex="0" role="region" aria-label="${esc(label)}，可左右滑动">
    <table class="cv-qx-t"><thead><tr><th scope="col" class="cv-qx-first cv-qx-plain">年份</th>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  const sources = `来源：${[...new Set(h.indicators.map((i) => i.source))].join("；")}`;
  const marked = marks.length ? `<p class="muted">${MARK} ${esc(marks.join("、"))}数</p>` : "";
  return `${table}${marked}<p class="muted">${esc(sources)}</p>${sourceLinksHtml(h)}${(h.notes || []).map((t) => `<p class="muted">${esc(t)}</p>`).join("")}`;
}
