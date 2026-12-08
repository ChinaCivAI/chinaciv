// The standalone page of one city (/c/<6-digit code>/): no map of China. The server-written HTML already
// holds the name, the province, the description, the card, the links (to the city on the map, to the index) and the privacy line; this fills <main id="city"> from /data/c/<code>.json with the
// map app's own section builders (the same functions, so every figure is written the way the map writes it).
// Nothing is computed here: a section whose data is missing is left out, never shown as 0.
import { esc, cityPop, cityPopNote, cityPopLabel } from "./format.js";
import { economyItems, economyPanelHtml, economyTitle } from "./ui/cityEconomy.js";
import { censusPeoplePanelHtml, censusPeopleTitle } from "./ui/cityCensusPeople.js";
import { cultureListsPanelHtml } from "./ui/cultureLists.js";
import { cityUrbanPanelHtml, urbanTitle, municipalPanelHtml, municipalTitle, hasMunicipal } from "./ui/cityUrban.js";
import { housePanelHtml, houseTitle, airPanelHtml, airTitle } from "./ui/cityLiving.js";
import { TITLE as HISTORY_TITLE, provinceHistoryHtml } from "./ui/provinceHistory.js";
import { TITLE as CITY_HISTORY_TITLE, isCityHistory, cityHistoryHtml } from "./ui/cityHistory.js";
import { initAnalytics, track } from "./analytics.js";

export const FOOT = "数据来自国家统计局、各省市统计局等公开来源，每个数字旁注明出处；没有的数字不显示；估计值都标明“估计”。";
export const NO_FIGURES = "暂无已核实的官方数字。";
export const LOAD_ERROR = "数据暂时加载不出来，请稍后再试。";

/** The 6-digit code in /c/<code>/ (or /c/<code>/index.html), else null. */
export function cityCodeFromPath(pathname) {
  const m = /^\/c\/(\d{6})\/?(?:index\.html)?$/.exec(pathname || "");
  return m ? m[1] : null;
}

/** [{title, html}] for the blocks the city has, in the order of the city panel; a block without data is left out. */
export function citySections(d) {
  const out = [];
  if (d.population != null) {
    // the label, the figure and its note exactly as the map prints them (an estimate says 估计 and 约)
    out.push({
      title: "人口",
      html: `<div class="stat-row"><span class="sl">${esc(cityPopLabel(d))}</span><span><b>${esc(cityPop(d))}</b></span></div><p class="muted">${esc(cityPopNote(d))}</p>`,
    });
  }
  if (d.city_economy && economyItems(d.city_economy).length) out.push({ title: economyTitle(d.city_economy), html: economyPanelHtml(d.city_economy) });
  const people = censusPeoplePanelHtml(d.census_people);
  if (people) out.push({ title: censusPeopleTitle, html: people });
  const culture = cultureListsPanelHtml(d.culture_lists);
  if (culture) out.push({ title: "文化名录", html: culture });
  const urban = cityUrbanPanelHtml(d.urban);
  if (urban) out.push({ title: urbanTitle, html: urban });
  if (hasMunicipal(d.municipal_figures)) out.push({ title: municipalTitle, html: municipalPanelHtml(d.municipal_figures) });
  if (d.house_price_index) out.push({ title: houseTitle(d.house_price_index), html: housePanelHtml(d.house_price_index) });
  if (d.air_quality_rank) out.push({ title: airTitle(d.air_quality_rank), html: airPanelHtml(d.air_quality_rank) });
  if (isCityHistory(d.history)) {
    const hist = cityHistoryHtml(d.history, d.name);
    if (hist) out.push({ title: CITY_HISTORY_TITLE, html: hist });
  } else if (d.history) {
    const hist = provinceHistoryHtml(d.history, d.code);
    if (hist) out.push({ title: HISTORY_TITLE, html: hist });
  }
  return out;
}

const section = (title, html, cls = "") => `<section class="cp-sec${cls}"><h2>${esc(title)}</h2>${html}</section>`;

/** The whole body of <main id="city">. */
export function renderCity(d) {
  const blocks = citySections(d).map((s) => section(s.title, s.html)).join("");
  const none = blocks ? "" : `<p class="cp-note">${esc(NO_FIGURES)}</p>`;
  const sibs = (d.siblings || []).length
    ? section("同省城市", `<ul class="cp-sibs">${d.siblings.map((s) => `<li><a data-sib="${esc(s.code)}" href="/c/${esc(s.code)}/">${esc(s.name)}</a></li>`).join("")}</ul>`)
    : "";
  const share = `<div class="cp-share"><button type="button" class="cp-btn cp-ghost" data-copy>复制链接</button>
    <input class="cp-url" type="text" readonly hidden aria-label="这一页的链接"></div>`;
  return `${blocks}${none}${sibs}${share}<p class="cp-foot">${esc(FOOT)}</p>`;
}

/** Copy `url` with the clipboard API; false when it is missing or refuses. */
export async function copyUrl(url, g = globalThis) {
  try {
    if (g.navigator?.clipboard?.writeText) {
      await g.navigator.clipboard.writeText(url);
      return true;
    }
  } catch { /* fall through */ }
  return false;
}

function wireCopy(main, code, g, doc) {
  const btn = main.querySelector("[data-copy]");
  const box = main.querySelector(".cp-url");
  if (!btn) return;
  let timer = 0;
  btn.addEventListener("click", async () => {
    track("share_copy", { code });
    const url = g.location.origin + g.location.pathname; // this page's address, with no # and no query
    let ok = await copyUrl(url, g);
    if (!ok && box) {
      // no clipboard API: show the address selected, and try the old copy command on it
      box.value = url;
      box.hidden = false;
      box.focus();
      box.select();
      try { ok = !!doc.execCommand?.("copy"); } catch { ok = false; }
    }
    if (ok) {
      btn.textContent = "已复制";
      clearTimeout(timer);
      timer = setTimeout(() => (btn.textContent = "复制链接"), 2000);
    }
  });
}

/** Fetch the city's data and fill the page. */
export async function start(doc = document, g = globalThis) {
  const main = doc.getElementById("city");
  const code = cityCodeFromPath(g.location.pathname);
  if (!main || !code) return;
  initAnalytics(g);
  doc.querySelector("[data-go]")?.addEventListener("click", () => track("city_page_to_map", { code }));
  // the server-written HTML already holds the 同省城市 links (inside <main>, same markup as renderCity writes): the first render
  // replaces them whole, so they never show twice; the click handler is bound first, so they count from the start
  main.addEventListener?.("click", (e) => {
    const a = e.target.closest?.("a[data-sib]");
    if (a) track("sibling_open", { from: code, to: a.dataset.sib });
  });
  try {
    const r = await g.fetch(`/data/c/${code}.json`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    main.innerHTML = renderCity(await r.json());
  } catch {
    // keep what the HTML already says (the sibling links); only the loading line becomes the error
    const note = `<p class="cp-note">${esc(LOAD_ERROR)}</p>`;
    const loading = main.querySelector?.(".cp-loading");
    if (loading) loading.outerHTML = note;
    else main.innerHTML = note;
    return;
  }
  wireCopy(main, code, g, doc);
}

if (typeof document !== "undefined" && document.getElementById("city")) start();
