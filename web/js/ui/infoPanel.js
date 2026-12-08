// Shared building blocks for the city and state panels (both render into #city-panel).
import { compact, dollars, esc, exact, int, money, pct, yieldValue } from "../format.js";
import { icon, glyph } from "./icon.js";

// Industry → a "district" glyph: SVG icons i-<key> from icons.js; these emoji are only the fallback.
export const DISTRICT_ICON = {
  agriculture: "🌾", mining: "⛏️", construction: "🏗️", manufacturing: "🏭", wholesale: "📦", retail: "🛍️",
  transportation: "🚢", utilities: "⚡", information: "📡", finance: "🏦", real_estate: "🏘️", professional: "🔬",
  management: "🏢", admin: "🗂️", education: "🎓", health: "🏥", arts: "🎭", accommodation: "🍽️", other: "🔧",
  public_admin: "🏛️", primary: "🌾", secondary: "🏭", tertiary: "🏦",
};

const panelEl = () => document.getElementById("city-panel");

// What each game yield is made from (nation.json `yields`): the tile shows the game value and, under it, the real
// statistic it was taken from, in that table's own digits.
const BASIS = {
  food: ["第一产业就业", (v) => exact(v, 1e4, "万人")],
  production: ["第二产业就业", (v) => exact(v, 1e4, "万人")],
  gold: ["地区生产总值", dollars],
  science: ["研发经费", dollars],
  culture: ["文化、体育和娱乐业从业人员", (v) => exact(v, 1, "人")],
};

// Yield tiles; `ranks` (optional) adds "第 3 位（共 31 个）" under each.
export function yieldGrid(nation, yields, ranks = null, rankOf = 0) {
  return nation.yields
    .map((y) => {
      const v = yields?.[y.key];
      const r = ranks?.[y.key];
      const b = BASIS[y.key];
      const basis = v == null ? "无数据" : b ? `取自${b[0]} ${b[1](v)}${y.year ? ` · ${y.year} 年` : ""}` : "";
      // A null 文化 here is a city: the census table is by province only.
      const why = v == null && y.key === "culture" ? "无数据：分市无可比统计表。" : y.description || "";
      return `<div class="yield-tile" title="${esc(y.label)}（游戏产出）：${esc(why)}">
        <div class="ico" style="color:${esc(y.color)}">${glyph(y, 20)}</div>
        <div class="val" style="color:${esc(y.color)}">${yieldValue(y, v)}</div>
        <div class="lbl">${esc(y.label)}（游戏产出）</div>
        ${basis ? `<div class="basis">${esc(basis)}</div>` : ""}
        ${r ? `<div class="rank" title="在有数据的 ${rankOf} 个省（区、市）中排名，第 1 位最大">第 ${r} 位（共 ${rankOf} 个）</div>` : ""}</div>`;
    })
    .join("");
}

// The China province figures (nation.json `fields`), each with its year and the publisher's unit. The original's
// U.S. housing and labour rows are gone: the China build has no source for them.
export const amenities = (o, n, fields = null) => provinceRows(o, fields);

const FIELD_ICON = { disposable_income: ["l-income", "💵"], grain_output: ["y-food", "🌾"], rd_spending: ["y-science", "🔬"],
  electricity: [null, "⚡"], colleges: [null, "🎓"],
  museum_count: [null, "🏛️"], museum_visits: [null, "🏛️"], library_count: [null, "📚"], library_holdings: [null, "📚"] };
// Publisher units and digits are kept (1285.2 万吨, 7010.32 亿千瓦时, 162 所, 49,327 元, 4802.6 亿元).
const fieldValue = (unit, v) => (unit === "cny" ? dollars(v) : exact(v, 1, unit));

// Rows for nation.json `fields` (China province figures); a null value is left out.
function provinceRows(o, fields) {
  return Object.entries(fields || {})
    .filter(([k]) => o[k] != null)
    .map(([k, f]) => {
      const [ic, fb] = FIELD_ICON[k] || [null, "•"];
      return `<div class="stat-row" title="${esc(f.note || "")}"><span class="sl">${icon(ic, fb, { size: 14 })}${esc(f.label)}${f.year ? ` · ${f.year} 年` : ""}</span><span><b>${fieldValue(f.unit, o[k])}</b></span></div>`;
    })
    .join("");
}

// Workforce by industry with location quotients vs. the nation ("specialisation"). limit = max rows (0 = all).
export function industries(o, nation, limit = 0) {
  const n = nation.nation;
  const total = o.employed || 1;
  const nTotal = n.employed || 1;
  let rows = Object.entries(o.jobs || {})
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1]);
  if (limit) rows = rows.slice(0, limit);
  if (!rows.length) return `<p class="muted">无行业数据。</p>`;
  const maxShare = rows[0][1] / total;
  return rows
    .map(([k, v]) => {
      const share = v / total;
      const nShare = (n.jobs?.[k] || 0) / nTotal;
      const lq = nShare > 0 ? share / nShare : 1;
      // Derived: this province's share of jobs in the industry divided by the national share.
      const tip = `就业占比除以全国同一产业的就业占比（推算）`;
      const badge = lq >= 1.3 || lq <= 0.6
        ? `<span class="lq ${lq >= 1.3 ? "hi" : "lo"}" title="${tip}">相当于全国占比的 ${lq.toFixed(1)} 倍</span>` : "";
      return `<div class="ind"><span aria-hidden="true">${icon(`i-${k}`, DISTRICT_ICON[k] || "•")}</span>
        <span title="${esc(nation.industries?.[k] || k)}">${esc((nation.industries?.[k] || k).replace(/\s*[(（].*[)）]\s*$/, ""))}${badge}</span><span class="n">${compact(v)} · ${pct(share, 0)}</span>
        <div class="bar"><i style="width:${(share / maxShare) * 100}%;background:${lq >= 1.3 ? "#9fd76a" : "#c9a45c"}"></i></div></div>`;
    })
    .join("");
}

// GDP and population can be different years (China: GDP and census years come from the record): the per-person figure says so.
export const gdpRow = (o) => {
  if (o.gdp == null) return "";
  const yrs = o.population_year && o.gdp_year && o.population_year !== o.gdp_year ? `${o.gdp_year} 年生产总值 ÷ ${o.population_year} 年人口` : "生产总值 ÷ 人口";
  return `<div class="stat-row"><span class="sl">${icon("y-gold", "💰", { size: 14 })}地区生产总值${o.gdp_year ? ` · ${o.gdp_year} 年` : ""}</span><span><b>${dollars(o.gdp)}</b></span></div>${
    o.population ? `<div class="stat-row" title="推算：${yrs}"><span class="sl">${icon(null, "÷", { size: 14 })}人均生产总值（推算）</span><span><b>约 ${money(o.gdp / o.population)}</b></span></div>` : ""}`;
};

// Years are shown when the record carries them (China: population year and employment year come from the record).
// Counts in 万/亿 with the exact number as a tooltip; employment only where there is a figure.
export const popLine = (o, extra = "") =>
  `<div class="cp-pop">${icon("pop", "👥", { size: 16 })} 人口 <b title="${int(o.population)}">${compact(o.population)}</b>${
    o.population_year ? `（${o.population_year} 年普查）` : ""}${o.employed != null ? ` · 就业 <b title="${int(o.employed)}">${compact(o.employed)}</b>${
    o.stats_year ? `（${o.stats_year} 年末）` : ""}` : ""}${extra}</div>`;

/**
 * Fill and show the panel.
 * spec: {kind: "city"|"state", stripe, title, sub, headExtra, sections: [{title, html}], foot, onClose, onPedia, wire(panel)}
 */
export function showPanel(spec) {
  const panel = panelEl();
  panel.dataset.kind = spec.kind;
  panel.setAttribute("aria-label", `${spec.kind === "state" ? "省级行政区" : "城市"}：${spec.title}`);
  panel.innerHTML = `
    <div class="sheet-grip" aria-hidden="true"></div>
    <div class="cp-head">
      <div class="stripe" style="background:${spec.stripe}"></div>
      <button class="icon-btn cp-close" aria-label="关闭面板（Esc）" title="关闭（Esc）">${icon("close", "✕", { size: 13 })}</button>
      <div class="cp-kind">${spec.kind === "state" ? "省级行政区" : "城市"}</div>
      <h2 class="cp-name">${spec.titleHtml ?? esc(spec.title)}</h2>
      ${spec.sub ? `<div class="cp-full">${spec.sub}</div>` : ""}
      ${spec.headExtra || ""}
    </div>
    ${spec.sections.filter(Boolean).map((s) => `<section class="cp-section"><h3>${s.title}</h3>${s.html}</section>`).join("")}
    <div class="cp-foot">${spec.foot || ""} <a href="#" data-pedia>资料手册 ›</a></div>`;
  panel.hidden = false;
  panel.scrollTop = 0;
  panel.classList.remove("dragging-sheet");
  panel.style.transform = "";
  document.body.classList.add("panel-open");
  panel.querySelector(".cp-close").onclick = spec.onClose;
  panel.querySelector("[data-pedia]").onclick = (e) => {
    e.preventDefault();
    spec.onPedia?.();
  };
  spec.wire?.(panel);
}

export function hidePanel() {
  const panel = panelEl();
  panel.hidden = true;
  panel.innerHTML = "";
  delete panel.dataset.kind;
  document.body.classList.remove("panel-open");
}

// Bottom-sheet swipe-down to close (mobile). Installed once.
export function installSheetSwipe(onClose) {
  const panel = panelEl();
  let start = null;
  panel.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" || !matchMedia("(max-width: 700px)").matches) return;
    // Only from the grip/head, or anywhere while the sheet is scrolled to the top.
    const fromHead = e.target.closest(".sheet-grip, .cp-head");
    if (!fromHead && panel.scrollTop > 0) return;
    if (e.target.closest("button, a, input")) return;
    start = { y: e.clientY, id: e.pointerId, dy: 0, head: !!fromHead };
  });
  panel.addEventListener("pointermove", (e) => {
    if (!start || e.pointerId !== start.id) return;
    start.dy = Math.max(0, e.clientY - start.y);
    if (start.dy > 6 && (start.head || panel.scrollTop <= 0)) {
      panel.classList.add("dragging-sheet");
      panel.style.transform = `translateY(${start.dy}px)`;
    }
  });
  const end = (e) => {
    if (!start || e.pointerId !== start.id) return;
    const dy = start.dy;
    start = null;
    panel.classList.remove("dragging-sheet");
    panel.style.transform = "";
    if (dy > 80) onClose();
  };
  panel.addEventListener("pointerup", end);
  panel.addEventListener("pointercancel", end);
}
