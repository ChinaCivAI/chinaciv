import test from "node:test";
import assert from "node:assert/strict";
import { initAnalytics, track } from "./analytics.js";

function fakeWindow(protocol, hostname = "civchina.vercel.app") {
  const added = [];
  return {
    added,
    location: { protocol, hostname },
    document: { createElement: () => ({ setAttribute(k, v) { this[k] = v; } }), head: { appendChild: (el) => added.push(el) } },
  };
}

test("http: no script, no va", () => {
  const g = fakeWindow("http:");
  initAnalytics(g);
  assert.equal(g.added.length, 0);
  assert.equal(g.va, undefined);
});

test("https: one deferred script, even when called twice, and va queues events", () => {
  const g = fakeWindow("https:");
  initAnalytics(g);
  initAnalytics(g);
  assert.equal(g.added.length, 1);
  assert.equal(g.added[0].src, "/_vercel/insights/script.js");
  assert.equal(g.added[0].defer, true);
  track("city_open", { code: "430100" }, g);
  assert.equal(g.vaq.length, 1);
  assert.deepEqual([...g.vaq[0]], ["event", { name: "city_open", data: { code: "430100" } }]);
});

test("track is safe without va and without data, and keeps only short strings and numbers", () => {
  assert.doesNotThrow(() => track("x", { a: 1 }, {}));
  assert.doesNotThrow(() => track("x", undefined, {}));
  const calls = [];
  const g = { va: (...a) => calls.push(a) };
  track("e", { s: "x".repeat(100), n: 7, o: { deep: 1 }, f: () => 1, u: undefined, nan: NaN }, g);
  assert.equal(calls[0][1].data.s.length, 40);
  assert.deepEqual(Object.keys(calls[0][1].data).sort(), ["n", "s"]);
  assert.doesNotThrow(() => track("e", {}, { va() { throw new Error("boom"); } }));
});

test("a window without document or location does not throw", () => {
  assert.doesNotThrow(() => initAnalytics({}));
  assert.doesNotThrow(() => initAnalytics({ location: { protocol: "https:" } }));
});

test("civ.roseocean.ai: the Cloudflare beacon instead of the Vercel script, once, and track stays a no-op", () => {
  const g = fakeWindow("https:", "civ.roseocean.ai");
  initAnalytics(g);
  initAnalytics(g);
  assert.equal(g.added.length, 1);
  assert.equal(g.added[0].src, "https://static.cloudflareinsights.com/beacon.min.js");
  assert.equal(JSON.parse(g.added[0]["data-cf-beacon"]).token, "e05fd33a33d14d7d81dce6c2809886ef");
  assert.equal(g.va, undefined);
  assert.doesNotThrow(() => track("city_open", { code: "430100" }, g));
});

test("chinaciv.ai: PostHog script once, events queued until it loads", () => {
  const g = fakeWindow("https:", "chinaciv.ai");
  initAnalytics(g);
  initAnalytics(g);
  const ph = g.added.filter((s) => String(s.src).includes("posthog"));
  assert.equal(ph.length, 1);
  track("city_open", { code: "430100", s: "x".repeat(99) }, g);
  assert.deepEqual(g._phq[0], ["city_open", { code: "430100", s: "x".repeat(40) }]);
});
