// Unit tests for the World Heritage layer: the keyword motif rule, the tooltip, and the file's own rule text.
// Run: node --test civ/web/js/ext/layers/wonders.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { worldHeritageMotif, wonderMotif } from "./model.js";
import { tips } from "./tips.js";

const doc = JSON.parse(readFileSync(new URL("../../../data/wonders.json", import.meta.url), "utf8"));
const w = (name, kind = "landmark") => ({ rule: "world_heritage", name, kind });

test("motif rule: pagoda, grotto, gate; natural sites get peak or forest", () => {
  assert.equal(worldHeritageMotif(w("大雁塔")), "pagoda");
  assert.equal(worldHeritageMotif(w("天坛")), "gate");
  assert.equal(worldHeritageMotif(w("莫高窟")), "grotto");
  assert.equal(worldHeritageMotif(w("大足石刻")), "grotto");
  assert.equal(worldHeritageMotif(w("黄山", "natural")), "peak");
  assert.equal(worldHeritageMotif(w("九寨沟", "natural")), "forest");
  assert.equal(wonderMotif(w("故宫")), "gate");
});

test("the file only produces motifs from the new set", () => {
  const ok = new Set(["pagoda", "gate", "grotto", "peak", "forest"]);
  for (const x of doc.wonders) assert.ok(ok.has(worldHeritageMotif(x)), x.name);
});

test("wonder tooltip: escaped, names the city, says the place is schematic, shows no field we lack", () => {
  const m = { wonders: [{ data: { id: "a", city_code: "1" } }, { data: { id: "b", name: "天坛", city_code: "1" } }] };
  const html = tips.wonder({ id: "a", name: "故宫<b>", category: "文化", year: "1987, 2004", location: "北京市", city: "北京市", city_code: "1",
    urls: { unesco: "https://whc.unesco.org/en/list/439/", mct: null } }, m);
  assert.match(html, /故宫&lt;b&gt;/);
  assert.match(html, /世界文化遗产/);
  assert.match(html, /列入年份 <b>1987、2004<\/b>/);
  assert.match(html, /位置为示意：图标按所在的北京市标注，不是遗产的实际位置/);
  assert.match(html, /同一城市还有 1 处：天坛/);
  assert.doesNotMatch(html, /文化和旅游部数据服务 /);
  assert.doesNotMatch(html, /undefined|null/);
});

test("wonders.json: no coordinates, rule sentence carries the counts", () => {
  const c = doc.counts;
  assert.equal(c.placed + c.unplaced, c.total);
  assert.ok(doc.rule.includes(`全部 ${c.total} 处`) && doc.rule.includes(`其中 ${c.placed} 处`));
  for (const x of doc.wonders) assert.ok(!("x" in x || "y" in x || "lat" in x || "lon" in x), x.name);
});
