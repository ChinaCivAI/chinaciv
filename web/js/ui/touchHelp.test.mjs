import test from "node:test";
import assert from "node:assert/strict";
import { TOUCH_ROWS, touchHelpHtml } from "./touchHelp.js";

test("touch help names tapping a city, pinching to zoom and dragging to pan, in Chinese only", () => {
  const html = touchHelpHtml();
  assert.match(html, /轻点城市/);
  assert.match(html, /捏合缩放/);
  assert.match(html, /拖动平移/);
  assert.doesNotMatch(html.replace(/<[^>]*>/g, ""), /[A-Za-z]/);
  assert.ok(TOUCH_ROWS.length >= 3);
});
