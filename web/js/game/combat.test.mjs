import { test } from "node:test";
import assert from "node:assert/strict";
import { seedFrom, int } from "./rng.js";
import {
  COMBAT, damageMultiplier, woundedFactor, effectiveStrength, expectedDamage, rollDamage,
  resolveMelee, resolveRanged, modifiers, cityStrength, cityRangedStrength, zocStops, xpFor,
} from "./combat.js";

const close = (a, b, eps = 1e-6) => assert.ok(Math.abs(a - b) <= eps, `${a} vs ${b}`);
const sum = (xs) => xs.reduce((s, x) => s + x, 0);

test("COMBAT is frozen and holds the design constants", () => {
  assert.ok(Object.isFrozen(COMBAT));
  assert.equal(COMBAT.BASE_DAMAGE, 30);
  assert.equal(COMBAT.ROLL_MIN, 24);
  assert.equal(COMBAT.ROLL_MAX, 36);
  assert.equal(COMBAT.WOUNDED_MIN_FACTOR, 0.67);
});

test("M(r): exact values worked by hand", () => {
  // M(1) = ((4/4)^4 + 1)/2 = (1+1)/2 = 1
  assert.equal(damageMultiplier(1), 1);
  // M(2) = ((5/4)^4 + 1)/2 = (2.44140625 + 1)/2 = 1.720703125
  close(damageMultiplier(2), 1.720703, 1e-6);
  // M(3) = ((6/4)^4 + 1)/2 = (5.0625 + 1)/2 = 3.03125
  close(damageMultiplier(3), 3.03125, 1e-6);
  // M(1.75) = (1.1875^4 + 1)/2; 1.1875^2 = 1.41015625; squared = 1.98854065; (+1)/2 = 1.49427
  close(damageMultiplier(1.75), 1.494270, 1e-5);
  // M(1.25) = (1.0625^4 + 1)/2; 1.0625^2 = 1.12890625; squared = 1.27442932; (+1)/2 = 1.13721466
  close(damageMultiplier(1.25), 1.137215, 1e-6);
  assert.throws(() => damageMultiplier(0.5), RangeError);
});

test("woundedFactor: 1 at 100, straight line to 0.67 at 1", () => {
  assert.equal(woundedFactor(100), 1);
  // hp 50: 1 - 0.33 * (100-50)/99 = 1 - 16.5/99 = 1 - 1/6 = 0.833333
  close(woundedFactor(50), 5 / 6, 1e-9);
  // hp 1: 1 - 0.33 * 99/99 = 0.67
  close(woundedFactor(1), 0.67, 1e-12);
  assert.equal(woundedFactor(150), 1);
  close(woundedFactor(0), 0.67, 1e-12);
});

test("effectiveStrength", () => {
  // 8 x 1.25 = 10
  assert.equal(effectiveStrength({ base: 8, hp: 100, modifiersPercent: [25], isCity: false }), 10);
  // 10 x 1.2 = 12; x 5/6 = 10
  close(effectiveStrength({ base: 10, hp: 50, modifiersPercent: [20], isCity: false }), 10, 1e-9);
  // cities ignore wounds: 20 stays 20 at 10 hp
  assert.equal(effectiveStrength({ base: 20, hp: 10, modifiersPercent: [], isCity: true }), 20);
  // modifiers 25 + 40 + 10 = 75: 8 x 1.75 = 14
  close(effectiveStrength({ base: 8, hp: 100, modifiersPercent: [25, 40, 10], isCity: false }), 14, 1e-12);
  // floor at 1: 1 x (1 - 0.5) = 0.5 -> 1
  assert.equal(effectiveStrength({ base: 1, hp: 100, modifiersPercent: [-50], isCity: false }), 1);
  // missing list counts as no modifiers
  assert.equal(effectiveStrength({ base: 5, hp: 100 }), 5);
});

test("expectedDamage: equal strengths give 30 each way", () => {
  assert.equal(expectedDamage(8, 8), 30);
  assert.equal(expectedDamage(20, 20), 30);
});

test("expectedDamage: warrior (8) attacks warrior on hills (8 x 1.25 = 10)", () => {
  // r = 10/8 = 1.25, M = 1.13721466.
  // Attacker is weaker: damage to defender = 30 / 1.13721466 = 26.3802
  close(expectedDamage(8, 10), 26.3802, 1e-3);
  // Defender is stronger: damage to attacker = 30 x 1.13721466 = 34.1164
  close(expectedDamage(10, 8), 34.1164, 1e-3);
});

test("expectedDamage: swordsman (14) versus warrior (8)", () => {
  // r = 1.75, M = 1.494270
  // swordsman deals 30 x M = 44.8281; warrior deals 30 / M = 20.0766
  close(expectedDamage(14, 8), 30 * 1.49427, 1e-3);
  close(expectedDamage(8, 14), 30 / 1.49427, 1e-3);
});

test("expectedDamage clamps at 100 and at 1", () => {
  // r = 100: M = ((103/4)^4 + 1)/2 ~ 2.2e5; 30 x M >> 100, 30 / M << 1
  assert.equal(expectedDamage(100, 1), 100);
  assert.equal(expectedDamage(1, 100), 1);
});

test("rollDamage: deterministic, band, state advance", () => {
  const s0 = seedFrom(12345);
  const a = rollDamage(14, 8, s0);
  const b = rollDamage(14, 8, s0);
  assert.deepEqual(a, b);
  // one draw consumed: state equals the state after one int(_, 13)
  assert.equal(a.state, int(s0, 13).state);
  // swordsman (stronger) deals 24M..36M = 35.86..53.79 -> whole numbers 35..53
  assert.ok(a.damage >= 35 && a.damage <= 53);
  // the draw is 24 + int(13), floored after the ratio (derived independently here)
  const d = 24 + int(s0, 13).value;
  assert.equal(a.damage, Math.floor(d * 1.4942703));
  // weaker side: 24/M..36/M = 16.06..24.09 -> 16..24
  const w = rollDamage(8, 14, s0);
  assert.ok(w.damage >= 16 && w.damage <= 24);
  assert.equal(w.damage, Math.floor(d / 1.4942703));
  // equal strengths: exactly the draw, 24..36
  const e = rollDamage(8, 8, s0);
  assert.equal(e.damage, d);
});

test("rollDamage: clamps for huge and tiny ratios", () => {
  const s = seedFrom("clamp");
  assert.equal(rollDamage(100, 1, s).damage, 100);
  assert.equal(rollDamage(1, 100, s).damage, 1);
});

test("rollDamage: 2000 seeded draws stay in band and the mean is within 3% of expected", () => {
  const cases = [
    [8, 8, 24, 36],      // M = 1: 24..36
    [14, 8, 35, 53],     // 24 x 1.49427 = 35.86 .. 36 x 1.49427 = 53.79
    [8, 10, 21, 31],     // weaker, r = 1.25: 24/1.137215 = 21.10 .. 36/1.137215 = 31.66 -> 21..31
  ];
  for (const [att, def, lo, hi] of cases) {
    let state = seedFrom("mean-test");
    let total = 0;
    let seenLo = Infinity, seenHi = -Infinity;
    for (let k = 0; k < 2000; k++) {
      const r = rollDamage(att, def, state);
      state = r.state;
      assert.ok(r.damage >= lo && r.damage <= hi, `${att} v ${def}: ${r.damage}`);
      total += r.damage;
      seenLo = Math.min(seenLo, r.damage); seenHi = Math.max(seenHi, r.damage);
    }
    const mean = total / 2000;
    const exp = expectedDamage(att, def);
    assert.ok(Math.abs(mean - exp) / exp < 0.03, `${att} v ${def}: mean ${mean} vs ${exp}`);
    assert.equal(seenLo, lo);
    assert.equal(seenHi, hi);
  }
});

test("resolveMelee: both sides roll, attacker's roll first", () => {
  const s0 = seedFrom(777);
  const att = { strength: 14, hp: 100 };
  const def = { strength: 8, hp: 100 };
  const r = resolveMelee({ attacker: att, defender: def, rngState: s0 });
  // first draw goes to the damage dealt to the defender, second to the damage dealt to the attacker
  const s1 = int(s0, 13);
  const s2 = int(s1.state, 13);
  const M = 1.4942703;
  assert.equal(r.defenderDamage, Math.floor((24 + s1.value) * M));
  assert.equal(r.attackerDamage, Math.floor((24 + s2.value) / M));
  assert.equal(r.defenderHp, 100 - r.defenderDamage);
  assert.equal(r.attackerHp, 100 - r.attackerDamage);
  assert.equal(r.state, s2.state);
  assert.equal(r.attackerDies, false);
  assert.equal(r.defenderDies, false);
  // inputs untouched
  assert.deepEqual(att, { strength: 14, hp: 100 });
});

test("resolveMelee: kills", () => {
  const s0 = seedFrom(1);
  // defender at 5 hp against a stronger attacker: damage >= 35 kills it
  const a = resolveMelee({ attacker: { strength: 14, hp: 100 }, defender: { strength: 8, hp: 5 }, rngState: s0 });
  assert.equal(a.defenderDies, true);
  assert.equal(a.defenderHp, 0);
  assert.equal(a.attackerDies, false);
  // attacker at 5 hp against a stronger defender: damage >= 35 kills it, defender (100 hp) survives
  const b = resolveMelee({ attacker: { strength: 8, hp: 5 }, defender: { strength: 14, hp: 100 }, rngState: s0 });
  assert.equal(b.attackerDies, true);
  assert.equal(b.attackerHp, 0);
  assert.equal(b.defenderDies, false);
});

test("resolveMelee: both would die -> defender dies, attacker survives at 1 [L]", () => {
  // equal strengths: each side's damage is 24..36, both have 5 hp, so both would die
  const r = resolveMelee({ attacker: { strength: 8, hp: 5 }, defender: { strength: 8, hp: 5 }, rngState: seedFrom(9) });
  assert.equal(r.defenderDies, true);
  assert.equal(r.defenderHp, 0);
  assert.equal(r.attackerDies, false);
  assert.equal(r.attackerHp, 1);
  assert.equal(r.attackerDamage, 4); // took 5 hp -> 1 hp
});

test("resolveRanged: only the defender takes damage", () => {
  const s0 = seedFrom(42);
  const r = resolveRanged({ attacker: { strength: 7, hp: 80 }, defender: { strength: 8, hp: 100 }, rngState: s0, defenderIsCity: false });
  // r = 8/7 = 1.142857, attacker weaker: damage = floor((24 + d) / M(1.142857)); derive M by hand:
  // (4.142857/4)^4 = 1.0357143^4 = 1.150694 (1.0357143^2 = 1.072704; squared = 1.150694); M = (1.150694 + 1)/2 = 1.075347
  const d = 24 + int(s0, 13).value;
  const M = 1.075347;
  assert.equal(r.defenderDamage, Math.floor(d / M));
  assert.equal(r.defenderHp, 100 - r.defenderDamage);
  assert.equal(r.attackerHp, 80);
  assert.equal(r.attackerDamage, 0);
  assert.equal(r.attackerDies, false);
  assert.equal(r.state, int(s0, 13).state);
});

test("resolveRanged: a city at 3 hp is left at 1; a unit at 3 hp dies", () => {
  const s0 = seedFrom(5);
  const city = resolveRanged({ attacker: { strength: 20, hp: 100 }, defender: { strength: 10, hp: 3 }, rngState: s0, defenderIsCity: true });
  assert.equal(city.defenderHp, 1);
  assert.equal(city.defenderDies, false);
  assert.equal(city.defenderDamage, 2);
  const unit = resolveRanged({ attacker: { strength: 20, hp: 100 }, defender: { strength: 10, hp: 3 }, rngState: s0, defenderIsCity: false });
  assert.equal(unit.defenderHp, 0);
  assert.equal(unit.defenderDies, true);
  // a city already at 1 stays at 1 and takes nothing
  const one = resolveRanged({ attacker: { strength: 20, hp: 100 }, defender: { strength: 10, hp: 1 }, rngState: s0, defenderIsCity: true });
  assert.equal(one.defenderHp, 1);
  assert.equal(one.defenderDamage, 0);
});

test("modifiers: terrain and fortify (defender)", () => {
  const base = { attackerKind: "melee", defenderKind: "melee", defenderTerrain: "plains", defenderFortifiedTurns: 0, flankers: 0, attackerType: "warrior", defenderIsCity: false };
  assert.deepEqual(modifiers(base), { attacker: [], defender: [] });
  assert.deepEqual(modifiers({ ...base, defenderTerrain: "hills" }).defender, [25]);
  assert.deepEqual(modifiers({ ...base, defenderTerrain: "forest" }).defender, [25]);
  assert.deepEqual(modifiers({ ...base, defenderFortifiedTurns: 1 }).defender, [20]);
  assert.deepEqual(modifiers({ ...base, defenderFortifiedTurns: 2 }).defender, [40]);
  assert.deepEqual(modifiers({ ...base, defenderFortifiedTurns: 7 }).defender, [40]);
  // hills + fortified 2 turns = 25 + 40 = 65
  assert.equal(sum(modifiers({ ...base, defenderTerrain: "hills", defenderFortifiedTurns: 2 }).defender), 65);
});

test("modifiers: a city takes no terrain or fortify modifier and no flanking", () => {
  const m = modifiers({ attackerKind: "melee", defenderKind: "melee", defenderTerrain: "hills", defenderFortifiedTurns: 2, flankers: 3, attackerType: "swordsman", defenderIsCity: true });
  assert.deepEqual(m, { attacker: [], defender: [] });
});

test("modifiers: flanking +10 each, melee and mounted only", () => {
  const base = { attackerKind: "melee", defenderKind: "melee", defenderTerrain: "plains", defenderFortifiedTurns: 0, flankers: 2, attackerType: "warrior", defenderIsCity: false };
  assert.equal(sum(modifiers(base).attacker), 20);
  assert.equal(sum(modifiers({ ...base, attackerKind: "mounted", attackerType: "horseman" }).attacker), 20);
  assert.equal(sum(modifiers({ ...base, attackerKind: "ranged", attackerType: "archer" }).attacker), 0);
  assert.equal(sum(modifiers({ ...base, flankers: 0 }).attacker), 0);
});

test("modifiers: spearman +50 against mounted, both ways", () => {
  const base = { attackerKind: "melee", defenderKind: "mounted", defenderTerrain: "plains", defenderFortifiedTurns: 0, flankers: 0, attackerType: "spearman", defenderIsCity: false };
  assert.equal(sum(modifiers(base).attacker), 50);
  assert.equal(sum(modifiers({ ...base, defenderKind: "melee" }).attacker), 0);
  // a mounted unit attacking a spearman: the spearman defends with +50
  const d = modifiers({ ...base, attackerKind: "mounted", attackerType: "horseman", defenderKind: "melee", defenderType: "spearman" });
  assert.equal(sum(d.defender), 50);
  assert.equal(sum(d.attacker), 0);
});

test("modifiers: catapult +200 against a city only", () => {
  const base = { attackerKind: "ranged", defenderKind: "melee", defenderTerrain: "plains", defenderFortifiedTurns: 0, flankers: 0, attackerType: "catapult", defenderIsCity: true };
  assert.equal(sum(modifiers(base).attacker), 200);
  assert.equal(sum(modifiers({ ...base, defenderIsCity: false }).attacker), 0);
  assert.equal(sum(modifiers({ ...base, attackerType: "archer" }).attacker), 0);
});

test("modifiers feed effectiveStrength: warrior on hills fortified 1 turn is 8 x 1.45 = 11.6", () => {
  const m = modifiers({ attackerKind: "melee", defenderKind: "melee", defenderTerrain: "hills", defenderFortifiedTurns: 1, flankers: 0, attackerType: "warrior", defenderIsCity: false });
  // 25 + 20 = 45 -> 8 x 1.45 = 11.6
  close(effectiveStrength({ base: 8, hp: 100, modifiersPercent: m.defender, isCity: false }), 11.6, 1e-9);
});

test("cityStrength: size-5 capital on hills, walls +5, 6 of 21 techs", () => {
  // 8 + 2.5 + 0.4 x 5 + 5 + 5 = 22.5; tech term 5.5 x (6/21)^2.8:
  // ln(2/7) = -1.252763; x 2.8 = -3.507737; e^ = 0.029965; x 5.5 = 0.164808; total 22.664808
  const cs = cityStrength({ pop: 5, capital: true, onHills: true, buildingStrength: 5, techsKnown: 6, techsTotal: 21 });
  close(cs, 22.6648, 1e-3);
  // ranged strike is 40%: 22.6648 x 0.4 = 9.06592
  close(cityRangedStrength(cs), 9.0659, 1e-3);
});

test("cityStrength: plain size-1 city, no techs; all techs", () => {
  // 8 + 0.4 = 8.4
  close(cityStrength({ pop: 1, capital: false, onHills: false, buildingStrength: 0, techsKnown: 0, techsTotal: 21 }), 8.4, 1e-12);
  // all techs: 8 + 0 + 5.5 x 1 = 13.5
  close(cityStrength({ pop: 0, capital: false, onHills: false, buildingStrength: 0, techsKnown: 21, techsTotal: 21 }), 13.5, 1e-12);
  // no tech list at all: no tech term, no NaN
  close(cityStrength({ pop: 0, capital: false, onHills: false, buildingStrength: 0, techsKnown: 0, techsTotal: 0 }), 8, 1e-12);
});

test("zocStops on a 7x6 odd-r grid (index = row x 7 + col)", () => {
  const g = { cols: 7, rows: 6 };
  // Enemy at (3,2) = 17 (even row). Its six neighbours: (4,2)=18 (3,3)=24 (2,3)=23 (2,2)=16 (2,1)=9 (3,1)=10.
  const E = [17];
  assert.equal(zocStops(g, 16, 9, E), true);   // (2,2) -> (2,1): both next to 17
  assert.equal(zocStops(g, 18, 24, E), true);  // (4,2) -> (3,3): both next to 17
  assert.equal(zocStops(g, 16, 15, E), false); // (1,2) is two away from 17
  assert.equal(zocStops(g, 9, 8, E), false);   // (1,1) is not next to 17
  assert.equal(zocStops(g, 16, 17, E), false); // moving onto the enemy cell is an attack, not a ZOC move
  assert.equal(zocStops(g, 16, 9, []), false); // no enemies
  // two different enemies, each next to one cell only: 14 = (0,2) is next to 15, 17 is next to 16; no shared enemy
  assert.equal(zocStops(g, 16, 15, [17, 14]), false);
  // edge cells. Enemy at the corner 0 = (0,0): neighbours (1,0)=1 and (0,1)=7 only.
  assert.equal(zocStops(g, 1, 7, [0]), true);
  // Enemy at right edge 6 = (6,0): neighbours (6,1)=13 (5,1)=12 (5,0)=5.
  assert.equal(zocStops(g, 5, 12, [6]), true);
  assert.equal(zocStops(g, 12, 13, [6]), true);
  // Enemy at 13 = (6,1) odd row: neighbours (6,2)=20 (5,1)=12 (6,0)=6. 12 -> 20 both next to it.
  assert.equal(zocStops(g, 12, 20, [13]), true);
  assert.equal(zocStops(g, 20, 27, [13]), false); // 27 = (6,3) is two rows away
  // bottom edge enemy 41 = (6,5) odd row: neighbours (6,4)=34 (5,5)=40 (7,x) off-grid; 34 -> 40 true
  assert.equal(zocStops(g, 34, 40, [41]), true);
});

test("xpFor", () => {
  assert.equal(xpFor("attack"), 5);
  assert.equal(xpFor("defend"), 4);
  assert.equal(xpFor("ranged"), 2);
  assert.throws(() => xpFor("nap"), RangeError);
});
