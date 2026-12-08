// City flag value: follows the active city lens, falls back to population. Run: node --test civ/web/js/render/banners.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { flagValue } from "./banners.js";

const income = { fill: "city", format: "cny", unit: "元", exact: true, city_values: [81752, null, 40000] };
const forest = { fill: "city", format: "pct", unit: "占陆地比例", city_values: [0.42, 0.1, 0.2] };

test("a city lens gives the flag its own value for that city, without the unit", () => {
  assert.equal(flagValue(forest, 0), "42%");
  assert.equal(flagValue(income, 0), "8.175 万元");
});

test("no lens, a hex lens, a missing figure or an unknown city falls back to population (null)", () => {
  assert.equal(flagValue(null, 0), null);
  assert.equal(flagValue({ fill: "hex", format: "pct", values: [1] }, 0), null);
  assert.equal(flagValue(income, 1), "—"); // no figure: a dash, never the population
  assert.equal(flagValue(income, -1), null);
  assert.equal(flagValue(income, 9), "—");
});
