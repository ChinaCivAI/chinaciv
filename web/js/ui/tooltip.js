import { esc, int, compact, cityPop, cityPopNote } from "../format.js";
import { formatLensValue } from "./lenses.js";
import { glyph } from "./icon.js";
import { FOREIGN } from "../world.js";

const el = () => document.getElementById("tooltip");

// A city lens's tail after the value: the city this hex belongs to and the year of its figure ("无数据 · 成都市" when it has none).
export function cityLensTail(lens, i) {
  const k = lens.city_cells?.[i] ?? -1;
  const c = k >= 0 ? lens.cities?.[k] : null;
  if (!c) return "";
  const y = lens.city_years?.[k];
  return ` <span class="muted">· ${esc(c.name_full || c.name)}${y != null ? ` ${y} 年` : ""}</span>`;
}

const nameOf = (table, id) => table.find((t) => t.id === id)?.name;

export function showCellTooltip(mx, my, w, i, lens, showResources = true) {
  const raw = w.raw;
  const lines = [];
  const city = w.cityByCell.get(i);
  if (city) lines.push(`<b>${esc(city.name)}</b> <span class="muted">· ${cityPop(city)}${city.population != null && city.population_source !== "census2020" ? "（估计）" : ""}</span>`);
  if (city?.population != null && city.population_source === "census2020") lines.push(`<span class="muted">${esc(cityPopNote(city))}</span>`);

  const wt = w.water[i];
  if (wt) {
    const depth = raw.elev[i] < 0 ? ` <span class="muted">· 水深 ${int(-raw.elev[i])} 米</span>` : "";
    lines.push(`<b>${esc(nameOf(w.tables.water, wt) || "水域")}</b>${depth}`);
  } else {
    const cover = w.cover[i] > 0 ? nameOf(w.tables.cover, w.cover[i]) : null;
    const relief = w.relief[i] > 0 ? nameOf(w.tables.relief, w.relief[i]) : null;
    const terrain = [cover, relief].filter(Boolean).join(" · ") || (relief ?? "陆地");
    lines.push(`<b>${esc(terrain)}</b> <span class="muted">· 海拔 ${int(raw.elev[i])} 米</span>`);
  }
  const o = raw.owner[i];
  if (o >= 0) {
    lines.push(esc(raw.states[o].name)); // China build: no county layer
    if (lens) {
      const v = lens.values[i];
      const city = lens.fill === "city";
      const why = v == null && lens.no_data && !city ? ` <span class="muted">（${esc(lens.no_data)}）</span>` : "";
      const whole = v != null && lens.fill === "province" ? ` <span class="muted">· 全省数值</span>` : "";
      lines.push(`${glyph(lens, 13)} ${esc(lens.name)}：<b>${formatLensValue(lens, v)}</b>${city ? cityLensTail(lens, i) : whole}${why}`);
    }
  } else if (o === FOREIGN) {
    lines.push(`<span class="muted">境外（不在地图范围内）</span>`);
  }
  const res = showResources && w.resources?.byCell.get(i);
  if (res) {
    for (const it of res.slice(0, 4)) {
      const t = w.resources.typeById.get(it.type);
      const num = it.value == null ? "" : Math.abs(it.value) < 1e6 ? int(it.value) : compact(it.value);
      const val = num ? ` · ${num}${t.unit ? " " + esc(t.unit) : ""}` : "";
      const kind = it.name && it.name !== t.name ? ` <span class="muted">· ${esc(t.name)}${val}</span>` : `<span class="muted">${val}</span>`;
      lines.push(`<span style="color:${esc(t.color || "#efe4c6")}">${glyph(t, 13)}</span> ${esc(it.name || t.name)}${kind}`);
    }
    if (res.length > 4) lines.push(`<span class="muted">另有 ${res.length - 4} 项</span>`);
  }
  if (city) lines.push(`<span class="muted">点击打开城市</span>`);
  else if (o >= 0) lines.push(`<span class="muted">点击打开${esc(raw.states[o].name)}</span>`);
  show(mx, my, lines.join("<br>"));
}

/**
 * A tooltip with ready-made content: a string is HTML (escape any data yourself with format.js esc), {text} is
 * plain text. Used for registered static layers' tooltip(item).
 */
export function showHtmlTooltip(mx, my, content) {
  if (content == null || content === "") return hideTooltip();
  const html = typeof content === "string" ? content : esc(content.text ?? "");
  show(mx, my, html);
}

export function showCityTooltip(mx, my, city) {
  show(mx, my, `<b>${esc(city.name)}</b><br><span class="muted">点击打开城市</span>`);
}

function show(mx, my, html) {
  const t = el();
  t.innerHTML = html;
  t.hidden = false;
  const r = t.getBoundingClientRect();
  t.style.left = Math.max(4, Math.min(window.innerWidth - r.width - 8, mx + 16)) + "px";
  t.style.top = Math.max(4, Math.min(window.innerHeight - r.height - 8, my + 16)) + "px";
}

export function hideTooltip() {
  el().hidden = true;
}
