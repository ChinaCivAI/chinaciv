// Research rules (rules 3). Pure functions over plain data; nothing is mutated.
import { TECHS, UNITS, BUILDINGS } from './techs.data.js';

const byColumnThenId = (a, b) => TECHS[a].column - TECHS[b].column || (a < b ? -1 : a > b ? 1 : 0);

export function newResearch() {
  return { known: ['agriculture'], current: null, progress: 0 };
}

export function canResearch(research, id) {
  const t = TECHS[id];
  if (!t || research.known.includes(id)) return false;
  return t.requires.every((q) => research.known.includes(q));
}

export function available(research) {
  return Object.keys(TECHS).filter((id) => canResearch(research, id)).sort(byColumnThenId);
}

// base x (1 + 0.05 (cities - 1)), divided by (1 + 0.30 knownByMet / met) when met > 0, rounded up.
// Integer arithmetic, so exact products are never pushed up by float error.
export function techCost(id, { cities = 1, knownByMet = 0, met = 0 } = {}) {
  const t = TECHS[id];
  if (!t) throw new Error(`unknown tech: ${id}`);
  const c = Math.max(1, cities);
  let num = t.cost * (100 + 5 * (c - 1));
  let den = 100;
  if (met > 0) {
    const k = Math.min(Math.max(knownByMet, 0), met);
    num *= 10 * met;
    den *= 10 * met + 3 * k;
  }
  return Math.ceil(num / den - 1e-9);
}

export function setResearch(research, id) {
  const t = TECHS[id];
  if (!t) return { ok: false, error: 'unknown_tech' };
  if (research.known.includes(id)) return { ok: false, error: 'already_known' };
  if (!canResearch(research, id)) return { ok: false, error: 'missing_prerequisite' };
  return { ok: true, research: { ...research, known: [...research.known], current: id } };
}

export function addScience(research, amount, costOpts = {}) {
  const progress = research.progress + amount;
  const known = [...research.known];
  if (research.current !== null && progress >= techCost(research.current, costOpts)) {
    const id = research.current;
    known.push(id);
    known.sort();
    return {
      research: { known, current: null, progress: progress - techCost(id, costOpts) },
      completed: [id],
    };
  }
  return { research: { known, current: research.current, progress }, completed: [] };
}

export function pathTo(research, id) {
  if (!TECHS[id] || research.known.includes(id)) return [];
  const need = new Set();
  const walk = (x) => {
    if (research.known.includes(x) || need.has(x)) return;
    need.add(x);
    TECHS[x].requires.forEach(walk);
  };
  walk(id);
  return [...need].sort(byColumnThenId);
}

export function unlockedBy(known) {
  const units = new Set();
  const buildings = new Set();
  for (const id of known) {
    const t = TECHS[id];
    if (!t) continue;
    t.unlocks.units.forEach((u) => units.add(u));
    t.unlocks.buildings.forEach((b) => buildings.add(b));
  }
  return { units: [...units].sort(), buildings: [...buildings].sort() };
}

export function validate(techs) {
  const errors = [];
  const ids = Object.keys(techs);
  const unitCount = Object.fromEntries(UNITS.map((u) => [u, 0]));
  const buildingCount = Object.fromEntries(BUILDINGS.map((b) => [b, 0]));
  for (const id of ids) {
    const t = techs[id];
    if (t.id !== id) errors.push(`${id}: id mismatch`);
    for (const q of t.requires) {
      if (!techs[q]) errors.push(`${id}: prerequisite ${q} does not exist`);
      else if (techs[q].column >= t.column) errors.push(`${id}: prerequisite ${q} is not in a lower column`);
    }
    for (const u of t.unlocks.units) {
      if (!(u in unitCount)) errors.push(`${id}: unknown unit ${u}`);
      else unitCount[u] += 1;
    }
    for (const b of t.unlocks.buildings) {
      if (!(b in buildingCount)) errors.push(`${id}: unknown building ${b}`);
      else buildingCount[b] += 1;
    }
  }
  // cycle check (independent of columns)
  const state = {};
  const visit = (id) => {
    if (state[id] === 2) return;
    if (state[id] === 1) { errors.push(`cycle through ${id}`); return; }
    state[id] = 1;
    for (const q of techs[id].requires) if (techs[q]) visit(q);
    state[id] = 2;
  };
  ids.forEach(visit);
  for (const [u, n] of Object.entries(unitCount)) if (n !== 1) errors.push(`unit ${u} unlocked ${n} times`);
  for (const [b, n] of Object.entries(buildingCount)) if (n !== 1) errors.push(`building ${b} unlocked ${n} times`);
  return { ok: errors.length === 0, errors };
}
