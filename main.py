#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

A deterministic, original procedural illustration drawn with nothing but the
Python standard library.  It renders at 2x and box-downsamples to a clean
1024x1024 PNG named entry.png inside MAKEFUN_OUTPUT_DIR (default /output,
falling back to the current directory when that is not writable).

The joke is told without a single letter: a wide-eyed cat holds both front
paws up in surrender under a slightly crooked halo, while a tipped mug, a
coffee puddle and a trail of coffee paw prints lead straight to it.
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2  # supersampling factor for anti-aliased edges


# --------------------------------------------------------------------------
# Tiny raster canvas (RGB bytearray) with span-based shape fills
# --------------------------------------------------------------------------
class Canvas:
    def __init__(self, size):
        self.w = size * SS
        self.h = size * SS
        self.data = bytearray(self.w * self.h * 3)

    def _span(self, y, x0, x1, color, alpha):
        """Fill one horizontal span on supersampled row y."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        start = (y * self.w + x0) * 3
        end = (y * self.w + x1 + 1) * 3
        if alpha >= 0.999:
            self.data[start:end] = bytes(color) * (x1 - x0 + 1)
        else:
            keep = 1.0 - alpha
            r, g, b = color
            d = self.data
            for i in range(start, end, 3):
                d[i] = int(r * alpha + d[i] * keep)
                d[i + 1] = int(g * alpha + d[i + 1] * keep)
                d[i + 2] = int(b * alpha + d[i + 2] * keep)

    def rect(self, x, y, w, h, color, alpha=1.0):
        x0, x1 = round(x * SS), round((x + w) * SS) - 1
        for yy in range(round(y * SS), round((y + h) * SS)):
            self._span(yy, x0, x1, color, alpha)

    def vgradient(self, x, y, w, h, top, bottom):
        steps = max(1, int(h))
        for i in range(steps):
            t = i / max(1, steps - 1)
            color = tuple(round(top[c] + (bottom[c] - top[c]) * t)
                          for c in range(3))
            self.rect(x, y + i * h / steps, w, h / steps + 1, color)

    def polygon(self, points, color, alpha=1.0):
        """Scanline polygon fill. Points are in final-image coordinates."""
        pts = [(px * SS, py * SS) for px, py in points]
        ys = [p[1] for p in pts]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(self.h - 1, int(math.ceil(max(ys))))
        n = len(pts)
        for y in range(y_lo, y_hi + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    nodes.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, round(nodes[i]), round(nodes[i + 1]),
                           color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
        self.polygon(ellipse_points(cx, cy, rx, ry, rot), color, alpha)

    def stroke(self, points, width, color, alpha=1.0):
        """Thick polyline made of densely stamped discs."""
        r = width / 2.0
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(dist / max(1.0, r * 0.45)))
            for i in range(steps + 1):
                t = i / steps
                self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                             r, r, color, alpha)

    def bezier(self, p0, p1, p2, p3, width, color, alpha=1.0):
        pts = []
        for i in range(41):
            t = i / 40.0
            u = 1.0 - t
            pts.append((
                u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                + 3 * u * t * t * p2[1] + t ** 3 * p3[1],
            ))
        self.stroke(pts, width, color, alpha)

    def ring(self, cx, cy, rx, ry, width, color, alpha=1.0, rot=0.0,
             start=0.0, end=2 * math.pi):
        pts = ellipse_points(cx, cy, rx, ry, rot, start, end, count=72)
        self.stroke(pts, width, color, alpha)

    def downsample(self):
        """Box-downsample the supersampled buffer to SIZE x SIZE bytes."""
        src, w = self.data, self.w
        out = bytearray(SIZE * SIZE * 3)
        for y in range(SIZE):
            row0 = (2 * y) * w * 3
            row1 = (2 * y + 1) * w * 3
            dst = y * SIZE * 3
            for x in range(SIZE):
                i0 = row0 + x * 6
                i1 = row1 + x * 6
                o = dst + x * 3
                out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
                out[o + 1] = (src[i0 + 1] + src[i0 + 4]
                              + src[i1 + 1] + src[i1 + 4]) >> 2
                out[o + 2] = (src[i0 + 2] + src[i0 + 5]
                              + src[i1 + 2] + src[i1 + 5]) >> 2
        return bytes(out)


def ellipse_points(cx, cy, rx, ry, rot=0.0, start=0.0, end=2 * math.pi,
                   count=72):
    cos_r, sin_r = math.cos(rot), math.sin(rot)
    pts = []
    for i in range(count + 1):
        a = start + (end - start) * i / count
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + ex * cos_r - ey * sin_r,
                    cy + ex * sin_r + ey * cos_r))
    return pts


def blob_points(cx, cy, rx, ry, wobbles):
    """Irregular closed blob (coffee puddle) from per-angle radius factors."""
    pts = []
    n = len(wobbles)
    for i in range(n * 6):
        a = 2 * math.pi * i / (n * 6)
        f0 = wobbles[i // 6 % n]
        f1 = wobbles[(i // 6 + 1) % n]
        t = (i % 6) / 6.0
        f = f0 + (f1 - f0) * t
        pts.append((cx + rx * f * math.cos(a), cy + ry * f * math.sin(a)))
    return pts


def write_png(path, rgb, size):
    raw = bytearray()
    stride = size * 3
    for y in range(size):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, payload):
        return (struct.pack(">I", len(payload)) + tag + payload
                + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# --------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------
WALL_TOP = (250, 231, 199)
WALL_BOT = (240, 205, 164)
FLOOR_TOP = (186, 130, 84)
FLOOR_BOT = (146, 94, 58)
WOOD_LINE = (120, 74, 44)
RUG = (94, 140, 138)
RUG_DARK = (70, 112, 112)
RUG_CREAM = (244, 226, 190)
FUR = (238, 154, 74)        # orange tabby
FUR_DARK = (205, 112, 46)
FUR_DEEP = (172, 86, 34)
CREAM = (255, 243, 222)
PINK = (244, 150, 156)
PINK_DEEP = (226, 106, 120)
INK = (62, 40, 30)
MUG = (38, 128, 134)        # teal, pops against the warm room
MUG_DARK = (26, 96, 104)
MUG_LIGHT = (84, 168, 170)
COFFEE = (74, 42, 24)
COFFEE_LIGHT = (122, 76, 42)
GOLD = (246, 196, 74)
GOLD_DEEP = (222, 158, 40)
RED = (205, 72, 66)
LEAF = (86, 148, 92)
LEAF_DARK = (60, 116, 70)


def paw_print(cv, cx, cy, size, angle, alpha=0.88):
    """One coffee paw print: main pad plus four toe beans, rotated."""
    cos_a, sin_a = math.cos(angle), math.sin(angle)

    def place(dx, dy):
        return (cx + dx * cos_a - dy * sin_a, cy + dx * sin_a + dy * cos_a)

    x, y = place(0, size * 0.26)
    cv.ellipse(x, y, size * 0.56, size * 0.46, COFFEE, alpha, rot=angle)
    for dx, dy, s in ((-0.62, -0.34, 0.27), (-0.22, -0.55, 0.30),
                      (0.22, -0.55, 0.30), (0.62, -0.34, 0.27)):
        x, y = place(dx * size, dy * size)
        cv.ellipse(x, y, size * s, size * s * 1.25, COFFEE, alpha, rot=angle)


def sparkle(cv, cx, cy, r, color=GOLD):
    cv.polygon([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22),
                (cx + r, cy), (cx + r * 0.22, cy + r * 0.22),
                (cx, cy + r), (cx - r * 0.22, cy + r * 0.22),
                (cx - r, cy), (cx - r * 0.22, cy - r * 0.22)], color)


def draw_room(cv):
    # Warm wall and wooden floor.
    cv.vgradient(0, 0, SIZE, 668, WALL_TOP, WALL_BOT)
    cv.vgradient(0, 668, SIZE, SIZE - 668, FLOOR_TOP, FLOOR_BOT)
    # Faint wall panels.
    for x in (28, 372, 716):
        cv.stroke([(x, 470), (x + 300, 470), (x + 300, 640), (x, 640),
                   (x, 470)], 5, (222, 182, 138), 0.55)
    # Baseboard.
    cv.rect(0, 640, SIZE, 28, (252, 240, 218))
    cv.rect(0, 640, SIZE, 6, (214, 180, 140))
    # Floor planks converging slightly, plus a few knots.
    for i, x in enumerate(range(-160, 1200, 170)):
        cv.stroke([(x + 60, 668), (x, SIZE)], 5, WOOD_LINE, 0.5)
    for y in (742, 838, 946):
        cv.stroke([(0, y), (SIZE, y)], 4, WOOD_LINE, 0.35)
    for x, y in ((120, 790), (905, 880), (60, 955)):
        cv.ellipse(x, y, 16, 7, WOOD_LINE, 0.35)
        cv.ellipse(x, y, 8, 4, WOOD_LINE, 0.35)

    # Arched morning window, upper left.
    cv.polygon([(96, 438), (96, 210), (118, 128), (176, 84), (252, 84),
                (310, 128), (332, 210), (332, 438)], (255, 250, 238))
    cv.polygon([(116, 424), (116, 214), (134, 144), (184, 104), (244, 104),
                (294, 144), (312, 214), (312, 424)], (168, 214, 232))
    cv.ellipse(258, 172, 34, 34, (255, 214, 110))          # sun
    cv.ellipse(258, 172, 48, 48, (255, 226, 150), 0.35)    # sun glow
    cv.polygon([(116, 424), (116, 360), (190, 316), (262, 356),
                (312, 330), (312, 424)], (150, 196, 140))  # hills
    cv.polygon([(116, 424), (116, 392), (210, 362), (312, 396),
                (312, 424)], (116, 172, 116))
    cv.stroke([(214, 104), (214, 424)], 10, (255, 250, 238))
    cv.stroke([(116, 272), (312, 272)], 10, (255, 250, 238))
    # Curtains.
    for flip in (0, 1):
        bx = 332 if flip else 96
        s = -1 if flip else 1
        cv.polygon([(bx, 84), (bx + s * 58, 104), (bx + s * 40, 300),
                    (bx + s * 54, 448), (bx, 448)], (214, 110, 96))
        cv.stroke([(bx + s * 22, 110), (bx + s * 18, 430)], 7,
                  (188, 88, 78), 0.8)
    cv.rect(78, 438, 272, 16, (255, 250, 238))

    # Hanging plant, upper right.
    cv.stroke([(928, 0), (928, 92)], 5, (120, 96, 70))
    for dx, dy, rot, col in ((-52, 96, -0.7, LEAF_DARK), (52, 96, 0.7, LEAF),
                             (-30, 70, -0.35, LEAF), (30, 70, 0.35, LEAF_DARK),
                             (0, 58, 0.0, LEAF), (-66, 140, -1.0, LEAF),
                             (66, 140, 1.0, LEAF_DARK)):
        cv.ellipse(928 + dx, 92 + dy, 20, 44, col, rot=rot)
    cv.polygon([(884, 150), (972, 150), (958, 214), (898, 214)],
               (196, 104, 72))
    cv.rect(878, 138, 100, 20, (172, 86, 58))

    # Rug the crime scene sits on.
    cv.ellipse(520, 856, 478, 138, RUG_DARK)
    cv.ellipse(520, 850, 462, 130, RUG)
    cv.ring(520, 850, 414, 108, 7, RUG_CREAM, 0.75)
    cv.ring(520, 850, 340, 84, 5, RUG_CREAM, 0.45)
    for i in range(26):  # fringe ticks around the front edge
        a = math.radians(18 + i * 5.6)
        x = 520 + 478 * math.cos(a)
        y = 856 + 138 * math.sin(a)
        cv.stroke([(x, y), (x + 12 * math.cos(a), y + 12 * math.sin(a))],
                   5, RUG_CREAM, 0.8)


def draw_spill_and_mug(cv):
    # Soft shadows.
    cv.ellipse(300, 852, 190, 34, (90, 52, 30), 0.30)
    cv.ellipse(692, 906, 250, 40, (90, 52, 30), 0.30)

    # Coffee puddle spreading from the mug toward the cat.
    wob = [1.0, 0.82, 1.08, 0.9, 1.12, 0.86, 1.0, 0.94, 1.1, 0.88, 1.04, 0.92]
    cv.polygon(blob_points(408, 838, 196, 52, wob), COFFEE)
    cv.polygon(blob_points(392, 832, 150, 36, wob), COFFEE_LIGHT, 0.55)
    cv.ellipse(330, 824, 58, 12, (168, 112, 66), 0.65)   # glossy highlight
    cv.ellipse(500, 852, 34, 8, (168, 112, 66), 0.5)
    for x, y, r in ((214, 884, 10), (596, 812, 8), (636, 872, 7),
                    (168, 812, 7), (552, 896, 6)):        # splash droplets
        cv.ellipse(x, y, r, r * 0.7, COFFEE, 0.9)

    # Mug handle, sticking up behind the fallen body.
    cv.bezier((252, 690), (238, 592), (352, 574), (356, 676),
              34, MUG_DARK)
    cv.bezier((252, 690), (238, 592), (352, 574), (356, 676),
              20, MUG)

    # Tipped mug body: opening faces right, toward the cat.
    cv.polygon([(214, 664), (398, 686), (398, 852), (214, 874)],
               MUG)
    cv.ellipse(214, 769, 34, 105, MUG_DARK)               # base end
    cv.ellipse(214, 769, 20, 86, MUG)
    cv.polygon([(214, 664), (398, 686), (398, 726), (214, 706)],
               MUG_LIGHT, 0.85)                           # top sheen band
    cv.polygon([(214, 820), (398, 800), (398, 852), (214, 874)],
               MUG_DARK, 0.8)                             # shaded underside
    # Cream dots and a little fish on the mug (no letters, ever).
    for x, y in ((258, 742), (306, 728), (352, 748), (282, 800),
                 (338, 806)):
        cv.ellipse(x, y, 11, 11, CREAM, 0.9)
    cv.polygon([(292, 768), (330, 748), (330, 788)], CREAM, 0.95)
    cv.ellipse(272, 768, 24, 17, CREAM, 0.95)
    cv.ellipse(262, 764, 4, 4, MUG_DARK)
    # Rim and the coffee still inside the opening.
    cv.ellipse(398, 769, 46, 86, CREAM)
    cv.ellipse(398, 769, 36, 74, MUG_DARK)
    cv.ellipse(404, 782, 27, 58, COFFEE)
    cv.ellipse(412, 742, 12, 26, COFFEE_LIGHT, 0.8)
    # Last dribble running from the lip into the puddle.
    cv.polygon([(416, 820), (440, 828), (452, 856), (420, 858)], COFFEE)
    cv.ellipse(436, 856, 26, 9, COFFEE)

    # Foreground lobe of the puddle, spreading toward the viewer.
    cv.polygon(blob_points(352, 900, 188, 36, wob), COFFEE)
    cv.ellipse(300, 892, 66, 10, (168, 112, 66), 0.55)
    cv.ellipse(452, 912, 40, 8, (168, 112, 66), 0.45)

    # Gentle steam curls: it has only just happened.
    for x, y, s in ((438, 712, 0.9), (380, 656, 0.65)):
        cv.bezier((x, y), (x - 26 * s, y - 44 * s), (x + 26 * s, y - 78 * s),
                  (x - 6 * s, y - 118 * s), 10 * s, (255, 252, 244), 0.45)


def draw_cat(cv):
    cx = 706  # cat centre line

    # Sitting body: haunches, pear-shaped torso, cream chest.
    cv.ellipse(cx - 168, 806, 104, 118, FUR, rot=0.35)
    cv.ellipse(cx + 168, 806, 104, 118, FUR, rot=-0.35)
    cv.ellipse(cx, 668, 198, 238, FUR)
    cv.ellipse(cx, 700, 128, 178, CREAM)
    cv.ellipse(cx, 736, 96, 138, (255, 248, 234))
    # Tabby stripes on the flanks.
    for side in (-1, 1):
        for i, y in enumerate((612, 682, 752)):
            x = cx + side * (182 - i * 10)
            cv.stroke([(x, y), (x - side * 40, y + 26)],
                      13, FUR_DEEP, 0.5)

    # Raised front legs: the universal "wasn't me" pose.
    for side in (-1, 1):
        shoulder = (cx + side * 132, 588)
        wrist = (cx + side * 208, 452)
        cv.stroke([shoulder, (cx + side * 196, 520), wrist], 76, FUR)
        cv.stroke([(cx + side * 176, 540), (cx + side * 200, 492)],
                  14, FUR_DEEP, 0.6)

    # Tail curling around the front, tip pointing at the paw prints.
    cv.bezier((cx + 172, 812), (cx + 234, 918), (cx + 112, 962),
              (cx - 6, 940), 58, FUR_DARK, 0.55)
    cv.bezier((cx + 172, 812), (cx + 234, 918), (cx + 112, 962),
              (cx - 6, 940), 48, FUR)
    for x, y, a in ((cx + 196, 892, 0.9), (cx + 138, 938, 1.35),
                    (cx + 66, 952, 1.55)):
        cv.stroke([(x - 22 * math.cos(a), y - 22 * math.sin(a)),
                   (x + 22 * math.cos(a), y + 22 * math.sin(a))],
                  14, FUR_DEEP, 0.7)
    cv.ellipse(cx - 12, 938, 28, 21, CREAM)                # pale tail tip

    # Hind paws planted neatly at the base, toe beans showing.
    for side in (-1, 1):
        px = cx + side * 128
        cv.ellipse(px, 896, 76, 40, FUR)
        cv.ellipse(px, 902, 58, 30, CREAM)
        for dx in (-30, 0, 30):
            cv.stroke([(px + dx, 890), (px + dx, 902)], 6, FUR_DEEP, 0.55)
    # A coffee smudge on the left hind paw. Coincidence, surely.
    cv.ellipse(cx - 152, 910, 17, 10, COFFEE, 0.75, rot=0.4)

    # Ears.
    for side in (-1, 1):
        tip = (cx + side * 148, 108)
        outer = (cx + side * 196, 300)
        inner = (cx + side * 52, 212)
        cv.polygon([tip, outer, inner], FUR)
        cv.polygon([(cx + side * 140, 152), (cx + side * 172, 276),
                    (cx + side * 84, 224)], PINK)

    # Head.
    cv.ellipse(cx, 372, 192, 178, FUR)
    cv.ellipse(cx - 150, 448, 62, 54, FUR)                # cheek fluff
    cv.ellipse(cx + 150, 448, 62, 54, FUR)
    # Forehead tabby stripes.
    for dx, lean in ((-58, -14), (0, 0), (58, 14)):
        cv.bezier((cx + dx, 208), (cx + dx + lean, 238),
                  (cx + dx + lean, 258), (cx + dx + lean // 2, 282),
                  15, FUR_DEEP, 0.7)
    for side in (-1, 1):                                  # cheek stripes
        for y in (420, 462):
            cv.stroke([(cx + side * 186, y), (cx + side * 152, y + 8)],
                      11, FUR_DEEP, 0.45)

    # Muzzle, nose and the smallest possible mouth.
    cv.ellipse(cx, 470, 112, 74, CREAM)
    cv.ellipse(cx - 52, 458, 56, 44, (255, 248, 234))
    cv.ellipse(cx + 52, 458, 56, 44, (255, 248, 234))
    cv.polygon([(cx - 20, 440), (cx + 20, 440), (cx, 464)], PINK_DEEP)
    cv.stroke([(cx, 464), (cx, 478)], 6, INK, 0.75)
    cv.bezier((cx, 478), (cx - 16, 494), (cx - 34, 494), (cx - 44, 482),
              6, INK, 0.75)
    cv.bezier((cx, 478), (cx + 16, 494), (cx + 34, 494), (cx + 44, 482),
              6, INK, 0.75)

    # Huge innocent eyes, locked on the viewer.
    for side in (-1, 1):
        ex = cx + side * 78
        cv.ellipse(ex, 366, 47, 60, (255, 255, 252))
        cv.ellipse(ex, 372, 34, 46, (92, 160, 96))        # green iris
        cv.ellipse(ex, 376, 19, 30, (34, 30, 28))         # pupil
        cv.ellipse(ex - 12, 350, 12, 16, (255, 255, 255))  # highlights
        cv.ellipse(ex + 13, 392, 6, 8, (255, 255, 255), 0.9)
        cv.ring(ex, 366, 47, 60, 7, INK, 0.85,
                start=math.radians(195), end=math.radians(345))
        # Raised, pleading eyebrows.
        cv.bezier((ex - 44, 292), (ex - 16, 268), (ex + 24, 266),
                  (ex + 46, 286), 10, FUR_DEEP, 0.9)
    # Blush: butter wouldn't melt.
    cv.ellipse(cx - 132, 472, 34, 18, PINK, 0.55, rot=-0.25)
    cv.ellipse(cx + 132, 472, 34, 18, PINK, 0.55, rot=0.25)

    # Whiskers.
    for side in (-1, 1):
        for dy, lift in ((-16, -26), (2, -4), (20, 20)):
            cv.bezier((cx + side * 66, 458 + dy),
                      (cx + side * 150, 452 + dy + lift // 2),
                      (cx + side * 216, 448 + dy + lift),
                      (cx + side * 238, 452 + dy + lift),
                      5, (255, 252, 246), 0.9)

    # Collar and bell.
    cv.ring(cx, 522, 128, 52, 26, RED, start=math.radians(18),
            end=math.radians(162))
    cv.ellipse(cx, 578, 24, 24, GOLD)
    cv.ellipse(cx - 7, 570, 8, 8, (255, 232, 160))
    cv.stroke([(cx - 16, 588), (cx + 16, 588)], 5, GOLD_DEEP)

    # Front paws held up, pads to the viewer.
    for side in (-1, 1):
        px, py = cx + side * 216, 424
        cv.ellipse(px, py, 56, 62, FUR, rot=side * 0.18)
        cv.ellipse(px, py + 16, 30, 26, PINK)             # main pad
        for dx, dy in ((-34, -26), (-12, -38), (12, -38), (34, -26)):
            cv.ellipse(px + dx, py + dy, 12, 15, PINK)
    # Coffee on the right paw pad, too. The cat has no comment.
    cv.ellipse(cx + 232, 446, 15, 11, COFFEE, 0.8, rot=0.5)
    cv.ellipse(cx + 204, 398, 8, 10, COFFEE, 0.7)

    # Crooked halo, hovering a touch too proudly.
    cv.ring(cx + 6, 86, 128, 32, 30, GOLD, 0.30, rot=-0.10)
    cv.ring(cx + 6, 86, 122, 29, 17, GOLD, rot=-0.10)
    cv.ring(cx + 6, 82, 122, 29, 6, (255, 236, 170), 0.9, rot=-0.10,
            start=math.radians(190), end=math.radians(330))
    sparkle(cv, cx - 168, 96, 26)
    sparkle(cv, cx + 196, 262, 18)
    sparkle(cv, cx + 150, 52, 15)
    sparkle(cv, 452, 560, 16, (255, 240, 200))


def render():
    cv = Canvas(SIZE)
    draw_room(cv)
    draw_spill_and_mug(cv)
    draw_cat(cv)
    # The lying evidence: coffee paw prints walking from puddle to cat.
    paw_print(cv, 492, 910, 38, 0.5, alpha=0.92)
    paw_print(cv, 572, 940, 38, 0.1, alpha=0.92)
    paw_print(cv, 650, 948, 36, 0.45, alpha=0.88)
    return cv.downsample()


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        os.makedirs(out_dir, exist_ok=True)
        probe = os.path.join(out_dir, ".write-test")
        with open(probe, "wb") as fh:
            fh.write(b"ok")
        os.remove(probe)
    except OSError:
        out_dir = os.getcwd()
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, render(), SIZE)
    print(f"wrote {path} ({SIZE}x{SIZE}, {size} bytes)")


if __name__ == "__main__":
    main()
