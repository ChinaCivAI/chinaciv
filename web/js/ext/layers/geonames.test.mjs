// Unit tests for the island and sea name placement (no canvas): candidate spots and the first clear one.
// Run: node --test civ/web/js/ext/layers/geonames.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { candidates, pickSpot } from "./geonames.js";

test("an island label goes below its hex first, then right, left and above, then the same further out", () => {
  const c = candidates("island", 100, 100, 40, 14, 10);
  assert.equal(c.length, 8);
  assert.deepEqual(c[5], [124, 93, 164, 107]);
  assert.deepEqual(c[0], [80, 110, 120, 124]);
  assert.deepEqual(c[1], [110, 93, 150, 107]);
  assert.deepEqual(c[2], [50, 93, 90, 107]);
  assert.deepEqual(c[3], [80, 76, 120, 90]);
});

test("a sea label is centred on its point, else nudged sideways first", () => {
  const c = candidates("sea", 100, 100, 40, 20, 10);
  assert.deepEqual(c[0], [80, 90, 120, 110]);
  assert.deepEqual(c[1], [104, 90, 144, 110]);
});

test("the first spot clear of banners wins; none clear means no label", () => {
  const c = candidates("island", 100, 100, 40, 14, 10);
  const banner = [70, 108, 130, 130]; // covers the spot below
  assert.deepEqual(pickSpot(c, [banner]), c[1]);
  assert.equal(pickSpot(c, [[0, 0, 300, 300]]), null);
  assert.deepEqual(pickSpot(c, []), c[0]);
});
