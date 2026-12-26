"""Make the raster icons from the colour tile: python packaging/icons.py   (needs Pillow)"""
import re
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).parent
PUBLIC = HERE.parent / "web" / "public"
SVG = (PUBLIC / "logos/unclash/favicon.svg").read_text()


def tile(size, margin=0.0, big=4):
    """The tile at `size` pixels. Apple wants free space round an icon, so `margin` is a part of the side."""
    n = size * big
    side = n * (1 - 2 * margin)
    at = lambda v: n * margin + v / 96 * side
    im = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(im)
    radius, back = re.search(r'rx="(\d+)" fill="(#\w+)"', SVG).groups()
    d.rounded_rectangle((at(0), at(0), at(96) - 1, at(96) - 1), int(radius) / 96 * side, fill=back)
    dx, dy, k = map(float, re.search(r"translate\(([\d.]+) ([\d.]+)\) scale\(([\d.]+)\)", SVG).groups())
    for fill, path in re.findall(r'<path fill="(#\w+)" d="([^"]+)"', SVG):
        for shape in filter(None, re.split(r"[Mz]", path)):
            v = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", shape)]
            if re.search(r"[A-Za-z]", shape):
                raise SystemExit("The tile has a shape that this script does not know")
            d.polygon([(at(x * k + dx), at(y * k + dy)) for x, y in zip(v[::2], v[1::2])], fill=fill)
    return im.resize((size, size), Image.LANCZOS)


tile(512).save(PUBLIC / "assets/icon-512.png", optimize=True)
tile(256).save(HERE / "unclash.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
tile(1024, 100 / 1024).save(HERE / "unclash.icns")
