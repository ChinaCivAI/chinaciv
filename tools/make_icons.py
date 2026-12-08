"""Draw the site icons from the ChinaCiv mark (seven hexagons, a cream star on the centre one) into web/.

Run from civ/:  uv run python tools/make_icons.py
Writes web/icon.svg (the tab icon), web/favicon.ico (32 px), web/apple-touch-icon.png (180) and web/icon-192.png,
web/icon-512.png, all on one 64-unit grid. Same colours and layout as the social avatar.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

WEB = Path(__file__).resolve().parent.parent / "web"
CREAM, GOLD, BLUE, RED = "#f5eedc", "#c8a45c", "#2b4f8f", "#8b2e2e"
R, DIST, C = 10.4, 19.0, 32.0  # hex circumradius, centre-to-centre distance, grid centre
# ring of six around the centre, pointy-top hexes; angle in degrees (0 = right, clockwise on screen)
RING = [(-120, GOLD), (-60, BLUE), (180, BLUE), (0, GOLD), (120, RED), (60, BLUE)]


def hex_points(cx, cy, r=R * 0.96):  # 0.96 leaves a cream gap between hexes
    return [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in range(-90, 270, 60)]


def star_points(cx=C, cy=C + 0.4, outer=5.6, inner=2.3):
    return [(cx + (outer if i % 2 == 0 else inner) * math.cos(math.radians(-90 + 36 * i)),
             cy + (outer if i % 2 == 0 else inner) * math.sin(math.radians(-90 + 36 * i))) for i in range(10)]


def shapes():
    out = [(hex_points(C + DIST * math.cos(math.radians(a)), C + DIST * math.sin(math.radians(a))), col) for a, col in RING]
    out.append((hex_points(C, C), BLUE))
    out.append((star_points(), CREAM))
    return out


def svg() -> str:
    polys = "".join(f'<path fill="{col}" d="M{" L".join(f"{x:.2f} {y:.2f}" for x, y in pts)}z"/>' for pts, col in shapes())
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="{CREAM}"/>{polys}</svg>\n'


def draw(size: int, rounded: bool = True) -> Image.Image:
    k, ss = size / 64, 4  # draw 4x larger, then shrink: smooth edges
    big = size * ss
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, big - 1, big - 1], radius=(12 * k * ss) if rounded else 0, fill=CREAM)
    for pts, col in shapes():
        d.polygon([(x * k * ss, y * k * ss) for x, y in pts], fill=col)
    return im.resize((size, size), Image.LANCZOS)


def main():
    (WEB / "icon.svg").write_text(svg())
    draw(512).save(WEB / "icon-512.png")
    draw(192).save(WEB / "icon-192.png")
    draw(180, rounded=False).save(WEB / "apple-touch-icon.png")  # iOS rounds the corners itself
    draw(32).save(WEB / "favicon.ico", sizes=[(32, 32)])
    for n in ("icon.svg", "favicon.ico", "apple-touch-icon.png", "icon-192.png", "icon-512.png"):
        print(n, (WEB / n).stat().st_size)


if __name__ == "__main__":
    main()
