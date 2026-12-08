// Every rule number of the game layer lives here, in one frozen object. Source: docs/spec/GAME-DESIGN-1.md.
// [R] a rule or number read in the research; [L] the lead's choice (a made-up game rule that may change).
// Nothing here is a real statistic.

function deepFreeze(o) {
  for (const v of Object.values(o)) if (v && typeof v === "object") deepFreeze(v);
  return Object.freeze(o);
}

export const RULES = deepFreeze({
  // --- cities (design section 3) ---
  minCityDistance: 4, // [L] a new city is at least 4 hexes from every other (3 hexes between)
  workRadius: 3, // [R] a citizen works a hex within 3 rings
  foodPerCitizen: 2, // [R]
  startPop: 1, // [R]
  centreMinimum: { food: 2, production: 1 }, // [R] the centre hex is worked free at no less than this
  growth: { base: 15, perCitizen: 6, exponent: 1.8 }, // [R, game source] 15 + 6(n-1) + floor((n-1)^1.8)
  border: { base: 15, factor: 8, exponent: 1.1 }, // [R, game source] 15 + floor((8L)^1.1)
  buy: { factor: 30, exponent: 0.75, buildingMultiplier: 1.25, roundTo: 10 }, // [R] floor((30 r)^0.75), x1.25 for buildings, down to 10
  palace: { production: 3, gold: 3, science: 3, culture: 1 }, // [R; culture +1 by memory] capital, free
  sciencePerCitizen: 1, // [L] the original's base by memory
  settlerMinPop: 2, // [L] a settler completes (or is bought) only in a city of size 2 or more
  maxQueue: 8, // [L] queue length
  cityHp: 200, // [R]
  unitHp: 100, // [R]

  // --- treasury (design section 4) ---
  freeUnits: 3, // [L] units that cost nothing
  unitUpkeep: 1, // [L] gold per unit beyond the free ones

  // --- sight (design section 2) ---
  sight: 2, // [R] hexes
  sightBlockers: ["hills", "mountain", "forest"], // [R, simplified] a viewer on hills sees over them

  // --- terrain (design section 2): [food, production, gold] per kind of hex ---
  yields: {
    grassland: [2, 0, 0], // [R]
    plains: [1, 1, 0], // [R]
    desert: [0, 0, 0], // [R]
    snow: [0, 0, 0], // [R]
    marsh: [0, 0, 0], // [L] the original's value by memory; Unciv says -1
    forest: [1, 1, 0], // [R] replaces the yield under it
    hills: [0, 2, 0], // [R]
    mountain: [0, 0, 0], // [R] cannot be worked
    coast: [1, 0, 1], // [R]
    lake: [2, 0, 1], // [R]
    ocean: [0, 0, 0], // [L] out of play in version 1
    foreign: [0, 0, 0], // [L] out of play in version 1
  },
  moveCost: { grassland: 1, plains: 1, desert: 1, snow: 1, marsh: 2, forest: 2, hills: 2 }, // [R] except marsh [L: wiki 2, Unciv 3]

  // --- first units (design section 3, a table of [R] values from Unciv) ---
  units: [
    { id: "settler", name_zh: "移民", cost: 106, layer: "civilian", moves: 2, strength: 0, ranged: 0, range: 0, requires: null },
    { id: "worker", name_zh: "工匠", cost: 70, layer: "civilian", moves: 2, strength: 0, ranged: 0, range: 0, requires: null },
    { id: "scout", name_zh: "斥候", cost: 25, layer: "military", moves: 2, strength: 5, ranged: 0, range: 0, requires: null },
    { id: "warrior", name_zh: "步卒", cost: 40, layer: "military", moves: 2, strength: 8, ranged: 0, range: 0, requires: null },
    { id: "archer", name_zh: "弓手", cost: 40, layer: "military", moves: 2, strength: 5, ranged: 7, range: 2, requires: "archery" },
    { id: "spearman", name_zh: "戈兵", cost: 56, layer: "military", moves: 2, strength: 11, ranged: 0, range: 0, requires: "bronze_working" },
    { id: "chariot", name_zh: "战车", cost: 56, layer: "military", moves: 4, strength: 6, ranged: 10, range: 2, requires: "the_wheel" },
    { id: "horseman", name_zh: "骑兵", cost: 75, layer: "military", moves: 4, strength: 12, ranged: 0, range: 0, requires: "horseback_riding" },
    { id: "swordsman", name_zh: "剑士", cost: 75, layer: "military", moves: 2, strength: 14, ranged: 0, range: 0, requires: "iron_working" },
    { id: "catapult", name_zh: "抛石机", cost: 75, layer: "military", moves: 2, strength: 7, ranged: 8, range: 2, requires: "mathematics" },
  ],

  // --- first buildings (design section 3, [R] from the research table; shrine culture [L]) ---
  buildings: [
    { id: "monument", name_zh: "纪念碑", cost: 40, upkeep: 1, requires: null, effects: { culture: 2 } },
    { id: "granary", name_zh: "粮仓", cost: 60, upkeep: 1, requires: "pottery", effects: { food: 2 } },
    { id: "shrine", name_zh: "祠庙", cost: 40, upkeep: 1, requires: "pottery", effects: { culture: 1 } },
    { id: "library", name_zh: "书院", cost: 75, upkeep: 1, requires: "writing", effects: { sciencePer2Citizens: 1 } },
    { id: "walls", name_zh: "城墙", cost: 75, upkeep: 0, requires: "masonry", effects: { cityStrength: 5, cityHp: 50 } },
    { id: "barracks", name_zh: "兵营", cost: 75, upkeep: 1, requires: "bronze_working", effects: { startXp: 15 } },
    { id: "watermill", name_zh: "水碓", cost: 75, upkeep: 2, requires: "the_wheel", effects: { production: 2 } }, // river needed once rivers exist
    { id: "market", name_zh: "集市", cost: 100, upkeep: 0, requires: "currency", effects: { goldPercent: 25, gold: 2 } },
  ],
});
