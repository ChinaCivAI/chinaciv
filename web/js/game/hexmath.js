// Hex maths on the pointy-top odd-r grid of ../hex.js. Pure; takes any grid with {cols, rows}.

const NEIGHBOURS = [
  [[1, 0], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1]], // even rows
  [[1, 0], [1, 1], [0, 1], [-1, 0], [0, -1], [1, -1]], // odd rows
];
const CUBE_DIRS = [[1, 0], [0, 1], [-1, 1], [-1, 0], [0, -1], [1, -1]]; // (dq, dr) for d = 0..5

export function toCube(grid, i) {
  const col = i % grid.cols, row = Math.floor(i / grid.cols);
  const q = col - ((row - (row & 1)) >> 1);
  return { q, r: row, s: -q - row };
}

export function fromCube(grid, { q, r }) {
  const col = q + ((r - (r & 1)) >> 1);
  if (!Number.isInteger(col) || !Number.isInteger(r) || col < 0 || r < 0 || col >= grid.cols || r >= grid.rows) return -1;
  return r * grid.cols + col;
}

export function distance(grid, a, b) {
  const p = toCube(grid, a), q = toCube(grid, b);
  return Math.max(Math.abs(p.q - q.q), Math.abs(p.r - q.r), Math.abs(p.s - q.s));
}

export function neighbours(grid, i) {
  const c = i % grid.cols, r = Math.floor(i / grid.cols);
  const out = [];
  for (const [dc, dr] of NEIGHBOURS[r & 1]) {
    const nc = c + dc, nr = r + dr;
    if (nc >= 0 && nr >= 0 && nc < grid.cols && nr < grid.rows) out.push(nr * grid.cols + nc);
  }
  return out;
}

export function directionTo(grid, a, b) {
  const c = a % grid.cols, r = Math.floor(a / grid.cols);
  const row = NEIGHBOURS[r & 1];
  for (let d = 0; d < 6; d++) {
    const nc = c + row[d][0], nr = r + row[d][1];
    if (nc >= 0 && nr >= 0 && nc < grid.cols && nr < grid.rows && nr * grid.cols + nc === b) return d;
  }
  return -1;
}

export function ring(grid, i, radius) {
  if (radius === 0) return [i];
  const c = toCube(grid, i);
  // start radius steps in direction 4 (NW), then walk the six sides
  let q = c.q + CUBE_DIRS[4][0] * radius, r = c.r + CUBE_DIRS[4][1] * radius;
  const out = [];
  for (let d = 0; d < 6; d++) {
    for (let k = 0; k < radius; k++) {
      const cell = fromCube(grid, { q, r });
      if (cell >= 0) out.push(cell);
      q += CUBE_DIRS[d][0]; r += CUBE_DIRS[d][1];
    }
  }
  return out.sort((x, y) => x - y);
}

export function disk(grid, i, radius) {
  const c = toCube(grid, i);
  const out = [];
  for (let dq = -radius; dq <= radius; dq++) {
    for (let dr = Math.max(-radius, -dq - radius); dr <= Math.min(radius, -dq + radius); dr++) {
      const cell = fromCube(grid, { q: c.q + dq, r: c.r + dr });
      if (cell >= 0) out.push(cell);
    }
  }
  return out.sort((x, y) => x - y);
}

function cubeRound(q, r, s) {
  let rq = Math.round(q), rr = Math.round(r), rs = Math.round(s);
  const dq = Math.abs(rq - q), dr = Math.abs(rr - r), ds = Math.abs(rs - s);
  if (dq > dr && dq > ds) rq = -rr - rs;
  else if (dr > ds) rr = -rq - rs;
  return { q: rq, r: rr };
}

export function line(grid, a, b) {
  const n = distance(grid, a, b);
  const A = toCube(grid, a), B = toCube(grid, b);
  // epsilon nudge so points on a cell edge always resolve the same way
  const aq = A.q + 1e-6, ar = A.r + 2e-6, as = A.s - 3e-6;
  const bq = B.q + 1e-6, br = B.r + 2e-6, bs = B.s - 3e-6;
  const out = [];
  for (let k = 0; k <= n; k++) {
    const t = n === 0 ? 0 : k / n;
    out.push(fromCube(grid, cubeRound(aq + (bq - aq) * t, ar + (br - ar) * t, as + (bs - as) * t)));
  }
  return out;
}
