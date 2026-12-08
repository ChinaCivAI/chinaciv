import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { makeGrid } from "../hex.js";
import { COVER } from "../terrain.js";
import { distance } from "./hexmath.js";
import { findPath } from "./path.js";
import { makeTerrain, landCost } from "./terrain.js";

// tiny world: index -> {owner, water, relief, cover}
function world(cells) {
  return {
    owner: cells.map((c) => c.owner ?? 0), water: cells.map((c) => c.water ?? 0),
    relief: cells.map((c) => c.relief ?? 0), cover: cells.map((c) => c.cover ?? 0),
  };
}

test("local cover ids match civ/web/js/terrain.js", () => {
  const src = readFileSync(new URL("terrain.js", import.meta.url), "utf8");
  for (const k of ["DECIDUOUS", "EVERGREEN", "MIXED", "SCRUB", "GRASS", "PASTURE", "CROP", "WETLAND", "URBAN", "BARREN", "ICE"]) {
    assert.match(src, new RegExp(`${k}: ${COVER[k]}\\b`), k);
  }
  assert.doesNotMatch(src, /PROVISIONAL_LAND_COST/);
});

test("makeTerrain reads the arrays", () => {
  const t = makeTerrain(world([
    { owner: 3 }, { owner: -1, water: 1 }, { owner: -2 }, { owner: 5, water: 3 }, { owner: 2, relief: 2, cover: COVER.EVERGREEN },
  ]));
  assert.deepEqual([0, 1, 2, 3, 4].map(t.isLand), [true, false, true, false, true]);
  assert.deepEqual([0, 1, 2, 3, 4].map(t.isWater), [false, true, false, true, false]);
  assert.deepEqual([0, 1, 2, 3, 4].map(t.inChina), [true, false, false, true, true]);
  assert.equal(t.relief(4), 2);
  assert.equal(t.cover(4), COVER.EVERGREEN);
});

// [description, cell, expected kind, in play, move cost]
const KINDS = [
  ["foreign beats everything", { owner: -2, relief: 3, cover: COVER.CROP }, "foreign", false, Infinity],
  ["ocean", { owner: -1, water: 1 }, "ocean", false, Infinity],
  ["coast", { owner: -1, water: 2 }, "coast", false, Infinity],
  ["lake", { owner: 4, water: 3 }, "lake", false, Infinity],
  ["peaks", { relief: 3 }, "mountain", false, Infinity],
  ["peaks under forest are still mountain", { relief: 3, cover: COVER.MIXED }, "mountain", false, Infinity],
  ["flat deciduous forest", { cover: COVER.DECIDUOUS }, "forest", true, 2],
  ["flat evergreen forest", { cover: COVER.EVERGREEN }, "forest", true, 2],
  ["hills under forest are forest", { relief: 1, cover: COVER.MIXED }, "forest", true, 2],
  ["relief 2 under forest is forest", { relief: 2, cover: COVER.EVERGREEN }, "forest", true, 2],
  ["relief 1 bare", { relief: 1, cover: COVER.CROP }, "hills", true, 2],
  ["relief 2 bare plays as hills", { relief: 2, cover: COVER.BARREN }, "hills", true, 2],
  ["cropland", { cover: COVER.CROP }, "grassland", true, 1],
  ["grass", { cover: COVER.GRASS }, "plains", true, 1],
  ["pasture", { cover: COVER.PASTURE }, "plains", true, 1],
  ["scrub", { cover: COVER.SCRUB }, "plains", true, 1],
  ["urban", { cover: COVER.URBAN }, "plains", true, 1],
  ["barren", { cover: COVER.BARREN }, "desert", true, 1],
  ["ice", { cover: COVER.ICE }, "snow", true, 1],
  ["wetland", { cover: COVER.WETLAND }, "marsh", true, 2],
  ["unknown cover on flat land", { cover: COVER.NONE }, "plains", true, 1],
  ["a cover id nobody defined", { cover: 99 }, "plains", true, 1],
];

test("kind, inPlay and landCost follow the design table", () => {
  for (const [what, cell, kind, play, cost] of KINDS) {
    const t = makeTerrain(world([{}, cell]));
    assert.equal(t.kind(1), kind, what);
    assert.equal(t.inPlay(1), play, what);
    assert.equal(landCost(t)(0, 1), cost, what);
  }
});

test("blocksSight: hills, mountain and forest only", () => {
  const t = makeTerrain(world(KINDS.map((k) => k[1])));
  KINDS.forEach(([what, , kind], i) => assert.equal(t.blocksSight(i), ["hills", "mountain", "forest"].includes(kind), what));
});

test("workable: land in play, coast and lake that touch China land", () => {
  // 5 x 2 grid. Row 0: cols 0..4 = 0..4. Row 1 (odd): cols 0..4 = 5..9.
  const grid = makeGrid({ radius: 25, cols: 5, rows: 2 });
  const cells = [
    { owner: 1 }, // 0 land
    { owner: -1, water: 2 }, // 1 coast beside land 0
    { owner: -1, water: 2 }, // 2 coast beside coast only (neighbours: 1, 3, 6, 7)
    { owner: -1, water: 1 }, // 3 ocean
    { owner: -1, water: 1 }, // 4 ocean
    { owner: 1, relief: 3 }, // 5 mountain (below 0)
    { owner: -1, water: 2 }, // 6 coast below 1/2: neighbours include 5 (mountain, China land), 1, 2, 7
    { owner: -1, water: 2 }, // 7 coast
    { owner: -1, water: 1 }, // 8
    { owner: -2 }, // 9 foreign land
  ];
  const t = makeTerrain(world(cells));
  assert.equal(t.workable(0, grid), true);
  assert.equal(t.workable(1, grid), true); // touches land 0
  assert.equal(t.workable(2, grid), false); // coast whose neighbours are coast, ocean and the like: no China land
  assert.equal(t.workable(3, grid), false); // ocean
  assert.equal(t.workable(5, grid), false); // mountain
  assert.equal(t.workable(9, grid), false); // foreign
  // a lake that carries a province owner is workable without looking at neighbours
  const t2 = makeTerrain(world([{ owner: 3, water: 3 }, { owner: -1, water: 3 }]));
  assert.equal(t2.workable(0, grid), true);
  assert.equal(t2.workable(1, grid), false);
});

function realWorld() {
  const dir = new URL("../../data/", import.meta.url);
  const w = JSON.parse(readFileSync(new URL("world.json", dir), "utf8"));
  const cities = JSON.parse(readFileSync(new URL("cities.json", dir), "utf8"));
  return { w, cities };
}

test("integration: 北京 to 上海 on the real map", () => {
  const { w, cities } = realWorld();
  const find = (name) => {
    const c = cities.find((x) => x.name_zh === name);
    assert.ok(c, `city not found in cities.json: ${name}`);
    return c.cell;
  };
  const bj = find("北京"), sh = find("上海");
  const grid = makeGrid(w.grid);
  const t = makeTerrain(w);
  assert.ok(t.isLand(bj) && t.isLand(sh), "both cities must sit on land");
  const p = findPath(grid, bj, sh, landCost(t));
  assert.ok(p, "a land path must exist from 北京 to 上海");
  assert.ok(p.cost >= distance(grid, bj, sh));
  assert.ok(p.cells.every((c) => t.isLand(c)));
});

test("no path crosses a foreign or mountain hex (real map and a hand-made wall)", () => {
  const { w, cities } = realWorld();
  const grid = makeGrid(w.grid);
  const t = makeTerrain(w);
  const bj = cities.find((x) => x.name_zh === "北京").cell, sh = cities.find((x) => x.name_zh === "上海").cell;
  const p = findPath(grid, bj, sh, landCost(t));
  assert.ok(p.cells.slice(1).every((c) => t.inPlay(c) && t.kind(c) !== "foreign" && t.kind(c) !== "mountain"));
  // 5x1 strip: a mountain at col 2 and foreign land at col 3 cut the strip
  const g = makeGrid({ radius: 25, cols: 5, rows: 1 });
  const strip = makeTerrain(world([{}, {}, { relief: 3 }, { owner: -2 }, {}]));
  assert.equal(findPath(g, 0, 4, landCost(strip)), null);
  assert.equal(findPath(g, 0, 1, landCost(strip)).cost, 1);
});
