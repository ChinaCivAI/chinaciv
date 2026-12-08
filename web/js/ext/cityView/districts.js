// City View "Districts" (区域): the city's industry specialisation (districts.json; not built for China yet) as
// strategy-game districts, plus the Encampment tier from military.json. The section stays hidden until the file
// exists and holds a row for the city.
//
//   cityDistricts(ddata, mil, id) → [district]   the metro's districts, strongest first, each with what the dock and
//                                                the map plaques need ({id, name, short, color, icon, lq, emp, …})
//   badgeOf(ddata, id) → {label, text, color, icon, district} | null | undefined   the city-type badge
//   districtsHtml(m, ddata, mil) → HTML          the section body
//   badgeHtml(m, ddata) → HTML                   the header badge
import { esc, int, pct } from "../../format.js";
import { compact, money } from "./fmt.js";
import { icon } from "../../ui/icon.js";
import { hasIcon } from "../../icons.js";

// Icons the district catalog names (d-*) are not drawn yet; until they are, a near icon from the set stands in,
// and canvas plaques without any icon get the letter in `mark`.
const FALLBACK = {
  campus: ["y-science", "🎓"], commercial_hub: ["i-finance", "💰"], industrial_zone: ["i-manufacturing", "🏭"],
  harbor: ["i-transportation", "⚓"], theater_square: ["i-arts", "🎭"], entertainment_complex: ["i-accommodation", "🎡"],
  aerodrome: ["i-transportation", "✈️"], government_plaza: ["i-public_admin", "🏛"], encampment: [null, "⛺"],
  aqueduct: ["i-utilities", "💧"],
};
const SHORT = {
  campus: "学院", commercial_hub: "商业", industrial_zone: "工业", harbor: "港口", theater_square: "剧院",
  entertainment_complex: "娱乐", aerodrome: "机场", government_plaza: "政府", encampment: "营地",
  aqueduct: "水渠",
};
const TIER = { garrison: "驻军", fortress: "要塞" };

const catCache = new WeakMap();
function catalog(ddata) {
  if (!ddata) return new Map();
  let m = catCache.get(ddata);
  if (!m) catCache.set(ddata, (m = new Map((ddata?.catalog || []).map((c) => [c.id, c]))));
  return m;
}

export function iconFor(id, cat) {
  if (cat?.icon && hasIcon(cat.icon)) return cat.icon;
  const f = FALLBACK[id]?.[0];
  return f && hasIcon(f) ? f : null;
}

const instCache = new WeakMap();
function installationsById(mil) {
  let m = instCache.get(mil);
  if (!m) instCache.set(mil, (m = new Map((mil?.installations || []).map((i) => [i.id, i]))));
  return m;
}

/**
 * The metro's districts: districts.json entries (strongest first), with military.json's Encampment merged in (its
 * tier label; added at the end when only military.json has one).
 */
export function cityDistricts(ddata, mil, id) {
  const cat = catalog(ddata);
  const row = ddata?.cities?.[id] || null;
  const mc = mil?.cities?.[id] || null;
  const out = [];
  for (const d of row?.districts || []) {
    const c = cat.get(d.id) || {};
    const spec = d.via === "specialty" && d.sub;
    out.push({
      ...d, name: c.name || d.id, color: c.color || "#5a6a7a", icon: iconFor(d.id, c), emoji: FALLBACK[d.id]?.[1] || "◆",
      cat: c, subName: d.sub ? c.sub?.[d.sub] || ddata.industries?.[d.sub]?.title || d.sub : null,
      // The map plaque: a speciality-qualified district is labelled by that speciality (its own LQ is the reason).
      short: spec ? c.sub?.[d.sub] || SHORT[d.id] : SHORT[d.id] || c.name || d.id,
      mapLq: spec ? d.sub_lq : d.lq,
      military: d.id === "encampment" ? mc : null,
    });
  }
  if (mc && !out.some((d) => d.id === "encampment")) {
    const c = cat.get("encampment") || {};
    out.push({
      id: "encampment", name: c.name || "营地", color: c.color || "#8a4a3a", icon: iconFor("encampment", c), emoji: "⛺",
      cat: c, lq: null, emp: null, short: TIER[mc.tier] || "营地", mapLq: null, military: mc, militaryOnly: true,
    });
  }
  for (const d of out) {
    if (d.military) d.tierLabel = TIER[d.military.tier] || d.military.tier;
  }
  return out;
}

/** The city-type badge; undefined while districts.json is loading, null when there is none. */
export function badgeOf(ddata, id) {
  if (!ddata) return ddata; // undefined (loading) or null (missing)
  const row = ddata.cities?.[id];
  if (!row) return null;
  if (!row.badge) return { label: "多元型", text: "没有哪个区域达到标准：没有突出的产业组。", color: "#6a7484", icon: null, district: null };
  const c = catalog(ddata).get(row.badge.district) || {};
  return { ...row.badge, color: c.color || "#6a7484", icon: iconFor(row.badge.district, c), emoji: FALLBACK[row.badge.district]?.[1] };
}

export function badgeHtml(m, ddata) {
  const b = badgeOf(ddata, m.city.id);
  if (!b) return "";
  return `<span class="cv-type${b.district ? "" : " plain"}" style="--tc:${esc(b.color)}" title="城市类型：${esc(b.text || b.label)}${ddata.year ? `（${esc(String(ddata.year))} 年）` : ""}">
    <span class="cv-type-ic">${icon(b.icon, b.emoji || "◆", { size: 13 })}</span>${esc(b.label)}</span>`;
}

const ge = (lb) => (lb ? "≥" : "");
const signed = (x) => (x == null ? "无数据" : `${x >= 0 ? "+" : "−"}${Math.abs(x * 100).toFixed(1)}%`);

function lqTag(lq, lb, tip) {
  if (lq == null) return "";
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip || `区位商：就业占比相当于全国占比的 ${lq.toFixed(2)} 倍`)}">×${ge(lb)}${lq.toFixed(1)}</span>`;
}

function districtCard(d, row, ddata, mil) {
  const nat = ddata?.national || {};
  const c = d.cat || {};
  const lb = !!d.lower_bound;
  const supTip = lb ? "数值为下限：部分县区的数据没有公布。" : "";
  const facts = [];
  if (d.emp != null) {
    facts.push(`<div><span>就业</span><b>${ge(lb)}${compact(d.emp)}</b><small>${d.share != null ? `${pct(d.share, 1)} 占全市` : ""}</small></div>`);
  }
  if (d.avg_pay != null) {
    facts.push(`<div><span>平均工资</span><b>${money(d.avg_pay)}</b><small>${row?.avg_pay != null ? `全市 ${money(row.avg_pay)}` : ""}</small></div>`);
  }
  if (d.strength != null) {
    facts.push(`<div title="高于全国水平的就业数：就业 − 就业 ÷ 区位商（区域按它排序）"><span>高出全国水平</span><b>${ge(lb)}${compact(Math.max(0, d.strength))}</b><small>个岗位</small></div>`);
  }
  let spec = "";
  if (d.sub && d.subName) {
    // the speciality's own withheld flag (districts.json sub_lower_bound; older files: the top-industries row)
    const slb = d.sub_lower_bound ?? !!(row?.top || []).find((t) => t.naics === d.sub)?.lower_bound;
    spec = `<p class="cv-dc-sub">${d.via === "specialty" ? "达标的依据" : "最强的专长"}： <b>${esc(d.subName)}</b> ${lqTag(d.sub_lq, slb, slb ? `区位商：至少相当于全国占比的 ${d.sub_lq.toFixed(2)} 倍（部分数据没有公布，所以是下限）` : undefined)}${
      d.sub_emp != null ? ` <small>${ge(slb)}${compact(d.sub_emp)} 个岗位</small>` : ""}${
      d.via === "specialty" && d.lq != null ? `<br><small>该区域的产业整体相当于全国占比的 ${d.lq.toFixed(2)} 倍；仅这一项专长就已达标。</small>` : ""}</p>`;
  }
  let milHtml = "";
  if (d.military) {
    const mc = d.military;
    const inst = installationsById(mil);
    const names = (mc.installations || []).map((i) => inst.get(i)?.name).filter(Boolean);
    milHtml = `<div class="cv-dc-mil">
      <p><b>${esc(d.tierLabel)}</b>${mc.naval ? "（海军）" : ""}：现役军人居民 ${int(mc.armed_forces)} 人，占 16 岁及以上人口的 ${pct(mc.share, mc.share < 0.01 ? 2 : 1)}。</p>
      ${names.length ? `<p class="cv-dc-inst">${names.slice(0, 5).map((n) => `<span>${esc(n)}</span>`).join("")}${
        mc.installation_count > Math.min(5, names.length) ? `<small>另有 ${mc.installation_count - Math.min(5, names.length)} 处</small>` : ""}</p>` : ""}
    </div>`;
  }
  const caveat = c.caveat ? `<p class="cv-dc-cav">${esc(c.caveat)}</p>` : "";
  const title = d.militaryOnly ? `${esc(d.name)} · ${esc(d.tierLabel)}` : d.military ? `${esc(d.name)} · ${esc(d.tierLabel)}` : esc(d.name);
  return `<div class="cv-dc" style="--dc:${esc(d.color)}" title="${esc(c.description || "")}${esc(supTip)}">
    <div class="cv-dc-h"><span class="cv-dc-hex">${icon(d.icon, d.emoji, { size: 18 })}</span>
      <div class="cv-dc-t"><b>${title}</b><small>${esc(c.description || "")}</small></div>
      ${d.lq != null ? lqTag(d.lq, lb, `区位商：这些产业的就业占比相当于全国占比的 ${d.lq.toFixed(2)} 倍。${supTip}`) : ""}</div>
    ${facts.length ? `<div class="cv-dc-f">${facts.join("")}</div>` : ""}
    ${spec}${milHtml}${caveat}
  </div>`;
}

function topTable(row, ddata) {
  const top = row?.top || [];
  if (!top.length) return "";
  const max = Math.max(...top.map((t) => t.lq || 0), 1);
  return `<h4 class="cv-h4">最专业化的产业 <span class="muted">按区位商排序</span></h4>
  <div class="cv-top" role="table" aria-label="最专业化的产业">
    <div class="cv-top-r cv-top-hd" role="row"><span role="columnheader">产业</span><span role="columnheader">就业</span><span role="columnheader">区位商</span><span role="columnheader">工资</span><span role="columnheader">同比</span></div>
    ${top.map((t) => {
      const title = ddata.industries?.[t.naics]?.title || String(t.naics);
      const lb = !!t.lower_bound;
      return `<div class="cv-top-r" role="row" title="${esc(title)}${lb ? "。数值为下限：部分县区的数据没有公布。" : ""}">
        <span role="cell" class="cv-top-n">${esc(title)}<i style="width:${((Math.log(1 + (t.lq || 0)) / Math.log(1 + max)) * 100).toFixed(1)}%"></i></span>
        <span role="cell">${ge(lb)}${compact(t.emp)}</span>
        <span role="cell"><b>${t.lq != null ? `${ge(lb)}${t.lq.toFixed(1)}` : "无数据"}</b></span>
        <span role="cell">${money(t.avg_pay)}</span>
        <span role="cell" class="${t.oty_pct == null ? "" : t.oty_pct >= 0 ? "good" : "bad"}">${signed(t.oty_pct)}</span></div>`;
    }).join("")}
  </div>`;
}

/** True when districts.json (or military.json) gives this city anything to show. */
export function hasDistricts(m, ddata, mil) {
  return !!ddata?.cities?.[m.city.id] || cityDistricts(ddata, mil, m.city.id).length > 0;
}

/** The Districts section body. ddata: districts.json (undefined while loading, null when missing: then there is nothing). */
export function districtsHtml(m, ddata, mil) {
  if (!ddata && !mil) return "";
  const id = m.city.id;
  const row = ddata?.cities?.[id] || null;
  const list = cityDistricts(ddata, mil, id);
  if (!row && !list.length) return "";
  const b = badgeOf(ddata, id);
  const cnt = row?.counties ? `，来自 ${row.counties[1]} 个下辖县区中的 ${row.counties[0]} 个` : "";
  const lead = row
    ? `<p class="cv-lead">${b?.district ? `<b class="cv-type-l" style="--tc:${esc(b.color)}">${esc(b.label)}</b> · ${esc(b.text || "")} ` : ""}${
      row.emp != null ? `统计到 ${int(row.emp)} 个岗位${esc(cnt)}` : "岗位数：无数据"}，平均工资 ${money(row.avg_pay)}（31 个省（区、市）合计 ${money(ddata.national?.avg_pay)}）。</p>`
    : "";
  const cards = list.length
    ? `<div class="cv-dcs">${list.map((d) => districtCard(d, row, ddata, mil)).join("")}</div>`
    : `<p class="muted cv-note">这里没有区域达到标准：全市的就业分布与全国相近。</p>`;
  const milRule = mil?.rule && list.some((d) => d.military) ? `<p><b>营地等级</b>：${esc(mil.rule)}</p>` : "";
  return `${lead}
    ${cards}
    ${topTable(row, ddata)}
    <div class="cv-schematic">
      <p><b>◆ 在地图上</b>每个区域是城市附近一个六边形格上的标牌。位置只是示意：它表示这座城市专长什么，不表示岗位在哪里。</p>
    </div>
    <details class="cv-more cv-rule"><summary>区域如何确定</summary>
      <p>${esc(ddata?.rule?.text || "")}</p>${milRule}
    </details>
    <p class="cv-note">${esc(ddata?.vintage || "")}。区位商 = 该产业的就业占比相对全国占比的倍数；≥ 表示下限（部分县区的数据没有公布）。${
      mil && list.some((d) => d.military) ? `营地等级：${esc(typeof mil.vintage === "object" ? [mil.vintage.installations, mil.vintage.acs].filter(Boolean).join("；") : mil.vintage || "")}。` : ""}</p>`;
}
