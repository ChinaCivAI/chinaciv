import test from "node:test";
import assert from "node:assert/strict";
import { buildEntries, countsLine } from "./index.js";
import { rank } from "../../app/searchMatch.js";

const cities = [
  { id: "c1", name: "成都市", states: ["SC"], pinyin: "chéng dū", pinyin_plain: "chengdu", pinyin_initials: "cd", population: 20937757 },
  { id: "c2", name: "承德市", states: ["HE"], pinyin: "chéng dé", pinyin_plain: "chengde", pinyin_initials: "cd", population: 3354444 },
];
const states = [null, { abbr: "SC", name: "四川省", population: 83674866 }, { abbr: "HE", name: "河北省", population: 74610235 }];

test("a home can be found by characters, pinyin and initials", () => {
  const e = buildEntries(cities, states);
  assert.equal(rank(e, "成都")[0].label, "成都市");
  assert.equal(rank(e, "chengdu")[0].label, "成都市");
  assert.equal(rank(e, "cd")[0].label, "成都市"); // same initials: the larger city first
  assert.equal(rank(e, "四川")[0].kind, "state");
});

test("a city's line names its province", () => {
  assert.equal(buildEntries(cities, states)[0].sub, "四川省");
});

test("the counts line counts what is loaded and leaves out what is missing", () => {
  assert.equal(countsLine(cities, states, [{}, {}, {}]), "2 座城市 · 2 个省级行政区 · 3 种视图");
  assert.equal(countsLine(cities, states, null), "2 座城市 · 2 个省级行政区");
  assert.equal(countsLine([], [], null), "");
});
