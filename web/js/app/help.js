// Keyboard & mouse cheat-sheet.
import { icon } from "../ui/icon.js";

const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
const MOD = isMac ? "⌘" : "Ctrl";

// China build: the resource (R) row is left out (no resource layer yet). Single-letter keys are ignored while an
// input method is composing.
const ROWS = [
  ["移动", [
    [["拖动", "←↑→↓", "W A S D"], "平移地图"],
    [["滚轮", "+", "–"], "放大、缩小"],
    [["双击"], "放大该处"],
    [["双指"], "捏合缩放，拖动平移（触屏）"],
    [["小地图"], "点击或拖动以跳转"],
  ]],
  ["查看", [
    [["点击城市"], "打开城市详情"],
    [["点击陆地"], "打开该省"],
    [["搜索框"], "顶栏里输入城市或省份名，汉字或拼音都行；触屏上直接点它"],
    [["/", `${MOD} K`], "搜索城市和省份（键盘）"],
  ]],
  ["视图", [
    [["L", "Shift L"], "依次切换视图（地形、人口密度、收入……）"],
    [["视图"], "打开全部视图，按组选择"],
    [["色带"], "悬停或拖动图例色带，只显示一段数值"],
    [["←", "→"], "在色带上移动高亮的一段"],
  ]],
  ["面板", [
    [["顶栏数字"], "点开看范围、年份、来源和省份榜单"],
    [["更多"], "窄屏和触屏上，分享、帮助、资料手册收在这个按钮里"],
    [["?"], "打开本帮助"],
    [["Esc"], "依次关闭帮助、搜索、资料手册和详情面板"],
  ]],
];

export function initHelp() {
  const modal = document.getElementById("help");
  if (!modal) return { open() {}, close() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".help-card");
  let restore = null;
  card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="关闭帮助">${icon("close", "✕", { size: 13 })}</button>
    <h2 id="help-title">${icon("help", "?", { size: 22 })}<span>操作说明</span></h2>
    <div class="help-cols">${ROWS.map(([title, rows]) => `
      <section><h3>${title}</h3>${rows.map(([keys, what]) => `
        <div class="help-row"><span class="keys">${keys.map((k) => `<kbd>${k}</kbd>`).join("")}</span><span>${what}</span></div>`).join("")}
      </section>`).join("")}</div>
    <p class="help-foot">每个数字都有公开来源，打开<b>资料手册</b>可以查看。地址栏里的链接总能重新打开当前视图。原作：Andrej Karpathy 的 usaciv，MIT 许可。</p>`;

  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  });
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    e.preventDefault(); // the only focusable control is the close button
    card.querySelector("[data-close]").focus();
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.querySelector("[data-close]").focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    get isOpen() { return !modal.hidden; },
  };
}
