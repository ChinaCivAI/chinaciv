"""Build the public static export of civ/web into dist-public/.

Run from civ/:  uv run python tools/export_public.py [OUT] [--out OUT] [--canonical https://HOST] [--index] [--brand]
With no options the export is the noindex one. --index (needs --canonical) and --brand switch on search and
answer-engine readiness (tools/seo_export.py).
The output directory is deleted and recreated on every run. Nothing is deployed or sent anywhere.
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

CIV = Path(__file__).resolve().parent.parent
SRC = CIV / "web"
DEFAULT_OUT = CIV.parent / "dist-public"

EXCLUDE_DIRS = {"dev"}
EXCLUDE_FILES = {"og-image.png"}
TEXT_EXT = {".html", ".js", ".mjs", ".css", ".json", ".txt", ".svg", ".md", ".map"}
# "sk-" only counts at a word start (an API key prefix), so CSS "mask-image" is not a hit.
FORBIDDEN = [("127.0.0.1", "127.0.0.1"), ("localhost", "localhost"), ("/Users/", "/Users/"),
             (r"(?<![A-Za-z0-9])sk-", "sk-"), ("BEGIN PRIVATE KEY", "BEGIN PRIVATE KEY"), ("op://", "op://")]
# js/app/share.js tests the page's hostname to detect a local run; that line is a check, not a leak.
HOSTNAME_CHECK = "hostname"

ROBOTS = "User-agent: *\nDisallow: /\n"
VERCEL_JSON = """{
  "cleanUrls": false,
  "headers": [
    {
      "source": "/(.*)",
      "headers": [
        { "key": "X-Robots-Tag", "value": "noindex, nofollow" },
        { "key": "X-Content-Type-Options", "value": "nosniff" },
        { "key": "Referrer-Policy", "value": "strict-origin-when-cross-origin" }
      ]
    }
  ]
}
"""
NOINDEX = '<meta name="robots" content="noindex, nofollow">'
# Cloudflare Pages reads these two: the same three headers as vercel.json, and a 404 page (without one, Pages
# answers every unknown path with index.html).
CF_HEADERS = """/*
  X-Robots-Tag: noindex, nofollow
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
"""
NOT_FOUND = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>找不到页面 · 中国策略地图</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0c1626;color:#e8dcc0;font-family:system-ui,"PingFang SC","Microsoft YaHei",sans-serif;text-align:center}a{color:#d9b45a}</style>
</head><body><main><h1>找不到这个页面</h1><p><a href="/">回到全国地图</a>　<a href="/c/">全部城市</a></p></main></body></html>
"""

STATIC_IMPORT = re.compile(r"""(?:^|[;\s}])(?:import|export)\s[^;'"`]*?\sfrom\s*['"]([^'"]+)['"]|(?:^|[;\s])import\s*['"]([^'"]+)['"]""")
DYNAMIC_IMPORT = re.compile(r"""\bimport\(\s*['"]([^'"]+)['"]\s*\)""")


def add_version(out: Path, stamp: str) -> int:
    """Append ?v=<stamp> to every script and stylesheet address in the shipped HTML and JS, so a phone that kept
    old files (WeChat's browser does) fetches the new ones after each publish. Every module specifier gets the
    same stamp, so no module is loaded twice. Data and image addresses are left alone."""
    q = f"?v={stamp}"
    js_spec = re.compile(r"""(["'`])((?:\.{1,2}/|/)?[\w./-]+\.(?:m?js|css))\1""")
    html_ref = re.compile(r"""\b(src|href)=(["'])([^"'?#]+\.(?:m?js|css))\2""")
    n = 0
    for p in sorted(out.rglob("*")):
        if not p.is_file() or p.suffix not in (".html", ".js", ".mjs"):
            continue
        text = p.read_text(encoding="utf-8")
        if p.suffix == ".html":
            new = html_ref.sub(lambda m: f"{m.group(1)}={m.group(2)}{m.group(3)}{q}{m.group(2)}", text)
        else:
            new = js_spec.sub(lambda m: f"{m.group(1)}{m.group(2)}{q}{m.group(1)}"
                              if m.group(2).startswith((".", "/")) else m.group(0), text)
        if new != text:
            p.write_text(new, encoding="utf-8")
            n += 1
    return n


IMMUTABLE = "Cache-Control: public, max-age=31536000, immutable"
SHORT = "Cache-Control: public, max-age=3600, stale-while-revalidate=86400"
ASSET_REF = re.compile(r"""(["'`])((?:\.{1,2}/|/)?[\w./-]+\.(?:m?js|css))(\?[^"'`]*)?\1""")


def unversioned_refs(out: Path):
    """(referencing file, reference) for every script or stylesheet address in the shipped HTML, JS and CSS that has no
    ?v= query, i.e. every address a browser could cache for a year and never see change."""
    found = []
    for p in sorted(out.rglob("*")):
        if not p.is_file() or p.suffix not in (".html", ".js", ".mjs", ".css"):
            continue
        for m in ASSET_REF.finditer(p.read_text(encoding="utf-8", errors="replace")):
            if not (m.group(3) or "").startswith("?v="):
                found.append((p, m.group(2)))
    return found


def cache_headers(out: Path) -> str:
    """Cloudflare _headers rules for caching. A directory is cached for a year (immutable) only when it is js/, css/ or
    vendor/ and no shipped file names a file in it without ?v=<export time> (add_version stamps every module import and
    every script and stylesheet link, so a new export means new addresses). Images, data and the root icons are named
    without a version, so they get a short cache with stale-while-revalidate. HTML has no rule: it stays revalidated."""
    versioned_dirs = {"js", "css", "vendor"}
    for f, ref in unversioned_refs(out):
        # resolve against the file's folder and the site root; a bare "js/x.js" is relative to the page
        for base in (f.parent, out):
            target = (base / ref.lstrip("/")).resolve() if not ref.startswith("/") else (out / ref.lstrip("/")).resolve()
            try:
                rel = target.relative_to(out.resolve())
            except ValueError:
                continue
            if target.is_file() and rel.parts:
                versioned_dirs.discard(rel.parts[0])
    rules = []
    for d in ("js", "css", "vendor"):
        if (out / d).is_dir():
            rules.append((f"/{d}/*", IMMUTABLE if d in versioned_dirs else SHORT))
    for d in ("img", "data"):
        if (out / d).is_dir():
            rules.append((f"/{d}/*", SHORT))
    for f in ("icon.svg", "favicon.ico", "apple-touch-icon.png", "icon-192.png", "icon-512.png", "manifest.webmanifest"):
        if (out / f).is_file():
            rules.append((f"/{f}", SHORT))
    return "".join(f"\n{path}\n  {value}\n" for path, value in rules)


def is_game(rel: Path) -> bool:
    return rel.parts[:2] == ("js", "game")


def js_files(root: Path):
    return [p for p in (root / "js").rglob("*") if p.suffix in (".js", ".mjs")]


def imports_of(text: str):
    static = [a or b for a, b in STATIC_IMPORT.findall(text)]
    return static, DYNAMIC_IMPORT.findall(text)


def game_is_imported(src: Path) -> list:
    """Files outside js/game whose import statements point into a game/ folder."""
    hits = []
    for p in js_files(src):
        rel = p.relative_to(src)
        if is_game(rel) or rel.name.endswith(".test.mjs"):
            continue
        static, dynamic = imports_of(p.read_text(encoding="utf-8", errors="replace"))
        for spec in static + dynamic:
            if spec.startswith(".") and "game" in Path(spec).parts:
                hits.append(f"{rel} -> {spec}")
    return hits


def copy_tree(src: Path, out: Path, keep_game: bool):
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if p.is_dir():
            continue
        parts = rel.parts
        if any(part.startswith(".") for part in parts):
            continue
        if parts[0] in EXCLUDE_DIRS or rel.as_posix() in EXCLUDE_FILES:
            continue
        if p.name.endswith(".test.mjs"):
            continue
        if is_game(rel) and not keep_game:
            continue
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest)


def prune_unreferenced_images(out: Path):
    """Remove files in out/img/ whose name appears in no shipped HTML, linked CSS or JS. Returns the removed names.

    Only img/ is touched; img/c/ (the city cards, named by the og:image of c/<code>/index.html) is kept. A CSS file that index.html does not link (a parked screen's) counts as not shipped.
    """
    img = out / "img"
    if not img.is_dir():
        return []
    index = (out / "index.html").read_text(encoding="utf-8", errors="replace")
    texts = [index]
    for href in re.findall(r'<link[^>]+href=["\']([^"\']+\.css)["\']', index):
        css = out / clean(href)
        if local(href) and css.is_file():
            texts.append(css.read_text(encoding="utf-8", errors="replace"))
    texts += [p.read_text(encoding="utf-8", errors="replace") for p in js_files(out)]
    blob = "\n".join(texts)
    left_out = []
    for p in sorted(img.rglob("*")):
        if p.is_file() and p.relative_to(img).parts[0] != "c" and p.name not in blob:  # img/c/: city cards, named by c/<code>/ pages
            left_out.append(p.relative_to(out).as_posix())
            p.unlink()
    return left_out


def add_noindex(index: Path):
    html = index.read_text(encoding="utf-8")
    if re.search(r'<meta\s+name=["\']robots["\']', html, re.I):
        html = re.sub(r'<meta\s+name=["\']robots["\'][^>]*>', NOINDEX, html, count=1, flags=re.I)
    else:
        m = re.search(r"<head[^>]*>", html, re.I)
        if not m:
            raise SystemExit("FAIL: index.html has no <head>")
        html = html[: m.end()] + "\n  " + NOINDEX + html[m.end():]
    index.write_text(html, encoding="utf-8")


def local(ref: str) -> bool:
    return bool(ref) and not re.match(r"^(?:[a-z][a-z0-9+.-]*:|//|#)", ref, re.I)


def clean(ref: str) -> str:
    return ref.split("#")[0].split("?")[0]


def check(out: Path, indexed: bool = False):
    errors, warnings = [], []

    # 5a. forbidden strings in text files
    for p in sorted(out.rglob("*")):
        if p.is_file() and p.suffix.lower() in TEXT_EXT:
            text = p.read_text(encoding="utf-8", errors="replace")
            for pat, label in FORBIDDEN:
                for line in text.splitlines():
                    if re.search(pat, line) and not (p.name == "share.js" and ".test(hostname)" in line):
                        errors.append(f"forbidden string {label!r} in {p.relative_to(out)}")
                        break

    # 5b. files referenced by index.html and css
    index = (out / "index.html").read_text(encoding="utf-8")
    refs = re.findall(r'(?:src|href)=["\']([^"\']+)["\']', index)
    # only linked CSS counts: a parked sheet (css/opening.css) may name pictures the export leaves out
    for css in [out / r for r in refs if local(r) and clean(r).endswith(".css") and (out / clean(r)).is_file()]:
        for u in re.findall(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", css.read_text(encoding="utf-8")):
            if local(u):
                target = (css.parent / clean(u)).resolve()
                if not target.exists():
                    errors.append(f"{css.relative_to(out)} references missing {u}")
    for r in refs:
        # an address that starts with "/" is relative to the export root; a folder address needs its index.html
        target = out / clean(r).lstrip("/")
        if local(r) and not (target.exists() and (not target.is_dir() or (target / "index.html").is_file())):
            if not indexed and clean(r).rstrip("/") == "data" and target.is_dir():
                # the open-data page is written only by the indexed export (seo_export: --canonical/--index); a plain staging copy has none
                warnings.append("index.html links to data/, whose page only the indexed export writes")
            else:
                errors.append(f"index.html references missing {r}")

    # 5b2. every city page (c/<code>/index.html) has its card (img/c/<code>.jpg) in the export
    for page in sorted((out / "c").glob("*/index.html")):
        card = out / "img" / "c" / f"{page.parent.name}.jpg"
        if not card.is_file():
            errors.append(f"{page.relative_to(out)} has no card img/c/{page.parent.name}.jpg")

    # 5b3. every city a ranking page links to (rank/<slug>/index.html, rank/index.html) has its page in the export
    for page in sorted((out / "rank").glob("**/index.html")):
        for code in sorted(set(re.findall(r'href="/c/(\d{6})/"', page.read_text(encoding="utf-8")))):
            if not (out / "c" / code / "index.html").is_file():
                errors.append(f"{page.relative_to(out)} links to c/{code}/, which is not in the export")

    # 5c. static import chain from js/main.js
    seen, stack = set(), [out / "js" / "main.js"]
    if not stack[0].exists():
        errors.append("js/main.js missing")
        stack = []
    while stack:
        f = stack.pop()
        if f in seen:
            continue
        seen.add(f)
        static, dynamic = imports_of(f.read_text(encoding="utf-8", errors="replace"))
        for spec, must in [(s, True) for s in static] + [(d, False) for d in dynamic]:
            if not spec.startswith("."):
                (errors if must else warnings).append(f"{f.relative_to(out)} imports non-relative {spec}")
                continue
            t = (f.parent / spec).resolve()
            if t.exists():
                stack.append(t)
            elif must:
                errors.append(f"{f.relative_to(out)} imports missing {spec}")
            else:
                warnings.append(f"dynamic import {spec} in {f.relative_to(out)} not found (optional)")

    # 5d. data files fetched by the code
    names = set()
    for p in js_files(out):
        names.update(re.findall(r"""loadJSON\(\s*['"]([a-z0-9_-]+)['"]""", p.read_text(encoding="utf-8", errors="replace")))
    main = (out / "js" / "main.js").read_text(encoding="utf-8")
    required = set(re.findall(r"""loadJSON\(\s*['"]([a-z0-9_-]+)['"]\s*\)""", main))
    for n in sorted(names):
        if not (out / "data" / f"{n}.json").exists():
            (errors if n in required else warnings).append(f"data/{n}.json missing" + ("" if n in required else " (optional)"))
    return errors, warnings


def build(out: Path = DEFAULT_OUT, canonical=None, index=False, brand=False, cf_token="", credit_link=""):
    if index and not canonical:
        raise SystemExit("--index requires --canonical https://HOST")
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    game_hits = game_is_imported(SRC)
    copy_tree(SRC, out, keep_game=bool(game_hits))
    # MIT: the licence notice travels with the source
    shutil.copy2(SRC.parent / "LICENSE", out / "LICENSE.txt")
    (out / "robots.txt").write_text(ROBOTS)
    (out / "vercel.json").write_text(VERCEL_JSON)
    (out / "_headers").write_text(CF_HEADERS)
    (out / "404.html").write_text(NOT_FOUND, encoding="utf-8")
    add_noindex(out / "index.html")
    if canonical or index or brand:
        try:
            from tools import seo_export
        except ImportError:  # run as a script from civ/
            import seo_export
        seo_export.apply(out, canonical, index, brand, cf_token, credit_link)
        if index and (out / "api").is_dir():  # the static API: open to any origin, a short cache, never the immutable rule
            try:
                from tools import api_v1
            except ImportError:
                import api_v1
            with open(out / "_headers", "a", encoding="utf-8") as f:
                f.write("\n" + api_v1.HEADERS)
    left_out = prune_unreferenced_images(out)
    errors, warnings = check(out, indexed=index)
    if not errors:
        import time
        add_version(out, time.strftime("%Y%m%d%H%M"))
        with open(out / "_headers", "a", encoding="utf-8") as f:
            f.write(cache_headers(out))

    files = [p for p in out.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    print(f"output: {out}")
    print(f"js/game: {'KEPT, imported by: ' + '; '.join(game_hits) if game_hits else 'excluded (nothing outside it imports it)'}")
    print(f"files: {len(files)}  bytes: {total}")
    print("img/ left out (no shipped HTML, CSS or JS names them): " + (", ".join(left_out) if left_out else "none"))
    print("largest:")
    for p in sorted(files, key=lambda p: p.stat().st_size, reverse=True)[:5]:
        print(f"  {p.stat().st_size:>10}  {p.relative_to(out)}")
    for w in warnings:
        print(f"warning: {w}")
    if errors:
        print("EXPORT FAILED:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out_pos", nargs="?", metavar="OUT", help="output directory (default: ../dist-public)")
    ap.add_argument("--out", help="output directory (same as OUT)")
    ap.add_argument("--canonical", metavar="https://HOST", help="canonical and og:url host for every page")
    ap.add_argument("--index", action="store_true", help="indexable export (needs --canonical)")
    ap.add_argument("--brand", action="store_true", help="name the site ChinaCiv 中国文明地图")
    ap.add_argument("--cf-token", default="", metavar="HEX", help="Cloudflare Web Analytics token for the --canonical host (omit for no counter)")
    ap.add_argument("--credit-link", default="", metavar="URL", help="link the name Rosé in the footer credit line to this URL (default: no link)")
    a = ap.parse_args()
    if a.index and not a.canonical:
        ap.error("--index requires --canonical")
    if a.cf_token and not re.fullmatch(r"[0-9a-f]{32}", a.cf_token):
        ap.error("--cf-token must be 32 hex characters")
    if a.credit_link and not re.fullmatch(r"https://[^\s\"'<>]+", a.credit_link):
        ap.error("--credit-link must be an https URL")
    if a.canonical and not re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d+)?/?", a.canonical):
        ap.error("--canonical must look like https://host")
    sys.exit(build(Path(a.out or a.out_pos or DEFAULT_OUT), a.canonical, a.index, a.brand, a.cf_token, a.credit_link))
