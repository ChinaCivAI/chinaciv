import { test } from "node:test";
import assert from "node:assert/strict";
import { makeGrid } from "../hex.js";
import { disk, line } from "./hexmath.js";
import { visibleFrom, refreshFog, encodeFog, decodeFog } from "./sight.js";

const g = makeGrid({ radius: 25, cols: 20, rows: 20 });
const centre = 10 * 20 + 10;
const none = () => false;

test("no blockers: sees the whole disk, ascending, including itself", () => {
  const v = visibleFrom(g, centre, 3, none);
  assert.deepEqual(v, disk(g, centre, 3));
  assert.ok(v.includes(centre));
});

test("range 0 sees only its own cell", () => {
  assert.deepEqual(visibleFrom(g, centre, 0, none), [centre]);
});

test("a blocker hides what is behind it but is itself visible", () => {
  const wall = centre + 1; // directly east
  const v = visibleFrom(g, centre, 4, (c) => c === wall);
  assert.ok(v.includes(wall));
  assert.ok(!v.includes(centre + 2));
  assert.ok(!v.includes(centre + 3));
  assert.ok(v.includes(centre - 1));
});

test("rule: nothing strictly between viewer and target blocks", () => {
  const blocks = (c) => c % 7 === 0 && c !== centre;
  const v = new Set(visibleFrom(g, centre, 5, blocks));
  for (const t of disk(g, centre, 5)) {
    const mid = line(g, centre, t).slice(1, -1);
    assert.equal(v.has(t), !mid.some(blocks));
  }
});

test("a blocker on the viewer's own cell does not blind it", () => {
  const v = visibleFrom(g, centre, 2, (c) => c === centre);
  assert.deepEqual(v, disk(g, centre, 2));
});

test("fog: 0 never, 1 seen before, 2 visible now; refreshFog is pure", () => {
  const fog = new Uint8Array(g.cols * g.rows);
  const f1 = refreshFog(fog, [1, 2, 3]);
  assert.deepEqual([...f1.slice(0, 5)], [0, 2, 2, 2, 0]);
  assert.equal(fog[1], 0);
  const f2 = refreshFog(f1, [3, 4]);
  assert.deepEqual([...f2.slice(0, 6)], [0, 1, 1, 2, 2, 0]);
  assert.ok(f2 !== f1);
});

test("encodeFog/decodeFog round-trip and stay small for mostly-zero arrays", () => {
  const size = 122 * 120;
  const fog = new Uint8Array(size);
  for (const c of [5, 6, 7, 500, 501, 9000]) fog[c] = 2;
  for (const c of [8, 9, 10]) fog[c] = 1;
  const s = encodeFog(fog);
  assert.equal(typeof s, "string");
  assert.ok(s.length < 200, `length ${s.length}`);
  assert.deepEqual(decodeFog(s, size), fog);
  assert.deepEqual(decodeFog(encodeFog(new Uint8Array(0)), 0), new Uint8Array(0));
  const all = new Uint8Array(size);
  assert.deepEqual(decodeFog(encodeFog(all), size), all);
  const noise = new Uint8Array(100).map((_, i) => i % 3);
  assert.deepEqual(decodeFog(encodeFog(noise), 100), noise);
});

test("decodeFog rejects a wrong size or malformed text", () => {
  assert.throws(() => decodeFog(encodeFog(new Uint8Array(10)), 11));
  assert.throws(() => decodeFog("garbage", 10));
});
