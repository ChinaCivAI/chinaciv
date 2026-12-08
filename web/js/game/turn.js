// Turn rules: validated, pure actions over the saved state. Never mutates, never throws on a bad action.
// ctx = { grid, terrain, costFn(unit), blocked(unit), cityName?(cell, state) }
import { directionTo, disk } from "./hexmath.js";
import { RULES } from "./rules.js";
import { UNITS, BUILDINGS } from "./catalog.js";
import { addUnit } from "./state.js";
import { visibleFrom, refreshFog, encodeFog, decodeFog } from "./sight.js";
import {
  canFound, ownerOf, workableTiles, assignCitizens, cityYields, growthBox, borderCost, buyCost, nextBorderTile,
} from "./city.js";

const fail = (error) => ({ ok: false, error });
const byId = (a, b) => a - b;
const cityIds = (state, owner) => Object.keys(state.cities).map(Number).sort(byId).filter((id) => owner === undefined || state.cities[id].owner === owner);

// Fog for one player: what its units can see (range 2; forest, hills and mountains block; a viewer on hills sees over them)
// plus its cities' hexes and one ring around them.
function fogFor(state, ctx, playerId) {
  const { grid, terrain } = ctx;
  const size = grid.cols * grid.rows;
  const seen = new Set();
  const open = () => false, blocks = (c) => terrain.blocksSight(c);
  for (const u of Object.values(state.units)) {
    if (u.owner !== playerId) continue;
    const elevated = terrain.relief(u.cell) >= 1;
    for (const c of visibleFrom(grid, u.cell, RULES.sight, elevated ? open : blocks)) seen.add(c);
  }
  for (const city of Object.values(state.cities)) {
    if (city.owner !== playerId) continue;
    for (const t of city.tiles) for (const c of disk(grid, t, 1)) seen.add(c);
  }
  const prev = decodeFog(state.fog[playerId] ?? encodeFog(new Uint8Array(size)), size);
  return encodeFog(refreshFog(prev, [...seen]));
}

function withFog(state, ctx, playerIds) {
  const fog = { ...state.fog };
  for (const p of playerIds) fog[p] = fogFor(state, ctx, p);
  return { ...state, fog };
}

function commit(state, patch, action, ctx, fogPlayers = []) {
  const entry = { turn: state.turn, player: state.active, action: JSON.parse(JSON.stringify(action)) };
  const next = { ...state, ...patch, log: [...state.log, entry] };
  return { ok: true, state: fogPlayers.length ? withFog(next, ctx, fogPlayers) : next };
}

function needTerrain(ctx) {
  return ctx.terrain && typeof ctx.terrain.kind === "function" ? null : fail("ctx needs terrain");
}

function doMove(state, action, ctx) {
  const { grid } = ctx;
  if (typeof ctx.costFn !== "function" || typeof ctx.blocked !== "function") return fail("ctx needs costFn and blocked");
  const bad = needTerrain(ctx);
  if (bad) return bad;
  const unit = state.units[action.unitId];
  if (!unit) return fail(`no such unit: ${action.unitId}`);
  if (unit.owner !== state.active) return fail(`unit ${unit.id} does not belong to the active player (${state.active})`);
  const path = action.path;
  if (!Array.isArray(path) || path.length < 2) return fail("path needs at least two cells");
  if (path[0] !== unit.cell) return fail(`path starts at ${path[0]}, unit is at ${unit.cell}`);
  const size = grid.cols * grid.rows;
  const costFn = ctx.costFn(unit), blocked = ctx.blocked(unit);
  const others = Object.values(state.units).filter((u) => u.id !== unit.id);
  const cities = Object.values(state.cities);
  let left = unit.movesLeft;
  for (let k = 1; k < path.length; k++) {
    const from = path[k - 1], to = path[k];
    if (!Number.isInteger(to) || to < 0 || to >= size) return fail(`step ${k}: cell ${to} is off the grid`);
    if (directionTo(grid, from, to) < 0) return fail(`step ${k}: ${from} and ${to} are not adjacent`);
    if (left <= 0) return fail(`step ${k}: no moves left`);
    if (blocked(to)) return fail(`step ${k}: cell ${to} is blocked`);
    const c = costFn(from, to);
    if (!(c < Infinity)) return fail(`step ${k}: cell ${to} is impassable`);
    const foe = others.find((u) => u.cell === to && u.owner !== unit.owner);
    if (foe) return fail(`step ${k}: cell ${to} holds a unit of ${foe.owner}`);
    const town = cities.find((c2) => c2.cell === to && c2.owner !== unit.owner);
    if (town) return fail(`step ${k}: cell ${to} is a city of ${town.owner}`);
    left -= Math.min(c, left); // lastStepFree: any movement left is enough to enter; it ends at 0
  }
  const dest = path[path.length - 1];
  if (others.some((u) => u.cell === dest && u.owner === unit.owner && u.layer === unit.layer)) {
    return fail(`cell ${dest} already holds a ${unit.layer} unit of yours (stacking limit)`);
  }
  return commit(state, { units: { ...state.units, [unit.id]: { ...unit, cell: dest, movesLeft: left } } }, action, ctx, [unit.owner]);
}

function doSkip(state, action) {
  const unit = state.units[action.unitId];
  if (!unit) return fail(`no such unit: ${action.unitId}`);
  if (unit.owner !== state.active) return fail(`unit ${unit.id} does not belong to the active player (${state.active})`);
  return commit(state, { units: { ...state.units, [unit.id]: { ...unit, movesLeft: 0 } } }, action);
}

function doFoundCity(state, action, ctx) {
  const bad = needTerrain(ctx);
  if (bad) return bad;
  const { grid, terrain } = ctx;
  const unit = state.units[action.unitId];
  if (!unit) return fail(`no such unit: ${action.unitId}`);
  if (unit.owner !== state.active) return fail(`unit ${unit.id} does not belong to the active player (${state.active})`);
  if (unit.type !== "settler") return fail(`unit ${unit.id} is a ${unit.type}, not a settler`);
  if (!(unit.movesLeft > 0)) return fail(`unit ${unit.id} has no moves left`);
  const can = canFound(state, terrain, grid, unit.cell);
  if (!can.ok) return fail(can.error);
  const id = state.nextId;
  const tiles = [unit.cell];
  for (const c of disk(grid, unit.cell, 1)) {
    if (c !== unit.cell && terrain.workable(c, grid) && ownerOf(state, c) === null) tiles.push(c);
  }
  tiles.sort(byId);
  const name = typeof ctx.cityName === "function" ? ctx.cityName(unit.cell, state) : `城${id}`;
  const capital = !Object.values(state.cities).some((c) => c.owner === unit.owner);
  let city = {
    id, owner: unit.owner, cell: unit.cell, name, capital, pop: RULES.startPop, food: 0, production: 0, queue: [], buildings: [],
    tiles, worked: [], locked: [], culture: 0, cultureTiles: 0, hp: RULES.cityHp,
  };
  const units = { ...state.units };
  delete units[unit.id];
  const mid = { ...state, units, cities: { ...state.cities, [id]: city }, nextId: id + 1 };
  city = { ...city, worked: assignCitizens(mid, terrain, grid, city) };
  return commit(state, { units, cities: { ...state.cities, [id]: city }, nextId: id + 1 }, action, ctx, [unit.owner]);
}

function ownCity(state, action) {
  const city = state.cities[action.cityId];
  if (!city) return { error: `no such city: ${action.cityId}` };
  if (city.owner !== state.active) return { error: `city ${city.id} does not belong to the active player (${state.active})` };
  return { city };
}

function doSetQueue(state, action) {
  const { city, error } = ownCity(state, action);
  if (error) return fail(error);
  const q = action.queue;
  if (!Array.isArray(q)) return fail("queue must be a list");
  if (q.length > RULES.maxQueue) return fail(`a queue holds at most ${RULES.maxQueue} items`);
  const seen = new Set();
  const queue = [];
  for (const item of q) {
    if (item === null || typeof item !== "object") return fail("queue items must be {kind, id}");
    if (item.kind === "unit") {
      if (!Object.hasOwn(UNITS, item.id)) return fail(`unknown unit: ${item.id}`);
    } else if (item.kind === "building") {
      if (!Object.hasOwn(BUILDINGS, item.id)) return fail(`unknown building: ${item.id}`);
      if (city.buildings.includes(item.id)) return fail(`${item.id} is already built`);
      if (seen.has(item.id)) return fail(`${item.id} is listed twice`);
      seen.add(item.id);
    } else return fail(`unknown queue kind: ${item.kind}`);
    queue.push({ kind: item.kind, id: item.id });
  }
  return commit(state, { cities: { ...state.cities, [city.id]: { ...city, queue } } }, action);
}

function doWorkTile(state, action, ctx) {
  const bad = needTerrain(ctx);
  if (bad) return bad;
  const { grid, terrain } = ctx;
  const { city, error } = ownCity(state, action);
  if (error) return fail(error);
  if (typeof action.on !== "boolean") return fail("on must be true or false");
  let locked;
  if (action.on) {
    if (!workableTiles(state, terrain, grid, city).includes(action.cell)) return fail(`cell ${action.cell} cannot be worked by city ${city.id}`);
    locked = [...new Set([...city.locked, action.cell])].sort(byId);
    if (locked.length > city.pop) return fail(`city ${city.id} has only ${city.pop} citizens to lock`);
  } else {
    locked = city.locked.filter((c) => c !== action.cell);
  }
  const next = { ...city, locked };
  next.worked = assignCitizens(state, terrain, grid, next);
  return commit(state, { cities: { ...state.cities, [city.id]: next } }, action);
}

const itemCost = (item) => (item.kind === "unit" ? UNITS[item.id] : BUILDINGS[item.id]).cost;

// Completes the first queue item if it can be placed. Returns {state, city} or {reason}. Does not touch production.
function tryComplete(state, city) {
  const item = city.queue[0];
  if (item.kind === "building") {
    return { state, city: { ...city, buildings: [...city.buildings, item.id], queue: city.queue.slice(1) } };
  }
  const def = UNITS[item.id];
  if (item.id === "settler" && city.pop < RULES.settlerMinPop) return { reason: `a settler needs a city of size ${RULES.settlerMinPop} (this one is ${city.pop})` };
  if (Object.values(state.units).some((u) => u.cell === city.cell && u.owner === city.owner && u.layer === def.layer)) {
    return { reason: `cell ${city.cell} already holds a ${def.layer} unit of yours (stacking limit)` };
  }
  const added = addUnit(state, { owner: city.owner, cell: city.cell, type: item.id });
  return { state: added.state, city: { ...city, queue: city.queue.slice(1) } };
}

function doBuy(state, action) {
  const { city, error } = ownCity(state, action);
  if (error) return fail(error);
  if (city.queue.length === 0) return fail(`city ${city.id} has nothing queued`);
  const item = city.queue[0];
  const cost = itemCost(item);
  const price = buyCost(Math.max(0, cost - city.production), item.kind);
  const player = state.players.find((p) => p.id === city.owner);
  if ((player.gold ?? 0) < price) return fail(`not enough gold: ${price} needed, ${player.gold ?? 0} in the treasury`);
  const done = tryComplete(state, city);
  if (done.reason) return fail(done.reason);
  const next = { ...done.city, production: Math.max(0, city.production - cost) };
  const players = state.players.map((p) => (p.id === player.id ? { ...p, gold: (p.gold ?? 0) - price } : p));
  return commit(state, { units: done.state.units, nextId: done.state.nextId, players, cities: { ...state.cities, [city.id]: next } }, action);
}

// One city's step at the start of its owner's turn (design section 4, step 2).
function stepCity(state, cityId, ctx) {
  const { grid, terrain } = ctx;
  let city = state.cities[cityId];
  const y = cityYields(state, terrain, grid, city);
  const head = city.queue[0];
  // A settler only counts as being built once the city is big enough; a smaller city keeps growing (no deadlock).
  const settlerHead = !!head && head.kind === "unit" && head.id === "settler" && city.pop >= RULES.settlerMinPop;
  let { food, pop, production } = city;

  // growth (a settler being built stops it: a positive surplus goes to production instead, a negative one still drains)
  if (settlerHead && y.foodSurplus > 0) production += y.foodSurplus;
  else food += y.foodSurplus;
  if (!settlerHead && food >= growthBox(pop)) { food -= growthBox(pop); pop += 1; }
  else if (food < 0) { food = 0; pop = Math.max(1, pop - 1); }

  // production (an empty queue drops the turn's yield and keeps what is stored)
  let s = state;
  city = { ...city, food, pop, production };
  if (city.queue.length > 0) {
    city.production += y.production;
    if (city.production >= itemCost(city.queue[0])) {
      const cost = itemCost(city.queue[0]);
      const done = tryComplete(s, city);
      if (!done.reason) { s = done.state; city = { ...done.city, production: city.production - cost }; }
    }
  }

  // culture into the border store
  city.culture += y.culture;
  if (city.culture >= borderCost(city.cultureTiles)) {
    const tile = nextBorderTile({ ...s, cities: { ...s.cities, [cityId]: city } }, terrain, grid, city);
    if (tile !== null) {
      city = { ...city, culture: city.culture - borderCost(city.cultureTiles), cultureTiles: city.cultureTiles + 1, tiles: [...city.tiles, tile].sort(byId) };
    }
  }
  s = { ...s, cities: { ...s.cities, [cityId]: city } };
  city = { ...city, worked: assignCitizens(s, terrain, grid, city) };
  return { state: { ...s, cities: { ...s.cities, [cityId]: city } }, yields: y };
}

// Start of turn for the player who becomes active (design section 4, steps 1-3).
function startOfTurn(state, playerId, ctx) {
  let s = { ...state, units: { ...state.units } };
  for (const [id, u] of Object.entries(s.units)) if (u.owner === playerId) s.units[id] = { ...u, movesLeft: u.moves };
  let gold = 0, science = 0, culture = 0;
  for (const id of cityIds(s, playerId)) {
    const r = stepCity(s, id, ctx);
    s = r.state;
    gold += r.yields.gold; science += r.yields.science; culture += r.yields.culture;
  }
  let upkeep = 0;
  for (const id of cityIds(s, playerId)) for (const b of s.cities[id].buildings) upkeep += BUILDINGS[b]?.upkeep ?? 0;
  const nUnits = Object.values(s.units).filter((u) => u.owner === playerId).length;
  upkeep += Math.max(0, nUnits - RULES.freeUnits) * RULES.unitUpkeep;
  const p = s.players.find((x) => x.id === playerId);
  let total = (p.gold ?? 0) + gold - upkeep;
  if (total < 0) { science = Math.max(0, science + total); total = 0; } // the shortfall comes out of science
  const players = s.players.map((x) => (x.id === playerId ? { ...x, gold: total, science: (x.science ?? 0) + science, culture: (x.culture ?? 0) + culture } : x));
  return { ...s, players };
}

function doEndTurn(state, action, ctx) {
  const bad = needTerrain(ctx);
  if (bad) return bad;
  const order = state.players.map((p) => p.id);
  const at = order.indexOf(state.active);
  const nextActive = order[(at + 1) % order.length];
  const turn = at + 1 === order.length ? state.turn + 1 : state.turn;
  let next = startOfTurn({ ...state, active: nextActive, turn }, nextActive, ctx);
  next = withFog(next, ctx, [nextActive]);
  const entry = { turn: state.turn, player: state.active, action: { type: "endTurn" } };
  return { ok: true, state: { ...next, log: [...state.log, entry] } };
}

export function applyAction(state, action, ctx) {
  try {
    if (action === null || typeof action !== "object") return fail("action must be an object");
    if (!ctx || !ctx.grid) return fail("ctx.grid is required");
    switch (action.type) {
      case "move": return doMove(state, action, ctx);
      case "skip": return doSkip(state, action);
      case "foundCity": return doFoundCity(state, action, ctx);
      case "setQueue": return doSetQueue(state, action);
      case "workTile": return doWorkTile(state, action, ctx);
      case "buy": return doBuy(state, action);
      case "endTurn": return doEndTurn(state, action, ctx);
      default: return fail(`unknown action type: ${action.type}`);
    }
  } catch (e) {
    return fail(`bad action: ${e && e.message || e}`);
  }
}

export function needsOrders(state, playerId) {
  return Object.values(state.units)
    .filter((u) => u.owner === playerId && u.movesLeft > 0)
    .map((u) => u.id)
    .sort(byId);
}

// What stops the player ending the turn: units with moves left (by id), then cities with an empty queue (by id).
export function blockers(state, playerId) {
  return [
    ...needsOrders(state, playerId).map((id) => ({ kind: "unit", id })),
    ...cityIds(state, playerId).filter((id) => state.cities[id].queue.length === 0).map((id) => ({ kind: "city", id })),
  ];
}

export function replay(initialState, actions, ctx) {
  let state = initialState;
  for (let index = 0; index < actions.length; index++) {
    const r = applyAction(state, actions[index], ctx);
    if (!r.ok) return { ok: false, error: r.error, index, state };
    state = r.state;
  }
  return { ok: true, state };
}
