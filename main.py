# SPDX-License-Identifier: MIT
"""LOOP LAUNDRY No. 42 — a front-loader you can live in.

Everything here is painted pixel by pixel with the standard library only:
a wet-pigment pool, a handful of brush shapes, a block-letter alphabet cut
by hand, and a tiny PNG writer.  No image assets, no fonts on disk.
"""

import math
import os
import struct
import zlib

EDGE = 1024  # the picture is square, EDGE x EDGE


# ---------------------------------------------------------------- pigment --

def mix(a, b, t):
    """Walk t of the way from colour a to colour b."""
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def dim(c, k):
    return tuple(max(0, min(255, round(v * k))) for v in c)


class PigmentPool:
    """A square tray of wet colour. Brushes dip in and stain pixels."""

    def __init__(self, side):
        self.side = side
        self.wet = bytearray(side * side * 3)

    def stain(self, x, y, colour, strength=1.0):
        if 0 <= x < self.side and 0 <= y < self.side:
            i = (y * self.side + x) * 3
            if strength >= 1.0:
                self.wet[i:i + 3] = bytes(colour)
            elif strength > 0.0:
                for k in range(3):
                    old = self.wet[i + k]
                    self.wet[i + k] = round(old + (colour[k] - old) * strength)

    # -- brushes -----------------------------------------------------------
    # Each brush walks only the bounding patch it can touch and feathers
    # its rim by how far a pixel sits outside the ideal outline.

    def slab(self, x0, y0, x1, y1, corner, colour, strength=1.0):
        """Rounded rectangle via its signed-distance field.

        Inside the outline the field is negative, so cover saturates at 1
        even for square corners; only the outermost pixel row feathers.
        """
        mid_x, mid_y = (x0 + x1) / 2, (y0 + y1) / 2
        half_x, half_y = (x1 - x0) / 2, (y1 - y0) / 2
        pad = 2
        for y in range(int(y0) - pad, int(y1) + pad + 1):
            qy = abs(y - mid_y) - (half_y - corner)
            for x in range(int(x0) - pad, int(x1) + pad + 1):
                qx = abs(x - mid_x) - (half_x - corner)
                outside = math.hypot(max(qx, 0.0), max(qy, 0.0))
                inside = min(max(qx, qy), 0.0)
                d = outside + inside - corner
                self.stain(x, y, colour, strength * min(1.0, max(0.0, 0.5 - d)))

    def blob(self, cx, cy, rx, ry, colour, strength=1.0, tilt=0.0):
        """Ellipse, optionally tipped over by `tilt` radians."""
        reach = max(rx, ry) + 2
        ca, sa = math.cos(tilt), math.sin(tilt)
        for y in range(int(cy - reach), int(cy + reach) + 1):
            for x in range(int(cx - reach), int(cx + reach) + 1):
                dx, dy = x - cx, y - cy
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                q = math.hypot(u, v)
                cover = min(1.0, max(0.0, (1.0 - q) * min(rx, ry) + 0.5))
                self.stain(x, y, colour, strength * cover)

    def ring(self, cx, cy, r_out, r_in, colour, strength=1.0):
        for y in range(int(cy - r_out) - 2, int(cy + r_out) + 3):
            for x in range(int(cx - r_out) - 2, int(cx + r_out) + 3):
                d = math.hypot(x - cx, y - cy)
                cover = min(1.0, max(0.0, r_out - d + 0.5),
                            max(0.0, d - r_in + 0.5))
                self.stain(x, y, colour, strength * cover)

    def ribbon(self, points, width, colour, strength=1.0):
        """A fat polyline: paint every pixel near any of its segments."""
        half = width / 2.0
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            lo_x, hi_x = int(min(ax, bx) - half) - 2, int(max(ax, bx) + half) + 2
            lo_y, hi_y = int(min(ay, by) - half) - 2, int(max(ay, by) + half) + 2
            vx, vy = bx - ax, by - ay
            span = vx * vx + vy * vy or 1.0
            for y in range(lo_y, hi_y + 1):
                for x in range(lo_x, hi_x + 1):
                    t = min(1.0, max(0.0, ((x - ax) * vx + (y - ay) * vy) / span))
                    d = math.hypot(x - (ax + t * vx), y - (ay + t * vy))
                    self.stain(x, y, colour,
                               strength * min(1.0, max(0.0, half - d + 0.5)))

    def wedge(self, points, colour, strength=1.0):
        """Filled polygon via the even-odd crossing rule."""
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            for x in range(int(min(xs)), int(max(xs)) + 1):
                inside = False
                for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
                    if (ay > y) != (by > y):
                        cross = ax + (y - ay) * (bx - ax) / (by - ay)
                        if x < cross:
                            inside = not inside
                if inside:
                    self.stain(x, y, colour, strength)

    def arc_band(self, cx, cy, r_mid, width, start, stop, colour, strength=1.0):
        """A curved stroke swept between two angles (radians, 0 = east)."""
        reach = r_mid + width / 2 + 2
        for y in range(int(cy - reach), int(cy + reach) + 1):
            for x in range(int(cx - reach), int(cx + reach) + 1):
                dx, dy = x - cx, y - cy
                d = abs(math.hypot(dx, dy) - r_mid)
                if d > width / 2 + 1:
                    continue
                ang = math.atan2(dy, dx)
                while ang < start:
                    ang += 2 * math.pi
                if start <= ang <= stop:
                    cover = min(1.0, max(0.0, width / 2 - d + 0.5))
                    self.stain(x, y, colour, strength * cover)


# ------------------------------------------------------------ block letters --

# Five columns, seven rows, cut by hand. '#' is ink, '.' is air.
GLYPHS = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    " ": ["....."] * 7,
}


def lettering(pool, text, cx, cy, unit, colour, shadow=None):
    """Stamp `text` centred on (cx, cy); each glyph cell is `unit` px."""
    total = (len(text) * 6 - 1) * unit
    x_start = cx - total / 2
    y_start = cy - 3.5 * unit
    passes = [(shadow, unit * 0.45, unit * 0.45)] if shadow else []
    passes.append((colour, 0, 0))
    for ink, ox, oy in passes:
        for n, ch in enumerate(text):
            rows = GLYPHS[ch]
            gx = x_start + n * 6 * unit + ox
            for r, row in enumerate(rows):
                for c, cell in enumerate(row):
                    if cell == "#":
                        # Solid square ink, cell edge to cell edge, so the
                        # strokes read as chunky blocks rather than dots.
                        px = gx + c * unit
                        py = y_start + r * unit + oy
                        for yy in range(int(py), int(py + unit) + 1):
                            for xx in range(int(px), int(px + unit) + 1):
                                pool.stain(xx, yy, ink)


# ------------------------------------------------------------------- scene --

INDIGO = (38, 32, 92)
DEEP = (24, 20, 64)
MAGENTA = (214, 44, 128)
CORAL = (255, 96, 84)
MINT = (74, 228, 178)
MINT_DARK = (52, 176, 148)
CREAM = (255, 244, 214)
GOLD = (255, 190, 44)
TEAL = (16, 120, 140)
FOAM = (240, 253, 255)


def bubble(pool, cx, cy, r, strength=0.85):
    pool.blob(cx, cy, r, r, (168, 228, 255), 0.55 * strength)
    pool.ring(cx, cy, r, r - max(2.0, r * 0.16), FOAM, 0.95 * strength)
    pool.blob(cx - r * 0.36, cy - r * 0.4, r * 0.22, r * 0.15, FOAM,
              0.9 * strength, tilt=-0.6)


def foam_pile(pool, cx, cy, spread, count, seed):
    """A heap of overlapping suds; a cheap LCG keeps the heap reproducible."""
    state = seed
    for _ in range(count):
        state = (state * 1103515245 + 12345) % (2 ** 31)
        fx = (state % 1000) / 1000.0
        state = (state * 1103515245 + 12345) % (2 ** 31)
        fy = (state % 1000) / 1000.0
        state = (state * 1103515245 + 12345) % (2 ** 31)
        r = 10 + (state % 1000) / 1000.0 * 20
        x = cx + (fx - 0.5) * spread
        y = cy + (fy - 0.5) * spread * 0.34 - (1 - abs(fx - 0.5) * 2) * 16
        pool.blob(x, y, r, r * 0.82, FOAM)
        pool.blob(x - r * 0.3, y - r * 0.34, r * 0.34, r * 0.2,
                   (255, 255, 255), 0.9)


def sock(pool, x, y, colour, flip=1):
    """A sock dangling from a line: leg, heel turn, toe."""
    pool.slab(x, y, x + 26 * flip, y + 52, 8, colour)
    pool.slab(min(x, x + 52 * flip), y + 34, max(x + 26 * flip, x + 52 * flip),
              y + 60, 12, colour)
    pool.slab(x, y, x + 26 * flip, y + 13, 5, CREAM)


def shirt(pool, x, y, colour):
    pool.wedge([(x + 16, y), (x + 54, y), (x + 82, y + 26), (x + 62, y + 42),
                (x + 62, y + 88), (x + 8, y + 88), (x + 8, y + 42),
                (x - 12, y + 26)], colour)
    pool.blob(x + 35, y + 4, 15, 8, dim(colour, 0.72))


def paint():
    pool = PigmentPool(EDGE)

    # Sunset sky: indigo overhead melting into magenta, then tangerine.
    stops = [(0.0, (30, 26, 88)), (0.30, (110, 38, 150)),
             (0.58, MAGENTA), (0.85, (255, 110, 92)), (1.0, (255, 140, 66))]
    for y in range(EDGE):
        t = y / EDGE
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                row = mix(c0, c1, (t - t0) / (t1 - t0))
                break
        else:
            row = stops[-1][1]
        for x in range(EDGE):
            pool.stain(x, y, row)

    # Sunset glow spilling around the cabinet edges, plus early stars.
    pool.blob(512, 560, 470, 400, (255, 120, 90), 0.30)
    pool.blob(512, 640, 380, 300, (255, 170, 80), 0.28)
    for sx, sy, sr in [(90, 70, 3), (210, 44, 2), (830, 60, 3), (940, 130, 2),
                       (660, 40, 2), (60, 210, 2), (965, 300, 3), (120, 330, 2)]:
        pool.blob(sx, sy, sr, sr, CREAM, 0.85)

    # Neighbouring rooftops, near-black indigo with lit windows.
    for bx, bw, bh in [(0, 150, 470), (874, 150, 540)]:
        pool.slab(bx - 10, 880 - bh, bx + bw, 880, 6, DEEP)
        for wy in range(880 - bh + 44, 820, 62):
            for wx in range(bx + 24, bx + bw - 26, 46):
                if (wx * 7 + wy * 13) % 5:
                    pool.slab(wx, wy, wx + 22, wy + 30, 3, (255, 205, 92), 0.9)

    # Pavement: indigo slabs fanning out, wet magenta reflections.
    pool.slab(-4, 852, EDGE + 4, EDGE + 4, 0, (44, 38, 104))
    for i in range(-4, 13):
        pool.ribbon([(512 + i * 46, 856), (512 + i * 128, 1024)], 5,
                    (28, 24, 76))
    for gy, gw in [(896, 4), (946, 5), (1002, 6)]:
        pool.ribbon([(0, gy), (EDGE, gy)], gw, (28, 24, 76))
    pool.blob(512, 952, 260, 34, MAGENTA, 0.22)
    pool.blob(300, 918, 130, 18, MINT, 0.16)
    pool.blob(740, 990, 160, 20, CORAL, 0.14)

    # ------------------------------------------------ the machine-building
    # Drop shadow, feet, then the great mint cabinet.
    pool.blob(512, 896, 372, 42, (16, 12, 48), 0.55)
    for fx in (238, 742):
        pool.slab(fx, 852, fx + 52, 900, 10, dim(MINT_DARK, 0.7))
    pool.slab(172, 252, 852, 876, 54, dim(MINT, 0.62))          # shaded shell
    pool.slab(172, 252, 830, 876, 54, MINT)                     # lit face
    pool.slab(196, 276, 806, 852, 42, mix(MINT, CREAM, 0.35))   # inner panel
    pool.slab(196, 276, 806, 330, 26, mix(MINT, CREAM, 0.55))   # top sheen

    # Control strip: detergent drawer, programme dial, buttons, display.
    pool.slab(222, 292, 392, 356, 14, CREAM)
    pool.slab(238, 306, 376, 322, 6, (140, 220, 240))
    pool.slab(282, 330, 332, 342, 5, dim(MINT_DARK, 0.8))
    pool.blob(492, 324, 40, 40, CORAL)
    pool.blob(492, 324, 27, 27, CREAM)
    pool.ribbon([(492, 324), (512, 302)], 9, INDIGO)
    for i, bc in enumerate([GOLD, MAGENTA, TEAL]):
        pool.blob(566 + i * 44, 324, 15, 15, bc)
        pool.blob(561 + i * 44, 318, 5, 4, FOAM, 0.8)
    pool.slab(706, 296, 788, 352, 10, DEEP)
    lettering(pool, "42", 747, 324, 5.2, (120, 255, 190))

    # Little bubble windows flanking the door.
    for wx in (252, 772):
        pool.blob(wx, 512, 44, 44, CORAL)
        pool.blob(wx, 512, 33, 33, TEAL)
        bubble(pool, wx - 10, 500, 13)
        bubble(pool, wx + 12, 524, 9)

    # ---------------------------------------------------------- porthole
    door_x, door_y = 512, 606
    pool.blob(door_x + 10, door_y + 14, 232, 232, dim(MINT_DARK, 0.75), 0.6)
    pool.blob(door_x, door_y, 228, 228, CORAL)
    pool.ring(door_x, door_y, 228, 196, dim(CORAL, 0.82))
    pool.blob(door_x, door_y, 196, 196, (24, 92, 122))          # glass depth
    pool.blob(door_x, door_y + 26, 182, 168, TEAL)              # wash water

    # Clothes caught mid-tumble: fat coloured arcs chasing each other.
    tumble = [(255, 209, 46), MAGENTA, (64, 196, 255), (255, 122, 60),
              (150, 96, 255), (84, 230, 140)]
    for i, cc in enumerate(tumble):
        a0 = i * math.pi / 3 + 0.35
        pool.arc_band(door_x, door_y, 128 - (i % 2) * 34, 52,
                      a0, a0 + 1.55, cc)
        tip_x = door_x + math.cos(a0 + 1.55) * (128 - (i % 2) * 34)
        tip_y = door_y + math.sin(a0 + 1.55) * (128 - (i % 2) * 34)
        pool.blob(tip_x, tip_y, 30, 24, cc, tilt=a0)
    pool.blob(door_x, door_y, 62, 62, (20, 84, 112))             # drum hub
    pool.blob(door_x, door_y, 40, 40, mix(TEAL, FOAM, 0.35))

    # Foam riding the waterline and bubbles pressed to the glass.  Kept
    # low and sparse so the tumbling clothes stay the readable moment.
    foam_pile(pool, door_x, door_y + 148, 260, 15, seed=4242)
    foam_pile(pool, door_x - 70, door_y - 138, 150, 7, seed=777)
    for bx, by, br in [(-120, -60, 20), (96, -104, 15), (140, 30, 12),
                       (-146, 44, 13), (40, -148, 11), (-60, 150, 14)]:
        bubble(pool, door_x + bx, door_y + by, br)
    # Glass glare: one long diagonal shine.
    pool.ribbon([(door_x - 150, door_y - 118), (door_x - 40, door_y - 196)],
                34, FOAM, 0.20)
    pool.ribbon([(door_x - 96, door_y - 84), (door_x - 26, door_y - 150)],
                16, FOAM, 0.28)
    # Hinge and handle on the coral frame.
    pool.slab(door_x - 244, door_y - 66, door_x - 206, door_y + 66, 12,
              dim(CORAL, 0.68))
    pool.blob(door_x + 214, door_y - 120, 17, 17, GOLD)
    pool.blob(door_x + 214, door_y - 120, 8, 8, dim(GOLD, 0.7))

    # The house number: a fat gold plaque bolted to the door itself.
    plaque_x, plaque_y = 690, 768
    pool.blob(plaque_x + 6, plaque_y + 9, 84, 84, dim(CORAL, 0.55), 0.65)
    pool.blob(plaque_x, plaque_y, 84, 84, GOLD)
    pool.ring(plaque_x, plaque_y, 84, 70, dim(GOLD, 0.78))
    for bolt in range(6):
        ba = bolt * math.pi / 3 + 0.26
        pool.blob(plaque_x + math.cos(ba) * 76, plaque_y + math.sin(ba) * 76,
                  5, 5, dim(GOLD, 0.6))
    lettering(pool, "42", plaque_x, plaque_y + 2, 12.5, INDIGO,
              shadow=(255, 226, 140))

    # Suds escaping over the roof edge, hugging the top rim so the
    # control strip below stays uncovered.
    foam_pile(pool, 300, 250, 240, 13, seed=1357)
    foam_pile(pool, 724, 248, 230, 12, seed=2468)
    foam_pile(pool, 512, 240, 300, 10, seed=999)
    for bx, by, br in [(268, 196, 17), (756, 182, 21), (640, 150, 12),
                       (392, 168, 13), (842, 240, 14)]:
        bubble(pool, bx, by, br)

    # --------------------------------------------------------------- sign
    pool.slab(116, 48, 908, 198, 26, dim(DEEP, 0.8))
    pool.slab(116, 48, 908, 198, 26, INDIGO)
    for sx in range(150, 880, 58):      # marquee bulbs top and bottom
        for sy in (66, 180):
            pool.blob(sx, sy, 9, 9, GOLD)
            pool.blob(sx - 3, sy - 3, 3, 3, CREAM)
    lettering(pool, "LOOP LAUNDRY", 512, 124, 11.5, CREAM, shadow=MAGENTA)
    # Tagline pill straddling sign and roof.
    pool.slab(232, 194, 792, 248, 27, CORAL)
    lettering(pool, "PROMPTS WASHED CLEAN", 512, 222, 4.6, CREAM)

    # ---------------------------------------------- clothesline, left side
    pool.ribbon([(58, 430), (58, 884)], 12, (120, 110, 200))
    pool.blob(58, 424, 13, 13, GOLD)
    pool.ribbon([(58, 448), (196, 408)], 5, CREAM)
    pool.ribbon([(58, 540), (196, 506)], 5, CREAM)
    shirt(pool, 66, 438, MAGENTA)
    sock(pool, 150, 420, (64, 196, 255))
    sock(pool, 92, 534, GOLD, flip=-1)
    shirt(pool, 128, 516, (84, 230, 140))
    for px, py in [(82, 440), (132, 432), (158, 424), (104, 536), (150, 524)]:
        pool.slab(px, py - 12, px + 7, py + 6, 2, GOLD)

    # ------------------------------------------- coral hose spraying suds
    # The hose leaves the cabinet low, loops out over the pavement and
    # rears up; a brass nozzle fans bubbles into the sunset.
    hose = [(824, 742), (884, 758), (928, 730), (946, 676), (938, 616),
            (912, 572), (884, 548)]
    pool.ribbon(hose, 32, dim(CORAL, 0.68))
    pool.ribbon([(x - 4, y - 5) for x, y in hose], 18, CORAL)
    pool.blob(832, 740, 22, 22, GOLD)                           # wall fitting
    pool.wedge([(848, 512), (896, 534), (884, 576), (842, 556)], GOLD)
    pool.blob(862, 530, 14, 14, dim(GOLD, 0.72))                # nozzle mouth
    # Bubbles fan upward out of the nozzle mouth, shrinking as they rise.
    spray = [(856, 478, 25), (824, 438, 19), (888, 430, 16), (846, 396, 14),
             (902, 382, 12), (822, 356, 11), (876, 330, 10), (840, 306, 8)]
    for bx, by, br in spray:
        bubble(pool, bx, by, br)
    foam_pile(pool, 918, 884, 130, 9, seed=5150)

    # ------------------------------------- basket and detergent, foreground
    # Laundry basket, bottom left, heaped with washing.
    pool.blob(158, 972, 118, 24, (16, 12, 48), 0.5)
    pool.wedge([(62, 872), (254, 872), (234, 968), (82, 968)], (64, 196, 255))
    pool.slab(54, 856, 262, 884, 12, dim((64, 196, 255), 0.75))
    for gx in range(92, 240, 30):
        pool.ribbon([(gx, 890), (gx - 6, 958)], 9, dim((64, 196, 255), 0.7))
    pool.blob(108, 850, 46, 30, MAGENTA)
    pool.blob(186, 844, 48, 32, GOLD)
    shirt(pool, 118, 782, CREAM)
    sock(pool, 196, 800, CORAL)
    sock(pool, 84, 806, (150, 96, 255), flip=-1)
    bubble(pool, 96, 796, 14)
    bubble(pool, 228, 778, 10)

    # Detergent bottle, bottom right, label facing the street.
    pool.blob(872, 972, 84, 20, (16, 12, 48), 0.5)
    pool.slab(818, 812, 926, 966, 26, MAGENTA)
    pool.slab(846, 772, 898, 820, 10, dim(MAGENTA, 0.78))
    pool.slab(852, 738, 892, 778, 8, GOLD)                      # cap
    pool.slab(836, 852, 908, 934, 12, CREAM)                    # label
    pool.blob(872, 882, 24, 24, TEAL)
    bubble(pool, 872, 882, 15)
    pool.slab(850, 916, 894, 926, 4, CORAL)
    bubble(pool, 830, 800, 13)
    bubble(pool, 916, 792, 10)

    # Welcome mat and stray suds at the doorstep.
    pool.wedge([(392, 902), (632, 902), (668, 952), (356, 952)], CORAL)
    pool.wedge([(420, 912), (604, 912), (626, 942), (398, 942)],
               mix(CORAL, GOLD, 0.45))
    foam_pile(pool, 322, 928, 130, 7, seed=60606)
    foam_pile(pool, 706, 934, 120, 6, seed=70707)
    for bx, by, br in [(150, 640, 12), (880, 240, 10), (96, 300, 9),
                       (940, 760, 12), (300, 120, 8), (720, 104, 9)]:
        bubble(pool, bx, by, br, strength=0.7)

    return pool


# ---------------------------------------------------------------- PNG out --

def write_png(pool, path):
    raw = bytearray()
    stride = pool.side * 3
    for y in range(pool.side):
        raw.append(0)  # filter: none, every row
        raw += pool.wet[y * stride:(y + 1) * stride]

    def chunk(tag, payload):
        return (struct.pack(">I", len(payload)) + tag + payload
                + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", pool.side, pool.side,
                                        8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    target = os.environ.get("OUTPUT_PATH") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "entry.png")
    size = write_png(paint(), target)
    print(f"wrote {target} ({EDGE}x{EDGE}, {size} bytes)")


if __name__ == "__main__":
    main()
