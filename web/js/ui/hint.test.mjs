import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const src = readFileSync(fileURLToPath(new URL("./hint.js", import.meta.url)), "utf8");

// A bare-bones browser: just what hint.js touches.
function setup(hash = "", seen = false) {
  const listeners = {};
  const store = new Map(seen ? [["chinaciv.hint.v1", "1"]] : []);
  const body = { kids: [], appendChild(n) { this.kids.push(n); } };
  const el = () => {
    const cls = new Set();
    const o = { id: "", className: "", attrs: {}, listeners: {}, textContent: "", classList: { add: (c) => cls.add(c), has: (c) => cls.has(c) },
      setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(t, f) { this.listeners[t] = f; }, contains: (n) => n === o, remove() { o.removed = true; } };
    return o;
  };
  Object.assign(globalThis, {
    location: { hash }, localStorage: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) },
    document: { body, createElement: el, getElementById: (id) => body.kids.find((k) => k.id === id) ?? null },
    addEventListener: (t, f) => { (listeners[t] ||= new Set()).add(f); }, removeEventListener: (t, f) => listeners[t]?.delete(f),
  });
  return { body, listeners, store };
}
async function load() { return (await import(`./hint.js?${Math.random()}`)).showFirstHint; }

test("the hint says what the map is made of, and has no timeout", () => {
  assert.match(src, /用官方统计数据画成的中国六边形地图 · 点任一城市看数据/);
  assert.doesNotMatch(src, /SHOW_MS|setTimeout\(stop/);
});

test("it shows once and stays until a first tap, wheel or key", async () => {
  const env = setup();
  const show = await load();
  show();
  const hint = env.body.kids[0];
  assert.equal(hint.textContent, "用官方统计数据画成的中国六边形地图 · 点任一城市看数据");
  assert.equal(env.store.get("chinaciv.hint.v1"), "1");
  await new Promise((r) => setTimeout(r, 50)); // no timer clears it
  assert.equal(hint.classList.has("gone"), false);
  for (const t of ["pointerdown", "wheel", "keydown"]) assert.equal(env.listeners[t]?.size, 1, `${t} listener`);
  const [stop] = env.listeners.pointerdown;
  stop({ type: "pointerdown", target: hint }); // a tap on the hint itself is left to its click handler
  assert.equal(hint.classList.has("gone"), false);
  stop({ type: "pointerdown", target: {} });
  assert.equal(hint.classList.has("gone"), true);
  for (const t of ["pointerdown", "wheel", "keydown"]) assert.equal(env.listeners[t].size, 0);
});

test("it shows for a link with a #city= hash, and is skipped for a browser that has seen it", async () => {
  let env = setup("#city=110000");
  (await load())();
  assert.equal(env.body.kids.length, 1);
  assert.equal(env.store.get("chinaciv.hint.v1"), "1");
  env = setup("", true);
  (await load())();
  assert.equal(env.body.kids.length, 0);
});
