// A city's entries on three official culture lists (cities.json `culture_lists`: 国家历史文化名城, 世界遗产, 国家 5A 级旅游景区).
// Shown as the lists print them: nothing is computed, ranked or summed, and absence shows nothing (no 否, no 0): a prefecture
// that is not marked is not asserted to have none.
import { esc } from "../format.js";

export const LINKS = {
  famous: "https://www.ncha.gov.cn/col/col2269/index.html",
  heritage: "https://whc.unesco.org/en/statesparties/cn/",
  scenic: "https://sjfw.mct.gov.cn/site/dataservice/base",
};

export const SOURCE_NOTE = "国家文物局名单及国务院批复（名城，截至 2026 年 7 月）；文化和旅游部（5A）；世界遗产名录（截至 2026 年 7 月，共 61 项，其中 27 项跨地或未能对应到单一地级市，未标注）。";
export const ATTRIBUTION_NOTE = "地级归属按民政部 2023 年县以上行政区划代码。";

/** The batch text as the list prints it, with the list's own half-width brackets shown full-width and the note about
 *  the 国家文物局 page (which lists 134 of the 147) left out. */
export const batchText = (b) => String(b || "").replace("(国家文物局名录未列)", "").replace(/\(/g, "（").replace(/\)/g, "）");

const famousWhen = (e) => [batchText(e.batch), e.doc_no].filter(Boolean).join("，");

/** True when the city has at least one entry on any list. */
export function hasCultureLists(cl) {
  return !!cl && !!(cl.famous_city || (cl.famous_within || []).length || (cl.world_heritage || []).length || (cl.scenic_5a && cl.scenic_5a.count > 0));
}

/** [{label, text}] rows (text already escaped is NOT assumed: callers escape). */
export function cultureRows(cl) {
  if (!hasCultureLists(cl)) return [];
  const rows = [];
  if (cl.famous_city) rows.push({ label: "国家历史文化名城", text: famousWhen(cl.famous_city) });
  if ((cl.famous_within || []).length) rows.push({ label: "辖内国家历史文化名城", text: cl.famous_within.map((e) => e.name).join("、") });
  for (const w of cl.world_heritage || []) rows.push({ label: "世界遗产", text: `${w.name}（${w.year} 年列入）` });
  if (cl.scenic_5a && cl.scenic_5a.count > 0) rows.push({ label: "国家 5A 级旅游景区", text: `${cl.scenic_5a.count} 处（按名录计数，截至 2024 年 12 月）` });
  return rows;
}

const link = (u, t) => `<a href="${esc(encodeURI(u))}" target="_blank" rel="noopener noreferrer">${t}</a>`;

/** The city screen's block (the dock's `.cv-stats` rows); "" when the city has no entry. */
export function cultureListsDockHtml(cl) {
  const rows = cultureRows(cl);
  if (!rows.length) return "";
  const body = rows.map((r) => `<div class="cv-stat"><div class="cv-stat-top"><span class="sl">${esc(r.label)}</span><span class="sv"><b>${esc(r.text)}</b></span></div></div>`).join("");
  const names = cl.scenic_5a && cl.scenic_5a.count > 0 ? `<p class="cv-note">5A 景区：${cl.scenic_5a.items.map((i) => esc(i.name)).join("、")}</p>` : "";
  return `<h4 class="cv-h4">文化名录</h4><div class="cv-stats">${body}</div>${names}
    <p class="cv-note">来源：${esc(SOURCE_NOTE)}${esc(ATTRIBUTION_NOTE)} ${link(LINKS.famous, "名城名录 ›")} ${link(LINKS.scenic, "5A 名录 ›")} ${link(LINKS.heritage, "世界遗产 ›")}</p>`;
}

/** The quick panel's version (`.stat-row` rows), for cities that have no city screen; "" when the city has no entry. */
export function cultureListsPanelHtml(cl) {
  const rows = cultureRows(cl);
  if (!rows.length) return "";
  const body = rows.map((r) => `<div class="stat-row"><span class="sl">${esc(r.label)}</span><span>${esc(r.text)}</span></div>`).join("");
  const names = cl.scenic_5a && cl.scenic_5a.count > 0 ? `<p class="muted">5A 景区：${cl.scenic_5a.items.map((i) => esc(i.name)).join("、")}</p>` : "";
  return `${body}${names}<p class="muted">来源：${esc(SOURCE_NOTE)}${esc(ATTRIBUTION_NOTE)} ${link(LINKS.famous, "名城名录 ›")} ${link(LINKS.scenic, "5A 名录 ›")} ${link(LINKS.heritage, "世界遗产 ›")}</p>`;
}
