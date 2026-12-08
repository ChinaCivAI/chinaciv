// City helpers: pure functions over the saved state. They never change their arguments.
import { disk, distance, neighbours } from "./hexmath.js";
import { RULES } from "./rules.js";
import { BUILDINGS } from "./catalog.js";
import { tileYield, centreYield } from "./yields.js";

const byIndex = (a, b) => a - b;
const citiesOf = (state) => Object.values(state.cities);

// Food box to grow from size n: 15 + 6(n-1) + floor((n-1)^1.8).
export function growthBox(pop) {
  const g = RULES.growth;
  return g.base + g.perCitizen * (pop - 1) + Math.floor(Math.pow(pop - 1, g.exponent));
}

// Culture for the next border hex, L = hexes already gained by culture: 15 + floor((8L)^1.1).
export function borderCost(cultureTiles) {
  const b = RULES.border;
  return b.base + Math.floor(Math.pow(b.factor * cultureTiles, b.exponent));
}

// Gold to finish the rest of an item: floor((30 r)^0.75), x1.25 for buildings, rounded down to 10.
export function buyCost(remaining, kind) {
  if (!(remaining > 0)) return 0;
  const b = RULES.buy;
  let cost = Math.floor(Math.pow(b.factor * remaining, b.exponent));
  if (kind === "building") cost *= b.buildingMultiplier;
  return Math.floor(cost / b.roundTo) * b.roundTo;
}

// The id of the city that holds the hex, or null.
export function ownerOf(state, cell) {
  for (const c of citiesOf(state)) if (c.tiles.includes(cell)) return c.id;
  return null;
}

export function canFound(state, terrain, grid, cell) {
  if (!terrain.inPlay(cell)) return { ok: false, error: `cell ${cell} is not open land` };
  for (const c of citiesOf(state)) {
    if (distance(grid, c.cell, cell) < RULES.minCityDistance) {
      return { ok: false, error: `too close to ${c.name}: a city is within ${RULES.minCityDistance - 1} hexes` };
    }
  }
  const owner = ownerOf(state, cell);
  if (owner !== null) return { ok: false, error: `cell ${cell} is owned by city ${owner}` };
  return { ok: true };
}

// The city's own hexes within 3 rings that a citizen could work, ascending.
export function workableTiles(state, terrain, grid, city) {
  const taken = new Set();
  for (const o of citiesOf(state)) if (o.id !== city.id) for (const t of o.worked) taken.add(t);
  return city.tiles
    .filter((c) => c !== city.cell && distance(grid, city.cell, c) <= RULES.workRadius && terrain.workable(c, grid) && !taken.has(c))
    .sort(byIndex);
}

// Which hexes the city's citizens work: locked hexes that are still valid, then the best of the rest.
export function assignCitizens(state, terrain, grid, city) {
  const avail = workableTiles(state, terrain, grid, city);
  const ok = new Set(avail);
  const better = (a, b) => {
    const ya = tileYield(terrain, a), yb = tileYield(terrain, b);
    return yb.food - ya.food || yb.production - ya.production || yb.gold - ya.gold || a - b;
  };
  const chosen = new Set([...new Set(city.locked)].filter((c) => ok.has(c)).sort(better).slice(0, city.pop));
  for (const c of avail.filter((x) => !chosen.has(x)).sort(better)) {
    if (chosen.size >= city.pop) break;
    chosen.add(c);
  }
  return [...chosen].sort(byIndex);
}

export function cityYields(state, terrain, grid, city) {
  const centre = centreYield(terrain, city.cell);
  let food = centre.food, production = centre.production, gold = centre.gold;
  for (const c of city.worked) {
    const y = tileYield(terrain, c);
    food += y.food; production += y.production; gold += y.gold;
  }
  let science = city.pop * RULES.sciencePerCitizen, culture = 0, goldPercent = 0;
  if (city.capital) {
    const p = RULES.palace;
    production += p.production; gold += p.gold; science += p.science; culture += p.culture;
  }
  for (const id of city.buildings) {
    const e = BUILDINGS[id]?.effects;
    if (!e) continue;
    food += e.food ?? 0; production += e.production ?? 0; gold += e.gold ?? 0; culture += e.culture ?? 0;
    science += Math.floor(city.pop / 2) * (e.sciencePer2Citizens ?? 0);
    goldPercent += e.goldPercent ?? 0;
  }
  gold = Math.floor((gold * (100 + goldPercent)) / 100);
  const foodEaten = RULES.foodPerCitizen * city.pop;
  return { food, production, gold, science, culture, foodEaten, foodSurplus: food - foodEaten };
}

// The next hex the border takes: unowned, workable, within 3 rings, touching the city's hexes;
// highest food+production+gold, then nearer the centre, then the lower cell index.
export function nextBorderTile(state, terrain, grid, city) {
  const owned = new Set();
  for (const c of citiesOf(state)) for (const t of c.tiles) owned.add(t);
  const mine = new Set(city.tiles);
  let best = null, bestScore = -1, bestDist = 0;
  for (const cell of disk(grid, city.cell, RULES.workRadius)) {
    if (owned.has(cell) || !terrain.workable(cell, grid)) continue;
    if (!neighbours(grid, cell).some((n) => mine.has(n))) continue;
    const y = tileYield(terrain, cell);
    const score = y.food + y.production + y.gold;
    const d = distance(grid, city.cell, cell);
    if (best === null || score > bestScore || (score === bestScore && (d < bestDist || (d === bestDist && cell < best)))) {
      best = cell; bestScore = score; bestDist = d;
    }
  }
  return best;
}
