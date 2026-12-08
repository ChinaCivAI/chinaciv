// Rules 1: two whole-game runs. Numbers are worked out by hand in the comments.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { makeGrid } from "../hex.js";
import { COVER } from "../terrain.js";
import { createGame, addUnit, serialize, deserialize } from "./state.js";
import { applyAction, replay } from "./turn.js";
import { makeTerrain, landCost } from "./terrain.js";
import { distance } from "./hexmath.js";
import { RULES } from "./rules.js";

const ok = (r, what) => { assert.equal(r.ok, true, `${what}: ${r.error}`); return r.state; };

test("rules.js is one frozen object", () => {
  assert.equal(Object.isFrozen(RULES), true);
  assert.equal(Object.isFrozen(RULES.growth), true);
  assert.equal(RULES.minCityDistance, 4);
  assert.equal(RULES.freeUnits, 3);
  assert.equal(RULES.sight, 2);
  assert.throws(() => { "use strict"; RULES.minCityDistance = 3; });
});

test("a 20x20 game, 60 turns: grows, builds, expands, pays, saves and replays", () => {
  const grid = makeGrid({ radius: 25, cols: 20, rows: 20 });
  const n = 400;
  const w = { owner: Array(n).fill(0), water: Array(n).fill(0), relief: Array(n).fill(0), cover: Array(n).fill(COVER.CROP) };
  // city at 210 (col 10, row 10). E 211 mountain, SE 230 lake, SW 229 hills, W 209 forest, NW 189 and NE 190 cropland.
  w.relief[211] = 3;
  w.water[230] = 3;
  w.relief[229] = 1;
  w.cover[209] = COVER.EVERGREEN;
  const terrain = makeTerrain(w);
  const ctx = { grid, terrain, costFn: () => landCost(terrain), blocked: () => () => false };
  let s = createGame({ seed: "w", grid, players: [{ id: "p1", kind: "human", name: "玩家" }] });
  const settler = addUnit(s, { owner: "p1", cell: 210, type: "settler" }); s = settler.state;
  const warrior = addUnit(s, { owner: "p1", cell: 190, type: "warrior" }); s = warrior.state;
  const initial = s;

  s = ok(applyAction(s, { type: "foundCity", unitId: settler.id }, ctx), "found");
  const cid = 3;
  assert.deepEqual(s.cities[cid].tiles, [189, 190, 209, 210, 229, 230]); // the mountain is left out
  assert.deepEqual(s.cities[cid].worked, [230]); // food 2 and a gold from the lake beats the cropland
  s = ok(applyAction(s, { type: "setQueue", cityId: cid, queue: [{ kind: "unit", id: "warrior" }, { kind: "building", id: "monument" }, { kind: "unit", id: "settler" }] }, ctx), "queue");

  // Size 1: food 2 (centre) + 2 (lake) = 4, eaten 2, surplus 2. Production 1 (centre) + 3 (palace) = 4. Gold 1 (lake) + 3 (palace) = 4.
  // Science 1 + 3 = 4. Culture 1 (palace). Step k below = the k-th endTurn of the single player.
  const at = {};
  for (let k = 1; k <= 60; k++) {
    s = ok(applyAction(s, { type: "endTurn" }, ctx), `turn ${k}`);
    at[k] = s;
    assert.ok(s.players[0].gold >= 0, `gold at step ${k}`);
  }
  const c = (k) => at[k].cities[cid];
  // Growth 1 -> 2 needs 15 food: 2 per step, 16 at step 8 -> size 2, 1 left over.
  assert.deepEqual([c(7).pop, c(7).food], [1, 14]);
  assert.deepEqual([c(8).pop, c(8).food], [2, 1]);
  // Size 2 (worked: lake + 189): still +2 a turn; box 22: 1 + 2m >= 22 at m = 11, step 19 -> size 3, 1 over.
  assert.deepEqual([c(18).pop, c(18).food], [2, 21]);
  assert.deepEqual([c(19).pop, c(19).food], [3, 1]);
  // Warrior (40) at 4 a turn: step 10. Monument (40): step 20. Both leave 0 behind.
  assert.equal(Object.values(at[9].units).filter((u) => u.type === "warrior").length, 1);
  assert.equal(Object.values(at[10].units).filter((u) => u.type === "warrior").length, 2);
  assert.deepEqual([c(10).production, c(10).queue.length], [0, 2]);
  assert.deepEqual(c(19).buildings, []);
  assert.deepEqual(c(20).buildings, ["monument"]);
  assert.deepEqual([c(20).production, c(20).queue.length], [0, 1]);
  // Step 20 still grows (the monument heads the queue then): food 1 + 2 = 3. From step 21 the settler heads the queue:
  // growth stops (food stays 3, size stays 3) and the surplus of 2 joins the 4 produced: 6 a turn.
  assert.deepEqual([c(20).pop, c(20).food], [3, 3]);
  assert.deepEqual([c(21).pop, c(21).food, c(21).production], [3, 3, 6]);
  assert.deepEqual([c(37).pop, c(37).food, c(37).production], [3, 3, 102]);
  // 106 needed: step 38 (108), 2 left; size 3 >= 2 so it completes; size is unchanged.
  assert.equal(Object.values(at[37].units).filter((u) => u.type === "settler").length, 0);
  assert.equal(Object.values(at[38].units).filter((u) => u.type === "settler").length, 1);
  assert.deepEqual([c(38).pop, c(38).production, c(38).queue.length], [3, 2, 0]);
  assert.equal(c(60).production, 2); // empty queue: nothing piles up
  // Borders: culture 1 a turn (palace) -> 15 at step 15: first hex (cost 15), 0 left; then +1 until step 20 (5),
  // then 3 a turn (palace 1 + monument 2): cost 24 for the second hex: 5 + 3m >= 24 at m = 7, step 27 (26 - 24 = 2 left);
  // third hex costs 15 + floor(16^1.1 = 21.1) = 36: 2 + 3m >= 36 at m = 12, step 39.
  assert.deepEqual([c(14).cultureTiles, c(14).culture], [0, 14]);
  assert.deepEqual([c(15).cultureTiles, c(15).culture], [1, 0]);
  assert.equal(c(15).tiles.length, 7);
  assert.ok(c(15).tiles.includes(169)); // ring-2, lowest index; every free hex scores 2
  assert.deepEqual([c(20).cultureTiles, c(20).culture], [1, 5]);
  assert.deepEqual([c(26).cultureTiles, c(26).culture], [1, 23]);
  assert.deepEqual([c(27).cultureTiles, c(27).culture], [2, 2]);
  assert.deepEqual([c(38).cultureTiles, c(39).cultureTiles], [2, 3]);
  assert.ok(c(60).tiles.every((t, i, a) => i === 0 || a[i - 1] < t));
  assert.ok(c(60).tiles.every((t) => distance(grid, 210, t) <= 3));
  // Gold: +4 a turn; the monument's upkeep of 1 starts in step 20 (it is built in that step); 3 units are free.
  assert.equal(at[19].players[0].gold, 76);
  assert.equal(at[20].players[0].gold, 79);
  assert.equal(at[21].players[0].gold, 82);
  assert.equal(at[60].players[0].gold, 79 + 40 * 3);
  // Culture and science pools: culture 1 x 20 + 3 x 40; science 4 a turn at size 1, then +1 per citizen.
  assert.equal(at[60].players[0].culture, 20 + 3 * 40);
  assert.equal(at[8].players[0].science, 4 * 8);
  // Round trip and replay.
  const back = deserialize(serialize(s));
  assert.equal(back.ok, true);
  assert.deepEqual(back.state, s);
  const rp = replay(initial, s.log.map((e) => e.action), ctx);
  assert.equal(rp.ok, true);
  assert.equal(serialize(rp.state), serialize(s));
  assert.equal(s.turn, 61);
});

test("the real map: a settler on 西安 founds a city and 30 turns run", () => {
  const dir = new URL("../../data/", import.meta.url);
  const w = JSON.parse(readFileSync(new URL("world.json", dir), "utf8"));
  const cities = JSON.parse(readFileSync(new URL("cities.json", dir), "utf8"));
  const grid = makeGrid(w.grid);
  const terrain = makeTerrain(w);
  const xa = cities.find((x) => x.name_zh === "西安");
  assert.ok(xa, "西安 is not in cities.json");
  let cell = xa.cell;
  if (!terrain.inPlay(cell)) {
    let best = -1;
    for (let i = 0; i < grid.cols * grid.rows; i++) {
      if (!terrain.inPlay(i)) continue;
      if (best < 0 || distance(grid, cell, i) < distance(grid, cell, best)) best = i;
    }
    cell = best;
  }
  const ctx = { grid, terrain, costFn: () => landCost(terrain), blocked: () => () => false, cityName: () => "西安" };
  let s = createGame({ seed: "xian", grid, players: [{ id: "p1", kind: "human", name: "秦" }] });
  const st = addUnit(s, { owner: "p1", cell, type: "settler" }); s = st.state;
  s = addUnit(s, { owner: "p1", cell, type: "warrior" }).state;
  s = ok(applyAction(s, { type: "foundCity", unitId: st.id }, ctx), "found");
  const city = Object.values(s.cities)[0];
  assert.equal(city.name, "西安");
  assert.equal(city.capital, true);
  assert.ok(city.tiles.includes(cell) && city.worked.length === 1);
  s = ok(applyAction(s, { type: "setQueue", cityId: city.id, queue: [{ kind: "unit", id: "scout" }, { kind: "building", id: "monument" }] }, ctx), "queue");
  for (let k = 0; k < 30; k++) s = ok(applyAction(s, { type: "endTurn" }, ctx), `turn ${k + 1}`);
  const c = s.cities[city.id];
  assert.ok(c.pop >= 1 && c.tiles.every((t) => terrain.workable(t, grid)));
  assert.ok(s.players[0].gold >= 0);
  assert.equal(s.turn, 31);
  assert.equal(deserialize(serialize(s)).ok, true);
});
