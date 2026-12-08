// UNITS and BUILDINGS keyed by id, built from the tables in rules.js (the only place rule numbers live).
// `requires` is a tech id (techs.data.js keys) or null; rules 1 stores it and does not check it.
import { RULES } from "./rules.js";

const index = (rows) => Object.freeze(Object.fromEntries(rows.map((r) => [r.id, r])));

export const UNITS = index(RULES.units);
export const BUILDINGS = index(RULES.buildings);
