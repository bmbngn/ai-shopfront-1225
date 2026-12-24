# SPDX-License-Identifier: MIT
"""THE BYTE BAKERY, No. 42 - an AI shopfront that says what it sells.

Pure-stdlib flat renderer (no PIL in the grading sandbox, L84): scanline
spans at 2x supersampling, box-downsampled to the gate's 1024x1024 PNG
via zlib+struct. The building itself is the idea: a giant toaster-oven
bakery with a muffin bursting out of the roof, croissant awning, cupcake
windows and a queue of little robots - understood in one look, sign and
door number drawn large. Portrait building centred on the square gate
canvas, whole building in shot, pavement in front.
"""
import math
import os
import struct
import zlib

SS = 2
W = H = 1024


def hx(s):
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))


class Canvas:
    def __init__(self):
        self.w = self.h = W * SS
        self.px = bytearray(self.w * self.h * 3)

    def span(self, y, x0, x1, col, alpha=255):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(col) * n
        else:
            a = alpha / 255.0; ia = 1.0 - a
            r, g, b = col
            for i in range(base, base + n * 3, 3):
                self.px[i] = int(r * a + self.px[i] * ia)
                self.px[i + 1] = int(g * a + self.px[i + 1] * ia)
                self.px[i + 2] = int(b * a + self.px[i + 2] * ia)

    def vgrad(self, top, bottom, y0=0, y1=1024):
        for yy in range(int(y0 * SS), int(y1 * SS)):
            t = (yy / SS - y0) / max(1.0, (y1 - y0))
            col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self.span(yy, 0, self.w - 1, col)

    def rect(self, x, y, w, h, col, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, col, alpha)

    def rrect(self, x, y, w, h, r, col, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            fy = yy / SS
            dy = 0.0
            if fy < y + r:
                dy = (y + r) - fy
            elif fy > y + h - r:
                dy = fy - (y + h - r)
            inset = r - math.sqrt(max(0.0, r * r - dy * dy)) if dy else 0.0
            self.span(yy, (x + inset) * SS, (x + w - inset) * SS - 1, col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            fy = (yy / SS - cy) / ry
            if abs(fy) > 1:
                continue
            dx = rx * math.sqrt(1 - fy * fy)
            self.span(yy, (cx - dx) * SS, (cx + dx) * SS, col, alpha)

    def poly(self, pts, col, alpha=255):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            fy = yy / SS
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= fy < y2) or (y2 <= fy < y1):
                    xs.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i] * SS, xs[i + 1] * SS, col, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, col, alpha=255):
        a = math.radians(deg)
        pts = []
        for i in range(48):
            t = 2 * math.pi * i / 48
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * math.cos(a) - ey * math.sin(a),
                        cy + ex * math.sin(a) + ey * math.cos(a)))
        self.poly(pts, col, alpha)

    def line(self, x1, y1, x2, y2, width, col, alpha=255):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / max(2.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         width / 2, width / 2, col, alpha)

    def bezier(self, p0, p1, p2, width, col, alpha=255):
        prev = p0
        for i in range(1, 41):
            t = i / 40
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            self.line(prev[0], prev[1], x, y, width, col, alpha)
            prev = (x, y)

    def save(self, path):
        out = bytearray()
        src, sw = self.px, self.w
        for y in range(H):
            out.append(0)
            r0 = (2 * y) * sw * 3
            r1 = (2 * y + 1) * sw * 3
            for x in range(W):
                i0 = r0 + 6 * x; i1 = r1 + 6 * x
                out.append((src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2)
                out.append((src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2)
                out.append((src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2)

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(out), 9))
               + chunk(b"IEND", b""))
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        with open(path, "wb") as f:
            f.write(png)
        return len(png)


FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    " ": ["....."] * 7,
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
}


def text_w(s, scale, tracking=1):
    return len(s) * (5 + tracking) * scale - tracking * scale


def text(c, s, cx, y, scale, col, tracking=1):
    x = cx - text_w(s, scale, tracking) / 2
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "#":
                    c.rect(x + gx * scale, y + gy * scale,
                           scale * 1.02, scale * 1.02, col)
        x += (5 + tracking) * scale
    return y + 7 * scale


SKY_T, SKY_B = hx("#7ED6F2"), hx("#D8F6FF")
INK = hx("#2B1B3A")
CREAM = hx("#FFF3DC")
WALL, WALL_D = hx("#FFB25E"), hx("#F28C3C")
ROOF, ROOF_D = hx("#E8483F"), hx("#C23327")
TEAL, TEAL_D = hx("#0FA3A3"), hx("#0B7A7A")
PINK, PINK_D = hx("#FF7BAC"), hx("#E8548A")
CHOC, CHOC_D = hx("#7A4A21"), hx("#5A3413")
GOLD = hx("#FFC93C")
PAVE, PAVE_D = hx("#8E7CC3"), hx("#6F5CA8")


def cupcake(c, cx, cy, s, frosting, case):
    c.poly([(cx - 34 * s, cy), (cx + 34 * s, cy),
            (cx + 24 * s, cy + 52 * s), (cx - 24 * s, cy + 52 * s)], case)
    for dx in (-18, 0, 18):
        c.line(cx + dx * s, cy + 6 * s, cx + dx * 0.7 * s, cy + 46 * s,
               5 * s, CHOC_D, 140)
    c.ellipse(cx, cy - 8 * s, 40 * s, 26 * s, frosting)
    c.ellipse(cx, cy - 30 * s, 28 * s, 22 * s, frosting)
    c.ellipse(cx, cy - 50 * s, 15 * s, 13 * s, frosting)
    c.ellipse(cx, cy - 66 * s, 9 * s, 9 * s, ROOF)      # cherry
    c.bezier((cx, cy - 72 * s), (cx + 12 * s, cy - 88 * s),
             (cx + 20 * s, cy - 84 * s), 4 * s, CHOC_D)


def robot(c, cx, cy, s, body, eye):
    c.line(cx, cy - 58 * s, cx, cy - 84 * s, 6 * s, INK)          # antenna
    c.ellipse(cx, cy - 92 * s, 10 * s, 10 * s, GOLD)
    c.rrect(cx - 38 * s, cy - 58 * s, 76 * s, 62 * s, 18 * s, body)
    c.rrect(cx - 28 * s, cy - 46 * s, 56 * s, 34 * s, 12 * s, INK)
    c.ellipse(cx - 13 * s, cy - 29 * s, 7 * s, 9 * s, eye)
    c.ellipse(cx + 13 * s, cy - 29 * s, 7 * s, 9 * s, eye)
    c.rrect(cx - 26 * s, cy + 8 * s, 52 * s, 44 * s, 14 * s, body)
    c.ellipse(cx, cy + 30 * s, 11 * s, 11 * s, GOLD)              # chest light
    c.line(cx - 26 * s, cy + 18 * s, cx - 52 * s, cy + 44 * s, 11 * s, body)
    c.line(cx + 26 * s, cy + 18 * s, cx + 52 * s, cy - 8 * s, 11 * s, body)
    c.line(cx - 14 * s, cy + 52 * s, cx - 14 * s, cy + 76 * s, 12 * s, INK)
    c.line(cx + 14 * s, cy + 52 * s, cx + 14 * s, cy + 76 * s, 12 * s, INK)


def draw_street(c):
    c.vgrad(SKY_T, SKY_B, 0, 856)
    c.ellipse(128, 120, 62, 62, GOLD)                              # sun
    c.ellipse(128, 120, 82, 82, GOLD, 60)
    for (x, y, s) in [(820, 110, 1.0), (180, 250, 0.7), (880, 300, 0.6)]:
        c.ellipse(x, y, 74 * s, 34 * s, hx("#FFFFFF"))
        c.ellipse(x - 46 * s, y + 10 * s, 48 * s, 26 * s, hx("#FFFFFF"))
        c.ellipse(x + 48 * s, y + 10 * s, 50 * s, 27 * s, hx("#FFFFFF"))
    # distant neighbour silhouettes, muted, so our shop is the only subject
    for (x, w, h, col) in [(0, 150, 430, hx("#B9A8E8")), (874, 150, 470, hx("#A8D8EA"))]:
        c.rect(x, 856 - h, w, h, col, 170)
        for wy in range(856 - h + 50, 800, 92):
            c.rrect(x + 34, wy, 34, 46, 8, hx("#FFFFFF"), 150)
            c.rrect(x + 84, wy, 34, 46, 8, hx("#FFFFFF"), 150)
    # pavement
    c.rect(0, 856, 1024, 168, PAVE)
    c.rect(0, 856, 1024, 14, PAVE_D)
    for i in range(6):
        c.line(i * 190 - 60, 1024, i * 190 + 30, 870, 6, PAVE_D, 160)
    c.line(0, 940, 1024, 940, 6, PAVE_D, 160)
    # street lamp, kept clear of the building edge (v1 bulb overlapped it)
    c.line(84, 856, 84, 560, 12, INK)
    c.bezier((84, 560), (84, 512), (140, 508), 10, INK)
    c.ellipse(152, 528, 26, 30, GOLD)
    c.ellipse(152, 528, 40, 44, GOLD, 60)


def draw_building(c):
    # shadow on the pavement
    c.ellipse(512, 880, 360, 40, hx("#000000"), 60)
    # oven-body walls: warm, tall, portrait
    c.rrect(212, 330, 600, 536, 36, WALL)
    c.rrect(212, 330, 600, 536, 36, WALL_D, 0)
    for yy in range(410, 850, 74):                                # brick courses
        c.line(228, yy, 796, yy, 5, WALL_D, 110)
    # toaster slots on the roofline + giant muffin bursting out
    c.rrect(196, 292, 632, 74, 30, ROOF)
    c.rrect(196, 292, 632, 30, 15, hx("#FF7A6B"))
    c.rrect(356, 268, 312, 44, 22, INK)                           # the slot
    cupcake(c, 512, 238, 2.5, PINK, TEAL)
    # steam curls smelling of fresh answers
    for dx in (-120, 120):
        c.bezier((512 + dx, 120), (512 + dx - 34, 76), (512 + dx + 10, 40),
                 10, hx("#FFFFFF"), 200)
    # sign board: name huge, readable across the street. Revision after
    # viewing v1: scale 10 overflowed the 520px board on both sides and
    # the W glyph was missing from the font ("ANS ERS"). Scale 7 is
    # 455px wide, centred with clear margins; every string in this file
    # was width-checked with text_w() against its panel.
    c.rrect(238, 386, 548, 138, 28, INK)
    c.rrect(252, 400, 520, 110, 20, CREAM)
    text(c, "BYTE BAKERY", 512, 414, 7, ROOF_D, tracking=1)
    text(c, "FRESH ANSWERS", 512, 472, 4, TEAL_D, tracking=2)
    # striped awning under the sign
    for i in range(8):
        col = ROOF if i % 2 == 0 else CREAM
        x = 238 + i * 68.5
        c.poly([(x, 540), (x + 68.5, 540), (x + 82, 606), (x - 14, 606)], col)
        c.ellipse(x + 34, 606, 41, 20, col)
    # two glowing oven windows full of cupcakes
    for wx in (258, 612):
        c.rrect(wx, 640, 154, 168, 70, TEAL_D)
        c.rrect(wx + 12, 652, 130, 144, 58, hx("#FFE9B8"))
        cupcake(c, wx + 77, 724, 0.95, PINK, ROOF)
        cupcake(c, wx + 40, 772, 0.55, TEAL, CHOC)
        cupcake(c, wx + 114, 772, 0.55, GOLD, PINK_D)
    # arched door in the middle, number 42 big beside it
    c.rrect(438, 622, 148, 244, 70, TEAL_D)
    c.rrect(452, 636, 120, 230, 58, TEAL)
    c.rrect(472, 656, 80, 96, 38, hx("#BFF3F3"))                  # door glass
    cupcake(c, 512, 706, 0.5, PINK, CHOC)
    c.ellipse(548, 788, 10, 10, GOLD)                             # knob
    c.rrect(452, 830, 120, 36, 10, CHOC_D)                        # step
    # number plaque centred over the door arch: at the door, clear of the
    # awning stripes and both windows (v1 sat on the right window)
    c.ellipse(512, 614, 54, 54, GOLD)
    c.ellipse(512, 614, 44, 44, CREAM)
    text(c, "42", 512, 614 - 28, 8, INK, tracking=0)
    # OPEN flag on a pole, text sized to the pennant
    c.line(824, 700, 824, 470, 9, INK)
    c.poly([(824, 470), (938, 500), (824, 536)], TEAL)
    text(c, "OPEN", 874, 492, 3, hx("#FFFFFF"), tracking=0)


def draw_queue(c):
    # three little robots queuing on the pavement, one already holding cake
    robot(c, 300, 872, 0.78, TEAL, hx("#7DF9FF"))
    robot(c, 724, 872, 0.78, PINK, hx("#FFFFFF"))
    # third robot: coral body (v1 purple vanished into the pavement) and
    # raised so its whole body is in shot
    robot(c, 862, 878, 0.62, ROOF, hx("#FFE97D"))
    # the pink robot carries its cupcake in its raised hand, not on its head
    cupcake(c, 764, 830, 0.5, GOLD, ROOF)
    # crumbs + a dropped cherry on the pavement
    for (x, y) in [(420, 962), (560, 982), (640, 950)]:
        c.ellipse(x, y, 12, 7, CHOC, 200)
    c.ellipse(486, 956, 13, 13, ROOF)


def main():
    c = Canvas()
    draw_street(c)
    draw_building(c)
    draw_queue(c)
    path = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    size = c.save(path)
    print(f"wrote {path} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
