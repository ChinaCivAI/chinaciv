import { test } from "node:test";
import assert from "node:assert/strict";
import { urbanGroups, hasUrban, cityUrbanPanelHtml, cityUrbanDockHtml, municipalRows, municipalPanelHtml, municipalDockHtml, hasMunicipal } from "./cityUrban.js";

const u = {
  year: 2025,
  build: { figures: { road_km: "14462.42", road_area_wan_m2: "", water_pct: "97.07", gas_pct: "", sewage_pct: "105.01", green_cover_pct: "44.28", park_green_m2: "18.93" }, source: "住建部年鉴", table: "1-1-1", source_url: "https://example.gov.cn/a.xls" },
  metro: null,
  airports: [{ name: "广州/白云", year: 2025, passengers: "83582952", cargo_t: "2439247.507", movements: "", with: null, source: "民航局公报", source_url: "https://example.gov.cn/b.xlsx" }],
  ports: [{ name: "宁波舟山港", year: 2025, cargo_wan: "", foreign_wan: null, teu_wan: "", type: "沿海", with: "宁波、舟山", source: "交通运输部", source_url: "https://example.gov.cn/c.pdf" }],
};

test("a blank cell has no line and is never 0", () => {
  const g = urbanGroups(u);
  const build = g[0].rows.map((r) => r.label);
  assert.ok(!build.includes("道路面积") && !build.includes("燃气普及率"));
  assert.ok(!g.some((x) => x.head === "宁波舟山港"), "an all-blank port group is left out");
  assert.ok(!cityUrbanPanelHtml(u).includes("0 万吨"));
});

test("values print as the table printed them", () => {
  const h = cityUrbanPanelHtml(u);
  assert.ok(h.includes("14462.42 公里") && h.includes("105.01 %") && h.includes("83,582,952 人次") && h.includes("2439247.507 吨"));
  assert.ok(h.includes("2025 年") && h.includes("原表"));
});

test("the map views leave the hubs to the infrastructure rows", () => {
  assert.ok(!cityUrbanDockHtml(u).includes("白云"));
  assert.ok(cityUrbanDockHtml(u).includes("14462.42"));
  assert.equal(hasUrban(null), false);
  assert.equal(cityUrbanDockHtml(null), "");
});

test("a joint facility says its figure is shared", () => {
  const j = { ...u, build: null, ports: [{ ...u.ports[0], cargo_wan: "100" }] };
  assert.ok(cityUrbanPanelHtml(j).includes("共用"));
});

const m = [
  { year: 2024, label: "人均生产总值", value: "21.71", unit: "万元", preliminary: false, source: "上海统计年鉴", source_url: "https://example.gov.cn/d.htm" },
  { year: 2025, label: "人均生产总值", value: null, unit: null, preliminary: null, source: "内部说明 refs/", source_url: "https://example.gov.cn/e.htm" },
  { year: 2025, label: "社会消费品零售总额", value: "1000", unit: "亿元", preliminary: true, source: "上海统计年鉴", source_url: "https://example.gov.cn/d.htm" },
];

test("municipal rows: blank is 无数据, preliminary is marked, a final figure is not", () => {
  const r = municipalRows(m);
  assert.equal(r[0].text, "21.71 万元");
  assert.ok(r[1].text.startsWith("无数据"));
  assert.ok(r[2].text.endsWith("（初步核算）"));
  const h = municipalPanelHtml(m);
  assert.ok(!h.includes("refs/") && !h.includes("内部说明"));
  assert.ok(municipalDockHtml(m).includes("cv-stats"));
  assert.equal(hasMunicipal(null), false);
  assert.equal(municipalPanelHtml([]), "");
});
