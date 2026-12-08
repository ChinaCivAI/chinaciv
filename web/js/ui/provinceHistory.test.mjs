// 历年数据 section of the province panel. Run: node --test "web/js/**/*.test.mjs"
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { TITLE, DASH, GRAIN_NOTE, historyCode, historyRows, historyNotes, provinceHistoryHtml, fillProvinceHistory, PLACEHOLDER } from "./provinceHistory.js";

const doc = JSON.parse(readFileSync(new URL("../../data/province_history.json", import.meta.url), "utf8"));
const states = JSON.parse(readFileSync(new URL("../../data/states.json", import.meta.url), "utf8"));
const csv = readFileSync(new URL("../../../data/manual/web_province_history_v1.csv", import.meta.url), "utf8");

// a small made-up document: 2 years with every series, 4 older years with population only, one value printed with a decimal
const mk = (years) => ({
  indicators: doc.indicators,
  volumes: { population: { 2025: { table: "2-5", title: "t", url: "https://example.org/p.jpg", note: "注：全国总人口包括现役军人数，分地区数据中未包括。" } },
    gdp: { 2025: { table: "3-9", title: "t", url: "https://example.org/g.jpg", note: "本表绝对数按当年价格计算，指数按不变价格计算。注：表中数据为初步核算数。" } }, urban_share: {}, income: {} },
  provinces: { "110000": { name: "北京", series: {
    population: years.map((y) => ({ year: y, value: String(2000 + y), volume: 2025 })),
    urban_share: years.filter((y) => y >= 2020).map((y) => ({ year: y, value: "86.5", volume: 2024 })),
    gdp: years.filter((y) => y >= 2020).map((y) => ({ year: y, value: "48458.0", volume: 2025 })),
    income: [] } } },
});
const small = mk([2018, 2019, 2020, 2021, 2022, 2023, 2024]);

test("rows: newest year first, one row per year of any series, a dash where an indicator has no year", () => {
  const rows = historyRows(small, "110000");
  assert.deepEqual(rows.map((r) => r.year), [2024, 2023, 2022, 2021, 2020, 2019, 2018]);
  assert.equal(rows[0].cells.length, 4);
  assert.equal(rows[0].cells[1].value, "86.5");
  assert.equal(rows[6].cells[1].value, null); // 2018: no urban share
  assert.equal(rows[0].cells[3].value, null); // income covers nothing in this small file
  const html = provinceHistoryHtml(small, "110000");
  assert.ok(html.includes(`<td class="cv-qx-none">${DASH}</td>`));
  assert.ok(!/<td[^>]*>0<\/td>/.test(html));
});

test("values pass through verbatim and carry their volume in a title", () => {
  const html = provinceHistoryHtml(small, "110000");
  assert.ok(html.includes(`<td title="2025 卷">48458.0</td>`));
  assert.ok(html.includes(`<td title="2024 卷">86.5</td>`));
  assert.ok(!html.includes("48,458") && !html.includes("48458<"));
});

test("latest five years first, the rest inside <details> headed 全部 N 年", () => {
  const html = provinceHistoryHtml(small, "110000");
  const [before, after] = html.split("<details");
  const n = (s) => (s.match(/<th scope="row"/g) || []).length;
  assert.equal(n(before), 5);
  assert.equal(n(after), 2);
  assert.match(html, /<details class="cv-more"><summary>全部 7 年<\/summary>/);
  assert.ok(before.indexOf(">2024<") < before.indexOf(">2020<"));
  assert.ok(!provinceHistoryHtml(mk([2022, 2023, 2024]), "110000").includes("<details"));
});

test("a province without history has no section and no placeholder is left", async () => {
  assert.equal(provinceHistoryHtml(small, "710000"), "");
  assert.equal(provinceHistoryHtml(null, "110000"), "");
  assert.deepEqual(historyRows(small, null), []);
  let removed = false;
  const slot = { closest: () => ({ remove: () => { removed = true; } }) };
  const panel = { querySelector: () => slot };
  fillProvinceHistory(panel, "710000", { loadData: () => Promise.resolve(small) }, () => true);
  await new Promise((r) => setTimeout(r, 5));
  assert.ok(removed);
});

test("fill: writes the section for a province with history, ignores a panel that has moved on", async () => {
  const slot = { innerHTML: PLACEHOLDER, closest: () => ({ remove() { throw new Error("must not remove"); } }) };
  const panel = { querySelector: () => slot };
  fillProvinceHistory(panel, "110000", { loadData: () => Promise.resolve(small) }, () => false);
  await new Promise((r) => setTimeout(r, 5));
  assert.equal(slot.innerHTML, PLACEHOLDER);
  fillProvinceHistory(panel, "110000", { loadData: () => Promise.resolve(small) }, () => true);
  await new Promise((r) => setTimeout(r, 5));
  assert.ok(slot.innerHTML.includes("全部 7 年"));
});

test("notes: the rule, and only what the newest volume's own 备注 says", () => {
  const notes = historyNotes(small);
  assert.match(notes[0], /年鉴各年取刊载该年的最新一卷《中国统计年鉴》；不同卷对同一年印的数字可能不同/);
  assert.match(notes[1], /地区生产总值按当年价格计算。/);
  assert.match(notes[1], /分地区人口数不含现役军人（2025 卷表注：全国总人口包括现役军人数，分地区数据中未包括。）/);
  const bare = { ...small, volumes: { ...small.volumes, population: { 2025: { ...small.volumes.population[2025], note: "" } } } };
  assert.ok(!historyNotes(bare).join("").includes("现役军人"));
  const html = provinceHistoryHtml(small, "110000");
  assert.match(html, /来源：国家统计局《中国统计年鉴》2014–2025 各卷，表 2-5\/2-6（人口）、2-6\/2-7（城镇人口比重）、3-9\/3-14（地区生产总值）、6-17\/6-18（居民人均可支配收入）/);
  assert.match(html, /<a href="https:\/\/example\.org\/p\.jpg" target="_blank" rel="noopener noreferrer">原表 ›<\/a>/);
});

test("the built file: 31 provinces, full year ranges, newest first in the page, table numbers as the source line says", () => {
  assert.equal(Object.keys(doc.provinces).length, 31);
  const rows = historyRows(doc, "110000");
  assert.equal(rows.length, 24); // 北京 has a 2025 bulletin row on top of the 23 yearbook years
  assert.equal(rows[0].year, 2025);
  assert.equal(rows[1].year, 2024);
  assert.equal(rows.at(-1).year, 2002);
  assert.deepEqual(rows.at(-1).cells.map((c) => c.value !== null), [true, false, false, false, false, false]); // 2002: population only
  const tables = (k) => [...new Set(Object.values(doc.volumes[k]).map((v) => v.table))].sort().join("/");
  assert.equal(tables("population"), "2-5/2-6");
  assert.equal(tables("urban_share"), "2-6/2-7");
  assert.equal(tables("gdp"), "3-14/3-9");
  assert.equal(tables("income"), "6-17/6-18");
  for (const [code, p] of Object.entries(doc.provinces)) {
    const html = provinceHistoryHtml(doc, code);
    assert.ok(html.includes("全部 24 年"), p.name); // every province now has a 2025 row (grain and R&D print 2025)
    for (const bad of ["incom" + "ing/", "qwen" + "-agent", "re" + "fs/", "/Us" + "ers/"]) assert.ok(!html.includes(bad), p.name);
  }
});

test("every served value is a cell of the manual CSV, from the largest volume that prints the year", () => {
  const best = new Map();
  for (const line of csv.trim().split(/\r?\n/).slice(1)) {
    const c = line.split(",");
    const [code, , ind, year, value, , vol] = c;
    const k = `${code}|${ind}|${year}`;
    if (!best.has(k) || +vol > best.get(k).vol) best.set(k, { vol: +vol, value });
  }
  const name = { population: "分地区年末人口数", urban_share: "分地区年末城镇人口比重", gdp: "地区生产总值", income: "分地区居民人均可支配收入" };
  let n = 0;
  for (const [code, p] of Object.entries(doc.provinces)) {
    for (const [k, pts] of Object.entries(p.series)) {
      if (k === "grain" || k === "rd") continue; // checked against their own CSVs below
      for (const pt of pts) {
        if (pt.bulletin) continue;
        const want = best.get(`${code}|${name[k]}|${pt.year}`);
        assert.deepEqual([pt.volume, pt.value], [want.vol, want.value], `${p.name} ${k} ${pt.year}`);
        n++;
      }
    }
  }
  assert.equal(n, 2201);
});

test("states.json codes map to history keys; Taiwan, Hong Kong and Macau have none", () => {
  for (const s of states) {
    const has = Boolean(doc.provinces[historyCode(s.code)]);
    assert.equal(has, s.population != null, `${s.name}`);
  }
  assert.equal(historyCode("11"), "110000");
  assert.ok(TITLE === "历年数据");
});

// ---- 2025 bulletin row ----
const withBulletin = () => {
  const d = mk([2020, 2021, 2022, 2023, 2024]);
  const p = d.provinces["110000"].series;
  p.population.push({ year: 2025, value: "2180.0", bulletin: true });
  p.gdp.push({ year: 2025, value: "52073.4", bulletin: true });
  d.bulletins = { "110000": { year: 2025, title: "北京2025年国民经济和社会发展统计公报", url: "https://example.org/b.html", basis: "根据地区生产总值统一核算结果" } };
  return d;
};

test("bulletin: cells carry bulletin true, the mark and the bulletin title; yearbook cells are unchanged", () => {
  const d = withBulletin();
  const rows = historyRows(d, "110000");
  assert.equal(rows[0].year, 2025);
  assert.deepEqual(rows[0].cells.map((c) => c.bulletin), [true, false, true, false]);
  assert.equal(rows[0].cells[1].value, null); // urban share: no 2025 point, a dash and no mark
  assert.equal(rows[1].cells[0].bulletin, false);
  const html = provinceHistoryHtml(d, "110000");
  assert.ok(html.includes(`<td title="北京2025年国民经济和社会发展统计公报">2180.0＊</td>`));
  assert.ok(html.includes(`<td title="北京2025年国民经济和社会发展统计公报">52073.4＊</td>`));
  assert.ok(html.includes(`<td title="2025 卷">48458.0</td>`));
  assert.equal((html.match(/＊<\/td>/g) || []).length, 2);
});

test("bulletin: one paragraph under the tables, before the notes, with the basis verbatim and the link", () => {
  const html = provinceHistoryHtml(withBulletin(), "110000");
  const para = "带 ＊ 的 2025 年数字取自北京2025年国民经济和社会发展统计公报，不是《中国统计年鉴》；指标口径以公报为准，地区生产总值口径：根据地区生产总值统一核算结果。年鉴出版后以年鉴为准。";
  assert.ok(html.includes(`<p class="muted">${para} <a href="https://example.org/b.html" target="_blank" rel="noopener noreferrer">公报原文 ›</a></p>`));
  assert.ok(html.indexOf("公报原文") < html.indexOf("年鉴各年取刊载该年的最新一卷"));
  assert.equal((html.match(/公报原文/g) || []).length, 1);
  assert.match(html, /2024 年地区生产总值为初步核算数/); // the note still says the yearbook's last year
  const bad = withBulletin();
  bad.bulletins["110000"].url = "javascript:alert(1)";
  assert.ok(!provinceHistoryHtml(bad, "110000").includes("公报原文"));
});

test("bulletin: a province without an entry renders exactly as before", () => {
  const html = provinceHistoryHtml(small, "110000");
  assert.ok(!html.includes("＊") && !html.includes("公报原文"));
  const d = withBulletin();
  delete d.bulletins; // points without an entry: still no paragraph
  assert.ok(!provinceHistoryHtml(d, "110000").includes("公报原文"));
});

test("bulletin: the built file marks the 22 provinces and leaves the other 9 unmarked", () => {
  assert.equal(Object.keys(doc.bulletins).length, 22);
  assert.equal(doc.indicators.gdp.last, 2024);
  let points = 0;
  for (const [code, p] of Object.entries(doc.provinces)) {
    const html = provinceHistoryHtml(doc, code);
    const n = Object.values(p.series).flat().filter((pt) => pt.bulletin).length;
    points += n;
    assert.equal(html.includes("公报原文"), Boolean(doc.bulletins[code]), p.name);
    assert.equal((html.match(/＊<\/td>/g) || []).length, n, p.name);
  }
  assert.equal(points, 84);
  assert.ok(provinceHistoryHtml(doc, "510000").includes("地区生产总值口径：根据地区生产总值（GDP）统一核算初步结果。"));
  assert.equal(doc.provinces["130000"].series.gdp.at(-1).value, "49305.2");
  assert.ok(provinceHistoryHtml(doc, "430000").includes("地区生产总值口径：根据地区生产总值统一核算结果。"));
  assert.equal(doc.provinces["310000"].series.gdp.at(-1).value, "56708.71");
  assert.equal(doc.provinces["420000"].series.gdp.at(-1).value, "62660.90");
});

// ---- grain and R&D columns ----
const grainCsv = readFileSync(new URL("../../../data/manual/web_province_grain_history_v1.csv", import.meta.url), "utf8");
const grain24 = readFileSync(new URL("../../../data/manual/web_province_grain_2024.csv", import.meta.url), "utf8");
const rdCsv = readFileSync(new URL("../../../data/manual/province_rd_history_v23.csv", import.meta.url), "utf8");
const rd15 = readFileSync(new URL("../../../data/manual/web_province_rd_2015.csv", import.meta.url), "utf8");
const rd14 = readFileSync(new URL("../../../data/manual/web_province_rd_2014.csv", import.meta.url), "utf8");
const nbs = readFileSync(new URL("../../../data/manual/nbs_provinces_2024.csv", import.meta.url), "utf8").replace(/^\uFEFF/, "");
const cells = (text) => text.replace(/^\uFEFF/, "").trim().split(/\r?\n/).slice(1).map((l) => l.split(","));
const nameOf = Object.fromEntries(Object.entries(doc.provinces).map(([c, p]) => [p.name, c]));

test("grain and R&D: six columns, the two new ones headed with their units, values verbatim, a dash where absent", () => {
  const html = provinceHistoryHtml(doc, "230000");
  assert.ok(html.includes("粮食总产量（万吨）") && html.includes("研发经费（亿元）"));
  const rows = historyRows(doc, "230000");
  assert.equal(rows[0].cells.length, 6);
  assert.equal(rows.length, doc.bulletins["230000"] ? 24 : 23);
  const by = (y) => rows.find((r) => r.year === y).cells;
  assert.deepEqual([by(2025)[4].value, by(2025)[5].value], ["8200.3", "274.4"]);
  assert.deepEqual([by(2018)[4].value, by(2018)[5].value], ["7507", "135.0"]);
  assert.equal(by(2017)[4].value, null); // grain 2014-2017 not served
  assert.equal(by(2017)[5].value, "146.6");
  assert.equal(by(2014)[5].value, "161.3");
  assert.equal(by(2015)[5].value, "157.7");
  assert.equal(by(2004)[5].value, null);
  const all = provinceHistoryHtml(doc, "230000");
  assert.ok(all.includes(`<td title="国家统计局关于2018年粮食产量的公告">7507</td>`));
  assert.ok(all.includes(`<td title="2015年全国科技经费投入统计公报">157.7</td>`));
  assert.ok(all.includes(`<td title="2014年全国科技经费投入统计公报">161.3</td>`));
  assert.ok(all.includes(`<td class="cv-qx-none">${DASH}</td>`));
});

test("grain and R&D: the note about 2014-2017, one source line each with each year's own title and link", () => {
  for (const code of ["230000", "110000"]) {
    const html = provinceHistoryHtml(doc, code);
    assert.ok(html.includes(`<p class="muted">${GRAIN_NOTE}</p>`));
    assert.match(GRAIN_NOTE, /^粮食总产量 2014–2017 年未列出：国家统计局 2018 年公告注明 2017 年数据已根据第三次全国农业普查结果修正，修正后的分省数公告没有印出；2014–2017 年各年公告的原数是修正前的口径，与 2018 年以后不可比。$/);
    assert.ok(html.includes("来源（粮食总产量）：国家统计局"));
    assert.ok(html.includes("《国家统计局关于2018年粮食产量的公告》</a>（2018 年）"));
    assert.ok(html.includes("《国家统计局关于2025年粮食产量数据的公告》</a>（2025 年）"));
    assert.ok(html.includes("来源（研发经费）：国家统计局、科学技术部、财政部"));
    assert.ok(html.includes("《2016年全国科技经费投入统计公报》</a>（2016 年）"));
    assert.ok(html.includes("《2014年全国科技经费投入统计公报》</a>（2014 年）、《2015年全国科技经费投入统计公报》（2015 年）、<a")); // 2015: no address on file, title only, no link
    assert.equal((html.match(/粮食产量(数据)?的公告》<\/a>/g) || []).length, 8);
    assert.equal((html.match(/科技经费投入统计公报》<\/a>/g) || []).length, 11);
    assert.ok(!html.includes("投入强度"));
    for (const bad of ["incom" + "ing/", "qwen", "re" + "fs/", "/Us" + "ers/"]) assert.ok(!html.includes(bad), bad);
  }
});

test("grain and R&D: a file without `extra` renders the four-column table as before", () => {
  const html = provinceHistoryHtml(small, "110000");
  assert.ok(!html.includes("粮食") && !html.includes("研发经费"));
  assert.equal((html.match(/<th scope="col"/g) || []).length, 10); // 5 columns in each of the two tables
});

test("grain and R&D: every served cell is a cell of its CSV, 2014-2017 grain is absent, 2025 and 2024 equal the NBS file", () => {
  const want = { grain: new Map(), rd: new Map() };
  for (const c of cells(grainCsv)) {
    if (c[0] === "全国总计") continue;
    if (+c[2] >= 2018) want.grain.set(`${c[0]}|${c[2]}`, c[5]);
  }
  for (const c of cells(grain24)) want.grain.set(`${c[0]}|${c[1]}`, c[2]);
  const nh = nbs.split(/\r?\n/)[0].split(",");
  const col = (n) => nh.indexOf(n);
  for (const c of nbs.trim().split(/\r?\n/).slice(1).map((l) => l.split(","))) {
    if (!nameOf[c[0]]) continue;
    want.grain.set(`${c[0]}|2025`, c[col("粮食总产量_2025_万吨")]);
  }
  for (const c of cells(rdCsv)) if (c[0] !== "全国") want.rd.set(`${c[0]}|${c[2]}`, c[3]);
  for (const c of cells(rd15)) want.rd.set(`${c[0]}|2015`, c[2]);
  for (const c of cells(rd14)) want.rd.set(`${c[0]}|2014`, c[3]);
  const served = { grain: 0, rd: 0 };
  for (const [code, p] of Object.entries(doc.provinces)) {
    for (const k of ["grain", "rd"]) {
      for (const pt of p.series[k]) {
        assert.equal(pt.value, want[k].get(`${p.name}|${pt.year}`), `${p.name} ${k} ${pt.year}`);
        assert.deepEqual(Object.keys(pt), ["year", "value"]);
        served[k]++;
      }
    }
    assert.ok(p.series.grain.every((pt) => pt.year >= 2018), p.name);
    const nr = (name, y, c) => nbs.trim().split(/\r?\n/).map((l) => l.split(",")).find((r) => r[0] === name)[col(c)];
    assert.equal(p.series.grain.at(-1).value, nr(p.name, 2025, "粮食总产量_2025_万吨"));
    assert.equal(p.series.rd.at(-1).value, nr(p.name, 2025, "R&D经费_2025_亿元"));
    assert.equal(p.series.rd.at(-2).value, nr(p.name, 2024, "R&D经费_2024_亿元"));
  }
  assert.deepEqual(served, { grain: 248, rd: 372 });
  assert.equal(doc.indicators.gdp.last, 2024);
  assert.deepEqual(Object.keys(doc.indicators), ["population", "urban_share", "gdp", "income"]);
});
