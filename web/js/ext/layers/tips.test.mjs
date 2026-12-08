// Unit tests for the hub tooltips: short first-line numbers, the source's own digits kept in the last line.
// Run: node --test civ/web/js/ext/layers/tips.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { tips } from "./tips.js";

const m = { data: { infrastructure: { airports: new Array(259) } }, airports: [], ports: [] };
const airport = { id: "a1", name: "测试机场", province: "广东省", city: "广州市", rank: 1, year: 2023, passengers: 52734934, cargo_t: 1600347.678, movements: 456104 };

test("airport tooltip rounds to one decimal and keeps the source digits", () => {
  const html = tips.airport(airport, m);
  assert.match(html, /<b>5273\.5 万人次<\/b>/);
  assert.match(html, /货邮吞吐量 160\.0 万吨/);
  assert.match(html, /原表数值：旅客 5273\.4934 万人次；货邮 1,600,347\.678 吨/);
});

test("a small airport's cargo stays in whole 吨, and a missing value is 无数据, never 0", () => {
  const small = tips.airport({ ...airport, cargo_t: 52.4, passengers: null }, m);
  assert.match(small, /货邮吞吐量 52 吨/);
  assert.match(small, /<b>无数据<\/b>/);
  const none = tips.airport({ ...airport, cargo_t: null }, m);
  assert.match(none, /货邮吞吐量 无数据/);
});
