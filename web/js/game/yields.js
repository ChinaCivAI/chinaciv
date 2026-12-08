// Hex yields from the design table (rules.js). `terrain` is a makeTerrain object.
import { RULES } from "./rules.js";

export function tileYield(terrain, cell) {
  const [food, production, gold] = RULES.yields[terrain.kind(cell)];
  return { food, production, gold };
}

// The city centre is worked free: the tile's yield raised to at least 2 food and 1 production.
export function centreYield(terrain, cell) {
  const y = tileYield(terrain, cell);
  return { food: Math.max(y.food, RULES.centreMinimum.food), production: Math.max(y.production, RULES.centreMinimum.production), gold: y.gold };
}
