// The city screen: a docked dashboard (a bottom sheet on phones) with the header (and its city-type badge),
// 概况 (Citizens figure rows from citizens.json when it exists, population series, land use, counties), 区域
// (districts.json + military.json), 经济, 就业, 资源 and 对比; a section or tab with no data is hidden. Plain HTML
// strings + inline SVG charts; render(el, model, handlers) fills `el`. The
// citizens and districts files load on demand (h.loadData) and fill their sections when they arrive.
import { dollars, esc, exact, int, pct, persons, cityPop, cityPopNote, cityPopLabel } from "../../format.js";
import { populationRank, censusCohortText, popRankNote, POP_ESTIMATE_NOTE, POP_RANK_ABSENT_NOTE } from "../../populationRank.js";
import { compact, money, popShort, yieldValue } from "./fmt.js";
import { icon, glyph } from "../../ui/icon.js";
import { css } from "../../color.js";
import { isCapital } from "../../world.js";
import { sparkline, meter, bar } from "./charts.js";
import { popSeries, rankCount, resourceValue, LAND } from "./model.js";
import { citizensHtml, hasCitizens, mountCitizens } from "./citizens.js";
import { hubRows, HUB_SOURCE } from "../../ui/cityPanel.js";
import { economyDockHtml } from "../../ui/cityEconomy.js";
import { cultureListsDockHtml, hasCultureLists } from "../../ui/cultureLists.js";
import { cityUrbanDockHtml, hasUrban, municipalDockHtml, hasMunicipal } from "../../ui/cityUrban.js";
import { houseDockHtml, airDockHtml } from "../../ui/cityLiving.js";
import { censusPeopleDockHtml } from "../../ui/cityCensusPeople.js";
import { badgeHtml, cityDistricts, districtsHtml, hasDistricts } from "./districts.js";
import { detailName, hasQuxian, mountQuxian } from "./quxian.js";

const TABS = [
  ["citizens", "概况", "pop"],
  ["districts", "区域", "l-developed"],
  ["quxian", "分区", "l-developed"],
  ["economy", "经济", "y-gold"],
  ["workforce", "就业", "y-production"],
  ["resources", "资源", "resources"],
  ["hubs", "港口机场", "resources"],
  ["compare", "对比", "layers"],
];

const REF = "31 个省（区、市）合计"; // what the "nation" figures in nation.json are (the sum of the 31 provincial-level units)

const signed = (g, d = 1) => (g == null ? "无数据" : `${g >= 0 ? "+" : "−"}${Math.abs(g * 100).toFixed(d)}%`);
const rankCache = new WeakMap();
function countOf(cities, key) {
  let m = rankCache.get(cities);
  if (!m) rankCache.set(cities, (m = new Map()));
  if (!m.has(key)) m.set(key, rankCount(cities, key));
  return m.get(key);
}

function rankBadge(rank, of, label, tip) {
  if (rank == null) return "";
  const tier = rank <= 10 ? "gold" : rank <= 50 ? "silver" : "bronze";
  return `<div class="cv-rank ${tier}" title="${esc(tip || `${label}：第 ${rank} 位（共 ${of} 个城市），第 1 位为最高`)}">
    <span class="cv-medal">第${rank}位</span><span class="cv-rank-l">${esc(label)}</span></div>`;
}

// The population badge: the rank among the census cities, with the size of that cohort right beside it.
function popRankBadge(pr) {
  if (pr.rank == null) return "";
  const tier = pr.rank <= 10 ? "gold" : pr.rank <= 50 ? "silver" : "bronze";
  const tip = `人口：在 ${censusCohortText(pr.of)}中第 ${pr.rank} 位，第 1 位为最高`;
  return `<div class="cv-rank ${tier}" title="${esc(tip)}">
    <span class="cv-medal">第 ${pr.rank} 位</span><span class="cv-rank-l">/ ${esc(censusCohortText(pr.of))}</span></div>`;
}

function lqBadge(lq) {
  if (lq == null) return "";
  const tip = `区位商：该占比相当于${REF}占比的 ${lq.toFixed(2)} 倍`;
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip)}">×${lq.toFixed(1)}</span>`;
}

function medallion(id, fallback, bg, size = 18) {
  return `<span class="cv-med" style="--bg:${esc(bg)}">${icon(id, fallback, { size })}</span>`;
}

// --- header --------------------------------------------------------------------------------------------------------
function header(m) {
  const c = m.city, n = m.nation.nation;
  const cities = m.cityList;
  const col = css(m.stateRGB);
  const chips = m.states.filter((s) => s.name).map((s) => (s.index >= 0
    ? `<button class="chip" data-state="${s.index}" title="打开${esc(s.name)}">${esc(s.name)}</button>`
    : `<span class="chip">${esc(s.name)}</span>`)).join("");
  const g = Number.isFinite(c.growth) ? c.growth : null;
  const yrs = Array.isArray(c.growth_years) ? c.growth_years : null;
  const growth = g == null ? "" : `<span class="cv-growth ${g >= 0 ? "good" : "bad"}" title="人口变化${yrs ? `（${yrs[0]}–${yrs[1]} 年）` : ""}${n.growth != null ? `；${REF}：${signed(n.growth)}` : ""}">${g >= 0 ? "▲" : "▼"} ${Math.abs(g * 100).toFixed(1)}%${yrs ? ` <small>自 ${yrs[0]} 年</small>` : ""}</span>`;
  const perCap = c.gdp != null && c.population ? c.gdp / c.population : null;
  const r = c.ranks || {};
  const N = (k) => countOf(cities, k);
  // A 直辖市's figures are the province-level ones: its GDP rank is among the provinces, not among cities.
  const prov = c.figures_from === "province";
  const pr = c.province_ranks || {};
  const provBadge = (rank, label) => (prov && rank != null
    ? rankBadge(rank, c.province_rank_of, `${label}（省级）`, `${label}：在 ${c.province_rank_of} 个省（区、市）中第 ${rank} 位，第 1 位为最高`) : "");
  const popRank = populationRank(c, cities);
  const ranks = [
    popRankBadge(popRank),
    provBadge(pr.gold, "地区生产总值"),
    rankBadge(r.gdp, N("gdp"), "地区生产总值"),
    rankBadge(r.gdp_per_capita, N("gdp_per_capita"), "人均产值"),
    rankBadge(r.growth, N("growth"), "人口增长", r.growth != null ? `人口增长：第 ${r.growth} 位（共 ${N("growth")} 个城市），第 1 位增长最快` : ""),
  ].join("");
  const kind = isCapital(c) ? "首都" : c.type === "直辖市" ? "直辖市" : c.province_capital ? "省会" : "城市";
  const popTip = c.population != null ? `${cityPop(c)}（${cityPopNote(c)}）` : "";
  return `
  <div class="sheet-grip cv-grip" aria-hidden="true"></div>
  <header class="cv-head" style="--sc:${col}">
    <div class="cv-ribbon" aria-hidden="true"></div>
    <button class="icon-btn cv-close" data-close aria-label="关闭（Esc）" title="关闭（Esc）">${icon("close", "✕", { size: 13 })}</button>
    <div class="cv-kind">城市详情 · ${kind}</div>
    <div class="cv-title">
      <div class="cv-crest" aria-hidden="true"><span>${esc(popShort(c.population))}</span></div>
      <div class="cv-tt">
        <h2 class="cv-name" tabindex="-1">${isCapital(c) ? `<span class="cv-cap" title="首都">★</span> ` : ""}${esc(c.name)}</h2>
        <div class="cv-typeslot" data-ctype></div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}
      </div>
    </div>
    <div class="cv-headline">
      <div class="cv-big"${c.gdp == null ? ` style="grid-column:1/-1"` : ""} title="${esc(popTip)}"><span class="lbl">${icon("pop", "👥", { size: 13 })} ${cityPopLabel(c)}</span><b>${esc(cityPop(c))}</b>${
        c.population != null ? `<span class="cv-sub">（${cityPopNote(c)}）</span>` : ""}${growth}</div>
      ${c.gdp == null ? "" : `<div class="cv-big"><span class="lbl">${icon("y-gold", "💰", { size: 13 })} 地区生产总值${c.gdp_year ? `（${c.gdp_year} 年）` : ""}</span><b>${money(c.gdp)}</b>${
        perCap != null ? `<span class="cv-sub">人均 ${money(perCap)}</span>` : ""}</div>`}
    </div>
    ${ranks ? `<div class="cv-ranks" aria-label="${popRank.rank != null ? `人口在 ${popRank.of} 个有 2020 年普查数的城市中的排名；` : ""}${prov ? `经济在 ${c.province_rank_of} 个省（区、市）中的排名` : `其他项在地图上 ${cities.length} 个城市中的排名`}">${ranks}</div>` : ""}
    ${popRank.rank != null ? `<p class="cv-note cv-rank-note">${popRankNote(popRank.of)}</p>`
      : `<p class="cv-note cv-rank-note">${popRank.reason === "estimate" ? POP_ESTIMATE_NOTE : POP_RANK_ABSENT_NOTE}</p>`}
  </header>
  <nav class="cv-tabs" aria-label="城市详情分区">
    ${TABS.map(([id, label, ic]) => `<button type="button" data-tab="${id}">${icon(ic, "•", { size: 14 })}<span>${label}</span></button>`).join("")}
  </nav>`;
}

// --- overview (Citizens rows from citizens.json when it exists, population series, statistics, land use, counties)
// The section is hidden when none of that has data; the citizen rows and the district cards arrive later and show
// their section when they do.
function tileLegend(m) {
  const counts = new Map();
  for (const t of m.tiles) if (t.land) counts.set(t.land.key, (counts.get(t.land.key) || 0) + 1);
  if (!counts.size) return "";
  return `<div class="cv-tl">${LAND.filter((g) => counts.has(g.key)).map((g) =>
    `<span class="cv-tl-i"><i style="background:${esc(m.landColor(g.key))}"></i>${esc(g.label)} <small>${counts.get(g.key)} 格</small></span>`).join("")}</div>`;
}

function tilesNote(m) {
  const anyRes = m.tiles.some((t) => t.residents != null);
  const anyLand = m.tiles.some((t) => t.land);
  if (m.tiles.length > 1) {
    const parts = [];
    if (anyRes) parts.push("<b>估计居民数</b>（县人口密度 × 格面积，是估计值，不是普查数）");
    if (anyLand) parts.push("<b>主要用地</b>（占该格土地的比例）");
    return `在地图上，城市范围内的每个六边形格显示${parts.join("和")}${m.residentsSum > 0
      ? `。按这个估计，${m.tiles.length} 个格合计约 ${persons(m.residentsSum)}` : ""}。`;
  }
  const t = m.tiles[0];
  return `这座城市只占一个地图格（约 ${compact(m.hexArea)} 平方公里）${t?.land
    ? `；该格的主要用地是${t.land.label}，约占该格土地的 ${pct(t.land.share, 0)}` : ""}。`;
}

// A 直辖市's land cover: the province record's shares (mean of the map's land-cover samples over the unit's hexes),
// grouped as the tile legend groups them. An estimate from samples, not a survey of area.
function landShares(c) {
  if (c.figures_from !== "province" || !c.land) return "";
  const rows = LAND.map((g) => ({ g, v: g.keys.reduce((a, k) => a + (Number.isFinite(c.land[k]) ? c.land[k] : 0), 0) }))
    .filter((x) => x.v > 0).sort((a, b) => b.v - a.v);
  if (!rows.length) return "";
  return `<h4 class="cv-h4">全市土地覆盖 <span class="muted">（估算）</span></h4>
    <div class="cv-inds">${rows.map(({ g, v }) => `<div class="cv-ind" title="${esc(g.label)}：约占全市土地的 ${pct(v)}">
      <span class="cv-ind-ic" style="--bg:#3a4a5e">${g.icon ? icon(g.icon, "•", { size: 13 }) : "•"}</span>
      <span class="cv-ind-n">${esc(g.label)}</span><span class="cv-ind-v">${pct(v, 1)}</span>${bar(v, "#c9a45c")}</div>`).join("")}</div>
    <p class="cv-note">按地图六边形格的土地覆盖采样取平均，是估算，不是面积普查。</p>`;
}

function citizens(m) {
  const c = m.city, n = m.nation.nation;
  const series = popSeries(c);
  const ch = series.length >= 2 ? series.at(-1).value / series[0].value - 1 : null;
  // sub: the small line beside the value; by default the 31-province value, left out when there is none.
  const row = (ic, fb, label, v, us, fmt, better, max, sub = us != null ? `${REF} ${fmt(us)}` : "", tick = us) => `
    <div class="cv-stat">
      <div class="cv-stat-top"><span class="sl">${icon(ic, fb, { size: 14 })}${esc(label)}</span>
        <span class="sv"><b>${fmt(v)}</b>${sub ? `<small>${sub}</small>` : ""}</span></div>
      ${v == null ? "" : meter(v, tick, max ?? Math.max(v || 0, us || 0) * 1.35, better)}
    </div>`;
  // Employed residents: a count has no 31-province figure to sit beside, so the share of residents is shown.
  const empShare = c.employed != null && c.population > 0 ? c.employed / c.population : null;
  const usEmpShare = n.employed != null && n.population > 0 ? n.employed / n.population : null;
  const empSub = empShare == null ? ""
    : `占居民 ${pct(empShare)}${usEmpShare != null ? ` · ${REF} ${pct(usEmpShare)}` : ""}`;
  const stats = [
    [c.employed, () => row("pop", "👥", "就业居民", c.employed, null, int, null, c.population, empSub, usEmpShare != null ? usEmpShare * c.population : null)],
    [c.unemployment, () => row("unemployment", "😐", "失业率", c.unemployment, n.unemployment, (x) => pct(x), "low")],
    [c.median_income, () => row("l-income", "💵", "家庭收入中位数", c.median_income, n.median_income, dollars, "high")],
    [c.median_rent, () => row("l-homeownership", "🔑", "月租金中位数", c.median_rent, n.median_rent, dollars, null)],
    [c.home_value, () => row("l-home", "🏠", "住房价值中位数", c.home_value, n.home_value, dollars, null)],
    [c.rent_burden, () => row(null, "⚖️", "租金负担（租金 ÷ 收入）", c.rent_burden, n.rent_burden, (x) => pct(x), "low")],
  ];
  const anyStat = stats.some(([v]) => v != null);
  const legend = tileLegend(m);
  const landHtml = landShares(c);
  const counties = c.counties || [];
  const shown = series.length >= 2 || anyStat || !!legend || !!landHtml || counties.length > 0;
  return `
  <section class="cv-sec" id="cv-citizens" data-sec="citizens" aria-labelledby="cv-h-citizens"${shown ? "" : " hidden"}>
    <h3 id="cv-h-citizens">${icon("pop", "👥", { size: 15 })}概况</h3>
    <div class="cv-citizens" data-citizens></div>
    ${series.length >= 2 ? `<h4 class="cv-h4">人口</h4>
    <div class="cv-card">
      <div class="cv-card-h"><span>人口 ${series[0].year}–${series.at(-1).year} 年</span>${
        ch != null ? `<span class="${ch >= 0 ? "good" : "bad"}">${signed(ch)}</span>` : ""}</div>
      ${sparkline(series, { fmt: (v) => popShort(v), title: `${c.name}的人口逐年变化` })}
    </div>` : ""}
    ${anyStat ? `<div class="cv-stats">${stats.filter(([v]) => v != null).map(([, f]) => f()).join("")}</div>` : ""}
    ${landHtml}
    ${legend ? `<div class="cv-legend-tiles"><h4 class="cv-h4">地图上的用地</h4>${legend}<p>${tilesNote(m)}</p></div>` : ""}
    ${counties.length ? `<h4 class="cv-h4">下辖县区 <span class="muted">（${counties.length}）</span></h4>
    <div class="cv-counties" data-counties><p class="muted cv-note">正在载入县区表…</p></div>` : ""}
  </section>`;
}

export function countiesTable(m, data) {
  const c = m.city;
  if (!data || !Array.isArray(data.rows)) return `<p class="muted cv-note">无法载入县区表。</p>`;
  const col = Object.fromEntries(data.columns.map((k, j) => [k, j]));
  const want = new Set(c.counties || []);
  const rows = data.rows.filter((r) => want.has(r[col.geoid])).sort((a, b) => (b[col.population] || 0) - (a[col.population] || 0));
  if (!rows.length) return `<p class="muted cv-note">这座城市没有县区数据。</p>`;
  const maxPop = rows[0][col.population] || 1;
  const show = rows.slice(0, 8);
  const vint = data.vintage ? esc(data.vintage) : "";
  return `<div class="cv-ctable" role="table" aria-label="下辖县区">
    <div class="cv-cr cv-cr-h" role="row"><span role="columnheader">县区</span><span role="columnheader">人口</span><span role="columnheader">人/平方公里</span><span role="columnheader">收入</span></div>
    ${show.map((r) => `<div class="cv-cr" role="row">
      <span role="cell" class="cv-cn">${esc(r[col.name])} <small>${esc(r[col.state])}</small>${bar(r[col.population] / maxPop, "var(--sc, #c9a45c)")}</span>
      <span role="cell">${compact(r[col.population])}</span><span role="cell">${int(r[col.density])}</span>
      <span role="cell">${money(r[col.income])}</span></div>`).join("")}
    ${rows.length > show.length ? `<p class="muted cv-note">另有 ${rows.length - show.length} 个。</p>` : ""}
    ${vint ? `<p class="cv-note">来源：${vint}。</p>` : ""}
  </div>`;
}

// --- districts -----------------------------------------------------------------------------------------------------
// Hidden until districts.json / military.json arrive and give this city something to show.
function districts() {
  return `
  <section class="cv-sec" id="cv-districts" data-sec="districts" aria-labelledby="cv-h-districts" hidden>
    <h3 id="cv-h-districts">${icon("l-developed", "🏙", { size: 15 })}区域</h3>
    <div data-districts></div>
  </section>`;
}

// --- 分区: the administrative districts of a city with a detail file (quxian.js); hidden until the file arrives ---------
function quxian() {
  return `
  <section class="cv-sec" id="cv-quxian" data-sec="quxian" aria-labelledby="cv-h-quxian" hidden>
    <h3 id="cv-h-quxian">${icon("l-developed", "🏙", { size: 15 })}分区</h3>
    <div data-quxian></div>
  </section>`;
}

// Income, grain, R&D, electricity and colleges (nation.json `fields`), where the city carries them (a 直辖市). The
// share of the 31-province total is a derived figure and says so.
const FIELD_IC = { disposable_income: ["l-income", "💵"], grain_output: ["y-food", "🌾"], rd_spending: ["y-science", "🔬"],
  electricity: [null, "⚡"], colleges: [null, "🎓"],
  museum_count: [null, "🏛️"], museum_visits: [null, "🏛️"], library_count: [null, "📚"], library_holdings: [null, "📚"] };
function fieldStats(c, nat) {
  const n = nat.nation;
  const rows = Object.entries(nat.fields || {}).filter(([k]) => c[k] != null).map(([k, f]) => {
    const [ic, fb] = FIELD_IC[k] || [null, "•"];
    const text = f.unit === "cny" ? dollars(c[k]) : exact(c[k], 1, f.unit);
    const share = n[k] ? `占${REF} ${pct(c[k] / n[k], 2)}（推算）` : "";
    return `<div class="cv-stat" title="${esc(f.note || "")}"><div class="cv-stat-top"><span class="sl">${icon(ic, fb, { size: 14 })}${esc(f.label)}${f.year ? `（${f.year} 年）` : ""}</span>
      <span class="sv"><b>${text}</b>${share ? `<small>${share}</small>` : ""}</span></div></div>`;
  });
  return rows.length ? `<h4 class="cv-h4">居民与产业</h4><div class="cv-stats">${rows.join("")}</div>` : "";
}

// --- economy -------------------------------------------------------------------------------------------------------
function economy(m) {
  const c = m.city, nat = m.nation, n = nat.nation;
  const r = c.ranks || {};
  const cities = m.cityList;
  const gi = m.gdpInds;
  const anyYield = nat.yields.some((y) => Number.isFinite(c.yields?.[y.key]));
  // Nothing to show: no GDP, no yield and no industry split.
  if (c.gdp == null && !anyYield && !gi.length && !c.city_economy && !c.house_price_index && !c.air_quality_rank && !hasCultureLists(c.culture_lists) && !hasUrban(c.urban, false) && !hasMunicipal(c.municipal_figures)) return "";
  const perCap = c.gdp != null && c.population ? c.gdp / c.population : null;
  const usPerCap = n.gdp && n.population ? n.gdp / n.population : null;
  const prov = c.figures_from === "province";
  const yields = nat.yields.map((y) => {
    const v = c.yields?.[y.key];
    const rk = prov ? c.province_ranks?.[y.key] : r[y.key];
    const of = prov ? c.province_rank_of : countOf(cities, y.key);
    // A null 文化 is a city with no figure: the census table is by province only.
    const why = v == null && y.key === "culture" ? "无数据：分市无可比统计表。" : y.description || "";
    return `<div class="cv-yield" style="--yc:${esc(y.color)}" title="${esc(y.label)}：${esc(why)}">
      <div class="ico">${glyph(y, 20)}</div><div class="val">${yieldValue(y, v)}</div>
      <div class="lbl">${esc(y.label)}</div>
      ${rk != null ? `<div class="rk">第 ${rk} 位 <small>共 ${of} 个${prov ? "省（区、市）" : ""}</small></div>` : ""}</div>`;
  }).join("");
  const maxShare = gi.length ? Math.max(...gi.map((d) => Math.max(d.share, d.natShare))) : 1;
  const gdpRow = (d) => `<div class="cv-ind" title="${esc(d.label)}：${money(d.value)}（占全市地区生产总值的 ${pct(d.share)}；${REF} ${pct(d.natShare)}）">
      <span class="cv-ind-ic" style="--bg:${esc(d.color)}">${icon(d.icon, "•", { size: 13 })}</span>
      <span class="cv-ind-n">${esc(d.short)}${lqBadge(d.lq)}</span>
      <span class="cv-ind-v">${money(d.value)} <small>${pct(d.share, 0)}</small></span>
      ${bar(d.share / maxShare, d.lq != null && d.lq >= 1.25 ? "#9fd76a" : "#c9a45c", d.natShare / maxShare)}
    </div>`;
  const gdpCells = [];
  if (c.gdp != null) {
    gdpCells.push(`<div><span class="lbl">地区生产总值${c.gdp_year ? `（${c.gdp_year} 年）` : ""}</span><b>${money(c.gdp)}</b>${r.gdp != null ? `<small>第 ${r.gdp} 位（共 ${countOf(cities, "gdp")} 个）</small>` : prov && c.province_ranks?.gold != null ? `<small>在 ${c.province_rank_of} 个省（区、市）中第 ${c.province_ranks.gold} 位</small>` : ""}</div>`);
    if (perCap != null) {
      gdpCells.push(`<div><span class="lbl">人均地区生产总值（推算）</span><b>${money(perCap)}</b>${
        usPerCap ? `<small class="${perCap >= usPerCap ? "good" : "bad"}">${perCap >= usPerCap ? "▲ 高于" : "▼ 低于"}${REF} ${money(usPerCap)}</small>` : ""}</div>`);
    }
    if (n.gdp) {
      gdpCells.push(`<div><span class="lbl">占${REF}的比重（推算）</span><b>${pct(c.gdp / n.gdp, 2)}</b><small>${c.population != null && n.population ? `人口占 ${pct(c.population / n.population, 2)}` : ""}</small></div>`);
    }
  }
  return `
  <section class="cv-sec" id="cv-economy" data-sec="economy" aria-labelledby="cv-h-economy">
    <h3 id="cv-h-economy">${icon("y-gold", "💰", { size: 15 })}经济</h3>
    ${gdpCells.length ? `<div class="cv-gdp">${gdpCells.join("")}</div>` : ""}
    ${prov ? `<p class="cv-note">${esc(c.name)}是直辖市，全市的数字就是省级数字，排名在 ${c.province_rank_of} 个省（区、市）之间比较。</p>` : ""}
    ${fieldStats(c, nat)}
    ${cultureListsDockHtml(c.culture_lists)}
    ${cityUrbanDockHtml(c.urban)}
    ${municipalDockHtml(c.municipal_figures)}
    ${economyDockHtml(c.city_economy)}
    ${censusPeopleDockHtml(c.census_people)}
    ${houseDockHtml(c.house_price_index)}
    ${airDockHtml(c.air_quality_rank)}
    ${anyYield ? `<h4 class="cv-h4">游戏产出 <span class="muted">${prov ? `在 ${c.province_rank_of} 个省（区、市）中的排名` : "在各城市中的排名"}</span></h4>
    <div class="cv-yields">${yields}</div>` : ""}
    ${gi.length ? `<h4 class="cv-h4">地区生产总值构成 <span class="muted">刻度 = ${REF}的占比</span></h4>
    <div class="cv-inds">${gi.slice(0, 8).map(gdpRow).join("")}</div>
      ${gi.length > 8 ? `<details class="cv-more"><summary>全部 ${gi.length} 个产业</summary><div class="cv-inds">${gi.slice(8).map(gdpRow).join("")}</div></details>` : ""}` : ""}
    ${c.gdp != null || anyYield || gi.length ? `<p class="cv-note">${esc(nat.gdp_vintage || "")}，按当年价格计算，按生产地统计；占比是占全市地区生产总值的比例。×N = 该产业的产值占比相当于${REF}占比的 N 倍。</p>` : ""}
  </section>`;
}

// --- workforce -----------------------------------------------------------------------------------------------------
function workforce(m) {
  if (!m.inds.length) return "";
  const cards = m.inds.map((d) => {
    const spec = d.lq != null && d.lq >= 1.25;
    return `<div class="cv-bld${spec ? " spec" : ""}" title="${esc(d.label)}：${int(d.jobs)} 名居民在这里工作（${pct(d.share)}；${REF} ${pct(d.natShare)}）">
      ${medallion(d.icon, "•", d.color, 17)}
      <div class="cv-bld-t"><span class="cv-bld-n">${esc(d.short)}</span>
        <span class="cv-bld-v">${compact(d.jobs)} <small>${pct(d.share, 1)}</small></span></div>
      ${lqBadge(d.lq)}
    </div>`;
  }).join("");
  return `
  <section class="cv-sec" id="cv-workforce" data-sec="workforce" aria-labelledby="cv-h-workforce">
    <h3 id="cv-h-workforce">${icon("y-production", "⚙️", { size: 15 })}就业</h3>
    <p class="cv-lead">全市 ${int(m.city.employed)} 名就业居民按产业的分布。<span class="cv-lq hi">×N</span> 表示该产业的就业占比相当于${REF}占比的 N 倍。</p>
    <div class="cv-blds">${cards}</div>
    <p class="cv-note">来源：${esc(m.nation.vintage || "")}。</p>
  </section>`;
}

// --- resources -----------------------------------------------------------------------------------------------------
function resources(m) {
  if (!m.sites.length) return "";
  const list = m.sites.map((s, k) => {
    const t = s.type;
    const val = resourceValue(s.item, t, compact);
    return `<button type="button" class="cv-site" data-site="${k}" title="飞到${esc(s.item.name)}">
      <span class="cv-med" style="--bg:${esc(t?.color || "#3a4a5e")}">${glyph(t, 16)}</span>
      <span class="cv-site-t"><b>${esc(s.item.name)}</b><small>${esc(t?.name || s.item.type)}${s.item.state ? ` · ${esc(s.item.state)}` : ""}</small>
        ${s.item.detail ? `<small class="cv-site-d">${esc(s.item.detail)}</small>` : ""}</span>
      <span class="cv-site-v">${esc(val)}<i aria-hidden="true">›</i></span>
    </button>`;
  }).join("");
  const mw = m.sites.filter((s) => s.type?.unit === "MW").reduce((a, s) => a + (s.item.value || 0), 0);
  return `
  <section class="cv-sec" id="cv-resources" data-sec="resources" aria-labelledby="cv-h-resources">
    <h3 id="cv-h-resources">${icon("resources", "⛏️", { size: 15 })}资源</h3>
    <p class="cv-lead">地图上标出了 ${m.sites.length} 处资源点${
      mw ? ` · 已标注的发电装机共 ${mw >= 1000 ? `${(mw / 1000).toFixed(1)} 吉瓦` : `${Math.round(mw)} 兆瓦`}` : ""}。点击可飞到该处。</p>
    <div class="cv-sites">${list}</div>
    <p class="cv-note">只列出六边形格中心落在这座城市范围内的资源点；只含已在地图上标注的，不是全市的全部产能。</p>
  </section>`;
}

// --- ports and airports (from infrastructure.json; shown only for a city that has some) ---------------------------
function hubs() {
  return `
  <section class="cv-sec" id="cv-hubs" data-sec="hubs" aria-labelledby="cv-h-hubs" hidden>
    <h3 id="cv-h-hubs">${icon("resources", "⚓", { size: 15 })}港口与机场</h3>
    <div data-hubs></div>
  </section>`;
}

// --- compare -------------------------------------------------------------------------------------------------------
const COMPARE = {
  size: [
    ["人口", (c) => c.population, (v) => popShort(v)],
    ["人均产值", (c) => (c.gdp != null && c.population ? c.gdp / c.population : null), money],
    ["家庭收入", (c) => c.median_income, money],
    ["人口增长", (c) => (Number.isFinite(c.growth) ? c.growth : null), (v) => signed(v)],
  ],
  housing: [
    ["住房价值", (c) => c.home_value, money],
    ["月租金", (c) => c.median_rent, money],
    ["租金负担", (c) => c.rent_burden, (v) => pct(v, 0)],
    ["失业率", (c) => c.unemployment, (v) => pct(v)],
  ],
};
const SET_LABEL = { size: "规模与收入", housing: "住房与就业" };

// The metric sets that have any data among the city and its peers, each with only its columns that have data.
function compareSets(m) {
  const rows = [m.city, ...m.peers];
  const out = [];
  for (const [id, cols] of Object.entries(COMPARE)) {
    const used = cols.filter(([, f]) => rows.some((c) => f(c) != null));
    if (used.length) out.push([id, used]);
  }
  return out;
}

export function compareTable(m, set = "size") {
  const rows = [m.city, ...m.peers];
  const sets = compareSets(m);
  const cols = (sets.find(([id]) => id === set) || sets[0] || [null, []])[1];
  const max = cols.map(([, f]) => Math.max(...rows.map((c) => Math.abs(f(c) ?? 0))) || 1);
  const where = (c) => (c.states || []).map((a) => m.stateNameOf(a)).filter(Boolean).join("、");
  return `<div class="cv-cmp" role="table" aria-label="${esc(m.city.name)}和人口相近的城市">
    <div class="cv-cmp-r cv-cmp-h" role="row"><span role="columnheader">城市</span>${cols.map(([l]) => `<span role="columnheader">${esc(l)}</span>`).join("")}</div>
    ${rows.map((c, k) => `<div class="cv-cmp-r${k === 0 ? " me" : ""}" role="row">
      <span role="cell">${k === 0 ? `<b class="cv-cmp-n">${esc(c.name)}</b>` : `<button type="button" class="cv-cmp-n" data-peer="${esc(c.id)}" title="打开${esc(c.name)}的城市详情">${esc(c.name)}</button>`}<small>${esc(where(c))}</small></span>
      ${cols.map(([, f, fmt], j) => {
        const v = f(c);
        const col = v != null && v < 0 ? "#f08a6a" : k === 0 ? "#ecd08e" : "#8fa6bd";
        return `<span role="cell"><em>${v == null ? "无数据" : esc(fmt(v))}</em>${v == null ? "" : bar(Math.abs(v) / max[j], col)}</span>`;
      }).join("")}
    </div>`).join("")}
  </div>`;
}

function compare(m) {
  const sets = compareSets(m);
  if (!m.peers.length || !sets.length) return "";
  const hasPop = sets.some(([, cols]) => cols.some(([l]) => l === "人口"));
  return `
  <section class="cv-sec" id="cv-compare" data-sec="compare" aria-labelledby="cv-h-compare">
    <h3 id="cv-h-compare">${icon("layers", "⚖️", { size: 15 })}对比</h3>
    <p class="cv-lead">人口最接近${esc(m.city.name)}的 ${m.peers.length} 座城市。点击可打开其城市详情。</p>
    ${sets.length > 1 ? `<div class="cv-seg" role="group" aria-label="指标">
      ${sets.map(([id], k) => `<button type="button" data-set="${id}" aria-pressed="${k === 0}">${SET_LABEL[id]}</button>`).join("")}
    </div>` : ""}
    <div data-compare>${compareTable(m, sets[0][0])}</div>
    ${hasPop ? `<p class="cv-note">城市人口是 2020 年人口普查数，来源见各城市的详情页；对比只在有普查数的城市之间进行。</p>` : ""}
  </section>`;
}

function footer(m) {
  const nat = m.nation;
  const withEcon = m.cityList.filter((c) => c.gdp != null || c.employed != null).length;
  const own = m.cityList.filter((c) => c.city_economy).length;
  const years = {};
  for (const c of m.cityList) if (c.city_economy?.year) years[c.city_economy.year] = (years[c.city_economy.year] || 0) + 1;
  const byYear = Object.keys(years).sort((a, b) => b - a).map((y) => `${years[y]} 个为 ${y} 年`).join("、"); // each city shows its own newest year
  const econ = own ? `${own} 个城市有城市一级的经济数字（${byYear}；来源见各城市的经济部分），其余城市暂无；${withEcon} 个直辖市的数字是省级数字。`
    : withEcon === 0 ? "各城市暂无经济、就业和住房数据。"
    : withEcon < m.cityList.length ? `只有 ${withEcon} 个直辖市有经济和就业数据（省级数字就是全市数字），其余城市暂无经济、就业和住房数据。` : "";
  return `<div class="cv-foot">来源：${esc(nat.city_vintage || nat.vintage || "")}。${econ}排名在地图上全部 ${m.cityList.length} 个城市之间比较。
    <a href="#" data-pedia>资料手册 ›</a></div>`;
}

/**
 * Fill the dock. handlers: {onClose, onState(idx), onPeer(id), onSite(site), onSiteHover(site|null), onPedia,
 * loadCounties() → Promise<counties.json|null>, loadData(name) → Promise<data|null>, onDistricts(list)} (the
 * metro's districts once districts.json is in, for the map plaques).
 */
/**
 * Scrolls the dock to a section (its tab id, e.g. "districts"). Citizens and districts arrive later and change the
 * heights above, so the section is re-aligned as they do, for up to 4 s or until the user scrolls themselves.
 */
export function goToSection(el, id) {
  const sec = el?.querySelector(`[data-sec="${id}"]`);
  if (!sec || sec.hidden) return false;
  const align = () => {
    const nav = el.querySelector(".cv-tabs");
    el.scrollTop = Math.max(0, sec.offsetTop - (nav?.offsetHeight || 0) - 4);
    el.onscroll?.(); // the tab spy (a scroll event is not always sent for a programmatic jump)
  };
  align();
  let ro = null;
  const stop = () => {
    ro?.disconnect();
    ro = null;
    for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.removeEventListener(t, stop);
  };
  for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.addEventListener(t, stop, { passive: true });
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => { if (sec.isConnected) align(); else stop(); });
    for (const c of el.children) ro.observe(c);
  }
  setTimeout(stop, 4000);
  return true;
}

export function render(el, m, h) {
  el.classList.add("cv-dock");
  el.style.setProperty("--sc", css(m.stateRGB));
  el.innerHTML = header(m) + citizens(m) + districts() + quxian() + economy(m) + workforce(m) + resources(m) + hubs() + compare(m) + footer(m);
  el.scrollTop = 0;

  el.querySelector("[data-close]").onclick = () => h.onClose();
  el.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => h.onState(+b.dataset.state)));
  el.querySelector("[data-pedia]").onclick = (e) => { e.preventDefault(); h.onPedia(); };

  // Sites: hover lights the hex on the map, click flies there.
  el.querySelectorAll("[data-site]").forEach((b) => {
    const s = m.sites[+b.dataset.site];
    b.onclick = () => h.onSite(s);
    b.onmouseenter = b.onfocus = () => h.onSiteHover(s);
    b.onmouseleave = b.onblur = () => h.onSiteHover(null);
  });

  // Compare: metric sets and peer links (delegated, the table is re-rendered).
  const cmp = el.querySelector("[data-compare]");
  if (cmp) {
    el.querySelectorAll("[data-set]").forEach((b) => (b.onclick = () => {
      el.querySelectorAll("[data-set]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      cmp.innerHTML = compareTable(m, b.dataset.set);
    }));
    cmp.addEventListener("click", (e) => {
      const b = e.target.closest("[data-peer]");
      if (b) h.onPeer(b.dataset.peer);
    });
  }

  // Tabs scroll to their section; the active tab follows the scroll position. A tab shows only while its section
  // does (sections without data are hidden), and the bar itself only when there are two or more.
  const nav = el.querySelector(".cv-tabs");
  const tabs = [...el.querySelectorAll("[data-tab]")];
  const secOf = (t) => el.querySelector(`[data-sec="${t.dataset.tab}"]`);
  const visible = () => tabs.filter((t) => { const s = secOf(t); return s && !s.hidden; });
  tabs.forEach((t) => (t.onclick = () => {
    const s = secOf(t);
    if (!s) return;
    const top = s.offsetTop - nav.offsetHeight - 4;
    el.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }));
  const spy = () => {
    const vis = visible();
    const y = el.scrollTop + nav.offsetHeight + 24;
    let k = 0;
    vis.forEach((t, j) => { if (secOf(t).offsetTop <= y) k = j; });
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 4) k = vis.length - 1;
    tabs.forEach((t) => t.classList.toggle("on", t === vis[k]));
  };
  const syncTabs = () => {
    const vis = visible();
    tabs.forEach((t) => (t.hidden = !vis.includes(t)));
    nav.hidden = vis.length < 2;
    spy();
  };
  el.onscroll = spy;
  syncTabs();

  // Citizens and districts arrive with their files (each loaded once, on demand); a section shows only if its
  // file holds something for this city. A missing file loads as null and the section stays hidden.
  const overview = el.querySelector('[data-sec="citizens"]');
  const czHost = el.querySelector("[data-citizens]");
  Promise.resolve(h.loadData?.("citizens")).then((data) => {
    if (!czHost.isConnected || !hasCitizens(m, data)) return;
    czHost.innerHTML = citizensHtml(m, data);
    mountCitizens(czHost, m, data);
    overview.hidden = false;
    syncTabs();
  }, () => {});
  const dSec = el.querySelector('[data-sec="districts"]');
  const dHost = el.querySelector("[data-districts]");
  const typeSlot = el.querySelector("[data-ctype]");
  Promise.all([Promise.resolve(h.loadData?.("districts")).catch(() => null), Promise.resolve(h.loadData?.("military")).catch(() => null)]).then(([dd, mil]) => {
    if (!dHost.isConnected) return;
    typeSlot.innerHTML = badgeHtml(m, dd ?? null);
    if (!hasDistricts(m, dd ?? null, mil ?? null)) return;
    dHost.innerHTML = districtsHtml(m, dd ?? null, mil ?? null);
    dSec.hidden = false;
    syncTabs();
    h.onDistricts?.(cityDistricts(dd ?? null, mil ?? null, m.city.id));
  }, () => {});

  // 分区: city_detail.json (a small index, loaded once) says which cities have a detail file; only then is that file fetched.
  const qSec = el.querySelector('[data-sec="quxian"]');
  const qHost = el.querySelector("[data-quxian]");
  Promise.resolve(h.loadData?.("city_detail")).then((index) => {
    if (!hasQuxian(index, m.city.code)) return null;
    return h.loadData?.(detailName(m.city.code));
  }).then((doc) => {
    if (!doc || !qHost.isConnected) return;
    mountQuxian(qHost, doc);
    qSec.hidden = false;
    syncTabs();
  }, () => {});

  // Airports and ports arrive with infrastructure.json; the section shows only if some are anchored to this city.
  const hSec = el.querySelector('[data-sec="hubs"]');
  const hHost = el.querySelector("[data-hubs]");
  Promise.resolve(h.loadData?.("infrastructure")).then((infra) => {
    if (!hHost.isConnected) return;
    const rows = hubRows(m.city, infra);
    if (!rows.length) return;
    hHost.innerHTML = rows.map((x) => `<div class="cv-stat"><div class="cv-stat-top"><span class="sl">${x.t}</span><span class="sv"><b>${esc(x.v)}</b></span></div></div>`).join("")
      + `<p class="cv-note">${HUB_SOURCE}</p>`;
    hSec.hidden = false;
    syncTabs();
  }, () => {});

  // Member counties arrive with counties.json (loaded once, on demand), only for a city that lists any.
  const host = el.querySelector("[data-counties]");
  if (host) {
    Promise.resolve(h.loadCounties()).then((data) => {
      if (host.isConnected) host.innerHTML = countiesTable(m, data);
    }, () => { if (host.isConnected) host.innerHTML = `<p class="muted cv-note">无法载入县区表。</p>`; });
  }
}
