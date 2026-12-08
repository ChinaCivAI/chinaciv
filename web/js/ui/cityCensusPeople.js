// The 2020 census 人口结构 of a city (cities.json `census_people`), a small section of the city panel:
// age shares, the urban share and counts, education, sex ratio. Every value is the string the province's bulletin
// printed (13.70 stays 13.70); nothing here is computed, rounded or grouped. A blank cell has no line (never 0), and a
// city that is not in the table has no section at all.
import { esc } from "../format.js";

export const censusPeopleTitle = "人口结构（2020年普查）";

// [key, label, suffix, indented]
const ROWS = [
  ["age_0_14", "0–14岁", "%"],
  ["age_15_59", "15–59岁", "%"],
  ["age_60_plus", "60岁及以上", "%"],
  ["age_65_plus", "其中65岁及以上", "%", true],
  ["sex_ratio", "性别比（女=100）", ""],
  ["college_per_100k", "每10万人中大专及以上", "人"],
  ["urban_share", "城镇人口比重", "%"],
  ["urban_pop", "城镇人口", "人"],
  ["rural_pop", "乡村人口", "人"],
];

const link = (u, text) => (/^https?:\/\//.test(u || "") ? ` <a href="${esc(encodeURI(u))}" target="_blank" rel="noopener noreferrer">${text}</a>` : "");

/** [{label, text, sub}] for the cells the bulletin printed, in the order above; [] for a city without the block. */
export function censusPeopleItems(p) {
  if (!p) return [];
  return ROWS.filter(([k]) => typeof p[k] === "string" && p[k] !== "").map(([k, label, suffix, sub]) => ({ label, text: p[k] + suffix, sub: !!sub }));
}

/** The source line: bulletin, basis note and the first link to the original table. */
export function censusPeopleSource(p) {
  if (!p) return "";
  return `来源：${esc(p.source)}；${esc(p.basis)}${link(p.source_url, "原表 ›")}`;
}

/** The city panel's section body; "" without the block (or when the bulletin printed none of the figures). */
export function censusPeoplePanelHtml(p) {
  const items = censusPeopleItems(p);
  if (!items.length) return "";
  const rows = items.map((r) => `<div class="stat-row"><span class="sl">${r.sub ? "　" : ""}${esc(r.label)}</span><span>${esc(r.text)}</span></div>`).join("");
  return `${rows}<p class="muted">${censusPeopleSource(p)}</p>`;
}

/** The city screen's block (same lines as the panel, in the screen's own markup); "" without the block. */
export function censusPeopleDockHtml(p) {
  const items = censusPeopleItems(p);
  if (!items.length) return "";
  const cells = items.map((r) => `<div class="cv-stat"><div class="cv-stat-top"><span class="sl">${r.sub ? "　" : ""}${esc(r.label)}</span><span class="sv"><b>${esc(r.text)}</b></span></div></div>`).join("");
  return `<h4 class="cv-h4">${esc(censusPeopleTitle)}</h4><div class="cv-stats">${cells}</div><p class="cv-note cv-src">${censusPeopleSource(p)}</p>`;
}
