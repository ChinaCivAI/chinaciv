// populationRank: census cities only, ties share the smaller rank, the denominator comes from the data.
// Run: node --test "web/js/**/*.test.mjs"
import test from "node:test";
import assert from "node:assert/strict";
import { populationRank, censusCount, isCensusCity, censusCohortText } from "./populationRank.js";

const census = (id, population, states = ["A"]) => ({ id, population, population_source: "census2020", states });
const estimate = (id, population) => ({ id, population, population_source: "natural_earth", states: ["A"] });
const missing = (id) => ({ id, population: null, population_source: null, states: ["A"] });

test("a census city is ranked among census cities only; estimates and gaps do not count", () => {
  const list = [census("a", 900), census("b", 500), census("c", 100), estimate("e", 5000), missing("m")];
  assert.deepEqual(populationRank(list[1], list), { rank: 2, of: 3, year: 2020, source: "census2020", reason: null });
  assert.equal(populationRank(list[0], list).rank, 1); // the 5000 estimate does not outrank it
  assert.equal(censusCount(list), 3);
});

test("an estimate or a missing figure gets no rank and a reason, never 0", () => {
  const list = [census("a", 900), estimate("e", 5000), missing("m")];
  assert.deepEqual(populationRank(list[1], list), { rank: null, of: null, year: 2020, source: "natural_earth", reason: "estimate" });
  assert.deepEqual(populationRank(list[2], list), { rank: null, of: null, year: 2020, source: null, reason: "missing" });
  assert.equal(isCensusCity(list[2]), false);
});

test("ties share the smaller rank (1 + the number strictly greater)", () => {
  const list = [census("a", 900), census("b", 500), census("c", 500), census("d", 100)];
  assert.deepEqual(list.map((c) => populationRank(c, list).rank), [1, 2, 2, 4]);
});

test("the denominator follows the data, not a constant", () => {
  const base = [census("a", 3), census("b", 2)];
  assert.equal(populationRank(base[0], base).of, 2);
  const more = [...base, census("c", 1), census("d", 4), estimate("e", 9)];
  assert.equal(populationRank(more[0], more).of, 4);
  assert.equal(populationRank(more[0], more).rank, 2);
  assert.equal(censusCohortText(more.filter(isCensusCity).length), "4 个有 2020 年普查数的城市");
});

test("a scope narrows the cohort (one province)", () => {
  const list = [census("a", 9, ["X"]), census("b", 5, ["Y"]), census("c", 1, ["X"])];
  const inX = (c) => c.states.includes("X");
  assert.deepEqual(populationRank(list[2], list, inX), { rank: 2, of: 2, year: 2020, source: "census2020", reason: null });
});
