import { esc } from "../format.js";
import { icon, glyph } from "./icon.js";
import { statDefs, fmtStat } from "./yieldReport.js";

// Narrow screens and touch devices: Share, Help and the Handbook sit behind one 更多 button. css/style.css has the
// same query (in matchMedia below) as its "compact header" block; topbar.test.mjs keeps the two equal.

// What one counter shows. The visible label is the statistic's own name; the scope and year are in the report that
// opens on click, and also in the title for hover. 无数据 never gets a unit.
export function counterView(d) {
  const raw = fmtStat(d, d.value);
  const known = Number.isFinite(d.value);
  const value = known && (d.unit === "people" || d.unit === "workers") ? `${raw}人` : raw;
  const where = known ? [d.scope, d.year].filter(Boolean).join("，") : "";
  const tip = `${d.name}：${d.description}${d.source ? ` 来源：${d.source}。` : ""}${where ? ` 范围与年份：${where}。` : ""} 点击查看范围、年份和报告。`;
  return { value, tip, aria: `${d.name}：${value}。打开报告，查看范围、年份和来源` };
}

// Phones (the same width as the phone block in style.css): shorter search placeholder, the counters inside 更多,
// a share button beside the brand.
export const PHONE_QUERY = "(max-width: 700px)";
export const searchPlaceholder = (phone) => (phone ? "搜城市" : "搜索城市和省份");
// Touch devices (and phones) read touch instructions, not keyboard ones.
export const TOUCH_QUERY = "(pointer: coarse), (max-width: 700px)";
export const helpLabel = (touch) => (touch ? "帮助：触屏操作说明" : "帮助：键盘和鼠标操作说明");

// The national stats are buttons: each opens its report (ui/yieldReport.js, wired in main.js).
export function renderTopbar(nation) {
  const items = statDefs(nation).map((d) => {
    const ic = d.yield ? glyph(d.yield, 17) : icon(d.iconId, d.emoji, { size: 17 });
    const { value, tip, aria } = counterView(d);
    return `<button type="button" class="yield" data-report="${esc(d.key)}" aria-expanded="false" aria-haspopup="dialog" aria-controls="yield-report"
      title="${esc(tip)}" aria-label="${esc(aria)}">
      <span class="ico" style="color:${esc(d.color)}">${ic}</span><span class="lbl">${esc(d.label)}</span><span style="color:${esc(d.color)}">${esc(value)}</span><span class="caret" aria-hidden="true"></span></button>`;
  });
  const el = document.getElementById("yields");
  el.innerHTML = items.join("");
  // When the bar is too narrow for every yield, the row scrolls on its own (search and buttons always fit);
  // a fade on the edges shows there is more.
  const check = () => {
    const max = el.scrollWidth - el.clientWidth;
    el.classList.toggle("clipped", max > 1);
    el.classList.toggle("more-l", max > 1 && el.scrollLeft > 1);
    el.classList.toggle("more-r", max > 1 && el.scrollLeft < max - 1);
  };
  if (typeof ResizeObserver === "function") new ResizeObserver(check).observe(el);
  el.addEventListener("scroll", check, { passive: true });
  check();
  watchBarOverflow(document.getElementById("topbar"));
  initPhoneBar(el);
  initMoreMenu();
  // The turn is the data year (no turn counter exists yet).
  const turn = document.getElementById("turn");
  turn.innerHTML = `<b>${esc(nation.year ?? "")} 年</b> · ${esc(nation.vintage || "")}`;
  turn.title = `${nation.year ?? ""} 年 · ${nation.vintage || ""}`; // the bar may cut the sentence short
}

// ---------------------------------------------------------------------------------------------------------------
// Phone bar: the counters move into the 更多 menu (the very same element, so every handler and the report's
// anchor keep working) and come back when the window is wide again; the search box says 搜城市; the share
// button beside the brand opens the existing share popover (the real #btn-share, which stays in 更多).
function initPhoneBar(yields) {
  const mq = typeof matchMedia === "function" ? matchMedia(PHONE_QUERY) : null;
  const bar = document.getElementById("topbar");
  const menu = document.getElementById("tb-menu");
  const input = document.getElementById("search-input");
  const spacer = bar?.querySelector(".spacer");
  const place = () => {
    const phone = !!mq?.matches;
    if (menu && bar && yields) {
      if (phone && yields.parentElement !== menu) {
        menu.insertBefore(yields, menu.firstChild);
        yields.setAttribute("role", "group");
      } else if (!phone && yields.parentElement === menu) {
        bar.insertBefore(yields, spacer ?? null);
        yields.removeAttribute("role");
      }
    }
    // app/search.js sets "搜索" on narrow windows; on a phone this is the final word.
    if (input && phone) input.placeholder = searchPlaceholder(true);
    else if (input && input.placeholder === "搜城市") input.placeholder = matchMedia("(max-width: 1120px)").matches ? "搜索" : "搜索城市和省份";
  };
  mq?.addEventListener?.("change", place);
  addEventListener("resize", place);
  place();
  setTimeout(place, 0); // after initSearch has run its own placeholder

  const share = document.getElementById("btn-share-top");
  const real = document.getElementById("btn-share");
  const pop = document.getElementById("share-pop");
  if (share && real && !share.dataset.wired) {
    share.dataset.wired = "1";
    let wasOpen = false;
    // The share popover closes itself on any outside press, so a press on this button while it is open has
    // already closed it by the time the click arrives: that click must not open it again.
    share.addEventListener("pointerdown", () => { wasOpen = !!pop && !pop.hidden; });
    share.addEventListener("click", () => {
      if (!wasOpen) {
        real.click();
        // The popover anchors to the real (hidden) button inside 更多; put it under this one instead.
        if (pop && !pop.hidden) {
          const r = share.getBoundingClientRect();
          pop.style.top = `${Math.round(r.bottom + 8)}px`;
          pop.style.left = `${Math.max(8, Math.min(innerWidth - (pop.offsetWidth || 250) - 8, r.left))}px`;
        }
      }
      wasOpen = false;
    });
  }
}

// ---------------------------------------------------------------------------------------------------------------
// 更多 menu

// Which item a key moves to (arrow keys wrap, Home and End jump); null for keys the menu does not use.
export function nextMenuIndex(key, i, n) {
  if (!(n > 0)) return null;
  if (key === "ArrowDown") return i < 0 ? 0 : (i + 1) % n;
  if (key === "ArrowUp") return i < 0 ? n - 1 : (i - 1 + n) % n;
  if (key === "Home") return 0;
  if (key === "End") return n - 1;
  return null;
}

// Share, Help and Handbook are the real #btn-share / #btn-help / #btn-pedia (main.js wires them). In the compact
// header their row turns into a popover that #btn-more opens; they keep their ids and handlers. A closed menu is
// only invisible (not display:none), so Share's popover can still anchor to its button.
function initMoreMenu() {
  const more = document.getElementById("btn-more");
  const menu = document.querySelector("#topbar .tb-buttons");
  if (!more || !menu || more.dataset.wired) return;
  more.dataset.wired = "1";
  menu.id = menu.id || "tb-menu";
  more.setAttribute("aria-controls", menu.id);
  const help = document.getElementById("btn-help");
  if (help) {
    // Icon-only on desktop; in the menu it needs a word. The visible word is part of the accessible name.
    const touchMq = typeof matchMedia === "function" ? matchMedia(TOUCH_QUERY) : null;
    help.setAttribute("aria-label", helpLabel(!!touchMq?.matches));
    touchMq?.addEventListener?.("change", () => help.setAttribute("aria-label", helpLabel(touchMq.matches)));
    if (!help.querySelector(".mi-lbl")) help.insertAdjacentHTML("beforeend", '<span class="mi-lbl">帮助</span>');
  }
  const mq = typeof matchMedia === "function" ? matchMedia("(max-width: 1000px), (pointer: coarse)") : null;
  const items = () => [...menu.querySelectorAll(":scope > button, :scope > .yields > button, :scope > a.tb-link")];
  let open = false;

  // The popover roles only apply while the row is a popover; on desktop they stay plain toolbar buttons.
  function sync() {
    const compact = !!mq?.matches;
    if (!compact && open) setOpen(false);
    if (compact) {
      menu.setAttribute("role", "menu");
      menu.setAttribute("aria-label", "更多");
      items().forEach((b) => b.setAttribute("role", "menuitem"));
    } else {
      menu.removeAttribute("role");
      menu.removeAttribute("aria-label");
      items().forEach((b) => b.removeAttribute("role"));
    }
  }
  function setOpen(on, { focus = false, restore = false } = {}) {
    if (on === open) return;
    open = on;
    more.setAttribute("aria-expanded", String(on));
    menu.classList.toggle("open", on);
    if (on) {
      sync(); // extension buttons may have been added since
      if (focus) items()[0]?.focus();
    } else if (restore) more.focus();
  }

  more.addEventListener("click", () => setOpen(!open, { focus: true, restore: true }));
  more.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" && !open) { e.preventDefault(); setOpen(true, { focus: true }); }
  });
  // Choosing an item: focus goes to 更多 first, so the dialog the item opens (Help, Handbook, Share) hands focus
  // back there when it closes; the menu closes once the item's own handler has run.
  menu.addEventListener("click", (e) => { if (open && e.target.closest("button")) more.focus(); }, true);
  menu.addEventListener("click", (e) => { if (open && e.target.closest("button")) setOpen(false); });
  menu.addEventListener("keydown", (e) => {
    if (!open) return;
    const list = items();
    const to = nextMenuIndex(e.key, list.indexOf(document.activeElement), list.length);
    if (to == null) return;
    e.preventDefault();
    list[to].focus();
  });
  // Escape closes the menu and keeps the map selection (main.js skips a key that is already handled).
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !open) return;
    e.preventDefault();
    setOpen(false, { restore: true });
  });
  document.addEventListener("pointerdown", (e) => {
    if (open && !menu.contains(e.target) && !more.contains(e.target)) setOpen(false);
  });
  // Focus moving elsewhere (Tab out, the search box) closes it without pulling focus back.
  document.addEventListener("focusin", (e) => {
    if (open && !menu.contains(e.target) && e.target !== more) setOpen(false);
  });
  if (mq?.addEventListener) mq.addEventListener("change", sync);
  addEventListener("resize", sync); // some embedded browsers resize without firing the media query's change event
  sync();
}

// Phones scroll the whole bar sideways. Mark which ends have more to show (.more-l / .more-r) so CSS can fade
// them: without a cue the yields look cut off after the second or third value.
function watchBarOverflow(bar) {
  if (!bar || bar.dataset.overflowWatch) return;
  bar.dataset.overflowWatch = "1";
  let raf = 0;
  const update = () => {
    raf = 0;
    const max = bar.scrollWidth - bar.clientWidth;
    bar.classList.toggle("more-l", max > 1 && bar.scrollLeft > 1);
    bar.classList.toggle("more-r", max > 1 && bar.scrollLeft < max - 1);
  };
  const queue = () => { if (!raf) raf = requestAnimationFrame(update); };
  bar.addEventListener("scroll", queue, { passive: true });
  addEventListener("resize", queue);
  if (typeof ResizeObserver === "function") {
    const ro = new ResizeObserver(queue);
    ro.observe(bar);
    for (const child of bar.children) ro.observe(child);
  }
  // Extensions add top-bar buttons later.
  if (typeof MutationObserver === "function") new MutationObserver(queue).observe(bar, { childList: true, subtree: true });
  queue();
}
