#!/usr/bin/env python3
"""Night Shift Operator: retro-futuristic mission patch.

Draws one 1024x1024 PNG patch using only the Python standard library.
The scene is rasterised at twice final size and box-downsampled, which
gives clean anti-aliased edges without any imaging library.
Output: /output/entry.png (override with the OUTPUT_PATH env var).
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor
W = SIZE * SS        # working canvas width/height

# --- palette: mid-century screen-print inks on midnight navy -------------
BG = (13, 21, 38)        # near-black blue ground
NAVY = (18, 40, 75)      # patch field
DEEP = (11, 27, 51)      # robot silhouette
CREAM = (246, 235, 203)  # moon / lettering ring
ORANGE = (240, 100, 35)  # signal orange
RUST = (190, 66, 28)     # shaded orange
TEAL = (38, 150, 140)    # retro teal
TEAL_DARK = (20, 88, 107)
AMBER = (255, 197, 61)   # glowing eyes / beacon
VISOR = (23, 63, 95)
CRATER = (231, 211, 166)  # pale tan for moon craters

canvas = bytearray(bytes(BG) * (W * W))


def _span(y, x0, x1, color):
    """Fill one horizontal run on the supersampled canvas."""
    if y < 0 or y >= W:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    start = (y * W + x0) * 3
    canvas[start:start + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)


def fill_circle(cx, cy, r, color):
    cx, cy, r = cx * SS, cy * SS, r * SS
    y0, y1 = int(cy - r), int(cy + r)
    for y in range(y0, y1 + 1):
        dy = y - cy
        half = math.sqrt(max(0.0, r * r - dy * dy))
        _span(y, int(cx - half), int(cx + half), color)


def fill_ellipse(cx, cy, rx, ry, color):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    for y in range(int(cy - ry), int(cy + ry) + 1):
        t = (y - cy) / ry
        half = rx * math.sqrt(max(0.0, 1.0 - t * t))
        _span(y, int(cx - half), int(cx + half), color)


def fill_rect(x0, y0, x1, y1, color):
    for y in range(int(y0 * SS), int(y1 * SS) + 1):
        _span(y, int(x0 * SS), int(x1 * SS), color)


def fill_rounded_rect(x0, y0, x1, y1, r, color):
    fill_rect(x0 + r, y0, x1 - r, y1, color)
    fill_rect(x0, y0 + r, x1, y1 - r, color)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        fill_circle(cx, cy, r, color)


def fill_polygon(points, color):
    """Scanline polygon fill; points are (x, y) in final-image units."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        for i in range(len(pts)):
            x_a, y_a = pts[i]
            x_b, y_b = pts[(i + 1) % len(pts)]
            if (y_a <= y < y_b) or (y_b <= y < y_a):
                nodes.append(x_a + (y - y_a) * (x_b - x_a) / (y_b - y_a))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _span(y, int(nodes[i]), int(nodes[i + 1]), color)


def thick_line(p0, p1, width, color):
    """A line with round caps, stamped from small discs."""
    dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    steps = max(1, int(dist / max(1.0, width * 0.4)))
    for i in range(steps + 1):
        t = i / steps
        fill_circle(p0[0] + (p1[0] - p0[0]) * t,
                    p0[1] + (p1[1] - p0[1]) * t, width / 2, color)


def thick_polyline(points, width, color, close=False):
    seq = list(points) + ([points[0]] if close else [])
    for a, b in zip(seq, seq[1:]):
        thick_line(a, b, width, color)


def arc_points(cx, cy, rx, ry, start_deg, end_deg, tilt_deg=0.0, n=90):
    tilt = math.radians(tilt_deg)
    pts = []
    for i in range(n + 1):
        a = math.radians(start_deg + (end_deg - start_deg) * i / n)
        x, y = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + x * math.cos(tilt) - y * math.sin(tilt),
                    cy + x * math.sin(tilt) + y * math.cos(tilt)))
    return pts


def star(cx, cy, r, color, inner=0.45):
    pts = []
    for i in range(10):
        rad = r if i % 2 == 0 else r * inner
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    fill_polygon(pts, color)


def sparkle(cx, cy, r, color):
    """Four-point retro sparkle."""
    pts = [(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
           (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
           (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
           (cx - r * 0.22, cy - r * 0.22)]
    fill_polygon(pts, color)


# --- stroke lettering -----------------------------------------------------
# Glyphs on a 4-wide, 6-tall grid (y up), drawn as thick polylines so the
# lettering stays crisp and correctly spelled at patch size.
GLYPHS = {
    "A": [[(0, 0), (2, 6), (4, 0)], [(0.9, 2.2), (3.1, 2.2)]],
    "D": [[(0, 0), (0, 6), (2.4, 6), (4, 4.4), (4, 1.6), (2.4, 0), (0, 0)]],
    "E": [[(4, 6), (0, 6), (0, 0), (4, 0)], [(0, 3), (3, 3)]],
    "F": [[(4, 6), (0, 6), (0, 0)], [(0, 3.2), (3, 3.2)]],
    "G": [[(4, 5), (2.8, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3.2, 0),
           (4, 1), (4, 2.6), (2.4, 2.6)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "I": [[(0.6, 6), (3.4, 6)], [(2, 6), (2, 0)], [(0.6, 0), (3.4, 0)]],
    "M": [[(0, 0), (0, 6), (2, 3.4), (4, 6), (4, 0)]],
    "N": [[(0, 0), (0, 6), (4, 0), (4, 6)]],
    "O": [[(1, 6), (3, 6), (4, 5), (4, 1), (3, 0), (1, 0), (0, 1),
           (0, 5), (1, 6)]],
    "P": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 3.8), (3, 3), (0, 3)]],
    "R": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 3.8), (3, 3), (0, 3)],
          [(2.2, 3), (4, 0)]],
    "S": [[(4, 5.2), (3, 6), (1, 6), (0, 5), (0, 3.9), (1, 3), (3, 3),
           (4, 2.1), (4, 1), (3, 0), (1, 0), (0, 0.8)]],
    "T": [[(0, 6), (4, 6)], [(2, 6), (2, 0)]],
    "U": [[(0, 6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 6)]],
    "Y": [[(0, 6), (2, 3), (4, 6)], [(2, 3), (2, 0)]],
    " ": [],
}


def _draw_glyph(ch, place, height, color, stroke):
    """place(gx, gy) maps glyph-grid coords to canvas coords."""
    unit = height / 6.0
    for seg in GLYPHS[ch]:
        pts = [place(gx * unit * 0.85, gy * unit) for gx, gy in seg]
        thick_polyline(pts, stroke, color)


def text_straight(text, cx, cy, height, color, stroke):
    unit = height / 6.0
    advance = 4.55 * unit
    total = advance * len(text) - (advance - 3.4 * unit)
    left = cx - total / 2
    baseline = cy + height / 2
    for i, ch in enumerate(text):
        ox = left + i * advance
        _draw_glyph(ch, lambda x, y, ox=ox: (ox + x, baseline - y),
                    height, color, stroke)


def text_arc(text, cx, cy, radius, centre_deg, height, color, stroke,
             bottom=False):
    """Lettering along the patch ring. On the bottom arc the tops of the
    letters point toward the centre, as on a sewn mission patch."""
    unit = height / 6.0
    advance = 4.85 * unit
    step = advance / radius  # radians per character
    glyph_w = 3.4 * unit
    for i, ch in enumerate(text):
        offset = (i - (len(text) - 1) / 2) * step
        theta = math.radians(centre_deg) + (-offset if bottom else offset)
        radial = (math.cos(theta), math.sin(theta))
        if bottom:
            tangent = (math.sin(theta), -math.cos(theta))  # reading dir.
            up = (-radial[0], -radial[1])
        else:
            tangent = (-math.sin(theta), math.cos(theta))
            up = radial
        centre = (cx + radial[0] * radius, cy + radial[1] * radius)

        def place(x, y, centre=centre, tangent=tangent, up=up):
            lx, ly = x - glyph_w / 2, y - height / 2
            return (centre[0] + tangent[0] * lx + up[0] * ly,
                    centre[1] + tangent[1] * lx + up[1] * ly)

        _draw_glyph(ch, place, height, color, stroke)


# --- the patch ------------------------------------------------------------
def draw_patch():
    cx = cy = SIZE / 2

    # Sewn edge: orange rim, navy pinstripe, cream lettering ring.
    fill_circle(cx, cy, 480, ORANGE)
    fill_circle(cx, cy, 462, NAVY)
    fill_circle(cx, cy, 456, CREAM)
    # Midnight field with a thin orange keyline.
    fill_circle(cx, cy, 383, ORANGE)
    fill_circle(cx, cy, 375, NAVY)

    # Stars and sparkles in the night field.
    for x, y, r in ((238, 318, 17), (792, 300, 14), (262, 566, 12),
                    (786, 566, 16), (330, 218, 11), (706, 214, 12)):
        sparkle(x, y, r, CREAM)
    for x, y in ((200, 440), (824, 438), (300, 668), (728, 668),
                 (452, 196), (586, 192), (214, 660), (812, 652)):
        fill_circle(x, y, 5, AMBER)

    # The big cream moon the operator is silhouetted against.
    fill_circle(cx, 458, 228, CREAM)
    # Pale craters on the moon limbs left visible beside the helmet,
    # so the disc reads as a moon rather than a plain halo.
    for crater_x, crater_y, crater_r in ((332, 372, 17), (356, 428, 10),
                                         (692, 398, 13), (668, 330, 9)):
        fill_circle(crater_x, crater_y, crater_r, CRATER)
        thick_polyline(
            arc_points(crater_x, crater_y, crater_r, crater_r,
                       35, 215, n=28), 4, CRATER)
    # Screen-print stripe cuts across the moon's lower limb.
    for y, h in ((596, 10), (628, 14), (664, 18)):
        fill_rect(300, y, 724, y + h, NAVY)

    # Tilted orbit swoosh with a small satellite moon on it.
    orbit = arc_points(cx, 482, 332, 118, 0, 360, tilt_deg=-16, n=160)
    thick_polyline(orbit, 13, ORANGE, close=True)
    sat = arc_points(cx, 482, 332, 118, -38, -38, tilt_deg=-16, n=1)[0]
    fill_circle(sat[0], sat[1], 27, TEAL)
    thick_polyline(arc_points(sat[0], sat[1], 27, 27, 0, 360, n=48),
                   6, CREAM, close=True)
    fill_circle(sat[0] - 8, sat[1] - 7, 6, CREAM)

    # Torso: teal flight jacket, orange collar, cream chest panel.
    fill_polygon([(348, 800), (386, 662), (450, 628), (574, 628),
                   (638, 662), (676, 800)], TEAL_DARK)
    fill_polygon([(450, 628), (512, 700), (574, 628), (540, 622),
                  (512, 656), (484, 622)], ORANGE)
    fill_rounded_rect(458, 706, 566, 762, 14, CREAM)
    for i, col in enumerate((ORANGE, TEAL, AMBER)):
        fill_circle(486 + i * 26, 734, 9, col)
    # Orange shoulder stripes: the operator's uniform rank marks.
    thick_line((398, 676), (436, 652), 10, ORANGE)
    thick_line((626, 676), (588, 652), 10, ORANGE)

    # Antenna with an amber beacon, rising into the navy sky. A thin
    # halo ring around the beacon sells it as a lit signal lamp.
    thick_polyline(arc_points(512, 204, 40, 40, 0, 360, n=64),
                   5, AMBER, close=True)
    thick_line((512, 306), (512, 222), 11, ORANGE)
    fill_circle(512, 204, 27, ORANGE)
    fill_circle(512, 204, 17, AMBER)
    fill_circle(505, 197, 6, CREAM)

    # Headset ear cups behind the helmet silhouette.
    fill_rounded_rect(308, 462, 380, 574, 24, ORANGE)
    fill_rounded_rect(644, 462, 716, 574, 24, ORANGE)
    fill_rounded_rect(326, 486, 358, 550, 14, RUST)
    fill_rounded_rect(666, 486, 698, 550, 14, RUST)

    # Helmet: domed navy silhouette with a cream keyline.
    dome = arc_points(cx, 442, 152, 142, 180, 360, n=72)
    chin = arc_points(cx, 584, 152, 52, 0, 180, n=48)
    fill_polygon(dome + chin, DEEP)
    thick_polyline(dome + chin, 9, CREAM, close=True)

    # Visor with a diagonal screen-print shine.
    fill_rounded_rect(404, 424, 620, 546, 56, VISOR)
    fill_polygon([(448, 546), (540, 424), (592, 424), (500, 546)], TEAL)
    # Re-outline the visor so the shine stays inside it: four corner
    # arcs joined as one closed rounded-rectangle path.
    outline = []
    for ccx, ccy, a0 in ((564, 480, 270), (564, 490, 0),
                         (460, 490, 90), (460, 480, 180)):
        outline += arc_points(ccx, ccy, 56, 56, a0, a0 + 90, n=24)
    thick_polyline(outline, 8, CREAM, close=True)

    # Two glowing amber eyes and a small smile grille.
    for ex in (456, 568):
        fill_circle(ex, 484, 24, AMBER)
        fill_circle(ex, 484, 11, DEEP)
        fill_circle(ex - 7, 476, 5, CREAM)
    smile = arc_points(512, 540, 46, 34, 25, 155, n=40)
    thick_polyline(smile, 9, CREAM)
    fill_circle(424, 566, 9, ORANGE)
    fill_circle(600, 566, 9, ORANGE)

    # Headset microphone boom curving in from the right ear cup.
    boom = arc_points(620, 556, 92, 64, -18, 96, n=48)
    thick_polyline(boom, 10, ORANGE)
    fill_circle(boom[-1][0], boom[-1][1], 13, ORANGE)

    # Ribbon banner across the base of the field.
    fill_polygon([(300, 782), (352, 782), (352, 838), (300, 838),
                   (322, 810)], RUST)
    fill_polygon([(724, 782), (672, 782), (672, 838), (724, 838),
                   (702, 810)], RUST)
    fill_rounded_rect(340, 758, 684, 828, 12, ORANGE)
    text_straight("AI ON DUTY", 512, 793, 46, CREAM, 8.5)

    # Re-draw the lettering ring over anything that spilled past the
    # field, so the patch edge stays a clean circle.
    # Snapshot the finished field, repaint the ring over any spill,
    # then restore the field disc from the snapshot.
    ring = bytearray(canvas)
    fill_circle(cx, cy, 480, ORANGE)
    fill_circle(cx, cy, 462, NAVY)
    fill_circle(cx, cy, 456, CREAM)
    # restore inner disc from the snapshot
    r_in = int(383 * SS)
    c = int(cx * SS)
    for y in range(c - r_in, c + r_in + 1):
        dy = y - c
        half = int(math.sqrt(max(0, r_in * r_in - dy * dy)))
        start = (y * W + c - half) * 3
        canvas[start:start + (2 * half + 1) * 3] = \
            ring[start:start + (2 * half + 1) * 3]

    # Dashed stitching around the sewn rim.
    for start in range(0, 360, 7):
        pts = arc_points(cx, cy, 471, 471, start, start + 3.4, n=6)
        thick_polyline(pts, 5, CREAM)

    # Ring lettering and side stars.
    text_arc("NIGHT SHIFT", cx, cy, 418, -90, 54, NAVY, 10)
    text_arc("OPERATOR", cx, cy, 418, 90, 54, NAVY, 10, bottom=True)
    star(cx - 418, cy, 25, ORANGE)
    star(cx + 418, cy, 25, ORANGE)


def downsample():
    """Box-average the 2x canvas down to SIZE x SIZE RGB bytes."""
    out = bytearray(SIZE * SIZE * 3)
    src = canvas
    for y in range(SIZE):
        row0 = (2 * y) * W * 3
        row1 = row0 + W * 3
        dst = y * SIZE * 3
        for x in range(SIZE):
            s = row0 + x * 6
            t = row1 + x * 6
            d = dst + x * 3
            out[d] = (src[s] + src[s + 3] + src[t] + src[t + 3] + 2) >> 2
            out[d + 1] = (src[s + 1] + src[s + 4] + src[t + 1] +
                          src[t + 4] + 2) >> 2
            out[d + 2] = (src[s + 2] + src[s + 5] + src[t + 2] +
                          src[t + 5] + 2) >> 2
    return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + rgb[y * SIZE * 3:(y + 1) * SIZE * 3]
                   for y in range(SIZE))
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    draw_patch()
    rgb = downsample()
    path = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        write_png(path, rgb)
    except OSError:
        write_png("entry.png", rgb)


if __name__ == "__main__":
    main()
