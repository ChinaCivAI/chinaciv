// The filter bar of a ranking page (/rank/<measure>/): a province <select> hides the rows of other provinces, a city search box
// scrolls to the first matching row and marks it. The tables are complete without this script; the bar is hidden until it runs.
// Nothing is computed: a row keeps the rank it was printed with.
function init(doc = document) {
  const bar = doc.getElementById("rk-bar");
  const sel = doc.getElementById("rk-prov");
  const find = doc.getElementById("rk-find");
  const status = doc.getElementById("rk-status");
  if (!bar || !sel || !find) return;
  const rows = [...doc.querySelectorAll("tr[data-prov]")];
  const first = doc.querySelector("table.rk-t");
  bar.hidden = false;
  const clearHit = () => rows.forEach((r) => r.classList.remove("rk-hit"));
  const apply = () => {
    const p = sel.value;
    for (const r of rows) r.hidden = !!p && r.dataset.prov !== p;
    clearHit();
    const n = first ? [...first.querySelectorAll("tr[data-prov]")].filter((r) => !r.hidden).length : 0;
    status.textContent = p ? `${p}：${n} 个城市` : "";
  };
  const search = () => {
    clearHit();
    const q = find.value.trim();
    if (!q) return;
    const hit = rows.find((r) => !r.hidden && r.dataset.name.includes(q));
    if (!hit) { status.textContent = `没有找到“${q}”`; return; }
    status.textContent = "";
    hit.classList.add("rk-hit");
    hit.scrollIntoView({ block: "center" });
  };
  sel.addEventListener("change", apply);
  find.addEventListener("input", search);
  find.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); search(); } });
}
if (typeof document !== "undefined") init();
