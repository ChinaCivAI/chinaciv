import { test } from "node:test";
import assert from "node:assert/strict";
import { seedFrom, next, int, pick } from "./rng.js";

function seq(seed, n) {
  let s = seedFrom(seed); const out = [];
  for (let k = 0; k < n; k++) { const r = next(s); out.push(r.value); s = r.state; }
  return out;
}

test("state is a single unsigned 32-bit integer", () => {
  for (const seed of [0, 1, 42, "abc", "", -5, 2 ** 40]) {
    const s = seedFrom(seed);
    assert.ok(Number.isInteger(s) && s >= 0 && s <= 0xffffffff);
    const r = next(s);
    assert.ok(Number.isInteger(r.state) && r.state >= 0 && r.state <= 0xffffffff);
    assert.ok(r.value >= 0 && r.value < 1);
  }
});

test("same seed gives the same sequence; string and number seeds both work", () => {
  assert.deepEqual(seq(7, 50), seq(7, 50));
  assert.deepEqual(seq("china", 50), seq("china", 50));
});

test("different seeds differ", () => {
  assert.notDeepEqual(seq(1, 10), seq(2, 10));
  assert.notDeepEqual(seq("a", 10), seq("b", 10));
});

test("next does not depend on hidden state: resuming from a saved state continues the sequence", () => {
  const full = seq(9, 20);
  let s = seedFrom(9);
  for (let k = 0; k < 10; k++) s = next(s).state;
  const saved = JSON.parse(JSON.stringify(s));
  const rest = []; let t = saved;
  for (let k = 0; k < 10; k++) { const r = next(t); rest.push(r.value); t = r.state; }
  assert.deepEqual(rest, full.slice(10));
});

test("int stays in range over 10,000 draws and is roughly uniform", () => {
  let s = seedFrom("uniform"); const n = 10; const counts = new Array(n).fill(0);
  for (let k = 0; k < 10000; k++) {
    const r = int(s, n); s = r.state;
    assert.ok(Number.isInteger(r.value) && r.value >= 0 && r.value < n);
    counts[r.value]++;
  }
  for (const c of counts) assert.ok(c > 800 && c < 1200, `bucket ${c}`);
  assert.equal(int(s, 1).value, 0);
});

test("pick returns an element and advances state", () => {
  const arr = ["a", "b", "c"];
  let s = seedFrom(3); const seen = new Set();
  for (let k = 0; k < 200; k++) { const r = pick(s, arr); assert.ok(arr.includes(r.value)); seen.add(r.value); s = r.state; }
  assert.equal(seen.size, 3);
  assert.deepEqual(arr, ["a", "b", "c"]);
});
