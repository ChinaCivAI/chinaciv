import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { makeGrid } from "../hex.js";
import { toCube, fromCube, distance, neighbours, directionTo, ring, disk, line } from "./hexmath.js";

const mk = (cols, rows) => makeGrid({ radius: 25, cols, rows });
const small = mk(7, 6);
const big = mk(122, 120);

test("cube round trip and s = -q-r", () => {
  for (const g of [small, big]) {
    for (let i = 0; i < g.size; i++) {
      const c = toCube(g, i);
      assert.equal(c.q + c.r + c.s, 0);
      assert.equal(fromCube(g, c), i);
    }
  }
  assert.equal(fromCube(small, { q: -50, r: 0 }), -1);
  assert.equal(fromCube(small, { q: 0, r: 99 }), -1);
  assert.equal(fromCube(small, { q: 0, r: -1 }), -1);
});

test("neighbours agree with makeGrid().neighbour (7x6 and 122x120)", () => {
  for (const g of [small, big]) {
    for (let i = 0; i < g.size; i++) {
      const expected = [];
      for (let d = 0; d < 6; d++) { const n = g.neighbour(i, d); if (n >= 0) expected.push(n); }
      assert.deepEqual(neighbours(g, i), expected);
      for (let d = 0; d < 6; d++) {
        const n = g.neighbour(i, d);
        if (n >= 0) assert.equal(directionTo(g, i, n), d);
      }
    }
  }
});

test("directionTo is -1 for non-adjacent and for same cell", () => {
  assert.equal(directionTo(small, 0, 0), -1);
  assert.equal(directionTo(small, 0, 20), -1);
});

test("distance is symmetric, 0 on self, 1 exactly for neighbours", () => {
  const g = small;
  for (let a = 0; a < g.size; a++) {
    assert.equal(distance(g, a, a), 0);
    const ns = new Set(neighbours(g, a));
    for (let b = 0; b < g.size; b++) {
      assert.equal(distance(g, a, b), distance(g, b, a));
      assert.equal(distance(g, a, b) === 1, ns.has(b));
    }
  }
  // spot checks on the big grid
  assert.equal(distance(big, 0, 121), 121);
  assert.equal(distance(big, 0, 2 * 122), 2);
});

test("ring has 6r cells away from edges, all at distance r", () => {
  const centre = 60 * 122 + 60;
  for (let r = 1; r <= 8; r++) {
    const cells = ring(big, centre, r);
    assert.equal(cells.length, 6 * r);
    assert.equal(new Set(cells).size, 6 * r);
    for (const c of cells) assert.equal(distance(big, centre, c), r);
  }
  assert.deepEqual(ring(big, centre, 0), [centre]);
});

test("disk includes the centre, is ascending, and has 3r(r+1)+1 cells away from edges", () => {
  const centre = 60 * 122 + 61;
  for (let r = 0; r <= 8; r++) {
    const cells = disk(big, centre, r);
    assert.equal(cells.length, 3 * r * (r + 1) + 1);
    assert.ok(cells.includes(centre));
    for (let k = 1; k < cells.length; k++) assert.ok(cells[k] > cells[k - 1]);
  }
});

test("ring and disk drop off-grid cells", () => {
  const d = disk(small, 0, 2);
  for (const c of d) assert.ok(c >= 0 && c < small.size);
  assert.ok(d.length < 19);
  const r = ring(small, 0, 2);
  assert.ok(r.length < 12);
  for (const c of r) assert.equal(distance(small, 0, c), 2);
});

test("line: endpoints, adjacency, length = distance + 1, deterministic", () => {
  const g = big;
  const pairs = [[0, 121], [0, g.size - 1], [5000, 9000], [123, 124], [777, 777], [14000, 100], [60 * 122 + 3, 61 * 122 + 100]];
  for (const [a, b] of pairs) {
    const l = line(g, a, b);
    assert.equal(l[0], a);
    assert.equal(l[l.length - 1], b);
    assert.equal(l.length, distance(g, a, b) + 1);
    for (let k = 1; k < l.length; k++) assert.equal(distance(g, l[k - 1], l[k]), 1);
    assert.deepEqual(line(g, a, b), l);
  }
});

test("golden fixtures: neighbours and centres (hex_cases.json)", () => {
  const url = new URL("../../../tests/fixtures/hex_cases.json", import.meta.url);
  const f = JSON.parse(readFileSync(url, "utf8"));
  const g = makeGrid(f.grid);
  for (const { cell, neighbours: expected } of f.neighbours) {
    assert.deepEqual([...neighbours(g, cell)].sort((x, y) => x - y), [...expected].sort((x, y) => x - y));
  }
});
