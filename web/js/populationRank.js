// One rule for "which place does this city hold by population", shared by the quick card and the city detail.
// Only cities whose population_source is "census2020" and whose population is a number are ranked, and only among
// each other: an estimate (Natural Earth) is a different measure and year, so it is never ranked against census counts.
// Ties: standard competition ranking. Equal populations share the smaller rank (1 + the number of cities strictly
// greater), so two cities tied for 4th are both 4th and the next city is 6th.
// The pipeline (pipeline/build/cities.py add_ranks) writes the same rule into ranks.population and the peers.
export const CENSUS_YEAR = 2020;

export const isCensusCity = (c) => c?.population_source === "census2020" && Number.isFinite(c.population);

// cities: the list to rank among (optional `scope`, a predicate, narrows the cohort, e.g. one province).
// Returns { rank, of, year, source, reason }. rank is null when not ranked; reason is then "estimate" or "missing".
export function populationRank(city, cities, scope = null) {
  const source = city?.population_source ?? null;
  if (!isCensusCity(city)) {
    const missing = !Number.isFinite(city?.population);
    return { rank: null, of: null, year: CENSUS_YEAR, source, reason: missing ? "missing" : "estimate" };
  }
  const cohort = (cities || []).filter((c) => isCensusCity(c) && (!scope || scope(c)));
  const rank = 1 + cohort.filter((c) => c.population > city.population).length;
  return { rank, of: cohort.length, year: CENSUS_YEAR, source, reason: null };
}

// The cohort's size alone (the denominator), for a list that has no particular city.
export const censusCount = (cities) => (cities || []).filter(isCensusCity).length;

// The cohort in one line, for the badge and the notes.
export const censusCohortText = (of) => `${of} 个有 2020 年普查数的城市`;
export const popRankNote = (of) => `人口名次只在 ${of} 个有 2020 年普查数的城市之间排；估计值不参与排名。`;
export const POP_ESTIMATE_NOTE = "估计值不和普查数一起排名。";
export const POP_RANK_ABSENT_NOTE = "没有人口数，不参与人口排名。";
