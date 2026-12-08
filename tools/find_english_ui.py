#!/usr/bin/env python3
"""Find English left in the browser interface (ZH-UI-1 proof). Standard library only.

Scans civ/web/index.html and every .js file the page loads (static and dynamic imports followed from js/main.js,
plus the extension list in js/ext/index.js; js/game/ is skipped), the same for the city pages (imports followed from
js/cityPage.js and js/cityIndex.js), and the generated HTML of web/c/index.html and three sample city pages. Prints each string literal, template text or
HTML text node that still holds 3 or more consecutive Latin letters, unless it is code (event names, selectors,
CSS values, data keys, console and Error messages) or matches a line in find_english_ui.allow beside this file.

Usage: python3 civ/tools/find_english_ui.py        (prints nothing when the interface is clean; exit 1 otherwise)
"""
from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
JS = WEB / "js"
SKIP_DIRS = [JS / "game"]

LATIN = re.compile(r"[A-Za-z]{3,}")
VISIBLE_ATTRS = {"title", "aria-label", "placeholder", "alt", "aria-description", "aria-roledescription", "data-tip"}

# Calls whose string arguments are code, never shown: (name, which args) — None means all arguments.
CODE_CALLS = {
    "normalize": None, "querySelector": None, "querySelectorAll": None, "getElementById": None, "getElementsByClassName": None,
    "closest": None, "matches": None, "addEventListener": 0, "removeEventListener": 0, "dispatchEvent": None,
    "createElement": None, "createElementNS": None, "getAttribute": None, "removeAttribute": None,
    "hasAttribute": None, "toggleAttribute": None, "setAttribute": 0, "add": None, "remove": None, "toggle": None,
    "contains": None, "replace": 0, "getContext": None, "matchMedia": None, "fetch": None, "import": None,
    "log": None, "warn": None, "error": None, "info": None, "debug": None, "Error": None, "TypeError": None,
    "getItem": None, "setItem": 0, "removeItem": None, "getPropertyValue": None, "setProperty": 0,
    "Event": 0, "CustomEvent": 0, "on": 0, "off": 0, "emit": 0, "once": 0, "toLocaleString": 0,
    "NumberFormat": 0, "DateTimeFormat": 0, "startsWith": None, "endsWith": None, "split": None, "join": None,
    "includes": None, "indexOf": None, "has": None, "get": None, "set": 0, "delete": None, "hasIcon": None,
    "drawIcon": 1, "icon": None, "toBlob": None, "createLinearGradient": None, "require": None, "assert": None,
    "loadJSON": None, "loadOptional": None, "dataUrl": None, "url": None, "lens": None, "layerActive": None,
    "isActive": None, "mode": 0, "register": 0, "getComputedStyle": None, "focusMode": 0, "setMode": 0,
}


def tokenize(src: str):
    """Yield (kind, value, line) for JS: kinds 'str', 'tpl' (list of static parts), 'id', 'punct'."""
    out = []
    i, n, line = 0, len(src), 1
    regex_ok = True  # whether a '/' here starts a regex literal

    def scan(i, line, stop_brace):
        nonlocal regex_ok
        depth = 0
        while i < n:
            c = src[i]
            if c == "\n":
                line += 1
                i += 1
                continue
            if c in " \t\r":
                i += 1
                continue
            if src.startswith("//", i):
                j = src.find("\n", i)
                i = n if j < 0 else j
                continue
            if src.startswith("/*", i):
                j = src.find("*/", i + 2)
                j = n if j < 0 else j + 2
                line += src.count("\n", i, j)
                i = j
                continue
            if c in "'\"":
                j, buf = i + 1, []
                while j < n and src[j] != c:
                    if src[j] == "\\":
                        buf.append(src[j:j + 2])
                        j += 2
                        continue
                    if src[j] == "\n":
                        break
                    buf.append(src[j])
                    j += 1
                out.append(("str", "".join(buf), line))
                i = j + 1
                regex_ok = False
                continue
            if c == "`":
                parts, buf, j, start = [], [], i + 1, line
                while j < n and src[j] != "`":
                    if src[j] == "\\":
                        buf.append(src[j:j + 2])
                        j += 2
                        continue
                    if src.startswith("${", j):
                        parts.append("".join(buf))
                        buf = []
                        out.append(("tpl-open", None, line))
                        idx = len(out) - 1
                        regex_ok = True
                        j, line = scan(j + 2, line, True)
                        out.append(("tpl-close", idx, line))
                        continue
                    if src[j] == "\n":
                        line += 1
                    buf.append(src[j])
                    j += 1
                parts.append("".join(buf))
                out.append(("tpl", parts, start))
                i = j + 1
                regex_ok = False
                continue
            if c == "/" and regex_ok:
                j, in_class = i + 1, False
                while j < n and src[j] != "\n":
                    if src[j] == "\\":
                        j += 2
                        continue
                    if src[j] == "[":
                        in_class = True
                    elif src[j] == "]":
                        in_class = False
                    elif src[j] == "/" and not in_class:
                        break
                    j += 1
                j += 1
                while j < n and src[j].isalpha():
                    j += 1
                out.append(("regex", src[i:j], line))
                i = j
                regex_ok = False
                continue
            if c.isalpha() or c in "_$":
                j = i
                while j < n and (src[j].isalnum() or src[j] in "_$"):
                    j += 1
                word = src[i:j]
                out.append(("id", word, line))
                regex_ok = word in {"return", "typeof", "case", "do", "else", "new", "delete", "void", "in", "of",
                                    "yield", "await", "instanceof"}
                i = j
                continue
            if c.isdigit():
                j = i
                while j < n and (src[j].isalnum() or src[j] in "._"):
                    j += 1
                i = j
                out.append(("num", None, line))
                regex_ok = False
                continue
            if stop_brace and c == "{":
                depth += 1
            if stop_brace and c == "}":
                if depth == 0:
                    return i + 1, line
                depth -= 1
            out.append(("punct", c, line))
            regex_ok = c not in ")]}"
            i += 1
        return i, line

    scan(0, 1, False)
    return out


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        d = dict(attrs)
        for k, v in attrs:
            if v and k in VISIBLE_ATTRS:
                self.items.append((self.getpos()[0], v))
        if tag == "meta" and d.get("content") and (d.get("name") or d.get("property") or "").lower() in (
                "description", "og:title", "og:description", "og:site_name", "og:image:alt", "twitter:title",
                "twitter:description", "twitter:image:alt", "application-name", "apple-mobile-web-app-title"):
            self.items.append((self.getpos()[0], d["content"]))

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.items.append((self.getpos()[0], data))


def html_texts(fragment: str):
    p = _Text()
    try:
        p.feed(fragment)
        p.close()
    except Exception:  # a fragment cut mid-tag: fall back to stripping tags
        return [re.sub(r"<[^>]*>", " ", fragment)]
    return [t for _, t in p.items]


LOOKS_HTML = re.compile(r"<\s*/?[a-zA-Z!]")
CODE_TOKEN = re.compile(r"^[a-z0-9$_][A-Za-z0-9$_\-.:#/\[\]=()%,'\"@+*>~^|?&!;{}]*$")
SPECIAL = re.compile(r"[-_.:#/\[\]=()%\d{};]")


def is_code(s: str) -> bool:
    t = s.strip()
    if not t:
        return True
    toks = t.split()
    if len(toks) == 1:
        tok = toks[0]
        if re.fullmatch(r"[A-Z][a-z]+[.!?…:]*", tok) or re.fullmatch(r"[A-Z]{3,}", tok):
            return False
        return bool(re.fullmatch(r"[A-Za-z0-9$_\-.:#/\[\]=()%,'\"@+*>~^|?&!;{}<>\\\u0001]+", tok))
    if re.fullmatch(r"var\(--[\w-]+(?:,\s*[^)]*)?\)", t):  # a CSS custom property with a fallback
        return True
    # A CSS selector list with pseudo-classes or attribute tests ("button:not([disabled]), [href]").
    if re.fullmatch(r"(?:[\w#.\[\]=:'()\-]+(?:,\s*|$))+", t) and re.search(r"[\[:#]", t):
        return True
    # A selector list ("#a, #b") or a run of empty or one-word HTML attributes (role="img" aria-label="").
    if all(re.fullmatch(r"[#.][\w-]+,?", x) for x in toks) or all(re.fullmatch(r'[\w-]+="[\w\u0001-]*"', x) for x in toks):
        return True
    # Several tokens: CSS, selectors, class lists, font strings. Code only if every token is code-like and one
    # carries a character prose rarely has.
    return all(CODE_TOKEN.match(x) for x in toks) and any(SPECIAL.search(x) for x in toks)


def load_allow():
    rules = []
    f = HERE / "find_english_ui.allow"
    if f.exists():
        for raw in f.read_text(encoding="utf-8").splitlines():
            if not raw.strip() or raw.startswith("#"):
                continue
            pat = raw.split("\t", 1)[0]
            rules.append(re.compile(pat))
    return rules


def residue(text: str, allow) -> str | None:
    t = text
    for r in allow:
        t = r.sub(" ", t)
    return t if LATIN.search(t) else None


def check_string(s: str, allow):
    """Return the offending visible pieces of one string or joined template."""
    bad = []
    if LOOKS_HTML.search(s):
        for piece in html_texts(s):
            piece = piece.replace("\u0001", " ")
            if residue(piece, allow) and not is_code(piece):
                bad.append(piece.strip())
        return bad
    if is_code(s):
        return bad
    if residue(s.replace("\u0001", " "), allow):
        bad.append(s.strip())
    return bad


def call_context(toks, k):
    """If token k is an argument of a call, return (callee name, argument index)."""
    depth, argi, j = 0, 0, k - 1
    while j >= 0:
        kind, v, _ = toks[j]
        if kind == "tpl-close":
            j = v - 1
            continue
        if kind == "punct":
            if v in ")]}":
                depth += 1
            elif v in "([{":
                if depth == 0:
                    if v == "(" and j > 0 and toks[j - 1][0] == "id":
                        return toks[j - 1][1], argi
                    return None, None
                depth -= 1
            elif v == "," and depth == 0:
                argi += 1
            elif v == ";" and depth == 0:
                return None, None
        j -= 1
    return None, None


def skip_by_context(toks, k):
    prev = toks[k - 1] if k > 0 else ("", None, 0)
    nxt = toks[k + 1] if k + 1 < len(toks) else ("", None, 0)
    pv, nv = prev[1] if prev[0] in ("punct", "id") else None, nxt[1] if nxt[0] in ("punct", "id") else None
    if pv in ("case", "from", "import", "in") or nv == "in":
        return True
    if prev[0] == "punct" and pv == "=" and k > 1 and toks[k - 2][1] in ("=", "!"):  # == / ===
        return True
    if nxt[0] == "punct" and nv in ("=", "!") and k + 2 < len(toks) and toks[k + 2][1] == "=":
        return True
    if pv == "[" and nv == "]":
        return True
    if nv == ":" and pv in ("{", ","):  # quoted object key
        return True
    if pv == "=" and k > 1 and toks[k - 2][1] in ("className", "id", "type", "key", "cursor", "font",
                                                    "textAlign", "textBaseline", "lineCap", "lineJoin",
                                                    "globalCompositeOperation", "letterSpacing", "dir", "lang",
                                                    "role", "display", "rel", "target", "download", "href"):
        return True
    name, argi = call_context(toks, k)
    if name in CODE_CALLS:
        which = CODE_CALLS[name]
        if which is None or which == argi:
            return True
    return False


def scan_js(path: Path, allow):
    src = path.read_text(encoding="utf-8")
    toks = tokenize(src)
    found = []
    for k, (kind, v, line) in enumerate(toks):
        if kind not in ("str", "tpl"):
            continue
        s = v if kind == "str" else "\u0001".join(v)
        if not LATIN.search(s):
            continue
        # a template's opening context is before its first tpl-open token; find where it starts
        kk = k
        if kind == "tpl":
            # walk back over the template's inner tokens to the token before it
            j = k - 1
            while j >= 0 and toks[j][0] == "tpl-close":
                j = toks[j][1] - 1
            kk = j + 1
            ctx = toks[:kk] + [("tpl", v, line)] + toks[k + 1:]
            if skip_by_context(ctx, kk):
                continue
        elif skip_by_context(toks, k):
            continue
        for piece in check_string(s, allow):
            found.append((line, piece))
    return found


IMPORT_RE = re.compile(r"""(?:import|export)\s[^;'"]*?from\s*["']([^"']+)["']|import\(\s*["']([^"']+)["']\s*\)|^\s*import\s*["']([^"']+)["']""", re.M)


CITY_SAMPLES = ["430100", "310000", "632500"]  # a prefecture-level city, a 直辖市 (with 历年数据), an autonomous prefecture


def city_html_files():
    return [WEB / "c" / "index.html"] + [WEB / "c" / code / "index.html" for code in CITY_SAMPLES]


def loaded_files():
    seen, todo = [], [JS / "main.js", JS / "cityPage.js", JS / "cityIndex.js"]
    mods = re.search(r"MODULES\s*=\s*\[([^\]]*)\]", (JS / "ext" / "index.js").read_text(encoding="utf-8"))
    if mods:
        todo += [(JS / "ext" / m).resolve() for m in re.findall(r"""["']([^"']+\.js)["']""", mods.group(1))]
    todo.append(JS / "ext" / "index.js")
    while todo:
        f = Path(todo.pop()).resolve()
        if f in seen or not f.exists() or any(f.is_relative_to(d) for d in SKIP_DIRS):
            continue
        seen.append(f)
        for m in IMPORT_RE.finditer(f.read_text(encoding="utf-8")):
            spec = next(g for g in m.groups() if g)
            if spec.startswith("."):
                todo.append((f.parent / spec).resolve())
    return sorted(seen)


def main():
    allow = load_allow()
    rows = []
    html = (WEB / "index.html").read_text(encoding="utf-8")
    p = _Text()
    p.feed(html)
    for ln, t in p.items:
        if residue(t, allow):
            rows.append(("index.html", ln, t.strip()))
    for f in city_html_files():
        if not f.is_file():
            rows.append((str(f.relative_to(WEB)), 0, "missing: run `uv run python -m pipeline all --offline` first"))
            continue
        q = _Text()
        q.feed(f.read_text(encoding="utf-8"))
        for ln, t in q.items:
            if residue(t, allow):
                rows.append((str(f.relative_to(WEB)), ln, t.strip()))
    for f in loaded_files():
        for ln, piece in scan_js(f, allow):
            rows.append((str(f.relative_to(WEB)), ln, piece))
    for path, ln, t in rows:
        print(f"{path}:{ln}: {' '.join(t.split())[:160]}")
    return 1 if rows else 0


if __name__ == "__main__":
    sys.exit(main())
