// Island-group and sea names (world.json `map_labels`, written by pipeline/build/world.py): always on, no switch.
// Island labels sit at approximate reference points (see ISLAND_REFERENCE_POINTS there), beside the island's own hex;
// a label-only place (曾母暗沙, a submerged shoal) gets a small ring at its point instead of a hex. Labels are set in
// screen px, so they read the same at every zoom, and each takes the first spot that is clear of the city banners, the
// province names and the labels already placed; a label with no clear spot is left out at that zoom.
import { SERIF } from "../../fonts.js";

const overlaps = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];

/** The first candidate box [x0, y0, x1, y1] that overlaps none of `blocked`, or null. */
export function pickSpot(candidates, blocked) {
  for (const c of candidates) if (!blocked.some((b) => overlaps(c, b))) return c;
  return null;
}

/** Candidate boxes (css px) for a label of size tw × th at screen point (sx, sy); `r` = clearance from the point. */
export function candidates(kind, sx, sy, tw, th, r) {
  const box = (cx, cy) => [cx - tw / 2, cy - th / 2, cx + tw / 2, cy + th / 2];
  if (kind === "sea") {
    // centred in its stretch of water, else nudged sideways or up and down
    const dx = tw * 0.6, dy = th * 1.3;
    return [box(sx, sy), box(sx + dx, sy), box(sx - dx, sy), box(sx, sy + dy), box(sx, sy - dy)];
  }
  // islands: below, right, left, above their hex; then the same a little further out
  const out = [];
  for (const d of [r, r + 14]) {
    out.push(box(sx, sy + d + th / 2), box(sx + d + tw / 2, sy), box(sx - d - tw / 2, sy), box(sx, sy - d - th / 2));
  }
  return out;
}

const STYLE = {
  sea: { px: 15, spacing: 0.45, italic: true, fill: "rgba(196,222,242,0.82)", stroke: "rgba(10,28,48,0.55)" },
  island: { px: 12.5, spacing: 0.08, italic: false, fill: "rgba(255,246,222,0.92)", stroke: "rgba(25,18,10,0.7)" },
};

/** Draw the labels (static layer draw()). `blocked` = css-px boxes to keep clear of (city banners); `stateRects` =
 * the province names of the last render ({x, y, hw, hh} in world km; they are drawn above this layer). */
export function drawGeoNames(ctx, vp, o, labels, blocked = [], stateRects = []) {
  const drawn = []; // [{text, box}] for the browser checks
  if (!labels?.length) return drawn;
  o.screen();
  const placed = [...blocked];
  const spaced = "letterSpacing" in ctx;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.lineJoin = "round";
  for (const r of stateRects || []) {
    const [ax, ay] = o.toScreen(r.x - r.hw, r.y - r.hh), [bx, by] = o.toScreen(r.x + r.hw, r.y + r.hh);
    placed.push([ax, ay, bx, by]);
  }
  // Seas first (larger, fixed in open water), then islands.
  const order = [...labels].sort((a, b) => (a.kind === "sea" ? 0 : 1) - (b.kind === "sea" ? 0 : 1));
  for (const l of order) {
    const st = STYLE[l.kind] || STYLE.island;
    const [sx, sy] = o.toScreen(l.x, l.y);
    if (sx < -200 || sy < -100 || sx > vp.cssW + 200 || sy > vp.cssH + 100) continue;
    const gap = st.px * st.spacing;
    ctx.font = `${st.italic ? "italic " : "bold "}${st.px}px ${SERIF}`;
    const chars = [...l.text];
    const tw = chars.reduce((s, ch) => s + ctx.measureText(ch).width, 0) + gap * (chars.length - 1);
    const th = st.px * 1.1;
    const r = Math.max(o.Rpx * 0.95, 4) + 3;
    const spot = pickSpot(candidates(l.kind, sx, sy, tw, th, r), placed);
    if (l.marker) {
      ctx.beginPath();
      ctx.arc(sx, sy, 3, 0, Math.PI * 2);
      ctx.lineWidth = 2.5;
      ctx.strokeStyle = st.stroke;
      ctx.stroke();
      ctx.lineWidth = 1.2;
      ctx.strokeStyle = st.fill;
      ctx.stroke();
    }
    if (!spot) continue;
    placed.push(spot);
    drawn.push({ text: l.text, box: spot.map((v) => Math.round(v)) });
    const cx = (spot[0] + spot[2]) / 2, cy = (spot[1] + spot[3]) / 2;
    ctx.lineWidth = Math.max(2.5, st.px * 0.22);
    ctx.strokeStyle = st.stroke;
    ctx.fillStyle = st.fill;
    if (spaced) {
      ctx.letterSpacing = `${gap.toFixed(1)}px`;
      ctx.strokeText(l.text, cx + gap / 2, cy); // letterSpacing also pads after the last glyph
      ctx.fillText(l.text, cx + gap / 2, cy);
      ctx.letterSpacing = "0px";
    } else {
      let x = cx - tw / 2;
      ctx.textAlign = "left";
      for (const ch of chars) {
        ctx.strokeText(ch, x, cy);
        ctx.fillText(ch, x, cy);
        x += ctx.measureText(ch).width + gap;
      }
      ctx.textAlign = "center";
    }
  }
  o.world();
  return drawn;
}
