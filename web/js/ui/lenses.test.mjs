// Unit tests for the lens value formats of the China lenses (lenses.json from pipeline/build/lenses_cn.py).
// Run: node --test civ/web/js/ui/lenses.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { quickLabel, lensCount, formatLensValue, formatLensTick, formatLensPoint, ticksCollide, tapBandRange, scaleHint, expandCityLenses, lensHistogram } from "./lenses.js";
import { cityLensTail } from "./tooltip.js";

const income = { format: "cny", unit: "元", exact: true, scale: "linear", domain: [25000, 85000] };
const power = { format: "float", unit: "亿千瓦时", exact: true, scale: "log", domain: [160, 7700] };
const gdpPc = { format: "float", unit: "万元（推算）", digits: 2, scale: "linear", domain: [4.7, 20] };
const rd = { format: "pct", unit: "%（推算）", digits: 2, scale: "linear", domain: [0.003, 0.068] };
const density = { format: "int", unit: "人/平方公里（推算）", scale: "log", domain: [3, 5200] };
const forest = { format: "pct", unit: "占陆地比例", scale: "linear", domain: [0, 0.99] };

test("source figures keep the table's digits", () => {
  assert.equal(formatLensValue(income, 81752), "81,752 元");
  assert.equal(formatLensValue(power, 471.55), "471.55 亿千瓦时");
  assert.equal(formatLensValue(power, 4125.94), "4125.94 亿千瓦时");
});

test("derived values use the lens's decimals and carry 推算 in the unit", () => {
  assert.equal(formatLensValue(gdpPc, 19.99), "19.99 万元（推算）");
  assert.equal(formatLensValue(rd, 0.0674), "6.74%");
  assert.equal(formatLensValue(density, 1498.1), "1498 人/平方公里（推算）");
  assert.equal(formatLensValue(forest, 0.42), "42%");
});

test("missing is 无数据, never 0", () => {
  for (const l of [income, power, gdpPc, rd, density, forest]) {
    assert.equal(formatLensValue(l, null), "无数据");
    assert.equal(formatLensValue(l, undefined), "无数据");
  }
});

test("ticks and band edges are rounded points, not table figures", () => {
  assert.doesNotMatch(formatLensTick(power, 0.5, 2), /\.\d{3}/);
  assert.equal(formatLensTick(gdpPc, 0, 0), "≤ 4.7");
  assert.equal(formatLensTick(income, 1, 4), "≥ 8.5 万元");
  assert.equal(formatLensPoint(gdpPc, 12.345), "12 万元（推算）");
});

test("tapBandRange: t ± 0.08 in the middle, running off the ramp near either end", () => {
  const [a, b] = tapBandRange(0.5);
  assert.ok(Math.abs(a - 0.42) < 1e-9 && Math.abs(b - 0.58) < 1e-9);
  assert.deepEqual(tapBandRange(0.02), [0, 0.1]);
  assert.deepEqual(tapBandRange(0.97), [0.89, 1]);
});

test("scaleHint: a thumb is never told to hover", () => {
  assert.ok(!scaleHint(true).includes("悬停"));
  assert.ok(scaleHint(false).includes("悬停"));
});

// City lenses (fill "city", LENSES-2)
const cityLens = (extra = {}) => ({ id: "city_gdp", fill: "city", group: "city", format: "float", unit: "亿元", exact: true, scale: "linear", domain: [0, 100], city_values: [10, 90, null], city_years: [2025, 2024, null], ...extra });
const cities3 = [{ id: "a", name: "甲", name_full: "甲市" }, { id: "b", name: "乙", name_full: "乙自治州" }, { id: "c", name: "丙", name_full: null }];

test("expandCityLenses: per-hex values come from city_cells + city_values; -1 and null stay null", () => {
  const file = { groups: [{ id: "city" }], lenses: [cityLens()], city_cells: [0, 0, 0, 1, -1, 2], city_ids: ["a", "b", "c"] };
  const out = expandCityLenses(file, cities3);
  assert.deepEqual(out.lenses[0].values, [10, 10, 10, 90, null, null]);
  assert.equal(out.lenses[0].cities, cities3);
});

test("expandCityLenses: city_ids that disagree with cities.json hide the city lenses and warn", () => {
  const warn = console.warn;
  const said = [];
  console.warn = (m) => said.push(m);
  try {
    const plain = { id: "income", group: "prosperity", values: [1] };
    const file = { groups: [{ id: "city" }, { id: "prosperity" }], lenses: [cityLens(), plain], city_cells: [0], city_ids: ["a", "x", "c"] };
    const out = expandCityLenses(file, cities3);
    assert.deepEqual(out.lenses.map((l) => l.id), ["income"]);
    assert.deepEqual(out.groups.map((g) => g.id), ["prosperity"]);
    assert.equal(said.length, 1);
  } finally { console.warn = warn; }
});

test("a city lens's histogram counts cities, not hexes", () => {
  const file = { groups: [], lenses: [cityLens()], city_cells: [0, 0, 0, 0, 0, 0, 1], city_ids: ["a", "b", "c"] };
  const l = expandCityLenses(file, cities3).lenses[0];
  const h = lensHistogram(l, [0, 0, 0, 0, 0, 0, 0]); // six hexes of city a, one of b
  assert.equal(h.n, 2);
  assert.equal(h.counts.reduce((a, b) => a + b, 0), 2);
  assert.equal(h.counts[4], 1); // 10 of 0..100 on 40 bins
  assert.equal(h.counts[36], 1);
  // a province lens still counts land hexes
  const prov = { fill: "province", scale: "linear", domain: [0, 10], values: [1, 1, 1, null, 5] };
  assert.equal(lensHistogram(prov, [0, 0, 0, 0, -1]).n, 3);
});

test("tooltip tail names the city and its year; a city without a figure has no year; never 全省数值", () => {
  const file = { groups: [], lenses: [cityLens()], city_cells: [0, 1, 2, -1], city_ids: ["a", "b", "c"] };
  const l = expandCityLenses(file, cities3).lenses[0];
  assert.match(cityLensTail(l, 0), /· 甲市 2025 年/);
  assert.match(cityLensTail(l, 1), /· 乙自治州 2024 年/);
  assert.equal(cityLensTail(l, 2).includes("年"), false);
  assert.match(cityLensTail(l, 2), /· 丙/);
  assert.equal(cityLensTail(l, 3), "");
  assert.equal(formatLensValue(l, l.values[2]), "无数据");
  assert.ok(!cityLensTail(l, 0).includes("全省数值"));
});

test("quickLabel: two characters of the lens's own name", () => {
  assert.equal(quickLabel("地形"), "地形");
  assert.equal(quickLabel("人口密度"), "人口");
  assert.equal(quickLabel("收入"), "收入");
  assert.equal(quickLabel("森"), "森");
  assert.equal(quickLabel(" 森林覆盖 "), "森林");
  assert.equal(quickLabel(null), "");
});

test("lensCount: the real number of lenses in the file", () => {
  assert.equal(lensCount({ lenses: [{ id: "a" }, { id: "b" }, { id: "c" }] }), 3);
  assert.equal(lensCount({}), 0);
  assert.equal(lensCount(null), 0);
});

test("ticksCollide: five phone-width ticks 7px apart collide, three well apart do not", () => {
  const box = (left, width) => ({ left, right: left + width, width });
  // 人均GDP city lens at 390 px: 3.869 万元 | 7.483 万元 | 14.48 万元 ran together
  assert.equal(ticksCollide([box(19, 53), box(91, 65), box(163, 64), box(236, 63), box(310, 61)]), true);
  assert.equal(ticksCollide([box(19, 53), box(148, 64), box(280, 61)]), false);
  assert.equal(ticksCollide([box(19, 53), box(0, 0), box(148, 64)]), false); // a hidden tick has no width
});
