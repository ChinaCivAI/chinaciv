// City View data model: everything the city screen and its map layer show, derived from cities.json,
// nation.json, lenses.json, world.json and resources.json. Pure functions over app.data / app.w (no DOM).

import { isCensusCity } from "../../populationRank.js";

// Industry → short label, district colour (the medallion behind its icon) and icon id (icons.js i-<key>).
export const INDUSTRY = {
  primary: { short: "第一产业", color: "#4f7a2a" },
  secondary: { short: "第二产业", color: "#9a5a22" },
  tertiary: { short: "第三产业", color: "#2a5f86" },
  agriculture: { short: "农业", color: "#4f7a2a" },
  mining: { short: "采矿业", color: "#6a5038" },
  construction: { short: "建筑业", color: "#8a5426" },
  manufacturing: { short: "制造业", color: "#9a5a22" },
  wholesale: { short: "批发业", color: "#7a6420" },
  retail: { short: "零售业", color: "#8a6a1e" },
  transportation: { short: "交通运输", color: "#3d5f73" },
  utilities: { short: "公用事业", color: "#2a5f86" },
  information: { short: "信息业", color: "#25557e" },
  finance: { short: "金融业", color: "#7a6420" },
  real_estate: { short: "房地产业", color: "#6b4a2f" },
  professional: { short: "专业服务", color: "#2b4f8a" },
  management: { short: "企业管理", color: "#4a4a7a" },
  admin: { short: "行政服务", color: "#4b5a68" },
  education: { short: "教育", color: "#2a3f7a" },
  health: { short: "医疗卫生", color: "#7a2f2f" },
  arts: { short: "文化娱乐", color: "#5b3a7e" },
  accommodation: { short: "住宿餐饮", color: "#6e3a5e" },
  other: { short: "其他服务", color: "#4b4b4b" },
  public_admin: { short: "公共管理", color: "#3a5a4a" },
  government: { short: "公共管理", color: "#3a5a4a" },
};
export const industryIcon = (k) => `i-${k === "government" ? "public_admin" : k}`;

// Land-use groups shown as a hex's "tile yield" (world.json pct keys → group). Cover ids give the map colour.
export const LAND = [
  { key: "built", label: "建成区", icon: "l-developed", cover: 9, keys: ["developed"] },
  { key: "farm", label: "农田", icon: "l-farmland", cover: 7, keys: ["crop", "pasture"] },
  { key: "forest", label: "森林", icon: "l-forest", cover: 3, keys: ["forest"] },
  { key: "open", label: "其他自然用地", icon: null, cover: 4, keys: ["grass", "shrub", "wetland"] },
];

const sum = (o) => Object.values(o || {}).reduce((a, v) => a + (Number.isFinite(v) ? v : 0), 0);
const HEX_AREA = (R) => (3 * Math.sqrt(3) / 2) * R * R; // km² of one hex

/** Industries by jobs (employed residents by industry) with location quotients vs the 31-province total. */
export function jobIndustries(city, nation) {
  const n = nation.nation;
  const total = city.employed || sum(city.jobs) || 1;
  const nTotal = n.employed || sum(n.jobs) || 1;
  return Object.entries(city.jobs || {})
    .filter(([, v]) => Number.isFinite(v) && v > 0)
    .map(([key, jobs]) => {
      const share = jobs / total;
      const natShare = (n.jobs?.[key] || 0) / nTotal;
      return {
        key, jobs, share, natShare, lq: natShare > 0 ? share / natShare : null,
        label: nation.industries?.[key] || key, short: INDUSTRY[key]?.short || key,
        color: INDUSTRY[key]?.color || "#3a4a5e", icon: industryIcon(key),
      };
    })
    .sort((a, b) => b.jobs - a.jobs);
}

/** GDP by industry with shares and location quotients vs the 31-province total. */
export function gdpIndustries(city, nation) {
  const g = city.gdp_by_industry;
  const ng = nation.nation.gdp_by_industry || {};
  if (!g) return [];
  // Shares of the city's whole GDP (not of the listed industries only).
  const total = Number.isFinite(city.gdp) && city.gdp > 0 ? city.gdp : sum(g) || 1;
  const nTotal = Number.isFinite(nation.nation.gdp) && nation.nation.gdp > 0 ? nation.nation.gdp : sum(ng) || 1;
  return Object.entries(g)
    .filter(([, v]) => Number.isFinite(v) && v > 0)
    .map(([key, value]) => {
      const share = value / total, natShare = (ng[key] || 0) / nTotal;
      return {
        key, value, share, natShare, lq: natShare > 0 ? share / natShare : null,
        label: nation.gdp_industries?.[key] || nation.industries?.[key] || INDUSTRY[key]?.short || key,
        short: INDUSTRY[key]?.short || key, color: INDUSTRY[key]?.color || "#3a4a5e", icon: industryIcon(key),
      };
    })
    .sort((a, b) => b.value - a.value);
}

function landOf(w, cell) {
  if (!w.pct) return null;
  let best = null, tot = 0;
  for (const g of LAND) {
    const v = g.keys.reduce((a, k) => a + (w.pct[k]?.[cell] || 0), 0);
    tot += v;
    if (!best || v > best.share) best = { ...g, share: v };
  }
  if (!best || tot <= 0) return null;
  return { ...best, share: best.share / 100 };
}

/**
 * Everything the City View shows for one city.
 * Per footprint hex: estimated residents (lens "density" value × hex area: an estimate, not a count) and the
 * dominant land-use group with its share of the hex's land.
 */
export function buildModel(app, city) {
  const { w } = app;
  const { nation, cities, resources, lenses } = app.data;
  const grid = w.grid;
  const N = cities.length;
  const owner = w.raw.owner;
  const stateIdx = city.cell != null ? owner[city.cell] : -1;
  const stateRGB = w.stateColor[stateIdx] || [201, 164, 92];

  const footprint = (Array.isArray(city.footprint) && city.footprint.length ? city.footprint : [city.cell])
    .filter((c) => c != null && c >= 0);
  const mask = new Set(footprint);

  // Resource sites of the metro (resources.json items tagged with this cbsa), biggest first per type.
  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((t) => [t.id, t]));
  const sites = [];
  items.forEach((it, index) => {
    if (it.cbsa === city.id) sites.push({ item: it, index, type: typeById.get(it.type) || null });
  });
  const catRank = { energy: 0, mineral: 1, agri: 2 };
  sites.sort((a, b) => (catRank[a.type?.category] ?? 3) - (catRank[b.type?.category] ?? 3)
    || (b.item.value ?? 0) - (a.item.value ?? 0));
  const siteCells = new Map(); // cell -> [site]
  for (const s of sites) {
    if (s.item.cell == null) continue;
    if (!siteCells.has(s.item.cell)) siteCells.set(s.item.cell, []);
    siteCells.get(s.item.cell).push(s);
  }

  // Per-hex tile yields.
  const density = lenses?.lenses?.find((l) => l.id === "density");
  const area = HEX_AREA(grid.R);
  const tiles = footprint.map((cell) => {
    const d = density?.values?.[cell];
    return {
      cell, x: grid.cx(cell), y: grid.cy(cell),
      residents: Number.isFinite(d) ? d * area : null,
      land: landOf(w, cell),
      isCity: cell === city.cell,
    };
  });

  // Industries and GDP by industry. The map's districts come from districts.json, placed by placeDistricts() once
  // that file arrives; until then there are none.
  // A 直辖市 has the province's three-sector jobs (jobs_by_sector); every other city's `jobs` is the 20-industry object.
  const inds = jobIndustries(city.figures_from === "province" ? { ...city, jobs: city.jobs_by_sector } : city, nation);
  const gdpInds = gdpIndustries(city, nation);
  // District plaques go on footprint hexes near the centre that have no resource site and no other city; the rest
  // (small metros) sit in a row inside the city's own hex.
  const cx = grid.cx(city.cell), cy = grid.cy(city.cell);
  // The city's banner stands over the hexes just north of it, so those come after the other near hexes.
  const R = grid.R;
  const cost = (c) => {
    const dx = grid.cx(c) - cx, dy = grid.cy(c) - cy;
    return Math.hypot(dx, dy) + (dy < -0.5 * R && dy > -3.2 * R && Math.abs(dx) < 3 * R ? 3 * R : 0);
  };
  const free = footprint
    .filter((c) => c !== city.cell && !siteCells.has(c) && !w.cityByCell.has(c))
    .sort((a, b) => cost(a) - cost(b) || a - b);

  // Bounding box of the footprint (km).
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const c of footprint) {
    const x = grid.cx(c), y = grid.cy(c);
    x0 = Math.min(x0, x - grid.R); x1 = Math.max(x1, x + grid.R);
    y0 = Math.min(y0, y - grid.R); y1 = Math.max(y1, y + grid.R);
  }

  // Peers are census cities for a census city only (the pipeline writes them so; this keeps an estimate out regardless).
  const peers = isCensusCity(city) ? (city.peers || []).map((id) => app.cityById.get(id)).filter((c) => c && isCensusCity(c)) : [];
  // Province (省级行政区) names in Chinese; an unknown code gets no name.
  const stateNameOf = (abbr) => {
    const i = w.raw.states.findIndex((s) => s.abbr === abbr);
    return i >= 0 ? (app.data.states?.[i]?.name || w.raw.states[i].name) : "";
  };
  const states = (city.states || []).map((abbr) => {
    const i = w.raw.states.findIndex((s) => s.abbr === abbr);
    return { abbr, index: i, name: stateNameOf(abbr) };
  });
  const residentsSum = tiles.reduce((a, t) => a + (t.residents || 0), 0);

  return {
    city, N, nation, stateIdx, stateNameOf, hexArea: area, stateRGB, states, footprint, mask, tiles, residentsSum,
    sites, siteCells, inds, gdpInds, free, districts: [], placed: [], inCity: [],
    bbox: Number.isFinite(x0) ? { x0, y0, x1, y1 } : null,
    peers,
  };
}

/**
 * Put the metro's districts on the map (schematic positions): the first ones on the free footprint hexes nearest
 * the city, the rest in a row inside the city's own hex. list = [{id, short, mapLq, color, icon, …}] (districts.js
 * cityDistricts). Sets m.districts, m.placed and m.inCity; the map layer reads them on its next frame.
 */
export function placeDistricts(m, list) {
  const ds = (list || []).map((d) => ({ ...d, lq: d.mapLq ?? null }));
  m.districts = ds;
  m.placed = [];
  m.inCity = [];
  ds.forEach((d, k) => {
    if (k < m.free.length) m.placed.push({ ...d, cell: m.free[k] });
    else m.inCity.push(d);
  });
}

/** Population series [{year, value}] from pop_series (null years dropped). */
export function popSeries(city) {
  const s = city.pop_series;
  if (!s || typeof s !== "object") return [];
  return Object.entries(s)
    .filter(([, v]) => Number.isFinite(v))
    .map(([y, v]) => ({ year: +y, value: v }))
    .sort((a, b) => a.year - b.year);
}

/** How many cities have a non-null rank for this key (the "of N"). */
export function rankCount(cities, key) {
  let n = 0;
  for (const c of cities) if (c.ranks?.[key] != null) n++;
  return n;
}

/** A resource value with its unit, short ("3.9 吉瓦", "878 人"). */
export function resourceValue(item, type, compact) {
  const v = item.value;
  if (!Number.isFinite(v)) return "";
  const u = type?.unit || "";
  if (u === "MW") return v >= 1000 ? `${(v / 1000).toFixed(v >= 10000 ? 0 : 1)} 吉瓦` : `${Math.round(v)} 兆瓦`;
  if (u === "employees") return `${compact(v)}人`; // "12.3 万人"
  if (/tons/.test(u)) return `${compact(v)} 吨/年`;
  if (/km²/.test(u)) return `${compact(v)} 平方公里`;
  return `${compact(v)} ${u}`.trim();
}
