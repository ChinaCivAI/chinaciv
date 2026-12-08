// Top-bar reports: click a national stat (population or a yield) for a Civ-style dropdown with its definition, what
// makes it up, and province / city leaderboards.
//
// The first half is pure data (statDefs, buildReport): plain objects from nation.json, states.json and cities.json,
// no DOM, so it is easy to check from the console (`window.__app.reports`). The second half renders.
// China build: the original's U.S. branches (unemployment, growth, metros, lenses, advisors) are gone.
import { compact, dollars, esc, exact, int, money, pct, zhUnits } from "../format.js";
import { hasIcon } from "../icons.js";
import { icon, glyph } from "./icon.js";
import { DISTRICT_ICON } from "./infoPanel.js";

const TOP = 8;
const GDP_ROWS = 8; // industries shown before "全部显示"

const fin = Number.isFinite;
const ratio = (a, b) => (fin(a) && fin(b) && b > 0 ? a / b : null);

// Counts to three significant figures in 万/亿 (leaderboards: 1.12 亿 vs 1.11 亿 rather than 1.1 亿 twice).
export const count3 = (n) => (fin(n) ? zhUnits(n, 3) : "无数据");

// Formats a value of a stat ("cny" → money, anything else → compact count).
const isMoney = (unit) => unit === "cny";
export function fmtStat(def, v) {
  if (!fin(v)) return "无数据";
  if (isMoney(def.unit)) return money(v);
  return compact(v);
}

// The real statistic each game yield is taken from, in the source table's own digits.
const BASIS = {
  food: ["第一产业就业", (v) => exact(v, 1e4, "万人")],
  production: ["第二产业就业", (v) => exact(v, 1e4, "万人")],
  gold: ["地区生产总值", dollars],
  science: ["研发经费", dollars],
  culture: ["文化、体育和娱乐业从业人员", (v) => exact(v, 1, "人")],
};

// What each counter measures, by its own name. The top bar shows `label`; the game's name for the same number
// (nation.json's label: 粮食, 生产力, 金币, 科技) moves into the report as 文明产出. Checked against the data:
// yields.food = jobs.primary and yields.production = jobs.secondary (年末就业人员, 国家统计局表4-3), yields.gold = gdp
// (地区生产总值), yields.science = rd_spending (R&D 经费内部支出). `not` says what the game name could be mistaken for.
const STAT_NAMES = {
  food: { label: "一产就业", name: "第一产业就业人数", not: "不是粮食产量" },
  production: { label: "二产就业", name: "第二产业就业人数", not: "不是产值或产量" },
  gold: { label: "生产总值", name: "地区生产总值", not: "" },
  science: { label: "研发经费", name: "研发经费", not: "" },
};

// The year a counter is for, from the nation file's own fields (no year is assumed): the census date for the
// population; for each yield its own `year` (nation.json yields[].year), "年末" for the year-end counts (employment,
// the census of 文化); otherwise the first "YYYY 年" in the stat's description.
function yearText(key, n, description, y = null) {
  if (key === "population") return fin(n.population_year) ? `${n.population_year} 年（普查）` : "";
  if (fin(y?.year)) return key === "food" || key === "production" || key === "culture" ? `${y.year} 年末` : `${y.year} 年`;
  const m = /(\d{4}) 年/.exec(description || "");
  return m ? `${m[1]} 年` : "";
}

// Every top-bar stat in display order: population, then the yields from nation.json.
export function statDefs(nation) {
  const n = nation?.nation || {};
  const scope = nation?.total_label || "";
  const yields = (nation?.yields || []).map((y) => {
    const real = STAT_NAMES[y.key];
    const description = y.description || "";
    return {
      key: y.key,
      label: real?.label ?? y.label,
      name: real?.name ?? y.label,
      metaphor: real ? y.label : "", // the game's name for it; shown in the report, not on the bar
      metaphorNot: real?.not || "",
      color: y.color,
      yield: y,
      unit: y.unit,
      description,
      scopeNote: y.scope_note || "", // what the figure leaves out, in the publisher's words
      link: y.link || "", // the public page of the table
      source: y.source ?? nation.vintage ?? "",
      scope: y.unit == null ? "" : scope, // 文化 has no figure, so no scope either
      year: yearText(y.key, n, description, y),
      value: y.key === "gold" ? n.gdp ?? n.yields?.gold ?? null : n.yields?.[y.key] ?? null,
    };
  });
  return [
    {
      key: "population", label: "人口", name: "人口", metaphor: "", metaphorNot: "", color: "#e8dcc0", iconId: "pop", emoji: "👥", unit: "people",
      description: `常住人口，${nation?.population_vintage || ""}。`, source: nation?.population_vintage || "", scope,
      year: yearText("population", n, ""), value: n.population ?? null,
    },
    ...yields,
  ];
}

const industryLabel = (nation, k, gdp = false) => {
  const full = (gdp ? nation.gdp_industries?.[k] : null) || nation.industries?.[k] || k;
  return { label: full.replace(/\s*[(（].*[)）]\s*$/, ""), full };
};
const industryIcon = (k) => (hasIcon(`i-${k}`) ? `i-${k}` : null);

// Areas the leaderboards rank: provinces (index into states.json = world.json states) and cities. A city's
// provinces are shown by their Chinese short names.
function areas(states, cities) {
  const list = Array.isArray(states) ? states : [];
  const zh = new Map(list.filter(Boolean).map((o) => [o.abbr, o.name || o.abbr_zh || o.abbr]));
  const st = list
    .map((o, i) => (o ? { kind: "state", ref: i, name: o.name || o.abbr_zh || "?", sub: "", o } : null))
    .filter(Boolean);
  const metros = (Array.isArray(cities) ? cities : [])
    .filter(Boolean)
    .map((c) => ({ kind: "city", ref: c.id, name: c.name, sub: (c.states || []).map((a) => zh.get(a) || a).join("、"), o: c }));
  return { st, metros };
}

// Top TOP rows by valueOf(o); null values are skipped. opts: {fmt, exact (full-precision text for the row's
// tooltip), subOf}
function rank(list, valueOf, { fmt = count3, exact = int, subOf = null } = {}) {
  return list
    .map((r) => ({ r, v: valueOf(r.o) }))
    .filter((x) => fin(x.v))
    .sort((a, b) => b.v - a.v)
    .slice(0, TOP)
    .map(({ r, v }, i) => ({ rank: i + 1, kind: r.kind, ref: r.ref, name: r.name, sub: subOf ? subOf(r.o) : r.sub, value: v, text: fmt(v), exact: exact ? exact(v) : "" }));
}

/**
 * The report for one stat, as plain data:
 * {key, def, total, totalText, context: [str], definition, source,
 *  breakdown: {title, note, groups: [{title, rows: [{label, full, iconId, emoji, value, text, sub, strong}]}],
 *              collapseAfter} | null,
 *  boards: {modes: [{id, label, hint, states: [row], metros: [row]}]},   row: {rank, kind, ref, name, sub, value, text}}
 */
export function buildReport(key, { nation, states, cities } = {}) {
  const def = statDefs(nation).find((d) => d.key === key);
  if (!def) return null;
  const n = nation.nation || {};
  const { st, metros } = areas(states, cities);
  const fmt = (v) => (fin(v) && (def.unit === "people" || def.unit === "workers") ? `${fmtStat(def, v)}人` : fmtStat(def, v));
  const rep = {
    key, def, total: def.value, totalText: fmt(def.value), context: [], definition: def.description, source: def.source,
    breakdown: null, boards: { modes: [] },
  };
  // What the counter is and for which year and area comes first, so it is one tap away from the bar.
  if (def.metaphor) rep.context.push(`文明产出：${def.metaphor}（游戏里的叫法${def.metaphorNot ? `，${def.metaphorNot}` : ""}）`);
  if (fin(def.value) && (def.scope || def.year)) rep.context.push(`范围与年份：${[def.scope, def.year].filter(Boolean).join("，")}`);
  const b = BASIS[key];
  if (b && fin(def.value)) rep.context.push(`原表数字：${b[0]} ${b[1](def.value)}`);
  if (def.scopeNote) rep.context.push(`口径：${def.scopeNote}`);
  if (def.link) rep.context.push(`公开页面：${def.link}`);

  if (key === "population") reportPopulation(rep, n, st, metros);
  else if (key === "gold") reportGold(rep, nation, n, st, metros);
  else if (isMoney(def.unit)) reportAmount(rep, n, st);
  else if (def.unit == null) rep.totalText = "无数据"; // a yield with no figure: definition only
  else if (key === "culture") reportCulture(rep, st);
  else reportJobs(rep, def, nation, n, st);
  return rep;
}

const CITY_HINT = "城市人口有的是 2020 年普查数，有的是 Natural Earth 估计值（无单一年份，标“约”），榜单把两者放在一起排，名次只供参考，也不能和省份的普查数相加；没有数据的城市不上榜。";

function reportPopulation(rep, n, st, metros) {
  if (fin(n.employed) && n.population_year != null && n.stats_year != null && n.population_year !== n.stats_year) {
    rep.context.push(`${n.stats_year} 年末就业 ${compact(n.employed)}（人口为 ${n.population_year} 年普查数，年份不同，不算比例）`);
  }
  rep.boards.modes = [{
    id: "abs", label: "人口最多", hint: "", cityHint: CITY_HINT,
    states: rank(st, (o) => o.population), metros: rank(metros, (o) => o.population),
  }];
}

// Row subtitle for a city: its figures' year and its provinces' Chinese names.
function cityRowSub(o, st) {
  const zh = new Map(st.map((r) => [r.o.abbr, r.name]));
  const prov = (o.states || []).map((a) => zh.get(a) || a).join("、");
  const e = o.city_economy;
  const pre = Array.isArray(e?.preliminary) && (e.preliminary.includes("gdp_yi") || e.preliminary.includes("gdp_per_capita_yuan")) ? "＊" : "";
  return [e?.year ? `${e.year} 年${pre}` : "", prov].filter(Boolean).join(" · ");
}

function reportGold(rep, nation, n, st, metros) {
  const gdp = (o) => o.gdp ?? o.yields?.gold ?? null;
  const pp = ratio(rep.total, n.population);
  // GDP and population come from different years (the record's gdp_year and population_year): say which.
  const popYear = fin(n.population_year) ? n.population_year : fin(nation.year) ? nation.year : null;
  const years = n.gdp_year && popYear && n.gdp_year !== popYear ? `${n.gdp_year} 年生产总值 ÷ ${popYear} 年人口` : "生产总值 ÷ 人口";
  if (pp != null) rep.context.push(`人均约 ${money(pp)}（推算：${years}）`);
  if (n.gdp_year) rep.context.push(`${n.gdp_year} 年，按当年价格计算`);

  const rows = Object.entries(n.gdp_by_industry || {})
    .filter(([, v]) => fin(v))
    .sort((a, b) => b[1] - a[1])
    .map(([k, v]) => {
      const { label, full } = industryLabel(nation, k, true);
      const s = ratio(v, rep.total);
      return { label, full, iconId: industryIcon(k), emoji: DISTRICT_ICON[k] || "•", value: v, text: dollars(v), sub: s != null ? `占 ${pct(s)}` : "" };
    });
  if (rows.length) rep.breakdown = { title: "分产业增加值", groups: [{ rows }], collapseAfter: GDP_ROWS };

  const perPerson = (o) => ratio(gdp(o), o.population);
  // Cities: the figures the city panel shows (city_economy, in 亿元 / 元 as the source gives them); a city without them is left out.
  const cityGdp = (o) => (fin(o.city_economy?.gdp_yi) ? o.city_economy.gdp_yi * 1e8 : null);
  const cityPer = (o) => (fin(o.city_economy?.gdp_per_capita_yuan) ? o.city_economy.gdp_per_capita_yuan : null);
  const cityHint = "城市数字来自各市统计公报或年鉴，各市最新年份不同（榜上标出），没有城市一级数据的城市不上榜；标＊的是初步核算数，以原表为准。";
  rep.boards.modes = [
    { id: "abs", label: "总量", cityHint, states: rank(st, gdp, { fmt: money, exact: dollars }), metros: rank(metros, cityGdp, { fmt: money, exact: dollars, subOf: (o) => cityRowSub(o, st) }) },
    { id: "rel", label: "人均", hint: `推算：${years}。`, cityHint: cityHint.replace("城市数字", "城市人均数字"), states: rank(st, perPerson, { fmt: money, exact: (v) => exact(Math.round(v), 1, "元") }), metros: rank(metros, cityPer, { fmt: money, exact: (v) => exact(Math.round(v), 1, "元"), subOf: (o) => cityRowSub(o, st) }) },
  ];
}

// 文化: legal-unit employees of 门类 R (economic census), not all employed persons, so there is no share of 年末就业人员
// and no specialisation board: the two tables count different things.
function reportCulture(rep, st) {
  const y = (o) => o.yields?.culture;
  rep.boards.modes = [{ id: "abs", label: "从业人员数", states: rank(st, y, { exact: (v) => exact(v, 1, "人") }), metros: [] }];
}

function reportJobs(rep, def, nation, n, st) {
  const key = def.key;
  const nShare = ratio(rep.total, n.employed);
  if (nShare != null) rep.context.push(`占 ${compact(n.employed)} 就业人员的 ${pct(nShare)}`);

  const inds = Array.isArray(def.yield?.industries) ? def.yield.industries : [];
  const gdpOf = inds.map((k) => n.gdp_by_industry?.[k]);
  if (inds.length && gdpOf.every(fin) && fin(n.gdp)) {
    const sum = gdpOf.reduce((a, b) => a + b, 0);
    rep.context.push(`该产业增加值 ${dollars(sum)}，占生产总值 ${pct(sum / n.gdp)}${n.gdp_year ? `（${n.gdp_year} 年）` : ""}`);
  }
  if (inds.some((k) => fin(n.gdp_by_industry?.[k])) && nation.gdp_vintage && nation.gdp_vintage !== rep.source) {
    rep.source = `就业：${rep.source}；增加值：${nation.gdp_vintage}`;
  }
  const rows = inds
    .map((k) => {
      const v = n.jobs?.[k];
      if (!fin(v)) return null;
      const { label, full } = industryLabel(nation, k);
      const s = ratio(v, n.employed);
      const g = n.gdp_by_industry?.[k];
      const sub = [s != null ? `占全部就业 ${pct(s)}` : "", fin(g) ? `增加值 ${dollars(g)}` : ""].filter(Boolean).join(" · ");
      return { label, full, iconId: industryIcon(k), emoji: DISTRICT_ICON[k] || "•", value: v, text: compact(v), sub };
    })
    .filter(Boolean)
    .sort((a, b) => b.value - a.value);
  if (rows.length) rep.breakdown = { title: "分产业就业", note: `${n.stats_year ?? nation.year} 年末就业人员，按三次产业分。`, groups: [{ rows }] };

  const y = (o) => o.yields?.[key];
  const lq = (o) => (nShare ? ratio(ratio(y(o), o.employed), nShare) : null);
  const shareSub = (o) => {
    const s = ratio(y(o), o.employed);
    return s != null ? `占就业 ${pct(s)}` : "";
  };
  rep.boards.modes = [
    { id: "abs", label: "就业人数", states: rank(st, y, { exact: (v) => exact(v, 1e4, "万人") }), metros: [] },
    {
      id: "rel", label: "专业化程度",
      hint: `推算：该省${def.label}占全部就业的比例，相当于${nation.total_label || "31 个省（区、市）合计"}占比（${pct(nShare)}）的几倍。`,
      states: rank(st, lq, { fmt: (v) => `${v.toFixed(2)} 倍`, exact: (v) => `相当于全国占比的 ${v.toFixed(3)} 倍`, subOf: shareSub }), metros: [],
    },
  ];
}

// A money yield other than GDP (Science = R&D spending): largest, and as a share of GDP.
function reportAmount(rep, n, st) {
  const key = rep.key;
  const v = (o) => o.yields?.[key] ?? null;
  // The share divides two figures of one year. Science (R&D) is newer than GDP, so its share uses the R&D figure of
  // the GDP year (`rd_spending_gdp_year`), not the newer amount ranked under 总量.
  const sameYear = key === "science" && n.years && n.years.rd_spending !== n.years.gdp;
  const num = (o) => (sameYear ? o.rd_spending_gdp_year ?? null : v(o));
  const share = ratio(sameYear ? num(n) : rep.total, n.gdp);
  if (share != null) rep.context.push(`占生产总值 ${pct(share, 2)}${n.gdp_year ? `（${sameYear ? `${n.gdp_year} 年经费 ÷ ${n.gdp_year} 年生产总值` : `${n.gdp_year} 年`}，推算）` : ""}`);
  const ofGdp = (o) => ratio(num(o), o.gdp);
  rep.boards.modes = [
    { id: "abs", label: "总量", states: rank(st, v, { fmt: money, exact: dollars }), metros: [] },
    {
      id: "rel", label: "占生产总值",
      hint: sameYear ? `推算：${n.gdp_year} 年经费 ÷ 该省 ${n.gdp_year} 年地区生产总值（“总量”一栏是 ${n.years.rd_spending} 年经费）。` : "推算：经费 ÷ 该省同年地区生产总值。",
      states: rank(st, ofGdp, { fmt: (x) => pct(x, 2), exact: (x) => pct(x, 3) }), metros: [],
    },
  ];
}

// ---------------------------------------------------------------------------------------------------------------
// DOM

const defIcon = (def, size) => (def.yield ? glyph(def.yield, size) : icon(def.iconId, def.emoji, { size }));

function barsHtml(bd, expanded) {
  const all = bd.groups.flatMap((g) => g.rows);
  const max = Math.max(0, ...all.map((r) => Math.abs(r.value)));
  let shown = 0;
  const limit = bd.collapseAfter && !expanded ? bd.collapseAfter : Infinity;
  const groups = bd.groups
    .map((g) => {
      const rows = g.rows
        .filter(() => shown++ < limit)
        .map((r) => {
          const w = max > 0 ? (Math.abs(r.value) / max) * 100 : 0;
          const ic = r.iconId || r.emoji ? `<span class="yr-bic" aria-hidden="true">${icon(r.iconId, r.emoji, { size: 15 })}</span>` : "";
          const tip = [r.full || r.label, r.sub, r.text].filter(Boolean).join(" · ");
          return `<div class="yr-bar${r.strong ? " strong" : ""}${ic ? "" : " noic"}" title="${esc(tip)}">
            ${ic}<span class="yr-bl">${esc(r.label)}${r.sub ? ` <span class="muted">${esc(r.sub)}</span>` : ""}</span>
            <span class="yr-bv${r.tone ? " " + r.tone : ""}">${esc(r.text)}</span>
            <span class="yr-track"><i class="${r.tone || ""}" style="width:${w.toFixed(1)}%"></i></span></div>`;
        })
        .join("");
      if (!rows) return "";
      return `${g.title ? `<h4>${esc(g.title)}</h4>` : ""}${rows}`;
    })
    .join("");
  const more = bd.collapseAfter && all.length > bd.collapseAfter
    ? `<button class="yr-more" data-more aria-expanded="${expanded}">${expanded ? "收起" : `全部显示（${all.length} 项）`}</button>` : "";
  return groups + more;
}

function boardHtml(rows) {
  if (!rows?.length) return `<p class="muted yr-empty">无数据。</p>`;
  const max = Math.max(0, ...rows.map((r) => Math.abs(r.value)));
  return `<ol class="yr-list">${rows
    .map((r) => {
      const w = max > 0 ? (Math.abs(r.value) / max) * 100 : 0;
      const tip = `打开${r.name}${r.exact && r.exact !== r.text ? `（${r.exact}）` : ""}`;
      return `<li><button class="yr-row" data-kind="${r.kind}" data-ref="${esc(r.ref)}" title="${esc(tip)}">
        <span class="yr-rk">${r.rank}</span>
        <span class="yr-nm">${esc(r.name)}${r.sub ? ` <span class="muted">${esc(r.sub)}</span>` : ""}</span>
        <span class="yr-v">${esc(r.text)}</span>
        <span class="yr-track"><i style="width:${w.toFixed(1)}%"></i></span></button></li>`;
    })
    .join("")}</ol>`;
}

/**
 * Wire the top-bar buttons (rendered by topbar.js with data-report="<key>") to the dropdown #yield-report.
 * opts: {nation, states, cities, onState(index), onCity(city)}
 */
export function initYieldReports(opts) {
  const bar = document.getElementById("yields");
  const pop = document.getElementById("yield-report");
  const none = { open() {}, close() {}, toggle() {}, get isOpen() { return false; }, build: () => null };
  if (!bar || !pop) return none;
  const data = { nation: opts.nation, states: opts.states, cities: opts.cities };
  const cityById = new Map((opts.cities || []).map((c) => [String(c.id), c]));
  const cache = new Map();
  const build = (key) => {
    if (!cache.has(key)) cache.set(key, buildReport(key, data));
    return cache.get(key);
  };
  let current = null; // {key, btn, rep}
  let tab = opts.states?.length ? "states" : "metros"; // remembered across reports
  let mode = "abs";
  let expanded = false;

  const buttons = () => [...bar.querySelectorAll("[data-report]")];
  const isMobile = () => matchMedia("(max-width: 700px)").matches;

  function position() {
    if (!current) return;
    const top = document.getElementById("topbar")?.getBoundingClientRect().bottom ?? 40;
    pop.style.top = Math.round(top) + (isMobile() ? 0 : 6) + "px";
    if (isMobile()) {
      pop.style.left = "";
      return;
    }
    const r = current.btn.getBoundingClientRect();
    const w = pop.offsetWidth || 440;
    const left = Math.max(8, Math.min(innerWidth - w - 8, r.left - 14));
    pop.style.left = Math.round(left) + "px";
  }

  function render() {
    const { rep } = current;
    const def = rep.def;
    const modes = rep.boards.modes;
    if (!modes.some((m) => m.id === mode)) mode = modes[0]?.id || "abs";
    const m = modes.find((x) => x.id === mode);
    const hasStates = modes.some((x) => x.states.length), hasMetros = modes.some((x) => x.metros.length);
    if (tab === "states" && !hasStates && hasMetros) tab = "metros";
    else if (tab === "metros" && !hasMetros && hasStates) tab = "states";
    pop.style.setProperty("--yc", def.color || "var(--gold-bright)");
    pop.innerHTML = `
      <div class="yr-head">
        <span class="yr-ic" style="color:${esc(def.color)}">${defIcon(def, 26)}</span>
        <div class="yr-titles"><div class="yr-kind">全国报告</div><h2 id="yr-title">${esc(def.name)}</h2></div>
        <button class="icon-btn yr-close" aria-label="关闭报告（Esc）" title="关闭（Esc）">${icon("close", "✕", { size: 12 })}</button>
      </div>
      <div class="yr-total"><b style="color:${esc(def.color)}">${esc(rep.totalText)}</b>
        ${rep.context.length ? `<ul class="yr-ctx">${rep.context.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>` : ""}</div>
      ${rep.definition ? `<p class="yr-def">${esc(rep.definition)}</p>` : ""}
      ${rep.source ? `<div class="yr-src">来源：${esc(rep.source)}</div>` : ""}
      ${rep.breakdown ? `<section class="yr-sec"><h3>${esc(rep.breakdown.title)}</h3>
        ${rep.breakdown.note ? `<p class="yr-note">${esc(rep.breakdown.note)}</p>` : ""}
        <div class="yr-bars">${barsHtml(rep.breakdown, expanded)}</div></section>` : ""}
      ${modes.length ? `<section class="yr-sec"><h3>排行榜</h3>
        <div class="yr-controls">
          <div class="yr-tabs" role="tablist" aria-label="范围">
            <button role="tab" id="yr-tab-states" data-tab="states" aria-controls="yr-board" aria-selected="${tab === "states"}" tabindex="${tab === "states" ? 0 : -1}" ${hasStates ? "" : "disabled"}>省份</button>
            <button role="tab" id="yr-tab-metros" data-tab="metros" aria-controls="yr-board" aria-selected="${tab === "metros"}" tabindex="${tab === "metros" ? 0 : -1}" ${hasMetros ? "" : "disabled"}>城市</button>
          </div>
          ${modes.length > 1 ? `<div class="yr-modes" role="group" aria-label="排名方式">${modes
            .map((x) => `<button data-mode="${x.id}" aria-pressed="${x.id === mode}">${esc(x.label)}</button>`).join("")}</div>` : ""}
        </div>
        <p class="yr-note yr-hint">${esc(hintText(m))}</p>
        <div id="yr-board" role="tabpanel" aria-labelledby="yr-tab-${tab}">${boardHtml(m?.[tab])}</div></section>` : ""}
      `;
  }

  // The ranking's hint; on the Cities tab, the note that city populations are estimates.
  function hintText(m) {
    return [m?.hint || "", tab === "metros" ? m?.cityHint || "" : ""].filter(Boolean).join(" ");
  }

  // Re-render the leaderboard only (keeps focus on the control that changed it).
  function renderBoard() {
    const m = current.rep.boards.modes.find((x) => x.id === mode);
    pop.querySelectorAll("[data-tab]").forEach((b) => {
      const on = b.dataset.tab === tab;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    pop.querySelectorAll("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
    const hint = pop.querySelector(".yr-hint");
    if (hint) hint.textContent = hintText(m);
    const board = pop.querySelector("#yr-board");
    if (board) {
      board.setAttribute("aria-labelledby", `yr-tab-${tab}`);
      board.innerHTML = boardHtml(m?.[tab]);
    }
  }

  function open(key, btn) {
    const rep = build(key);
    if (!rep) return;
    if (current && current.btn !== btn) current.btn.setAttribute("aria-expanded", "false");
    if (!current || current.key !== key) {
      expanded = false;
      mode = "abs"; // each report opens on its main ranking; the Provinces / Cities tab is remembered
    }
    current = { key, btn, rep };
    for (const b of buttons()) b.classList.toggle("open", b === btn);
    btn.setAttribute("aria-expanded", "true");
    pop.setAttribute("aria-labelledby", "yr-title");
    render();
    pop.hidden = false;
    pop.scrollTop = 0;
    position();
    // Keep the anchor visible when the bar has scrolled (narrow screens).
    btn.scrollIntoView?.({ block: "nearest", inline: "nearest" });
    pop.focus({ preventScroll: true });
  }

  function close(restoreFocus = true) {
    if (!current) return;
    const { btn } = current;
    btn.setAttribute("aria-expanded", "false");
    btn.classList.remove("open");
    current = null;
    pop.hidden = true;
    pop.innerHTML = "";
    if (restoreFocus && document.contains(btn)) btn.focus();
  }

  bar.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-report]");
    if (!btn) return;
    if (current?.btn === btn) close();
    else open(btn.dataset.report, btn);
  });

  pop.addEventListener("click", (e) => {
    const t = e.target.closest("button");
    if (!t || !current) return;
    if (t.classList.contains("yr-close")) return close();
    if (t.dataset.tab) {
      tab = t.dataset.tab;
      return renderBoard();
    }
    if (t.dataset.mode) {
      mode = t.dataset.mode;
      return renderBoard();
    }
    if (t.hasAttribute("data-more")) {
      expanded = !expanded;
      const bars = pop.querySelector(".yr-bars");
      if (bars) bars.innerHTML = barsHtml(current.rep.breakdown, expanded);
      pop.querySelector("[data-more]")?.focus();
      return;
    }
    if (t.dataset.kind === "state") {
      close(false);
      return opts.onState?.(Number(t.dataset.ref));
    }
    if (t.dataset.kind === "city") {
      const city = cityById.get(t.dataset.ref);
      if (!city) return close();
      close(false);
      return opts.onCity?.(city);
    }
  });

  // The report is a non-modal popover that logically follows its stat button: Shift+Tab from its first control
  // goes back to the button, Tab past its last control closes it and moves on to whatever follows the button.
  const FOCUSABLE = "button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";
  const visible = (el) => el.getClientRects().length > 0 && !el.closest("[hidden]");
  pop.addEventListener("keydown", (e) => {
    if (e.key !== "Tab" || e.altKey || e.ctrlKey || e.metaKey || !current) return;
    const inside = [...pop.querySelectorAll(FOCUSABLE)].filter(visible);
    const first = inside[0], last = inside.at(-1);
    if (e.shiftKey && (e.target === pop || e.target === first)) {
      e.preventDefault();
      current.btn.focus();
    } else if (!e.shiftKey && (e.target === last || !inside.length)) {
      const all = [...document.querySelectorAll(FOCUSABLE)].filter((el) => visible(el) && !pop.contains(el));
      const next = all[all.indexOf(current.btn) + 1];
      e.preventDefault();
      close(!next);
      next?.focus();
    }
  });
  // From the button, Tab goes into the open report rather than to the next stat.
  bar.addEventListener("keydown", (e) => {
    if (e.key !== "Tab" || e.shiftKey || e.altKey || e.ctrlKey || e.metaKey || !current || e.target !== current.btn) return;
    const first = [...pop.querySelectorAll(FOCUSABLE)].find(visible);
    if (!first) return;
    e.preventDefault();
    first.focus();
  });
  // Focus moving anywhere else (search via "/" or Cmd+K, the share button, Tab elsewhere) closes the report, so
  // only one popover is ever open.
  document.addEventListener("focusin", (e) => {
    if (current && !pop.contains(e.target) && e.target !== current.btn) close(false);
  });

  // Tabs: arrow keys move between them (WAI-ARIA tabs pattern).
  pop.addEventListener("keydown", (e) => {
    const t = e.target.closest?.("[role=tab]");
    if (!t || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
    const tabs = [...pop.querySelectorAll("[role=tab]:not([disabled])")];
    let i = tabs.indexOf(t);
    if (i < 0 || tabs.length < 2) return;
    i = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : (i + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    e.preventDefault();
    tab = tabs[i].dataset.tab;
    renderBoard();
    tabs[i].focus();
  });

  document.addEventListener("pointerdown", (e) => {
    if (current && !pop.contains(e.target) && !e.target.closest?.("[data-report]")) close(false);
  });
  window.addEventListener("resize", position);
  bar.addEventListener("scroll", position, { passive: true });
  document.getElementById("topbar")?.addEventListener("scroll", position, { passive: true });

  return {
    open(key) {
      const btn = buttons().find((b) => b.dataset.report === key);
      if (btn) open(key, btn);
    },
    close,
    toggle(key) {
      if (current?.key === key) close();
      else this.open(key);
    },
    build,
    get isOpen() { return !!current; },
    get key() { return current?.key ?? null; },
  };
}
