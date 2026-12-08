# Game core 0

Pure, DOM-free ES modules for the game layer. Core 0 spec: `docs/spec/GAME-CORE-0.md`; rules 1 (terrain, cities, growth, production, borders, treasury, fog): `docs/spec/RULES-1-CITIES.md`. Only outside import: `../hex.js`.

| Module | What it is |
|---|---|
| `hexmath.js` | odd-r offset to cube, distance, neighbours, direction, ring, disk, line |
| `rng.js` | seeded generator (mulberry32); the whole state is one uint32 |
| `path.js` | `reachable` (Dijkstra, with the last-step-free rule) and `findPath` (A*), deterministic ties |
| `sight.js` | line-of-sight `visibleFrom` with a pluggable blocker, fog arrays, run-length fog text |
| `state.js` | `createGame`, `addUnit`, `unitsAt`, `serialize` / `deserialize`; state is plain JSON |
| `turn.js` | `applyAction` (`move`, `skip`, `foundCity`, `setQueue`, `workTile`, `buy`, `endTurn`), `needsOrders`, `blockers`, `replay`; `endTurn` runs the start of turn (units, cities, treasury, fog) for the player who becomes active |
| `terrain.js` | adapter over `world.json`: `kind`, `inPlay`, `workable(cell, grid)`, `blocksSight`, and `landCost` from the design table |
| `rules.js` | `RULES`: the one frozen object that holds every rule number (each marked `[R]` or `[L]`, as in `GAME-DESIGN-1.md`), including the unit and building tables |
| `catalog.js` | `UNITS` and `BUILDINGS` keyed by id, built from `RULES`; `requires` is stored, not checked yet |
| `yields.js` | `tileYield`, `centreYield` |
| `city.js` | `canFound`, `ownerOf`, `workableTiles`, `assignCitizens`, `cityYields`, `growthBox`, `borderCost`, `buyCost`, `nextBorderTile` |

Every function returns new values and never mutates its arguments; no `Math.random`, no `Date`.

## Run the tests

From `civ/`: `node --test "web/js/game/*.test.mjs"` (Node 22; the built-in runner, no installs). Or `cd web/js/game && node --test`. On this Node (22.23) `node --test web/js/game` with a bare directory fails: it tries to load the folder as a file.
The terrain integration tests and the real-map game in `rules1.test.mjs` read `web/data/world.json` and `cities.json` read-only.
`ctx` for `applyAction` is `{grid, terrain, costFn(unit), blocked(unit), cityName?(cell, state)}`; `terrain` is a `makeTerrain(world)` object.

## Deliberately left out

Combat and research are built in other files and are not wired into the turn. Not in rules 1: healing, buying hexes with gold, rivers, workers and improvements, rival AI, drawing, and registration in `web/js/ext/index.js`. A building's `requires` is stored, not checked. Walls' strength and hit-point effects are data only.
