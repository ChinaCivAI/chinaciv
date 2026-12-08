// Technologies of the Ancient and Classical eras (rules 3). Pure data, deep-frozen.
// Costs and prerequisites follow docs/research/civ-rules-2-tech-culture.md section 1;
// unlocks follow the "Needs" columns of docs/spec/GAME-DESIGN-1.md section 3.

export const UNITS = Object.freeze([
  'settler', 'worker', 'scout', 'warrior', 'archer', 'spearman', 'chariot', 'horseman', 'swordsman', 'catapult',
]);
export const BUILDINGS = Object.freeze([
  'monument', 'granary', 'shrine', 'library', 'walls', 'barracks', 'watermill', 'market',
]);

export const ERAS = Object.freeze([
  Object.freeze({ id: 'ancient', name_zh: '上古' }),
  Object.freeze({ id: 'classical', name_zh: '古典' }),
]);

const PREP = '尚无直接用途，是后续科技的前置。';

// [id, name_zh, column, cost, requires, units, buildings, blurb_zh]
const ROWS = [
  ['agriculture', '农耕', 0, 20, [], ['settler', 'worker', 'scout', 'warrior'], ['monument'], '可建造移民、工匠、斥候和步卒，并修建纪念碑。'],
  ['pottery', '制陶', 1, 35, ['agriculture'], [], ['granary', 'shrine'], '可修建粮仓和祠庙。'],
  ['animal_husbandry', '畜牧', 1, 35, ['agriculture'], [], [], '为轮轴和骑术打下基础。'],
  ['archery', '弓矢', 1, 35, ['agriculture'], ['archer'], [], '可训练弓手。'],
  ['mining', '采矿', 1, 35, ['agriculture'], [], [], '为砌筑和青铜冶铸打下基础。'],
  ['sailing', '航行', 2, 55, ['pottery'], [], [], '为瞭望打下基础。'],
  ['calendar', '历法', 2, 55, ['pottery'], [], [], '为百家打下基础。'],
  ['writing', '文字', 2, 55, ['pottery'], [], ['library'], '可修建书院，积累更多科技。'],
  ['trapping', '狩猎', 2, 55, ['animal_husbandry'], [], [], '为骑术打下基础。'],
  ['the_wheel', '轮轴', 2, 55, ['animal_husbandry', 'archery'], ['chariot'], ['watermill'], '可制造战车，并修建水碓。'],
  ['masonry', '砌筑', 2, 55, ['mining'], [], ['walls'], '可修建城墙，加固城防。'],
  ['bronze_working', '青铜冶铸', 2, 55, ['mining'], ['spearman'], ['barracks'], '可训练戈兵，并修建兵营。'],
  ['optics', '瞭望', 3, 85, ['sailing'], [], [], PREP],
  ['horseback_riding', '骑术', 3, 105, ['trapping', 'the_wheel'], ['horseman'], [], '可训练骑兵。'],
  ['mathematics', '算学', 3, 105, ['the_wheel'], ['catapult'], [], '可制造抛石机。'],
  ['construction', '营造', 3, 105, ['masonry', 'the_wheel'], [], [], PREP],
  ['philosophy', '百家', 4, 175, ['writing', 'calendar'], [], [], PREP],
  ['drama_and_poetry', '诗赋', 4, 175, ['writing'], [], [], PREP],
  ['currency', '货币', 4, 175, ['mathematics'], [], ['market'], '可修建集市，增加金币收入。'],
  ['engineering', '土木', 4, 175, ['mathematics', 'construction'], [], [], PREP],
  ['iron_working', '铸铁', 4, 175, ['bronze_working'], ['swordsman'], [], '可训练剑士。'],
];

const freeze = Object.freeze;

export const TECHS = freeze(Object.fromEntries(ROWS.map(([id, name_zh, column, cost, requires, units, buildings, blurb_zh]) => [
  id,
  freeze({
    id,
    name_zh,
    era: column <= 2 ? 'ancient' : 'classical',
    column,
    cost,
    requires: freeze([...requires]),
    unlocks: freeze({ units: freeze([...units]), buildings: freeze([...buildings]) }),
    blurb_zh,
  }),
])));
