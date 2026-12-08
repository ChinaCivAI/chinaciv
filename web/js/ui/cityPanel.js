import { css } from "../color.js";
import { esc, cityPopNote, exact } from "../format.js";
import { isCapital } from "../world.js";
import { yieldGrid, amenities, industries, gdpRow, popLine, showPanel, hidePanel } from "./infoPanel.js";
import { economyPanelHtml, economyTitle, economySummaryHtml } from "./cityEconomy.js";
import { housePanelHtml, houseTitle, airPanelHtml, airTitle } from "./cityLiving.js";
import { censusPeoplePanelHtml, censusPeopleTitle } from "./cityCensusPeople.js";
import { populationRank, POP_ESTIMATE_NOTE } from "../populationRank.js";
import { cultureListsPanelHtml } from "./cultureLists.js";
import { cityUrbanPanelHtml, urbanTitle, municipalPanelHtml, municipalTitle, hasMunicipal } from "./cityUrban.js";
import { TITLE as HISTORY_TITLE, PLACEHOLDER as HISTORY_SLOT, fillProvinceHistory } from "./provinceHistory.js";

/**
 * ctx: {w, nation, onClose, onPedia, onState(stateIndex)}
 */
export function openCityPanel(city, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation;
  const owner = city.cell != null ? w.raw.owner[city.cell] : -1;
  const col = css(w.stateColor[owner] || [190, 190, 190]);

  // The city's provinces as links to their panels, by Chinese short name.
  const states = (city.states || [])
    .map((abbr) => ({ abbr, i: w.raw.states.findIndex((s) => s.abbr === abbr) }))
    .map(({ abbr, i }) => {
      const label = (i >= 0 && w.raw.states[i].name) || abbr;
      return i >= 0 && ctx.onState
        ? `<button class="chip" data-state="${i}" title="打开${esc(label)}">${esc(label)}</button>`
        : `<span class="chip">${esc(label)}</span>`;
    })
    .join("");

  // China build: a city carries a Natural Earth population estimate or a census figure, or none (无数据); sections with no figures are left out.
  const hasYields = Object.values(city.yields || {}).some((v) => v != null);
  const hasJobs = Object.values(city.jobs || {}).some((v) => v > 0);
  // A 直辖市 is its own province-level unit: the province record is the city's own figure set (cities.json
  // figures_from "province"), with the province-level rank and the three-sector jobs kept in their own fields.
  const prov = city.figures_from === "province";
  const provN = city.province_rank_of;
  const amen = (amenities(city, n, prov ? nation.fields : null) + gdpRow(city)).trim();

  showPanel({
    kind: "city",
    stripe: col,
    title: city.name,
    titleHtml: `${isCapital(city) ? `<span class="cap" title="首都">★</span> ` : ""}${esc(city.name)}`,
    sub: `${city.pinyin && !city.pinyin_unsure ? `<div class="cp-pinyin muted" lang="zh-Latn-pinyin">${esc(city.pinyin)}</div>` : ""}${
      states ? `<div class="chips">${states}</div>` : ""}`,
    headExtra: popLine({ ...city, population_year: null }, city.population != null ? `<span class="muted">（${esc(cityPopNote(city))}）</span>` : "") + economySummaryHtml(city.city_economy),
    sections: [...(prov ? provinceLevelSections(city, ctx) : [
      hasYields && { title: "产出（游戏产出）", html: `<div class="yield-grid">${yieldGrid(nation, city.yields)}</div>` },
      amen && { title: "经济与生活", html: amen },
      hasJobs && { title: "分产业就业", html: industries(city, nation) },
      ...(!hasYields && !amen && !hasJobs ? emptyCitySections(city, ctx) : []),
    ]), ...censusPeopleSections(city), ...livingSections(city)],
    foot: prov
      ? `来源：人口为${esc(nation.population_vintage || nation.vintage)}${nation.gdp_vintage ? `；地区生产总值为${esc(nation.gdp_vintage)}` : ""}；其余为国家统计局省级数据，年份各不相同，写在每个数字旁（直辖市的省级数字就是全市数字）。排名在有数据的 ${provN} 个省（区、市）之间比较（不含香港、澳门特别行政区和台湾省），第 1 位最大；地级行政区坐标为 GeoNames（CC BY 4.0）。`
      : city.population_source === "census2020"
      ? `来源：人口为 2020 年第七次全国人口普查数${city.population_note ? `（${esc(city.population_note)}）` : ""}；地级行政区坐标为 GeoNames（CC BY 4.0）。`
      : `来源：${esc(nation.city_vintage || "Natural Earth 城市人口（POP_MAX）")}。`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.dataset.cityId = city.id;
      panel.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => ctx.onState(+b.dataset.state)));
      fillHubs(panel, city, ctx);
      if (prov) fillProvinceHistory(panel, city.code, ctx, () => panel.dataset.cityId === city.id);
    },
  });
}

// 2020 census 人口结构 (146 cities of ten provinces): a section only for a city that is in the table; shown before the living sections.
function censusPeopleSections(city) {
  const html = censusPeoplePanelHtml(city.census_people);
  return html ? [{ title: esc(censusPeopleTitle), html }] : [];
}

// 国家统计局 house price indices (70 cities) and 生态环境部 air-quality ranking (43 cities): a section only for a city that is in the table.
function livingSections(city) {
  return [
    city.house_price_index && { title: esc(houseTitle(city.house_price_index)), html: housePanelHtml(city.house_price_index) },
    city.air_quality_rank && { title: esc(airTitle(city.air_quality_rank)), html: airPanelHtml(city.air_quality_rank) },
  ].filter(Boolean);
}

// A 直辖市 shows its province-level figures as its own (one plain line says so), the province-level ranks labelled as
// such (a rank among cities would compare four cities only), its census rank, and its ports and airports.
function provinceLevelSections(city, ctx) {
  const { nation } = ctx;
  const n = nation.nation;
  const of = city.province_rank_of;
  const amen = (amenities(city, n, nation.fields) + gdpRow(city)).trim();
  const hasJobs = Object.values(city.jobs_by_sector || {}).some((v) => v > 0);
  return [
    {
      title: `产出（游戏产出） · 在 ${of} 个省（区、市）中的排名`,
      html: `<p class="muted">${esc(city.name)}是直辖市，全市的数字就是省级数字。</p><div class="yield-grid">${yieldGrid(nation, city.yields, city.province_ranks, of)}</div>`,
    },
    amen && { title: "经济与生活", html: amen },  // each row carries its own data year
    hasJobs && { title: `分产业就业${city.stats_year ? ` · ${city.stats_year} 年末` : ""}`, html: industries({ ...city, jobs: city.jobs_by_sector }, nation) },
    populationRankSection(city, ctx),
    { title: "港口与机场", html: `<div data-hubs><p class="muted">正在读取……</p></div>` },
    { title: HISTORY_TITLE, html: HISTORY_SLOT },
  ];
}

function populationRankSection(city, ctx) {
  // Rank among the cities that have a 2020 census figure (populationRank.js); the others are not ranked, not guessed.
  const all = populationRank(city, ctx.cities);
  if (all.reason === "estimate") return { title: "人口排名", html: `<p class="muted">${POP_ESTIMATE_NOTE}</p>` };
  if (all.reason) return null;
  const inProv = (c) => (c.states || []).some((a) => (city.states || []).includes(a));
  const prov = populationRank(city, ctx.cities, inProv);
  return {
    title: "人口排名",
    html: `<p>在有 2020 年普查人口的 ${all.of} 个城市中排第 <b>${all.rank}</b> 位${
      prov.of > 1 && city.states?.length === 1 ? `；在${esc(provinceName(ctx, city.states[0]))}的 ${prov.of} 个有普查人口的城市中排第 <b>${prov.rank}</b> 位` : ""}。</p>
      <p class="muted">收录的 ${(ctx.cities || []).length} 个城市里，只有这 ${all.of} 个有普查人口，其余没有排名。</p>`,
  };
}

// A city with no city-level economic figures still shows what the map holds about it: its population rank (census
// figures only), the figures of its province (labelled as the province's, never as the city's), and its ports and
// airports (filled in once infrastructure.json is loaded).
function emptyCitySections(city, ctx) {
  const { nation } = ctx;
  const out = [];
  if (city.city_economy) out.push({ title: economyTitle(city.city_economy), html: economyPanelHtml(city.city_economy) });
  const rank = populationRankSection(city, ctx);
  if (rank) out.push(rank);
  for (const abbr of city.states || []) {
    const st = ctx.states?.find((s) => s?.abbr === abbr);
    if (!st || st.population == null) continue;
    const rows = (amenities(st, nation.nation, nation.fields) + gdpRow(st)).trim();
    if (!rows) continue;
    out.push({
      title: `所在省：${esc(st.name)}`,  // each row carries its own data year
      html: `<p class="muted">以下是${esc(st.name)}全省的数字，不是${esc(city.name)}市的。</p>${rows}`,
    });
  }
  const culture = cultureListsPanelHtml(city.culture_lists);
  if (culture) out.push({ title: "文化名录", html: culture });
  const urban = cityUrbanPanelHtml(city.urban, false);
  if (urban) out.push({ title: urbanTitle, html: urban });
  if (hasMunicipal(city.municipal_figures)) out.push({ title: municipalTitle, html: municipalPanelHtml(city.municipal_figures) });
  out.push({ title: "港口与机场", html: `<div data-hubs><p class="muted">正在读取……</p></div>` });
  if (!city.city_economy) out.push({ title: "数据", html: `<p class="muted">无数据：${esc(city.name)}没有城市一级的经济统计，现有的只有人口数（如有）、所在省的数字和港口机场。</p>` });
  return out;
}

const provinceName = (ctx, abbr) => ctx.states?.find((s) => s?.abbr === abbr)?.name || abbr;

// Airports and ports anchored to the city (also used by the city view): rows {t: label html, v: text}.
export function hubRows(city, infra) {
  const mine = (x) => city.code != null && x.anchor_code != null && x.anchor_code === city.code;
  const ap = (infra?.airports || []).filter(mine).sort((a, b) => a.rank - b.rank).map((a) => ({
    t: `${esc(a.name)}<span class="muted">（机场）</span>`,
    v: `${a.year} 年旅客 ${a.passengers == null ? "无数据" : `${(a.passengers / 1e4).toFixed(1)} 万人次`} · 第 ${a.rank} 位（共 ${infra.airports.length} 个）`,
  }));
  const pt = (infra?.ports || []).filter(mine).sort((a, b) => a.rank - b.rank).map((p) => ({
    t: `${esc(p.name)}<span class="muted">（${p.type === "inland" ? "内河港口" : p.type === "coastal" ? "沿海港口" : "港口"}）</span>`,
    v: `${p.year} 年货物 ${typeof p.cargo_wan === "number" ? exact(p.cargo_wan, 1, "万吨") : "无数据"} · 第 ${p.rank} 位（共 ${infra.ports.length} 个）`,
  }));
  return [...ap, ...pt];
}

export const HUB_SOURCE = "来源：民航局、交通运输部 2023 年统计；图标按所在城市标注。";

function fillHubs(panel, city, ctx) {
  const slot = panel.querySelector("[data-hubs]");
  if (!slot || !ctx.loadData) return;
  ctx.loadData("infrastructure").then((infra) => {
    if (panel.dataset.cityId !== city.id) return; // another place was selected meanwhile
    const rows = hubRows(city, infra);
    slot.innerHTML = rows.length
      ? rows.map((r) => `<div class="stat-row"><span class="sl">${r.t}</span><span>${esc(r.v)}</span></div>`).join("") +
        `<p class="muted">${HUB_SOURCE}</p>`
      : `<p class="muted">${esc(city.name)}在机场和港口表里没有对应的记录。</p>`;
  }).catch(() => {
    slot.innerHTML = `<p class="muted">无数据：港口与机场文件没有读到。</p>`;
  });
}

export const closeCityPanel = hidePanel;
