// A city's own economy figures (cities.json `city_economy`: the city's newest year, the year is in the title: GDP, the three sectors, budget revenue, retail, incomes, population),
// for the cities whose province or city statistics office published them. Shown as the source gives them: nothing
// here is computed (no per-person value, no shares), a figure the table lacks is left out and said so, never 0.
import { esc, exact } from "../format.js";
import { MARK } from "./cityHistory.js";

// [key, label, unit, indent]
const ROWS = [
  ["gdp_yi", "地区生产总值", "亿元"],
  ["primary_yi", "第一产业增加值", "亿元", true],
  ["secondary_yi", "第二产业增加值", "亿元", true],
  ["tertiary_yi", "第三产业增加值", "亿元", true],
  ["gdp_per_capita_yuan", "人均地区生产总值", "元"],
  ["population_wan", "年末常住人口", "万人"],
  ["budget_revenue_yi", "一般公共预算收入", "亿元"],
  ["fiscal_total_yi", "财政总收入", "亿元"],
  ["retail_yi", "社会消费品零售总额", "亿元"],
  ["income_all_yuan", "居民人均可支配收入", "元"],
  ["income_urban_yuan", "城镇居民人均可支配收入", "元"],
  ["income_rural_yuan", "农村居民人均可支配收入", "元"],
];

/** [{label, text, sub}] for the figures the city has (the order of the source tables); [] without `city_economy`. */
export function economyItems(econ) {
  if (!econ) return [];
  const pre = new Set(Array.isArray(econ.preliminary) ? econ.preliminary : []); // figures its source calls 初步核算: marked ＊
  return ROWS.filter(([k]) => econ[k] != null).map(([k, label, unit, sub]) => ({ label, text: exact(econ[k], 1, unit) + (pre.has(k) ? MARK : ""), sub: !!sub, prelim: pre.has(k) }));
}

/** The line under the figures that explains ＊ ("" when no figure is marked); the same words as the 历年数据 table's. */
const markNote = (econ, cls) => (economyItems(econ).some((r) => r.prelim) ? `<p class="${cls}">${MARK} 初步核算数</p>` : "");

/** How many of the table's figures this city lacks (shown as one line, so a short row is not read as zeros). */
export function economyMissing(econ) {
  return econ ? ROWS.filter(([k]) => econ[k] == null).length : 0;
}

/** The source line: table, basis note and, when the row has links, the link(s) to the original table(s): one link reads
 *  "原表 ›", several read "原表 1", "原表 2"… (`source_urls`, in order; `source_url` alone for older data). */
export function economySource(econ) {
  if (!econ) return "";
  const list = Array.isArray(econ.source_urls) ? econ.source_urls : [econ.source_url];
  const urls = list.filter((u) => /^https?:\/\//.test(u || ""));
  const link = (u, text) => `<a href="${esc(encodeURI(u))}" target="_blank" rel="noopener noreferrer">${text}</a>`;
  const links = urls.length === 1 ? ` ${link(urls[0], "原表 ›")}` : urls.map((u, i) => ` ${link(u, `原表 ${i + 1}`)}`).join("");
  // A basis that names the source table again is printed without the repeat (with one neighbouring separator).
  const st = econ.source_table || "";
  const basis = st ? String(econ.basis || "").replace(st + "；", "").replace(st + "，", "").replace("；" + st, "").replace("，" + st, "").replace(st, "") : econ.basis;
  return `来源：${esc(econ.source_table)}；${esc(basis)}${links}`;
}

/** A city whose figures cover only part of the prefecture says so (`scope_label`, set from the file's 数据口径): "" otherwise. */
const scopeLine = (econ, cls) => (econ && econ.scope_label ? `<p class="${cls}">${esc(econ.scope_label)}</p>` : "");

export const economyTitle = (econ) => `城市经济 · ${econ.year} 年`;

/** The city panel's section body (the same stat rows as the other panel sections). */
export function economyPanelHtml(econ) {
  const rows = economyItems(econ).map((r) => `<div class="stat-row"><span class="sl">${r.sub ? "　" : ""}${esc(r.label)}</span><span>${esc(r.text)}</span></div>`).join("");
  const missing = economyMissing(econ);
  return `${scopeLine(econ, "muted")}${rows}${markNote(econ, "muted")}${missing ? `<p class="muted">原表没有给出的其余 ${missing} 项：无数据（不当作 0）。</p>` : ""}<p class="muted">${economySource(econ)}</p>`;
}

/** The city screen's block (the dock's `.cv-stats` rows, under the 经济 heading); "" without `city_economy`. */
export function economyDockHtml(econ) {
  const items = economyItems(econ);
  if (!items.length) return "";
  const missing = economyMissing(econ);
  const rows = items.map((r) => `<div class="cv-stat"><div class="cv-stat-top"><span class="sl">${r.sub ? "　" : ""}${esc(r.label)}</span><span class="sv"><b>${esc(r.text)}</b></span></div></div>`).join("");
  return `<h4 class="cv-h4">${esc(economyTitle(econ))}</h4>${scopeLine(econ, "cv-note")}<div class="cv-stats">${rows}</div>${markNote(econ, "cv-note")}
    <p class="cv-note">${missing ? `原表没有给出的其余 ${missing} 项：无数据（不当作 0）。` : ""}${economySource(econ)}</p>`;
}

/** One line for the top of the phone city sheet: the GDP headline with its year (＊ when the source calls it 初步核算) and the link
 *  to the original table; "" when the city has no GDP figure (nothing is shown, never 0). Hidden on wide screens by css (.cp-econ),
 *  where the 城市经济 section is already near the top. */
export function economySummaryHtml(econ) {
  if (!econ || econ.gdp_yi == null) return "";
  const list = Array.isArray(econ.source_urls) ? econ.source_urls : [econ.source_url];
  const url = list.find((u) => /^https?:\/\//.test(u || ""));
  const prelim = Array.isArray(econ.preliminary) && econ.preliminary.includes("gdp_yi") ? MARK : "";
  return `<div class="cp-econ"><span class="muted">地区生产总值</span> <b>${esc(exact(econ.gdp_yi, 1, "亿元"))}${prelim}</b> <span class="muted">· ${esc(econ.year)} 年${
    url ? ` · <a href="${esc(encodeURI(url))}" target="_blank" rel="noopener noreferrer">原表 ›</a>` : ""}</span></div>`;
}
