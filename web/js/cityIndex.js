// The index of the city pages (/c/): server-written HTML; this only counts a click on a city (its code, nothing else).
import { initAnalytics, track } from "./analytics.js";

/** The 6-digit code of the city link a click landed on, else null. */
export function cityOpened(target) {
  const a = target?.closest?.("a[data-city]");
  return a ? a.dataset.city : null;
}

export function start(doc = document, g = globalThis) {
  const main = doc.getElementById("cities");
  if (!main) return;
  initAnalytics(g);
  main.addEventListener("click", (e) => {
    const code = cityOpened(e.target);
    if (code) track("city_index_open", { code });
  });
}

if (typeof document !== "undefined" && document.getElementById("cities")) start();
