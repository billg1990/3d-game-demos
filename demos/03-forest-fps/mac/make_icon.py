#!/usr/bin/env python3
"""Draws the app icon: a pine in a sight on dark green. Writes icon.icns (committed; the build only copies it).

    python make_icon.py [--png <file>]      needs Pillow; --png also saves the 1024-pixel picture to look at
"""

import argparse
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

SIZE = 1024
SCALE = 4  # drawn this much larger and reduced, for smooth edges
PLATE = (100, 100, 924, 924)  # Apple's icon grid: a rounded square of 824 in 1024
RADIUS = 185
CENTRE = 512

TOP, BOTTOM = (62, 104, 74), (15, 32, 24)
BOUGHS = [  # top of the tier, its lower edge, half its width
    (296, 442, 86),
    (376, 550, 126),
    (472, 654, 166),
]
LEFT, RIGHT = (146, 196, 116), (84, 142, 86)
TRUNK = (122, 84, 56)
SIGHT = (255, 150, 58)


def scaled(*values: float) -> list[int]:
    return [round(value * SCALE) for value in values]


def new_layer() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    layer = Image.new("RGBA", (SIZE * SCALE, SIZE * SCALE), (0, 0, 0, 0))
    return layer, ImageDraw.Draw(layer)


def plate_mask() -> Image.Image:
    mask = Image.new("L", (SIZE * SCALE, SIZE * SCALE), 0)
    ImageDraw.Draw(mask).rounded_rectangle(scaled(*PLATE), RADIUS * SCALE, fill=255)
    return mask


def background() -> Image.Image:
    column = Image.new("RGB", (1, SIZE))
    for y in range(SIZE):
        t = min(max((y - PLATE[1]) / (PLATE[3] - PLATE[1]), 0), 1)
        column.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)))
    picture = column.resize((SIZE * SCALE, SIZE * SCALE), Image.BILINEAR).convert("RGBA")
    glow, draw = new_layer()
    draw.ellipse(scaled(302, 262, 722, 682), fill=(196, 226, 170, 70))
    picture.alpha_composite(glow.filter(ImageFilter.GaussianBlur(70 * SCALE)))
    return picture


def pine() -> Image.Image:
    """Three tiers, lit from the left; each lower edge sags in the middle."""
    layer, draw = new_layer()
    draw.rectangle(scaled(490, 640, 534, 728), fill=TRUNK)
    for top, edge, half in reversed(BOUGHS):
        for side, colour in ((-1, LEFT), (1, RIGHT)):
            curve = [
                (CENTRE + side * half * (1 - i / 12), edge + 20 * math.sin(math.pi / 2 * i / 12))
                for i in range(13)
            ]
            points = [(CENTRE, top), *curve]
            draw.polygon([tuple(scaled(x, y)) for x, y in points], fill=colour)
    return layer


def sight() -> Image.Image:
    layer, draw = new_layer()
    radius, width = 300, 26
    box = scaled(CENTRE - radius, CENTRE - radius, CENTRE + radius, CENTRE + radius)
    draw.ellipse(box, outline=SIGHT, width=width * SCALE)
    inner, outer = 236, 356
    for a, b in ((CENTRE - outer, CENTRE - inner), (CENTRE + inner, CENTRE + outer)):
        draw.rounded_rectangle(scaled(a, CENTRE - 13, b, CENTRE + 13), 13 * SCALE, fill=SIGHT)
        draw.rounded_rectangle(scaled(CENTRE - 13, a, CENTRE + 13, b), 13 * SCALE, fill=SIGHT)
    return layer


def draw_icon() -> Image.Image:
    picture = background()
    tree = pine()
    shadow = Image.new("RGBA", tree.size, (4, 12, 8, 255))
    shadow.putalpha(ImageChops.offset(tree.getchannel("A"), 0, 14 * SCALE).point(lambda a: a * 5 // 10))
    picture.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14 * SCALE)))
    picture.alpha_composite(tree)
    picture.alpha_composite(sight())
    picture.putalpha(plate_mask())
    return picture.resize((SIZE, SIZE), Image.LANCZOS)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--png", type=Path)
    options = parser.parse_args()
    icon = draw_icon()
    icon.save(Path(__file__).resolve().parent / "icon.icns")
    if options.png:
        icon.save(options.png)


if __name__ == "__main__":
    main()
