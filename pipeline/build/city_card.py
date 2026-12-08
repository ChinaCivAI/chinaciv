"""The 1200x630 share card of one city (helper of city_pages.py; not a builder).

Drawn with Pillow in the site's own navy and gold (the CSS custom properties of web/css/style.css and the caption strip
of the share image in web/js/app/share.js). Text only: no map, no outline of China, no borders, no generated art; the brand is 中国策略地图 (BRAND), as on the map site.
A CJK font is found on this Mac (Songti first, as the site's serif titles use); if none is found the step fails with a
message. The font file is never copied into the repository.
"""

from __future__ import annotations

from pathlib import Path

W, H = 1200, 630
BRAND = "中国策略地图"
FOOT_TEXT = BRAND + " · 真实统计数据"
QUALITY = 78

# web/css/style.css :root and the share image caption strip
INK = "#efe4c6"
INK_DIM = "#b9ab88"
GOLD = "#c9a45c"
GOLD_BRIGHT = "#ecd08e"
NAME = "#f3e6c4"  # share.js: the selected name
BG_TOP = "#1c2938"  # --panel-2
BG_BOTTOM = "#101923"  # --panel
BLUE = "#2a4d8f"  # the emblem
EMBLEM_DARK = "#120d06"
STAR = "#f8f0d8"

# (file, [(family, style), ...] tried in order). Songti SC is the site's serif; the others are fallbacks on a Mac.
FONT_FILES = [
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
]

_fonts: dict = {}


class FontMissing(RuntimeError):
    pass


def _faces(path: str):
    """Yield (index, family, style) of every face of a font file."""
    from PIL import ImageFont

    i = 0
    while True:
        try:
            f = ImageFont.truetype(path, 20, index=i)
        except (OSError, ValueError):
            return
        yield i, *f.getname()
        i += 1
        if i > 40:
            return


def find_font() -> dict:
    """{'bold': (path, index), 'regular': (path, index), 'label': 'Songti SC Bold / Regular'}; raises FontMissing."""
    if "found" in _fonts:
        return _fonts["found"]
    for path in [p for p in FONT_FILES if Path(p).is_file()]:
        faces = list(_faces(path))
        by = {(fam, sty): i for i, fam, sty in faces}
        for fam in ("Songti SC", "PingFang SC", "Hiragino Sans GB", "Heiti SC"):
            reg = next((by[(fam, s)] for s in ("Regular", "W3", "Medium", "Light") if (fam, s) in by), None)
            bold = next((by[(fam, s)] for s in ("Bold", "Semibold", "Medium", "Regular", "W3") if (fam, s) in by), None)
            if reg is not None:
                bold = reg if bold is None else bold
                found = {"bold": (path, bold), "regular": (path, reg), "label": f"{fam} ({Path(path).name})"}
                _fonts["found"] = found
                return found
    raise FontMissing(
        "no CJK font found for the city cards: looked for Songti, PingFang, Hiragino Sans GB and STHeiti in "
        "/System/Library/Fonts. Run this step on a Mac, or add a font path to "
        "FONT_FILES in pipeline/build/city_card.py (do not copy the font into the repository)."
    )


def _font(kind: str, size: int):
    from PIL import ImageFont

    key = (kind, size)
    if key not in _fonts:
        path, idx = find_font()[kind]
        _fonts[key] = ImageFont.truetype(path, size, index=idx)
    return _fonts[key]


def _fit(draw, text: str, kind: str, size: int, max_w: int, min_size: int = 20):
    """The largest font of this kind (<= size) in which `text` fits `max_w`; the text is never cut."""
    while size > min_size:
        f = _font(kind, size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return _font(kind, min_size)


def _gradient():
    from PIL import Image, ImageColor

    top, bot = ImageColor.getrgb(BG_TOP), ImageColor.getrgb(BG_BOTTOM)
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        t = y / (H - 1)
        c = tuple(round(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        for x in range(W):
            px[x, y] = c
    return img


_bg = None


def _star(draw, cx, cy, R, r, fill):
    import math

    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 else R
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    draw.polygon(pts, fill=fill)


def render(card: dict, out: Path) -> None:
    """card: {name, pinyin|None, sub|None, figures: [{label, value, unit, note}], foot_year|None}. Writes a JPEG."""
    from PIL import ImageDraw

    global _bg
    if _bg is None:
        _bg = _gradient()
    img = _bg.copy()
    d = ImageDraw.Draw(img)

    # frame: thin gold line, like the share image
    d.rectangle([1, 1, W - 2, H - 2], outline=GOLD, width=2)
    d.rectangle([14, 14, W - 15, H - 15], outline="#5f5030", width=1)

    # header: emblem + series name
    ex, ey = 78, 74
    d.ellipse([ex - 30, ey - 30, ex + 30, ey + 30], fill=EMBLEM_DARK)
    d.ellipse([ex - 28, ey - 28, ex + 28, ey + 28], fill=GOLD)
    d.ellipse([ex - 24, ey - 24, ex + 24, ey + 24], fill=BLUE)
    _star(d, ex, ey + 1, 14, 6, STAR)
    d.text((126, ey + 1), BRAND, font=_font("bold", 34), fill=GOLD_BRIGHT, anchor="lm")

    # name, pinyin, province
    left, maxw = 70, W - 140
    f = _fit(d, card["name"], "bold", 156, maxw, 60)
    d.text((left, 238), card["name"], font=f, fill=NAME, anchor="ls")
    y = 238
    x = left
    y += 66
    if card.get("sub"):
        sf = _font("regular", 34)
        d.text((x, y), card["sub"], font=sf, fill=GOLD, anchor="ls")
        x += d.textlength(card["sub"], font=sf) + 28
    if card.get("pinyin"):
        d.text((x, y), card["pinyin"], font=_font("regular", 34), fill=INK_DIM, anchor="ls")

    # gold rule
    d.rectangle([left, 340, W - left, 342], fill=GOLD)
    d.rectangle([left, 345, W - left, 345], fill="#5f5030")

    # figures: up to three columns
    figs = card["figures"][:3]
    colw = (W - 2 * left) // 3
    for i, fg in enumerate(figs):
        x0 = left + i * colw
        inner = colw - 36
        d.text((x0, 392), fg["label"], font=_font("regular", 27), fill=INK_DIM, anchor="ls")
        unit = fg.get("unit") or ""
        vf = _fit(d, fg["value"] + (unit and " " + unit), "bold", 58, inner, 28)
        vsize = vf.size
        d.text((x0, 458), fg["value"], font=vf, fill=GOLD_BRIGHT, anchor="ls")
        if unit:
            vw = d.textlength(fg["value"], font=vf)
            d.text((x0 + vw + 8, 458), unit, font=_font("regular", max(22, int(vsize * 0.55))), fill=INK, anchor="ls")
        if fg.get("note"):
            d.text((x0, 498), fg["note"], font=_font("regular", 24), fill=INK_DIM, anchor="ls")
        if i < len(figs) - 1:
            d.rectangle([x0 + colw - 20, 366, x0 + colw - 19, 510], fill="#3a4658")

    # foot
    d.rectangle([left, 540, W - left, 540], fill="#3a4658")
    d.text((left, 585), FOOT_TEXT, font=_font("regular", 26), fill=INK_DIM, anchor="ls")
    if card.get("foot_year"):
        d.text((W - left, 585), card["foot_year"], font=_font("regular", 26), fill=INK_DIM, anchor="rs")

    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "JPEG", quality=QUALITY, optimize=True, subsampling=2, progressive=False)
