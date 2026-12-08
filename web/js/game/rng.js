// Seeded generator (mulberry32). The whole state is one unsigned 32-bit integer, so it saves as a number.

export function seedFrom(seed) {
  if (typeof seed === "number" && Number.isInteger(seed)) return seed >>> 0;
  const str = String(seed);
  let h = 0x811c9dc5; // FNV-1a
  for (let k = 0; k < str.length; k++) { h ^= str.charCodeAt(k); h = Math.imul(h, 0x01000193); }
  return h >>> 0;
}

export function next(state) {
  const s = (state + 0x6d2b79f5) >>> 0;
  let t = Math.imul(s ^ (s >>> 15), 1 | s);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return { value: ((t ^ (t >>> 14)) >>> 0) / 4294967296, state: s };
}

export function int(state, n) {
  const r = next(state);
  return { value: Math.floor(r.value * n), state: r.state };
}

export function pick(state, array) {
  const r = int(state, array.length);
  return { value: array[r.value], state: r.state };
}
