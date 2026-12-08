import { test } from "node:test";
import assert from "node:assert/strict";
import { makeGrid } from "../hex.js";
import { distance, neighbours } from "./hexmath.js";
import { reachable, findPath } from "./path.js";

const g = makeGrid({ radius: 25, cols: 10, rows: 8 });
const big = makeGrid({ radius: 25, cols: 122, rows: 120 });
const one = () => 1;

test("findPath: straight line on uniform cost", () => {
  const p = findPath(g, 0, 9, one);
  assert.equal(p.cost, 9);
  assert.deepEqual(p.cells, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]);
});

test("findPath: start equals goal", () => {
  assert.deepEqual(findPath(g, 5, 5, one), { cells: [5], cost: 0 });
});

test("findPath: routes around a wall and every step is adjacent", () => {
  const wall = new Set();
  for (let r = 0; r < 7; r++) wall.add(r * 10 + 5); // column 5, rows 0..6; gap on row 7
  const cost = (_, to) => (wall.has(to) ? Infinity : 1);
  const p = findPath(g, 3, 8, cost);
  assert.ok(p);
  for (const c of p.cells) assert.ok(!wall.has(c));
  for (let k = 1; k < p.cells.length; k++) assert.equal(distance(g, p.cells[k - 1], p.cells[k]), 1);
  assert.ok(p.cost > distance(g, 3, 8));
  assert.equal(p.cells[0], 3);
  assert.equal(p.cells.at(-1), 8);
});

test("findPath: unreachable, blocked goal and maxCost give null", () => {
  const wall = (_, to) => (to % 10 === 5 ? Infinity : 1);
  assert.equal(findPath(g, 3, 8, wall), null);
  assert.equal(findPath(g, 0, 9, one, { blocked: (c) => c === 9 }), null);
  assert.equal(findPath(g, 0, 9, one, { maxCost: 8 }), null);
  assert.ok(findPath(g, 0, 9, one, { maxCost: 9 }));
});

test("findPath: opts.blocked excludes cells", () => {
  const p = findPath(g, 0, 2, one, { blocked: (c) => c === 1 });
  assert.ok(p && !p.cells.includes(1));
});

test("findPath: minCost heuristic scaling still finds optimal on cost-2 grid", () => {
  const p = findPath(g, 0, 9, () => 2, { minCost: 2 });
  assert.equal(p.cost, 18);
});

test("findPath: deterministic, ties go to lower cell index", () => {
  const a = findPath(g, 0, 8 * 10 - 1, one);
  const b = findPath(g, 0, 8 * 10 - 1, one);
  assert.deepEqual(a, b);
  assert.equal(a.cost, distance(g, 0, 79));
});

test("reachable: uniform cost budget gives the disk and costs", () => {
  const centre = 3 * 10 + 4;
  const m = reachable(g, centre, 2, one);
  assert.equal(m.get(centre).cost, 0);
  assert.equal(m.get(centre).prev, -1);
  for (const [c, { cost, prev }] of m) {
    assert.equal(cost, distance(g, centre, c));
    assert.ok(cost <= 2);
    if (c !== centre) assert.ok(neighbours(g, c).includes(prev));
  }
  assert.equal(m.size, 19);
});

test("reachable: lastStepFree on and off", () => {
  const cost = (_, to) => (to === 1 ? 3 : 1);
  const on = reachable(g, 0, 2, cost);
  assert.equal(on.get(1).cost, 2); // capped at budget
  const off = reachable(g, 0, 2, cost, { lastStepFree: false });
  assert.equal(off.has(1), false);
  // with lastStepFree, nothing is reached beyond the capped tile
  assert.equal(on.has(2) && on.get(2).prev === 1, false);
  // zero budget: only the start
  assert.equal(reachable(g, 0, 0, one).size, 1);
});

test("reachable: Infinity and blocked are excluded", () => {
  const m = reachable(g, 0, 5, (_, to) => (to === 1 ? Infinity : 1), { blocked: (c) => c === 10 });
  assert.equal(m.has(1), false);
  assert.equal(m.has(10), false);
});

test("reachable: deterministic (same Map contents and order)", () => {
  const a = [...reachable(g, 22, 4, one)];
  const b = [...reachable(g, 22, 4, one)];
  assert.deepEqual(a, b);
});

test("122x120 uniform-cost corner-to-corner completes in under 200 ms", () => {
  const t0 = performance.now();
  const p = findPath(big, 0, big.size - 1, one);
  const ms = performance.now() - t0;
  assert.ok(p);
  assert.equal(p.cost, distance(big, 0, big.size - 1));
  assert.ok(ms < 200, `took ${ms} ms`);
});
