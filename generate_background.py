"""Generates a FALLBACK animated rain GIF (rain_bg.gif) and the app icon.
Rain AI normally ships with the user's own rain_bg.gif; this script only creates a stand-in
if that file is missing:  python generate_background.py [--force] [--icon]"""
import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent


def make_rain(path, w=960, h=540, frames=40, drops=220, seed=7):
    rnd = random.Random(seed)
    ds = [(rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(14, 34), rnd.uniform(18, 34), rnd.randint(70, 170)) for _ in range(drops)]
    out = []
    for f in range(frames):
        img = Image.new("RGB", (w, h))
        px = ImageDraw.Draw(img)
        for y in range(h):  # dusk gradient
            t = y / h
            px.line([(0, y), (w, y)], fill=(int(8 + 14 * t), int(12 + 20 * t), int(22 + 30 * t)))
        dr = ImageDraw.Draw(img, "RGBA")
        for x, y0, ln, sp, a in ds:
            y = (y0 + sp * f) % (h + ln) - ln  # period divides evenly -> seamless loop
            dr.line([(x - 0.2 * ln, y), (x, y + ln)], fill=(170, 200, 240, a), width=1)
        out.append(img)
    out[0].save(path, save_all=True, append_images=out[1:], duration=50, loop=0, optimize=True)


def make_icon(path):
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([8, 8, size - 8, size - 8], 56, fill=(10, 16, 28, 255), outline=(94, 200, 255, 255), width=6)
    d.ellipse([60, 54, 196, 150], fill=(94, 200, 255, 255))
    for x in (84, 124, 164):
        d.line([(x, 168), (x - 14, 214)], fill=(150, 215, 255, 255), width=9)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, sizes=[(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)])


if __name__ == "__main__":
    gif = ROOT / "rain_bg.gif"
    if "--force" in sys.argv or not gif.exists():
        make_rain(gif)
        print("Created fallback", gif)
    else:
        print(gif, "already exists (use --force to overwrite).")
    ico = ROOT / "assets" / "icons" / "rain_ai.ico"
    if "--icon" in sys.argv or not ico.exists():
        make_icon(ico)
        print("Created", ico)
