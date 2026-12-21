#!/usr/bin/env python3
"""One square picture: a snowman at the front of a cafe queue, ticket 42 in
hand, while the barista slides him the extra-hot coffee that could melt him.
Pure standard library, deterministic, 1024x1024 PNG."""
import math
import os
import struct
import zlib

SS = 2                 # supersample factor, box-downsampled at the end
W = 1024 * SS
H = 1024 * SS
buf = bytearray(W * H * 3)


def C(hexs):
    return (int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16))


def put_span(y, x0, x1, col):
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def rect(x, y, w, h, col):
    x, y, w, h = int(x * SS), int(y * SS), int(w * SS), int(h * SS)
    for yy in range(y, y + h):
        put_span(yy, x, x + w - 1, col)


def ell(cx, cy, rx, ry, col):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    for yy in range(int(cy - ry), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        put_span(yy, int(cx - dx), int(cx + dx), col)


def circ(cx, cy, r, col):
    ell(cx, cy, r, r, col)


def poly(pts, col):
    p = [(x * SS, y * SS) for x, y in pts]
    ys = [q[1] for q in p]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(p)):
            x1, y1 = p[i]
            x2, y2 = p[(i + 1) % len(p)]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            put_span(yy, int(xs[i]), int(xs[i + 1]), col)


def line(x1, y1, x2, y2, w, col):
    n = max(2, int(math.hypot(x2 - x1, y2 - y1) * SS / 2))
    for i in range(n + 1):
        t = i / n
        circ(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col)


def arc(cx, cy, r, a0, a1, w, col):
    n = max(8, int(abs(a1 - a0) * r))
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        circ(cx + r * math.cos(a), cy + r * math.sin(a), w / 2, col)


def rrect(x, y, w, h, r, col):
    rect(x + r, y, w - 2 * r, h, col)
    rect(x, y + r, w, h - 2 * r, col)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circ(cx, cy, r, col)


FONT = {
    'A': "01110 10001 10001 11111 10001 10001 10001",
    'B': "11110 10001 10001 11110 10001 10001 11110",
    'C': "01110 10001 10000 10000 10000 10001 01110",
    'D': "11100 10010 10001 10001 10001 10010 11100",
    'E': "11111 10000 10000 11110 10000 10000 11111",
    'F': "11111 10000 10000 11110 10000 10000 10000",
    'G': "01110 10001 10000 10111 10001 10001 01111",
    'H': "10001 10001 10001 11111 10001 10001 10001",
    'I': "01110 00100 00100 00100 00100 00100 01110",
    'K': "10001 10010 10100 11000 10100 10010 10001",
    'L': "10000 10000 10000 10000 10000 10000 11111",
    'M': "10001 11011 10101 10101 10001 10001 10001",
    'N': "10001 11001 10101 10011 10001 10001 10001",
    'O': "01110 10001 10001 10001 10001 10001 01110",
    'P': "11110 10001 10001 11110 10000 10000 10000",
    'R': "11110 10001 10001 11110 10100 10010 10001",
    'S': "01111 10000 10000 01110 00001 00001 11110",
    'T': "11111 00100 00100 00100 00100 00100 00100",
    'U': "10001 10001 10001 10001 10001 10001 01110",
    'V': "10001 10001 10001 10001 10001 01010 00100",
    'W': "10001 10001 10001 10101 10101 11011 10001",
    'X': "10001 01010 00100 00100 00100 01010 10001",
    'Y': "10001 10001 01010 00100 00100 00100 00100",
    '0': "01110 10001 10011 10101 11001 10001 01110",
    '1': "00100 01100 00100 00100 00100 00100 01110",
    '2': "01110 10001 00001 00010 00100 01000 11111",
    '4': "00010 00110 01010 10010 11111 00010 00010",
    '!': "00100 00100 00100 00100 00100 00000 00100",
    '?': "01110 10001 00001 00110 00100 00000 00100",
    '-': "00000 00000 00000 01110 00000 00000 00000",
    ' ': "00000 00000 00000 00000 00000 00000 00000",
}


def text(s, cx, y, size, col):
    """Centred bitmap text; size = height of one glyph cell in px."""
    cell = size / 7.0
    width = len(s) * 6 * cell - cell
    x = cx - width / 2
    for ch in s:
        rows = FONT.get(ch, FONT[' ']).split()
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == '1':
                    rect(x + rx * cell, y + ry * cell, cell + 0.6, cell + 0.6, col)
        x += 6 * cell


INK = C("#3a2a20")
CREAM = C("#fff6e6")


def outlined_ell(cx, cy, rx, ry, col, w=5):
    ell(cx, cy, rx + w, ry + w, INK)
    ell(cx, cy, rx, ry, col)


def snowman():
    # melt puddle + shadow
    ell(438, 922, 205, 34, C("#b9d9e8"))
    ell(438, 916, 180, 27, C("#d6edf7"))
    ell(360, 912, 46, 10, C("#ffffff"))
    # body: two stacked balls, slate shading on the right
    outlined_ell(432, 742, 158, 168, C("#ffffff"), 6)
    ell(500, 770, 92, 128, C("#dcebf5"))
    ell(470, 742, 118, 158, C("#ffffff"))
    ell(368, 660, 58, 92, C("#ffffff"))
    # coal buttons
    for by in (688, 748, 808):
        circ(448, by, 13, INK)
        circ(444, by - 4, 4, C("#8a97a5"))
    # stick arms: left holds the ticket high, right reaches for the cup
    line(300, 700, 196, 596, 13, C("#7a4a26"))
    line(196, 596, 158, 548, 9, C("#7a4a26"))
    line(196, 596, 224, 540, 9, C("#7a4a26"))
    line(566, 716, 648, 662, 13, C("#7a4a26"))
    line(648, 662, 692, 646, 9, C("#7a4a26"))
    line(648, 662, 640, 616, 9, C("#7a4a26"))
    # head
    outlined_ell(436, 468, 112, 108, C("#ffffff"), 6)
    ell(492, 492, 62, 82, C("#dcebf5"))
    ell(462, 468, 84, 100, C("#ffffff"))
    # tilted top hat
    poly([(352, 398), (516, 372), (528, 402), (364, 430)], INK)
    poly([(384, 386), (398, 282), (492, 268), (504, 378)], C("#2e2a33"))
    poly([(390, 356), (500, 342), (504, 378), (394, 390)], C("#d63a2f"))
    ell(452, 272, 48, 12, C("#45404e"))
    # eyes looking up-right at the cup, raised brows
    arc(398, 442, 26, math.pi * 1.15, math.pi * 1.85, 8, INK)
    arc(478, 436, 26, math.pi * 1.15, math.pi * 1.85, 8, INK)
    circ(406, 466, 13, INK)
    circ(486, 460, 13, INK)
    circ(411, 461, 4.5, C("#ffffff"))
    circ(491, 455, 4.5, C("#ffffff"))
    # carrot nose pointing at the coffee
    poly([(446, 486), (566, 512), (448, 522)], C("#f07d1e"))
    line(486, 496, 484, 512, 5, C("#c75e10"))
    line(518, 503, 516, 516, 5, C("#c75e10"))
    # huge patient grin + rosy cheeks
    arc(442, 502, 48, math.pi * 0.12, math.pi * 0.88, 10, INK)
    ell(356, 522, 26, 15, C("#ffb3a0"))
    ell(528, 496, 20, 12, C("#ffb3a0"))
    # one melt drip sliding off his chin, one off his flank
    ell(486, 578, 9, 20, C("#a8d4ea"))
    circ(486, 600, 8, C("#a8d4ea"))
    ell(566, 812, 8, 24, C("#a8d4ea"))
    circ(566, 842, 8, C("#a8d4ea"))
    # red scarf with a hanging tail
    poly([(348, 580), (530, 566), (536, 620), (356, 638)], C("#d63a2f"))
    poly([(348, 580), (530, 566), (532, 592), (352, 608)], C("#ef5a4a"))
    poly([(486, 596), (540, 590), (552, 716), (500, 724)], C("#c22f24"))
    for fy in (700, 716):
        line(506, fy, 502, fy + 22, 6, C("#c22f24"))
        line(528, fy - 2, 526, fy + 20, 6, C("#c22f24"))
    # ticket 42 held high, clear of the iced sign
    poly([(168, 452), (280, 430), (294, 518), (182, 542)], INK)
    poly([(176, 458), (274, 438), (286, 512), (188, 534)], C("#ffe9a8"))
    text("42", 232, 460, 52, C("#b3541e"))


def penguin(cx, base, s):
    ell(cx, base + 6, 62 * s, 12 * s, C("#c8a06a"))
    outlined_ell(cx, base - 78 * s, 56 * s, 80 * s, C("#33404f"), 4)
    ell(cx + 6 * s, base - 66 * s, 36 * s, 58 * s, C("#ffffff"))
    circ(cx + 16 * s, base - 128 * s, 7 * s, INK)
    poly([(cx + 26 * s, base - 118 * s), (cx + 58 * s, base - 108 * s),
          (cx + 26 * s, base - 100 * s)], C("#f5a623"))
    ell(cx - 20 * s, base - 104 * s, 13 * s, 8 * s, C("#ffb3a0"))
    # flipper holding ticket 43 high, clear of the bunny
    line(cx - 48 * s, base - 80 * s, cx - 76 * s, base - 150 * s, 11 * s, C("#33404f"))
    rect(cx - 96 * s, base - 196 * s, 38 * s, 44 * s, C("#ffe9a8"))
    text("43", cx - 77 * s, base - 190 * s, 26 * s, C("#b3541e"))
    poly([(cx - 44 * s, base - 112 * s), (cx + 46 * s, base - 112 * s),
          (cx + 42 * s, base - 90 * s), (cx - 40 * s, base - 90 * s)], C("#2e8b8b"))
    ell(cx - 26 * s, base + 2, 20 * s, 7 * s, C("#f5a623"))
    ell(cx + 30 * s, base + 2, 20 * s, 7 * s, C("#f5a623"))


def bunny(cx, base, s):
    ell(cx, base + 6, 54 * s, 11 * s, C("#c8a06a"))
    for ex, tilt in ((-22, -14), (20, 10)):
        ell(cx + (ex + tilt) * s, base - 196 * s, 15 * s, 56 * s, C("#f2e7dc"))
        ell(cx + (ex + tilt) * s, base - 196 * s, 7 * s, 40 * s, C("#ffb3c2"))
    outlined_ell(cx, base - 62 * s, 48 * s, 66 * s, C("#f2e7dc"), 4)
    ell(cx + 6 * s, base - 52 * s, 30 * s, 46 * s, C("#ffffff"))
    circ(cx, base - 128 * s, 42 * s, C("#f2e7dc"))
    circ(cx + 16 * s, base - 132 * s, 6 * s, INK)
    ell(cx + 30 * s, base - 118 * s, 8 * s, 6 * s, C("#ff8fab"))
    arc(cx + 24 * s, base - 106 * s, 12 * s, 0.2, 2.4, 4 * s, INK)
    ell(cx - 14 * s, base - 112 * s, 12 * s, 7 * s, C("#ffc9b8"))
    # both paws round a warm cup of her own
    line(cx + 38 * s, base - 70 * s, cx + 66 * s, base - 52 * s, 10 * s, C("#e6d5c3"))
    poly([(cx + 56 * s, base - 84 * s), (cx + 96 * s, base - 84 * s),
          (cx + 90 * s, base - 34 * s), (cx + 62 * s, base - 34 * s)], C("#ffffff"))
    rect(cx + 58 * s, base - 70 * s, 36 * s, 18 * s, C("#d63a2f"))
    ell(cx - 22 * s, base + 2, 20 * s, 7 * s, C("#e6d5c3"))
    ell(cx + 28 * s, base + 2, 20 * s, 7 * s, C("#e6d5c3"))


def cafe():
    # warm wall gradient
    top, bot = C("#f9e7c8"), C("#eebd8a")
    for y in range(0, 812):
        t = y / 812
        col = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        rect(0, y, 1024, 1.05, col)
    # floor planks
    rect(0, 812, 1024, 212, C("#a9703f"))
    for y in range(812, 1024, 42):
        rect(0, y, 1024, 5, C("#8a5527"))
    for x in range(60, 1024, 170):
        rect(x, 812, 5, 212, C("#96602f"))
    rect(0, 800, 1024, 14, C("#7a4a26"))
    # window with snowy night, top left
    rrect(36, 56, 252, 300, 18, C("#7a4a26"))
    rrect(52, 72, 220, 268, 12, C("#274b73"))
    circ(222, 128, 30, C("#ffeeb8"))
    circ(210, 120, 26, C("#274b73"))
    seed = 7
    for _ in range(90):
        seed = (seed * 1103515245 + 12345) % 2147483648
        sx = 60 + seed % 204
        seed = (seed * 1103515245 + 12345) % 2147483648
        sy = 80 + seed % 220
        circ(sx, sy, 3.2, C("#ffffff"))
    ell(112, 332, 84, 26, C("#eaf4fb"))
    ell(216, 338, 72, 22, C("#ffffff"))
    rect(154, 72, 10, 268, C("#7a4a26"))
    rect(52, 198, 220, 10, C("#7a4a26"))
    # string lights
    for i in range(13):
        x = 330 + i * 56
        y = 44 + int(26 * math.sin(i * 0.9))
        if i:
            px = 330 + (i - 1) * 56
            py = 44 + int(26 * math.sin((i - 1) * 0.9))
            line(px, py, x, y, 4, INK)
        circ(x, y + 14, 11, C("#ffd34d") if i % 2 else C("#ff8a5c"))
        circ(x - 3, y + 10, 3.5, C("#fff3c4"))
    # NOW SERVING 42 board, centre top
    line(430, 0, 430, 92, 5, INK)
    line(640, 0, 640, 92, 5, INK)
    rrect(356, 88, 362, 118, 16, INK)
    rrect(366, 98, 342, 98, 12, C("#2e4a3f"))
    text("NOW SERVING", 537, 108, 34, C("#ffe9a8"))
    text("42", 537, 150, 46, C("#ffffff"))
    # menu board over the counter
    rrect(742, 92, 262, 238, 14, INK)
    rrect(752, 102, 242, 218, 10, C("#3a2a20"))
    text("HOT", 873, 118, 46, C("#ffb35c"))
    text("COFFEE", 873, 170, 42, C("#ffffff"))
    text("EXTRA HOT!", 873, 222, 30, C("#ff8a5c"))
    # little cup glyph on the menu
    poly([(846, 282), (900, 282), (892, 308), (854, 308)], C("#ffffff"))
    rect(862, 292, 22, 8, C("#d63a2f"))
    # queue rope on posts, behind the line
    for px in (70, 300):
        rect(px - 6, 742, 12, 150, C("#7a4a26"))
        circ(px, 736, 14, C("#c9962e"))
        ell(px, 896, 34, 9, C("#5e3a1c"))
    for i in range(41):
        t = i / 40
        x = 70 + 230 * t
        y = 748 + 34 * math.sin(math.pi * t)
        circ(x, y, 7, C("#c22f24"))


def counter_and_barista():
    # barista cat behind the counter
    ell(884, 560, 86, 96, C("#f0a35e"))
    poly([(818, 492), (806, 424), (866, 466)], C("#f0a35e"))
    poly([(950, 492), (962, 424), (902, 466)], C("#f0a35e"))
    poly([(826, 478), (820, 442), (852, 466)], C("#ffb3c2"))
    poly([(942, 478), (948, 442), (916, 466)], C("#ffb3c2"))
    circ(884, 516, 74, C("#f6b878"))
    ell(884, 548, 40, 30, C("#ffe3c2"))
    circ(852, 508, 9, INK)
    circ(916, 508, 9, INK)
    circ(855, 505, 3, C("#ffffff"))
    circ(919, 505, 3, C("#ffffff"))
    poly([(876, 532), (892, 532), (884, 542)], C("#e2607a"))
    arc(884, 540, 20, 0.25, math.pi - 0.25, 6, INK)
    for sx, sy in ((806, 528), (806, 548), (962, 528), (962, 548)):
        line(sx, sy, sx + (34 if sx < 884 else -34), sy + 6, 4, INK)
    # apron
    poly([(824, 600), (944, 600), (962, 760), (806, 760)], C("#2e8b8b"))
    rect(824, 600, 120, 16, C("#25706f"))
    # arm reaching left, offering the cup
    line(820, 640, 716, 596, 34, C("#f0a35e"))
    circ(712, 594, 24, C("#f6b878"))
    # counter
    poly([(700, 648), (1024, 648), (1024, 700), (700, 700)], C("#5e3a1c"))
    rect(700, 640, 324, 18, C("#8a5527"))
    rect(716, 700, 308, 216, C("#7a4a26"))
    for px in (748, 848, 948):
        rrect(px, 728, 72, 150, 10, C("#96602f"))
    rect(700, 916, 324, 14, C("#5e3a1c"))
    # pastry dome + cups stack on the counter
    ell(968, 640, 52, 40, C("#cfe8f2"))
    ell(968, 642, 38, 24, C("#e8a04c"))
    circ(968, 622, 9, C("#d63a2f"))
    rect(912, 640, 112, 8, C("#5e3a1c"))
    for i in range(3):
        poly([(742 + i * 4, 640 - i * 26), (786 + i * 4, 640 - i * 26),
              (780 + i * 4, 614 - i * 26), (748 + i * 4, 614 - i * 26)], C("#ffffff"))
    # the steaming cup, mid-handover above the counter edge
    poly([(648, 548), (726, 548), (714, 640), (660, 640)], INK)
    poly([(656, 556), (718, 556), (708, 632), (666, 632)], C("#ffffff"))
    poly([(652, 586), (722, 586), (716, 626), (658, 626)], C("#d63a2f"))
    text("HOT", 687, 592, 30, C("#ffffff"))
    rrect(642, 536, 90, 20, 9, C("#3a2a20"))
    # steam curls rising into a heart
    for ox in (-22, 0, 22):
        pts = [(687 + ox + 14 * math.sin(t * 2.6), 528 - t * 92)
               for t in (i / 24 for i in range(25))]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            line(x1, y1, x2, y2, 9, C("#ffffff"))
    circ(672, 416, 17, C("#ff8fab"))
    circ(702, 416, 17, C("#ff8fab"))
    poly([(656, 424), (718, 424), (687, 466)], C("#ff8fab"))


def iced_sign():
    # the ignored escape hatch, small at far left
    line(98, 610, 98, 514, 8, C("#7a4a26"))
    rrect(18, 420, 160, 96, 10, INK)
    rrect(26, 428, 144, 80, 8, C("#dceef7"))
    text("ICED", 98, 436, 34, C("#2b6cb0"))
    text("NO WAIT", 98, 472, 26, C("#2b6cb0"))


def render():
    cafe()
    bunny(104, 884, 0.92)
    penguin(232, 900, 1.0)
    counter_and_barista()
    snowman()
    iced_sign()


def write_png(path):
    raw = bytearray()
    for y in range(1024):
        raw.append(0)
        for x in range(1024):
            i00 = ((2 * y) * W + 2 * x) * 3
            i01 = i00 + 3
            i10 = i00 + W * 3
            i11 = i10 + 3
            for ch in range(3):
                raw.append((buf[i00 + ch] + buf[i01 + ch] +
                            buf[i10 + ch] + buf[i11 + ch] + 2) // 4)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    render()
    out = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out, exist_ok=True)
    write_png(os.path.join(out, "entry.png"))


if __name__ == "__main__":
    main()
