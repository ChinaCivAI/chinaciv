// The almanac (资料手册): what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { esc } from "../format.js";
import { icon, glyph } from "./icon.js";

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };

export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  let restoreFocus = null;

  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;

  // China build: the original's Resources page is gone (no resources.json), and so are the U.S. branches of the
  // Yields and States pages. The Lenses page (视图) lists the China lenses (lenses.json, pipeline/build/lenses_cn.py).
  const lensList = data.lenses?.lenses || [];
  const srcName = (id) => data.sources.find((s) => s.id === id)?.title || id;
  // Each province figure carries its own year (nation.json `yields[].year`, `fields[].year`, `nation.population_year`).
  const yieldYear = (k) => data.nation.yields?.find((y) => y.key === k)?.year ?? "";
  const fieldYear = (k) => data.nation.fields?.[k]?.year ?? "";
  const lensesOf = (sourceId) => lensList.filter((l) => (l.sources || [l.source]).includes(sourceId));
  const wonders = { doc: undefined };
  const pages = {
    关于本图: () => `
      ${h2("pedia", "📖", "关于本图")}
      <p>这是一张按策略游戏样式画的中国地图，改编自 Andrej Karpathy 的 usaciv。图上没有编造的东西：每个格子和城市都来自公开数据，列在“来源”页；还没有来源的数字显示为无数据。</p>
      <p><b>先说明三点：</b>一、南海断续线还没有画出，等拿到官方标准地图的坐标再画，不用别人描的线；二、香港、澳门暂时没有经济数据，正在按特区政府统计处的官方数字核对；三、本图是用六边形格子画的数据示意图，未经地图审核，不是标准地图。</p>
      <h4>怎么画的</h4>
      <p>地图用阿尔伯斯等积投影（标准纬线北纬 25° 和 47°），切成 ${data.world.grid.cols}×${data.world.grid.rows} 个六边形格子，每格对角 ${data.world.grid.radius * 2} 公里。格子归属于其中大多数采样点所在的省级行政区；邻国罩一层薄雾。地形来自每格内的高程采样。本图是用六边形格子画的数据示意图，不是标准地图，未经地图审核，边界画法不作为划界依据。钓鱼岛、澎湖列岛、东沙岛、永兴岛（西沙群岛）、黄岩岛（中沙群岛）和太平岛（南沙群岛）都远小于一个格子，各以一个格子标出，归所属省份；曾母暗沙是水下暗沙，只标名称和位置。金门、马祖各以一个格子标出，归福建省。这些位置是近似的参考点，不是官方公布的坐标。其他小岛没有单独标出。南海断续线没有画出，海上界线也都没有画。图幅向南延伸到北纬约 3.5°，但北纬 12° 以南没有高程和地表覆盖数据，那里的海除紧邻陆地的格子外一律按深海着色，陆地画成平地。国界用 Natural Earth 的中国视角数据。</p>
      <p><b>城市</b>是民政部公布的地级行政区（地级市、自治州、地区、盟）以及香港和澳门，坐标来自 GeoNames（CC BY 4.0）；台湾的城市来自 Natural Earth。人口有两种来源：一是 2020 年第七次全国人口普查的地级行政区常住人口（取自国家统计局和各省的七普公报，每个数字的出处写在面板里，不带“约”）；二是对不上普查数的城市，沿用 Natural Earth 同省同名城市的估计值，是对城市及其城区的估计，没有单一年份，前面标“约”。有普查数的城市不再显示估计值；两者都没有的城市人口显示为无数据。排名和“人口相近”把两种数放在一起比较，名次只供参考。搜索支持带空格或不带空格的拼音全拼、拼音首字母和官方罗马字母拼写，ü 可以打作 u 或 v；全拼和名称的匹配排在首字母之前。城市的经济数字（地区生产总值、人均、收入、一般公共预算收入等）来自各市统计公报和统计年鉴，每个数字写着自己的年份和出处链接；还没有官方来源的城市显示为无数据。</p>
      <p><b>省份</b>用国家统计局的 31 个省、自治区、直辖市（不含香港、澳门特别行政区和台湾省）数据：人口为 ${esc(data.nation.nation?.population_year)} 年普查数；地区生产总值为 ${esc(yieldYear("gold"))} 年（初步核算数），就业为 ${esc(yieldYear("food"))} 年末，收入为 ${esc(fieldYear("disposable_income"))} 年，粮食为 ${esc(fieldYear("grain_output"))} 年，研发经费为 ${esc(yieldYear("science"))} 年，发电量为 ${esc(fieldYear("electricity"))} 年，高等学校数为 ${esc(fieldYear("colleges"))} 年，博物馆和图书馆为 ${esc(fieldYear("museum_count"))} 年（每个数字旁都写着它自己的年份）。香港、澳门特别行政区和台湾省不在这些表里，显示为无数据。</p>
      <h4>操作</h4>
      <p>拖动或方向键 / WASD 平移 · 滚轮、+/– 或双击缩放 · 点击城市或省份打开详情 · 按 / 或 ⌘K 搜索 ·
      按 ? 查看全部快捷键 · Esc 关闭。</p>
      <p>地址栏里始终是当前画面的链接（视图、选中的地方）；用“分享”可以复制链接或下载图片。</p>
      <p>本站使用不带 Cookie 的访问统计，只统计页面和功能的使用次数，以及来源页面、所在国家或地区和设备类型，不记录个人信息。</p>
      <p class="muted" style="font-size:12px">由 <a href="https://roseocean.ai/rose?utm_source=chinaciv&amp;utm_medium=footer">Rosé</a> 制作并持续更新 · Rosé 是瑰洋 RoseOcean 的 AI · 数字来自官方统计，逐项附原文链接 · 示意图，非测绘地图</p>`,
    产出: () => `
      ${h2("y-production", "⚙️", "产出")}
      <p>产出是游戏里的数，每种都直接取自一个真实指标，数据为 31 个省、自治区、直辖市（不含香港、澳门特别行政区和台湾省）的数（每项的年份写在下表和面板里）：粮食取自第一产业就业人员数，生产力取自第二产业就业人员数，<b>金币取自地区生产总值</b>，科技取自研发经费，后两项单位为元；文化取自第五次全国经济普查的文化、体育和娱乐业法人单位从业人员数。文化只有省级数字，分市没有可比的统计表，城市显示为无数据（四个直辖市用本省数字）。排名在 31 个省（区、市）之间比较；顶栏合计是它们之和。</p>
      <table>${data.nation.yields.map((y) => `<tr><td class="ic" style="color:${esc(y.color)}">${glyph(y, 26)}</td><td><b style="color:${esc(y.color)}">${esc(y.label)}（游戏产出）</b><br>${esc(y.description)}${y.scope_note ? `<br><span class="muted">口径：${esc(y.scope_note)}</span>` : ""}${y.source ? `<br><span class="muted">来源：${esc(y.source)}</span>` : ""}</td></tr>`).join("")}</table>`,
    省份: () => `
      ${h2("terrain", "🗺️", "省份")}
      <p>点击没有城市的陆地格子，打开它所在的省、自治区、直辖市或特别行政区。每个都附行政区划代码（GB/T 2260）。</p>
      <p>31 个省、自治区、直辖市（不含香港、澳门特别行政区和台湾省）的数字来自国家统计局：常住人口为${esc(data.nation.population_vintage || "2020 年普查数")}；地区生产总值及三次产业增加值（${esc(data.nation.gdp_vintage || `${yieldYear("gold")} 年，初步核算数`)}）、分产业就业人员（${esc(yieldYear("food"))} 年末）、居民人均可支配收入（${esc(fieldYear("disposable_income"))} 年）、发电量（${esc(fieldYear("electricity"))} 年）和高等学校数（${esc(fieldYear("colleges"))} 年）来自《中国统计年鉴》；粮食总产量（${esc(fieldYear("grain_output"))} 年）和研发经费（${esc(fieldYear("rd_spending"))} 年）来自国家统计局的公告和公报。每张表都列在“来源”页。人口和其他数字年份不同，面板上两个年份都写明。</p>
      <p><b>排名</b>在 31 个省、自治区、直辖市（不含香港、澳门特别行政区和台湾省）之间比较，第 1 位最大。香港、澳门特别行政区和台湾省不在这些表里，数字和排名显示为无数据。</p>
      <p><b>相当于全国占比的几倍</b>：某产业在本省就业中的占比，除以它在 31 个省（区、市）合计就业中的占比（推算），只标出明显偏高或偏低的产业。</p>
      ${data.nation.total_note ? `<p><b>顶栏合计：</b>${esc(data.nation.total_note)}</p>` : ""}
      ${data.states ? "" : `<p class="muted">本数据版本没有分省统计文件，省份面板只显示名称和城市。</p>`}`,
    地形: () => {
      const t = data.w?.tables || resolveTables(data.world.tables);
      const hasCover = Array.isArray(data.world.cover);
      const row = (x) => `<tr><td class="nm">${x.color ? `<span class="swatch" style="background:${esc(x.color)}"></span>` : ""}${
        COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(x.name)}</b></td><td>${esc(x.rule || "")}</td></tr>`;
      return `
      ${h2("terrain", "🗺️", "地形")}
      <p>每个格子取其内部 ETOPO1 高程采样的平均值。起伏由这些采样的平均高程和离散程度（标准差）决定；明暗来自与相邻格子的高差，光从西北方向照来。</p>
      <h4>${icon("l-forest", "🌲", { size: 16 })} 地表覆盖</h4>
      ${hasCover
        ? `<p>每格的底色是它的主要地表类型，即格内陆地采样中占比最大的一类。小符号表示混合情况：树木随森林占比增多，田块、芦苇、灌木和草丛分别标出农田、湿地、灌丛和草地。</p>
           <table>${t.cover.filter((x) => x.id > 0).map(row).join("")}</table>`
        : `<p class="muted">本数据版本还没有地表覆盖图层，陆地按高程着色。</p>`}
      <h4>起伏</h4>
      <table>${t.relief.map(row).join("")}</table>
      <h4>${icon("r-hydro", "💧", { size: 16 })} 水域</h4>
      <table>${t.water.filter((x) => x.id > 0).map(row).join("")}</table>
      <h4>境外</h4>
      <p class="muted">邻国（境外陆地）罩一层薄雾，只作参照，不细画。</p>`;
    },
    视图: () => `
      ${h2("layers", "▤", "视图")}
      <p>视图按一个真实数字给地图着色。按 L 依次切换，或点右下角的“视图”按组选择；在图例色带上悬停或拖动，只显示一段数值。</p>
      <p><b>土地</b>视图是每个格子自己的数（MODIS 土地覆盖）。其余视图是<b>整个省的数值</b>，同一省的格子颜色相同；画成灰色的是资料暂缺：这里用的国家统计局分省表不含香港、澳门特别行政区和台湾省，显示为无数据。写着“推算”的是由两个数算出来的，说明里写明了算法和两个数的年份。</p>
      ${lensList.length ? (data.lenses.groups || []).map((g) => {
        const items = lensList.filter((l) => l.group === g.id);
        return !items.length ? "" : `<h4>${esc(g.name)}</h4><table>${items.map((l) => `<tr><td class="ic">${glyph(l, 22)}</td><td><b>${esc(l.name)}</b>（${esc(l.unit)}）<br>${esc(l.description)}<br><span class="muted">来源：${(l.sources || [l.source]).map((id) => esc(srcName(id))).join("；")}${l.source_label ? ` · ${esc(l.source_label)}` : ""}</span></td></tr>`).join("")}</table>`;
      }).join("") : `<p class="muted">本数据版本没有视图文件，只有地形。</p>`}`,
    // World Heritage layer (wonders.json, pipeline/build/wonders_cn.py): the rule sentence and every site, placed or not.
    // The file is fetched the first time the page opens (a small file; null if it is missing).
    世界遗产: () => {
      const d = wonders.doc;
      if (d === undefined && !wonders.loading) {
        wonders.loading = true;
        fetch("data/wonders.json").then((r) => (r.ok ? r.json() : null)).catch(() => null).then((j) => {
          wonders.doc = j;
          wonders.loading = false;
          if (!modal.hidden && nav.querySelector("button.active")?.dataset.page === "世界遗产") show("世界遗产");
        });
      }
      if (!d) return `${h2("w-landmark", "🏛️", "世界遗产")}<p class="muted">${d === null ? "本数据版本没有世界遗产文件。" : "正在读取……"}</p>`;
      const cat = { 文化: "文化遗产", 自然: "自然遗产", 混合: "文化与自然混合遗产" };
      const hidden = d.unplaced.filter((u) => !u.zh).length;
      const shown = d.unplaced.filter((u) => u.zh);
      return `
      ${h2("w-landmark", "🏛️", "世界遗产")}
      <p>地图上的“世界遗产”开关画出下列遗产。${esc(d.rule)}</p>
      <h4>已标在图上（${d.wonders.length} 处）</h4>
      <table>${d.wonders.map((x) => `<tr><td><b>${esc(x.name)}</b><br><span class="muted">${esc(cat[x.category] || "")} · ${esc(x.year)} 年列入 · 标在${esc(x.city)}</span></td></tr>`).join("")}</table>
      <h4>暂未标在图上（${d.unplaced.length} 处）</h4>
      <table>${shown.map((u) => `<tr><td><b>${esc(u.name)}</b><br><span class="muted">${esc(cat[u.category] || "")} · ${esc(u.year)} 年列入${u.location ? ` · ${esc(u.location)}` : ""} · ${esc(u.reason)}</span></td></tr>`).join("")}</table>
      ${hidden ? `<p class="muted">另有 ${hidden} 处自然遗产，来源里只有英文名，没有中文名和所在地，这里不列出，也不标在图上。</p>` : ""}
      <p class="muted">来源：${d.sources.map((id) => esc(srcName(id))).join("；")}。${esc(d.vintage)}。</p>`;
    },
    来源: () => `
      ${h2("pedia", "📖", "来源")}
      ${data.sources.map((s) => `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description)}<br>
        <span class="muted">${esc(s.publisher)} · ${esc(s.license)}${s.vintage ? " · " + esc(s.vintage) : ""} ·
        ${s.homepage ? `<a href="${esc(s.homepage)}" target="_blank" rel="noopener">网站</a>` : "无在线链接"}</span>
        ${lensesOf(s.id).length ? `<br><span class="muted">用于视图：${lensesOf(s.id).map((l) => esc(l.name)).join("、")}</span>` : ""}</p>
        <table>${(s.files || []).map((f) => `<tr><td><code>${esc(f.url)}</code></td><td class="muted" style="white-space:nowrap">${esc((f.retrieved || "").slice(0, 10))}<br>${(f.bytes || 0) < 1e5 ? `${((f.bytes || 0) / 1e3).toFixed(1)} KB` : `${((f.bytes || 0) / 1e6).toFixed(1)} MB`}</td></tr>`).join("")}</table>`).join("")}`,
  };

  const show = (name) => {
    if (!pages[name]) name = "关于本图";
    body.innerHTML = pages[name]();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  nav.innerHTML = `<div class="hd">资料手册</div>` + Object.keys(pages).map((p) => `<button data-page="${esc(p)}">${esc(p)}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  };
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "关于本图") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}
