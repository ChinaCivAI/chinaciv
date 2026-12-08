// The two city tables on the panel and the city screen. Run: node --test "web/js/**/*.test.mjs"
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { houseItems, housePanelHtml, houseDockHtml, airPanelHtml, airDockHtml, houseTitle } from "./cityLiving.js";
import { economyHtml, econLinks } from "../ext/cityView/quxian.js";

const cities = JSON.parse(readFileSync(new URL("../../data/cities.json", import.meta.url), "utf8"));
const byName = (n) => cities.find((c) => c.name === n || c.name_full === n);
const bjCity = cities.find((c) => c.code === "110000");
const bjDoc = JSON.parse(readFileSync(new URL("../../data/city_detail_110000.json", import.meta.url), "utf8"));

test("house block: six values with one decimal, labelled as indices, scope note kept", () => {
  const h = bjCity.house_price_index;
  const items = houseItems(h);
  assert.equal(items.length, 6);
  assert.deepEqual(items.map((i) => i.text), ["100.0", "101.7", "103.5", "98.8", "97.8", "101.6"]);
  assert.match(houseTitle(h), /住宅销售价格指数 · 2023年12月/);
  const html = housePanelHtml(h) + houseDockHtml(h);
  assert.match(html, /这是指数，不是价格/);
  assert.match(html, /调查范围：各城市的市辖区，不包括县。/);
  assert.match(html, /环比（上月=100）/);
});

test("a city without a block gets nothing at all", () => {
  assert.equal(housePanelHtml(null), "");
  assert.equal(houseDockHtml(undefined), "");
  assert.equal(airPanelHtml(null), "");
  assert.equal(airDockHtml(undefined), "");
  assert.deepEqual(houseItems(null), []);
  assert.equal(cities.find((c) => c.code === "532900").house_price_index, null);
});

test("air block: the file's wording, ties say 并列, never a negative number", () => {
  const withAir = cities.filter((c) => c.air_quality_rank);
  assert.equal(withAir.length, 43);
  for (const c of withAir) {
    const html = airPanelHtml(c.air_quality_rank) + airDockHtml(c.air_quality_rank);
    assert.match(html, /168个重点城市中/);
    assert.ok(!/-\d/.test(html), c.name);
  }
  assert.match(airPanelHtml(byName("珠海市").air_quality_rank), /并列第10名/);
  assert.match(airDockHtml(byName("绵阳市").air_quality_rank), /注：\* 绵阳市科技城新区/);
  assert.ok(!/指数/.test(airPanelHtml(byName("昆明市").air_quality_rank)));
});

test("text from the file is escaped and only https links are made", () => {
  const h = { ...bjCity.house_price_index, source_table: "<b>x</b>", source_url: "javascript:alert(1)", note: "<i>n</i>" };
  const html = housePanelHtml(h);
  assert.ok(!html.includes("<b>x</b>") && !html.includes("<i>n</i>") && !html.includes("javascript:"));
});

test("北京 economy: 4-decimal 亿元 values, 无数据 for a blank cell, links to the printed tables", () => {
  const html = economyHtml(bjDoc);
  assert.match(html, /3,574\.3466/);
  assert.match(html, /174\.9748/);
  assert.match(html, /无数据/);
  const l = econLinks(bjDoc.economy);
  assert.match(l, /表3-10 ›/);
  assert.match(l, /年鉴目录/);
  assert.equal(econLinks({ source_url: "javascript:x", links: [{ label: "x", url: "ftp://x" }] }), "");
});
