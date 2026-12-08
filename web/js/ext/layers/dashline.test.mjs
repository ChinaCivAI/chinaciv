// Run: node --test civ/web/js/ext/layers/dashline.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { drawDashLine, DASH_COLOR } from "./dashline.js";

function mockCtx() {
  const calls = [];
  const rec = (n) => (...a) => calls.push([n, ...a]);
  const ctx = { calls, setLineDash: rec("dash"), save: rec("save"), restore: rec("restore"),
    beginPath: rec("begin"), moveTo: rec("move"), lineTo: rec("line"), stroke: rec("stroke") };
  return ctx;
}

test("nothing is drawn for no segments", () => {
  for (const segs of [undefined, null, []]) {
    const ctx = mockCtx();
    assert.equal(drawDashLine(ctx, segs, 1), 0);
    assert.equal(ctx.calls.length, 0);
  }
});

test("each segment is one dashed gold stroke", () => {
  const ctx = mockCtx();
  const segs = [{ id: 1, pts: [[0, 0], [10, 0], [10, 10]] }, { id: 2, pts: [[5, 5]] }, { id: 3, pts: [[1, 1], [2, 2]] }];
  for (let i = 4; i <= 10; i++) segs.push({ id: i, pts: [[i, 0], [i, 1]] });
  assert.equal(drawDashLine(ctx, segs, 2), 9);
  assert.equal(ctx.calls.filter((c) => c[0] === "stroke").length, 9);
  assert.equal(ctx.strokeStyle, DASH_COLOR);
  assert.deepEqual(ctx.calls.find((c) => c[0] === "dash").slice(1), [[2.5, 1.75]]);
});

test("nothing is drawn unless there are exactly ten segments", () => {
  for (const n of [9, 11]) {
    const ctx = mockCtx();
    const segs = Array.from({ length: n }, (_, i) => ({ id: i, pts: [[i, 0], [i, 1]] }));
    assert.equal(drawDashLine(ctx, segs, 1), 0);
    assert.equal(ctx.calls.length, 0);
  }
});
