// Hover tooltips for the map layers (HTML strings; every data value is escaped). China build: ports and airports, and
// World Heritage sites (the other layers have no Chinese data; see index.js). Each tooltip prints the source table's own digits (units as
// the table has them), says which table and year they come from, and says that the icon stands at the city, not at
// the facility itself. A missing value is 无数据, never 0; a value the source prints as "…" (above zero, under the
// unit) is 不足 1 + unit.
import { esc, exact } from "../../format.js";

// First line prints a short value (5273.5 万人次, 160.0 万吨); the source's own digits go in the muted last line.
const oneDecimal = (n, d, unit) => `${(n / d).toFixed(1)} ${unit}`;
const muted = (s) => `<span class="muted">${s}</span>`;
const UNDER_ONE = "<1";
const NO_DATA = "无数据（原表为空）";

const AIRPORT_SOURCE = "民航局《2025 年全国民用运输机场生产统计公报》";
const PORT_SOURCE = "交通运输部《2025 年港口货物、集装箱吞吐量》";
const AT_CITY = "位置按所在城市标注，不是{}本身的位置。";

/** A port figure in 万吨 / 万TEU: the digits as printed, 不足 1 for the "…" cells, 无数据 for blanks. */
function wan(v, unit) {
  if (v === UNDER_ONE) return `不足 1 ${unit}`;
  if (v == null) return NO_DATA;
  return exact(v, 1, unit);
}

// Other ports and airports standing in the same city (or at the same anchor city), largest first. The icons share a
// hex neighbourhood, so a stacked pair can hide one another at a distance; the tooltip lists them all.
function sameCity(it, m) {
  const code = it.anchor_code;
  if (!code) return "";
  const others = [
    ...m.airports.filter((x) => x.data.id !== it.id && x.data.anchor_code === code).map((x) => ({ d: x.data, kind: "机场", order: x.data.rank })),
    ...m.ports.filter((x) => x.data.id !== it.id && x.data.anchor_code === code).map((x) => ({ d: x.data, kind: "港口", order: x.data.rank })),
  ];
  if (!others.length) return "";
  // largest first within a kind: airports by passengers (rank 1 = most), ports by cargo (rank 1 = most)
  others.sort((a, b) => (a.kind === b.kind ? a.order - b.order : a.kind === "机场" ? -1 : 1));
  const shown = others.slice(0, 8).map((o) => `${esc(o.d.name)}（${o.kind}，第 ${o.d.rank} 位）`).join("、");
  const more = others.length > 8 ? `等 ${others.length} 处` : "";
  return muted(`同一城市还有 ${others.length} 处：${shown}${more}`);
}

function cityLine(d) {
  const where = [d.province, d.city].filter(Boolean);
  if (where.length === 2 && where[0] === where[1]) where.pop();
  return where.join("");
}

function placeNote(d, thing) {
  const parts = [];
  if (d.cities?.length > 1) parts.push(`原表所在城市：${d.cities.map(esc).join("、")}；图标放在${esc(d.cities[0])}。`);
  if (d.anchor_how === "parent") parts.push(`原表所在地为县级市，图标放在上级的${esc(d.anchor)}。`);
  parts.push(AT_CITY.replace("{}", thing));
  return parts.join("");
}

const HERITAGE_LABEL = { 文化: "世界文化遗产", 自然: "世界自然遗产", 混合: "文化与自然混合遗产" };
const HERITAGE_SOURCE = "联合国教科文组织《世界遗产名录》";
const MCT_SOURCE = "文化和旅游部数据服务（中文名、所在地）";
const bare = (u) => String(u).replace(/^https?:\/\//, "");

// World Heritage sites sharing this site's city: their icons stand on neighbouring hexes and can hide one another.
function sameCityWonders(w, m) {
  const others = m.wonders.filter((x) => x.data.id !== w.id && x.data.city_code === w.city_code).map((x) => x.data.name);
  return others.length ? muted(`同一城市还有 ${others.length} 处：${others.map(esc).join("、")}`) : "";
}

export const tips = {
  port(p, m) {
    const lines = [
      `<b>${esc(p.name)}</b> ${muted(`${p.type === "inland" ? "内河港口" : "沿海港口"} · ${esc(cityLine(p))}`)}`,
      `${esc(p.year)} 年货物吞吐量 <b>${wan(p.cargo_wan, "万吨")}</b> · 第 ${esc(p.rank)} 位（共 ${m.data.infrastructure?.ports?.length ?? m.ports.length} 个）`,
      `外贸货物吞吐量 ${wan(p.foreign_wan, "万吨")}`,
      `集装箱吞吐量 ${wan(p.teu_wan, "万TEU")}`,
    ];
    const same = sameCity(p, m);
    if (same) lines.push(same);
    lines.push(muted(`来源：${PORT_SOURCE}。${placeNote(p, "港口")}`));
    return lines.join("<br>");
  },
  airport(a, m) {
    // Cargo in 万吨 with one decimal from 1 万吨 up; under that, whole 吨 (0.0 万吨 would hide a small airport's freight).
    const cargo = a.cargo_t == null ? NO_DATA : a.cargo_t >= 1e4 ? oneDecimal(a.cargo_t, 1e4, "万吨") : exact(Math.round(a.cargo_t), 1, "吨");
    const exactLine = a.passengers == null && a.cargo_t == null ? "" : `原表数值：${[a.passengers == null ? "" : `旅客 ${exact(a.passengers, 1e4, "万人次")}`, a.cargo_t == null ? "" : `货邮 ${exact(a.cargo_t, 1, "吨")}`].filter(Boolean).join("；")}。`;
    const lines = [
      `<b>${esc(a.name)}</b> ${muted(`机场 · ${esc(cityLine(a))}`)}`,
      `${esc(a.year)} 年旅客吞吐量 <b>${a.passengers == null ? "无数据" : oneDecimal(a.passengers, 1e4, "万人次")}</b> · 第 ${esc(a.rank)} 位（共 ${m.data.infrastructure?.airports?.length ?? m.airports.length} 个）`,
      `货邮吞吐量 ${cargo}`,
      `起降架次 ${exact(a.movements, 1, "架次")}`,
    ];
    const same = sameCity(a, m);
    if (same) lines.push(same);
    lines.push(muted(`来源：${AIRPORT_SOURCE}。${exactLine}${placeNote(a, "机场")}`));
    return lines.join("<br>");
  },
  // A World Heritage site (wonders.json): only what the file holds. The icon stands at the city, never at the site.
  wonder(w, m) {
    const years = String(w.year ?? "").split(/\s*,\s*/).filter(Boolean).join("、");
    const lines = [
      `<b>${esc(w.name)}</b> ${muted(esc(HERITAGE_LABEL[w.category] ?? "世界遗产"))}`,
      `列入年份 <b>${esc(years || "无数据")}</b>`,
      `所在地：${esc(w.location || "无数据")}`,
    ];
    const same = sameCityWonders(w, m);
    if (same) lines.push(same);
    const links = [[HERITAGE_SOURCE, w.urls?.unesco], [MCT_SOURCE, w.urls?.mct]].filter(([, u]) => u).map(([t, u]) => `${t} ${esc(bare(u))}`);
    lines.push(muted(`位置为示意：图标按所在的${esc(w.city)}标注，不是遗产的实际位置。来源：${links.join("；")}。`));
    return lines.join("<br>");
  },
};
