// Map-art extension: static map layers (roads, rail, ports and airports, forts, wonders, trade routes), each drawn into the
// cached map (nothing animates; an idle map draws no frames), with a switch in the "Map layers" menu.
//
// China build: two layers have Chinese data: ports and airports ("hubs"; infrastructure.json from
// pipeline/build/infrastructure_cn.py: 2025 airports and ports, roads and rail empty) and World Heritage sites
// ("wonders"; wonders.json from pipeline/build/wonders_cn.py, whose `rule` sentence is the switch's hover text). The other layers keep their code
// but have no data file, so nothing is fetched for them (no military.json, wonders.json or trade.json requests) and
// their switches are not registered. A switch appears only once the data for its layers has arrived. Add a name to
// DATA_FILES, and the switch's `has` test to TOGGLES, when a layer gets Chinese data.
import { createModel } from "./model.js";
import { makeLayers } from "./layers.js";
import { tips } from "./tips.js";

const DATA_FILES = ["infrastructure", "wonders"];

const TOGGLES = [
  { id: "hubs", label: "港口与机场", icon: "d-harbor", def: true, title: "2025 年全国 65 个港口和 268 个机场，按所在城市标注位置", layers: ["hubs"],
    has: (m) => m.ports.length > 0 || m.airports.length > 0 },
  { id: "wonders", label: "世界遗产", icon: "w-landmark", def: true, title: (m) => m.data.wonders?.rule, layers: ["wonders"],
    has: (m) => m.wonders.length > 0 },
];

export function install(app) {
  const model = createModel(app.w);
  const on = Object.fromEntries(TOGGLES.map((t) => [t.id, t.def]));
  const layers = makeLayers(model, on, { tips, app });
  for (const l of layers) app.registerStaticLayer(l);

  const registered = new Set();
  const addToggles = () => {
    for (const t of TOGGLES) {
      if (registered.has(t.id) || !t.has(model)) continue;
      registered.add(t.id);
      app.ui.addMapToggle({
        id: t.id, label: t.label, icon: t.icon, title: typeof t.title === "function" ? t.title(model) : t.title, default: t.def,
        get: () => on[t.id],
        set: (v) => {
          on[t.id] = !!v;
          app.requestDraw();
        },
      });
    }
  };

  const apply = (name, data) => {
    model.setData(name, data);
    addToggles();
    app.requestDraw();
  };
  for (const name of DATA_FILES) {
    if (app.data[name] !== undefined) apply(name, app.data[name]);
    else app.loadData(name).then((d) => apply(name, d), (err) => console.warn(`map layers: ${name} failed to load`, err));
  }

  // For debugging and the gallery: the model and switches.
  app.mapArt = { model, on, layers };
}
