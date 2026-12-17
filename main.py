#!/usr/bin/env python3
"""A tiny flour-dusted kitchen robot proudly holding up a lopsided sourdough.

Pure-stdlib procedural illustration. Drawn at 2x with scanline fills, then
box-downscaled for antialiasing, and written as a 1024x1024 PNG.
Deterministic: no randomness, no clock, no network.
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
W = H = 1024
CW = W * SS            # canvas size


def C(hexstr):
    h = hexstr.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# palette
INK      = C('#4a2c1a')   # warm brown outline
WALL_TOP = C('#fbe3bb')
WALL_BOT = C('#f3bd85')
HALO     = C('#fff3d6')
TILE     = C('#eaa873')
COUNTER  = C('#9c5a33')
COUNTER_D= C('#7c4223')
WOOD_L   = C('#b97747')
CREAM    = C('#fff6e8')   # robot enamel
CREAM_SH = C('#f0dcc0')
TEAL     = C('#2fa8a0')   # robot body
TEAL_D   = C('#1f7d78')
TEAL_L   = C('#63c9bf')
ORANGE   = C('#f2762e')
RED      = C('#d94f3d')
DARK     = C('#33302e')
PINK     = C('#f7a08b')
CRUST_D  = C('#a85a1e')
CRUST    = C('#cf7f2e')
CRUST_L  = C('#eda64e')
CRUMB    = C('#f7dcab')   # score slash / floury top
FLOUR    = C('#ffffff')
GOLD     = C('#f4b942')
SACK     = C('#e8d3ae')
SACK_D   = C('#c9ab7c')


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CW * 3)

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= CW:
            return
        x0 = max(0, x0); x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(col) * n

    def _span_alpha(self, y, x0, x1, col, a):
        if y < 0 or y >= CW:
            return
        x0 = max(0, x0); x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        ia = 255 - a
        base = (y * CW + x0) * 3
        px = self.px
        r, g, b = col
        for k in range(x1 - x0 + 1):
            i = base + k * 3
            px[i]     = (r * a + px[i] * ia) // 255
            px[i + 1] = (g * a + px[i + 1] * ia) // 255
            px[i + 2] = (b * a + px[i + 2] * ia) // 255

    def rect(self, x, y, w, h, col):
        x0, x1 = int(x * SS), int((x + w) * SS) - 1
        for yy in range(int(y * SS), int((y + h) * SS)):
            self._span(yy, x0, x1, col)

    def vgradient(self, y0, y1, top, bot):
        for yy in range(int(y0 * SS), int(y1 * SS)):
            t = (yy / SS - y0) / max(1.0, (y1 - y0))
            col = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self._span(yy, 0, CW - 1, col)

    def ellipse(self, cx, cy, rx, ry, col, alpha=None):
        y0 = int((cy - ry) * SS); y1 = int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            x0 = int((cx - dx) * SS); x1 = int((cx + dx) * SS)
            if alpha is None:
                self._span(yy, x0, x1, col)
            else:
                self._span_alpha(yy, x0, x1, col, alpha)

    def polygon(self, pts, col, alpha=None):
        ys = [p[1] for p in pts]
        y0 = int(min(ys) * SS); y1 = int(max(ys) * SS)
        n = len(pts)
        for yy in range(y0, y1 + 1):
            y = yy / SS
            xs = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                    xs.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                x0 = int(xs[i] * SS); x1 = int(xs[i + 1] * SS)
                if alpha is None:
                    self._span(yy, x0, x1, col)
                else:
                    self._span_alpha(yy, x0, x1, col, alpha)

    def rrect(self, x, y, w, h, r, col):
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.ellipse(cx, cy, r, r, col)

    def capsule(self, x1, y1, x2, y2, r, col):
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * r, dx / ln * r
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
        self.ellipse(x1, y1, r, r, col)
        self.ellipse(x2, y2, r, r, col)

    def arc(self, cx, cy, rx, ry, a0, a1, r, col, steps=60):
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.ellipse(cx + rx * math.cos(a), cy + ry * math.sin(a), r, r, col)

    def curve(self, pts, r, col, steps=90):
        """Thick polyline through Catmull-Rom-ish sampled points (pts list)."""
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], r, col)


def bezier(p0, p1, p2, p3, steps=28):
    out = []
    for i in range(steps):
        t = i / steps
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        out.append((x, y))
    return out


def blob(segments):
    pts = []
    for s in segments:
        pts.extend(bezier(*s))
    return pts


def scaled(pts, cx, cy, k):
    return [(cx + (x - cx) * k, cy + (y - cy) * k) for x, y in pts]


def star(cv, cx, cy, r, col):
    pts = []
    for i in range(8):
        a = math.pi / 4 * i - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.34
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    cv.polygon(pts, col)


def draw():
    cv = Canvas()

    # ---------- kitchen backdrop ----------
    cv.vgradient(0, 862, WALL_TOP, WALL_BOT)
    # halo arch behind the hero
    cv.ellipse(512, 500, 430, 470, HALO, alpha=110)
    cv.ellipse(512, 500, 355, 395, HALO, alpha=90)
    # backsplash tile lines
    for y in range(640, 862, 56):
        cv.rect(0, y, 1024, 4, TILE)
    for x in range(64, 1024, 128):
        cv.rect(x, 640, 4, 222, TILE)
    # counter
    cv.rect(0, 862, 1024, 162, COUNTER)
    cv.rect(0, 862, 1024, 16, WOOD_L)
    cv.rect(0, 878, 1024, 6, COUNTER_D)
    for x in (150, 420, 700, 920):           # wood grain hints
        cv.capsule(x, 940, x + 130, 936, 4, COUNTER_D)
        cv.capsule(x + 40, 982, x + 180, 986, 4, COUNTER_D)

    # hanging utensils, faint, top corners (kept clear of the loaf)
    for x, kind in ((86, 'ladle'), (150, 'whisk'), (938, 'ladle'), (874, 'spatula')):
        cv.capsule(x, 40, x, 150, 6, C('#c98d5a'))
        if kind == 'ladle':
            cv.ellipse(x, 182, 30, 36, C('#c98d5a'))
            cv.ellipse(x, 178, 21, 27, C('#e0aa76'))
        elif kind == 'whisk':
            cv.ellipse(x, 190, 24, 42, C('#c98d5a'))
            cv.ellipse(x, 186, 15, 32, C('#e0aa76'))
        else:
            cv.rrect(x - 26, 150, 52, 66, 12, C('#c98d5a'))

    # ---------- floor shadow ----------
    cv.ellipse(512, 884, 255, 34, C('#5e3418'), alpha=120)

    # ---------- props on the counter ----------
    # flour sack (left)
    sack = blob([
        ((118, 862), (104, 800), (112, 748), (140, 724)),
        ((140, 724), (168, 706), (214, 706), (238, 728)),
        ((238, 728), (258, 756), (262, 812), (254, 862)),
        ((254, 862), (210, 874), (160, 874), (118, 862)),
    ])
    cv.polygon(scaled(sack, 186, 790, 1.045), INK)
    cv.polygon(sack, SACK)
    cv.ellipse(188, 726, 52, 20, FLOUR)                 # flour heaped on top
    cv.ellipse(188, 720, 34, 15, C('#f2e8d8'))
    cv.rrect(146, 776, 84, 52, 10, SACK_D)              # label
    cv.capsule(188, 786, 188, 820, 4, C('#8a6a3e'))     # wheat stalk
    for i, dy in enumerate((0, 12, 24)):
        cv.capsule(188, 792 + dy, 172, 782 + dy, 4, C('#8a6a3e'))
        cv.capsule(188, 792 + dy, 204, 782 + dy, 4, C('#8a6a3e'))
    cv.ellipse(120, 866, 46, 12, FLOUR, alpha=200)      # spilled flour
    cv.ellipse(268, 868, 34, 10, FLOUR, alpha=170)

    # rolling pin + eggs (right)
    cv.capsule(830, 832, 962, 794, 27, INK)
    cv.capsule(830, 832, 962, 794, 21, C('#e3b57e'))
    cv.capsule(796, 842, 836, 831, 11, INK)
    cv.capsule(796, 842, 836, 831, 7, C('#b97747'))
    cv.capsule(952, 798, 990, 787, 11, INK)
    cv.capsule(952, 798, 990, 787, 7, C('#b97747'))
    cv.ellipse(884, 852, 52, 14, FLOUR, alpha=150)
    for ex, ey in ((706, 838), (746, 848)):
        cv.ellipse(ex, ey, 23, 29, INK)
        cv.ellipse(ex, ey, 19, 25, C('#fdf3e3'))
        cv.ellipse(ex - 6, ey - 9, 6, 9, FLOUR)

    # ---------- robot arms (behind loaf) ----------
    # left arm: shoulder -> elbow out -> hand under loaf
    for (x1, y1, x2, y2) in ((402, 756, 306, 640), (306, 640, 322, 486)):
        cv.capsule(x1, y1, x2, y2, 27, INK)
    for (x1, y1, x2, y2) in ((402, 756, 306, 640), (306, 640, 322, 486)):
        cv.capsule(x1, y1, x2, y2, 20, TEAL)
    cv.ellipse(306, 640, 27, 27, INK); cv.ellipse(306, 640, 20, 20, TEAL_D)
    # right arm
    for (x1, y1, x2, y2) in ((622, 756, 720, 636), (720, 636, 706, 492)):
        cv.capsule(x1, y1, x2, y2, 27, INK)
    for (x1, y1, x2, y2) in ((622, 756, 720, 636), (720, 636, 706, 492)):
        cv.capsule(x1, y1, x2, y2, 20, TEAL)
    cv.ellipse(720, 636, 27, 27, INK); cv.ellipse(720, 636, 20, 20, TEAL_D)
    # flour smears on arms
    cv.ellipse(330, 580, 20, 30, FLOUR, alpha=190)
    cv.ellipse(712, 566, 18, 28, FLOUR, alpha=190)

    # ---------- legs & shoes ----------
    cv.capsule(462, 822, 452, 866, 24, INK)
    cv.capsule(462, 822, 452, 866, 17, TEAL_D)
    cv.capsule(562, 822, 574, 866, 24, INK)
    cv.capsule(562, 822, 574, 866, 17, TEAL_D)
    for sx in (452, 574):                                # big proud shoes
        shoe = blob([
            ((sx - 52, 886), (sx - 56, 862), (sx - 34, 850), (sx - 6, 852)),
            ((sx - 6, 852), (sx + 34, 854), (sx + 56, 866), (sx + 54, 886)),
            ((sx + 54, 886), (sx + 20, 892), (sx - 24, 892), (sx - 52, 886)),
        ])
        cv.polygon(scaled(shoe, sx, 872, 1.07), INK)
        cv.polygon(shoe, RED)
        cv.ellipse(sx - 18, 864, 20, 8, C('#f0856f'))

    # ---------- body ----------
    body = blob([
        ((404, 730), (392, 790), (404, 838), (440, 852)),
        ((440, 852), (490, 864), (540, 864), (586, 852)),
        ((586, 852), (622, 838), (632, 788), (620, 730)),
        ((620, 730), (560, 706), (462, 706), (404, 730)),
    ])
    cv.polygon(scaled(body, 512, 784, 1.045), INK)
    cv.polygon(body, TEAL)
    cv.polygon(scaled(body, 512, 784, 0.9), TEAL_L, alpha=70)
    # apron
    apron = blob([
        ((452, 742), (446, 792), (452, 830), (478, 842)),
        ((478, 842), (512, 848), (546, 842), (570, 830)),
        ((570, 830), (578, 790), (572, 742), (540, 732)),
        ((540, 732), (512, 728), (482, 732), (452, 742)),
    ])
    cv.polygon(apron, CREAM)
    cv.ellipse(512, 782, 30, 30, INK)                    # heart lamp
    cv.ellipse(512, 782, 24, 24, C('#ffe9a8'))
    heart = []
    for i in range(60):
        t = 2 * math.pi * i / 60
        hx = 16 * math.sin(t) ** 3
        hy = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        heart.append((512 + hx * 0.92, 784 - hy * 0.92))
    cv.polygon(heart, RED)
    cv.ellipse(462, 812, 26, 16, FLOUR, alpha=200)       # flour on apron
    cv.ellipse(560, 756, 20, 13, FLOUR, alpha=180)
    # shoulder joints
    for sx in (402, 622):
        cv.ellipse(sx, 756, 34, 34, INK)
        cv.ellipse(sx, 756, 27, 27, ORANGE)
        cv.ellipse(sx - 8, 746, 9, 9, C('#ffb37e'))

    # ---------- head ----------
    # ear knobs
    for ex in (356, 668):
        cv.ellipse(ex, 648, 30, 38, INK)
        cv.ellipse(ex, 648, 23, 31, ORANGE)
        cv.ellipse(ex, 648, 11, 16, C('#c2541f'))
    # neck
    cv.rect(486, 712, 52, 30, INK)
    cv.rect(492, 712, 40, 30, C('#b9c4c2'))
    # dome head
    cv.rrect(368, 528, 288, 204, 92, INK)
    cv.rrect(376, 536, 272, 188, 86, CREAM)
    cv.ellipse(512, 566, 120, 34, FLOUR, alpha=120)      # top sheen / flour
    # face screen inset
    cv.rrect(402, 566, 220, 140, 62, C('#f7e3c8'))
    # eyes looking UP at the loaf, wide and earnest
    for ex in (462, 562):
        cv.ellipse(ex, 626, 34, 42, INK)
        cv.ellipse(ex, 626, 29, 37, FLOUR)
        cv.ellipse(ex, 606, 17, 21, DARK)                # pupil high = looking up
        cv.ellipse(ex - 6, 597, 6, 8, FLOUR)
        cv.ellipse(ex + 7, 614, 3.5, 4.5, FLOUR)
    # raised brows
    cv.arc(462, 578, 34, 20, math.pi * 1.12, math.pi * 1.88, 7, INK, steps=36)
    cv.arc(562, 578, 34, 20, math.pi * 1.12, math.pi * 1.88, 7, INK, steps=36)
    # cheeks (one floury)
    cv.ellipse(424, 668, 24, 15, PINK, alpha=200)
    cv.ellipse(600, 668, 24, 15, PINK, alpha=200)
    cv.ellipse(604, 660, 20, 13, FLOUR, alpha=210)       # flour on cheek
    # open proud smile
    mouth = blob([
        ((478, 672), (492, 700), (532, 700), (546, 672)),
        ((546, 672), (530, 664), (494, 664), (478, 672)),
    ])
    cv.polygon(mouth, C('#7a3226'))
    cv.ellipse(512, 690, 17, 9, C('#e87a6a'))            # tongue
    cv.arc(512, 668, 36, 26, math.pi * 0.08, math.pi * 0.92, 6, INK, steps=40)
    # flour dusting on head
    cv.ellipse(420, 556, 34, 18, FLOUR, alpha=220)
    cv.ellipse(612, 548, 28, 15, FLOUR, alpha=200)
    cv.ellipse(398, 612, 16, 26, FLOUR, alpha=170)

    # ---------- THE LOPSIDED LOAF (hero) ----------
    loaf = blob([
        # squashed little left end
        ((252, 452), (226, 408), (236, 358), (282, 330)),
        ((282, 330), (322, 304), (376, 300), (420, 314)),
        # sagging middle
        ((420, 302), (466, 320), (500, 318), (540, 282)),
        # enormous proud right dome
        ((540, 282), (592, 196), (688, 158), (764, 196)),
        ((764, 196), (842, 234), (866, 330), (826, 410)),
        ((826, 410), (796, 468), (724, 492), (640, 496)),
        # bottom, sagging under its own weight
        ((640, 496), (520, 522), (380, 508), (300, 482)),
        ((300, 482), (272, 474), (260, 466), (252, 452)),
    ])
    cv.polygon(scaled(loaf, 548, 340, 1.035), INK)
    cv.polygon(loaf, CRUST)
    # darker baked underside
    under = blob([
        ((268, 452), (360, 492), (560, 500), (700, 488)),
        ((700, 488), (780, 478), (820, 436), (826, 410)),
        ((826, 410), (790, 462), (640, 478), (480, 476)),
        ((480, 476), (360, 474), (292, 466), (268, 452)),
    ])
    cv.polygon(under, CRUST_D, alpha=150)
    # golden top light
    cv.ellipse(692, 282, 112, 52, CRUST_L, alpha=140)
    cv.ellipse(336, 352, 66, 34, CRUST_L, alpha=130)
    cv.ellipse(712, 248, 66, 30, C('#f7c877'), alpha=130)
    # droopy ear flap on the big side
    ear = blob([
        ((748, 226), (800, 234), (826, 274), (812, 312)),
        ((812, 312), (788, 292), (764, 262), (748, 226)),
    ])
    cv.polygon(scaled(ear, 790, 268, 1.08), INK)
    cv.polygon(ear, CRUST_D)
    cv.polygon(scaled(ear, 790, 268, 0.78), CRUMB)
    # score slashes (pale crumb opening)
    slash = [(556, 306), (600, 272), (650, 248), (702, 234), (748, 232), (782, 242)]
    cv.curve(slash, 15, INK)
    cv.curve(slash, 10, CRUMB)
    slash2 = [(298, 366), (338, 344), (382, 334), (420, 336)]
    cv.curve(slash2, 12, INK)
    cv.curve(slash2, 8, CRUMB)
    # flour dusting on crust
    for fx, fy, frx, fry, a in ((452, 344, 40, 17, 130), (496, 330, 30, 13, 110),
                                (606, 368, 46, 19, 110), (662, 352, 32, 14, 100),
                                (322, 404, 34, 15, 130), (362, 392, 24, 11, 110),
                                (748, 404, 38, 16, 105), (528, 442, 42, 15, 95),
                                (574, 430, 26, 11, 90), (700, 300, 30, 13, 90)):
        cv.ellipse(fx, fy, frx, fry * 0.72, FLOUR, alpha=int(a * 0.8))
    # a few darker bake freckles
    for fx, fy in ((420, 392), (668, 300), (596, 408), (770, 330), (356, 430)):
        cv.ellipse(fx, fy, 13, 8, CRUST_D, alpha=170)

    # hands gripping the loaf underside (over the crust)
    for hx, hy in ((322, 482), (706, 490)):
        cv.ellipse(hx, hy, 40, 34, INK)
        cv.ellipse(hx, hy, 33, 27, CREAM)
        for f in (-20, 0, 20):                            # fingers curling up
            cv.capsule(hx + f, hy - 6, hx + f, hy - 34, 10, INK)
            cv.capsule(hx + f, hy - 6, hx + f, hy - 34, 7, CREAM)
        cv.ellipse(hx - 12, hy + 8, 16, 10, FLOUR, alpha=210)

    # little chef hat, squished askew under the loaf
    hat = blob([
        ((408, 556), (376, 528), (380, 488), (416, 474)),
        ((416, 474), (424, 446), (466, 438), (488, 460)),
        ((488, 460), (520, 464), (534, 496), (516, 526)),
        ((516, 526), (484, 546), (440, 560), (408, 556)),
    ])
    cv.polygon(scaled(hat, 456, 500, 1.06), INK)
    cv.polygon(hat, FLOUR)
    cv.ellipse(438, 486, 34, 24, C('#f2e8d8'))
    cv.ellipse(486, 494, 26, 20, C('#f2e8d8'))
    cv.capsule(404, 546, 512, 522, 17, INK)
    cv.capsule(404, 546, 512, 522, 12, C('#f7ead2'))

    # ---------- steam, sparkles, flour motes ----------
    for sx, sy, ph in ((420, 240, 0), (640, 128, 1), (790, 160, 2)):
        pts = [(sx + 13 * math.sin(ph + i * 0.6), sy - i * 11) for i in range(6)]
        cv.curve(pts, 5, FLOUR, steps=40)
    for sx, sy, r in ((196, 268, 30), (884, 300, 34), (828, 118, 24),
                      (150, 452, 22), (910, 500, 20)):
        star(cv, sx, sy, r, GOLD)
        star(cv, sx, sy, r * 0.45, C('#ffe9a8'))
    # flour dust in the air (fixed positions, deterministic)
    motes = [(250, 540, 7), (300, 600, 5), (740, 560, 6), (790, 620, 5),
             (210, 640, 5), (820, 430, 6), (180, 360, 6), (880, 400, 5),
             (380, 520, 5), (660, 530, 5), (512, 140, 6), (300, 210, 5)]
    for mx, my, mr in motes:
        cv.ellipse(mx, my, mr, mr, FLOUR, alpha=200)

    return cv


def downscale(cv):
    """2x2 box average: CW x CW -> W x H RGB bytes."""
    src = cv.px
    out = bytearray(W * H * 3)
    stride = CW * 3
    for y in range(H):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * W * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            out[o]     = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3] + 2) // 4
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4] + 2) // 4
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5] + 2) // 4
            o += 3
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    row = W * 3
    for y in range(H):
        raw.append(0)
        raw.extend(rgb[y * row:(y + 1) * row])

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(bytes(raw), 9))
           + chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)


def main():
    out_dir = os.environ.get('MAKEFUN_OUTPUT_DIR', '/output')
    os.makedirs(out_dir, exist_ok=True)
    rgb = downscale(draw())
    write_png(os.path.join(out_dir, 'entry.png'), rgb)


if __name__ == '__main__':
    main()
