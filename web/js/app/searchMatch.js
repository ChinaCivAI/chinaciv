// The pure part of the top-bar search: how a query is normalised, what a city or state can be found by, and how a
// match is ranked. No DOM, so it has its own tests (searchMatch.test.mjs).

// Keeps CJK ideographs and drops case, accents, spaces, apostrophes and hyphens, so 泉州, quanzhou, "Xi'an" and
// "xian" all match, and so do "cheng du" and "chengdu".
export const norm = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9㐀-鿿]+/g, "");

// ü reads as u or v (吕梁: luliang and lvliang). The toneless pinyin file only has u, so the v form comes from the toned one.
const toV = (s) => String(s || "").replace(/[ǖǘǚǜüÜ]/g, "v");

/** What a city can be found by: its names, its pinyin (both ü spellings), its initials, its official romanisation. */
export function cityEntry(c, sub) {
  const py = new Set();
  for (const p of [c.pinyin_plain, norm(toV(c.pinyin)), norm(c.pinyin)]) if (p) py.add(norm(p));
  return {
    kind: "city", city: c, name: c.name, n: norm(c.name),
    alts: [c.name_zh, c.name_full, c.name_en, c.pinyin_roman].filter(Boolean).map(norm),
    py: [...py], ini: norm(c.pinyin_initials),
    pop: c.population || 0, sub, label: c.name,
  };
}

/** Lower is better, -1 is no match. Exact name, 0; exact full name / pinyin / romanisation or a name prefix, 1; then
 *  prefixes of those, 3; the name containing the query, 4; full names / romanisations / pinyin containing it, 5;
 *  initials last (exact, 6; prefix, 7), so a pinyin or name match always outranks an initials match. */
export function score(e, q) {
  if (e.abbr && e.abbr === q) return 0;
  if (e.n.startsWith(q)) return e.n === q ? 0 : 1;
  if (e.alts.some((a) => a === q) || (e.py || []).some((a) => a === q)) return 1;
  if (e.alts.some((a) => a.startsWith(q)) || (e.py || []).some((a) => a.startsWith(q))) return 3;
  if (e.n.includes(q)) return 4;
  if (e.alts.some((a) => a.includes(q)) || (e.py || []).some((a) => a.includes(q))) return 5;
  if (e.ini) {
    if (e.ini === q) return 6;
    if (e.ini.startsWith(q)) return 7;
  }
  return -1;
}

/** The best `max` entries for a raw query: by score, then by population. */
export function rank(entries, raw, max = 8) {
  const q = norm(raw);
  if (!q) return [];
  const out = [];
  for (const e of entries) {
    const s = score(e, q);
    if (s >= 0) out.push([s, e]);
  }
  out.sort((a, b) => a[0] - b[0] || b[1].pop - a[1].pop);
  return out.slice(0, max).map((x) => x[1]);
}

/** County-level names the data lists (rows: [county name, city id]) that match a raw query: the name itself or the name
 *  without its 区 / 县 / 市 ending ("乐昌" for 乐昌市), exactly or by prefix of two or more characters. The first `max`. */
export function countyHints(rows, raw, max = 3) {
  const q = norm(raw);
  if (!q || !Array.isArray(rows)) return [];
  const out = [];
  for (const [name, cityId] of rows) {
    const full = norm(name);
    const stem = full.replace(/[区县市]$/, "");
    if (full === q || stem === q || (q.length >= 2 && (full.startsWith(q) || stem.startsWith(q)))) out.push({ name, cityId });
    if (out.length >= max) break;
  }
  return out;
}
