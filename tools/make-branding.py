#!/usr/bin/env python3
"""Build the fork's app icon set from a one-colour SVG mark.

  uv run -q --with resvg-py --with pillow python tools/make-branding.py <mark.svg> branding/icon-prod

Output matches upstream's apps/desktop/assets/icon-prod/ file names: icon.ico (16-256),
icon.png and art-512.png (512), 32x32, 64x64, 128x128, 128x128@2x (256), plus preview.png.
Style follows upstream's icon: a dark rounded tile, full bleed, with the mark in white.
"""
import io
import re
import sys
from pathlib import Path

import resvg_py
from PIL import Image, ImageDraw

TILE = (28, 28, 30, 255)      # near-black, like upstream's tile
MARK = "#ffffff"
RADIUS = 0.225                # corner radius / side
SCALE_SMALL = 0.80            # mark height / side at <= 48 px (legibility in taskbar, tray)
SCALE_LARGE = 0.66            # mark height / side above that


def mark_png(svg_text, height):
    svg = re.sub(r'fill="#000(000)?"', f'fill="{MARK}"', svg_text)
    data = bytes(resvg_py.svg_to_bytes(svg_string=svg, height=height))
    return Image.open(io.BytesIO(data)).convert("RGBA")


def tile(svg_text, size):
    ss = 4 if size < 256 else 2                       # supersample, then downsample
    big = size * ss
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, big - 1, big - 1), radius=int(big * RADIUS), fill=TILE)
    scale = SCALE_SMALL if size <= 48 else SCALE_LARGE
    m = mark_png(svg_text, int(big * scale))
    im.alpha_composite(m, ((big - m.width) // 2, (big - m.height) // 2))
    return im.resize((size, size), Image.LANCZOS)


def main(svg_path, out_dir):
    svg_text = Path(svg_path).read_text()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = {"icon.png": 512, "art-512.png": 512, "32x32.png": 32, "64x64.png": 64,
             "128x128.png": 128, "128x128@2x.png": 256}
    for name, size in files.items():
        tile(svg_text, size).save(out / name)
    ico_sizes = [16, 24, 32, 48, 64, 256]
    frames = [tile(svg_text, s) for s in ico_sizes]
    frames[-1].save(out / "icon.ico", sizes=[(s, s) for s in ico_sizes], append_images=frames[:-1])
    # Preview: every size on dark and light backgrounds, as Windows shows them.
    sizes = [16, 24, 32, 48, 64, 128, 256]
    w = sum(sizes) + 20 * (len(sizes) + 1)
    sheet = Image.new("RGBA", (w, 2 * (256 + 40)), (255, 255, 255, 255))
    ImageDraw.Draw(sheet).rectangle((0, 0, w, 256 + 40), fill=(32, 32, 32, 255))
    for row in range(2):
        x = 20
        for s in sizes:
            sheet.alpha_composite(tile(svg_text, s), (x, row * (256 + 40) + 20 + (256 - s) // 2))
            x += s + 20
    sheet.save(out.parent / "preview.png")
    print("wrote", ", ".join(sorted(p.name for p in out.iterdir())), "+ preview.png")


if __name__ == "__main__":
    main(*sys.argv[1:3])
