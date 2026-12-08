// Line of sight and fog of war. Fog per player: Uint8Array(cols * rows), 0 never seen, 1 seen before, 2 visible now.
import { disk, line } from "./hexmath.js";

// blocksFn(cell) → boolean is pluggable; Civilization's exact sight rule will replace it later.
export function visibleFrom(grid, cell, range, blocksFn) {
  const out = [];
  for (const t of disk(grid, cell, range)) {
    const path = line(grid, cell, t);
    let clear = true;
    for (let k = 1; k < path.length - 1; k++) if (blocksFn(path[k])) { clear = false; break; }
    if (clear) out.push(t);
  }
  return out;
}

export function refreshFog(fog, visibleCells) {
  const out = new Uint8Array(fog.length);
  for (let i = 0; i < fog.length; i++) out[i] = fog[i] === 2 ? 1 : fog[i];
  for (const c of visibleCells) out[c] = 2;
  return out;
}

// Run-length text: "<value>x<count>" runs joined by commas, e.g. "0x5,2x3,1x3,0x14629".
export function encodeFog(fog) {
  const runs = [];
  for (let i = 0; i < fog.length;) {
    let j = i;
    while (j < fog.length && fog[j] === fog[i]) j++;
    runs.push(`${fog[i]}x${j - i}`);
    i = j;
  }
  return runs.join(",");
}

export function decodeFog(string, size) {
  const out = new Uint8Array(size);
  let pos = 0;
  if (string !== "") {
    for (const run of string.split(",")) {
      const m = /^([0-2])x(\d+)$/.exec(run);
      if (!m) throw new Error(`bad fog run: ${run}`);
      const n = Number(m[2]);
      if (pos + n > size) throw new Error("fog longer than size");
      out.fill(Number(m[1]), pos, pos + n);
      pos += n;
    }
  }
  if (pos !== size) throw new Error("fog shorter than size");
  return out;
}
