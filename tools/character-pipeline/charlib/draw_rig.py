"""Labelled drawing of a file's skeleton in its rest pose (numpy + Pillow).

    python -m charlib.draw_rig warrior.glb out.png
"""

import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import gltf_io as g


def draw(glb, out, scale=560):
    rig = g.Rig.from_gltf(g.Gltf.load(glb))
    pos, rot = rig.rest_global()
    size = (1500, 1130)
    image = Image.new("RGB", size, "white")
    pen, font, small = ImageDraw.Draw(image), ImageFont.load_default(14), ImageFont.load_default(12)

    def panel(origin, axes, zoom, names, title, center=(0, 0, 0), only=None):
        def to(p):
            d = np.asarray(p) - center
            return origin[0] + d @ axes[0] * zoom, origin[1] - d @ axes[1] * zoom
        pen.text((origin[0] - 150, 12 if origin[1] > 800 and only is None else origin[1] - 230), title, fill="black", font=font)
        for j, p in enumerate(rig.parents):
            if only and rig.names[j] not in only:
                continue
            if p >= 0 and (not only or rig.names[p] in only):
                pen.line((*to(pos[p]), *to(pos[j])), fill=(70, 100, 160), width=3)
            x, y = to(pos[j])
            hot = rig.names[j] == "weapon_r"
            pen.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(200, 30, 40) if hot else (30, 40, 60))
            if names(rig.names[j]):
                pen.text((x + 7, y - 15), rig.names[j].replace("DEF-", ""), fill=(200, 30, 40) if hot else "black", font=small)
        j = rig.index.get("weapon_r")
        if j is not None and names("weapon_r"):
            for axis, color, label in (((1, 0, 0), (220, 40, 40), "+X edge"), ((0, 1, 0), (20, 140, 40), "+Y blade"),
                                       ((0, 0, 1), (40, 70, 220), "+Z flat")):
                a, b = to(pos[j]), to(pos[j] + g.qrot(rot[j], np.array(axis, float)) * 110 / zoom)
                pen.line((*a, *b), fill=color, width=3)
                pen.text((b[0] + 4, b[1] - 4), label, fill=color, font=small)

    finger = lambda n: any(f in n for f in ("f_", "thumb"))  # noqa: E731
    eye = np.eye(3)
    panel((560, 1090), (eye[0], eye[1]), scale, lambda n: not finger(n) and not n.endswith(".R") and n != "weapon_r",
          "front view: +X (the character's left, .L) is to the right, +Y up, metres; bone names without the DEF- prefix")
    panel((1330, 1090), (eye[2], eye[1]), scale, lambda n: False, "side view: +Z (forward) to the right")
    hand = {n for n in rig.names if n.endswith(".R") and finger(n)} | {"DEF-hand.R", "weapon_r"}
    panel((250, 620), (-eye[2], -eye[0]), 1500, lambda n: n in ("DEF-hand.R", "weapon_r", "DEF-thumb.01.R", "DEF-f_index.01.R",
                                                               "DEF-f_pinky.01.R"),
          "right hand from above, fingers up, thumb to the left (rest pose)", pos[rig.index["DEF-f_middle.01.R"]], hand)
    image.quantize(64).save(out, optimize=True)
    return out


if __name__ == "__main__":
    print(draw(sys.argv[1], sys.argv[2]))
