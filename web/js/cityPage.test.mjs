import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { cityCodeFromPath, citySections, renderCity, copyUrl, FOOT, LOAD_ERROR, NO_FIGURES, start } from "./cityPage.js";
import { cityOpened } from "./cityIndex.js";
import { cityPop, cityPopLabel } from "./format.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const webData = path.join(here, "..", "data");

// ---- the import graph: the page must never reach the map ----------------------------------------------------------
const STATIC = /(?:^|[;\s}])(?:import|export)\s[^;'"`]*?\sfrom\s*['"]([^'"]+)['"]|(?:^|[;\s])import\s*['"]([^'"]+)['"]/g;
const DYNAMIC = /\bimport\(\s*['"]([^'"]+)['"]\s*\)/g;

function graph(entry) {
  const seen = new Set();
  const stack = [entry];
  while (stack.length) {
    const f = stack.pop();
    if (seen.has(f)) continue;
    seen.add(f);
    const text = fs.readFileSync(f, "utf8");
    const specs = [...text.matchAll(STATIC)].map((m) => m[1] || m[2]).concat([...text.matchAll(DYNAMIC)].map((m) => m[1]));
    for (const s of specs) {
      assert.ok(s.startsWith("."), `${path.relative(here, f)} imports a non-relative module ${s}`);
      stack.push(path.resolve(path.dirname(f), s));
    }
  }
  return [...seen].map((f) => path.relative(here, f).split(path.sep).join("/")).sort();
}

test("cityPage.js never reaches the map: not main.js, not game/, render/, ext/, the world, camera, hex or terrain", () => {
  const files = graph(path.join(here, "cityPage.js"));
  const forbiddenFiles = ["main.js", "world.js", "camera.js", "hex.js", "terrain.js", "color.js", "icons.js", "fonts.js", "populationRank.js",
    "ui/cityPanel.js", "ui/infoPanel.js", "ui/statePanel.js", "ui/icon.js"];
  const forbiddenDirs = ["game/", "render/", "ext/", "app/"];
  for (const f of files) {
    assert.ok(!forbiddenFiles.includes(f), `${f} is in the import graph`);
    assert.ok(!forbiddenDirs.some((d) => f.startsWith(d)), `${f} is in the import graph`);
  }
  assert.ok(files.includes("format.js") && files.includes("ui/provinceHistory.js"));
  assert.ok(files.length <= 12, files.join(", "));
});

// ---- rendering ----------------------------------------------------------------------------------------------------
const census = { population: 10047914, population_source: "census2020", population_note: "各省七普公报分市表" };

test("cityCodeFromPath", () => {
  assert.equal(cityCodeFromPath("/c/430100/"), "430100");
  assert.equal(cityCodeFromPath("/c/430100"), "430100");
  assert.equal(cityCodeFromPath("/c/430100/index.html"), "430100");
  assert.equal(cityCodeFromPath("/c/43010/"), null);
  assert.equal(cityCodeFromPath("/"), null);
});

test("population is written by the map's own functions; an estimate is labelled as the map labels it", () => {
  const a = citySections({ code: "430100", ...census })[0];
  assert.equal(a.title, "人口");
  assert.ok(a.html.includes(">人口<") && a.html.includes(cityPop(census)) && a.html.includes("2020 年第七次全国人口普查"));
  const est = { code: "1", population: 172321, population_source: "natural_earth" };
  const b = citySections(est)[0].html;
  assert.ok(b.includes(cityPopLabel(est)) && b.includes("人口（估计）") && b.includes("约 ") && b.includes("估计"));
});

test("a section without data is omitted, and nothing is shown as 0", () => {
  assert.deepEqual(citySections({ code: "1", population: null, city_economy: null, census_people: null, culture_lists: null,
    house_price_index: null, air_quality_rank: null }), []);
  const html = renderCity({ code: "1", name: "x", siblings: [] });
  assert.ok(!html.includes("<h2>") && html.includes(FOOT) && html.includes("data-copy"));
  assert.ok(!/同省城市/.test(html), "no siblings, no list");
  assert.ok(html.includes(NO_FIGURES), "a city with no figure says so");
  // an economy block whose every figure is null is left out
  assert.deepEqual(citySections({ code: "1", city_economy: { year: 2023, gdp_yi: null } }), []);
});

test("a city with no figure says so on one line, above 同省城市; a city with figures does not", () => {
  const bare = renderCity({ code: "1", name: "x", siblings: [{ code: "2", name: "y" }] });
  assert.equal(NO_FIGURES, "暂无已核实的官方数字。");
  assert.equal(bare.split(NO_FIGURES).length, 2);
  assert.ok(bare.indexOf(NO_FIGURES) < bare.indexOf("同省城市"));
  assert.ok(!renderCity({ code: "1", ...census, siblings: [] }).includes(NO_FIGURES));
});

test("the button to the map counts city_page_to_map with the code only", async () => {
  const events = [];
  let click;
  const main = { innerHTML: "", addEventListener() {}, querySelector: () => null };
  const doc = { getElementById: () => main, querySelector: () => ({ addEventListener: (_, f) => { click = f; } }) };
  globalThis.va = (...a) => events.push(a); // track() writes to the global counter
  try {
    await start(doc, { location: { pathname: "/c/430100/", protocol: "http:" }, fetch: async () => ({ ok: false, status: 404 }) });
    click();
  } finally { delete globalThis.va; }
  assert.deepEqual(events, [["event", { name: "city_page_to_map", data: { code: "430100" } }]]);
});

test("cityIndex: a click on a city link gives its code, anything else gives null", () => {
  const link = { dataset: { city: "430100" } };
  assert.equal(cityOpened({ closest: (sel) => (sel === "a[data-city]" ? link : null) }), "430100");
  assert.equal(cityOpened({ closest: () => null }), null);
  assert.equal(cityOpened(null), null);
});

test("economy figures come out as the map writes them", () => {
  const s = citySections({ code: "1", city_economy: { year: 2023, gdp_yi: 14517.55, gdp_per_capita_yuan: 138700, source_table: "表", basis: "口径" } });
  assert.equal(s[0].title, "城市经济 · 2023 年");
  assert.ok(s[0].html.includes("14,517.55 亿元") && s[0].html.includes("138,700 元"));
});

test("siblings are links to their pages, and every name is escaped", () => {
  const html = renderCity({ code: "1", siblings: [{ code: "430200", name: "株洲" }, { code: "430300", name: "<b>x" }] });
  assert.ok(html.includes('href="/c/430200/"') && html.includes('data-sib="430200"') && html.includes("同省城市"));
  assert.ok(html.includes("&lt;b&gt;x") && !html.includes("<b>x"));
});

test("历年数据 only when the data file carries it", () => {
  const doc = { indicators: { population: { label: "年末人口", unit: "万人" }, urban_share: { label: "城镇人口比重", unit: "%" },
    gdp: { label: "地区生产总值", unit: "亿元", last: 2024 }, income: { label: "居民人均可支配收入", unit: "元" } },
    volumes: { gdp: { 2024: { note: "", url: "" } }, population: { 2024: { note: "", url: "" } } },
    provinces: { 310000: { name: "上海", series: { population: [{ year: 2024, value: "2480.26", volume: 2025 }] } } } };
  const s = citySections({ code: "310000", history: doc });
  assert.equal(s.at(-1).title, "历年数据");
  assert.ok(s.at(-1).html.includes("2480.26"));
  assert.equal(citySections({ code: "310000" }).length, 0);
});

test("copyUrl: clipboard when it exists, false when it is missing or refuses", async () => {
  let got = null;
  assert.equal(await copyUrl("u", { navigator: { clipboard: { writeText: async (t) => { got = t; } } } }), true);
  assert.equal(got, "u");
  assert.equal(await copyUrl("u", { navigator: {} }), false);
  assert.equal(await copyUrl("u", { navigator: { clipboard: { writeText: async () => { throw new Error("no"); } } } }), false);
});

test("a failed fetch shows the message and leaves the page's own links alone", async () => {
  const main = { innerHTML: "" };
  const doc = { getElementById: () => main, querySelector: () => null };
  await start(doc, { location: { pathname: "/c/430100/", protocol: "http:" }, fetch: async () => ({ ok: false, status: 404 }) });
  assert.ok(main.innerHTML.includes(LOAD_ERROR));
});

test("every city's data file renders without holes (when web/data/c/ is built)", { skip: !fs.existsSync(path.join(webData, "c")) }, () => {
  const files = fs.readdirSync(path.join(webData, "c")).filter((f) => f.endsWith(".json"));
  assert.ok(files.length > 300);
  for (const f of files) {
    const d = JSON.parse(fs.readFileSync(path.join(webData, "c", f), "utf8"));
    const html = renderCity(d);
    const text = html.replace(/href="[^"]*"/g, "");  // a source address may itself hold the word (临沧's official page: ?year=null&chapter=null)
    assert.ok(!/undefined|NaN|\bnull\b/.test(text), `${f}: ${text.match(/.{20}(undefined|NaN|\bnull\b).{20}/)?.[0]}`);
    assert.equal(html.includes(NO_FIGURES), citySections(d).length === 0, `${f}: the no-figures line`);
    assert.equal(d.code, f.replace(".json", ""));
    for (const s of d.siblings) assert.ok(fs.existsSync(path.join(webData, "c", `${s.code}.json`)), `${f}: sibling ${s.code}`);
  }
});

// ---- the generated HTML (when web/c/ is built) --------------------------------------------------------------------
const PRIVACY = "本站使用不带 Cookie 的访问统计，只统计页面和功能的使用次数，以及来源页面、所在国家或地区和设备类型，不记录个人信息。";
const pagesDir = path.join(here, "..", "c");

test("the pages and the index carry the privacy line and the map brand", { skip: !fs.existsSync(path.join(pagesDir, "index.html")) }, () => {
  const dirs = fs.readdirSync(pagesDir).filter((d) => /^\d{6}$/.test(d));
  assert.ok(dirs.length > 300);
  const index = fs.readFileSync(path.join(pagesDir, "index.html"), "utf8");
  assert.ok(index.includes(`<title>全部城市 · 中国策略地图</title>`) && index.includes(`${dirs.length} 个城市的官方统计数字，每个数字都注明出处。`));
  assert.equal([...index.matchAll(/<a data-city="(\d{6})"/g)].length, dirs.length);
  for (const [name, text] of [["index", index], ...dirs.map((d) => [d, fs.readFileSync(path.join(pagesDir, d, "index.html"), "utf8")])]) {
    assert.ok(text.includes(PRIVACY), `${name}: no privacy line`);
    assert.ok(text.includes("中国策略地图"), name);
  }
});

test("a failed fetch keeps the server-written sibling links and turns only the loading line into the message", async () => {
  const sibs = '<section class="cp-sec"><h2>同省城市</h2></section>';
  const main = { innerHTML: `<p class="cp-loading">加载中…</p>${sibs}`, querySelector: (s) => (s === ".cp-loading" ? { outerHTML: "" } : null) };
  const loading = main.querySelector(".cp-loading");
  main.querySelector = () => loading;
  const doc = { getElementById: () => main, querySelector: () => null };
  await start(doc, { location: { pathname: "/c/430100/", protocol: "http:" }, fetch: async () => ({ ok: false, status: 404 }) });
  assert.ok(loading.outerHTML.includes(LOAD_ERROR));
  assert.ok(main.innerHTML.includes("同省城市"));
});
