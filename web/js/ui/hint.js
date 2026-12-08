// First-visit hint: one small line under the top bar, once per browser, for someone who lands on the map from a
// shared link with no instructions. The first tap, click, wheel or key press anywhere
// clears it (no timer: a visitor who is still reading is not hurried).
// A link that carries a view (#city=...) shows it too: that visitor has not seen the map either.
const KEY = "chinaciv.hint.v1";
const TEXT = "用官方统计数据画成的中国六边形地图 · 点任一城市看数据";

export function showFirstHint() {
  if (document.getElementById("first-hint")) return;
  try {
    if (localStorage.getItem(KEY)) return;
    localStorage.setItem(KEY, "1");
  } catch { /* storage blocked (private mode, some in-app browsers): show it anyway, once per visit */ }
  const el = document.createElement("button");
  el.type = "button";
  el.id = "first-hint";
  el.className = "panel first-hint";
  // A real button, not a status message: tapping it closes it. The same advice is permanent in 帮助.
  el.setAttribute("aria-label", `${TEXT}（点一下关闭）`);
  el.textContent = TEXT;
  document.body.appendChild(el);

  const stop = (e) => {
    if (e?.type === "pointerdown" && el.contains(e.target)) return; // the hint's own tap is handled by its click
    removeEventListener("pointerdown", stop, true);
    removeEventListener("wheel", stop, true);
    removeEventListener("keydown", stop, true);
    el.classList.add("gone");
    setTimeout(() => el.remove(), 400);
  };
  el.addEventListener("click", () => stop());
  addEventListener("pointerdown", stop, true);
  addEventListener("wheel", stop, { capture: true, passive: true });
  addEventListener("keydown", stop, true);
}
