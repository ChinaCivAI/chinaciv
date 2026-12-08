// The 2020 census 人口结构 section of the city panel. Run: node --test "web/js/**/*.test.mjs"
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { censusPeopleItems, censusPeoplePanelHtml, censusPeopleSource, censusPeopleTitle } from "./cityCensusPeople.js";

const cities = JSON.parse(readFileSync(new URL("../../data/cities.json", import.meta.url), "utf8"));
const byCode = (c) => cities.find((x) => x.code === c);

test("a full 湖南 row: every line, values as printed", () => {
  const items = censusPeopleItems(byCode("430100").census_people);
  assert.deepEqual(items.map((i) => [i.label, i.text]), [
    ["0–14岁", "16.64%"], ["15–59岁", "68.03%"], ["60岁及以上", "15.33%"], ["其中65岁及以上", "11.11%"],
    ["性别比（女=100）", "102.49"], ["每10万人中大专及以上", "27453人"],
    ["城镇人口比重", "82.60%"], ["城镇人口", "8300000人"], ["乡村人口", "1747914人"],
  ]);
  assert.equal(items.find((i) => i.label === "其中65岁及以上").sub, true);
  const html = censusPeoplePanelHtml(byCode("430100").census_people);
  assert.match(html, /来源：/);
  assert.match(html, /原表 ›/);
  assert.equal(censusPeopleTitle, "人口结构（2020年普查）");
});

test("a 广西 row has the education line only", () => {
  const p = byCode("450100").census_people;
  const items = censusPeopleItems(p);
  assert.deepEqual(items.map((i) => [i.label, i.text]), [["每10万人中大专及以上", "18845人"]]);
  assert.equal((censusPeoplePanelHtml(p).match(/class="stat-row"/g) || []).length, 1);
});

test("a city without the block gets no section, and a municipality has none", () => {
  assert.deepEqual(censusPeopleItems(null), []);
  assert.equal(censusPeoplePanelHtml(null), "");
  assert.equal(censusPeoplePanelHtml(undefined), "");
  assert.equal(censusPeopleSource(null), "");
  assert.ok(!byCode("110000").census_people);
  assert.equal(cities.filter((c) => c.census_people).length, 146);
});

test("strings pass through verbatim: 13.70 stays 13.70, 11.4 stays 11.4, nothing is grouped", () => {
  assert.equal(censusPeopleItems(byCode("320100").census_people).find((i) => i.label === "其中65岁及以上").text, "13.70%");
  assert.equal(censusPeopleItems(byCode("210100").census_people)[0].text, "11.4%");
  assert.equal(censusPeopleItems(byCode("210100").census_people)[1].text, "65.36%");
  assert.ok(censusPeoplePanelHtml(byCode("430100").census_people).includes("8300000人"));
});

test("a blank cell has no line, never 0; text is escaped and only http(s) links are made", () => {
  const p = { ...byCode("430100").census_people, age_0_14: null, urban_pop: "", source: "<b>x</b>", basis: "<i>n</i>", source_url: "javascript:alert(1)" };
  const items = censusPeopleItems(p);
  assert.ok(!items.some((i) => i.label === "0–14岁" || i.label === "城镇人口"));
  assert.ok(!items.some((i) => /^0/.test(i.text)));
  const html = censusPeoplePanelHtml(p);
  assert.ok(!html.includes("<b>x</b>") && !html.includes("<i>n</i>") && !html.includes("javascript:") && !html.includes("<a "));
});

test("no working path reaches the served blocks", () => {
  const text = JSON.stringify(cities.map((c) => c.census_people));
  for (const bad of ["refs" + "/", "/Us" + "ers/", "incom" + "ing/", "qwen" + "-agent"]) assert.ok(!text.includes(bad), bad);
});

test("the city screen block carries the same lines, and nothing for a city without the table", async () => {
  const { censusPeopleDockHtml, censusPeopleItems } = await import("./cityCensusPeople.js");
  assert.equal(censusPeopleDockHtml(null), "");
  assert.equal(censusPeopleDockHtml(undefined), "");
  const p = { age_65_plus: "13.70", college_per_100k: "18845", source: "公报", basis: "口径", source_url: "http://example.invalid/a" };
  const html = censusPeopleDockHtml(p);
  assert.ok(html.includes("13.70%") && html.includes("18845人") && html.includes("人口结构（2020年普查）"));
  assert.equal((html.match(/class="cv-stat"/g) || []).length, censusPeopleItems(p).length);
});
