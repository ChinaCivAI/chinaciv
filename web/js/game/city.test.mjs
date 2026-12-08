import { test } from "node:test";
import assert from "node:assert/strict";
import { makeGrid } from "../hex.js";
import { COVER } from "../terrain.js";
import { distance, disk } from "./hexmath.js";
import { createGame } from "./state.js";
import { makeTerrain } from "./terrain.js";
import {
  growthBox, borderCost, buyCost, canFound, ownerOf, workableTiles, assignCitizens, cityYields, nextBorderTile,
} from "./city.js";

const grid = makeGrid({ radius: 25, cols: 20, rows: 20 });
const players = [{ id: "p1", kind: "human", name: "A" }, { id: "p2", kind: "ai", name: "B" }];
// all cropland (2/0/0) unless overridden: cells = {index: {owner, water, relief, cover}}
function mkTerrain(over = {}) {
  const n = grid.cols * grid.rows;
  const w = { owner: Array(n).fill(0), water: Array(n).fill(0), relief: Array(n).fill(0), cover: Array(n).fill(COVER.CROP) };
  for (const [i, c] of Object.entries(over)) for (const [k, v] of Object.entries(c)) w[k][i] = v;
  return makeTerrain(w);
}
const mkState = () => createGame({ seed: 1, grid, players });
function city(id, owner, cell, extra = {}) {
  return {
    id, owner, cell, name: "c" + id, capital: false, pop: 1, food: 0, production: 0, queue: [], buildings: [],
    tiles: [cell, ...disk(grid, cell, 1).filter((c) => c !== cell)].sort((a, b) => a - b), worked: [], locked: [],
    culture: 0, cultureTiles: 0, hp: 200, ...extra,
  };
}
const withCities = (...cs) => { const s = mkState(); for (const c of cs) s.cities[c.id] = c; return s; };
const C = 210; // col 10, row 10

test("growthBox: 15 + 6(n-1) + floor((n-1)^1.8)", () => {
  // The spec and the research list 39 for size 4 and 47 for size 5; the formula gives 40 and 51 (3^1.8 = 7.2, 4^1.8 = 12.1).
  assert.deepEqual([1, 2, 3, 4, 5, 6].map(growthBox), [15, 22, 30, 40, 51, 63]);
});

test("borderCost: 15 + floor((8L)^1.1)", () => {
  assert.deepEqual([0, 1, 2, 3].map(borderCost), [15, 24, 36, 47]);
});

test("buyCost: floor((30 r)^0.75), x1.25 for buildings, rounded down to 10", () => {
  assert.equal(buyCost(100, "building"), 500);
  assert.equal(buyCost(75, "building"), 400);
  assert.equal(buyCost(60, "building"), 340);
  assert.equal(buyCost(40, "unit"), 200); // 1200^0.75 = 204.0
  assert.equal(buyCost(106, "unit"), 420); // 3180^0.75 = 423.5
  assert.equal(buyCost(0, "unit"), 0);
  assert.equal(buyCost(-5, "building"), 0);
});

test("canFound: terrain, distance and ownership", () => {
  const t = mkTerrain({ 211: { relief: 3 }, 100: { owner: -1, water: 1 }, 101: { owner: -2 } });
  const s = withCities(city(1, "p1", C));
  assert.equal(canFound(mkState(), t, grid, 211).ok, false); // mountain
  assert.equal(canFound(mkState(), t, grid, 100).ok, false); // ocean
  assert.equal(canFound(mkState(), t, grid, 101).ok, false); // foreign
  assert.equal(canFound(mkState(), t, grid, 5).ok, true);
  // distance: 3 away fails, 4 away works
  const near = disk(grid, C, 4).filter((c) => distance(grid, C, c) === 3)[0];
  const far = disk(grid, C, 4).filter((c) => distance(grid, C, c) === 4)[0];
  const r3 = canFound(s, t, grid, near);
  assert.equal(r3.ok, false);
  assert.match(r3.error, /3|distance|close/i);
  assert.equal(canFound(s, t, grid, far).ok, true);
  assert.equal(canFound(s, t, grid, C).ok, false);
  // a hex that another power's city owns, even though it is far from the centre
  const s2 = withCities(city(1, "p2", C, { tiles: [C, 19 * 20 + 19] }));
  const r = canFound(s2, t, grid, 19 * 20 + 19);
  assert.equal(r.ok, false);
  assert.match(r.error, /own/i);
});

test("ownerOf: the city id that holds the hex, else null", () => {
  const s = withCities(city(1, "p1", C), city(2, "p2", 6 * 20 + 3));
  assert.equal(ownerOf(s, C), 1);
  assert.equal(ownerOf(s, C + 1), 1);
  assert.equal(ownerOf(s, 6 * 20 + 3), 2);
  assert.equal(ownerOf(s, 0), null);
});

test("workableTiles: owned, within 3, workable, not the centre, not worked elsewhere", () => {
  const t = mkTerrain({ 211: { relief: 3 } }); // mountain E of the centre
  const c1 = city(1, "p1", C, { tiles: [...disk(grid, C, 3)].sort((a, b) => a - b), worked: [189] });
  const other = city(2, "p2", 6 * 20 + 3, { worked: [190] });
  const s = withCities(c1, other);
  const w = workableTiles(s, t, grid, c1);
  assert.ok(!w.includes(C));
  assert.ok(!w.includes(211)); // mountain
  assert.ok(!w.includes(190)); // another city's worker
  assert.ok(w.includes(189)); // its own worked tile is still available to it
  assert.deepEqual(w, [...w].sort((a, b) => a - b));
  assert.ok(w.every((c) => distance(grid, C, c) <= 3));
  // a tile it owns beyond 3 rings is not workable by it
  const c2 = city(1, "p1", C, { tiles: [C, 15 * 20 + 10] });
  assert.deepEqual(workableTiles(withCities(c2), t, grid, c2), []);
});

test("assignCitizens: highest food, then production, then gold, then lower index", () => {
  // ring of the six neighbours: 189 NW and 190 NE grass; 209 W forest; 229 SW hills; 230 SE lake; 211 E plains
  const t = mkTerrain({ 209: { cover: COVER.EVERGREEN }, 229: { relief: 1 }, 230: { owner: 0, water: 3 }, 211: { cover: COVER.GRASS } });
  const c = city(1, "p1", C, { pop: 3 });
  const s = withCities(c);
  // food 2: 189, 190, 230(+1 gold); food 1: 209 (1p), 211 (1p); food 0: 229 (2p)
  assert.deepEqual(assignCitizens(s, t, grid, { ...c, pop: 1 }), [230]);
  assert.deepEqual(assignCitizens(s, t, grid, { ...c, pop: 2 }), [189, 230]);
  assert.deepEqual(assignCitizens(s, t, grid, c), [189, 190, 230]);
  assert.deepEqual(assignCitizens(s, t, grid, { ...c, pop: 4 }), [189, 190, 209, 230]); // 209 before 211: lower index
  assert.deepEqual(assignCitizens(s, t, grid, { ...c, pop: 6 }), [189, 190, 209, 211, 229, 230]);
  assert.deepEqual(assignCitizens(s, t, grid, { ...c, pop: 9 }), [189, 190, 209, 211, 229, 230]); // fewer tiles than citizens
});

test("assignCitizens: locked tiles stay, invalid locks are ignored, extra locks are cut to pop", () => {
  const t = mkTerrain({ 229: { relief: 1 }, 211: { relief: 3 } });
  const c = city(1, "p1", C, { pop: 2, locked: [229] });
  const s = withCities(c);
  assert.deepEqual(assignCitizens(s, t, grid, c), [189, 229]); // 229 hills kept, then the best free tile
  const bad = { ...c, locked: [211, 229, 5] }; // a mountain and a tile it does not own
  assert.deepEqual(assignCitizens(s, t, grid, bad), [189, 229]);
  const many = { ...c, pop: 1, locked: [229, 230] };
  assert.deepEqual(assignCitizens(s, t, grid, many), [230]); // both valid, one citizen: the better tile wins
});

test("cityYields: centre, worked tiles, palace, buildings, gold percent after flat bonuses", () => {
  const t = mkTerrain({ 189: { cover: COVER.GRASS }, 190: { owner: 0, water: 3 } });
  const c = city(1, "p1", C, { pop: 2, worked: [189, 190], capital: true, buildings: ["monument", "library", "market", "granary", "watermill"] });
  const y = cityYields(withCities(c), t, grid, c);
  // food: centre 2 + plains 1 + lake 2 + granary 2 = 7 ; eaten 4
  // production: centre 1 + plains 1 + palace 3 + watermill 2 = 7
  // gold: lake 1 + palace 3 + market flat 2 = 6, +25% -> floor(7.5) = 7
  // science: pop 2 + palace 3 + library floor(2/2)=1 = 6 ; culture: palace 1 + monument 2 = 3
  assert.deepEqual(y, { food: 7, production: 7, gold: 7, science: 6, culture: 3, foodEaten: 4, foodSurplus: 3 });
  const plain = city(2, "p1", C, { pop: 3, worked: [] });
  const y2 = cityYields(withCities(plain), t, grid, plain);
  assert.deepEqual(y2, { food: 2, production: 1, gold: 0, science: 3, culture: 0, foodEaten: 6, foodSurplus: -4 });
  const odd = city(3, "p1", C, { pop: 3, buildings: ["library"] });
  assert.equal(cityYields(withCities(odd), t, grid, odd).science, 4); // 3 + floor(3/2)
});

test("nextBorderTile: best yield, then nearer, then lower index; none when nothing qualifies", () => {
  // the ring-2 cell 170 is a lake (food 2, gold 1 = total 3); every other free hex is grass (total 2)
  const t = mkTerrain({ 170: { owner: 0, water: 3 }, 188: { cover: COVER.GRASS } });
  const c = city(1, "p1", C);
  const s = withCities(c);
  assert.equal(nextBorderTile(s, t, grid, c), 170);
  // without the lake: all total 2 (grass 2, plains 1+1): the lowest index at distance 2 next to the border
  const t2 = mkTerrain({});
  const got = nextBorderTile(s, t2, grid, c);
  assert.equal(distance(grid, C, got), 2);
  const ring2 = disk(grid, C, 2).filter((x) => distance(grid, C, x) === 2);
  assert.equal(got, Math.min(...ring2));
  // a hex that only touches the border from outside 3 rings is never chosen; with everything owned there is none
  const all = city(1, "p1", C, { tiles: disk(grid, C, 3) });
  assert.equal(nextBorderTile(withCities(all), t2, grid, all), null);
  // another city's hexes are skipped
  const sorted2 = [...ring2].sort((a, b) => a - b);
  const other = city(2, "p2", 10 * 20 + 14, { tiles: sorted2.slice(0, 3) });
  assert.equal(nextBorderTile(withCities(c, other), t2, grid, c), sorted2[3]);
});
