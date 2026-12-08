// The dash line (world.json `dash_line`, written by pipeline/build/world.py only when data/manual/scs_dash_line.json
// holds exactly 10 sourced segments; otherwise the list is empty and nothing is drawn). Thin dashed strokes in the
// map's border colour (the gold of the national outline), drawn above the water and below the labels at every zoom.

export const DASH_COLOR = "rgba(255,232,160,.85)";

/** Draw the segments ([{id, pts: [[x, y] map km, ...]}]) in world coordinates; `s` = css px per km. */
export function drawDashLine(ctx, segs, s) {
  if (!segs || segs.length !== 10) return 0;
  ctx.save();
  ctx.strokeStyle = DASH_COLOR;
  ctx.lineWidth = 1.6 / s;
  ctx.lineCap = "butt";
  ctx.lineJoin = "round";
  ctx.setLineDash([5 / s, 3.5 / s]);
  let n = 0;
  for (const seg of segs) {
    if (!seg?.pts || seg.pts.length < 2) continue;
    ctx.beginPath();
    ctx.moveTo(seg.pts[0][0], seg.pts[0][1]);
    for (let k = 1; k < seg.pts.length; k++) ctx.lineTo(seg.pts[k][0], seg.pts[k][1]);
    ctx.stroke();
    n++;
  }
  ctx.restore();
  return n;
}
