import { test } from "node:test";
import assert from "node:assert/strict";
import { makeGrid } from "../hex.js";
import { COVER } from "../terrain.js";
import { createGame, addUnit, serialize } from "./state.js";
import { applyAction, needsOrders, replay, blockers } from "./turn.js";
import { makeTerrain, landCost } from "./terrain.js";
import { distance, disk } from "./hexmath.js";
import { decodeFog } from "./sight.js";
import { assignCitizens, growthBox } from "./city.js";

const grid = makeGrid({ radius: 25, cols: 10, rows: 8 });
const players = [{ id: "p1", kind: "human", name: "A" }, { id: "p2", kind: "ai", name: "B" }];
// rules 1: ctx also carries the terrain (every hex cropland); the unit costs here stay flat so core-0 tests are unchanged
function worldOf(n, over = {}) {
  const w = { owner: Array(n).fill(0), water: Array(n).fill(0), relief: Array(n).fill(0), cover: Array(n).fill(COVER.CROP) };
  for (const [i, c] of Object.entries(over)) for (const [k, v] of Object.entries(c)) w[k][i] = v;
  return w;
}
const flat = { grid, terrain: makeTerrain(worldOf(80)), costFn: () => () => 1, blocked: () => () => false };

function setup(units = []) {
  let s = createGame({ seed: 1, grid, players });
  const ids = [];
  for (const u of units) { const r = addUnit(s, u); s = r.state; ids.push(r.id); }
  return { s, ids };
}
const mil = (owner, cell, moves = 2) => ({ owner, cell, type: "w", moves, layer: "military" });
const civ = (owner, cell, moves = 2) => ({ owner, cell, type: "s", moves, layer: "civilian" });

test("move: walks a path, spends cost, logs, does not mutate", () => {
  const { s, ids } = setup([mil("p1", 0)]);
  const before = serialize(s);
  const r = applyAction(s, { type: "move", unitId: ids[0], path: [0, 1, 2] }, flat);
  assert.equal(serialize(s), before);
  assert.equal(r.ok, true);
  assert.equal(r.state.units[ids[0]].cell, 2);
  assert.equal(r.state.units[ids[0]].movesLeft, 0);
  assert.deepEqual(r.state.log, [{ turn: 1, player: "p1", action: { type: "move", unitId: ids[0], path: [0, 1, 2] } }]);
});

test("move: a third step with 0 moves left is an error", () => {
  const { s, ids } = setup([mil("p1", 0)]);
  const r = applyAction(s, { type: "move", unitId: ids[0], path: [0, 1, 2, 3] }, flat);
  assert.equal(r.ok, false);
  assert.match(r.error, /moves/i);
});

test("move: lastStepFree lets a unit with moves left enter a costlier tile", () => {
  const { s, ids } = setup([mil("p1", 0, 2)]);
  const ctx = { ...flat, costFn: () => (a, b) => (b === 2 ? 5 : 1) };
  const r = applyAction(s, { type: "move", unitId: ids[0], path: [0, 1, 2] }, ctx);
  assert.equal(r.ok, true);
  assert.equal(r.state.units[ids[0]].cell, 2);
  assert.equal(r.state.units[ids[0]].movesLeft, 0);
});

test("move: impassable step, blocked step, non-adjacent step, wrong start are errors", () => {
  const { s, ids } = setup([mil("p1", 0, 5)]);
  const id = ids[0];
  assert.equal(applyAction(s, { type: "move", unitId: id, path: [0, 1] }, { ...flat, costFn: () => () => Infinity }).ok, false);
  assert.equal(applyAction(s, { type: "move", unitId: id, path: [0, 1] }, { ...flat, blocked: () => (c) => c === 1 }).ok, false);
  assert.equal(applyAction(s, { type: "move", unitId: id, path: [0, 2] }, flat).ok, false);
  assert.equal(applyAction(s, { type: "move", unitId: id, path: [1, 2] }, flat).ok, false);
  assert.equal(applyAction(s, { type: "move", unitId: id, path: [0] }, flat).ok, false);
  assert.equal(applyAction(s, { type: "move", unitId: id, path: [0, 9999] }, flat).ok, false);
});

test("move: only the active player's own units; unknown unit; bad shapes never throw", () => {
  const { s, ids } = setup([mil("p1", 0), mil("p2", 5)]);
  assert.equal(applyAction(s, { type: "move", unitId: ids[1], path: [5, 6] }, flat).ok, false);
  assert.equal(applyAction(s, { type: "move", unitId: 999, path: [0, 1] }, flat).ok, false);
  for (const bad of [null, undefined, 5, {}, { type: "nope" }, { type: "move" }, { type: "move", unitId: ids[0], path: "x" }, { type: "skip" }]) {
    const r = applyAction(s, bad, flat);
    assert.equal(r.ok, false);
    assert.equal(typeof r.error, "string");
  }
  assert.equal(applyAction(s, { type: "move", unitId: ids[0], path: [0, 1] }, { grid }).ok, false); // ctx incomplete: error, no throw
});

test("stacking: one military and one civilian per tile per player", () => {
  const { s, ids } = setup([mil("p1", 0), mil("p1", 1), civ("p1", 2)]);
  const same = applyAction(s, { type: "move", unitId: ids[0], path: [0, 1] }, flat);
  assert.equal(same.ok, false);
  assert.match(same.error, /stack|layer|same/i);
  // civilian onto the military's tile is fine
  const c = applyAction(s, { type: "move", unitId: ids[2], path: [2, 1] }, flat);
  assert.equal(c.ok, true);
});

test("a tile holding another player's unit cannot be entered; the error names it", () => {
  const { s, ids } = setup([mil("p1", 0), civ("p2", 1)]);
  const r = applyAction(s, { type: "move", unitId: ids[0], path: [0, 1] }, flat);
  assert.equal(r.ok, false);
  assert.match(r.error, /p2/);
  // also blocked as an intermediate step
  const r2 = applyAction(s, { type: "move", unitId: ids[0], path: [0, 1, 2] }, flat);
  assert.equal(r2.ok, false);
});

test("passing through a friendly same-layer tile is allowed if the destination is free", () => {
  const { s, ids } = setup([mil("p1", 0, 3), mil("p1", 1)]);
  const r = applyAction(s, { type: "move", unitId: ids[0], path: [0, 1, 2] }, flat);
  assert.equal(r.ok, true);
});

test("skip sets movesLeft to 0 and logs", () => {
  const { s, ids } = setup([mil("p1", 0)]);
  const r = applyAction(s, { type: "skip", unitId: ids[0] }, flat);
  assert.equal(r.ok, true);
  assert.equal(r.state.units[ids[0]].movesLeft, 0);
  assert.equal(r.state.log.length, 1);
  assert.equal(s.units[ids[0]].movesLeft, 2);
});

test("endTurn passes to the next player, wraps and bumps turn, restores moves", () => {
  const { s, ids } = setup([mil("p1", 0), mil("p2", 5)]);
  let r = applyAction(s, { type: "skip", unitId: ids[0] }, flat);
  r = applyAction(r.state, { type: "endTurn" }, flat);
  assert.equal(r.ok, true);
  assert.equal(r.state.active, "p2");
  assert.equal(r.state.turn, 1);
  assert.equal(r.state.units[ids[0]].movesLeft, 0); // p1's unit not refreshed yet
  r = applyAction(r.state, { type: "endTurn" }, flat);
  assert.equal(r.state.active, "p1");
  assert.equal(r.state.turn, 2);
  assert.equal(r.state.units[ids[0]].movesLeft, 2);
  assert.deepEqual(r.state.log.map((e) => [e.turn, e.player, e.action.type]), [[1, "p1", "skip"], [1, "p1", "endTurn"], [1, "p2", "endTurn"]]);
});

test("needsOrders lists the player's units with moves left, ascending id", () => {
  const { s, ids } = setup([mil("p1", 0), mil("p2", 5), civ("p1", 3), mil("p1", 7)]);
  assert.deepEqual(needsOrders(s, "p1"), [ids[0], ids[2], ids[3]]);
  const r = applyAction(s, { type: "skip", unitId: ids[2] }, flat);
  assert.deepEqual(needsOrders(r.state, "p1"), [ids[0], ids[3]]);
  assert.deepEqual(needsOrders(s, "p2"), [ids[1]]);
  assert.deepEqual(needsOrders(s, "nobody"), []);
});

test("replay reproduces the final state exactly from the log", () => {
  const { s: initial, ids } = setup([mil("p1", 0), civ("p1", 20), mil("p2", 45)]);
  const actions = [
    { type: "move", unitId: ids[0], path: [0, 1, 2] },
    { type: "move", unitId: ids[1], path: [20, 21] },
    { type: "skip", unitId: ids[1] },
    { type: "endTurn" },
    { type: "move", unitId: ids[2], path: [45, 44] },
    { type: "endTurn" },
    { type: "move", unitId: ids[0], path: [2, 3] },
  ];
  let live = initial;
  for (const a of actions) { const r = applyAction(live, a, flat); assert.equal(r.ok, true, JSON.stringify(a)); live = r.state; }
  const rp = replay(initial, actions, flat);
  assert.equal(rp.ok, true);
  assert.deepEqual(rp.state, live);
  assert.equal(serialize(rp.state), serialize(live));
  assert.deepEqual(replay(initial, live.log.map((e) => e.action), flat).state, live);
  assert.equal(live.turn, 2);
});

test("replay stops at the first bad action and says which", () => {
  const { s, ids } = setup([mil("p1", 0)]);
  const r = replay(s, [{ type: "skip", unitId: ids[0] }, { type: "move", unitId: ids[0], path: [0, 1] }], flat);
  assert.equal(r.ok, false);
  assert.equal(r.index, 1);
});

// ---------------------------------------------------------------------------------------------------------------
// rules 1: cities, queues, buying, start of turn, fog, blockers
// ---------------------------------------------------------------------------------------------------------------
const G = makeGrid({ radius: 25, cols: 20, rows: 20 });
const C = 210; // col 10, row 10 (even row): E 211, SE 230, SW 229, W 209, NW 189, NE 190
const ctxFor = (terrain, extra = {}) => ({ grid: G, terrain, costFn: () => landCost(terrain), blocked: () => () => false, ...extra });
const grass = makeTerrain(worldOf(400));
const gctx = ctxFor(grass);
const solo = [{ id: "p1", kind: "human", name: "A" }];
const duo = [{ id: "p1", kind: "human", name: "A" }, { id: "p2", kind: "ai", name: "B" }];

function game(units, players = solo) {
  let s = createGame({ seed: 7, grid: G, players });
  const ids = [];
  for (const u of units) { const r = addUnit(s, u); s = r.state; ids.push(r.id); }
  return { s, ids };
}
const ok = (r, what = "") => { assert.equal(r.ok, true, `${what} ${r.error ?? ""}`); return r.state; };
const lastCity = (s) => s.cities[Math.max(...Object.keys(s.cities).map(Number))];
function foundAt(cell, ctx = gctx, extraUnits = []) {
  const { s, ids } = game([{ owner: "p1", cell, type: "settler" }, ...extraUnits]);
  const st = ok(applyAction(s, { type: "foundCity", unitId: ids[0] }, ctx), "foundCity");
  return { s: st, city: lastCity(st), ids };
}
const patchCity = (s, id, patch) => ({ ...s, cities: { ...s.cities, [id]: { ...s.cities[id], ...patch } } });
const patchPlayer = (s, id, patch) => ({ ...s, players: s.players.map((p) => (p.id === id ? { ...p, ...patch } : p)) });
const endTurn = (s, ctx = gctx) => ok(applyAction(s, { type: "endTurn" }, ctx), "endTurn");
const unitsOf = (s, type) => Object.values(s.units).filter((u) => u.type === type);

test("addUnit via the catalog: moves, layer and hp come from the type", () => {
  const { s, ids } = game([{ owner: "p1", cell: C, type: "horseman" }]);
  assert.deepEqual(s.units[ids[0]], { id: ids[0], owner: "p1", cell: C, type: "horseman", moves: 4, movesLeft: 4, layer: "military", hp: 100 });
});

test("foundCity: first city is the capital, owns centre + workable neighbours, uses up the settler", () => {
  const t = makeTerrain(worldOf(400, { 211: { relief: 3 }, 230: { owner: 0, water: 3 }, 229: { owner: -2 } }));
  const { s, ids } = game([{ owner: "p1", cell: C, type: "settler" }, { owner: "p1", cell: 190, type: "warrior" }]);
  const frozen = serialize(s);
  const r = applyAction(s, { type: "foundCity", unitId: ids[0] }, ctxFor(t));
  assert.equal(serialize(s), frozen);
  const st = ok(r);
  assert.equal(st.units[ids[0]], undefined);
  assert.ok(st.units[ids[1]]);
  const c = lastCity(st);
  assert.equal(c.id, 3);
  assert.equal(st.nextId, 4);
  assert.deepEqual(c, {
    id: 3, owner: "p1", cell: C, name: "城3", capital: true, pop: 1, food: 0, production: 0, queue: [], buildings: [],
    tiles: [189, 190, 209, 210, 230], // mountain 211 and foreign 229 excluded; the lake is workable
    worked: [230], locked: [], culture: 0, cultureTiles: 0, hp: 200,
  });
  assert.deepEqual(st.log.at(-1), { turn: 1, player: "p1", action: { type: "foundCity", unitId: ids[0] } });
});

test("foundCity: a second city is not a capital; cityName is used; tiles owned by someone else are left out", () => {
  const { s: s1, city: c1 } = foundAt(C);
  assert.equal(c1.capital, true);
  const far = 14 * 20 + 10; // distance 4 from C
  assert.equal(distance(G, C, far), 4);
  // a rival city (p2) that owns hex 15*20+10 + 1 next to the new city site? use a made-up owner of one neighbour
  const nb = disk(G, far, 1).find((c) => c !== far);
  let s2 = createGame({ seed: 1, grid: G, players: duo });
  s2 = { ...s2, cities: { 9: { ...c1, id: 9, owner: "p2", cell: 3, tiles: [3, nb] } }, nextId: 10 };
  s2 = addUnit(s2, { owner: "p1", cell: far, type: "settler" }).state;
  const unitId = Object.keys(s2.units)[0];
  const st = ok(applyAction(s2, { type: "foundCity", unitId: Number(unitId) }, ctxFor(grass, { cityName: (cell) => `名${cell}` })));
  const c = lastCity(st);
  assert.equal(c.name, `名${far}`);
  assert.equal(c.capital, true); // p1's first city (the rival's does not count)
  assert.ok(!c.tiles.includes(nb));
  assert.equal(c.tiles.length, 6);
  // p1 has now a city; a second one for p1 is not the capital
  const a = foundAt(C);
  let b = addUnit(a.s, { owner: "p1", cell: far, type: "settler" });
  const st2 = ok(applyAction(b.state, { type: "foundCity", unitId: b.id }, gctx));
  assert.equal(lastCity(st2).capital, false);
  assert.equal(Object.keys(st2.cities).length, 2);
});

test("foundCity: errors, and nothing changes", () => {
  const t = makeTerrain(worldOf(400, { 5: { relief: 3 }, 6: { owner: -1, water: 1 } }));
  const ctx = ctxFor(t);
  const { s, ids } = game([
    { owner: "p1", cell: C, type: "warrior" }, // 0 not a settler
    { owner: "p1", cell: 100, type: "settler" }, // 1
    { owner: "p1", cell: 5, type: "settler" }, // 2 on a mountain
    { owner: "p1", cell: 6, type: "settler" }, // 3 on the sea
    { owner: "p2", cell: 300, type: "settler" }, // 4 not yours
    { owner: "p1", cell: 350, type: "settler", moves: 2 }, // 5 used up below
  ], duo);
  const used = applyAction(s, { type: "skip", unitId: ids[5] }, ctx).state;
  assert.equal(applyAction(used, { type: "foundCity", unitId: ids[0] }, ctx).ok, false);
  assert.equal(applyAction(used, { type: "foundCity", unitId: ids[2] }, ctx).ok, false);
  assert.equal(applyAction(used, { type: "foundCity", unitId: ids[3] }, ctx).ok, false);
  assert.equal(applyAction(used, { type: "foundCity", unitId: ids[4] }, ctx).ok, false);
  assert.match(applyAction(used, { type: "foundCity", unitId: ids[5] }, ctx).error, /moves/i);
  assert.equal(applyAction(used, { type: "foundCity", unitId: 999 }, ctx).ok, false);
  assert.equal(applyAction(used, { type: "foundCity" }, ctx).ok, false);
  // too close to an existing city
  const st = ok(applyAction(used, { type: "foundCity", unitId: ids[1] }, ctx));
  const near = addUnit(st, { owner: "p1", cell: 100 + 3, type: "settler" });
  const r = applyAction(near.state, { type: "foundCity", unitId: near.id }, ctx);
  assert.equal(r.ok, false);
  assert.match(r.error, /close|distance|3/i);
});

test("setQueue: validates ids, duplicates, built buildings, length and owner", () => {
  const { s, city } = foundAt(C);
  const q = (queue, cityId = city.id, st = s) => applyAction(st, { type: "setQueue", cityId, queue }, gctx);
  const st = ok(q([{ kind: "unit", id: "warrior" }, { kind: "building", id: "monument" }, { kind: "unit", id: "warrior" }]));
  assert.deepEqual(st.cities[city.id].queue, [{ kind: "unit", id: "warrior" }, { kind: "building", id: "monument" }, { kind: "unit", id: "warrior" }]);
  assert.equal(q([{ kind: "unit", id: "dragon" }]).ok, false);
  assert.equal(q([{ kind: "building", id: "warrior" }]).ok, false);
  assert.equal(q([{ kind: "tank", id: "warrior" }]).ok, false);
  assert.equal(q([{ kind: "building", id: "monument" }, { kind: "building", id: "monument" }]).ok, false);
  assert.equal(q("x").ok, false);
  assert.equal(q([{ kind: "unit", id: "warrior" }, null]).ok, false);
  assert.equal(q(Array(9).fill({ kind: "unit", id: "warrior" })).ok, false);
  assert.equal(q(Array(8).fill({ kind: "unit", id: "warrior" })).ok, true);
  assert.equal(q([], 999).ok, false);
  const built = patchCity(s, city.id, { buildings: ["monument"] });
  assert.equal(q([{ kind: "building", id: "monument" }], city.id, built).ok, false);
  assert.equal(q([{ kind: "building", id: "granary" }], city.id, built).ok, true); // requires is stored, not checked
  assert.equal(q([], city.id).ok, true);
  // a city that is not yours / not your turn
  const rival = { ...s, active: "p2", players: duo };
  assert.equal(applyAction(rival, { type: "setQueue", cityId: city.id, queue: [] }, gctx).ok, false);
});

test("workTile: lock and unlock a worked tile; invalid tiles and too many locks are errors", () => {
  const t = makeTerrain(worldOf(400, { 211: { relief: 3 }, 229: { relief: 1 } }));
  const ctx = ctxFor(t);
  const { s, city } = foundAt(C, ctx);
  assert.deepEqual(city.worked, [189]);
  const wt = (cell, on, st = s) => applyAction(st, { type: "workTile", cityId: city.id, cell, on }, ctx);
  const st = ok(wt(229, true));
  assert.deepEqual(st.cities[city.id].locked, [229]);
  assert.deepEqual(st.cities[city.id].worked, [229]);
  assert.equal(wt(190, true, st).ok, false); // one citizen, one lock
  const un = ok(wt(229, false, st));
  assert.deepEqual(un.cities[city.id].locked, []);
  assert.deepEqual(un.cities[city.id].worked, [189]);
  assert.equal(wt(211, true).ok, false); // mountain
  assert.equal(wt(C, true).ok, false); // the centre
  assert.equal(wt(300, true).ok, false); // not owned
  assert.equal(applyAction(s, { type: "workTile", cityId: 999, cell: 190, on: true }, ctx).ok, false);
  assert.equal(applyAction(s, { type: "workTile", cityId: city.id, cell: 190, on: "yes" }, ctx).ok, false);
});

test("buy: pays the formula price, completes at once, and refuses what it cannot do", () => {
  const { s: s0, city } = foundAt(C);
  const setQ = (st, queue) => ok(applyAction(st, { type: "setQueue", cityId: city.id, queue }, gctx));
  const buy = (st) => applyAction(st, { type: "buy", cityId: city.id }, gctx);
  // monument: cost 40, 10 stored -> remaining 30 -> floor(900^0.75 = 164.3) = 164, x1.25 = 205, down to 10 = 200
  let s = setQ(patchPlayer(patchCity(s0, city.id, { production: 10 }), "p1", { gold: 500 }), [{ kind: "building", id: "monument" }, { kind: "unit", id: "warrior" }]);
  const done = ok(buy(s));
  assert.equal(done.players[0].gold, 300);
  assert.deepEqual(done.cities[city.id].buildings, ["monument"]);
  assert.deepEqual(done.cities[city.id].queue, [{ kind: "unit", id: "warrior" }]);
  assert.equal(done.cities[city.id].production, 0);
  assert.equal(done.log.at(-1).action.type, "buy");
  // warrior: remaining 40 -> 1200^0.75 = 203.9 -> 203 -> 200
  const w = ok(buy(done));
  assert.equal(w.players[0].gold, 100);
  assert.equal(unitsOf(w, "warrior").length, 1);
  assert.deepEqual(w.cities[city.id].queue, []);
  const u = unitsOf(w, "warrior")[0];
  assert.deepEqual([u.cell, u.owner, u.movesLeft, u.hp], [C, "p1", 2, 100]);
  // not enough gold, empty queue, not your city, a second military unit on the cell
  assert.match(buy(setQ(patchPlayer(s0, "p1", { gold: 199 }), [{ kind: "unit", id: "warrior" }])).error, /gold/i);
  assert.equal(buy(s0).ok, false);
  assert.equal(applyAction({ ...s, active: "p2", players: duo }, { type: "buy", cityId: city.id }, gctx).ok, false);
  const blocked = addUnit(patchPlayer(setQ(s0, [{ kind: "unit", id: "warrior" }]), "p1", { gold: 999 }), { owner: "p1", cell: C, type: "warrior" }).state;
  assert.match(buy(blocked).error, /stack|unit/i);
  // settler: size 2 needed; with size 2 and 106 stored nothing to pay
  const set1 = setQ(patchPlayer(s0, "p1", { gold: 999 }), [{ kind: "unit", id: "settler" }]);
  assert.match(buy(set1).error, /size|citizen|pop/i);
  const set2 = patchCity(set1, city.id, { pop: 2, production: 106 });
  const got = ok(buy(set2));
  assert.equal(got.players[0].gold, 999);
  assert.equal(unitsOf(got, "settler").length, 1);
  assert.equal(got.cities[city.id].pop, 2);
  assert.equal(got.cities[city.id].production, 0);
});

test("move: a unit may enter its own city but not another power's", () => {
  const { s: st, city } = foundAt(C);
  let s = addUnit(st, { owner: "p1", cell: 190, type: "warrior" });
  const mine = ok(applyAction(s.state, { type: "move", unitId: s.id, path: [190, C] }, gctx));
  assert.equal(mine.units[s.id].cell, C);
  const enemy = { ...s.state, cities: { [city.id]: { ...city, owner: "p2" } }, players: duo.map((p) => ({ ...p })) };
  enemy.fog = { p1: s.state.fog.p1, p2: s.state.fog.p1 };
  const r = applyAction(enemy, { type: "move", unitId: s.id, path: [190, C] }, gctx);
  assert.equal(r.ok, false);
  assert.match(r.error, /city/i);
  const through = applyAction({ ...enemy, units: { ...enemy.units, [s.id]: { ...enemy.units[s.id], cell: 189, movesLeft: 3 } } }, { type: "move", unitId: s.id, path: [189, C, 211] }, gctx);
  assert.equal(through.ok, false);
});

test("start of turn: only the power that becomes active collects its yields", () => {
  const { s: a, city: c1 } = foundAt(C, gctx);
  let s = a;
  s = { ...s, players: duo.map((p) => ({ ...p, gold: 0, science: 0, culture: 0 })), fog: { p1: s.fog.p1, p2: s.fog.p1 } };
  s = { ...s, cities: { ...s.cities, [c1.id]: { ...s.cities[c1.id], queue: [{ kind: "unit", id: "warrior" }] } } };
  const after1 = endTurn(s); // p2 becomes active: p1's city is not stepped
  assert.equal(after1.active, "p2");
  assert.equal(after1.cities[c1.id].food, 0);
  assert.equal(after1.cities[c1.id].production, 0);
  assert.equal(after1.players[0].gold, 0);
  const after2 = endTurn(after1); // p1 again
  assert.equal(after2.turn, 2);
  assert.equal(after2.cities[c1.id].food, 2);
  assert.equal(after2.cities[c1.id].production, 4);
  assert.equal(after2.players[0].gold, 3);
  assert.equal(after2.players[0].science, 4);
  assert.equal(after2.players[0].culture, 1);
  assert.equal(after2.cities[c1.id].culture, 1);
});

test("growth: surplus is added, the box is paid and the rest carries over; starvation shrinks", () => {
  const { s, city } = foundAt(C);
  const box = growthBox(1);
  let st = patchCity(s, city.id, { food: box - 2 });
  st = endTurn(st);
  assert.equal(st.cities[city.id].pop, 2);
  assert.equal(st.cities[city.id].food, 0);
  assert.equal(st.cities[city.id].worked.length, 2);
  st = patchCity(s, city.id, { food: box - 1 });
  st = endTurn(st);
  assert.deepEqual([st.cities[city.id].pop, st.cities[city.id].food], [2, 1]);
  // size 3 with nobody working a tile: 2 food in, 6 eaten
  const hungry = patchCity(s, city.id, { pop: 3, worked: [], food: 1 });
  const h = endTurn(hungry);
  assert.deepEqual([h.cities[city.id].pop, h.cities[city.id].food], [2, 0]);
  assert.equal(h.cities[city.id].worked.length, 2); // assignCitizens ran again
  const keep = endTurn(patchCity(s, city.id, { pop: 3, worked: [], food: 5 })); // 5 - 4 = 1 >= 0: no loss
  assert.deepEqual([keep.cities[city.id].pop, keep.cities[city.id].food], [3, 1]);
});

test("production: one completion per turn, overflow carries, a unit appears on the city cell", () => {
  const { s, city } = foundAt(C);
  let st = patchCity(s, city.id, {
    production: 79, queue: [{ kind: "unit", id: "warrior" }, { kind: "building", id: "monument" }, { kind: "unit", id: "scout" }],
  });
  st = endTurn(st); // 79 + 4 = 83 -> warrior (40) -> 43
  assert.equal(st.cities[city.id].production, 43);
  assert.equal(unitsOf(st, "warrior").length, 1);
  assert.deepEqual(st.cities[city.id].queue.map((q) => q.id), ["monument", "scout"]);
  st = endTurn(st); // 47 -> monument (40) -> 7, even though... the scout waits for the next turn
  assert.equal(st.cities[city.id].production, 7);
  assert.deepEqual(st.cities[city.id].buildings, ["monument"]);
  assert.deepEqual(st.cities[city.id].queue.map((q) => q.id), ["scout"]);
  assert.equal(unitsOf(st, "scout").length, 0);
  const w = unitsOf(st, "warrior")[0];
  assert.deepEqual([w.cell, w.layer, w.hp, w.movesLeft], [C, "military", 100, 2]);
});

test("production: two affordable items still finish one per turn", () => {
  const { s, city } = foundAt(C);
  let st = patchCity(s, city.id, { production: 300, queue: [{ kind: "unit", id: "scout" }, { kind: "unit", id: "worker" }] });
  st = endTurn(st); // 304 - 25
  assert.equal(st.cities[city.id].production, 279);
  assert.equal(st.cities[city.id].queue.length, 1);
});

test("production: an empty queue drops the turn's yield and keeps the stored overflow", () => {
  const { s, city } = foundAt(C);
  const st = endTurn(patchCity(s, city.id, { production: 5, queue: [] }));
  assert.equal(st.cities[city.id].production, 5);
});

test("production: a unit that cannot be placed stays first and production keeps piling up", () => {
  const { s, city } = foundAt(C, gctx, [{ owner: "p1", cell: C, type: "warrior" }]);
  let st = patchCity(s, city.id, { production: 100, queue: [{ kind: "unit", id: "warrior" }] });
  st = endTurn(st);
  assert.equal(st.cities[city.id].production, 104);
  assert.equal(st.cities[city.id].queue.length, 1);
  assert.equal(unitsOf(st, "warrior").length, 1);
  // a civilian is fine on the same cell
  const ok2 = endTurn(patchCity(s, city.id, { production: 100, queue: [{ kind: "unit", id: "worker" }] }));
  assert.equal(unitsOf(ok2, "worker").length, 1);
  assert.equal(ok2.cities[city.id].production, 34);
});

test("settler: needs size 2; a smaller city keeps growing; while it is being built food stops and the surplus becomes production", () => {
  const { s, city } = foundAt(C);
  const q = [{ kind: "unit", id: "settler" }];
  // size 1, 200 production stored: the settler waits and the city keeps growing (food 3 + 2, production 200 + 4)
  let st = endTurn(patchCity(s, city.id, { production: 200, queue: q, food: 3 }));
  assert.deepEqual([st.cities[city.id].pop, st.cities[city.id].food, st.cities[city.id].production], [1, 5, 204]);
  assert.equal(unitsOf(st, "settler").length, 0);
  assert.equal(st.cities[city.id].queue.length, 1);
  // it reaches size 2 by itself and the settler then appears: no deadlock
  for (let k = 0; k < 20; k++) st = endTurn(st);
  assert.ok(st.cities[city.id].pop >= 2); // the queue is empty afterwards, so it goes on growing
  assert.equal(unitsOf(st, "settler").length, 1);
  // size 2: completes, the surplus (2) still counts, size does not change
  const two = patchCity(s, city.id, { pop: 2, worked: assignCitizens(s, grass, G, { ...s.cities[city.id], pop: 2 }), production: 200, queue: q, food: 3 });
  const done = endTurn(two);
  assert.equal(unitsOf(done, "settler").length, 1);
  assert.deepEqual([done.cities[city.id].pop, done.cities[city.id].food, done.cities[city.id].production], [2, 3, 100]);
  // a negative surplus still drains the store
  const starve = endTurn(patchCity(s, city.id, { pop: 2, worked: [], production: 0, queue: q, food: 1 }));
  assert.deepEqual([starve.cities[city.id].pop, starve.cities[city.id].food, starve.cities[city.id].production], [1, 0, 4]);
});

test("borders: culture buys the next hex when it passes the threshold", () => {
  const { s, city } = foundAt(C);
  let st = endTurn(patchCity(s, city.id, { culture: 13 })); // +1 = 14 < 15
  assert.deepEqual([st.cities[city.id].culture, st.cities[city.id].cultureTiles, st.cities[city.id].tiles.length], [14, 0, 7]);
  st = endTurn(st); // 15 >= 15
  const c = st.cities[city.id];
  assert.deepEqual([c.culture, c.cultureTiles, c.tiles.length], [0, 1, 8]);
  assert.deepEqual(c.tiles, [...c.tiles].sort((a, b) => a - b));
  const added = c.tiles.find((x) => !s.cities[city.id].tiles.includes(x));
  assert.equal(distance(G, C, added), 2);
  // no hex left: culture keeps piling up
  const full = patchCity(s, city.id, { tiles: disk(G, C, 3), culture: 20 });
  const f = endTurn(full);
  assert.deepEqual([f.cities[city.id].culture, f.cities[city.id].cultureTiles], [21, 0]);
});

test("treasury: income minus building and unit upkeep; a shortfall comes out of science", () => {
  const six = [1, 2, 3, 4, 5, 6].map((k) => ({ owner: "p1", cell: k * 20 + 1, type: "warrior" })); // 6 units: 3 free, 3 paid
  const { s, city } = foundAt(C, gctx, six);
  const withB = patchCity(s, city.id, { buildings: ["monument", "granary", "shrine", "library"], queue: [{ kind: "unit", id: "warrior" }] });
  // income 3 (palace), upkeep 4 buildings + 3 units = 7: net -4
  const rich = endTurn(patchPlayer(withB, "p1", { gold: 10 }));
  assert.equal(rich.players[0].gold, 6);
  assert.equal(rich.players[0].science, 4); // pop 1 + palace 3, library floor(1/2) = 0
  const poor = endTurn(patchPlayer(withB, "p1", { gold: 1 })); // 1 + 3 - 7 = -3 -> gold 0, science 4 - 3 = 1
  assert.deepEqual([poor.players[0].gold, poor.players[0].science], [0, 1]);
  const broke = endTurn(patchPlayer(withB, "p1", { gold: 0 })); // shortfall 4 takes all the science, never below 0
  assert.deepEqual([broke.players[0].gold, broke.players[0].science], [0, 0]);
  const worse = endTurn(patchPlayer(patchCity(withB, city.id, { buildings: ["monument", "granary", "shrine", "library", "walls", "barracks", "watermill"] }), "p1", { gold: 0 }));
  assert.deepEqual([worse.players[0].gold, worse.players[0].science], [0, 0]);
  // the culture still counts in a poor turn
  assert.equal(broke.players[0].culture, 1 + 2 + 1);
});

test("fog: found and move refresh the mover's fog; the other power's fog is untouched", () => {
  const { s, ids } = game([{ owner: "p1", cell: C, type: "settler" }, { owner: "p2", cell: 5 * 20 + 5, type: "warrior" }], duo);
  const st = ok(applyAction(s, { type: "foundCity", unitId: ids[0] }, gctx));
  const f1 = decodeFog(st.fog.p1, 400);
  const seen = [...f1.keys()].filter((i) => f1[i] === 2);
  assert.deepEqual(seen, disk(G, C, 2)); // the city's hexes plus one ring, all open ground
  assert.equal(decodeFog(st.fog.p2, 400).every((v) => v === 0), true);
  // a warrior walks away: the old hexes turn to 1
  const w = addUnit(st, { owner: "p1", cell: 190, type: "warrior" });
  const mv = ok(applyAction(w.state, { type: "move", unitId: w.id, path: [190, 171] }, gctx));
  const f2 = decodeFog(mv.fog.p1, 400);
  assert.equal(f2[171], 2);
  assert.equal(f2[131], 2); // two hexes beyond the new position, open ground
  assert.ok(f2.every((v, i) => v >= f1[i] - 1));
  assert.equal(decodeFog(mv.fog.p2, 400).every((v) => v === 0), true);
});

test("fog: forest, hills and mountains block sight, unless the viewer stands on hills", () => {
  const T = makeTerrain(worldOf(400, { 211: { cover: COVER.MIXED } })); // forest east of 210; 212 lies behind it
  // fog is recomputed by move / foundCity / endTurn: use endTurn on a solo game
  const seenAfterTurn = (terrain, at) => {
    const { s } = game([{ owner: "p1", cell: at, type: "warrior" }]);
    const st = endTurn(s, ctxFor(terrain));
    const f = decodeFog(st.fog.p1, 400);
    return (cell) => f[cell] === 2;
  };
  const flatView = seenAfterTurn(T, C);
  assert.equal(flatView(211), true); // the forest itself is seen
  assert.equal(flatView(212), false); // behind the forest
  assert.equal(flatView(209), true);
  assert.equal(flatView(208), true); // open ground two hexes the other way
  const hillT = makeTerrain(worldOf(400, { 211: { cover: COVER.MIXED }, 210: { relief: 1 } }));
  const hillView = seenAfterTurn(hillT, C);
  assert.equal(hillView(212), true); // standing on hills
  const mtn = makeTerrain(worldOf(400, { 209: { relief: 3 }, 229: { relief: 1 } }));
  const m = seenAfterTurn(mtn, C);
  assert.equal(m(208), false);
  assert.equal(m(209), true);
});

test("blockers: units with moves left first (by id), then cities with an empty queue", () => {
  const { s, city, ids } = foundAt(C, gctx, [{ owner: "p1", cell: 190, type: "warrior" }, { owner: "p1", cell: 189, type: "scout" }]);
  assert.deepEqual(blockers(s, "p1"), [
    { kind: "unit", id: ids[1] }, { kind: "unit", id: ids[2] }, { kind: "city", id: city.id },
  ]);
  const queued = patchCity(s, city.id, { queue: [{ kind: "unit", id: "warrior" }] });
  const skipped = ok(applyAction(queued, { type: "skip", unitId: ids[1] }, gctx));
  assert.deepEqual(blockers(skipped, "p1"), [{ kind: "unit", id: ids[2] }]);
  assert.deepEqual(blockers(s, "nobody"), []);
});

test("replay reproduces a game with cities exactly", () => {
  const { s: initial, ids } = game([{ owner: "p1", cell: C, type: "settler" }, { owner: "p1", cell: 190, type: "warrior" }]);
  const actions = [{ type: "foundCity", unitId: ids[0] }, { type: "setQueue", cityId: 3, queue: [{ kind: "unit", id: "scout" }, { kind: "building", id: "monument" }] },
    { type: "workTile", cityId: 3, cell: 229, on: true }, ...Array(12).fill({ type: "endTurn" })];
  let live = initial;
  for (const a of actions) live = ok(applyAction(live, a, gctx), JSON.stringify(a));
  const rp = replay(initial, actions, gctx);
  assert.equal(rp.ok, true);
  assert.equal(serialize(rp.state), serialize(live));
  assert.ok(Object.keys(live.cities).length === 1 && unitsOf(live, "scout").length === 1);
});
