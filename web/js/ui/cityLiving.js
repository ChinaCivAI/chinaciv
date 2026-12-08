// Two official city tables shown as small sections of the city panel and the city screen (cities.json):
//   house_price_index  国家统计局, 70 个大中城市商品住宅销售价格指数, 2023 年 12 月: six index values, as printed (indices, not prices)
//   air_quality_rank   生态环境部, 168 个重点城市空气质量排名前 20 位和后 20 位名单, 2023 年 1—12 月: the place in the list
// Nothing here is computed: the values are shown as the file gives them (one decimal for an index), a city that is not in a
// table has no section at all (no 无数据 line), and no number is negative.
import { esc } from "../format.js";

const link = (u, text) => (/^https?:\/\//.test(u || "") ? ` <a href="${esc(encodeURI(u))}" target="_blank" rel="noopener noreferrer">${text}</a>` : "");
const idx = (v) => (typeof v === "number" && Number.isFinite(v) ? v.toFixed(1) : "无数据");

const KINDS = [["new", "新建商品住宅"], ["used", "二手住宅"]];
const FIELDS = [["mom", "环比（上月=100）"], ["yoy", "同比（上年同月=100）"], ["avg", "1—12月平均（上年同期=100）"]];
const NOT_PRICE = "这是指数，不是价格：100 表示与比较的时期相同。";

export const houseTitle = (h) => `住宅销售价格指数 · ${h.period}`;

/** [{group, label, text}] for the six values, in table order; [] for a city without the block. */
export function houseItems(h) {
  if (!h) return [];
  return KINDS.flatMap(([k, group]) => FIELDS.map(([f, label]) => ({ group, label, text: idx(h[k]?.[f]) })));
}

/** The 国家统计局 table and its link. */
export const houseSource = (h) => (h ? `来源：${esc(h.source_table)}${link(h.source_url, "原表 ›")}` : "");

/** The city panel's section body (the panel's stat rows). */
export function housePanelHtml(h) {
  if (!h) return "";
  const rows = KINDS.map(([, group]) => `<div class="stat-row"><span class="sl"><b>${esc(group)}</b></span><span></span></div>${
    houseItems(h).filter((r) => r.group === group).map((r) => `<div class="stat-row"><span class="sl">　${esc(r.label)}</span><span>${esc(r.text)}</span></div>`).join("")}`).join("");
  return `<p class="muted">${NOT_PRICE}</p>${rows}<p class="muted">${esc(h.note)}</p><p class="muted">${houseSource(h)}</p>`;
}

/** The city screen's block (under the 经济 heading); "" without the block. */
export function houseDockHtml(h) {
  if (!h) return "";
  const kinds = KINDS.map(([, group]) => `<h5 class="cv-qx-g">${esc(group)}</h5><div class="cv-stats">${
    houseItems(h).filter((r) => r.group === group).map((r) => `<div class="cv-stat"><div class="cv-stat-top"><span class="sl">${esc(r.label)}</span><span class="sv"><b>${esc(r.text)}</b></span></div></div>`).join("")}</div>`).join("");
  return `<h4 class="cv-h4">${esc(houseTitle(h))}</h4><p class="cv-note">${NOT_PRICE}</p>${kinds}
    <p class="cv-note">${esc(h.note)}</p><p class="cv-note cv-src">${houseSource(h)}</p>`;
}

export const airTitle = (a) => `空气质量排名 · ${a.year} 年`;
export const airSource = (a) => (a ? `来源：生态环境部《${esc(a.source_table)}》${link(a.source_url, "原页 ›")}` : "");

/** The city panel's section body. The place is the file's own wording; the list's name is the page's (排名前20位 / 排名后20位). */
export function airPanelHtml(a) {
  if (!a) return "";
  return `<div class="stat-row"><span class="sl">${esc(a.list)}</span><span><b>${esc(a.text)}</b></span></div>
    <p class="muted">${esc(a.title)}</p>${a.note ? `<p class="muted">${esc(a.note)}</p>` : ""}<p class="muted">${airSource(a)}</p>`;
}

/** The city screen's block; "" without the block. */
export function airDockHtml(a) {
  if (!a) return "";
  return `<h4 class="cv-h4">${esc(airTitle(a))}</h4>
    <div class="cv-stats"><div class="cv-stat"><div class="cv-stat-top"><span class="sl">${esc(a.list)}</span><span class="sv"><b>${esc(a.text)}</b></span></div></div></div>
    <p class="cv-note">${esc(a.title)}</p>${a.note ? `<p class="cv-note">${esc(a.note)}</p>` : ""}<p class="cv-note cv-src">${airSource(a)}</p>`;
}
