import { test } from "node:test";
import assert from "node:assert/strict";
import { UNITS, BUILDINGS } from "./catalog.js";

test("units match the design table", () => {
  const rows = {
    // id: [name, cost, layer, moves, strength, ranged, range, requires]
    settler: ["移民", 106, "civilian", 2, 0, 0, 0, null],
    worker: ["工匠", 70, "civilian", 2, 0, 0, 0, null],
    scout: ["斥候", 25, "military", 2, 5, 0, 0, null],
    warrior: ["步卒", 40, "military", 2, 8, 0, 0, null],
    archer: ["弓手", 40, "military", 2, 5, 7, 2, "archery"],
    spearman: ["戈兵", 56, "military", 2, 11, 0, 0, "bronze_working"],
    chariot: ["战车", 56, "military", 4, 6, 10, 2, "the_wheel"],
    horseman: ["骑兵", 75, "military", 4, 12, 0, 0, "horseback_riding"],
    swordsman: ["剑士", 75, "military", 2, 14, 0, 0, "iron_working"],
    catapult: ["抛石机", 75, "military", 2, 7, 8, 2, "mathematics"],
  };
  assert.deepEqual(Object.keys(UNITS).sort(), Object.keys(rows).sort());
  for (const [id, [name_zh, cost, layer, moves, strength, ranged, range, requires]] of Object.entries(rows)) {
    assert.deepEqual(UNITS[id], { id, name_zh, cost, layer, moves, strength, ranged, range, requires }, id);
  }
});

test("buildings match the design table", () => {
  const rows = {
    monument: ["纪念碑", 40, 1, null, { culture: 2 }],
    granary: ["粮仓", 60, 1, "pottery", { food: 2 }],
    shrine: ["祠庙", 40, 1, "pottery", { culture: 1 }],
    library: ["书院", 75, 1, "writing", { sciencePer2Citizens: 1 }],
    walls: ["城墙", 75, 0, "masonry", { cityStrength: 5, cityHp: 50 }],
    barracks: ["兵营", 75, 1, "bronze_working", { startXp: 15 }],
    watermill: ["水碓", 75, 2, "the_wheel", { production: 2 }],
    market: ["集市", 100, 0, "currency", { goldPercent: 25, gold: 2 }],
  };
  assert.deepEqual(Object.keys(BUILDINGS).sort(), Object.keys(rows).sort());
  for (const [id, [name_zh, cost, upkeep, requires, effects]] of Object.entries(rows)) {
    assert.deepEqual(BUILDINGS[id], { id, name_zh, cost, upkeep, requires, effects }, id);
  }
});

test("the catalogs are frozen", () => {
  assert.throws(() => { "use strict"; UNITS.warrior.cost = 1; });
  assert.throws(() => { "use strict"; BUILDINGS.market.effects.gold = 9; });
});
