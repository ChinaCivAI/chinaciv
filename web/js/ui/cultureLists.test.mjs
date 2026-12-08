import { test } from "node:test";
import assert from "node:assert/strict";
import { batchText, cultureRows, cultureListsDockHtml, hasCultureLists, LINKS, SOURCE_NOTE, ATTRIBUTION_NOTE } from "./cultureLists.js";

const jining = {
  famous_city: null,
  famous_within: [{ name: "曲阜", batch: "第一批", doc_no: null, url: null }, { name: "邹城", batch: "第三批", doc_no: null, url: null }],
  world_heritage: [{ name: "曲阜孔庙、孔林和孔府", category: "文化", year: "1994" }],
  scenic_5a: { count: 2, items: [{ name: "济宁市曲阜明故城（三孔）旅游区", year: "2007年" }, { name: "济宁市微山湖旅游区", year: "2024年" }] },
};
const huainan = { famous_city: null, famous_within: [{ name: "寿县", batch: "第二批", doc_no: null, url: null }], world_heritage: [], scenic_5a: null };
const beijing = { famous_city: { name: "北京", batch: "第一批", doc_no: null, url: null }, famous_within: [], world_heritage: [], scenic_5a: null };
const yili = { famous_city: null, famous_within: [{ name: "特克斯县", batch: "增补(国务院批复成文日期2007年05月06日)", doc_no: "国函〔2007〕45号", url: null }], world_heritage: [], scenic_5a: null };

test("a city with nothing on any list shows nothing", () => {
  assert.equal(hasCultureLists(null), false);
  assert.equal(cultureListsDockHtml(null), "");
  assert.equal(cultureListsDockHtml({ famous_city: null, famous_within: [], world_heritage: [], scenic_5a: null }), "");
  assert.deepEqual(cultureRows(undefined), []);
});

test("a county-level 名城 is said to be inside the city, never that the city is one", () => {
  const rows = cultureRows(jining);
  assert.ok(!rows.some((r) => r.label === "国家历史文化名城"));
  assert.deepEqual(rows.find((r) => r.label === "辖内国家历史文化名城"), { label: "辖内国家历史文化名城", text: "曲阜、邹城" });
  assert.ok(!cultureListsDockHtml(huainan).includes(">国家历史文化名城<"));
});

test("a prefecture-level 名城 shows its batch as printed", () => {
  assert.deepEqual(cultureRows(beijing), [{ label: "国家历史文化名城", text: "第一批" }]);
});

test("heritage and 5A rows, with the year and the as-of date", () => {
  const rows = cultureRows(jining);
  assert.deepEqual(rows.find((r) => r.label === "世界遗产"), { label: "世界遗产", text: "曲阜孔庙、孔林和孔府（1994 年列入）" });
  assert.deepEqual(rows.find((r) => r.label === "国家 5A 级旅游景区"), { label: "国家 5A 级旅游景区", text: "2 处（按名录计数，截至 2024 年 12 月）" });
  const html = cultureListsDockHtml(jining);
  assert.match(html, /济宁市曲阜明故城（三孔）旅游区、济宁市微山湖旅游区/);
  assert.match(html, /<h4 class="cv-h4">文化名录<\/h4>/);
});

test("the batch note and the notice number are shown; the list's own note about the 国家文物局 page is not", () => {
  assert.equal(batchText("国务院批复成文日期2021年03月03日(国家文物局名录未列)"), "国务院批复成文日期2021年03月03日");
  assert.equal(cultureRows(yili).length, 1);
  assert.equal(batchText("增补(国务院批复成文日期2007年05月06日)"), "增补（国务院批复成文日期2007年05月06日）");
});

test("absence prints no 否 and no 0 or none", () => {
  const html = cultureListsDockHtml(beijing);
  assert.ok(!/否|0 处|无/.test(html));
  assert.deepEqual(cultureRows(beijing).map((r) => r.label), ["国家历史文化名城"]);
  assert.ok(!html.includes("5A 景区："));
});

test("a zero 5A count is never shown", () => {
  assert.equal(hasCultureLists({ famous_city: null, famous_within: [], world_heritage: [], scenic_5a: { count: 0, items: [] } }), false);
});

test("the source line carries the wording, the attribution sentence and official links; names are escaped; no working paths", () => {
  const html = cultureListsDockHtml({ ...jining, scenic_5a: { count: 1, items: [{ name: "<b>x</b>", year: "2024年" }] } });
  assert.ok(html.includes(SOURCE_NOTE) && html.includes(ATTRIBUTION_NOTE));
  assert.match(SOURCE_NOTE, /共 61 项，其中 27 项跨地或未能对应到单一地级市，未标注/);
  assert.equal(ATTRIBUTION_NOTE, "地级归属按民政部 2023 年县以上行政区划代码。");
  assert.ok(!html.includes("<b>x</b>"));
  for (const u of Object.values(LINKS)) assert.ok(html.includes(u) && /^https:\/\//.test(u));
  for (const bad of ["re" + "fs/", "/Us" + "ers/", "incom" + "ing/", "qwen" + "-agent"]) assert.ok(!html.includes(bad));
});

test("the quick panel version shows the same rows, and nothing for a city without entries", async () => {
  const { cultureListsPanelHtml } = await import("./cultureLists.js");
  assert.equal(cultureListsPanelHtml(null), "");
  const html = cultureListsPanelHtml({ famous_city: null, famous_within: [{ name: "寿县", batch: "第二批" }], world_heritage: [], scenic_5a: null });
  assert.match(html, /辖内国家历史文化名城/);
  assert.match(html, /寿县/);
  assert.doesNotMatch(html, /5A 景区：/);
});
