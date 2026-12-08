// 历年数据: one section of the province panel, and of the panel of a 直辖市, built from province_history.json
// (pipeline/build/province_history.py). Four yearbook series per province, each year taken from the newest yearbook volume that
// prints it, then two more columns that are not yearbook figures: 粮食总产量 (2018–2025, each year from its own 国家统计局 notice) and
// 研发经费 (2014–2025, each year from that year's 科技经费投入统计公报); their titles and links are `doc.extra.*.sources`.
// Nothing here is computed: a value is the printed string ("48458.0" stays), a year an indicator does not cover shows "—" (never
// 0), and a province without an entry (Taiwan, Hong Kong, Macau) has no section at all.
import { esc } from "../format.js";
import { MARK } from "./cityHistory.js";

export const TITLE = "历年数据";
export const DASH = "—";
export const SHOWN_YEARS = 5;
const KEYS = ["population", "urban_share", "gdp", "income"];
const EXTRA_KEYS = ["grain", "rd"];
const EXTRA_PUBLISHER = { grain: "国家统计局", rd: "国家统计局、科学技术部、财政部" };
// printed on the page by the spec; the test checks the tables against the file
const SOURCE = "来源：国家统计局《中国统计年鉴》2014–2025 各卷，表 2-5/2-6（人口）、2-6/2-7（城镇人口比重）、3-9/3-14（地区生产总值）、6-17/6-18（居民人均可支配收入）";

/** The slot the panel shows while province_history.json loads; fillProvinceHistory replaces or removes it. */
export const PLACEHOLDER = `<div data-prov-history><p class="muted">正在读取……</p></div>`;

export const GRAIN_NOTE = "粮食总产量 2014–2017 年未列出：国家统计局 2018 年公告注明 2017 年数据已根据第三次全国农业普查结果修正，修正后的分省数公告没有印出；2014–2017 年各年公告的原数是修正前的口径，与 2018 年以后不可比。";

/** The columns of a document: the four yearbook series, then grain and R&D when the file carries them (`extra`). */
export const columnKeys = (doc) => [...KEYS, ...EXTRA_KEYS.filter((k) => doc?.extra?.[k])];

/** A province's states.json code ("11") as the file's key ("110000"). */
export const historyCode = (stateCode) => (stateCode ? `${stateCode}0000` : null);

const record = (doc, code) => (doc && code && doc.provinces ? doc.provinces[code] || null : null);

/** [{year, cells: [{key, value, volume, bulletin, notice}]}], newest year first; a cell the indicator does not cover has value null.
 * A grain or R&D cell has `notice`, the title of the notice or bulletin of its own year, and no volume.
 * A bulletin cell (a 2025 figure from the province's own statistical bulletin, not a yearbook) has bulletin true and no volume. */
export function historyRows(doc, code) {
  const rec = record(doc, code);
  if (!rec) return [];
  const keys = columnKeys(doc);
  const byKey = Object.fromEntries(keys.map((k) => [k, new Map((rec.series?.[k] || []).map((p) => [p.year, p]))]));
  const years = [...new Set(keys.flatMap((k) => [...byKey[k].keys()]))].sort((a, b) => b - a);
  return years.map((year) => ({
    year,
    cells: keys.map((key) => {
      const p = byKey[key].get(year);
      const notice = p && EXTRA_KEYS.includes(key) ? doc.extra[key].sources?.[year]?.title || "" : null;
      return { key, value: p ? p.value : null, volume: p && !p.bulletin ? p.volume ?? null : null, bulletin: Boolean(p && p.bulletin), notice };
    }),
  }));
}

const meta = (doc, k) => doc.indicators[k] || doc.extra[k];
const head = (doc, k) => `${meta(doc, k).label}（${meta(doc, k).unit}）`;
const cell = (c, bulletin) => (c.value == null ? `<td class="cv-qx-none">${DASH}</td>`
  : c.notice != null ? `<td title="${esc(c.notice)}">${esc(c.value)}</td>`
  : c.bulletin ? `<td title="${esc(bulletin?.title || "")}">${esc(c.value)}${MARK}</td>` : `<td title="${c.volume} 卷">${esc(c.value)}</td>`);

function table(doc, rows, label, bulletin) {
  return `<div class="cv-qx-scroll" tabindex="0" role="region" aria-label="${esc(label)}，可左右滑动">
    <table class="cv-qx-t"><thead><tr><th scope="col" class="cv-qx-first cv-qx-plain">年份</th>${columnKeys(doc).map((k) => `<th scope="col" class="cv-qx-plain">${esc(head(doc, k))}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((r) => `<tr><th scope="row" class="cv-qx-first">${r.year}</th>${r.cells.map((c) => cell(c, bulletin)).join("")}</tr>`).join("")}</tbody></table></div>`;
}

const newest = (doc, k) => {
  const vols = Object.keys(doc.volumes?.[k] || {}).map(Number);
  return vols.length ? { volume: Math.max(...vols), ...doc.volumes[k][String(Math.max(...vols))] } : null;
};

/** The notes under the table: only what the newest volume's own 备注 says, plus the rule for choosing the volume. */
export function historyNotes(doc) {
  const out = ["年鉴各年取刊载该年的最新一卷《中国统计年鉴》；不同卷对同一年印的数字可能不同，因为数据经过修订。数字的提示文字注明所取的卷（如“2023 卷”）。"];
  const gdp = newest(doc, "gdp"), pop = newest(doc, "population");
  const sentences = [];
  if (gdp?.note.includes("按当年价格计算")) sentences.push("地区生产总值按当年价格计算。");
  if (gdp?.note.includes("初步核算数")) sentences.push(`${doc.indicators.gdp.last} 年地区生产总值为初步核算数（原表注）。`);
  if (pop?.note.includes("分地区数据中未包括")) {
    sentences.push(`分地区人口数不含现役军人（${pop.volume} 卷表注：${pop.note.replace(/^注：/, "")}）`);
  }
  if (sentences.length) out.push(sentences.join(""));
  return out;
}

/** The paragraph under the tables for a province with a 2025 bulletin row: the mark, the source and the basis, verbatim. */
function bulletinNote(b) {
  const link = /^https?:\/\//.test(b.url || "") ? ` <a href="${esc(encodeURI(b.url))}" target="_blank" rel="noopener noreferrer">公报原文 ›</a>` : "";
  return `<p class="muted">${esc(`带 ${MARK} 的 2025 年数字取自${b.title}，不是《中国统计年鉴》；指标口径以公报为准，地区生产总值口径：${b.basis}。年鉴出版后以年鉴为准。`)}${link}</p>`;
}

/** One source line for grain or R&D: the publisher and each year's own title, linked where the file has an address. */
function extraSource(doc, k) {
  const m = doc.extra[k];
  const parts = Object.entries(m.sources || {}).sort(([a], [b]) => a - b).map(([year, s]) => {
    const t = esc(`《${s.title}》`);
    return `${/^https?:\/\//.test(s.url || "") ? `<a href="${esc(encodeURI(s.url))}" target="_blank" rel="noopener noreferrer">${t}</a>` : t}（${year} 年）`;
  });
  return `<p class="muted">${esc(`来源（${m.label}）：${EXTRA_PUBLISHER[k]}`)}${parts.join("、")}</p>`;
}

/** The section's body for a province (key like "110000"); "" when the province has no history. */
export function provinceHistoryHtml(doc, code) {
  const rows = historyRows(doc, code);
  if (!rows.length) return "";
  const label = `${doc.provinces[code].name}历年数据`;
  const first = rows.slice(0, SHOWN_YEARS), rest = rows.slice(SHOWN_YEARS);
  const bulletin = doc.bulletins?.[code] || null;
  const shown = bulletin && rows.some((r) => r.cells.some((c) => c.bulletin));
  const pop = newest(doc, "population");
  const link = /^https?:\/\//.test(pop?.url || "") ? ` <a href="${esc(encodeURI(pop.url))}" target="_blank" rel="noopener noreferrer">原表 ›</a>` : "";
  return `${table(doc, first, label, bulletin)}${rest.length ? `<details class="cv-more"><summary>全部 ${rows.length} 年</summary>${table(doc, rest, `${label}（较早各年）`, bulletin)}</details>` : ""}
    ${shown ? bulletinNote(bulletin) : ""}${doc.extra?.grain ? `<p class="muted">${esc(GRAIN_NOTE)}</p>` : ""}${historyNotes(doc).map((t) => `<p class="muted">${esc(t)}</p>`).join("")}<p class="muted">${esc(SOURCE)}${link}${shown ? esc(`；带 ${MARK} 的 2025 年一行来源见上。`) : ""}</p>${columnKeys(doc).filter((k) => EXTRA_KEYS.includes(k)).map((k) => extraSource(doc, k)).join("")}`;
}

/** Fill the panel's placeholder once the file is loaded; remove the whole section for a province without history.
 * `same()` says the panel still shows the place that asked (another may have been selected meanwhile). */
export function fillProvinceHistory(panel, code, ctx, same) {
  const slot = panel.querySelector("[data-prov-history]");
  if (!slot || !ctx.loadData) return;
  ctx.loadData("province_history").then((doc) => {
    if (!same()) return;
    const html = provinceHistoryHtml(doc, code);
    if (html) slot.innerHTML = html;
    else slot.closest("section")?.remove();
  }).catch(() => {
    if (same()) slot.innerHTML = `<p class="muted">无数据：历年数据文件没有读到。</p>`;
  });
}
