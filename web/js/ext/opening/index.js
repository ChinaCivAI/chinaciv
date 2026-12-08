// Opening screen. The markup is in index.html (#opening) so the painting shows while the data loads; this wires it up
// once the map is ready: type a home city or province (characters, pinyin or initials), and the screen fades while the
// map flies there. A visit whose link carries a view (#...) never sees it (index.html removes it before paint).
// The last home picked is kept in localStorage under HOME_KEY so a return visit can go back with one press.
import { cityEntry, norm, rank } from "../../app/searchMatch.js";

const HOME_KEY = "chinaciv.home";
const MAX = 6;

/** The search entries: every city, then every province-level division. Pure, so it can be tested without a page. */
export function buildEntries(cities, states) {
  const provName = new Map((states || []).filter(Boolean).map((s) => [s.abbr, s.name]));
  const entries = [];
  for (const c of cities || []) {
    const prov = (c.states || []).map((a) => provName.get(a)).filter(Boolean).join("、");
    entries.push(cityEntry(c, prov || "城市"));
  }
  (states || []).forEach((s, index) => {
    if (!s) return;
    entries.push({ kind: "state", index, name: s.name, n: norm(s.name), alts: [s.name_zh, s.name_en].filter(Boolean).map(norm),
      abbr: (s.abbr || "").toLowerCase(), pop: s.population || 0, sub: "省级行政区", label: s.name });
  });
  return entries;
}

/** "364 座城市 · 34 个省级行政区 · 15 种视图", counted from the loaded data. */
export function countsLine(cities, states, lenses) {
  const parts = [];
  if (cities?.length) parts.push(`${cities.length} 座城市`);
  const n = (states || []).filter(Boolean).length;
  if (n) parts.push(`${n} 个省级行政区`);
  if (lenses?.length) parts.push(`${lenses.length} 种视图`);
  return parts.join(" · ");
}

const store = {
  get() { try { return JSON.parse(localStorage.getItem(HOME_KEY) || "null"); } catch { return null; } },
  set(v) { try { localStorage.setItem(HOME_KEY, JSON.stringify(v)); } catch { /* private mode: just not remembered */ } },
};

export function install(app) {
  const root = document.getElementById("opening");
  if (!root) return;
  const $ = (id) => document.getElementById(id);
  const form = $("op-form"), input = $("op-input"), box = $("op-results"), status = $("op-status");
  const cities = app.data?.cities || [], states = app.data?.states || [];
  const entries = buildEntries(cities, states);
  $("op-counts").textContent = countsLine(cities, states, app.data?.lenses?.lenses);

  let results = [], sel = -1, closed = false;

  function close() {
    if (closed) return;
    closed = true;
    root.classList.add("leaving");
    document.removeEventListener("keydown", onKey, true);
    setTimeout(() => root.remove(), 700);
  }
  function go(e) {
    if (!e) return;
    store.set(e.kind === "city" ? { kind: "city", id: e.city.id, name: e.name } : { kind: "state", index: e.index, name: e.name });
    close();
    if (e.kind === "city") app.selectCity(e.city, { fly: true });
    else app.selectState(e.index, { fly: true });
  }
  function render() {
    box.replaceChildren();
    results.forEach((e, k) => {
      const li = document.createElement("div");
      li.className = "op-opt" + (k === sel ? " on" : "");
      li.setAttribute("role", "option");
      li.id = `op-opt-${k}`;
      li.setAttribute("aria-selected", k === sel ? "true" : "false");
      const a = document.createElement("b"); a.textContent = e.label;
      const b = document.createElement("span"); b.textContent = e.sub;
      li.append(a, b);
      li.addEventListener("pointerdown", (ev) => { ev.preventDefault(); go(e); });
      box.append(li);
    });
    const open = results.length > 0;
    box.hidden = !open;
    input.setAttribute("aria-expanded", open ? "true" : "false");
    if (open && sel >= 0) input.setAttribute("aria-activedescendant", `op-opt-${sel}`);
    else input.removeAttribute("aria-activedescendant");
  }
  input.addEventListener("input", () => {
    results = rank(entries, input.value, MAX);
    sel = results.length ? 0 : -1;
    status.hidden = true;
    render();
  });
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      if (!results.length) return;
      ev.preventDefault();
      sel = (sel + (ev.key === "ArrowDown" ? 1 : -1) + results.length) % results.length;
      render();
    }
  });
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    if (results.length) return go(results[Math.max(sel, 0)]);
    status.hidden = false;
    status.textContent = input.value.trim() ? "没找到这个地方，换个写法试试。" : "先输入一个城市或省份，或者直接看全国。";
  });
  $("op-skip").addEventListener("click", () => { close(); });
  // Esc leaves for the national view. Captured, so the map's own shortcuts stay quiet while the screen is up.
  function onKey(ev) {
    if (ev.key === "Escape") { ev.preventDefault(); close(); }
    if (ev.target !== input) ev.stopPropagation();
  }
  document.addEventListener("keydown", onKey, true);

  // A return visit: one press back to the last home, if it is still on the map.
  const home = store.get();
  const back = $("op-back");
  if (home) {
    const e = home.kind === "city"
      ? entries.find((x) => x.kind === "city" && x.city.id === home.id)
      : entries.find((x) => x.kind === "state" && x.index === home.index);
    if (e) {
      back.textContent = `回到${e.label}`;
      back.hidden = false;
      back.addEventListener("click", () => go(e));
    }
  }

  status.hidden = true;
  form.hidden = false;
  root.classList.add("ready");
  if (!app.isMobile?.()) input.focus({ preventScroll: true }); // on a phone the keyboard would cover the painting
}
