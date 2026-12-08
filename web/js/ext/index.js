// Extension loader. Each entry is a folder under web/js/ext/ whose index.js exports install(app) (sync or async).
// `app` is the API object built in main.js (also window.__app). A missing folder is fine: it is reported with
// console.info and skipped, so an extension can be left out without breaking the app. A failing install() is logged
// as an error and does not stop the others. Modules are fetched in parallel and installed in list order.
// layers/: static map layers and their toggles. China build: only the ports-and-airports layer has Chinese data, so
// only its switch is registered and only infrastructure.json is fetched (see layers/index.js).
// China build: advisors/ stays on disk but is not loaded; it reads US-only data (BLS, ACS, counties, federal land,
// bases) that has no Chinese counterpart yet, so it would show English and empty panels.
// opening/: the opening screen (pick a home city, or go straight to the national view).
// opening/ is parked (5 Dec 2026: straight to the map); add "./opening/index.js" back to restore it.
const MODULES = ["./cityView/index.js", "./layers/index.js"];

export async function installExtensions(app, list = MODULES) {
  const loads = list.map((spec) => import(spec).then((m) => ({ m }), (err) => ({ err })));
  const installed = [];
  for (let k = 0; k < list.length; k++) {
    const spec = list[k];
    const { m, err } = await loads[k];
    if (err) {
      console.info(`extension ${spec} not loaded (${err.message || err})`);
      continue;
    }
    if (typeof m.install !== "function") {
      console.info(`extension ${spec} has no install(app); skipped`);
      continue;
    }
    try {
      await m.install(app);
      installed.push(spec);
    } catch (e) {
      console.error(`extension ${spec} failed to install`, e);
    }
  }
  app.extensions = installed;
  app.emit?.("extensions", installed);
  return installed;
}
