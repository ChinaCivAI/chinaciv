import { test } from "node:test";
import assert from "node:assert/strict";
import { createGame, addUnit, unitsAt, serialize, deserialize } from "./state.js";
import { seedFrom } from "./rng.js";
import { decodeFog } from "./sight.js";

const players = [{ id: "p1", kind: "human", name: "玩家" }, { id: "p2", kind: "ai", name: "对手" }];
const mk = () => createGame({ seed: "s", grid: { cols: 10, rows: 8 }, players });

test("createGame has the spec's shape", () => {
  const s = mk();
  assert.equal(s.v, 1);
  assert.equal(s.seed, "s");
  assert.equal(s.rng, seedFrom("s"));
  assert.equal(s.turn, 1);
  assert.equal(s.active, "p1");
  assert.deepEqual(s.players, players.map((p) => ({ ...p, gold: 0, science: 0, culture: 0 })));
  assert.deepEqual(s.units, {});
  assert.deepEqual(s.cities, {});
  assert.equal(s.nextId, 1);
  assert.deepEqual(Object.keys(s.fog).sort(), ["p1", "p2"]);
  assert.deepEqual(decodeFog(s.fog.p1, 80), new Uint8Array(80));
  assert.deepEqual(s.log, []);
});

test("createGame rejects no players, duplicate ids and bad kinds", () => {
  assert.throws(() => createGame({ seed: 1, grid: { cols: 2, rows: 2 }, players: [] }));
  assert.throws(() => createGame({ seed: 1, grid: { cols: 2, rows: 2 }, players: [players[0], players[0]] }));
  assert.throws(() => createGame({ seed: 1, grid: { cols: 2, rows: 2 }, players: [{ id: "x", kind: "bot", name: "x" }] }));
});

test("addUnit returns a new state and the id; does not mutate its input", () => {
  const s0 = mk();
  const frozen = JSON.stringify(s0);
  const { state: s1, id } = addUnit(s0, { owner: "p1", cell: 12, type: "warrior", moves: 2, layer: "military" });
  assert.equal(JSON.stringify(s0), frozen);
  assert.equal(id, 1);
  assert.equal(s1.nextId, 2);
  assert.deepEqual(s1.units[id], { id, owner: "p1", cell: 12, type: "warrior", moves: 2, movesLeft: 2, layer: "military", hp: 100 });
  const { id: id2 } = addUnit(s1, { owner: "p2", cell: 13, type: "settler", moves: 2, layer: "civilian" });
  assert.equal(id2, 2);
});

test("addUnit rejects unknown owner or layer", () => {
  const s = mk();
  assert.throws(() => addUnit(s, { owner: "nobody", cell: 1, type: "x", moves: 1, layer: "military" }));
  assert.throws(() => addUnit(s, { owner: "p1", cell: 1, type: "x", moves: 1, layer: "naval" }));
});

test("unitsAt finds units on a cell, ascending id", () => {
  let s = mk(); let r;
  r = addUnit(s, { owner: "p1", cell: 5, type: "a", moves: 2, layer: "military" }); s = r.state;
  r = addUnit(s, { owner: "p1", cell: 5, type: "b", moves: 2, layer: "civilian" }); s = r.state;
  r = addUnit(s, { owner: "p2", cell: 6, type: "c", moves: 2, layer: "military" }); s = r.state;
  assert.deepEqual(unitsAt(s, 5).map((u) => u.type), ["a", "b"]);
  assert.deepEqual(unitsAt(s, 6).map((u) => u.type), ["c"]);
  assert.deepEqual(unitsAt(s, 7), []);
});

test("create -> serialize -> deserialize is deep-equal, and survives units", () => {
  let s = mk();
  s = addUnit(s, { owner: "p1", cell: 5, type: "a", moves: 2, layer: "military" }).state;
  const text = serialize(s);
  assert.equal(typeof text, "string");
  const r = deserialize(text);
  assert.equal(r.ok, true);
  assert.deepEqual(r.state, s);
});

test("state is JSON-safe: no typed arrays, Maps, Sets or class instances", () => {
  const s = addUnit(mk(), { owner: "p1", cell: 5, type: "a", moves: 2, layer: "military" }).state;
  assert.deepEqual(JSON.parse(JSON.stringify(s)), s);
});

test("deserialize never throws and rejects corrupt input", () => {
  const good = JSON.parse(serialize(mk()));
  const bad = [
    "", "not json", "null", "[]", "42", '"x"', "{}",
    JSON.stringify({ ...good, v: 2 }),
    JSON.stringify({ ...good, v: undefined }),
    JSON.stringify({ ...good, units: undefined }),
    JSON.stringify({ ...good, players: "x" }),
    JSON.stringify({ ...good, log: {} }),
    JSON.stringify({ ...good, rng: "abc" }),
    JSON.stringify({ ...good, active: "nobody" }),
    undefined, null, 5, {},
  ];
  for (const b of bad) {
    const r = deserialize(b);
    assert.equal(r.ok, false, String(b).slice(0, 40));
    assert.equal(typeof r.error, "string");
  }
});

// rules 1
test("players carry gold, science and culture; deserialize accepts them", () => {
  const s = mk();
  assert.deepEqual(s.players, players.map((p) => ({ ...p, gold: 0, science: 0, culture: 0 })));
  assert.equal(deserialize(serialize(s)).ok, true);
});

test("addUnit reads moves, layer and hp from the catalog when they are not given", () => {
  const { state, id } = addUnit(mk(), { owner: "p1", cell: 3, type: "archer" });
  assert.deepEqual(state.units[id], { id, owner: "p1", cell: 3, type: "archer", moves: 2, movesLeft: 2, layer: "military", hp: 100 });
  const settler = addUnit(state, { owner: "p1", cell: 4, type: "settler", hp: 40 });
  assert.deepEqual([settler.state.units[settler.id].layer, settler.state.units[settler.id].hp], ["civilian", 40]);
  assert.throws(() => addUnit(mk(), { owner: "p1", cell: 3, type: "dragon" })); // no layer to read
});
