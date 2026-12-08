// Top-bar search over cities and states: exact, prefix, substring, then pinyin initials; ties by population (the ranking is in searchMatch.js).
import { esc, popShort } from "../format.js";
import { icon } from "../ui/icon.js";
import { norm, cityEntry, rank, countyHints } from "./searchMatch.js";

const MAX = 8;

/**
 * opts: {cities, states (list of {name, abbr, population?}), onPick({kind:'city'|'state', city?, index?})}
 */
export function initSearch(opts) {
  const input = document.getElementById("search-input");
  const box = document.getElementById("search-results");
  if (!input || !box) return { focus() {}, close() {}, get isOpen() { return false; } };
  // The full placeholder only fits the wide search box; narrower ones say just "Search".
  const narrow = matchMedia("(max-width: 1120px)");
  const setPlaceholder = () => (input.placeholder = narrow.matches ? "搜索" : "搜索城市和省份");
  setPlaceholder();
  narrow.addEventListener?.("change", setPlaceholder);

  const entries = [];
  const provName = new Map((opts.states || []).filter(Boolean).map((s) => [s.abbr, s.name]));
  for (const c of opts.cities || []) {
    const prov = (c.states || []).map((a) => provName.get(a)).filter(Boolean).join("、");
    entries.push(cityEntry(c, prov ? `城市 · ${prov}` : "城市"));
  }
  (opts.states || []).forEach((s, index) => {
    if (!s) return;
    entries.push({ kind: "state", index, name: s.name, n: norm(s.name), alts: [s.name_zh, s.name_en].filter(Boolean).map(norm),
      abbr: (s.abbr || "").toLowerCase(), pop: s.population || 0, sub: "省级行政区", label: s.name });
  });

  let results = [];
  let sel = -1;

  const query = (q) => rank(entries, q, MAX);
  const cityById = new Map((opts.cities || []).map((c) => [c.id, c]));
  // County-level names (opts.counties: [[name, city id]], only those the data lists) point to their prefecture-level city.
  let countyRows = opts.counties || null;
  const countyHtml = (q) => {
    const hits = countyHints(countyRows, q).filter((h) => cityById.has(h.cityId));
    if (!hits.length) return "";
    return hits.map((h) => `<button type="button" class="sr-county" data-city="${esc(h.cityId)}">${esc(h.name)} 属于 ${esc(cityById.get(h.cityId).name_full || cityById.get(h.cityId).name)} — 查看 ${esc(cityById.get(h.cityId).name)}</button>`).join("");
  };

  function position() {
    const r = input.getBoundingClientRect();
    const width = Math.min(Math.max(r.width, 320), window.innerWidth - 16);
    box.style.top = r.bottom + 6 + "px";
    box.style.left = Math.max(8, Math.min(window.innerWidth - width - 8, r.left)) + "px";
    box.style.width = width + "px";
  }

  function render() {
    if (!results.length) {
      const q = input.value.trim();
      box.innerHTML = q ? `<div class="sr-empty">没有找到与“${esc(q)}”匹配的城市或省份。县级市请搜索所属地级市。</div>${countyHtml(q)}` : "";
      box.hidden = !input.value.trim();
      input.setAttribute("aria-expanded", String(!box.hidden));
      input.removeAttribute("aria-activedescendant");
      if (!box.hidden) position();
      return;
    }
    box.innerHTML = results
      .map((e, i) => `<div class="sr-item ${i === sel ? "sel" : ""}" role="option" id="sr-${i}" aria-selected="${i === sel}" data-i="${i}">
        <span class="sr-ic">${e.kind === "state" ? icon("terrain", "🗺️", { size: 16 }) : icon("pop", "🏙️", { size: 16 })}</span>
        <span class="sr-main"><b>${esc(e.label)}</b><span class="sr-sub">${esc(e.sub)}</span></span>
        <span class="sr-pop">${e.pop ? popShort(e.pop) : ""}</span></div>`)
      .join("");
    box.hidden = false;
    input.setAttribute("aria-expanded", "true");
    if (sel >= 0) input.setAttribute("aria-activedescendant", `sr-${sel}`);
    else input.removeAttribute("aria-activedescendant");
    position();
  }

  function choose(i) {
    const e = results[i];
    if (!e) return;
    close();
    input.value = "";
    input.blur();
    opts.onPick(e.kind === "city" ? { kind: "city", city: e.city } : { kind: "state", index: e.index });
  }

  function close() {
    box.hidden = true;
    results = [];
    sel = -1;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  input.addEventListener("input", () => {
    results = query(input.value);
    sel = results.length ? 0 : -1;
    render();
  });
  input.addEventListener("focus", () => {
    if (input.value.trim()) {
      results = query(input.value);
      sel = results.length ? 0 : -1;
      render();
    }
  });
  input.addEventListener("keydown", (e) => {
    if (e.isComposing || e.keyCode === 229) return; // Enter and arrows belong to the input method while composing
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!results.length) return;
      sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + results.length) % results.length;
      render();
      box.querySelector(".sel")?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (results.length) choose(Math.max(0, sel));
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      if (!box.hidden && input.value) { input.value = ""; close(); }
      else { close(); input.blur(); }
    }
  });
  input.addEventListener("blur", () => setTimeout(() => {
    if (document.activeElement !== input) close();
  }, 150));
  box.addEventListener("pointerdown", (e) => e.preventDefault()); // keep focus in the input
  box.addEventListener("click", (e) => {
    const cb = e.target.closest(".sr-county");
    if (cb && cityById.has(cb.dataset.city)) {
      const city = cityById.get(cb.dataset.city);
      close();
      input.value = "";
      input.blur();
      opts.onPick({ kind: "city", city });
      return;
    }
    const it = e.target.closest(".sr-item");
    if (it) choose(+it.dataset.i);
  });
  box.addEventListener("pointermove", (e) => {
    const it = e.target.closest(".sr-item");
    if (it && +it.dataset.i !== sel) {
      sel = +it.dataset.i;
      box.querySelectorAll(".sr-item").forEach((x, i) => {
        x.classList.toggle("sel", i === sel);
        x.setAttribute("aria-selected", String(i === sel));
      });
    }
  });
  window.addEventListener("resize", () => !box.hidden && position());

  return {
    setCounties(rows) { countyRows = rows; },
    focus() {
      input.focus();
      input.select();
    },
    close() {
      close();
      input.blur();
    },
    query,
    get isOpen() { return document.activeElement === input || !box.hidden; },
  };
}
