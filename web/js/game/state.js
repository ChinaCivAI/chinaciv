// Saved game state: a plain JSON-safe object. No class instances, typed arrays, Maps or Sets inside it.
import { seedFrom } from "./rng.js";
import { encodeFog } from "./sight.js";
import { UNITS } from "./catalog.js";
import { RULES } from "./rules.js";

const LAYERS = ["military", "civilian"];
const KINDS = ["human", "ai"];

export function createGame({ seed, grid, players }) {
  if (!Array.isArray(players) || players.length === 0) throw new Error("createGame: players required");
  const ids = new Set();
  for (const p of players) {
    if (!KINDS.includes(p.kind)) throw new Error(`createGame: bad player kind ${p.kind}`);
    if (ids.has(p.id)) throw new Error(`createGame: duplicate player id ${p.id}`);
    ids.add(p.id);
  }
  const blank = encodeFog(new Uint8Array(grid.cols * grid.rows));
  const fog = {};
  for (const p of players) fog[p.id] = blank;
  return {
    v: 1, seed, rng: seedFrom(seed), turn: 1, active: players[0].id,
    players: players.map((p) => ({ id: p.id, kind: p.kind, name: p.name, gold: 0, science: 0, culture: 0 })),
    units: {}, cities: {}, nextId: 1, fog, log: [],
  };
}

// moves and layer are read from the catalog when not given; hp defaults to a full-health unit.
export function addUnit(state, { owner, cell, type, moves, layer, hp }) {
  if (!state.players.some((p) => p.id === owner)) throw new Error(`addUnit: unknown owner ${owner}`);
  const def = UNITS[type];
  const m = moves ?? def?.moves;
  const l = layer ?? def?.layer;
  if (!LAYERS.includes(l)) throw new Error(`addUnit: bad layer ${l}`);
  if (!Number.isFinite(m)) throw new Error(`addUnit: bad moves for ${type}`);
  const id = state.nextId;
  const unit = { id, owner, cell, type, moves: m, movesLeft: m, layer: l, hp: hp ?? RULES.unitHp };
  return { state: { ...state, units: { ...state.units, [id]: unit }, nextId: id + 1 }, id };
}

export function unitsAt(state, cell) {
  return Object.values(state.units).filter((u) => u.cell === cell).sort((a, b) => a.id - b.id);
}

export function serialize(state) {
  return JSON.stringify(state);
}

const isObj = (x) => x !== null && typeof x === "object" && !Array.isArray(x);

export function deserialize(text) {
  try {
    if (typeof text !== "string") return { ok: false, error: "input is not a string" };
    let s;
    try { s = JSON.parse(text); } catch { return { ok: false, error: "not valid JSON" }; }
    if (!isObj(s)) return { ok: false, error: "state is not an object" };
    if (s.v !== 1) return { ok: false, error: `unsupported or missing version: ${s.v}` };
    if (!("seed" in s)) return { ok: false, error: "missing key: seed" };
    for (const k of ["rng", "turn", "nextId"]) if (!Number.isInteger(s[k])) return { ok: false, error: `missing or bad key: ${k}` };
    for (const k of ["units", "cities", "fog"]) if (!isObj(s[k])) return { ok: false, error: `missing or bad key: ${k}` };
    for (const k of ["players", "log"]) if (!Array.isArray(s[k])) return { ok: false, error: `missing or bad key: ${k}` };
    if (s.players.length === 0 || !s.players.every((p) => isObj(p) && p.id !== undefined)) return { ok: false, error: "bad players" };
    if (!s.players.some((p) => p.id === s.active)) return { ok: false, error: "active is not a player" };
    return { ok: true, state: s };
  } catch (e) {
    return { ok: false, error: String(e && e.message || e) };
  }
}
