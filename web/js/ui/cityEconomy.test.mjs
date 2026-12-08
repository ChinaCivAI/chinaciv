import { test } from "node:test";
import assert from "node:assert/strict";
import { economyItems, economyMissing, economySource, economyPanelHtml, economyDockHtml, economySummaryHtml } from "./cityEconomy.js";

const hangzhou = { year: 2023, gdp_yi: 20059, primary_yi: 347, secondary_yi: 5667, tertiary_yi: 14045, gdp_per_capita_yuan: 161129,
  population_wan: 1252.2, budget_revenue_yi: 2616.81, fiscal_total_yi: 4916.53, retail_yi: 7670.57, income_all_yuan: null,
  income_urban_yuan: 80587, income_rural_yuan: 48180, basis: "2023年快报数据", source_table: "浙江统计年鉴2024 表17-2", source_url: "https://example.org/a b.html" };
const qingdao = { year: 2023, gdp_yi: 15760.34, primary_yi: 492.75, secondary_yi: 5268.39, tertiary_yi: 9999.2, gdp_per_capita_yuan: 152174,
  population_wan: null, budget_revenue_yi: null, fiscal_total_yi: null, retail_yi: null, income_all_yuan: null, income_urban_yuan: null,
  income_rural_yuan: null, basis: "2023年（按当年价格计算）", source_table: "山东统计年鉴2024 表2-6", source_url: null };

const shenzhen = { year: 2023, gdp_yi: 34606.4, primary_yi: 24.71, secondary_yi: 13015.32, tertiary_yi: 21566.38, gdp_per_capita_yuan: 195230,
  population_wan: 1779.01, budget_revenue_yi: 4112.92, fiscal_total_yi: null, retail_yi: 10486.19, income_all_yuan: 76910.3,
  income_urban_yuan: 76910, income_rural_yuan: null, basis: "2023年，年鉴分市表口径", source_table: "广东统计年鉴2024 表2-23", source_url: null };

test("a city without figures shows nothing", () => {
  assert.deepEqual(economyItems(null), []);
  assert.equal(economySource(null), "");
  assert.equal(economyMissing(null), 0);
});

test("figures are shown as given, with units", () => {
  const rows = Object.fromEntries(economyItems(hangzhou).map((r) => [r.label, r.text]));
  assert.equal(rows["地区生产总值"], "20,059 亿元");
  assert.equal(rows["人均地区生产总值"], "161,129 元");
  assert.equal(rows["一般公共预算收入"], "2616.81 亿元");
  assert.equal(rows["年末常住人口"], "1252.2 万人");
});

test("a missing figure is left out, never 0, and the gap is counted", () => {
  const labels = economyItems(qingdao).map((r) => r.label);
  assert.ok(!labels.includes("一般公共预算收入"));
  assert.ok(!labels.includes("居民人均可支配收入"));
  assert.equal(economyMissing(qingdao), 7);
  assert.equal(economyMissing(hangzhou), 1);
  assert.match(economyPanelHtml(qingdao), /其余 7 项：无数据/);
  assert.ok(!/ 0 亿元| 0 元/.test(economyPanelHtml(qingdao)));
});

test("nothing is computed: no per-person value for a city whose table has none", () => {
  const noPc = { ...qingdao, gdp_per_capita_yuan: null };
  assert.ok(!economyItems(noPc).some((r) => r.label === "人均地区生产总值"));
});

test("the source line names the table and basis; the link only when there is one, escaped", () => {
  assert.match(economySource(hangzhou), /浙江统计年鉴2024 表17-2；2023年快报数据 <a href="https:\/\/example\.org\/a%20b\.html"/);
  assert.ok(!economySource(qingdao).includes("<a "));
  assert.ok(!economySource({ ...hangzhou, source_url: "javascript:alert(1)" }).includes("<a "));
  assert.ok(!economySource({ ...hangzhou, source_table: "<b>x</b>" }).includes("<b>"));
});

test("the new 广东 / 山东 figures are shown with units: population, budget revenue, retail, incomes; the gap says 无数据", () => {
  const rows = Object.fromEntries(economyItems(shenzhen).map((r) => [r.label, r.text]));
  assert.equal(rows["年末常住人口"], "1779.01 万人");
  assert.equal(rows["一般公共预算收入"], "4112.92 亿元");
  assert.equal(rows["社会消费品零售总额"], "10,486.19 亿元");
  assert.equal(rows["居民人均可支配收入"], "76,910.3 元");
  assert.ok(!("农村居民人均可支配收入" in rows) && !("财政总收入" in rows));
  assert.equal(economyMissing(shenzhen), 2);
  assert.match(economyPanelHtml(shenzhen), /其余 2 项：无数据（不当作 0）/);
});

test("one link reads 原表 ›; several read 原表 1, 原表 2 … in order, each escaped and http(s) only", () => {
  const one = economySource({ ...hangzhou, source_urls: ["https://example.org/a b.html"] });
  assert.equal((one.match(/<a /g) || []).length, 1);
  assert.match(one, />原表 ›<\/a>/);
  const many = economySource({ ...hangzhou, source_url: "https://e.org/1", source_urls: ["https://e.org/1", "http://e.org/2 x", "https://e.org/3"] });
  assert.equal((many.match(/<a /g) || []).length, 3);
  assert.ok(many.indexOf(">原表 1<") < many.indexOf(">原表 2<") && many.indexOf(">原表 2<") < many.indexOf(">原表 3<"));
  assert.match(many, /href="http:\/\/e\.org\/2%20x"/);
  assert.ok(!many.includes("原表 ›"));
  const mixed = economySource({ ...hangzhou, source_urls: ["https://e.org/1", "javascript:alert(1)"] });
  assert.equal((mixed.match(/<a /g) || []).length, 1);
  assert.ok(!economySource({ ...hangzhou, source_url: null, source_urls: [] }).includes("<a "));
});

test("the panel shows the numbered links in the source line", () => {
  const html = economyPanelHtml({ ...hangzhou, source_urls: ["https://e.org/1", "https://e.org/2"] });
  assert.match(html, /原表 1<\/a> <a [^>]*>原表 2<\/a>/);
});

const yili = { year: 2023, gdp_yi: 1000, primary_yi: null, secondary_yi: null, tertiary_yi: null, gdp_per_capita_yuan: null, population_wan: null,
  budget_revenue_yi: null, fiscal_total_yi: null, retail_yi: null, income_all_yuan: null, income_urban_yuan: null, income_rural_yuan: null,
  basis: "伊犁州直口径（不是全州）；2023年", source_table: "表", source_url: null, scope_label: "以下为伊犁州直数据，不是全州。" };

test("a partial-scope city says so at the figures, before the first row; others carry no such line", () => {
  const panel = economyPanelHtml(yili);
  assert.ok(panel.startsWith('<p class="muted">以下为伊犁州直数据，不是全州。</p>'));
  assert.match(economyDockHtml(yili), /<p class="cv-note">以下为伊犁州直数据，不是全州。<\/p><div class="cv-stats">/);
  assert.ok(!economyPanelHtml(hangzhou).includes("不是全州"));
  assert.ok(!economyDockHtml(hangzhou).includes("不是全州"));
});

test("a city with no GDP shows the figures it has", () => {
  const weinan = { ...yili, gdp_yi: null, scope_label: undefined, population_wan: 226.5, income_all_yuan: 27627 };
  assert.deepEqual(economyItems(weinan).map((r) => r.label), ["年末常住人口", "居民人均可支配收入"]);
});

test("a figure listed in `preliminary` carries ＊ and the line under the table says so; one not listed does not", () => {
  const rec = { ...shenzhen, year: 2024, gdp_yi: 36801.87, preliminary: ["gdp_yi", "retail_yi"] };
  const rows = Object.fromEntries(economyItems(rec).map((r) => [r.label, r.text]));
  assert.ok(rows["地区生产总值"].endsWith("＊"));
  assert.ok(rows["社会消费品零售总额"].endsWith("＊"));
  assert.ok(!rows["第一产业增加值"].includes("＊"));
  assert.ok(economyPanelHtml(rec).includes("＊ 初步核算数"));
  assert.ok(!economyPanelHtml(shenzhen).includes("＊"));
});

test("economySummaryHtml: GDP headline with year and source link for the phone sheet; nothing without a GDP figure", () => {
  const h = economySummaryHtml({ ...hangzhou, source_url: "https://example.org/a.html", preliminary: ["gdp_yi"] });
  assert.match(h, /class="cp-econ"/);
  assert.match(h, /地区生产总值/);
  assert.match(h, /20,059/);
  assert.match(h, /亿元＊/); // 初步核算 marked
  assert.match(h, /2023 年/);
  assert.match(h, /href="https:\/\/example\.org\/a\.html"/);
  assert.doesNotMatch(economySummaryHtml(hangzhou), /＊/);
  assert.doesNotMatch(economySummaryHtml(qingdao), /href=/); // no source link: no link
  assert.equal(economySummaryHtml(null), "");
  assert.equal(economySummaryHtml({ ...hangzhou, gdp_yi: null }), "");
});
