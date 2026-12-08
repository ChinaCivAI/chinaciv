// Search ranking and pinyin matching. Run: node --test "web/js/**/*.test.mjs"
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { norm, cityEntry, rank, countyHints } from "./searchMatch.js";

const city = (name, o) => ({ name, name_zh: name, population: 1, ...o });
const synth = [
  city("成都", { name_full: "成都市", pinyin: "chéng dū", pinyin_plain: "cheng du", pinyin_initials: "cd", population: 20937757 }),
  city("常德", { name_full: "常德市", pinyin: "cháng dé", pinyin_plain: "chang de", pinyin_initials: "cd", population: 5000000 }),
  city("吕梁", { name_full: "吕梁市", pinyin: "lǚ liáng", pinyin_plain: "lu liang", pinyin_initials: "ll" }),
  city("呼和浩特", { name_full: "呼和浩特市", pinyin: "hū hé hào tè", pinyin_plain: "hu he hao te", pinyin_initials: "hhht", pinyin_roman: "Hohhot" }),
  city("乌鲁木齐", { name_full: "乌鲁木齐市", pinyin: "wū lǔ mù qí", pinyin_plain: "wu lu mu qi", pinyin_initials: "wlmq", pinyin_roman: "Ürümqi" }),
  city("大理", { name_full: "大理白族自治州", pinyin: "dà lǐ", pinyin_plain: "da li", pinyin_initials: "dl", population: 156685 }),
  city("无拼音", {}),
].map((c) => cityEntry(c, "城市"));
const names = (q) => rank(synth, q).map((e) => e.name);

test("pinyin with or without spaces, and initials", () => {
  assert.deepEqual(names("chengdu"), ["成都"]);
  assert.deepEqual(names("cheng du"), ["成都"]);
  assert.deepEqual(names("Cheng Du"), ["成都"]);
  assert.deepEqual(names("cd"), ["成都", "常德"]); // initials tie: larger population first
});

test("ü is u or v", () => {
  assert.deepEqual(names("lvliang"), ["吕梁"]);
  assert.deepEqual(names("luliang"), ["吕梁"]);
});

test("official romanisation, typed without diacritics", () => {
  assert.deepEqual(names("hohhot"), ["呼和浩特"]);
  assert.deepEqual(names("urumqi"), ["乌鲁木齐"]);
});

test("Chinese short and full names, prefix of the full name", () => {
  assert.deepEqual(names("大理"), ["大理"]);
  assert.deepEqual(names("大理白"), ["大理"]);
  assert.deepEqual(names("成都市"), ["成都"]);
});

test("initials rank below name and pinyin matches; exact first", () => {
  const e = [
    cityEntry(city("甲", { pinyin: "xī ān", pinyin_plain: "xi an", pinyin_initials: "xa" }), ""),
    cityEntry(city("乙", { pinyin: "xīn ān", pinyin_plain: "xin an", pinyin_initials: "xa", population: 9e6 }), ""),
    cityEntry(city("丙", { pinyin: "xiá ān", pinyin_plain: "xia an", pinyin_initials: "xxxx", population: 1e7 }), ""),
  ];
  assert.deepEqual(rank(e, "xian").map((x) => x.name), ["甲"]);
  assert.deepEqual(rank(e, "xa").map((x) => x.name), ["乙", "甲"]); // exact initials; 丙's pinyin starts with xia but not xa
  const f = [cityEntry(city("长", { pinyin: "xà", pinyin_plain: "xa", pinyin_initials: "q", population: 1 }), ""),
    cityEntry(city("短", { pinyin: "x", pinyin_plain: "x y", pinyin_initials: "xa", population: 5e6 }), "")];
  assert.deepEqual(rank(f, "xa").map((x) => x.name), ["长", "短"]); // exact pinyin beats exact initials even with fewer people
});

test("a city without pinyin is still found by its name; empty query finds nothing", () => {
  assert.deepEqual(names("无拼"), ["无拼音"]);
  assert.deepEqual(names("  "), []);
  assert.equal(norm("Xi'an"), "xian");
});

test("the built cities.json: the search cases of the spec", () => {
  const cities = JSON.parse(readFileSync(new URL("../../data/cities.json", import.meta.url), "utf8"));
  const es = cities.map((c) => cityEntry(c, "城市"));
  const top = (q) => rank(es, q, 3).map((e) => e.name);
  assert.equal(top("chengdu")[0], "成都");
  assert.equal(top("cheng du")[0], "成都");
  assert.equal(top("cd")[0], "成都");
  assert.equal(top("lvliang")[0], "吕梁");
  assert.equal(top("luliang")[0], "吕梁");
  assert.equal(top("hohhot")[0], "呼和浩特");
  assert.equal(top("urumqi")[0], "乌鲁木齐");
  assert.equal(top("大理白")[0], "大理");
  // an unconfirmed reading is searchable
  const unsure = cities.filter((c) => c.pinyin_unsure && c.pinyin_plain);
  assert.ok(unsure.length > 0);
  for (const c of unsure) assert.ok(rank(es, c.pinyin_plain.replace(/ /g, ""), 20).some((e) => e.city === c), c.name);
});

test("county hints: a listed county points to its prefecture, an unlisted one finds nothing", () => {
  const rows = [["乐昌市", "cn440200"], ["越秀区", "cn440100"], ["海丰县", "cn441500"]];
  assert.deepEqual(countyHints(rows, "乐昌市"), [{ name: "乐昌市", cityId: "cn440200" }]);
  assert.deepEqual(countyHints(rows, "乐昌"), [{ name: "乐昌市", cityId: "cn440200" }]); // without the ending
  assert.deepEqual(countyHints(rows, "越秀"), [{ name: "越秀区", cityId: "cn440100" }]);
  assert.deepEqual(countyHints(rows, " 海丰县 "), [{ name: "海丰县", cityId: "cn441500" }]);
  assert.deepEqual(countyHints(rows, "昆山"), []); // not in the data: nothing is guessed
  assert.deepEqual(countyHints(rows, "义乌"), []);
  assert.deepEqual(countyHints(rows, ""), []);
  assert.deepEqual(countyHints(null, "乐昌"), []);
  assert.deepEqual(countyHints(rows, "市"), []); // one character is not a prefix match
});

test("county_index.json: every row names a city that exists, and a county is never also a city name", () => {
  const read = (n) => JSON.parse(readFileSync(new URL(`../../data/${n}.json`, import.meta.url), "utf8"));
  const cities = read("cities");
  const ids = new Set(cities.map((c) => c.id));
  const names = new Set(cities.flatMap((c) => [c.name, c.name_full]));
  const { rows } = read("county_index");
  assert.ok(rows.length >= 100);
  for (const [county, id] of rows) {
    assert.ok(ids.has(id), `${county} -> ${id}`);
    assert.ok(!names.has(county), `${county} is already a city`);
  }
  assert.equal(new Set(rows.map((r) => r[0])).size, rows.length);
});
