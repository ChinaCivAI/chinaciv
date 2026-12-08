// Combat maths. Pure functions on plain data; no mutation, no Math.random, no Date.
// Spec: docs/spec/RULES-2-COMBAT.md. Design: docs/spec/GAME-DESIGN-1.md sections 3 and 5.
// Tags: [R] from the research (docs/research/civ-rules-3-units-combat.md, section noted), [L] a design choice.

import { neighbours } from "./hexmath.js";
import { int } from "./rng.js";

export const COMBAT = Object.freeze({
  BASE_DAMAGE: 30,            // [R 4.1] average base damage; used by expectedDamage
  ROLL_MIN: 24,               // [R 4.1] lowest whole-number draw standing in for 30
  ROLL_MAX: 36,               // [R 4.1] highest draw, inclusive: 13 equally likely values [L: inclusive, whole numbers]
  DAMAGE_MIN: 1,              // [R 4.1] every hit does at least 1
  DAMAGE_MAX: 100,            // [R 4.1] and at most 100
  UNIT_HP: 100,               // [R 4.1] hit points of a military unit
  WOUNDED_MIN_FACTOR: 0.67,   // [L] design section 5: 67% of strength at 1 hit point (research 4.2 gives 1 - 0.33 x lost/100, about 0.673)
  TERRAIN_BONUS: 25,          // [R 5] defender on hills or forest, percent
  FORTIFY_1: 20,              // [R 5] fortified, one turn, percent
  FORTIFY_2: 40,              // [R 5] fortified, two or more turns, percent
  FLANK_PER_UNIT: 10,         // [R 5] per other friendly unit next to the target, melee only, none against cities
  SPEAR_VS_MOUNTED: 50,       // [R 5] spearman against mounted, percent
  CATAPULT_VS_CITY: 200,      // [R 5, 8] catapult against a city, percent
  CITY_BASE: 8,               // [R 8] every city
  CITY_CAPITAL: 2.5,          // [R 8]
  CITY_PER_POP: 0.4,          // [R 8] 2 per 5 citizens
  CITY_HILLS: 5,              // [R 8]
  CITY_TECH_MAX: 5.5,         // [R 8]
  CITY_TECH_EXPONENT: 2.8,    // [R 8]
  CITY_RANGED_SHARE: 0.4,     // [L] design section 3: sources disagree (research 8: 40% wiki, 75% Unciv, full in a mod)
  LOSER_LEFT_AT: 1,           // [L] when both would die in melee, the attacker survives at 1 hit point
  XP_ATTACK: 5,               // [R 7.1] melee attack
  XP_DEFEND: 4,               // [R 7.1] defending against melee
  XP_RANGED: 2,               // [R 7.1] ranged attack
});

const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));

// M(r) = (((r+3)/4)^4 + 1) / 2, r = stronger / weaker >= 1.
export function damageMultiplier(r) {
  if (!(r >= 1)) throw new RangeError(`damageMultiplier needs r >= 1, got ${r}`);
  return (((r + 3) / 4) ** 4 + 1) / 2;
}

// 1 at 100 hit points, straight line down to 0.67 at 1. Units only.
export function woundedFactor(hp) {
  const h = clamp(hp, 1, COMBAT.UNIT_HP);
  return 1 - (1 - COMBAT.WOUNDED_MIN_FACTOR) * (COMBAT.UNIT_HP - h) / (COMBAT.UNIT_HP - 1);
}

export function effectiveStrength({ base, hp, modifiersPercent = [], isCity = false }) {
  const mods = modifiersPercent.reduce((s, x) => s + x, 0);
  const wound = isCity ? 1 : woundedFactor(hp);
  return Math.max(1, base * (1 + mods / 100) * wound);
}

// Damage for a given base figure (30, or a drawn 24..36). Not rounded here.
function scaled(base, attackerStrength, defenderStrength) {
  if (!(attackerStrength > 0) || !(defenderStrength > 0) || !Number.isFinite(attackerStrength) || !Number.isFinite(defenderStrength)) {
    throw new RangeError(`strengths must be positive numbers, got ${attackerStrength} and ${defenderStrength}`);
  }
  const strong = attackerStrength >= defenderStrength;
  const m = damageMultiplier(strong ? attackerStrength / defenderStrength : defenderStrength / attackerStrength);
  return strong ? base * m : base / m;
}

export function expectedDamage(attackerStrength, defenderStrength) {
  return clamp(scaled(COMBAT.BASE_DAMAGE, attackerStrength, defenderStrength), COMBAT.DAMAGE_MIN, COMBAT.DAMAGE_MAX);
}

export function rollDamage(attackerStrength, defenderStrength, rngState) {
  const span = COMBAT.ROLL_MAX - COMBAT.ROLL_MIN + 1;
  const draw = int(rngState, span);
  const raw = scaled(COMBAT.ROLL_MIN + draw.value, attackerStrength, defenderStrength);
  return { damage: clamp(Math.floor(raw), COMBAT.DAMAGE_MIN, COMBAT.DAMAGE_MAX), state: draw.state };
}

// attackerDamage / defenderDamage are the hit points each side LOST.
export function resolveMelee({ attacker, defender, rngState }) {
  const toDefender = rollDamage(attacker.strength, defender.strength, rngState);
  const toAttacker = rollDamage(defender.strength, attacker.strength, toDefender.state);
  let defenderHp = Math.max(0, defender.hp - toDefender.damage);
  let attackerHp = Math.max(0, attacker.hp - toAttacker.damage);
  if (attackerHp === 0 && defenderHp === 0) attackerHp = Math.min(attacker.hp, COMBAT.LOSER_LEFT_AT); // [L]
  return {
    attackerHp, defenderHp,
    attackerDamage: attacker.hp - attackerHp,
    defenderDamage: defender.hp - defenderHp,
    attackerDies: attackerHp === 0,
    defenderDies: defenderHp === 0,
    state: toAttacker.state,
  };
}

export function resolveRanged({ attacker, defender, rngState, defenderIsCity = false }) {
  const roll = rollDamage(attacker.strength, defender.strength, rngState);
  const floor = defenderIsCity ? Math.min(defender.hp, 1) : 0;
  const defenderHp = Math.max(floor, defender.hp - roll.damage);
  return {
    attackerHp: attacker.hp, defenderHp,
    attackerDamage: 0,
    defenderDamage: defender.hp - defenderHp,
    attackerDies: false,
    defenderDies: defenderHp === 0,
    state: roll.state,
  };
}

// Kinds are unit classes: 'melee' | 'ranged' | 'mounted' | 'siege' | 'civilian'.
// Types are unit ids ('spearman', 'catapult', ...). defenderType is optional.
// Terrain and fortify bonuses are for units; a city's own hills bonus sits in cityStrength [spec].
export function modifiers({ attackerKind, defenderKind, defenderTerrain, defenderFortifiedTurns = 0, flankers = 0, attackerType, defenderType, defenderIsCity = false }) {
  const attacker = [], defender = [];
  if (!defenderIsCity) {
    if (defenderTerrain === "hills" || defenderTerrain === "forest") defender.push(COMBAT.TERRAIN_BONUS);
    if (defenderFortifiedTurns >= 2) defender.push(COMBAT.FORTIFY_2);
    else if (defenderFortifiedTurns === 1) defender.push(COMBAT.FORTIFY_1);
    if ((attackerKind === "melee" || attackerKind === "mounted") && flankers > 0) attacker.push(COMBAT.FLANK_PER_UNIT * flankers);
  }
  if (attackerType === "spearman" && defenderKind === "mounted") attacker.push(COMBAT.SPEAR_VS_MOUNTED);
  if (defenderType === "spearman" && attackerKind === "mounted") defender.push(COMBAT.SPEAR_VS_MOUNTED);
  if (attackerType === "catapult" && defenderIsCity) attacker.push(COMBAT.CATAPULT_VS_CITY);
  return { attacker, defender };
}

export function cityStrength({ pop, capital = false, onHills = false, buildingStrength = 0, techsKnown = 0, techsTotal = 0 }) {
  const techTerm = techsTotal > 0
    ? COMBAT.CITY_TECH_MAX * (clamp(techsKnown / techsTotal, 0, 1) ** COMBAT.CITY_TECH_EXPONENT)
    : 0;
  return COMBAT.CITY_BASE + (capital ? COMBAT.CITY_CAPITAL : 0) + COMBAT.CITY_PER_POP * pop
    + (onHills ? COMBAT.CITY_HILLS : 0) + buildingStrength + techTerm;
}

export function cityRangedStrength(strength) {
  return strength * COMBAT.CITY_RANGED_SHARE;
}

// True when both cells touch one same enemy cell.
export function zocStops(grid, from, to, enemyMilitaryCells) {
  if (!enemyMilitaryCells || enemyMilitaryCells.length === 0) return false;
  const a = new Set(neighbours(grid, from));
  const b = new Set(neighbours(grid, to));
  // adjacency is symmetric: an enemy cell touches `from` exactly when it is one of from's neighbours
  return enemyMilitaryCells.some((e) => a.has(e) && b.has(e));
}

export function xpFor(kind) {
  if (kind === "attack") return COMBAT.XP_ATTACK;
  if (kind === "defend") return COMBAT.XP_DEFEND;
  if (kind === "ranged") return COMBAT.XP_RANGED;
  throw new RangeError(`unknown experience kind: ${kind}`);
}
