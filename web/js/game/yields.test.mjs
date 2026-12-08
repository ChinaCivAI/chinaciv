import { test } from "node:test";
import assert from "node:assert/strict";
import { COVER } from "../terrain.js";
import { makeTerrain } from "./terrain.js";
import { tileYield, centreYield } from "./yields.js";

const cells = [
  [{ cover: COVER.CROP }, "grassland", [2, 0, 0], [2, 1, 0]],
  [{ cover: COVER.GRASS }, "plains", [1, 1, 0], [2, 1, 0]],
  [{ cover: COVER.BARREN }, "desert", [0, 0, 0], [2, 1, 0]],
  [{ cover: COVER.ICE }, "snow", [0, 0, 0], [2, 1, 0]],
  [{ cover: COVER.WETLAND }, "marsh", [0, 0, 0], [2, 1, 0]],
  [{ cover: COVER.MIXED }, "forest", [1, 1, 0], [2, 1, 0]],
  [{ relief: 1 }, "hills", [0, 2, 0], [2, 2, 0]],
  [{ relief: 3 }, "mountain", [0, 0, 0], [2, 1, 0]],
  [{ owner: -1, water: 2 }, "coast", [1, 0, 1], [2, 1, 1]],
  [{ owner: 1, water: 3 }, "lake", [2, 0, 1], [2, 1, 1]],
  [{ owner: -1, water: 1 }, "ocean", [0, 0, 0], [2, 1, 0]],
  [{ owner: -2 }, "foreign", [0, 0, 0], [2, 1, 0]],
];
const t = makeTerrain({
  owner: cells.map(([c]) => c.owner ?? 0), water: cells.map(([c]) => c.water ?? 0),
  relief: cells.map(([c]) => c.relief ?? 0), cover: cells.map(([c]) => c.cover ?? 0),
});

test("tileYield follows the design table", () => {
  cells.forEach(([, kind, [food, production, gold]], i) => {
    assert.equal(t.kind(i), kind);
    assert.deepEqual(tileYield(t, i), { food, production, gold }, kind);
  });
});

test("centreYield raises a tile to at least 2 food and 1 production", () => {
  cells.forEach(([, kind, , [food, production, gold]], i) => {
    assert.deepEqual(centreYield(t, i), { food, production, gold }, kind);
  });
});
