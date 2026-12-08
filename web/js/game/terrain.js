// Adapter from civ/web/data/world.json to the terrain questions the game layer asks.
// Cover ids are fixed by the data contract (see civ/web/js/terrain.js COVER); copied so this folder imports only ../hex.js.
import { neighbours } from "./hexmath.js";
import { RULES } from "./rules.js";

const COVER = {
  NONE: 0, DECIDUOUS: 1, EVERGREEN: 2, MIXED: 3, SCRUB: 4, GRASS: 5, PASTURE: 6, CROP: 7, WETLAND: 8, URBAN: 9,
  BARREN: 10, ICE: 11,
};

// The kind a hex plays as (design section 2). Checked in this order: foreign, water, peaks, forest, hills, then cover.
function kindOf(owner, water, relief, cover) {
  if (owner === -2) return "foreign";
  if (water !== 0) return water === 2 ? "coast" : water === 3 ? "lake" : "ocean";
  if (relief >= 3) return "mountain";
  if (cover === COVER.DECIDUOUS || cover === COVER.EVERGREEN || cover === COVER.MIXED) return "forest";
  if (relief >= 1) return "hills";
  if (cover === COVER.CROP) return "grassland";
  if (cover === COVER.BARREN) return "desert";
  if (cover === COVER.ICE) return "snow";
  if (cover === COVER.WETLAND) return "marsh";
  return "plains"; // grass, pasture, scrub, urban, and any cover we do not know on flat land
}

export function makeTerrain(world) {
  const { owner, water, relief, cover } = world;
  const kind = (cell) => kindOf(owner[cell], water[cell], relief[cell], cover[cell]);
  const inPlay = (cell) => owner[cell] >= 0 && water[cell] === 0 && kind(cell) !== "mountain";
  return {
    isLand: (cell) => water[cell] === 0,
    isWater: (cell) => water[cell] !== 0,
    relief: (cell) => relief[cell],
    cover: (cell) => cover[cell],
    inChina: (cell) => owner[cell] >= 0,
    kind,
    inPlay,
    // A city can work it: open China land, or coast / lake that carries a province owner or touches China land (needs the grid).
    workable(cell, grid) {
      if (inPlay(cell)) return true;
      const k = kind(cell);
      if (k !== "coast" && k !== "lake") return false;
      if (owner[cell] >= 0) return true;
      return grid ? neighbours(grid, cell).some((n) => owner[n] >= 0 && water[n] === 0) : false;
    },
    blocksSight: (cell) => RULES.sightBlockers.includes(kind(cell)),
  };
}

// Cost of entering the destination hex: Infinity unless it is open China land (foreign land, water and mountains are out of play).
export function landCost(terrain) {
  return function costFn(_from, to) {
    return terrain.inPlay(to) ? RULES.moveCost[terrain.kind(to)] : Infinity;
  };
}
