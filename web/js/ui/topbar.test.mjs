// Unit tests for the top-bar counters (labels, units, year, nulls) and the 更多 menu's keyboard logic.
// Run: node --test "civ/web/js/**/*.test.mjs"
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { statDefs, buildReport } from "./yieldReport.js";
import { counterView, nextMenuIndex, searchPlaceholder, helpLabel, PHONE_QUERY } from "./topbar.js";

const here = (p) => new URL(p, import.meta.url);
const nation = JSON.parse(readFileSync(here("../../data/nation.json"), "utf8"));
const byKey = (n) => Object.fromEntries(statDefs(n).map((d) => [d.key, d]));
const defs = byKey(nation);

test("each counter's visible label is the statistic's own name, not the game's", () => {
  assert.deepEqual(
    statDefs(nation).map((d) => d.label),
    ["人口", "一产就业", "二产就业", "生产总值", "研发经费", "文化"],
  );
  for (const bad of ["粮食", "生产力", "金币", "科技"]) {
    assert.ok(!statDefs(nation).some((d) => d.label === bad || d.name.includes(bad)), `${bad} must not be a label or name`);
  }
  // the game's name is kept, for the report
  assert.deepEqual(
    ["food", "production", "gold", "science"].map((k) => defs[k].metaphor),
    ["粮食", "生产力", "金币", "科技"],
  );
});

test("what each counter holds is what the data says it is", () => {
  const n = nation.nation;
  assert.equal(defs.food.value, n.jobs.primary); // 第一产业就业人员
  assert.equal(defs.production.value, n.jobs.secondary); // 第二产业就业人员
  assert.equal(defs.gold.value, n.gdp); // 地区生产总值
  assert.equal(defs.science.value, n.rd_spending); // R&D 经费内部支出
  assert.equal(defs.population.value, n.population);
});

test("values carry a unit; the people counters say 人, money says 元", () => {
  assert.match(counterView(defs.population).value, /亿人$/);
  assert.equal(counterView(defs.food).value, "1.63 亿人");
  assert.match(counterView(defs.production).value, /亿人$/);
  assert.match(counterView(defs.gold).value, /万亿元$/);
  assert.match(counterView(defs.science).value, /万亿元$/);
});

test("scope and year come from the data and are named in the title and the report", () => {
  assert.equal(defs.population.year, "2020 年（普查）");
  assert.equal(defs.food.year, "2024 年末");
  assert.equal(defs.production.year, "2024 年末");
  assert.equal(defs.gold.year, "2024 年");
  assert.equal(defs.science.year, "2025 年");
  for (const k of ["population", "food", "production", "gold", "science"]) {
    assert.equal(defs[k].scope, nation.total_label);
    assert.match(counterView(defs[k]).tip, /范围与年份：/);
    const rep = buildReport(k, { nation, states: [], cities: [] });
    assert.ok(rep.context.some((c) => c.startsWith("范围与年份：") && c.includes(defs[k].year)), `${k} report names its scope and year`);
  }
});

test("the game's name moves into the report as 文明产出", () => {
  const food = buildReport("food", { nation, states: [], cities: [] });
  assert.equal(food.context[0], "文明产出：粮食（游戏里的叫法，不是粮食产量）");
  assert.ok(buildReport("gold", { nation, states: [], cities: [] }).context[0].startsWith("文明产出：金币"));
  assert.ok(buildReport("science", { nation, states: [], cities: [] }).context[0].startsWith("文明产出：科技"));
  assert.ok(!buildReport("population", { nation, states: [], cities: [] }).context.some((c) => c.startsWith("文明产出")));
  assert.equal(food.totalText, "1.63 亿人");
});

test("文化 is the 文化、体育和娱乐业 workers of the economic census, with its scope and a public link", () => {
  assert.equal(defs.culture.label, "文化");
  assert.equal(defs.culture.value, nation.nation.yields.culture);
  assert.equal(defs.culture.value, 5194530); // the printed 全国 figure of table 1-8; the 31 provinces add up to it
  const v = counterView(defs.culture);
  assert.equal(v.value, "519 万人");
  assert.match(v.tip, /文化、体育和娱乐业法人单位从业人员数，第五次全国经济普查，标准时点 2023 年 12 月 31 日。只统计法人单位。/);
  assert.match(v.tip, /国务院第五次全国经济普查领导小组办公室《中国经济普查年鉴2023》表1-8/);
  const rep = buildReport("culture", { nation, states: [], cities: [] });
  assert.equal(rep.totalText, "519 万人");
  assert.ok(rep.context.some((c) => c.includes("从业人员数不包含兼营第二、三产业活动的农、林、牧、渔业法人单位，不包含中国人民银行、金融监管总局、中国证监会、铁路运输部门负责普查的单位")));
  assert.ok(rep.context.some((c) => c.includes("综合卷中综合篇和企业篇汇总表，均不包含少量无分组标识的单位数据。")));
  assert.ok(rep.context.some((c) => c.includes("https://www.stats.gov.cn/sj/pcsj/jjpc/5jp/zk/html/A1-08.jpg")));
  assert.ok(rep.context.some((c) => c.startsWith("原表数字：文化、体育和娱乐业从业人员 5,194,530 人")));
  assert.ok(!rep.context.some((c) => c.startsWith("占 ")), "no share of 年末就业人员: the two tables count different things");
  assert.deepEqual(rep.boards.modes.map((m) => m.id), ["abs"]);
});

test("a missing figure is 无数据, with no unit, no scope and no year", () => {
  const empty = JSON.parse(JSON.stringify(nation));
  for (const k of Object.keys(empty.nation.yields)) empty.nation.yields[k] = null;
  empty.nation.gdp = null;
  empty.nation.population = null;
  for (const d of statDefs(empty)) {
    const v = counterView(d);
    assert.equal(v.value, "无数据", d.key);
    assert.doesNotMatch(v.tip, /范围与年份/, d.key);
    assert.ok(!buildReport(d.key, { nation: empty, states: [], cities: [] }).context.some((c) => c.startsWith("范围与年份")), d.key);
  }
});

test("更多 menu keys: arrows wrap, Home and End jump, other keys are left alone", () => {
  assert.equal(nextMenuIndex("ArrowDown", -1, 3), 0);
  assert.equal(nextMenuIndex("ArrowDown", 2, 3), 0);
  assert.equal(nextMenuIndex("ArrowUp", 0, 3), 2);
  assert.equal(nextMenuIndex("ArrowUp", -1, 3), 2);
  assert.equal(nextMenuIndex("Home", 2, 3), 0);
  assert.equal(nextMenuIndex("End", 0, 3), 2);
  assert.equal(nextMenuIndex("a", 0, 3), null);
  assert.equal(nextMenuIndex("ArrowDown", 0, 0), null);
});

test("the compact-header query in the script and in the stylesheet are the same", () => {
  const css = readFileSync(here("../../css/style.css"), "utf8");
  const src = readFileSync(here("./topbar.js"), "utf8");
  const query = /matchMedia\("([^"]*pointer: coarse[^"]*)"\)/.exec(src)?.[1];
  assert.ok(query, "topbar.js asks matchMedia for the compact header");
  assert.ok(css.includes(`@media ${query} {`), "css/style.css has the compact header block");
});

test("the page has the 更多 button as a labelled menu button, and the first-visit hint is a plain button", () => {
  const html = readFileSync(here("../../index.html"), "utf8");
  const more = /<button id="btn-more"[^>]*>/.exec(html)?.[0] ?? "";
  assert.match(more, /aria-haspopup="menu"/);
  assert.match(more, /aria-expanded="false"/);
  assert.match(more, /aria-controls="tb-menu"/);
  assert.match(html, /id="tb-menu" class="tb-buttons"/);
  const hint = readFileSync(here("./hint.js"), "utf8");
  assert.doesNotMatch(hint, /setAttribute\("role", "status"\)/);
  const help = readFileSync(here("../app/help.js"), "utf8");
  assert.match(help, /点城市|点击城市/);
  assert.match(help, /搜索框/); // the search advice the hint gives is permanent in 帮助
});

test("phones say 搜城市 in the search box; desktop keeps the full words", () => {
  assert.equal(searchPlaceholder(true), "搜城市");
  assert.equal(searchPlaceholder(false), "搜索城市和省份");
  assert.ok(!searchPlaceholder(true).includes("/") && !/Ctrl|K/.test(searchPlaceholder(true)), "no keyboard hint");
});

test("the help entry names touch instructions on touch devices and keyboard ones elsewhere", () => {
  assert.match(helpLabel(true), /触屏/);
  assert.doesNotMatch(helpLabel(true), /键盘|鼠标/);
  assert.match(helpLabel(false), /键盘和鼠标操作说明/);
});

test("the phone width in topbar.js is the one style.css uses for the phone block", () => {
  const css = readFileSync(here("../../css/style.css"), "utf8");
  assert.ok(css.includes(`@media ${PHONE_QUERY} {`), "phone block query");
});

// The phone share button (#btn-share-top) opens the real share popover, and skips the click that follows a press
// that already closed it. renderTopbar wires it; a bare-bones browser stands in for the page.
test("the top-bar share button clicks the real share button, unless a press just closed the popover", async () => {
  const el = (extra = {}) => {
    const listeners = {};
    return { dataset: {}, style: {}, children: [], hidden: false, scrollWidth: 0, clientWidth: 0, scrollLeft: 0, innerHTML: "", textContent: "",
      classList: { toggle() {}, add() {}, remove() {} }, setAttribute() {}, removeAttribute() {}, querySelector: () => null,
      addEventListener(t, f) { listeners[t] = f; }, listeners, getBoundingClientRect: () => ({ bottom: 40, left: 100 }), offsetWidth: 250, ...extra };
  };
  let realClicks = 0;
  const pop = el({ hidden: true });
  const els = { yields: el(), topbar: el(), turn: el(), "search-input": el(), "btn-share-top": el(), "btn-share": el({ click() { realClicks++; pop.hidden = false; } }), "share-pop": pop };
  const saved = Object.fromEntries(["document", "matchMedia", "addEventListener", "innerWidth", "requestAnimationFrame"].map((k) => [k, globalThis[k]]));
  Object.assign(globalThis, {
    document: { getElementById: (id) => els[id] ?? null, querySelector: () => null, addEventListener() {} },
    matchMedia: () => ({ matches: false, addEventListener() {} }), addEventListener() {}, innerWidth: 400, requestAnimationFrame: () => 1,
  });
  try {
    const { renderTopbar } = await import("./topbar.js");
    renderTopbar(nation.nation ? nation : { nation: {} });
    const share = els["btn-share-top"];
    assert.equal(share.dataset.wired, "1");
    // a plain click opens the real popover and puts it under this button
    share.listeners.click();
    assert.equal(realClicks, 1);
    assert.equal(pop.style.top, "48px");
    // a press while it is open (it closes itself on the press), then the click: nothing opens again
    pop.hidden = false;
    share.listeners.pointerdown();
    pop.hidden = true;
    share.listeners.click();
    assert.equal(realClicks, 1);
    // the flag resets: the next click opens it
    share.listeners.click();
    assert.equal(realClicks, 2);
  } finally {
    for (const [k, v] of Object.entries(saved)) { if (v === undefined) delete globalThis[k]; else globalThis[k] = v; }
  }
});

test("GDP report: the 城市 board ranks the cities' own figures (city_economy), skips cities without them, and says each year", () => {
  const cities = JSON.parse(readFileSync(here("../../data/cities.json"), "utf8"));
  const states = JSON.parse(readFileSync(here("../../data/states.json"), "utf8"));
  const rep = buildReport("gold", { nation, states, cities });
  const [abs, rel] = rep.boards.modes;
  assert.equal(abs.id, "abs");
  assert.equal(rel.id, "rel");
  assert.ok(abs.metros.length >= 8 && rel.metros.length >= 8, "the 城市 tab has rows");
  assert.ok(abs.states.length > 0);
  const gdp = (c) => (Number.isFinite(c.city_economy?.gdp_yi) ? c.city_economy.gdp_yi : null);
  const top = cities.filter((c) => gdp(c) != null).sort((a, b) => gdp(b) - gdp(a)).slice(0, abs.metros.length);
  assert.deepEqual(abs.metros.map((r) => r.ref), top.map((c) => c.id));
  abs.metros.forEach((r, i) => {
    assert.equal(r.value, gdp(top[i]) * 1e8); // the city's own figure, in 元
    assert.match(r.sub, new RegExp(`^${top[i].city_economy.year} 年`));
    if (i) assert.ok(r.value <= abs.metros[i - 1].value);
  });
  // a city with no figure is never ranked (not as 0, not at all)
  const bare = cities.filter((c) => gdp(c) == null);
  assert.ok(bare.length > 0);
  const all = buildReport("gold", { nation, states, cities: cities.map((c) => (gdp(c) == null ? c : { ...c, city_economy: null })) });
  assert.equal(all.boards.modes[0].metros.length, 0);
  assert.ok(rep.boards.modes[0].cityHint);
});

test("the header links to the pages beside the map, the English one labelled English", () => {
  const html = readFileSync(here("../../index.html"), "utf8");
  const links = [...html.matchAll(/<a class="tb-link[^"]*" href="([^"]+)"[^>]*>([^<]+)<\/a>/g)].map((m) => [m[1], m[2]]);
  assert.deepEqual(links, [["rank/", "城市排行"], ["data/", "开放数据"], ["c/", "全部城市"], ["en/", "English"]]);
});
