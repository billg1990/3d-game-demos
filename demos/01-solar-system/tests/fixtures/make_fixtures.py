#!/usr/bin/env python3
"""Writes tiny orientation test textures into tests/fixtures/assets/.

They prove, in screenshots, that maps are not mirrored, that north is up, that the Moon's
longitude 0 faces Earth, that the ring strip runs from the inner to the outer edge, and that the
cloud, night light and normal map layers land where they should, and that the sky is not mirrored.

Layout of every map: row 0 = north pole, column 0 = longitude -180, east to the right.
Usage: python3 tests/fixtures/make_fixtures.py   (needs Pillow)
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "assets" / "textures"
W, H = 512, 256
BODIES = {
    "sun": "#e09030", "mercury": "#8a8078", "venus": "#c8a868", "earth": "#3868a8",
    "moon": "#808080", "mars": "#b05838", "jupiter": "#c09870", "saturn": "#c8b080",
    "uranus": "#78b8c0", "neptune": "#4060c0",
}


def xy(lon: float, lat: float) -> tuple[float, float]:
    return (lon + 180) / 360 * W, (90 - lat) / 180 * H


def make_map(name: str, color: str) -> None:
    img = Image.new("RGB", (W, H), color)
    draw = ImageDraw.Draw(img)
    # The north polar cap is white, the south polar cap is black.
    draw.rectangle([0, 0, W, xy(0, 75)[1]], fill="white")
    draw.rectangle([0, xy(0, -75)[1], W, H], fill="black")
    for lon in range(-180, 180, 30):
        draw.line([xy(lon, 75), xy(lon, -75)], fill="#d0d0d0")
    for lat in range(-60, 61, 30):
        draw.line([xy(-180, lat), xy(180, lat)], fill="#d0d0d0")
    draw.line([xy(0, 75), xy(0, -75)], fill="red", width=3)  # prime meridian
    draw.line([xy(-180, 0), xy(180, 0)], fill="yellow", width=2)  # equator
    big = ImageFont.load_default(34)
    small = ImageFont.load_default(20)
    for text, lon, lat, font in [
        ("N", 0, 58, big), ("S", 0, -58, big), ("E", 40, 15, big), ("W", -40, 15, big),
        (name, 0, -18, small), ("180", 180, 0, small), (name, 130, 25, small),
    ]:
        for shift in (-360, 0, 360):
            draw.text(xy(lon + shift, lat), text, font=font, fill="white", anchor="mm",
                      stroke_width=2, stroke_fill="black")
    img.quantize(32).convert("RGB").save(OUT / f"{name}_albedo.png", optimize=True)


def make_ring() -> None:
    """Red at the inner edge, blue at the outer edge, a clear gap from 60 to 70 percent."""
    img = Image.new("RGBA", (256, 8))
    for x in range(256):
        u = x / 255
        color = (230, 50, 40, 230) if u < 0.2 else (60, 90, 240, 230) if u > 0.85 else (220, 220, 200, 200)
        if 0.6 < u < 0.7:
            color = (0, 0, 0, 0)
        for y in range(8):
            img.putpixel((x, y), color)
    img.save(OUT / "saturn_ring.png", optimize=True)


def make_earth_layers() -> None:
    """Clouds: one white bar along 45 N. Night lights: a yellow dot every 30 degrees."""
    clouds = Image.new("RGBA", (W, H), (255, 255, 255, 0))
    ImageDraw.Draw(clouds).rectangle([0, xy(0, 50)[1], W, xy(0, 40)[1]], fill=(255, 255, 255, 220))
    clouds.save(OUT / "earth_clouds.png", optimize=True)
    night = Image.new("RGB", (W, H), "black")
    draw = ImageDraw.Draw(night)
    for lon in range(-165, 180, 30):
        for lat in range(-45, 46, 30):
            x, y = xy(lon, lat)
            draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill="#ffd070")
    night.save(OUT / "earth_night.png", optimize=True)


def make_domes() -> None:
    """Mercury normal map (green = north): raised domes, which must be brighter towards the Sun."""
    img = Image.new("RGB", (W, H), (128, 128, 255))
    radius = 16
    for lon in range(-165, 180, 30):
        for lat in range(-45, 46, 30):
            cx, cy = (int(v) for v in xy(lon, lat))
            for dx in range(-radius, radius + 1):
                for dy in range(-radius, radius + 1):
                    d2 = (dx * dx + dy * dy) / radius**2
                    if d2 < 1:
                        nx, ny = 0.7 * dx / radius, -0.7 * dy / radius
                        nz = (1 - nx * nx - ny * ny) ** 0.5
                        img.putpixel((cx + dx, cy + dy),
                                     tuple(round(127.5 + 127.5 * n) for n in (nx, ny, nz)))
    img.save(OUT / "mercury_normal.png", optimize=True)


def make_sky() -> None:
    """The sky is a map like the others, seen from inside, where east is on the left. The text is
    drawn mirrored so that it reads correctly in the game if the mapping is right. Each word names
    the scene axis it belongs to: longitude 0 is +X, longitude 90 is -Z."""
    text = Image.new("RGB", (W, H), "#101828")
    draw = ImageDraw.Draw(text)
    font = ImageFont.load_default(26)
    for lon, word in [(0, "+X"), (90, "-Z"), (180, "-X"), (-90, "+Z")]:
        for lat, line in [(8, word), (-8, f"lon {lon}")]:
            for shift in (-360, 0, 360):  # x runs backwards: mirrored about longitude 0
                draw.text(xy(-lon + shift, lat), line, font=font, fill="white", anchor="mm")
    img = text.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, W, xy(0, 60)[1]], fill="#803030")  # north
    draw.rectangle([0, xy(0, -60)[1], W, H], fill="#305080")  # south
    for lon in range(-180, 180, 30):
        draw.line([xy(lon, 60), xy(lon, -60)], fill="#406040")
    draw.line([xy(-180, 0), xy(180, 0)], fill="yellow")  # ecliptic
    folder = OUT.parent / "skybox"
    folder.mkdir(exist_ok=True)
    img.quantize(32).convert("RGB").save(folder / "starfield.png", optimize=True)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for body, body_color in BODIES.items():
        make_map(body, body_color)
    make_ring()
    make_earth_layers()
    make_domes()
    make_sky()
