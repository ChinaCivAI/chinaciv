import { css } from "../color.js";
import { esc, cityPop } from "../format.js";
import { isCapital } from "../world.js";
import { yieldGrid, amenities, industries, gdpRow, popLine, showPanel } from "./infoPanel.js";
import { TITLE as HISTORY_TITLE, PLACEHOLDER as HISTORY_SLOT, historyCode, fillProvinceHistory } from "./provinceHistory.js";

/**
 * Opens the panel for state `idx` (index into world.json states / states.json).
 * ctx: {w, nation, states (states.json or null), cities, onClose, onPedia, onCity(city)}
 */
export function openStatePanel(idx, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation;
  const geo = w.raw.states[idx] || {};
  // states.json is in the same order as world.json states; fall back to matching by code.
  const key = (s) => s.code;
  let st = ctx.states?.[idx];
  if (st && key(geo) && key(st) && key(st) !== key(geo)) st = ctx.states.find((s) => key(s) === key(geo));
  st = st || { ...geo };
  const name = st.name || geo.name || "省级行政区";
  const abbr = st.abbr || geo.abbr || "";
  // Ranks are among the provinces that have figures (31: Taiwan, Hong Kong and Macau have none).
  const count = ctx.states?.filter((s) => s.population != null).length || ctx.states?.length || w.raw.states.length;

  const zhAbbr = (a) => ctx.states?.find((s) => s?.abbr === a)?.abbr_zh || a;
  // The list is in label priority order; this panel ranks by population, cities with no figure (无数据) last.
  const cities = (ctx.cities || []).filter((c) => (c.states || []).includes(abbr))
    .sort((a, b) => (b.population ?? -1) - (a.population ?? -1)).slice(0, 8);
  const cityRows = cities.length
    ? `<div class="city-list">${cities
        .map((c) => {
          const multi = (c.states || []).length > 1 ? `<span class="muted"> · ${esc(c.states.map(zhAbbr).join("、"))}</span>` : "";
          return `<button class="city-row" data-city="${esc(c.id)}" title="${esc(c.name_zh || c.name)}">
            <span class="cr-name">${isCapital(c) ? "★ " : ""}${esc(c.name)}${multi}</span>
            <span class="cr-pop">${cityPop(c)}</span><span class="cr-go" aria-hidden="true">›</span></button>`;
        })
        .join("")}</div>`
    : `<p class="muted">这个地区没有收录城市。</p>`;

  const hasEcon = st.population != null;
  const amen = hasEcon ? amenities(st, n, nation.fields) + gdpRow(st) : "";
  showPanel({
    kind: "state",
    stripe: css(w.stateColor[idx] || [190, 190, 190]),
    title: name,
    sub: `简称${esc(st.abbr_zh || abbr)}${st.name_zh && st.name_zh !== name ? ` · ${esc(st.name_zh)}` : ""}${
      geo.code ? ` · 行政区划代码 ${esc(geo.code)}` : ""}`,
    headExtra: hasEcon ? popLine(st) : "",
    sections: [
      hasEcon && st.yields && { title: "产出 · 省级排名", html: `<div class="yield-grid">${yieldGrid(nation, st.yields, st.ranks, count)}</div>` },
      amen.trim() && { title: "经济与生活（每个数字写明自己的年份）", html: amen },
      hasEcon && st.jobs && { title: `分产业就业${st.stats_year ? ` · ${st.stats_year} 年末` : ""}`, html: industries(st, nation, 8) },
      { title: "最大城市（人口为 2020 年普查数或 Natural Earth 估计，估计前标“约”）", html: cityRows },
      hasEcon && st.code && { title: HISTORY_TITLE, html: HISTORY_SLOT },
      !hasEcon && { title: "数据", html: ctx.states
        ? `<p class="muted">资料暂缺：这里用的国家统计局分省表不含香港、澳门特别行政区和台湾省。</p>`
        : `<p class="muted">无数据：本数据版本没有分省统计文件。</p>` },
    ],
    foot: `来源：人口为${esc(nation.population_vintage || nation.vintage)}${nation.gdp_vintage ? `；地区生产总值为${esc(nation.gdp_vintage)}` : ""}；其余为国家统计局数据，每个数字的年份写在它自己那一行（详见资料手册）。排名在国家统计局分省表中有数据的 ${count} 个省、自治区、直辖市（不含香港、澳门特别行政区和台湾省）之间比较，第 1 位最大。`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.dataset.stateCode = st.code || "";
      fillProvinceHistory(panel, historyCode(st.code), ctx, () => panel.dataset.stateCode === (st.code || ""));
      panel.querySelectorAll("[data-city]").forEach((b) => {
        b.onclick = () => {
          const c = ctx.cities.find((x) => x.id === b.dataset.city);
          if (c) ctx.onCity(c);
        };
      });
    },
  });
}
