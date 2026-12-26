#!/usr/bin/env python3
"""Eight Arms, One Ramen Pot.

Pure-standard-library illustration: a focused octopus chef in a headband
runs a busy ramen kitchen, all eight arms working at once across a warm,
bustling counter. Renders at 2x and downsamples to a 1024x1024 PNG written
to entry.png in MAKEFUN_OUTPUT_DIR (default /output), mode 0644.
"""

import math
import os
import stat
import struct
import zlib

SIZE = 1024
SS = 2  # supersampling factor for smooth edges
W = SIZE * SS

# Palette: warm lamplit kitchen, coral octopus, teal accents.
CREAM = (255, 238, 205)
WALL_TOP = (58, 92, 102)
WALL_MID = (122, 128, 110)
WALL_LOW = (214, 164, 102)
WOOD = (146, 92, 52)
WOOD_DARK = (104, 62, 34)
WOOD_LIGHT = (186, 128, 74)
CORAL = (244, 114, 96)
CORAL_DARK = (205, 76, 70)
CORAL_LIGHT = (255, 164, 138)
PINK = (255, 190, 170)
INK = (43, 32, 38)
WHITE = (255, 252, 244)
RED = (198, 48, 49)
TEAL = (28, 110, 112)
TEAL_DARK = (18, 74, 82)
GOLD = (246, 183, 74)
BROTH = (250, 196, 92)
NOODLE = (255, 226, 150)
GREEN = (74, 160, 84)
STEAM = (255, 250, 238)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """Tiny RGB raster with scanline fills; coordinates in 1024 space."""

    def __init__(self):
        self.px = bytearray(W * W * 3)

    def _span(self, y, x0, x1, color, alpha=255):
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            inv = 255 - alpha
            for i in range(base, base + n * 3, 3):
                self.px[i] = (color[0] * alpha + self.px[i] * inv) // 255
                self.px[i + 1] = (color[1] * alpha + self.px[i + 1] * inv) // 255
                self.px[i + 2] = (color[2] * alpha + self.px[i + 2] * inv) // 255

    def rect(self, x, y, w, h, color, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self._span(yy, int(x * SS), int((x + w) * SS) - 1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            t = ((yy / SS) - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, int((cx - dx) * SS), int((cx + dx) * SS), color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def polygon(self, pts, color, alpha=255):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, int(xs[i] * SS), int(xs[i + 1] * SS), color, alpha)

    def capsule(self, x1, y1, x2, y2, r, color, alpha=255):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist / max(2.0, r * 0.45)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color, alpha)

    def polyline(self, pts, r, color, alpha=255):
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                         r, color, alpha)

    def curve(self, pts, r, color, alpha=255):
        # Smooth a polyline with a simple Catmull-Rom spline.
        ext = [pts[0]] + list(pts) + [pts[-1]]
        smooth = []
        for i in range(len(ext) - 3):
            p0, p1, p2, p3 = ext[i:i + 4]
            for j in range(14):
                t = j / 14
                t2, t3 = t * t, t * t * t
                smooth.append(tuple(
                    0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t
                           + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                           + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                    for k in (0, 1)))
        smooth.append(pts[-1])
        self.polyline(smooth, r, color, alpha)

    def ring(self, cx, cy, rx, ry, r, color, alpha=255, a0=0.0, a1=360.0):
        steps = max(24, int(abs(a1 - a0) * max(rx, ry) / 90))
        prev = None
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pt = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev is not None:
                self.capsule(prev[0], prev[1], pt[0], pt[1], r, color, alpha)
            prev = pt

    def downsample(self):
        out = bytearray(SIZE * SIZE * 3)
        for y in range(SIZE):
            for x in range(SIZE):
                acc = [0, 0, 0]
                for dy in (0, 1):
                    base = ((2 * y + dy) * W + 2 * x) * 3
                    for dx in (0, 1):
                        i = base + dx * 3
                        acc[0] += self.px[i]
                        acc[1] += self.px[i + 1]
                        acc[2] += self.px[i + 2]
                o = (y * SIZE + x) * 3
                out[o], out[o + 1], out[o + 2] = acc[0] // 4, acc[1] // 4, acc[2] // 4
        return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(
            ">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
    return len(png)


def background(c):
    # Warm gradient wall: deep teal up top melting into lamplit amber.
    for y in range(SIZE):
        t = y / SIZE
        if t < 0.45:
            col = mix(WALL_TOP, WALL_MID, t / 0.45)
        else:
            col = mix(WALL_MID, WALL_LOW, (t - 0.45) / 0.55)
        c.rect(0, y, SIZE, 1, col)
    # Big warm glow behind the chef, feathered in many faint steps.
    for i in range(14):
        c.circle(512, 430, 470 - i * 24, (255, 205, 120), alpha=13)
    # Noren curtain across the top with pale circles.
    c.rect(0, 0, SIZE, 118, TEAL_DARK)
    for i in range(6):
        x = i * 176
        c.rect(x, 0, 160, 118, TEAL)
        c.circle(x + 80, 58, 34, CREAM, alpha=210)
        c.circle(x + 80, 58, 22, TEAL)
        c.rect(x + 160, 0, 16, 118, TEAL_DARK)
    c.rect(0, 118, SIZE, 10, WOOD_DARK)
    # Hanging paper lanterns, left and right.
    for cx, col in ((118, RED), (906, GOLD)):
        c.capsule(cx, 128, cx, 168, 4, INK)
        c.ellipse(cx, 222, 56, 62, col)
        c.ellipse(cx - 16, 200, 20, 30, WHITE, alpha=70)
        for dy in (-36, -18, 0, 18, 36):
            c.ring(cx, 222 + dy, 50 - abs(dy) // 3, 9, 2.5, INK, alpha=55)
        c.rect(cx - 18, 156, 36, 12, INK)
        c.rect(cx - 18, 276, 36, 12, INK)
        c.capsule(cx, 288, cx, 322, 4, RED)
    # Back shelf with stacked bowls and jars.
    c.rect(56, 392, 250, 14, WOOD_DARK)
    c.rect(718, 392, 250, 14, WOOD_DARK)
    for bx in (92, 152, 212):
        c.polygon([(bx, 360), (bx + 52, 360), (bx + 42, 392), (bx + 10, 392)], WHITE)
        c.rect(bx, 360, 52, 8, RED)
    for bx in (752, 812, 872):
        c.rect(bx, 338, 40, 54, (232, 220, 190))
        c.rect(bx - 3, 330, 46, 12, WOOD)
        c.circle(bx + 20, 366, 11, RED)
    # Menu boards with simple stroke marks (no lettering needed).
    for bx in (70, 884):
        c.rect(bx, 428, 72, 108, (250, 240, 214))
        c.rect(bx, 428, 72, 108, WOOD_DARK, alpha=0)
        for row in range(4):
            c.capsule(bx + 14, 452 + row * 22, bx + 58, 452 + row * 22, 4, INK, alpha=170)


def counter(c):
    # The bustling counter across the lower third.
    c.rect(0, 742, SIZE, 282, WOOD)
    c.rect(0, 742, SIZE, 26, WOOD_LIGHT)
    c.rect(0, 768, SIZE, 8, WOOD_DARK)
    for i in range(8):
        x = i * 128
        c.rect(x + 14, 796, 100, 196, WOOD_DARK, alpha=120)
        c.rect(x + 22, 804, 84, 180, WOOD)
    for i in range(9):
        c.rect(i * 128 - 3, 776, 6, 248, WOOD_DARK, alpha=160)


def octopus_body(c):
    # Mantle: a big friendly dome, shaded on the right.
    c.ellipse(512, 452, 218, 238, CORAL)
    c.ellipse(576, 470, 168, 220, CORAL_DARK, alpha=110)
    c.ellipse(452, 392, 118, 140, CORAL_LIGHT, alpha=130)
    # Spots on the mantle.
    for x, y, r in ((392, 330, 15), (428, 292, 10), (628, 318, 13),
                    (660, 386, 9), (372, 420, 9)):
        c.circle(x, y, r, CORAL_DARK, alpha=150)
    # White chef headband (hachimaki) with a red disc and fluttering tails.
    c.polygon([(318, 356), (706, 356), (700, 292), (512, 258), (324, 292)], WHITE)
    c.polygon([(318, 356), (706, 356), (702, 322), (322, 322)], (238, 228, 210))
    c.circle(512, 306, 34, RED)
    c.circle(500, 294, 11, WHITE, alpha=120)
    c.polygon([(700, 300), (748, 316), (724, 392), (694, 376)], WHITE)
    c.polygon([(704, 330), (742, 352), (700, 424), (678, 398)], (240, 232, 214))
    c.circle(704, 322, 17, WHITE)
    # Focused face: determined brows, bright eyes, small open mouth.
    c.capsule(398, 452, 468, 472, 11, INK)
    c.capsule(626, 452, 556, 472, 11, INK)
    for ex in (436, 588):
        c.ellipse(ex, 506, 34, 40, WHITE)
        c.circle(ex, 512, 19, INK)
        c.circle(ex - 6, 504, 7, WHITE)
    c.ellipse(512, 592, 30, 24, (120, 36, 44))
    c.ellipse(512, 604, 20, 11, (232, 110, 110))
    for bx in (382, 642):
        c.ellipse(bx, 566, 34, 20, PINK, alpha=190)
    # Sweat / effort drops for comic energy.
    for x, y in ((306, 430), (718, 428), (742, 486)):
        c.polygon([(x, y - 26), (x - 13, y + 8), (x + 13, y + 8)], (150, 214, 235))
        c.circle(x, y + 8, 13, (150, 214, 235))
    # Apron bib over the lower mantle.
    c.polygon([(404, 640), (620, 640), (656, 768), (368, 768)], TEAL)
    c.polygon([(404, 640), (620, 640), (632, 700), (392, 700)], TEAL_DARK, alpha=90)
    c.capsule(438, 646, 462, 596, 8, TEAL)
    c.capsule(586, 646, 562, 596, 8, TEAL)
    c.circle(512, 706, 30, CREAM)
    c.ring(512, 702, 19, 11, 5, RED, a0=0, a1=180)
    c.capsule(490, 714, 534, 714, 5, TEAL_DARK)


def tentacle(c, pts, r0=34):
    """One arm: dark outline pass, coral fill tapering to the tip, suckers."""
    n = len(pts) - 1
    for i in range(n):
        r = r0 * (1 - 0.55 * i / max(1, n))
        c.capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                  r + 5, CORAL_DARK)
    for i in range(n):
        r = r0 * (1 - 0.55 * i / max(1, n))
        c.capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], r, CORAL)
        mx = (pts[i][0] + pts[i + 1][0]) / 2
        my = (pts[i][1] + pts[i + 1][1]) / 2
        c.circle(mx, my + r * 0.45, max(5, r * 0.28), PINK, alpha=200)
    tip = pts[-1]
    c.circle(tip[0], tip[1], r0 * 0.45, CORAL)
    c.circle(tip[0], tip[1], r0 * 0.45 + 4, CORAL_DARK, alpha=0)


def steam(c, x, y, scale=1.0, alpha=165):
    for dx, h in ((-30, 82), (0, 108), (30, 78)):
        pts = [(x + dx * scale, y),
               (x + (dx - 16) * scale, y - h * 0.34 * scale),
               (x + (dx + 16) * scale, y - h * 0.68 * scale),
               (x + (dx - 4) * scale, y - h * scale)]
        c.curve(pts, 5.5 * scale, STEAM, alpha=alpha)


def bowl(c, cx, cy, s=1.0, toppings=True):
    """A steaming ramen bowl centred at (cx, cy) on its rim."""
    c.ellipse(cx, cy + 8 * s, 86 * s, 20 * s, INK, alpha=60)  # shadow
    c.polygon([(cx - 88 * s, cy), (cx + 88 * s, cy),
               (cx + 58 * s, cy + 62 * s), (cx - 58 * s, cy + 62 * s)], WHITE)
    c.polygon([(cx - 88 * s, cy), (cx + 88 * s, cy),
               (cx + 80 * s, cy + 24 * s), (cx - 80 * s, cy + 24 * s)], RED)
    c.rect(cx - 34 * s, cy + 62 * s, 68 * s, 12 * s, TEAL_DARK)
    c.ellipse(cx, cy, 88 * s, 24 * s, (255, 240, 210))
    c.ellipse(cx, cy, 78 * s, 20 * s, BROTH)
    # Noodle swirls on the broth.
    for dx, dy in ((-38, -4), (0, 4), (38, -4), (-16, 8), (20, 9)):
        c.ring(cx + dx * s, cy + dy * s, 17 * s, 7 * s, 4.5 * s, NOODLE)
    if toppings:
        # Halved egg, chashu slices, scallions, nori.
        c.ellipse(cx - 44 * s, cy - 6 * s, 20 * s, 14 * s, WHITE)
        c.circle(cx - 44 * s, cy - 6 * s, 9 * s, GOLD)
        for dx in (30, 52):
            c.ellipse(cx + dx * s, cy - 4 * s, 17 * s, 12 * s, (196, 120, 92))
            c.ellipse(cx + dx * s, cy - 4 * s, 9 * s, 6 * s, (232, 178, 140))
        c.polygon([(cx + 58 * s, cy - 8 * s), (cx + 82 * s, cy - 52 * s),
                   (cx + 96 * s, cy - 44 * s), (cx + 76 * s, cy - 2 * s)],
                  (30, 64, 52))
        for dx, dy in ((-8, -10), (8, -12), (0, 0), (-20, 2)):
            c.ring(cx + dx * s, cy + dy * s, 6 * s, 4 * s, 3 * s, GREEN)
    steam(c, cx, cy - 26 * s, scale=s)


def big_pot(c, cx, cy):
    """The one great ramen pot, bubbling on its burner at counter left."""
    c.ellipse(cx, cy + 96, 118, 22, INK, alpha=70)
    c.rect(cx - 92, cy + 74, 184, 26, INK)
    c.polygon([(cx - 112, cy - 40), (cx + 112, cy - 40),
               (cx + 96, cy + 78), (cx - 96, cy + 78)], (92, 98, 110))
    c.polygon([(cx - 112, cy - 40), (cx - 40, cy - 40),
               (cx - 52, cy + 78), (cx - 96, cy + 78)], (150, 158, 172))
    c.ellipse(cx, cy - 40, 112, 30, (70, 76, 88))
    c.ellipse(cx, cy - 40, 100, 25, BROTH)
    for dx, dy, r in ((-52, -46, 13), (-8, -34, 17), (44, -48, 12), (70, -34, 9)):
        c.circle(cx + dx, cy + dy, r, (255, 222, 150))
        c.circle(cx + dx - 4, cy + dy - 4, r // 3, WHITE, alpha=200)
    c.ring(cx - 116, cy + 6, 20, 26, 8, INK, a0=90, a1=270)
    c.ring(cx + 116, cy + 6, 20, 26, 8, INK, a0=-90, a1=90)
    # Flames licking the pot base, in front of the burner.
    for dx in (-60, -20, 20, 60):
        c.polygon([(cx + dx - 13, cy + 92), (cx + dx, cy + 58),
                   (cx + dx + 13, cy + 92)], (244, 130, 44))
        c.polygon([(cx + dx - 6, cy + 92), (cx + dx, cy + 72),
                   (cx + dx + 6, cy + 92)], GOLD)
    steam(c, cx, cy - 84, scale=1.35)


def arms_and_props(c):
    # Arm 1 (upper left): hoists the pot lid high, steam escaping.
    tentacle(c, [(372, 500), (292, 452), (238, 408), (214, 372)])
    c.ellipse(196, 348, 84, 26, (150, 158, 172))
    c.ellipse(196, 340, 84, 24, (196, 204, 216))
    c.circle(196, 322, 15, WOOD_DARK)
    steam(c, 196, 306, scale=0.8, alpha=150)
    # Arm 8 (upper right): shakes a noodle strainer, droplets flying.
    tentacle(c, [(652, 500), (736, 448), (788, 404), (806, 366)])
    c.capsule(806, 366, 852, 322, 8, WOOD_DARK)
    c.ellipse(876, 306, 52, 34, (120, 126, 138))
    c.ellipse(876, 300, 46, 28, NOODLE)
    for dx in (-30, -8, 16, 34):
        c.ring(876 + dx, 296, 14, 8, 4, (255, 238, 180))
    for x, y in ((820, 356), (848, 380), (902, 362), (928, 338)):
        c.circle(x, y, 6, (170, 222, 240))
    # Arm 2 (left): ladle dipping into the great pot.
    tentacle(c, [(338, 612), (262, 618), (214, 640), (196, 668)])
    c.capsule(196, 668, 238, 726, 8, WOOD_DARK)
    c.ellipse(246, 736, 30, 18, (170, 176, 188))
    c.ellipse(246, 732, 24, 13, BROTH)
    # Arm 7 (right): sprinkles scallions from a green bunch.
    tentacle(c, [(686, 612), (762, 606), (812, 580), (836, 548)])
    for dx, dy in ((-8, -34), (8, -40), (22, -28), (-20, -22)):
        c.capsule(836, 548, 836 + dx, 548 + dy, 7, GREEN)
    c.circle(836, 548, 13, (226, 240, 200))
    for x, y in ((806, 592), (828, 612), (852, 596), (818, 632), (846, 636)):
        c.ring(x, y, 7, 5, 3.5, GREEN)
    # Arm 3 (lower left): wipes the counter with a striped towel.
    tentacle(c, [(372, 706), (318, 744), (282, 772), (268, 796)])
    c.polygon([(222, 786), (318, 772), (330, 816), (238, 832)], WHITE)
    for i in range(3):
        c.capsule(240 + i * 30, 784 - i * 3, 252 + i * 30, 826 - i * 3, 6, TEAL)
    # Arm 6 (right): serves a finished bowl across the counter.
    tentacle(c, [(664, 700), (740, 724), (796, 738), (834, 744)])
    bowl(c, 872, 716, s=0.82)


def front_arms(c):
    # Arm 3 redrawn over the counter: wiping with a striped towel.
    c.polygon([(238, 796), (340, 782), (352, 836), (254, 852)], WHITE)
    for i in range(3):
        c.capsule(264 + i * 32, 794 - i * 3, 276 + i * 32, 842 - i * 3, 6, TEAL)
    tentacle(c, [(356, 728), (320, 760), (300, 786), (296, 806)], r0=29)
    # Arm 2 redrawn over the pot: ladle raised, broth dripping back.
    tentacle(c, [(330, 624), (282, 612), (248, 606), (230, 612)], r0=29)
    c.capsule(230, 612, 262, 664, 7, WOOD_DARK)
    c.ellipse(268, 672, 29, 17, (170, 176, 188))
    c.ellipse(268, 668, 23, 12, BROTH)
    for x, y in ((256, 696), (272, 706), (284, 692)):
        c.circle(x, y, 5, BROTH)
    # Arm 6 redrawn over the counter, tip under the served bowl.
    tentacle(c, [(672, 712), (736, 736), (792, 748), (832, 748)], r0=29)
    bowl(c, 872, 716, s=0.82)
    # Arm 4 (front left): presents a halved egg over the hero bowl.
    tentacle(c, [(428, 724), (398, 772), (398, 812), (424, 836)], r0=29)
    c.ellipse(452, 840, 30, 21, WHITE)
    c.circle(452, 840, 14, GOLD)
    c.circle(447, 835, 5, WHITE, alpha=180)
    # Arm 5 (front right): chopsticks lifting noodles from the hero bowl.
    tentacle(c, [(606, 720), (652, 726), (680, 712), (692, 692)], r0=29)
    c.capsule(692, 692, 596, 756, 6, WOOD_DARK)
    c.capsule(704, 706, 612, 768, 6, WOOD_DARK)
    for i in range(6):
        x = 578 + i * 11
        c.curve([(x + 22, 752), (x + 6, 782), (x + 16, 806), (x, 826)],
                3.6, NOODLE)
    c.ellipse(606, 750, 30, 14, NOODLE)
    for dx in (-16, 2, 18):
        c.ring(606 + dx, 748, 11, 6, 3.5, (255, 238, 180))


def details(c):
    # Sparkles in the lamplight.
    for x, y, s in ((150, 520, 13), (884, 470, 15), (770, 220, 11),
                    (262, 222, 10), (512, 176, 12)):
        c.polygon([(x, y - s), (x + s // 3, y - s // 3), (x + s, y),
                   (x + s // 3, y + s // 3), (x, y + s),
                   (x - s // 3, y + s // 3), (x - s, y),
                   (x - s // 3, y - s // 3)], GOLD, alpha=220)
    # A small side dish waiting on the counter.
    bowl(c, 706, 838, s=0.52, toppings=False)
    # Customers seen from behind at the counter: a cat and a rabbit,
    # waiting hungrily while all eight arms fly.
    c.ellipse(96, 1006, 118, 104, (74, 64, 92))
    c.polygon([(26, 946), (44, 862), (96, 922)], (74, 64, 92))
    c.polygon([(166, 946), (148, 862), (96, 922)], (74, 64, 92))
    c.polygon([(42, 930), (52, 886), (84, 918)], PINK)
    c.polygon([(150, 930), (140, 886), (108, 918)], PINK)
    c.ellipse(96, 1018, 92, 74, (96, 84, 118))
    c.ellipse(928, 1012, 112, 98, (238, 230, 222))
    c.ellipse(884, 900, 26, 88, (238, 230, 222))
    c.ellipse(968, 900, 26, 88, (238, 230, 222))
    c.ellipse(884, 906, 13, 62, PINK)
    c.ellipse(968, 906, 13, 62, PINK)
    c.ellipse(928, 1022, 88, 70, (250, 244, 236))
    c.circle(928, 946, 17, RED)  # rabbit's hair tie


def draw():
    c = Canvas()
    background(c)
    arms_and_props(c)
    octopus_body(c)
    counter(c)
    big_pot(c, 196, 664)
    bowl(c, 512, 826, s=1.18)          # hero bowl centre counter
    front_arms(c)
    details(c)
    return c


def main():
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, "entry.png")
    size = write_png(path, draw().downsample())
    print(f"wrote {path} {size} bytes 1024x1024")


if __name__ == "__main__":
    main()
