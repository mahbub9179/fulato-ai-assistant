"""Draws every FULATO icon file from the one flower of the app (app/src/brand.tsx), so they can never differ.

    .venv/Scripts/python setup/logo_files.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

APP = Path(__file__).resolve().parent.parent / "app"
RES = APP / "android" / "app" / "src" / "main" / "res"
PETALS = ("#7eecd8", "#2ccdb2", "#38b6f6", "#4184f6", "#6c6ef5")
INK = "#14152b"
BIG = 1840  # drawn large, then made smaller: smooth edges
U = BIG / 184  # the flower is drawn in a box of 184 units, its middle at 0,0


def flower(face: bool = True) -> Image.Image:
    out = Image.new("RGBA", (BIG, BIG))
    oval = lambda d, x, y, rx, ry, c: d.ellipse([BIG / 2 + (x - rx) * U, BIG / 2 + (y - ry) * U, BIG / 2 + (x + rx) * U, BIG / 2 + (y + ry) * U], fill=c)
    for i, color in enumerate(PETALS):
        one = Image.new("RGBA", (BIG, BIG))
        oval(ImageDraw.Draw(one), 0, -45, 28, 44, color)
        out.alpha_composite(one.rotate(-72 * i, Image.Resampling.BICUBIC))
    d = ImageDraw.Draw(out)
    oval(d, 0, 0, 31, 31, "#ffffff")
    if face:
        oval(d, -11, -3, 5, 7.6, INK)
        oval(d, 11, -3, 5, 7.6, INK)
        for n in range(201):  # M-6 10 Q0 16 6 10
            t = n / 200
            oval(d, -6 + 12 * t, 10 + 12 * t * (1 - t), 1.6, 1.6, INK)
    return out


FLOWER, PLAIN = flower(), flower(False)


def put(size: int, share: float, shape: str = "") -> Image.Image:
    """The flower on nothing, or on a white tile ("tile") or a white circle ("round"). share = its part of the width."""
    s = size * 4
    im = Image.new("RGBA", (s, s))
    if shape:
        edge = max(4, s // 128)
        ImageDraw.Draw(im).rounded_rectangle([0, 0, s - 1, s - 1], s // 2 if shape == "round" else int(s * 0.225), "#ffffff", "#dfe5f0", edge)
    w = int(s * share)
    f = (FLOWER if size >= 40 else PLAIN).resize((w, w), Image.Resampling.LANCZOS)
    im.alpha_composite(f, ((s - w) // 2, (s - w) // 2 + int(w * 0.03)))  # five petals look higher than they are
    return im.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    put(512, 0.96).save(APP / "public" / "icon.png", optimize=True)
    put(512, 0.80, "tile").save(APP / "build" / "icon.png", optimize=True)
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    made = [put(s, 0.94 if s < 40 else 0.82, "" if s < 40 else "tile") for s in sizes]  # no room for a tile in small ones
    made[-1].save(APP / "build" / "icon.ico", sizes=[(s, s) for s in sizes], append_images=made[:-1])
    for name, dpi in (("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)):
        folder = RES / f"mipmap-{name}"
        put(dpi, 0.80, "tile").save(folder / "ic_launcher.png", optimize=True)
        put(dpi, 0.76, "round").save(folder / "ic_launcher_round.png", optimize=True)
        put(dpi * 108 // 48, 0.58).save(folder / "ic_launcher_foreground.png", optimize=True)


if __name__ == "__main__":
    main()
