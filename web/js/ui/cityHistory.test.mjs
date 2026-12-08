import test from "node:test";
import assert from "node:assert/strict";
import { cityHistoryRows, cityHistoryHtml, isCityHistory, DASH } from "./cityHistory.js";
import { citySections } from "../cityPage.js";

const H = {
  indicators: [
    { key: "g", label: "地区生产总值", unit: "亿元", source: "《广东统计年鉴2024》表 2-14 各市地区生产总值", series: [{ year: 2022, value: "100.50" }, { year: 2023, value: "110.00" }] },
    { key: "r", label: "农村居民人均可支配收入", unit: "元", source: "《广东统计年鉴2024》表 10-19 各市农村居民人均可支配收入", series: [{ year: 2023, value: "9000" }] },
  ],
  notes: ["表 3-7 注：测试注。"],
};

test("rows run newest year first, one cell per indicator, a missing cell is null", () => {
  const rows = cityHistoryRows(H);
  assert.deepEqual(rows.map((r) => r.year), [2023, 2022]);
  assert.deepEqual(rows[0].cells.map((c) => c.value), ["110.00", "9000"]);
  assert.deepEqual(rows[1].cells.map((c) => c && c.value), ["100.50", null]);
});

test("html: units in the headers, empty cell is a dash (never 0), strings unchanged, sources and notes in plain view", () => {
  const html = cityHistoryHtml(H, "测试市");
  assert.match(html, /地区生产总值（亿元）/);
  assert.match(html, /农村居民人均可支配收入（元）/);
  assert.ok(html.includes(`<td class="cv-qx-none">${DASH}</td>`));
  assert.ok(html.includes("<td>100.50</td>"));
  assert.ok(html.indexOf("2023</th>") < html.indexOf("2022</th>"));
  assert.ok(html.includes("《广东统计年鉴2024》表 2-14 各市地区生产总值"));
  assert.ok(html.includes("表 3-7 注：测试注。"));
  assert.ok(!/<details/.test(html));
  assert.ok(!/>0</.test(html));
});

test("html: a multi-source source line is printed whole, as the muted paragraph under the table", () => {
  const multi = {
    indicators: [{ key: "g", label: "地区生产总值", unit: "亿元", source: "2014–2023：《广东统计年鉴2024》表 2-14 各市地区生产总值；2025：《某市2025年国民经济和社会发展统计公报》", series: [{ year: 2023, value: "110.00" }, { year: 2025, value: "120.60" }] }],
    notes: [],
  };
  const html = cityHistoryHtml(multi, "测试市");
  assert.ok(html.includes('<p class="muted">来源：2014–2023：《广东统计年鉴2024》表 2-14 各市地区生产总值；2025：《某市2025年国民经济和社会发展统计公报》</p>'));
  assert.ok(html.includes("<td>120.60</td>"));
  assert.ok(html.indexOf("2025</th>") < html.indexOf("2023</th>"));
});

test("citySections shows it as 历年数据; the 直辖市 block keeps its own builder; no data means no section", () => {
  const s = citySections({ code: "440100", name: "广州", history: H });
  assert.equal(s.length, 1);
  assert.equal(s[0].title, "历年数据");
  assert.equal(isCityHistory({ indicators: {} }), false);
  assert.equal(cityHistoryHtml({ indicators: [], notes: [] }), "");
  assert.deepEqual(citySections({ code: "440100", name: "广州" }), []);
});

test("html: a point that carries a note shows a mark beside the figure, and the multi-source line names its source", () => {
  const h = {
    indicators: [{ key: "g", label: "地区生产总值", unit: "亿元", source: "2023：《甲》；2025：《乙》", series: [{ year: 2023, value: "1.00" }, { year: 2025, value: "2.00", note: "初步核算" }] }],
    notes: [],
  };
  const rows = cityHistoryRows(h);
  assert.equal(rows[0].cells[0].note, "初步核算");
  assert.equal(rows[1].cells[0].note, "");
  const html = cityHistoryHtml(h, "测试市");
  assert.ok(html.includes("2025</th><td>2.00＊</td>"));
  assert.ok(html.includes("＊ 初步核算数"));
  assert.ok(html.includes("2023</th>"));
  assert.ok(html.includes("2025：《乙》"));
});

test("html: a Guangdong table names each volume with its years and shows the revision note in plain view, once", () => {
  const note = "本表为《广东统计年鉴2025》的数字，其中往年数经过修订，与页面上方的 2023 年数（出处见该处）不同。";
  const h = {
    indicators: [{ key: "p", label: "年末常住人口", unit: "万人", source: "2019–2024：《广东统计年鉴2025》表 3-7 各市年末常住人口数；2014–2018：《广东统计年鉴2019》表 3-7 各市年末常住人口数", series: [{ year: 2018, value: "1490.44" }, { year: 2024, value: "1897.80" }] }],
    notes: [note],
  };
  const html = cityHistoryHtml(h, "广州");
  assert.ok(html.includes("来源：2019–2024：《广东统计年鉴2025》表 3-7 各市年末常住人口数；2014–2018：《广东统计年鉴2019》表 3-7 各市年末常住人口数"));
  assert.equal(html.split(note).length - 1, 1);
  assert.ok(html.includes(`<p class="muted">${note}</p>`));
  assert.ok(html.indexOf("2024</th>") < html.indexOf("2018</th>"));
});

test("source links render as plain anchors with their years", async () => {
  const { sourceLinksHtml } = await import("./cityHistory.js");
  const h = { indicators: [{ key: "g", label: "G", unit: "亿元", source: "s", series: [{ year: 2023, value: "1" }, { year: 2025, value: "2" }],
    source_links: [{ years: "2023", title: "《甲》（网页存档 2024-12-10）", url: "https://web.archive.org/web/20241210215454/http://a.example/x.pdf" }] }], notes: [] };
  const html = cityHistoryHtml(h, "甲");
  assert.ok(html.includes('2023：<a href="https://web.archive.org/web/20241210215454/http://a.example/x.pdf" target="_blank" rel="noopener noreferrer">《甲》（网页存档 2024-12-10）</a>'));
  assert.equal(sourceLinksHtml({ indicators: [{ source_links: [] }] }), "");
});
