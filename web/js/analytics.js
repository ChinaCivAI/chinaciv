// Privacy-light visit counts (Vercel Web Analytics, script-tag variant): no cookies, no personal data. It runs only on
// https, so the local server and the tests never ask for the script. Events carry short fixed names and codes only:
// never a search text, never anything about the visitor.
const SRC = "/_vercel/insights/script.js";
// civ.roseocean.ai is served by Cloudflare, where the Vercel script does not exist: there the counter is Cloudflare Web
// Analytics (site civ.roseocean.ai, set up 6 Dec 2026; page views only, no cookies, no custom events). The token is the
// public one Cloudflare prints in the snippet.
const CF_HOST = "civ.roseocean.ai";
const CF_SRC = "https://static.cloudflareinsights.com/beacon.min.js";
const CF_BEACON = '{"token": "e05fd33a33d14d7d81dce6c2809886ef"}';
// chinaciv.ai: PostHog (project ChinaCiv, US Cloud, added 7 Dec 2026). The token is the public write-only key. Memory
// persistence (no cookies, no local storage), no autocapture, no session recordings: page views plus the named events.
const PH_HOST = "chinaciv.ai";
const PH_SRC = "https://us-assets.i.posthog.com/static/array.js";
const PH_KEY = "phc_zoyAUTTFhuMLjwrBPVY3tFgZjLP7wgD3uXHuY8695VLs";
const started = new WeakSet();

/** Load the counter once. Does nothing off https. `g` is the global object (the window); tests pass a fake. */
export function initAnalytics(g = globalThis) {
  try {
    if (g.location?.protocol !== "https:" || started.has(g)) return;
    started.add(g);
    if (g.location.hostname === PH_HOST) {
      const q = (g._phq = []);
      const s = g.document.createElement("script");
      s.async = true;
      s.src = PH_SRC;
      s.onload = () => {
        try {
          const ph = g.posthog && g.posthog.init ? g.posthog : null;
          if (!ph) return;
          g._phq = null;
          ph.init(PH_KEY, { api_host: "https://us.i.posthog.com", persistence: "memory", autocapture: false,
            disable_session_recording: true, capture_pageview: true, capture_pageleave: true });
          for (const a of q) ph.capture(...a);
        } catch { /* ignore */ }
      };
      g.document.head.appendChild(s);
    }
    if (g.location.hostname === CF_HOST) {
      if (!JSON.parse(CF_BEACON).token) return;
      const s = g.document.createElement("script");
      s.defer = true;
      s.src = CF_SRC;
      s.setAttribute("data-cf-beacon", CF_BEACON);
      g.document.head.appendChild(s);
      return;
    }
    g.va = g.va || function () { (g.vaq = g.vaq || []).push(arguments); };
    const s = g.document.createElement("script");
    s.defer = true;
    s.src = SRC;
    g.document.head.appendChild(s);
  } catch { /* counting must never break the page */ }
}

// Short strings and numbers only.
const clean = (data) => {
  const out = {};
  for (const [k, v] of Object.entries(data || {})) {
    if (typeof v === "number" && Number.isFinite(v)) out[k] = v;
    else if (typeof v === "string") out[k] = v.slice(0, 40);
  }
  return out;
};

/** Count one event. A no-op until initAnalytics has defined window.va; never throws. */
export function track(name, data, g = globalThis) {
  try {
    if (typeof g.va === "function") g.va("event", { name, data: clean(data) });
    if (g._phq) g._phq.push([name, clean(data)]);
    else if (g.posthog && g.posthog.__loaded) g.posthog.capture(name, clean(data));
  } catch { /* ignore */ }
}
