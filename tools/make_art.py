"""Draw every FinFlow sprite and pack the texture. Run: python tools/make_art.py

All shapes are drawn here in code, so the artwork has no outside source or licence.
Needs Pillow. Sprite positions come from web/harbor.json.
"""
import json
import math
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw

WEB = Path(__file__).parent.parent / "web"
WIDTH = 1024  # web/app.js scales its icons from this width.
INK = "#2b2438"
CLEAR = (0, 0, 0, 0)


def shade(color, factor):
    """Darken below 1, lighten above 1."""
    rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    if factor <= 1:
        rgb = [round(v * factor) for v in rgb]
    else:
        rgb = [round(v + (255 - v) * (factor - 1)) for v in rgb]
    return "#" + "".join(f"{v:02x}" for v in rgb)


class Sprite:
    def __init__(self, width, height):
        self.image = Image.new("RGBA", (width, height), CLEAR)
        self.draw = ImageDraw.Draw(self.image)

    def box(self, x, y, w, h, color):
        if w > 0 and h > 0:
            self.draw.rectangle((x, y, x + w - 1, y + h - 1), fill=color)

    def poly(self, points, color):
        self.draw.polygon(points, fill=color)

    def oval(self, x, y, w, h, color):
        self.draw.ellipse((x, y, x + w - 1, y + h - 1), fill=color)

    def outline(self, color=INK):
        """Surround the opaque pixels with a one-pixel dark edge."""
        solid = self.image.getchannel("A").load()
        w, h = self.image.size
        edge = [(x, y) for y in range(h) for x in range(w) if not solid[x, y] and any(
            0 <= x + a < w and 0 <= y + b < h and solid[x + a, y + b]
            for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
        for spot in edge:
            self.draw.point(spot, fill=color)
        return self.image


# Buildings

def window(s, x, y, w=7, h=8, lit="#9fdcec"):
    s.box(x - 1, y - 1, w + 2, h + 2, "#5b3a35")
    s.box(x, y, w, h, lit)
    s.box(x, y, w, 2, shade(lit, 1.5))
    s.box(x + w // 2, y, 1, h, "#5b3a35")
    s.box(x - 2, y + h + 1, w + 4, 1, "#e9c58d")


def door(s, x, y, w=10, h=16):
    s.box(x - 1, y - 1, w + 2, h + 1, "#4b2d2c")
    s.box(x, y, w, h, "#9a5a34")
    for i in range(2, w, 3):
        s.box(x + i, y, 1, h, "#7c4429")
    s.box(x + w - 3, y + h // 2, 2, 2, "#f2c14e")


def roof(s, x, y, w, h, slope, color):
    """A shingled roof seen from the front, narrower at the ridge."""
    for row in range(h):
        inset = round(slope * (1 - row / (h - 1)))
        band = row % 5
        tone = shade(color, 1.22 if band == 0 else 0.76 if band == 4 else 1)
        s.box(x + inset, y + row, w - 2 * inset, 1, tone)
        if band not in (0, 4):
            for i in range(x + inset + (row // 5 % 2) * 4 + 3, x + w - inset - 1, 8):
                s.box(i, y + row, 1, 1, shade(color, 0.8))
    s.box(x + slope, y, w - 2 * slope, 2, shade(color, 1.4))


def wall(s, x, y, w, h, base=7):
    s.box(x, y, w, h, "#f4deb0")
    s.box(x, y, w, 3, "#cfae80")
    rng = Random(w * h)
    for _ in range(w * h // 40):
        s.box(x + rng.randrange(w - 2), y + 4 + rng.randrange(max(1, h - base - 5)), 2, 1, "#e6cb98")
    for i in range(0, w, 8):
        s.box(x + i, y + h - base, min(8, w - i), base, "#8d8c99")
        s.box(x + i, y + h - base, min(7, w - i), base - 4, "#b3b2ba")
        s.box(x + i + 3, y + h - 3, min(4, w - i - 3), 2, "#a4a3ae")
    for beam in (x, x + w - 3):
        s.box(beam, y, 3, h - base, "#8a5236")


def house(w, h, color):
    s = Sprite(w, h)
    top = 7
    roof_height = h // 2 - 2
    s.box(w - 19, 2, 8, 16, "#8f8a96")
    s.box(w - 20, 1, 10, 3, "#b9b4bd")
    wall(s, 6, top + roof_height - 2, w - 12, h - top - roof_height)
    s.box(6, top + roof_height - 2, w - 12, 3, "#7f5a47")
    roof(s, 1, top, w - 2, roof_height, 9, color)
    door(s, w // 2 - 5, h - 18)
    for x in ((12, w - 19) if w < 60 else (11, w - 18)):
        window(s, x, h - 21)
    if w >= 60:
        s.box(w // 2 - 8, h - 21, 16, 3, shade(color, 0.85))
    return s.outline()


def inn(w, h):
    s = Sprite(w, h)
    s.box(12, 2, 9, 20, "#8f8a96")
    s.box(11, 1, 11, 3, "#b9b4bd")
    wall(s, 6, 36, w - 12, 34, 0)
    wall(s, 4, 68, w - 8, h - 70, 9)
    s.box(3, 67, w - 6, 4, "#8a5236")
    s.box(3, 67, w - 6, 1, "#b9774a")
    roof(s, 1, 8, w - 2, 30, 13, "#35748d")
    # Two dormers and a hanging fish sign give the inn its own outline.
    for x in (25, w - 39):
        s.poly([(x - 2, 28), (x + 7, 16), (x + 16, 28)], "#28596f")
        s.box(x + 1, 25, 12, 10, "#f4deb0")
        window(s, x + 4, 27, 6, 6, "#ffe08a")
    for x in (13, 31, 56, w - 20):
        window(s, x, 47, 7, 11, "#ffe08a")
    for x in (12, 26, w - 33, w - 19):
        window(s, x, 77)
    door(s, w // 2 - 6, h - 21, 12, 19)
    s.box(w // 2 - 11, 62, 22, 11, "#5b3a35")
    s.box(w // 2 - 10, 63, 20, 9, "#d99a4e")
    s.oval(w // 2 - 6, 65, 9, 5, "#2f7fa3")
    s.poly([(w // 2 + 2, 67), (w // 2 + 6, 64), (w // 2 + 6, 70)], "#2f7fa3")
    return s.outline()


def windmill(w, h, turn):
    s = Sprite(w, h)
    cx, hub = w // 2, 38
    for y in range(34, h - 2):
        half = round(12 + 11 * (y - 34) / (h - 36))
        s.box(cx - half, y, 2 * half, 1, "#e8d2a6" if (y // 6) % 2 else "#e0c794")
        s.box(cx + half - 5, y, 5, 1, "#c4a677")
        if y % 6 == 0:
            for x in range(cx - half + (y // 6 % 2) * 4, cx + half - 3, 9):
                s.box(x, y, 5, 1, "#cdb084")
    s.box(cx - 23, h - 9, 46, 7, "#9a98a4")
    s.box(cx - 23, h - 9, 46, 2, "#bdbbc4")
    s.poly([(cx - 15, 36), (cx, 14), (cx + 14, 36)], "#a8483c")
    s.poly([(cx - 15, 36), (cx, 14), (cx - 5, 36)], "#cc6249")
    window(s, cx - 3, 60)
    door(s, cx - 6, h - 22, 12, 19)
    body = s.outline()
    blades = Sprite(w, h)
    for arm in range(4):
        angle = math.radians(turn + 90 * arm)
        ux, uy = math.cos(angle), math.sin(angle)

        def spot(along, across, ux=ux, uy=uy):
            return cx + ux * along - uy * across, hub + uy * along + ux * across

        blades.poly([spot(9, 0), spot(36, 0), spot(36, 9), spot(9, 9)], "#fff3d2")
        for along in (15, 22, 29):
            blades.draw.line((spot(along, 0), spot(along, 9)), fill="#d5b98a")
        blades.draw.line((spot(0, 0), spot(37, 0)), fill="#7c4a33", width=2)
    blades.oval(cx - 4, hub - 4, 8, 8, "#7c4a33")
    blades.oval(cx - 2, hub - 2, 4, 4, "#e2a65d")
    body.alpha_composite(blades.outline())
    return body


# Plants and village props

def crown(s, blobs, color, seed):
    """Overlapping leaf clusters lit from the upper left."""
    for x, y, r in blobs:
        s.oval(x - r, y - r, 2 * r, 2 * r, shade(color, 0.72))
    for x, y, r in blobs:
        s.oval(x - r, y - r, 2 * r - 2, 2 * r - 3, color)
    for x, y, r in blobs:
        s.oval(x - r + 2, y - r + 1, r, r - 1, shade(color, 1.25))
    rng = Random(seed)
    for x, y, r in blobs:
        for _ in range(r):
            a, d = rng.random() * 6.28, rng.random() * r * 0.8
            s.box(round(x + d * math.cos(a)), round(y + d * math.sin(a)), 2, 1,
                  shade(color, rng.choice((0.82, 1.35))))


def tree(w, h, color, fruit=None):
    s = Sprite(w, h)
    cx = w // 2
    s.box(cx - 3, h - 22, 7, 20, "#8b5637")
    s.box(cx + 1, h - 22, 3, 20, "#6b3f2e")
    s.box(cx - 5, h - 4, 11, 2, "#6b3f2e")
    r = w // 4
    top = h - 20
    blobs = [(r + 2, top - r, r), (w - r - 2, top - r, r), (cx, top - r + 4, r),
             (cx - r // 2, r + 3, r), (cx + r // 2, r + 4, r)]
    crown(s, blobs, color, w)
    if fruit:
        for dx, dy in ((-12, 14), (-4, 24), (6, 12), (11, 24), (-10, 28), (2, 32)):
            s.box(cx + dx, dy, 3, 3, fruit)
            s.box(cx + dx, dy, 1, 1, shade(fruit, 1.6))
    return s.outline()


def pine(w, h):
    s = Sprite(w, h)
    cx = w // 2
    s.box(cx - 2, h - 9, 5, 7, "#7a4a33")
    for i, (y, half) in enumerate(((34, 13), (23, 11), (12, 9), (2, 6))):
        tall = 13 if i else 12
        s.poly([(cx, y - 2), (cx - half, y + tall), (cx + half, y + tall)], "#2c7a55")
        s.poly([(cx, y - 1), (cx - half + 1, y + tall - 1), (cx - 1, y + tall - 3)], "#4aa468")
        s.box(cx - half + 1, y + tall, 2 * half - 1, 1, "#1f5a47")
    return s.outline()


def bush(w, h, dots):
    s = Sprite(w, h)
    crown(s, [(6, h - 7, 5), (w - 7, h - 7, 5), (w // 2, h - 9, 6)], "#4fa352", w)
    s.box(3, h - 4, w - 6, 2, "#34794a")
    for i, (x, y) in enumerate(((4, 8), (9, 5), (14, 7), (8, 10), (w - 5, 10))):
        s.box(x, y, 2, 2, dots[i % len(dots)])
    return s.outline()


def flowers(w, h):
    s = Sprite(w, h)
    for x, y, color in ((2, 5, "#ff7f8d"), (7, 2, "#ffd65c"), (11, 6, "#c98cf0"), (5, 9, "#fff4dc")):
        s.box(x + 1, y + 2, 1, h - y - 3, "#3d8a4b")
        s.box(x, y, 3, 3, color)
        s.box(x + 1, y + 1, 1, 1, "#a55a2c")
    return s.image


def rock(w, h):
    s = Sprite(w, h)
    s.poly([(2, h - 3), (4, 6), (10, 2), (16, 3), (w - 3, 9), (w - 3, h - 3)], "#8b91a3")
    s.poly([(4, 8), (10, 3), (15, 4), (11, 8), (5, 10)], "#b7bdc9")
    s.box(3, h - 4, w - 6, 2, "#676d83")
    return s.outline()


def fence(w, h):
    s = Sprite(w, h)
    for y in (6, 11):
        s.box(0, y, w, 2, "#c58650")
        s.box(0, y + 2, w, 1, "#6d4230")
    for x in (2, 10):
        s.box(x, 3, 4, 12, "#a96a40")
        s.box(x, 3, 2, 12, "#d59a60")
    return s.image


def pot(w, h):
    s = Sprite(w, h)
    s.poly([(2, 7), (7, 7), (6, 12), (3, 12)], "#c65f3f")
    s.box(1, 6, 8, 2, "#e58458")
    s.box(4, 3, 2, 3, "#3d8a4b")
    for x, y in ((2, 2), (6, 2), (4, 1)):
        s.box(x, y, 2, 2, "#ff7f8d")
    return s.outline()


def bench(w, h):
    s = Sprite(w, h)
    for x in (4, w - 7):
        s.box(x, 3, 3, 12, "#6d4230")
    for y, tone in ((3, "#d59a60"), (6, "#c58650"), (10, "#dca56b")):
        s.box(1, y, w - 2, 2, tone)
    s.box(1, 12, w - 2, 1, "#8a5236")
    return s.outline()


def crate(w, h):
    s = Sprite(w, h)
    s.box(1, 2, w - 2, h - 3, "#c58650")
    s.box(1, 2, w - 2, 3, "#e4b27a")
    s.draw.line((3, h - 4, w - 4, 6), fill="#8a5236", width=2)
    s.draw.rectangle((1, 5, w - 2, h - 2), outline="#8a5236")
    return s.outline()


def barrel(w, h):
    s = Sprite(w, h)
    s.box(2, 2, w - 4, h - 3, "#a9683d")
    s.box(1, 5, w - 2, h - 9, "#b87545")
    s.box(3, 3, 2, h - 5, "#d59a60")
    s.box(w - 5, 3, 2, h - 5, "#85492f")
    for y in (5, h - 6):
        s.box(1, y, w - 2, 2, "#6f7487")
    s.oval(2, 1, w - 4, 4, "#e0a869")
    return s.outline()


# 16-pixel harbor pieces

def small(draw, edge=True):
    s = Sprite(16, 16)
    draw(s)
    return s.outline() if edge else s.image


def boat(s):
    s.oval(3, 1, 10, 14, "#b5643d")
    s.oval(5, 3, 6, 10, "#5f3a31")
    s.box(4, 6, 8, 2, "#e0a869")
    s.box(4, 10, 8, 1, "#e0a869")
    s.box(3, 5, 1, 6, "#e98a58")


def post(s):
    s.box(6, 5, 4, 9, "#8a5236")
    s.box(6, 5, 2, 9, "#b9774a")
    s.box(5, 3, 6, 3, "#e0a869")


def rope(s):
    for x in (2, 11):
        s.box(x, 5, 3, 9, "#a96a40")
    for i in range(6):
        s.box(5 + i, 7 + (2 if 1 < i < 4 else 1 if 0 < i < 5 else 0), 1, 2, "#f0dcae")


def buoy(s):
    s.box(7, 1, 2, 3, "#6f7487")
    s.oval(2, 4, 12, 10, "#e5483f")
    s.box(3, 8, 10, 2, "#fff4dc")
    s.box(5, 5, 3, 2, "#ff9a86")


def gull(s):
    s.oval(5, 7, 7, 4, "#fbfbff")
    s.poly([(8, 8), (2, 3), (5, 9)], "#dfe4f0")
    s.poly([(8, 8), (13, 2), (11, 9)], "#fbfbff")
    s.box(1, 2, 2, 2, "#6f7487")
    s.box(13, 1, 2, 2, "#6f7487")
    s.box(12, 8, 2, 1, "#f5a53c")


def coin(s):
    s.oval(3, 3, 10, 10, "#f2b632")
    s.oval(4, 4, 7, 7, "#ffdc66")
    s.box(7, 5, 2, 6, "#c98320")


def heart(s):
    s.oval(2, 3, 7, 6, "#e8455a")
    s.oval(7, 3, 7, 6, "#e8455a")
    s.poly([(2, 7), (13, 7), (8, 13), (7, 13)], "#e8455a")
    s.box(4, 5, 2, 2, "#ffb3b8")


def fish_shape(s, x, y, color):
    s.oval(x, y, 8, 5, color)
    s.poly([(x + 7, y + 2), (x + 10, y), (x + 10, y + 4)], color)
    s.box(x + 1, y + 3, 5, 1, shade(color, 1.6))
    s.box(x + 1, y + 1, 1, 1, INK)


def goods(s):
    s.box(1, 5, 14, 9, "#b9774a")
    s.box(2, 6, 12, 6, "#dff3f7")
    fish_shape(s, 3, 5, "#5b9fc0")
    fish_shape(s, 3, 9, "#6cc0b5")


def counter(s):
    s.box(0, 3, 16, 5, "#e0a869")
    s.box(0, 3, 16, 1, "#f5cf96")
    s.box(0, 8, 16, 8, "#a96a40")
    for x in (0, 5, 10, 15):
        s.box(x, 8, 1, 8, "#7c4a33")


def canopy(s):
    for i in range(4):
        s.box(4 * i, 0, 4, 13, "#e5483f" if i % 2 == 0 else "#fff4dc")
        s.box(4 * i + 1, 13, 2, 2, "#e5483f" if i % 2 == 0 else "#fff4dc")


def lantern(s):
    s.box(7, 7, 2, 8, "#4c4458")
    s.box(5, 14, 6, 1, "#4c4458")
    s.box(6, 2, 4, 5, "#ffd65c")
    s.box(7, 3, 2, 3, "#fff6c9")
    s.box(5, 1, 6, 1, "#4c4458")


def water(base, light, count):
    def paint(s):
        s.box(0, 0, 16, 16, base)
        rng = Random(count)
        for _ in range(count):
            s.box(rng.randrange(12), rng.randrange(16), 4, 1, light)
    return paint


def planks(end):
    def paint(s):
        for y in range(0, 16, 4):
            s.box(0, y, 16, 4, "#c98d58" if y % 8 else "#d59a60")
            s.box(0, y + 3, 16, 1, "#8a5236")
            s.box((y * 3 + 2) % 13, y + 1, 3, 1, "#b9774a")
        if end:
            s.box(0, 11, 16, 5, "#7c4a33")
            s.box(0, 11, 16, 1, "#5b3a35")
    return paint


def sand(s):
    s.box(0, 0, 16, 16, "#f8ce85")
    for x, y in ((2, 3), (9, 6), (5, 11), (12, 13)):
        s.box(x, y, 2, 1, "#eeb879")


def tuna(s):
    s.oval(0, 4, 13, 9, "#2f6f9f")
    s.oval(1, 7, 11, 5, "#d5ecf3")
    s.box(2, 6, 9, 2, "#4f98c4")
    s.poly([(11, 8), (15, 4), (15, 12)], "#2f6f9f")
    s.poly([(5, 5), (8, 1), (9, 5)], "#24557d")
    s.box(6, 12, 3, 2, "#24557d")
    s.box(2, 7, 1, 1, INK)


def ground(w, h):
    """Village tiles on a 16-pixel grid. The map uses 0 and 1 for grass and 5 for the railing bush."""
    s = Sprite(w, h)
    for n in (0, 1):
        s.box(16 * n, 0, 16, 16, "#8ccc58")
        rng = Random(n)
        for _ in range(7):
            x, y = 16 * n + rng.randrange(14), 1 + rng.randrange(13)
            s.box(x, y, 1, 2, "#70b054")
            s.box(x + 1, y + 1, 1, 1, "#b8e566")
    s.box(21, 5, 2, 2, "#fff4dc")
    s.box(27, 11, 2, 2, "#ffd65c")
    s.image.paste(bush(16, 16, ["#ffb24a", "#ffd65c"]), (80, 0))
    return s.image


# People: one body plan, with clothes, hair and hats chosen per role

PEOPLE = {
    #            skin       hair       top        apron or trim  legs     hat
    "merchant": ("#f1bd8f", "#5b3426", "#2f8f6b", "#f2c14e", "#4c4458", ("brim", "#b2433c")),
    "fisherman": ("#e8ad7c", "#7a4a33", "#3f6fa8", "#f2c14e", "#33415e", ("brim", "#f2c14e")),
    "manager": ("#f1bd8f", "#4b2d2c", "#6b2f5c", "#ffd65c", "#33304a", ("top", "#33304a")),
    "villager": ("#f7cba0", "#c9682f", "#8d5bb0", "#fff4dc", "#8d5bb0", None),
    "farmer": ("#d99a6c", "#4b2d2c", "#6f9a45", "#a96a40", "#5a5f80", ("brim", "#e4c27a")),
    "bard": ("#f1bd8f", "#e0b04c", "#cf4a4a", "#ffd65c", "#3f7f6a", ("cap", "#cf4a4a")),
    "innkeeper": ("#e8ad7c", "#8f3f2a", "#d58a45", "#fff4dc", "#6d4230", ("scarf", "#e5483f")),
    "elder": ("#e8b48c", "#e8e6ee", "#36548f", "#8fb4e0", "#36548f", None),
    "priestess": ("#b9794f", "#2f2532", "#f3f0ea", "#6cc0b5", "#f3f0ea", ("scarf", "#f3f0ea")),
    "hero": ("#f1bd8f", "#7a4a33", "#4f86c6", "#cf4a4a", "#4c4458", None),
    "blacksmith": ("#a8683f", "#2f2532", "#8c5a48", "#4b3a3f", "#4c4458", ("cap", "#5a5f80")),
}


def person(s, role, view, step=0.0, bob=0, left=0):
    """Draw one frame inside a 24 by 32 cell that starts at x = left."""
    skin, hair, top, trim, legs, hat = PEOPLE[role]
    x, y = left + 12, 30
    swing = round(2 * math.sin(step))
    lift = [max(0, round(1.5 * math.sin(step + turn))) for turn in (0, math.pi)]
    robe = legs == top
    side = view == "left"
    # Legs and boots
    for foot, raised in zip((-1, 1), lift, strict=True):
        fx = x + (foot * swing - 2 if side else -4 if foot < 0 else 1)
        s.box(fx, y - 7, 3, 5 - raised, legs)
        s.box(fx - int(side), y - 2 - raised, 3 + int(side), 2, "#5b3a35")
    y -= bob
    # Torso, belt and skirt
    half = 4 if side else 5
    s.box(x - half, y - 14, 2 * half, 9 if robe else 8, top)
    s.box(x + half - 2, y - 14, 2, 9 if robe else 8, shade(top, 0.8))
    if robe:
        s.box(x - half - 1, y - 7, 2 * half + 2, 4, top)
        s.box(x - half - 1, y - 4, 2 * half + 2, 1, trim)
    if view == "down":
        s.box(x - 2, y - 12, 4, 7, trim)
        s.box(x - 2, y - 12, 4, 1, shade(trim, 0.85))
    else:
        s.box(x - half, y - 8, 2 * half, 1, trim)
    # Arms swing against the legs
    if side:
        s.box(x - 1 - swing, y - 13, 3, 6, shade(top, 0.88))
        s.box(x - 1 - swing, y - 7, 3, 2, skin)
    else:
        for arm, shift in ((-1, swing), (1, -swing)):
            ax = x - half - 2 if arm < 0 else x + half
            s.box(ax, y - 13 + max(0, shift) // 2, 2, 5, shade(top, 0.88))
            s.box(ax, y - 8 + max(0, shift) // 2, 2, 2, skin)
    # Head and hair
    s.box(x - 5, y - 23, 10, 9, skin)
    s.box(x - 4, y - 24, 8, 1, hair)
    if view == "up":
        s.box(x - 5, y - 23, 10, 8, hair)
        s.box(x - 4, y - 22, 3, 3, shade(hair, 1.2))
    elif side:
        s.box(x - 5, y - 23, 10, 3, hair)
        s.box(x + 1, y - 21, 4, 6, hair)
        s.box(x - 4, y - 19, 1, 2, INK)
        s.box(x - 6, y - 18, 1, 2, skin)
    else:
        s.box(x - 5, y - 23, 10, 3, hair)
        s.box(x - 5, y - 21, 1, 4, hair)
        s.box(x + 4, y - 21, 1, 4, hair)
        for eye in (-3, 2):
            s.box(x + eye, y - 19, 1, 2, INK)
        s.box(x - 1, y - 16, 2, 1, shade(skin, 0.72))
        if role == "elder":
            s.box(x - 3, y - 16, 6, 4, hair)
    if role in ("villager", "priestess") and view != "down":
        s.box(x - 1 if side else x - 4, y - 16, 5 if side else 8, 5, hair)
    if hat:
        kind, color = hat
        if kind == "brim":
            s.box(x - 7, y - 22, 14, 2, shade(color, 0.85))
            s.box(x - 4, y - 26, 8, 4, color)
            s.box(x - 4, y - 23, 8, 1, shade(color, 0.6))
        elif kind == "top":
            s.box(x - 7, y - 22, 14, 1, shade(color, 0.8))
            s.box(x - 4, y - 28, 8, 6, color)
            s.box(x - 4, y - 24, 8, 1, "#ffd65c")
        elif kind == "cap":
            s.box(x - 5, y - 25, 10, 4, color)
            s.box(x - 7 if side else x - 5, y - 22, 10 if side else 10, 1, shade(color, 0.7))
        else:
            s.box(x - 5, y - 25, 10, 4, color)
            s.box(x - 5, y - 21, 1, 4, color)
            s.box(x + 4, y - 21, 1, 4, color)


def strip(key, w, h):
    role, action, view = key.split("_")
    frames = {"walk": 6, "idle": 4, "fish": 8}[action]
    cell = w // frames
    sheet = Image.new("RGBA", (w, h), CLEAR)
    for i in range(frames):
        s = Sprite(cell, h)
        if action == "walk":
            person(s, role, view, step=math.tau * i / frames, bob=i % 3 == 1)
        elif action == "idle":
            person(s, role, view, bob=i in (1, 2))
        else:
            person(s, role, view, left=cell - 24, bob=i in (2, 3))
        frame = s.outline()
        if action == "fish":
            # The rod dips once per cycle. The line is drawn last so that it stays thin.
            tip = 5 + (0, 0, 1, 2, 2, 1, 0, 0)[i]
            s.draw.line((cell - 13, 21, 4, tip), fill="#8a5236")
            s.draw.line((3, tip, 3, 25), fill="#e8f7ff")
            s.box(2, 25, 3, 2, "#e5483f")
        sheet.paste(frame, (i * cell, 0))
    return sheet


SMALL = {
    "fishing_boat": (boat, True), "pier_post": (post, True), "rope_fence": (rope, True),
    "buoy_red": (buoy, True), "seagull": (gull, True), "coin_gold": (coin, True),
    "heart": (heart, True), "goods_fish": (goods, True), "stall_counter": (counter, False),
    "canopy_stripe": (canopy, False), "lantern_post": (lantern, True), "tuna": (tuna, True),
    "water_deep": (water("#128abb", "#209ccb", 5), False),
    "water_shallow": (water("#27c7c1", "#5ae3ce", 5), False),
    "water_wave": (water("#19aeb7", "#d7ffec", 7), False),
    "planks_center": (planks(False), False), "planks_bottom": (planks(True), False),
    "sand_center": (sand, False),
}
ROOFS = {"red": "#cf5140", "blue": "#3f78b5", "green": "#4a9a5c"}


def paint(key, w, h):
    if key in SMALL:
        return small(*SMALL[key])
    if key.startswith("house_"):
        return house(w, h, ROOFS[key.rsplit("_", 1)[1]])
    if key == "windmill_anim":
        sheet = Image.new("RGBA", (w, h), CLEAR)
        for i in range(8):
            sheet.paste(windmill(w // 8, h, 90 * i / 8), (i * (w // 8), 0))
        return sheet
    if key.split("_")[0] in PEOPLE:
        return strip(key, w, h)
    return {
        "town": lambda: ground(w, h),
        "inn": lambda: inn(w, h),
        "tree_apple": lambda: tree(w, h, "#55a84a", "#e5483f"),
        "tree_oak_large": lambda: tree(w, h, "#3f9150"),
        "tree_round_blossom": lambda: tree(w, h, "#ee8fb0"),
        "tree_pine": lambda: pine(w, h),
        "bush_flowers_pink": lambda: bush(w, h, ["#ff9fb8", "#fff4dc"]),
        "bush_berries": lambda: bush(w, h, ["#e5483f"]),
        "flowers_mixed": lambda: flowers(w, h),
        "rock_large": lambda: rock(w, h),
        "fence_h": lambda: fence(w, h),
        "flower_pot_red": lambda: pot(w, h),
        "bench": lambda: bench(w, h),
        "crate": lambda: crate(w, h),
        "barrel": lambda: barrel(w, h),
    }[key]()


def main():
    places = json.loads((WEB / "harbor.json").read_text())
    texture = Image.new("RGBA", (WIDTH, max(y + h for _, y, _, h in places.values())), CLEAR)
    for key, (x, y, w, h) in places.items():
        art = paint(key, w, h)
        if art.size != (w, h):
            raise ValueError(f"{key} is {art.size}, expected {(w, h)}")
        texture.paste(art, (x, y))
    texture.save(WEB / "harbor.png", optimize=True)


if __name__ == "__main__":
    main()
