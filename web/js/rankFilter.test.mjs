// The ranking page's filter bar: province select hides other provinces' rows, city search marks and scrolls to a row.
// Run: node --test civ/web/js/rankFilter.test.mjs
import test from "node:test";
import assert from "node:assert/strict";

function setup() {
  const mk = (prov, name) => {
    const cls = new Set();
    return { hidden: false, dataset: { prov, name }, scrolled: 0, classList: { add: (c) => cls.add(c), remove: (c) => cls.delete(c), has: (c) => cls.has(c) }, scrollIntoView() { this.scrolled++; } };
  };
  const rows = [mk("广东", "广州"), mk("广东", "深圳"), mk("浙江", "杭州"), mk("浙江", "宁波")];
  const field = (extra) => ({ value: "", textContent: "", listeners: {}, addEventListener(t, f) { this.listeners[t] = f; }, ...extra });
  const els = { "rk-bar": { hidden: true }, "rk-prov": field(), "rk-find": field(), "rk-status": field() };
  const table = { querySelectorAll: () => rows };
  const doc = { getElementById: (id) => els[id] ?? null, querySelectorAll: () => rows, querySelector: () => table };
  return { doc, rows, els };
}
// rankFilter.js wires itself when a document exists, so each test imports a fresh copy (unique query) with its stub in place.
let n = 0;
async function load(doc) {
  const saved = globalThis.document;
  globalThis.document = doc;
  try { await import(`./rankFilter.js?t=${n++}`); } finally { if (saved === undefined) delete globalThis.document; else globalThis.document = saved; }
}

test("the bar shows up, and picking a province hides the other provinces' rows and counts the rest", async () => {
  const { doc, rows, els } = setup();
  await load(doc);
  assert.equal(els["rk-bar"].hidden, false);
  els["rk-prov"].value = "浙江";
  els["rk-prov"].listeners.change();
  assert.deepEqual(rows.map((r) => r.hidden), [true, true, false, false]);
  assert.equal(els["rk-status"].textContent, "浙江：2 个城市");
  els["rk-prov"].value = "";
  els["rk-prov"].listeners.change();
  assert.deepEqual(rows.map((r) => r.hidden), [false, false, false, false]);
  assert.equal(els["rk-status"].textContent, "");
});

test("city search marks and scrolls to the first visible match; no match says so; an empty box clears", async () => {
  const { doc, rows, els } = setup();
  await load(doc);
  els["rk-find"].value = "深圳";
  els["rk-find"].listeners.input();
  assert.ok(rows[1].classList.has("rk-hit"));
  assert.equal(rows[1].scrolled, 1);
  // a hidden row is never a hit
  els["rk-prov"].value = "浙江";
  els["rk-prov"].listeners.change();
  assert.ok(!rows[1].classList.has("rk-hit"));
  els["rk-find"].value = "深圳";
  els["rk-find"].listeners.input();
  assert.equal(els["rk-status"].textContent, "没有找到“深圳”");
  els["rk-find"].value = "宁";
  els["rk-find"].listeners.input();
  assert.ok(rows[3].classList.has("rk-hit"));
  els["rk-find"].value = "  ";
  els["rk-find"].listeners.input();
  assert.ok(!rows[3].classList.has("rk-hit"));
});

test("Enter in the search box searches without submitting", async () => {
  const { doc, rows, els } = setup();
  await load(doc);
  els["rk-find"].value = "杭州";
  let prevented = false;
  els["rk-find"].listeners.keydown({ key: "Enter", preventDefault() { prevented = true; } });
  assert.ok(prevented);
  assert.ok(rows[2].classList.has("rk-hit"));
});
