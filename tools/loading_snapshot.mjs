// Pre-renders the map's default first view for the loading screen (web/img/loading/phone.webp, desktop.webp).
// Run by hand from civ/ with the local server up:  node tools/loading_snapshot.mjs [http://127.0.0.1:4411/]
// Needs playwright-core (default ~/shop/node_modules/playwright-core, or set PLAYWRIGHT_CORE) and uv (for Pillow's webp).
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import { mkdirSync, statSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.resolve(here, "../web/img/loading");
const url = process.argv[2] || "http://127.0.0.1:4411/";
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE || `${process.env.HOME}/shop/node_modules/playwright-core`);

const CHROME = `${process.env.HOME}/Library/Caches/ms-playwright/chromium-1208/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing`;
// width = output pixels. A slight blur is deliberate: the picture is a dimmed placeholder, and it keeps the files small.
const SHOTS = [
  { name: "phone", viewport: { width: 390, height: 844 }, scale: 2, width: 780, quality: 45, blur: 1.8, maxKB: 45, mobile: true },
  { name: "desktop", viewport: { width: 1280, height: 800 }, scale: 1, width: 1280, quality: 50, blur: 1.2, maxKB: 70, mobile: false },
];

mkdirSync(outDir, { recursive: true });
const tmp = mkdtempSync(path.join(tmpdir(), "loadsnap-"));
const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN || CHROME, args: ["--mute-audio"] });
let bad = 0;
for (const s of SHOTS) {
  const ctx = await browser.newContext({ viewport: s.viewport, deviceScaleFactor: s.scale, isMobile: s.mobile, hasTouch: s.mobile });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: "load" });
  await page.waitForFunction(() => window.__app && !document.getElementById("loading"), null, { timeout: 60000 });
  await page.waitForTimeout(1500);
  // map only: hide every other element (header, panels, dock, hints, toasts)
  await page.addStyleTag({ content: "body > *:not(#map){display:none!important}" });
  await page.waitForTimeout(300);
  const png = path.join(tmp, `${s.name}.png`);
  await page.screenshot({ path: png });
  await ctx.close();
  const out = path.join(outDir, `${s.name}.webp`);
  execFileSync("uv", ["run", "python", "-c",
    "import sys;from PIL import Image,ImageFilter;i=Image.open(sys.argv[1]).convert('RGB');w=int(sys.argv[3]);i=i.resize((w,round(i.height*w/i.width)),Image.LANCZOS) if i.width!=w else i;i=i.filter(ImageFilter.GaussianBlur(float(sys.argv[5])));i.save(sys.argv[2],'WEBP',quality=int(sys.argv[4]),method=6)",
    png, out, String(s.width), String(s.quality), String(s.blur)], { cwd: path.resolve(here, "..") });
  const kb = statSync(out).size / 1024;
  if (kb > s.maxKB) bad++;
  console.log(`${s.name}.webp ${kb.toFixed(1)} KB (budget ${s.maxKB})`);
}
await browser.close();
process.exit(bad ? 1 : 0);
