// Touch instructions for the help card. app/help.js lists keyboard and mouse actions; on a touch device (or a phone
// width) a first section with the touch ones goes on top, and the keyboard-only rows stay below for a paired keyboard.
export const TOUCH_ROWS = [
  ["轻点城市", "打开城市详情"],
  ["轻点陆地", "打开该省"],
  ["双指", "捏合缩放，拖动平移"],
  ["拖动", "平移地图"],
  ["双击", "放大该处"],
  ["色带", "轻点或拖动图例色带，只显示一段数值"],
];

export const touchHelpHtml = () => `<section class="help-touch"><h3>触屏操作</h3>${TOUCH_ROWS.map(([k, what]) =>
  `<div class="help-row"><span class="keys"><kbd>${k}</kbd></span><span>${what}</span></div>`).join("")}</section>`;

export function initTouchHelp(mqText = "(pointer: coarse), (max-width: 700px)") {
  const cols = document.querySelector("#help .help-cols");
  if (!cols || typeof matchMedia !== "function") return;
  const mq = matchMedia(mqText);
  const sync = () => {
    cols.querySelector(".help-touch")?.remove();
    if (mq.matches) cols.insertAdjacentHTML("afterbegin", touchHelpHtml());
  };
  mq.addEventListener?.("change", sync);
  sync();
}
