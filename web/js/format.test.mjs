// Unit tests for format.js: 万 / 亿 / 元 and null. Run: node --test civ/web/js/format.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { zhUnits, compact, money, dollars, exact, int, pct, popShort, yieldValue, cityPop, cityPopNote, cityPopLabel } from "./format.js";

test("zhUnits uses 万, 亿 and 万亿", () => {
  assert.equal(zhUnits(9999), "9999");
  assert.equal(zhUnits(71550000), "7155 万");
  assert.equal(zhUnits(1409778724), "14.1 亿");
  assert.equal(zhUnits(125093180000000), "125.1 万亿");
  assert.equal(zhUnits(99996000), "1 亿"); // rounds into the next unit, never "10000 万"
});

test("compact and popShort: three significant figures, no K/M", () => {
  assert.equal(popShort(8800000), "880 万");
  assert.equal(popShort(943000), "94.3 万");
  assert.equal(compact(24870000), "2487 万");
  assert.doesNotMatch(popShort(8800000) + popShort(943000), /[KMB]/);
});

test("money is in 元", () => {
  assert.equal(money(480260000000), "4803 亿元");
  assert.equal(money(49327), "4.933 万元");
});

test("exact keeps the table's own digits", () => {
  assert.equal(dollars(480260000000), "4802.6 亿元");
  assert.equal(dollars(49327), "49,327 元");
  assert.equal(exact(6880000, 1e4, "万人"), "688 万人");
  assert.equal(exact(126012510, 1, "人"), "126,012,510 人");
  assert.equal(exact(0.1 + 0.2, 1), "0.3");
});

test("null and NaN render as 无数据, never 0", () => {
  for (const f of [zhUnits, compact, money, dollars, exact, int, pct, popShort]) {
    assert.equal(f(null), "无数据", f.name);
    assert.equal(f(NaN), "无数据", f.name);
  }
  assert.equal(yieldValue({ unit: "cny" }, null), "无数据");
});

test("cityPop: 约 for an estimate, none for a census figure, 无数据 and never 0 for no figure", () => {
  assert.equal(cityPop({ population: 8800000, population_source: "natural_earth" }), "约 880 万人");
  assert.equal(cityPop({ population: 3338000, population_source: "census2020" }), "334 万人");
  assert.equal(cityPop({ population: null, population_source: null }), "无数据");
  assert.equal(cityPop(null), "无数据");
  assert.match(cityPopNote({ population_source: "census2020" }), /普查/);
  assert.match(cityPopNote({ population_source: "natural_earth" }), /Natural Earth/);
});

test("cityPopNote names the census and its publisher; label and rank note", () => {
  const c = { population_source: "census2020", population_note: "各省七普公报分市表" };
  assert.equal(cityPopNote(c), "2020 年第七次全国人口普查；来源：各省七普公报分市表");
  assert.equal(cityPopNote({ population_source: "census2020" }), "2020 年第七次全国人口普查");
  assert.equal(cityPopLabel(c), "人口");
  assert.equal(cityPopLabel({ population_source: "natural_earth" }), "人口（估计）");
});
