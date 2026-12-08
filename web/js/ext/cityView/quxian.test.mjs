// Pure logic of the 分区 section: sorting, number text, 无数据 for null, the section's HTML. Run:
//   node --test "web/js/**/*.test.mjs"
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fmt, fmtText, sortRows, nextSort, hasQuxian, detailName, tableHtml, economyHtml, historyHtml, colYear, findMeasures, leaders, parseQ, getQ, setQ, onQChange, questionHtml, answerHtml, highlightFor, barsHtml, factsHtml, quxianHtml, econCount, wanForBar, DEFAULT_SORT, defaultSort, mountQuxian } from "./quxian.js";

const doc = JSON.parse(readFileSync(new URL("../../../data/city_detail_310000.json", import.meta.url), "utf8"));

test("fmt: null and NaN are 无数据, zero stays 0", () => {
  assert.equal(fmt(null), "无数据");
  assert.equal(fmt(undefined), "无数据");
  assert.equal(fmt(NaN), "无数据");
  assert.equal(fmt(0), "0");
  assert.equal(fmt(662030), "662,030");
  assert.equal(fmt(20.46, 2), "20.46");
  assert.equal(fmt(26.6, 1), "26.6");
});

test("fmtText keeps the file's decimals", () => {
  assert.equal(fmtText("831.00"), "831.00");
  assert.equal(fmtText("84834"), "84,834");
  assert.equal(fmtText("1848.81"), "1,848.81");
  assert.equal(fmtText("见原表"), "见原表");
});

test("sortRows: numbers both ways, nulls last either way, input untouched", () => {
  const rows = [{ name: "甲", v: 5 }, { name: "乙", v: null }, { name: "丙", v: 9 }, { name: "丁", v: 1 }];
  assert.deepEqual(sortRows(rows, "v", "desc").map((r) => r.name), ["丙", "甲", "丁", "乙"]);
  assert.deepEqual(sortRows(rows, "v", "asc").map((r) => r.name), ["丁", "甲", "丙", "乙"]);
  assert.deepEqual(rows.map((r) => r.name), ["甲", "乙", "丙", "丁"]);
});

test("sortRows: ties keep the file order; names sort by Chinese collation", () => {
  const rows = [{ name: "b", v: 1 }, { name: "a", v: 1 }, { name: "c", v: 2 }];
  assert.deepEqual(sortRows(rows, "v", "desc").map((r) => r.name), ["c", "b", "a"]);
  const zh = [{ name: "浦东新区" }, { name: "黄浦区" }, { name: "闵行区" }];
  assert.deepEqual(sortRows(zh, "name", "asc").map((r) => r.name), ["黄浦区", "闵行区", "浦东新区"]);
});

test("nextSort: same column flips, new column starts high to low, names low to high", () => {
  assert.deepEqual(nextSort({ key: "a", dir: "desc" }, "a"), { key: "a", dir: "asc" });
  assert.deepEqual(nextSort({ key: "a", dir: "asc" }, "a"), { key: "a", dir: "desc" });
  assert.deepEqual(nextSort({ key: "a", dir: "asc" }, "b"), { key: "b", dir: "desc" });
  assert.deepEqual(nextSort({ key: "a", dir: "desc" }, "name"), { key: "name", dir: "asc" });
});

test("hasQuxian reads the index and nothing else", () => {
  assert.equal(hasQuxian({ ids: ["310000"] }, "310000"), true);
  assert.equal(hasQuxian({ ids: ["310000"] }, "110000"), false);
  assert.equal(hasQuxian(null, "310000"), false);
  assert.equal(hasQuxian({}, "310000"), false);
  assert.equal(detailName("310000"), "city_detail_310000");
});

test("the Shanghai file: 16 rows, the census sum, 徐汇 GDP withheld", () => {
  assert.equal(doc.districts.rows.length, 16);
  assert.equal(doc.districts.rows.reduce((a, r) => a + r.pop2020, 0), 24870895);
  const xuhui = doc.economy.rows.find((r) => r.name === "徐汇区");
  assert.equal(xuhui.values.gdp.value, null);
  assert.equal(econCount(doc), 3);
});

test("table: default sort is population high to low; null shows 无数据; 60+ is marked 推算", () => {
  const html = tableHtml(doc, DEFAULT_SORT);
  assert.ok(html.indexOf("浦东新区") < html.indexOf("黄浦区"));
  assert.match(html, /aria-sort="descending"/);
  assert.match(html, /推算/);
  const withNull = structuredClone(doc);
  withNull.districts.rows[0].area_km2 = null;
  assert.match(tableHtml(withNull), /class="cv-qx-none">无数据<\/td>/);
});

test("table: budget revenue (区级) and 2023 year-end population columns, sortable, all 16 filled", () => {
  assert.ok(doc.districts.rows.every((r) => typeof r.revenue === "number" && typeof r.pop2023_wan === "number"));
  const html = tableHtml(doc, { key: "revenue", dir: "desc" });
  assert.match(html, /data-sort="revenue"/);
  assert.match(html, /data-sort="pop2023_wan"/);
  assert.match(html, /区级 · 亿元/);
  assert.match(html, /2023年末常住人口/);
  assert.ok(html.indexOf("浦东新区") < html.indexOf("闵行区") && html.indexOf("闵行区") < html.indexOf("崇明区"));
  assert.match(html, /1,300\.81/);
  assert.ok(Math.abs(doc.districts.rows.reduce((a, r) => a + r.revenue, 0) - 4458.78) < 0.005);
});

test("economy: 徐汇 GDP is 无数据 and 未采用; no 2853.58 anywhere; no revenue column there", () => {
  const html = economyHtml(doc);
  assert.match(html, /未采用/);
  assert.ok(!html.includes("一般公共预算收入"));
  assert.ok(!quxianHtml(doc).includes("2853.58"));
});

test("history: 28 points 1953 to 2023, each in its own unit; census vs year-end marked; 2010 settled", () => {
  const rows = doc.history.rows;
  assert.equal(rows.length, 28);
  assert.equal(rows[0].year, 1953);
  assert.equal(rows.at(-1).year, 2023);
  const html = historyHtml(doc);
  assert.match(html, /620\.44<small>万人/);          // 1953, as printed, in 万人
  assert.match(html, /16,737,734<small>人/);          // 2000 census, in 人
  assert.match(html, /23,019,148<small>人/);
  assert.ok(!html.includes("23,019,196"));
  assert.match(html, /2,398\.50<small>万人/);         // keeps the file's decimals
  assert.equal((html.match(/cv-qx-cen/g) || []).length, 7);
  assert.match(html, /人口普查/);
  assert.match(html, /年末常住/);
  assert.match(doc.history.notes.join(""), /不采用/);
  assert.equal(wanForBar({ unit: "人", value: 16737734 }), 1673.7734);
  assert.equal(wanForBar({ unit: "万人", value: 620.44 }), 620.44);
  assert.equal(wanForBar({ unit: "人", value: null }), 0);
});

test("bars of 2020 population; facts grouped with unit and year", () => {
  assert.equal((barsHtml(doc).match(/cv-qx-br/g) || []).length, 16);
  assert.equal(doc.indicators.rows.length, 33); // 31 in V10; V11's city file added the two R&D rows
  const html = factsHtml(doc);
  for (const g of ["人口", "经济与贸易", "交通与港口", "教育科技", "卫生"]) assert.match(html, new RegExp(`<h5 class="cv-qx-g">${g}</h5>`));
  assert.match(html, /831\.00/);
  assert.match(html, /2023 年 · 表10\.14/);
  assert.match(html, /-11\.72/);
});

test("every block of the section ends with a source line; no local paths", () => {
  const html = quxianHtml(doc);
  assert.equal((html.match(/cv-src/g) || []).length, 5);
  assert.ok(!/NaN|undefined|null/.test(html));
  assert.ok(!/refs\/|\/Users\//.test(JSON.stringify(doc)));
});

// --- the optional question (哪个区住的人最多？哪个区的老年人口占比最高？) ----------------------------------------------
// The Shanghai file states a year for the population columns but none for the 60+ share (年鉴表2.12, no year), so the
// real file must show no question; the fixtures below give the share column a year the way the data would.
const fixture = (rows, oldYear = 2020) => ({
  code: "999999", name: "试验市",
  districts: {
    columns: [
      { key: "pop2020", label: "常住人口", unit: "人", tip: "2020 年第七次全国人口普查" },
      { key: "age60", label: "60岁及以上", unit: "%", derived: true, tip: "推算：按表2.12人数计算", ...(oldYear ? { year: oldYear } : {}) },
    ],
    rows,
  },
});
const R = (name, pop2020, age60) => ({ name, pop2020, age60 });

test("question: the real Shanghai file pairs the 2020 census count with the 2020 census 60+ share", () => {
  assert.equal(colYear(doc.districts.columns.find((c) => c.key === "age60")), 2020);
  assert.equal(colYear(doc.districts.columns.find((c) => c.key === "pop2020")), 2020);
  assert.ok(findMeasures(doc));
  assert.ok(quxianHtml(doc).includes("cv-qx-q"));
});

test("question: nothing renders when a measure is absent, has no values, or the years differ", () => {
  const rows = [R("甲", 10, 30), R("乙", 20, 25)];
  const noOld = fixture(rows); noOld.districts.columns.pop();
  const noPop = fixture(rows); noPop.districts.columns.shift();
  const allNull = fixture([R("甲", 10, null), R("乙", 20, null)]);
  const otherYear = fixture(rows, 2023);
  for (const d of [noOld, noPop, allNull, otherYear, fixture(rows, null), { districts: {} }, null]) {
    assert.equal(findMeasures(d), null);
    assert.equal(d && d.districts.columns ? questionHtml(d, "pop") : "", "");
  }
  assert.ok(findMeasures(fixture(rows)));
});

test("leaders: top value, ties all named, null never counted as 0, n counts rows with a value", () => {
  const rows = [R("甲", 10, 30), R("乙", 20, 30), R("丙", null, 5), R("丁", 20, null)];
  const p = leaders(rows, "pop2020");
  assert.deepEqual(p.rows.map((r) => r.name), ["乙", "丁"]);
  assert.equal(p.n, 3);
  const o = leaders(rows, "age60");
  assert.deepEqual(o.rows.map((r) => r.name), ["甲", "乙"]);
  assert.equal(o.n, 3);
  assert.deepEqual(leaders([R("甲", null, null)], "pop2020"), { rows: [], n: 0, value: null });
  assert.equal(leaders([R("甲", 0, 0), R("乙", null, null)], "pop2020").value, 0);
});

test("question: the top row changes between the two measures; the line has leader, value, unit, year, source, count", () => {
  const d = fixture([R("甲", 900, 20), R("乙", 500, 41.234), R("丙", null, null)]);
  const pop = answerHtml(d, findMeasures(d).pop), old = answerHtml(d, findMeasures(d).old);
  assert.match(pop, /<b>甲<\/b> · 常住人口最多：900 人 · 2020 年 · 来源：2020 年第七次全国人口普查 · 共 2 个区有数据（其余 1 个为无数据）/);
  assert.match(old, /<b>乙<\/b> · 60岁及以上占比最高：41\.2%（推算） · 2020 年 · 来源：推算：按表2\.12人数计算 · 共 2 个区有数据/);
  assert.ok(!pop.includes("丙</b>"));
  const hp = highlightFor(d, "pop"), ho = highlightFor(d, "old");
  assert.deepEqual([...hp.leaders].map((r) => r.name), ["甲"]);
  assert.deepEqual([...ho.leaders].map((r) => r.name), ["乙"]);
  assert.equal(highlightFor(d, "nope"), null);
});

test("question: ties name every leader and highlight every tied row; missing rows stay last as 无数据", () => {
  const d = fixture([R("甲", 7, 1), R("乙", null, 2), R("丙", 7, 3)]);
  assert.match(answerHtml(d, findMeasures(d).pop), /<b>甲、丙<\/b>/);
  const html = tableHtml(d, { key: "pop2020", dir: "desc" }, highlightFor(d, "pop"));
  assert.equal((html.match(/class="cv-qx-lead"/g) || []).length, 2);
  assert.ok(html.indexOf("丙") < html.indexOf("乙"));
  assert.match(html, /<td class="cv-qx-none cv-qx-hl">无数据<\/td>/);
  assert.match(html, /<th scope="col" class="cv-qx-hl"/);
});

test("question: two buttons with aria-pressed, 收起, no hardcoded names; dismissed shows only the reopen button", () => {
  const d = fixture([R("甲", 900, 20), R("乙", 500, 41)]);
  const open = questionHtml(d, "old");
  assert.match(open, /哪个区住的人最多？哪个区的老年人口占比最高？/);
  assert.match(open, /data-q="pop" aria-pressed="false"/);
  assert.match(open, /data-q="old" aria-pressed="true"/);
  assert.match(open, /data-qclose>收起/);
  assert.equal((questionHtml(d, null).match(/cv-qx-ans/g) || []).length, 0);
  const off = questionHtml(d, "old", false);
  assert.match(off, /data-qshow/);
  assert.ok(!off.includes("data-q=") && !off.includes("cv-qx-ans"));
  const full = quxianHtml(d.districts.rows.length ? { ...d, economy: doc.economy, indicators: doc.indicators, history: doc.history } : d, DEFAULT_SORT, "pop");
  assert.match(full, /data-qx-q/);
});

test("URL: &q= parses pop and old only, round-trips, unknown values are ignored, another city never inherits it", () => {
  assert.equal(parseQ("pop"), "pop");
  assert.equal(parseQ("old"), "old");
  for (const bad of ["", "POP", "age60", "1", null, undefined, "pop,old"]) assert.equal(parseQ(bad), null);
  let ticks = 0;
  const off = onQChange(() => ticks++);
  setQ("old");
  assert.equal(getQ("310000"), "old");     // pending before the file loads: kept for the first city that mounts
  setQ("garbage");
  assert.equal(getQ("310000"), null);
  setQ("pop");
  assert.equal(getQ(), "pop");
  setQ(null);
  assert.equal(getQ("310000"), null);
  assert.equal(ticks, 0);                   // a change that came from the URL does not write the URL back
  off();
});

// --- 北京 (the second city file, built from the same code with its own config) ---------------------------------------
const bj = JSON.parse(readFileSync(new URL("../../../data/city_detail_110000.json", import.meta.url), "utf8"));

test("北京 file: 16 districts, 朝阳 2023 year-end population 344.6 万人 shown with one decimal, no 60+ column", () => {
  assert.equal(bj.districts.rows.length, 16);
  assert.equal(bj.districts.total_pop_2020, 21893095);
  assert.equal(bj.economy.rows.length, 16);
  assert.ok(!bj.districts.columns.some((c) => c.key === "age60"));
  assert.match(tableHtml(bj), /<td>344\.6<\/td>/);
});

test("北京 file: no question (findMeasures is null, no question block in the section)", () => {
  assert.equal(findMeasures(bj), null);
  assert.equal(questionHtml(bj), "");
  assert.ok(!quxianHtml(bj).includes("cv-qx-q"));
});

test("北京 file: the section renders the yearbook economy block; history is two groups, never one series", () => {
  const html = quxianHtml(bj);
  assert.ok(!html.includes("统计公报数字"));
  assert.match(html, /2023 年经济 · 16 个区/);
  assert.match(html, /人口普查数（普查时点）/);
  assert.match(html, /年末常住人口<\/h5>/);
  assert.equal(bj.history.split, true);
  const hist = historyHtml(bj);
  assert.equal((hist.match(/cv-qx-cen/g) || []).length, 7); // seven census moments
  assert.match(hist, /2,189\.0/);                             // printed decimal kept (2020 year-end, 2189.0)
  for (const bad of ["/Us" + "ers/", "incom" + "ing/", "re" + "fs/", "qwen" + "-agent"]) assert.ok(!html.includes(bad));
});

test("北京 file: empty cells are 无数据, never 0", () => {
  const dc = bj.districts.rows.find((r) => r.name === "东城区");
  assert.equal(dc.towns, null);
  assert.match(tableHtml(bj), /cv-qx-none">无数据/);
});

// --- Guangdong: indicators for all 21 cities, counties for the 19 that have them --------------------------------------------
const gz = JSON.parse(readFileSync(new URL("../../../data/city_detail_440100.json", import.meta.url), "utf8"));
const dg = JSON.parse(readFileSync(new URL("../../../data/city_detail_441900.json", import.meta.url), "utf8"));

test("广州 file: 11 县（市、区）, own title and row label, opens sorted by its first column", () => {
  assert.equal(gz.districts.rows.length, 11);
  assert.equal(gz.districts.row_label, "县（市、区）");
  assert.equal(defaultSort(gz).key, gz.districts.columns[0].key);
  assert.equal(defaultSort(doc).key, "pop2020"); // 上海 keeps the census sort
  const html = tableHtml(gz);
  assert.match(html, /<span>县（市、区）<\/span>/);
  assert.match(html, /按县（市、区）名排序/);
  assert.match(html, /各县（市、区）数据表/);
  assert.match(quxianHtml(gz), /各县（市、区）一览 · 11 个县（市、区）/);
});

test("广州 file: figures keep their printed decimals; a blank cell is 无数据, never 0", () => {
  const yx = gz.districts.rows.find((r) => r.name === "越秀区");
  assert.equal(yx.t23_1_0, 3511.89);
  assert.match(tableHtml(gz), /<td>3,511\.89<\/td>/);
  assert.equal(yx.t23_2_0, null);
  assert.match(tableHtml(gz), /cv-qx-none">无数据/);
  assert.ok(gz.districts.columns.every((c) => Number.isInteger(c.decimals) && c.year === 2024));
});

test("广州 file: no census bars, no history, no question; the indicators heading names 2024", () => {
  const html = quxianHtml(gz);
  assert.ok(!html.includes("七普常住人口"));
  assert.ok(!html.includes("常住人口的变化"));
  assert.ok(!html.includes("cv-qx-q"));
  assert.equal(findMeasures(gz), null);
  assert.match(html, /全市主要指标（2024 年）/);
  assert.match(html, /<h5 class="cv-qx-g">表8-3 各市地方一般公共预算收支<\/h5>/);
  assert.match(html, /1,954\.74/);
  assert.match(html, /表23-14 注：深圳市因完成城市化/);
});

test("东莞 file: no county tables, so no districts table, bars or history, only the indicators and a caveat", () => {
  assert.equal(dg.districts, undefined);
  assert.equal(dg.history, undefined);
  const html = quxianHtml(dg);
  assert.ok(!html.includes("<table"));
  assert.ok(!html.includes("cv-qx-scroll"));
  assert.match(html, /全市主要指标（2024 年）/);
  assert.ok(dg.caveats.some((c) => c.includes("没有县（市、区）级表")));
  // mounting a file without districts fills the host and does not throw
  const host = { innerHTML: "", closest: () => null, addEventListener() { throw new Error("no listener expected"); } };
  mountQuxian(host, dg);
  assert.match(host.innerHTML, /全市主要指标/);
});

test("Guangdong files: every city lists 2024 indicators, a blank road cell is not shown as 0, no local path leaks", () => {
  for (const code of ["440100", "440200", "440300", "445300"]) {
    const d = JSON.parse(readFileSync(new URL(`../../../data/city_detail_${code}.json`, import.meta.url), "utf8"));
    assert.ok(d.indicators.rows.length >= 79, code); // one fewer since 表16-4 is shown once
    assert.ok(d.indicators.rows.every((r) => r.year === 2024 && r.text != null && r.value != null), code);
    for (const bad of ["/Us" + "ers/", "incom" + "ing/", "re" + "fs/", "qwen" + "-agent"]) assert.ok(!JSON.stringify(d).includes(bad), code);
  }
  const sg = JSON.parse(readFileSync(new URL("../../../data/city_detail_440200.json", import.meta.url), "utf8"));
  assert.ok(!sg.indicators.rows.some((r) => r.label === "简易铺装路面"));
  assert.ok(sg.indicators.notes.some((n) => n.includes("简易铺装路面：原表该格空白")));
});
