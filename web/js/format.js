// Chinese large-number units (PLAYERS.md rule 5): 万 (1e4), 亿 (1e8), 万亿 (1e12), up to `sig` significant figures,
// trailing zeros dropped: 14.1 亿, 7,155 万 → "7155 万", 125.1 万亿. Below 10,000 the whole number.
export function zhUnits(n, sig = 4) {
  if (n == null || Number.isNaN(n)) return "无数据";
  const a = Math.abs(n);
  const [d, unit] = a >= 1e12 ? [1e12, " 万亿"] : a >= 1e8 ? [1e8, " 亿"] : a >= 1e4 ? [1e4, " 万"] : [1, ""];
  if (d === 1) return String(Math.round(n));
  const x = n / d, ax = Math.abs(x);
  const dec = Math.max(0, sig - (ax >= 1000 ? 4 : ax >= 100 ? 3 : ax >= 10 ? 2 : 1));
  const t = x.toFixed(dec);
  // 9999.6 万 rounds to "10000 万": write it in the next unit (1 亿) instead.
  if (d < 1e12 && Math.abs(parseFloat(t)) >= 1e4) return zhUnits(Math.sign(n) * d * 1e4, sig);
  return (dec ? t.replace(/\.?0+$/, "") : t) + unit;
}

// Counts on screen: 万/亿, no K/M/B (the China build; PLAYERS.md rule 5). Compact forms are for the top bar,
// banners, search results and lists; detail rows print the table's own digits with exact().
export const compact = (n) => (n == null || Number.isNaN(n) ? "无数据" : zhUnits(n, 3));

// Money is yuan (nation.json currency "CNY"; yield unit "cny"; the US unit "usd" formats the same way).
export const CURRENCY = "元";
export const money = (n) => (n == null || Number.isNaN(n) ? "无数据" : zhUnits(n, 4) + CURRENCY);
// The source table's own digits, for detail rows. n is in base units (persons, yuan); d is the unit the table
// prints in (1e4 for 万人, 1e8 for 亿元). Whole numbers are grouped as NBS prints them (49,327 元); values in
// 万 or 亿 keep their decimals ungrouped (4802.6 亿元). Four decimals at most, which removes float noise only.
export function exact(n, d = 1, unit = "") {
  if (n == null || Number.isNaN(n)) return "无数据";
  const v = +(n / d).toFixed(4);
  // Comma grouping only from five integer digits (49,327 元; 135,673.2 亿元), as in the NBS tables; 4802.6 stays.
  const s = Math.abs(v) >= 1e4 ? v.toLocaleString("en-US", { maximumFractionDigits: 4 }) : String(v);
  return unit ? s + " " + unit : s;
}
// Yuan at the table's precision: 亿元 at or above 1 亿 (the NBS tables' unit), whole yuan below.
export const dollars = (n) => (n != null && Math.abs(n) >= 1e8 ? exact(n, 1e8, "亿元") : exact(n, 1, "元"));
export const int = (n) => (n == null || Number.isNaN(n) ? "无数据" : Math.round(n).toLocaleString("en-US"));
export const pct = (x, d = 1) => (x == null || Number.isNaN(x) ? "无数据" : (x * 100).toFixed(d) + "%");

export function yieldValue(y, v) {
  if (v == null || Number.isNaN(v)) return "无数据";
  return y.unit === "cny" || y.unit === "usd" ? money(v) : compact(v);
}

// A head count with its unit: "883 万人", "1.26 亿人", "9430 人" (a unit character joins 万/亿 without a space).
export const persons = (n) => {
  const c = compact(n);
  return c === "无数据" ? c : /[万亿]$/.test(c) ? c + "人" : c + " 人";
};

// A city's population as the map prints it: 约 for an estimate, none for a census figure, 无数据 (never 0) for none.
// population_source (cities.json): "natural_earth" (POP_MAX estimate) or "census2020" (the optional stats file).
export const cityPop = (c) =>
  c?.population == null ? "无数据" : c.population_source === "census2020" ? persons(c.population) : "约 " + persons(c.population);
// Where the figure comes from, for panels and notes: a census figure names the census and, when the CSV row says so,
// who published it (population_note); an estimate says it is one.
export const cityPopNote = (c) =>
  c?.population_source === "census2020"
    ? "2020 年第七次全国人口普查" + (c.population_note ? `；来源：${c.population_note}` : "")
    : "Natural Earth 估计，无单一年份";
// The label of a population row: （估计） only when the figure is an estimate.
export const cityPopLabel = (c) => (c?.population_source === "census2020" ? "人口" : "人口（估计）");
// Short population for lists and map banners: the compact form (880 万, 94.3 万, 2487 万).
export const popShort = (n) => compact(n);

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
