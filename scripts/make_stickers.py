#!/usr/bin/env python3
"""Make the starter stickers in assets/stickers/ (free to use; made for this project).

    python scripts/make_stickers.py

Each sticker is a PNG with a see-through background: labels (SUBSCRIBE, LIKE,
LOL, WOW, OMG, NEW, WAIT FOR IT, PART 2), speech bubbles and badges. Run it
again to remake them; your own stickers in other folders are left alone.
"""

import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "stickers")


def font(size: int):
    for path in (os.path.join(ROOT, "custom_fonts", "Anton-Regular.ttf"),
                 os.path.expanduser("~/.local/share/fonts/Anton-Regular.ttf"),
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def label(text: str, fill, out: str, fg=(255, 255, 255)):
    f = font(120)
    box = ImageDraw.Draw(Image.new("RGBA", (10, 10))).textbbox((0, 0), text, font=f)
    w, h = box[2] - box[0] + 90, box[3] - box[1] + 70
    im = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((10, 12, w + 10, h + 12), radius=h // 3, fill=(0, 0, 0, 120))       # shadow
    d.rounded_rectangle((4, 4, w + 4, h + 4), radius=h // 3, fill=fill, outline=(255, 255, 255, 255), width=8)
    d.text((4 + 45 - box[0], 4 + 35 - box[1]), text, font=f, fill=fg)
    im.save(out)


def bubble(text: str, out: str):
    f = font(110)
    box = ImageDraw.Draw(Image.new("RGBA", (10, 10))).textbbox((0, 0), text, font=f)
    w, h = max(260, box[2] - box[0] + 120), box[3] - box[1] + 110
    im = Image.new("RGBA", (w + 20, h + 90), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((6, 6, w + 6, h + 6), fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=8)
    d.polygon([(w * 0.25, h - 10), (w * 0.12, h + 80), (w * 0.42, h - 4)], fill=(255, 255, 255, 255),
              outline=(0, 0, 0, 255))
    d.line([(w * 0.25, h - 4), (w * 0.12, h + 80), (w * 0.42, h)], fill=(0, 0, 0, 255), width=8)
    d.text(((w - (box[2] - box[0])) / 2 + 6 - box[0], (h - (box[3] - box[1])) / 2 + 6 - box[1]), text,
           font=f, fill=(0, 0, 0))
    im.save(out)


def burst(text: str, fill, out: str):
    size, n = 420, 14
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pts = []
    for k in range(2 * n):
        r = size / 2 - 6 if k % 2 == 0 else size / 2 * 0.72
        a = math.pi * k / n
        pts.append((size / 2 + r * math.cos(a), size / 2 + r * math.sin(a)))
    d.polygon(pts, fill=fill, outline=(255, 255, 255, 255))
    d.line(pts + [pts[0]], fill=(255, 255, 255, 255), width=8)
    f = font(110 if len(text) <= 4 else 80)
    box = d.textbbox((0, 0), text, font=f)
    d.text(((size - (box[2] - box[0])) / 2 - box[0], (size - (box[3] - box[1])) / 2 - box[1]), text,
           font=f, fill=(255, 255, 255), stroke_width=5, stroke_fill=(0, 0, 0))
    im.save(out)


def main() -> int:
    for group in ("labels", "bubbles", "badges"):
        os.makedirs(os.path.join(OUT, group), exist_ok=True)
    red, blue, yellow, green, purple = (230, 30, 40, 255), (30, 110, 230, 255), (255, 200, 0, 255), \
        (40, 170, 80, 255), (130, 60, 220, 255)
    for text, fill, fg in (("SUBSCRIBE", red, (255, 255, 255)), ("LIKE", blue, (255, 255, 255)),
                           ("LOL", yellow, (0, 0, 0)), ("WOW", purple, (255, 255, 255)),
                           ("OMG", red, (255, 255, 255)), ("NEW", green, (255, 255, 255)),
                           ("WAIT FOR IT", (20, 20, 20, 255), (255, 220, 0)), ("PART 2", blue, (255, 255, 255))):
        label(text, fill, os.path.join(OUT, "labels", text.lower().replace(" ", "-") + ".png"), fg)
    for text, name in (("WHAT?!", "what"), ("NO WAY", "no-way"), ("HAHA", "haha"), ("BRO...", "bro"),
                       ("?!", "question")):
        bubble(text, os.path.join(OUT, "bubbles", name + ".png"))
    for text, fill in (("WIN", green), ("FAIL", red), ("100", yellow), ("HOT", (255, 90, 0, 255)),
                       ("EPIC", purple)):
        burst(text, fill, os.path.join(OUT, "badges", text.lower() + ".png"))
    print(f"Stickers are in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
