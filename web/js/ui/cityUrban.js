// A city's 城市建设 figures (cities.json `urban`): 住建部《城市建设统计年鉴》(road length, utility rates, green space, metro),
// the transport-ministry port and aviation-bureau airport tables, and the 直辖市 bulletin rows (`municipal_figures`).
// Every value is the string the official table printed (14462.42 stays 14462.42); nothing here is computed or rounded.
// A blank cell has no line (never 0), and a city absent from a table has no row for it.
import { esc } from "../format.js";

export const urbanTitle = "城市建设与交通";
export const municipalTitle = "直辖市主要指标（统计公报）";

// [key, label, unit]
const BUILD = [
  ["road_km", "道路长度", "公里"],
  ["road_area_wan_m2", "道路面积", "万平方米"],
  ["water_pct", "用水普及率", "%"],
  ["gas_pct", "燃气普及率", "%"],
  ["sewage_pct", "污水处理率", "%"],
  ["green_cover_pct", "建成区绿化覆盖率", "%"],
  ["park_green_m2", "人均公园绿地面积", "平方米"],
];
const METRO = [
  ["built_km", "轨道交通建成线路", "公里"],
  ["building_km", "轨道交通在建线路", "公里"],
  ["built_stations", "轨道交通建成车站", "个"],
  ["building_stations", "轨道交通在建车站", "个"],
];
const AIRPORT = [["passengers", "旅客吞吐量", "人次"], ["cargo_t", "货邮吞吐量", "吨"], ["movements", "起降架次", "架次"]];
const PORT = [["cargo_wan", "货物吞吐量", "万吨"], ["foreign_wan", "其中外贸", "万吨"], ["teu_wan", "集装箱", "万标箱"]];

const has = (v) => typeof v === "string" && v !== "";
// whole numbers get thousands separators (digits unchanged); anything with a decimal point stays as printed
const show = (v) => (/^\d+$/.test(v) ? v.replace(/\B(?=(\d{3})+$)/g, ",") : v);
const link = (u, t) => (/^https:\/\//.test(u || "") ? ` <a href="${esc(encodeURI(u))}" target="_blank" rel="noopener noreferrer">${t}</a>` : "");

function pick(map, cols) {
  return cols.filter(([k]) => has(map?.[k])).map(([k, label, unit]) => ({ label, text: `${show(map[k])} ${unit}` }));
}

/** [{label, text}] rows for the whole block, [{h, rows, source}] groups: build, metro, each airport, each port. */
export function urbanGroups(u, hubs = true) {
  if (!u) return [];
  const out = [];
  const src = (b) => `${b.source}，表 ${b.table}`;
  if (u.build) out.push({ head: "", rows: pick(u.build.figures, BUILD), source: src(u.build), url: u.build.source_url, year: u.year });
  if (u.metro) out.push({ head: "", rows: pick(u.metro.figures, METRO), source: src(u.metro), url: u.metro.source_url, year: u.year });
  for (const a of hubs ? u.airports || [] : []) {
    out.push({ head: `${a.name}机场`, rows: pick(a, AIRPORT), source: a.source, url: a.source_url, year: a.year, joint: a.with });
  }
  for (const p of hubs ? u.ports || [] : []) {
    out.push({ head: p.name, rows: pick(p, PORT), source: p.source, url: p.source_url, year: p.year, joint: p.with });
  }
  return out.filter((g) => g.rows.length);
}

export const hasUrban = (u, hubs = true) => urbanGroups(u, hubs).length > 0;

const rowHtml = (r, cls) => (cls === "dock"
  ? `<div class="cv-stat"><div class="cv-stat-top"><span class="sl">${esc(r.label)}</span><span class="sv"><b>${esc(r.text)}</b></span></div></div>`
  : `<div class="stat-row"><span class="sl">${esc(r.label)}</span><span>${esc(r.text)}</span></div>`);

function groupsHtml(u, mode, hubs) {
  const note = mode === "dock" ? "cv-note" : "muted";
  return urbanGroups(u, hubs).map((g) => {
    const head = g.head ? `<p class="${note}"><b>${esc(g.head)}</b></p>` : "";
    const joint = g.joint ? `<p class="${note}">这个设施的数字由几个城市共用，没有拆分。</p>` : "";
    const rows = g.rows.map((r) => rowHtml(r, mode)).join("");
    const wrapped = mode === "dock" ? `<div class="cv-stats">${rows}</div>` : rows;
    return `${head}${wrapped}${joint}<p class="${note}">${esc(g.year)} 年。来源：${esc(g.source)}。${link(g.url, "原表 ›")}</p>`;
  }).join("");
}

// `hubs` false: the map's own city panel and screen already list the airports and ports from the infrastructure file.
export const cityUrbanPanelHtml = (u, hubs = true) => groupsHtml(u, "panel", hubs);
export const cityUrbanDockHtml = (u) => (hasUrban(u, false) ? `<h4 class="cv-h4">${esc(urbanTitle)}</h4>${groupsHtml(u, "dock", false)}` : "");

/** The 直辖市 rows: a blank value says 无数据 (never 0); 是 marks a preliminary figure, 否 a final one, blank says nothing. */
export function municipalRows(m) {
  return (Array.isArray(m) ? m : []).map((r) => {
    const val = has(r.value) ? `${show(r.value)} ${r.unit || ""}`.trim() : "无数据（官方没有印发这一数字）";
    const mark = r.preliminary === true ? "（初步核算）" : "";
    return { label: `${r.year} 年${r.label}`, text: val + mark, source: r.source, url: r.source_url, blank: !has(r.value) };
  });
}

export const hasMunicipal = (m) => municipalRows(m).length > 0;

function municipalHtml(m, mode) {
  const rows = municipalRows(m);
  if (!rows.length) return "";
  const note = mode === "dock" ? "cv-note" : "muted";
  const body = rows.map((r) => rowHtml(r, mode)).join("");
  const wrapped = mode === "dock" ? `<div class="cv-stats">${body}</div>` : body;
  const seen = new Set();
  const sources = rows.filter((r) => !r.blank && !seen.has(r.url) && seen.add(r.url))
    .map((r) => `${esc(r.source)}${link(r.url, "原表 ›")}`).join("；");
  return `${wrapped}<p class="${note}">来源：${sources || "各市统计局统计公报"}。无数据的行：官方没有印发。</p>`;
}

export const municipalPanelHtml = (m) => municipalHtml(m, "panel");
export const municipalDockHtml = (m) => (hasMunicipal(m) ? `<h4 class="cv-h4">${esc(municipalTitle)}</h4>${municipalHtml(m, "dock")}` : "");
