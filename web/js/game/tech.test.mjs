import { test } from 'node:test';
import assert from 'node:assert/strict';
import { TECHS, ERAS, UNITS, BUILDINGS } from './techs.data.js';
import {
  newResearch, canResearch, available, techCost, setResearch,
  addScience, pathTo, unlockedBy, validate,
} from './tech.js';

const CJK = /^[一-鿿]{2,4}$/;

test('validate passes on the shipped tree', () => {
  const r = validate(TECHS);
  assert.deepEqual(r.errors, []);
  assert.equal(r.ok, true);
});

test('tree shape: 21 techs, eras, exact ids, frozen', () => {
  assert.equal(Object.keys(TECHS).length, 21);
  assert.deepEqual(ERAS, [{ id: 'ancient', name_zh: '上古' }, { id: 'classical', name_zh: '古典' }]);
  for (const id of ['pottery', 'writing', 'masonry', 'bronze_working', 'the_wheel', 'currency',
    'archery', 'horseback_riding', 'iron_working', 'mathematics', 'agriculture']) {
    assert.ok(TECHS[id], id);
  }
  assert.ok(Object.isFrozen(TECHS));
  assert.ok(Object.isFrozen(TECHS.pottery));
  assert.ok(Object.isFrozen(TECHS.pottery.requires));
  assert.ok(Object.isFrozen(TECHS.pottery.unlocks.units));
  for (const [id, t] of Object.entries(TECHS)) {
    assert.equal(t.id, id);
    assert.ok(['ancient', 'classical'].includes(t.era));
    assert.ok(Number.isInteger(t.cost) && t.cost > 0);
  }
});

test('costs follow the research table, with Optics off-column at 85', () => {
  const byCol = { 0: 20, 1: 35, 2: 55, 3: 105, 4: 175 };
  for (const t of Object.values(TECHS)) {
    assert.equal(t.cost, t.id === 'optics' ? 85 : byCol[t.column], t.id);
    assert.equal(t.era, t.column <= 2 ? 'ancient' : 'classical', t.id);
  }
  assert.equal(TECHS.optics.column, 3);
  assert.deepEqual([...TECHS.the_wheel.requires].sort(), ['animal_husbandry', 'archery']);
  assert.deepEqual([...TECHS.engineering.requires].sort(), ['construction', 'mathematics']);
});

test('names: 2-4 CJK characters, unique; blurbs: at most 30 characters, no Latin or digits', () => {
  const names = new Set();
  for (const t of Object.values(TECHS)) {
    assert.match(t.name_zh, CJK, t.id);
    assert.ok(!names.has(t.name_zh), `duplicate ${t.name_zh}`);
    names.add(t.name_zh);
    assert.ok([...t.blurb_zh].length > 0 && [...t.blurb_zh].length <= 30, `${t.id} blurb length`);
    assert.doesNotMatch(t.blurb_zh, /[A-Za-z0-9]/, t.id);
  }
  const fixed = {
    pottery: '制陶', writing: '文字', masonry: '砌筑', bronze_working: '青铜冶铸', the_wheel: '轮轴',
    currency: '货币', archery: '弓矢', horseback_riding: '骑术', iron_working: '铸铁', mathematics: '算学',
    animal_husbandry: '畜牧', mining: '采矿', sailing: '航行', calendar: '历法',
  };
  for (const [id, n] of Object.entries(fixed)) assert.equal(TECHS[id].name_zh, n, id);
});

test('every v1 unit and building is unlocked exactly once', () => {
  const u = {}; const b = {};
  for (const t of Object.values(TECHS)) {
    for (const x of t.unlocks.units) u[x] = (u[x] || 0) + 1;
    for (const x of t.unlocks.buildings) b[x] = (b[x] || 0) + 1;
  }
  for (const x of UNITS) assert.equal(u[x], 1, x);
  for (const x of BUILDINGS) assert.equal(b[x], 1, x);
  assert.deepEqual(TECHS.agriculture.unlocks, {
    units: ['settler', 'worker', 'scout', 'warrior'], buildings: ['monument'],
  });
});

test('validate catches a cycle, a bad column, a missing prerequisite and a bad unlock id', () => {
  const clone = () => JSON.parse(JSON.stringify(TECHS));
  let t = clone(); t.pottery.requires = ['writing']; t.writing.requires = ['pottery'];
  assert.equal(validate(t).ok, false);
  t = clone(); t.pottery.requires = ['nonsense'];
  assert.equal(validate(t).ok, false);
  t = clone(); t.pottery.requires = ['mining'];
  assert.equal(validate(t).ok, false); // same column
  t = clone(); t.pottery.unlocks.units = ['tank'];
  assert.equal(validate(t).ok, false);
  t = clone(); t.pottery.unlocks.buildings = ['granary', 'granary', 'shrine'];
  assert.equal(validate(t).ok, false); // duplicate unlock
  t = clone(); t.archery.unlocks.units = [];
  assert.equal(validate(t).ok, false); // archer never unlocked
});

test('start state and available', () => {
  const r = newResearch();
  assert.deepEqual(r, { known: ['agriculture'], current: null, progress: 0 });
  assert.deepEqual(available(r), ['animal_husbandry', 'archery', 'mining', 'pottery']);
  assert.equal(canResearch(r, 'pottery'), true);
  assert.equal(canResearch(r, 'agriculture'), false);
  assert.equal(canResearch(r, 'writing'), false);
  assert.equal(canResearch(r, 'nope'), false);
});

test('available orders by column then id', () => {
  const r = { known: ['agriculture', 'animal_husbandry', 'archery', 'mining', 'pottery'], current: null, progress: 0 };
  assert.deepEqual(available(r), ['bronze_working', 'calendar', 'masonry', 'sailing', 'the_wheel', 'trapping', 'writing']);
});

test('techCost, worked by hand', () => {
  // pottery base 35
  assert.equal(techCost('pottery', {}), 35);
  assert.equal(techCost('pottery'), 35);
  assert.equal(techCost('pottery', { cities: 1 }), 35);
  // 3 cities: 35 x 1.10 = 38.5 -> 39
  assert.equal(techCost('pottery', { cities: 3 }), 39);
  // 2 of 4 met know it: 35 / (1 + 0.3 x 0.5) = 35 / 1.15 = 30.43 -> 31
  assert.equal(techCost('pottery', { knownByMet: 2, met: 4 }), 31);
  // both: 35 x 1.10 / 1.15 = 33.48 -> 34
  assert.equal(techCost('pottery', { cities: 3, knownByMet: 2, met: 4 }), 34);
  // everyone met knows it: 35 / 1.3 = 26.92 -> 27
  assert.equal(techCost('pottery', { knownByMet: 3, met: 3 }), 27);
  // met = 0 ignores knownByMet
  assert.equal(techCost('pottery', { knownByMet: 5, met: 0 }), 35);
  // Optics 85, 5 cities: 85 x 1.2 = 102
  assert.equal(techCost('optics', { cities: 5 }), 102);
  // exact products are not pushed up by float error: 20 x 1.05... 20 x 1.25 = 25
  assert.equal(techCost('agriculture', { cities: 6 }), 25);
  assert.throws(() => techCost('nope'));
});

test('setResearch', () => {
  const r = newResearch();
  const a = setResearch(r, 'pottery');
  assert.equal(a.ok, true);
  assert.equal(a.research.current, 'pottery');
  assert.deepEqual(r, newResearch()); // input untouched
  assert.equal(setResearch(r, 'writing').ok, false);
  assert.equal(setResearch(r, 'agriculture').ok, false);
  assert.equal(setResearch(r, 'nope').ok, false);
  assert.equal(typeof setResearch(r, 'nope').error, 'string');
  // progress carries over when switching
  let s = setResearch(r, 'pottery').research;
  s = addScience(s, 10).research;
  const sw = setResearch(s, 'mining');
  assert.equal(sw.research.current, 'mining');
  assert.equal(sw.research.progress, 10);
});

test('addScience: partial, completion, overflow, no current, no cap', () => {
  let r = setResearch(newResearch(), 'pottery').research;
  let o = addScience(r, 20);
  assert.deepEqual(o.completed, []);
  assert.equal(o.research.progress, 20);
  assert.equal(o.research.current, 'pottery');
  o = addScience(o.research, 20); // 40 >= 35 -> overflow 5
  assert.deepEqual(o.completed, ['pottery']);
  assert.deepEqual(o.research, { known: ['agriculture', 'pottery'], current: null, progress: 5 });
  // overflow carries into the next choice
  r = setResearch(o.research, 'writing').research;
  assert.equal(r.progress, 5);
  o = addScience(r, 50); // 55 reaches writing's 55 exactly
  assert.deepEqual(o.completed, ['writing']);
  assert.equal(o.research.progress, 0);
  assert.deepEqual(o.research.known, ['agriculture', 'pottery', 'writing']);
  // no current: science is kept
  o = addScience(newResearch(), 500);
  assert.deepEqual(o.completed, []);
  assert.equal(o.research.progress, 500);
  // no cap on the carried amount
  o = addScience(setResearch(o.research, 'pottery').research, 0);
  assert.deepEqual(o.completed, ['pottery']);
  assert.equal(o.research.progress, 465);
  // cost options apply: 3 cities makes pottery 39
  o = addScience(setResearch(newResearch(), 'pottery').research, 38, { cities: 3 });
  assert.deepEqual(o.completed, []);
  o = addScience(o.research, 1, { cities: 3 });
  assert.deepEqual(o.completed, ['pottery']);
  assert.equal(o.research.progress, 0);
});

test('known stays sorted', () => {
  let r = setResearch(newResearch(), 'pottery').research;
  r = addScience(r, 35).research;
  r = setResearch(r, 'archery').research;
  r = addScience(r, 35).research;
  assert.deepEqual(r.known, ['agriculture', 'archery', 'pottery']);
});

test('pathTo', () => {
  const r = newResearch();
  assert.deepEqual(pathTo(r, 'iron_working'), ['mining', 'bronze_working', 'iron_working']);
  assert.deepEqual(pathTo(r, 'pottery'), ['pottery']);
  assert.deepEqual(pathTo(r, 'agriculture'), []);
  assert.deepEqual(pathTo(r, 'nope'), []);
  // already-known prerequisites are skipped
  const r2 = { known: ['agriculture', 'mining'], current: null, progress: 0 };
  assert.deepEqual(pathTo(r2, 'iron_working'), ['bronze_working', 'iron_working']);
  // engineering: mathematics, construction and their roots, in a valid order
  const p = pathTo(r, 'engineering');
  assert.equal(p[p.length - 1], 'engineering');
  const seen = new Set(r.known);
  for (const id of p) {
    for (const q of TECHS[id].requires) assert.ok(seen.has(q), `${id} before ${q}`);
    seen.add(id);
  }
  assert.deepEqual(p, ['animal_husbandry', 'archery', 'mining', 'masonry', 'the_wheel', 'construction', 'mathematics', 'engineering']);
  assert.deepEqual(r, newResearch());
});

test('unlockedBy', () => {
  assert.deepEqual(unlockedBy(['agriculture']), {
    units: ['scout', 'settler', 'warrior', 'worker'], buildings: ['monument'],
  });
  assert.deepEqual(unlockedBy(['agriculture', 'pottery', 'writing']), {
    units: ['scout', 'settler', 'warrior', 'worker'], buildings: ['granary', 'library', 'monument', 'shrine'],
  });
  assert.deepEqual(unlockedBy([]), { units: [], buildings: [] });
  assert.deepEqual(unlockedBy(['nope']), { units: [], buildings: [] });
});
