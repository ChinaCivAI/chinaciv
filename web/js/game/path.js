// Movement search: Dijkstra for "where can this unit reach", A* for "route to a goal".
// costFn(from, to) is supplied by the caller; Infinity = impassable; costs are positive.
import { neighbours, distance } from "./hexmath.js";

// Binary min-heap of [key, cell]; ties break towards the lower cell index.
class Heap {
  constructor() { this.k = []; this.c = []; }
  get size() { return this.k.length; }
  less(i, j) { return this.k[i] < this.k[j] || (this.k[i] === this.k[j] && this.c[i] < this.c[j]); }
  swap(i, j) {
    [this.k[i], this.k[j]] = [this.k[j], this.k[i]];
    [this.c[i], this.c[j]] = [this.c[j], this.c[i]];
  }
  push(key, cell) {
    this.k.push(key); this.c.push(cell);
    let i = this.k.length - 1;
    while (i > 0) { const p = (i - 1) >> 1; if (!this.less(i, p)) break; this.swap(i, p); i = p; }
  }
  pop() {
    const key = this.k[0], cell = this.c[0];
    const lk = this.k.pop(), lc = this.c.pop();
    if (this.k.length) {
      this.k[0] = lk; this.c[0] = lc;
      let i = 0; const n = this.k.length;
      for (;;) {
        const l = 2 * i + 1, r = l + 1; let m = i;
        if (l < n && this.less(l, m)) m = l;
        if (r < n && this.less(r, m)) m = r;
        if (m === i) break;
        this.swap(i, m); i = m;
      }
    }
    return [key, cell];
  }
}

export function reachable(grid, start, budget, costFn, opts = {}) {
  const lastStepFree = opts.lastStepFree !== false;
  const blocked = opts.blocked || (() => false);
  const out = new Map();
  const best = new Map([[start, { cost: 0, prev: -1 }]]);
  const heap = new Heap();
  heap.push(0, start);
  while (heap.size) {
    const [cost, u] = heap.pop();
    if (out.has(u)) continue;
    out.set(u, best.get(u));
    const left = budget - cost;
    if (left <= 0) continue;
    for (const v of neighbours(grid, u)) {
      if (out.has(v) || blocked(v)) continue;
      const c = costFn(u, v);
      if (!(c < Infinity)) continue;
      let nc;
      if (c <= left) nc = cost + c;
      else if (lastStepFree) nc = budget; // any movement left lets the unit step in; it ends with 0
      else continue;
      const old = best.get(v);
      if (!old || nc < old.cost) { best.set(v, { cost: nc, prev: u }); heap.push(nc, v); }
    }
  }
  return out;
}

export function findPath(grid, start, goal, costFn, opts = {}) {
  const minCost = opts.minCost ?? 1;
  const blocked = opts.blocked || (() => false);
  const maxCost = opts.maxCost ?? Infinity;
  if (start !== goal && blocked(goal)) return null;
  const g = new Map([[start, 0]]);
  const prev = new Map([[start, -1]]);
  const done = new Set();
  const heap = new Heap();
  heap.push(distance(grid, start, goal) * minCost, start);
  while (heap.size) {
    const [, u] = heap.pop();
    if (done.has(u)) continue;
    done.add(u);
    if (u === goal) {
      const cells = [];
      for (let c = goal; c !== -1; c = prev.get(c)) cells.push(c);
      return { cells: cells.reverse(), cost: g.get(goal) };
    }
    const gu = g.get(u);
    for (const v of neighbours(grid, u)) {
      if (done.has(v) || blocked(v)) continue;
      const c = costFn(u, v);
      if (!(c < Infinity)) continue;
      const ng = gu + c;
      if (ng > maxCost) continue;
      const old = g.get(v);
      if (old === undefined || ng < old) {
        g.set(v, ng); prev.set(v, u);
        heap.push(ng + distance(grid, v, goal) * minCost, v);
      }
    }
  }
  return null;
}
