"""「재활용 마크」 픽셀아트 쇼츠 – 반전 구간(장면 7~10) 시제품 렌더러.

270x480 픽셀 캔버스에 그린 뒤 4배(최근접) 확대 → 1080x1920, 30fps.
소리는 numpy로 직접 합성한다.

    python3 render.py            # 영상 렌더 (out/twist_prototype.mp4)
    python3 render.py --sheet    # 확인용 컨택트시트만 (out/sheet.png)
"""
import math
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageChops

W, H, SCALE, FPS = 270, 480, 4, 30
OW, OH = W * SCALE, H * SCALE
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def C(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


P = dict(
    black=C("#07070d"), night=C("#121424"), wall=C("#1f2438"), wall2=C("#283048"),
    wall3=C("#343d5c"), floor=C("#161a29"), steel=C("#56607e"), steel2=C("#8c96b4"),
    steel3=C("#3c445e"), belt=C("#17192a"), belt2=C("#2b2f45"),
    green=C("#3ee07a"), green2=C("#1f9a56"), green3=C("#0f4d2e"), green4=C("#0a2a1c"),
    brick=C("#4e2422"), brick2=C("#6c3029"), mortar=C("#251112"),
    bottle=C("#d4ecf7"), bottle2=C("#94c3dc"), cap=C("#2f6fd6"), white=C("#ffffff"),
    fire0=C("#fffbe0"), fire1=C("#ffe066"), fire2=C("#ff9a2e"), fire3=C("#e8452a"),
    fire4=C("#7a1f1f"), glow=C("#ff7a1e"),
    smoke1=C("#6a6a74"), smoke2=C("#4d4d57"), smoke3=C("#35353e"), smoke4=C("#222228"),
    oil=C("#0a0a0f"), oilhi=C("#3e3e58"), oilhi2=C("#9a9ab8"),
    sky1=C("#2a2438"), sky2=C("#4a3448"), sky3=C("#8a5048"), sky4=C("#c87a4a"),
    city=C("#14131f"), city2=C("#1c1a2a"), win=C("#f2c55c"), road=C("#1a1a22"),
    car=C("#d24a3a"), car2=C("#3a7ad2"), car3=C("#e0c040"),
)

B4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0
_cache = {}


def bayer(h, w):
    k = ("b", h, w)
    if k not in _cache:
        _cache[k] = np.tile(B4, (h // 4 + 1, w // 4 + 1))[:h, :w]
    return _cache[k]


def grid(h, w):
    k = ("g", h, w)
    if k not in _cache:
        _cache[k] = np.mgrid[0:h, 0:w].astype(np.float32)
    return _cache[k]


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- sprites
def sprite(rows, cmap):
    h, w = len(rows), max(len(r) for r in rows)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = im.load()
    for y, r in enumerate(rows):
        for x, ch in enumerate(r):
            if ch != ".":
                px[x, y] = cmap[ch] + (255,)
    return im


BOTTLE = sprite([
    "..cc..",
    "..cc..",
    ".bwwb.",
    ".bwhb.",
    "bwwwhb",
    "bwwwhb",
    "gggggg",
    "gGggGg",
    "gggggg",
    "bwwwhb",
    "bwwwhb",
    "bwwwhb",
    ".bbbb.",
], {"c": P["cap"], "w": P["bottle"], "b": P["bottle2"], "h": P["white"],
    "g": P["green"], "G": P["white"]})
BOTTLE2 = BOTTLE.resize((12, 26), Image.NEAREST)


def recycle_icon(size, color):
    """♻ 글리프를 1비트로 깎아 픽셀아트 아이콘으로 쓴다(글자가 아니라 기호)."""
    k = ("r", size, color)
    if k in _cache:
        return _cache[k]
    f = ImageFont.truetype(FONT, size)
    m = f.getmask("♻")
    bb = m.getbbox()
    g = Image.frombytes("L", m.size, bytes(m)).crop(bb)
    a = g.point(lambda v: 255 if v > 110 else 0)
    im = Image.new("RGBA", g.size, color + (255,))
    im.putalpha(a)
    _cache[k] = im
    return im


def paste(dst, src, x, y):
    dst.paste(src, (int(round(x)), int(round(y))), src)


# ---------------------------------------------------------------- particles
class Fire:
    """불꽃 + 연기 파티클. 같은 seed면 완전히 같은 움직임."""

    def __init__(self, seed, x0, x1, y, rate=6.0, smoke_rate=1.2, lift=1.0,
                 smoke_max=12, smoke_life=110, smoke_cols=None):
        self.r = np.random.default_rng(seed)
        self.x0, self.x1, self.y = x0, x1, y
        self.rate, self.smoke_rate, self.lift = rate, smoke_rate, lift
        self.smoke_max, self.smoke_life = smoke_max, smoke_life
        self.smoke_cols = smoke_cols or [P["smoke1"], P["smoke2"], P["smoke3"], P["smoke4"]]
        self.f = []  # [x, y, vx, vy, age, life, size]
        self.s = []  # [x, y, vx, vy, age, life, rmax, shade]
        self.t = 0

    def burst(self, x, y, n, vx=(-4, 1), vy=(-7, -1.5)):
        r = self.r
        for _ in range(n):
            self.f.append([x + r.uniform(-12, 12), y + r.uniform(-8, 8),
                           r.uniform(*vx), r.uniform(*vy), 0, r.uniform(14, 34),
                           r.uniform(3, 6)])
        for _ in range(n // 6):
            self.s.append([x + r.uniform(-10, 10), y - 10, r.uniform(-1.6, 0.6),
                           r.uniform(-2.2, -1.0), 0, self.smoke_life * r.uniform(0.7, 1.1),
                           self.smoke_max * r.uniform(1.0, 1.6), r.uniform(0, 1)])

    def step(self, on=True):
        r = self.r
        self.t += 1
        if on:
            n = r.poisson(self.rate)
            for _ in range(n):
                self.f.append([r.uniform(self.x0, self.x1), self.y + r.uniform(-1, 1),
                               r.uniform(-0.3, 0.3), -r.uniform(0.8, 2.0) * self.lift,
                               0, r.uniform(10, 22), r.uniform(2, 4)])
            if r.random() < self.smoke_rate - math.floor(self.smoke_rate):
                n = 1
            else:
                n = 0
            for _ in range(int(self.smoke_rate) + n):
                self.s.append([r.uniform(self.x0 + 3, self.x1 - 3), self.y - 18 * self.lift,
                               r.uniform(-0.25, 0.25), -r.uniform(0.6, 1.0) * self.lift,
                               0, self.smoke_life * r.uniform(0.8, 1.2),
                               self.smoke_max * r.uniform(0.7, 1.2), r.uniform(0, 1)])
        cx = (self.x0 + self.x1) / 2
        for p in self.f:
            p[0] += p[2] + 0.35 * math.sin(self.t * 0.4 + p[1] * 0.3)
            p[2] += (cx - p[0]) * 0.012
            p[1] += p[3]
            p[3] -= 0.06
            p[4] += 1
        self.f = [p for p in self.f if p[4] < p[5]]
        for p in self.s:
            p[0] += p[2] + 0.25 * math.sin(self.t * 0.05 + p[7] * 6)
            p[1] += p[3]
            p[3] *= 0.995
            p[4] += 1
        self.s = [p for p in self.s if p[4] < p[5] and p[1] > -40]

    def draw_smoke(self, d, ox=0, oy=0):
        cols = self.smoke_cols
        for p in self.s:
            k = p[4] / p[5]
            rad = 2 + (p[6] - 2) * min(1, k * 1.6)
            ci = min(len(cols) - 1, int(k * len(cols) + p[7] * 0.9))
            x, y = p[0] + ox, p[1] + oy
            d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=cols[ci])

    def draw_fire(self, d, ox=0, oy=0, clip=None):
        cols = [P["fire0"], P["fire1"], P["fire2"], P["fire3"], P["fire4"]]
        cuts = [0.12, 0.3, 0.55, 0.8, 1.01]
        # 오래된 입자를 먼저, 뜨거운 입자를 위에
        for p in sorted(self.f, key=lambda q: -q[4] / q[5]):
            k = p[4] / p[5]
            ci = next(i for i, c in enumerate(cuts) if k < c)
            s = max(1, int(p[6] * (1 - k * 0.7)))
            x, y = int(p[0] + ox), int(p[1] + oy)
            if clip and not (clip[0] <= x < clip[2] and clip[1] <= y < clip[3]):
                continue
            d.rectangle([x - s // 2, y - s // 2, x - s // 2 + s - 1, y - s // 2 + s - 1],
                        fill=cols[ci])


def warm(fire, n, on=True):
    for _ in range(n):
        fire.step(on)


# ---------------------------------------------------------------- overlays
def glow(arr, cx, cy, R, color, intensity, mix=0.65, levels=4):
    h, w, _ = arr.shape
    yy, xx = grid(h, w)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    a = np.clip(1 - d / R, 0, 1) ** 1.4 * intensity
    aq = np.clip(np.floor(a * levels + bayer(h, w)) / levels, 0, 1) * mix
    arr[:] = arr * (1 - aq[..., None]) + np.array(color, np.float32) * aq[..., None]


def tint(arr, color, amount):
    arr[:] = arr * (1 - amount) + np.array(color, np.float32) * amount


def up(img):
    return img.resize((OW, OH), Image.NEAREST)


def shake(img, f, f0, dur, amp):
    if f0 <= f < f0 + dur:
        a = amp * (1 - (f - f0) / dur)
        r = np.random.default_rng(f)
        return ImageChops.offset(img, int(r.integers(-1, 2) * a), int(r.integers(-1, 2) * a))
    return img


# ================================================================ SCENE 7
# 재활용 시설 내부: 초록 조명 아래 컨베이어 → 카메라가 병을 따라가면 소각로
S7_V = 2.2
S7_X0 = 200
S7_BELT_END = 430
S7_REACH = (S7_BELT_END - 6 - S7_X0) / S7_V
S7_D = int(S7_REACH + 10)          # 병이 불 속으로 사라지는 프레임
S7_N = S7_D + 60
MOUTH = (434, 286, 524, 372)
LAMP_Y = 170


def s7_lamp(f):
    if f < S7_D:
        return 1.0
    k = f - S7_D
    return 1.0 if k in (3, 4, 8, 14) else 0.0


def s7_static():
    """배경(벽/벽돌/컨베이어 프레임) – 매 프레임 같음."""
    im = Image.new("RGB", (540, 480), P["wall"])
    d = ImageDraw.Draw(im)
    for y in range(40, 420, 38):
        d.line([0, y, 540, y], fill=P["wall2"])
    for x in range(0, 540, 64):
        d.line([x, 40, x, 420], fill=P["wall2"])
    d.rectangle([0, 0, 540, 30], fill=P["night"])
    d.rectangle([0, 24, 540, 30], fill=P["steel3"])
    # 벽 배관
    d.rectangle([0, 92, 420, 98], fill=P["steel3"])
    d.line([0, 93, 420, 93], fill=P["steel"])
    for x in range(20, 420, 70):
        d.rectangle([x, 90, x + 4, 100], fill=P["steel"])
    # 벽에 칠한 ♻
    paste(im, recycle_icon(40, P["green2"]), 188, 202)
    paste(im, recycle_icon(40, P["green"]), 187, 201)
    # 바닥
    d.rectangle([0, 420, 540, 480], fill=P["floor"])
    for x in range(-40, 560, 30):
        d.line([x, 420, x - 30, 480], fill=P["belt"])
    d.line([0, 420, 540, 420], fill=P["wall3"])
    # 컨베이어 다리/프레임
    for x in range(30, S7_BELT_END, 90):
        d.rectangle([x, 318, x + 5, 420], fill=P["steel3"])
        d.rectangle([x - 4, 416, x + 9, 420], fill=P["steel"])
    d.rectangle([0, 306, S7_BELT_END, 318], fill=P["steel3"])
    d.line([0, 318, S7_BELT_END, 318], fill=P["belt"])
    # 소각로 본체
    fx0, fy0 = 420, 150
    d.rectangle([fx0, fy0, 540, 440], fill=P["mortar"])
    for row, y in enumerate(range(fy0, 440, 9)):
        off = 0 if row % 2 else 9
        for x in range(fx0 - 18 + off, 540, 18):
            if x + 16 <= fx0:
                continue
            d.rectangle([max(fx0, x + 1), y + 1, x + 16, y + 7],
                        fill=P["brick2"] if (x // 18 + row) % 3 == 0 else P["brick"])
    d.rectangle([fx0, fy0 - 6, 540, fy0], fill=P["steel3"])
    d.rectangle([464, 0, 500, fy0 - 6], fill=P["steel3"])
    d.line([466, 0, 466, fy0 - 6], fill=P["steel"])
    for y in range(10, fy0, 34):
        d.rectangle([460, y, 504, y + 4], fill=P["steel"])
    # 입구 테두리
    x0, y0, x1, y1 = MOUTH
    d.rectangle([x0 - 5, y0 - 5, x1 + 5, y1 + 5], fill=P["steel"])
    d.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], fill=P["steel3"])
    for x in range(x0 - 2, x1 + 3, 10):
        d.point([(x, y0 - 4), (x, y1 + 4)], fill=P["steel2"])
    return im


def s7_cone_mask():
    m = Image.new("L", (540, 480), 0)
    d = ImageDraw.Draw(m)
    for lx in range(40, 420, 95):
        d.polygon([(lx - 6, LAMP_Y + 8), (lx + 18, LAMP_Y + 8), (lx + 46, 300),
                   (lx - 34, 300)], fill=255)
    a = np.asarray(m, np.float32) / 255.0
    yy, _ = grid(480, 540)
    return a * np.clip(1 - (yy - LAMP_Y) / 130 * 0.7, 0, 1)


def render_s7():
    base = s7_static()
    cone = s7_cone_mask()
    x0, y0, x1, y1 = MOUTH
    fire = Fire(7, x0 + 6, x1 - 6, y1 - 4, rate=5, smoke_rate=0.4, lift=0.8,
                smoke_max=10, smoke_life=60)
    warm(fire, 40)
    bottles = [S7_X0, S7_X0 - 74, S7_X0 - 148, S7_X0 - 222]
    for f in range(S7_N):
        fire.step()
        if f == S7_D:
            fire.burst((x0 + x1) / 2, y0 + 30, 220)
            fire.rate, fire.smoke_rate, fire.lift = 14, 2.0, 1.4
        if f == S7_D + 25:
            fire.rate = 9
        im = base.copy()
        d = ImageDraw.Draw(im)
        # 소각로 내부 + 불
        d.rectangle(MOUTH, fill=P["fire4"] if f >= S7_D else P["mortar"])
        d.rectangle([x0, y1 - 14, x1, y1], fill=P["fire3"] if f >= S7_D else P["fire4"])
        burst = f >= S7_D
        if not burst:
            fire.draw_fire(d, clip=(x0, y0, x1 + 1, y1 + 1))
        # 벨트 표면
        sh = int(S7_V * f) % 8
        d.rectangle([0, 300, S7_BELT_END, 305], fill=P["belt"])
        d.line([0, 300, S7_BELT_END, 300], fill=P["belt2"])
        for x in range(-8 + sh, S7_BELT_END, 8):
            d.line([x, 302, x + 3, 302], fill=P["belt2"])
        for x in range(8, S7_BELT_END, 16):
            a = f * S7_V / 4 + x
            d.ellipse([x - 4, 307, x + 4, 315], fill=P["steel"])
            d.line([x, 311, x + 3 * math.cos(a), 311 + 3 * math.sin(a)], fill=P["steel3"])
        # 병들
        hero_xy = None
        for i, bx0 in enumerate(bottles):
            x = bx0 + S7_V * f
            reach = (S7_BELT_END - 6 - bx0) / S7_V
            s = f - reach
            if s < 0:
                paste(im, BOTTLE2, x, 274)
                if i == 0:
                    hero_xy = (x + 6, 287)
            elif f < reach + 10:
                ang = min(90, s * 14)
                rb = BOTTLE2.rotate(-ang, resample=Image.NEAREST, expand=True)
                cx = S7_BELT_END + s * 1.6
                cy = 287 + 0.6 * s * s
                paste(im, rb, cx - rb.width / 2, cy - rb.height / 2)
                if i == 0:
                    hero_xy = (cx, cy)
        if burst:
            fire.draw_smoke(d)
            fire.draw_fire(d)
        arr = np.asarray(im, np.float32).copy()
        # 조명: 초록 램프 → 소각로 주황
        lamp = s7_lamp(f)
        if lamp:
            a = (cone * 0.7 > bayer(480, 540)).astype(np.float32) * 0.16
            arr = arr * (1 - a[..., None]) + np.array(P["green"], np.float32) * a[..., None]
        flick = 0.04 * math.sin(f * 1.7) + 0.03 * math.sin(f * 0.53)
        if f < S7_D:
            glow(arr, 480, 330, 150, P["glow"], 0.45 + flick)
        else:
            k = (f - S7_D) / 25
            glow(arr, 480, 320, 460 - 120 * ease(k), P["glow"], 1.0 - 0.3 * ease(k) + flick)
            if lamp == 0:
                tint(arr, P["black"], 0.18)
        if f in (S7_D, S7_D + 1):
            tint(arr, P["fire0"], 0.75 if f == S7_D else 0.4)
        im = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        # 램프 갓(빛 위에)
        Y = LAMP_Y
        for lx in range(40, 420, 95):
            d.line([lx + 6, 30, lx + 6, Y], fill=P["steel3"])
            d.polygon([(lx - 2, Y), (lx + 14, Y), (lx + 20, Y + 8), (lx - 8, Y + 8)],
                      fill=P["steel"])
            d.line([lx - 6, Y + 8, lx + 18, Y + 8], fill=P["green"] if lamp else P["steel3"])
        # 카메라: 2배 줌으로 병을 따라감 → 불길이 터지면 뒤로 빠짐
        hx = hero_xy[0] if hero_xy else S7_BELT_END
        cam = min(405, max(0, hx - 50))
        if f < S7_D:
            box = (cam, 162, cam + 135, 402)
        else:
            z = ease((f - S7_D - 3) / 22)
            cw, chh = 135 + 135 * z, 240 + 240 * z
            cx = cam + 67.5 + (405 - cam - 67.5) * z
            cy = 282 + (240 - 282) * z
            box = (cx - cw / 2, cy - chh / 2, cx + cw / 2, cy + chh / 2)
        frame = im.resize((OW, OH), Image.NEAREST, box=box)
        yield shake(frame, f, S7_D, 22, 16)


# ================================================================ SCENE 8
# 외부: ♻ 간판 + 굴뚝 → 줌아웃하면 도시의 다른 연기와 섞임
S8_N = 140


def s8_sign(f):
    """간판 상태: 2=켜짐, 1=희미, 0=꺼짐. 소리와 공유."""
    if f < 30:
        return 2
    pat = [2, 0, 2, 2, 1, 0, 0, 2, 0, 1, 2, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0]
    i = (f - 30) // 3
    return pat[i] if i < len(pat) else 0


def s8_static():
    rng = np.random.default_rng(8)
    im = Image.new("RGB", (540, 960), P["black"])
    d = ImageDraw.Draw(im)
    # 먼 도시
    x = -10
    while x < 540:
        w = int(rng.integers(26, 60))
        h = int(rng.integers(50, 170))
        col = P["city2"] if rng.random() < 0.5 else P["city"]
        d.rectangle([x, 800 - h, x + w, 800], fill=col)
        for wy in range(800 - h + 8, 795, 10):
            for wx in range(x + 5, x + w - 4, 8):
                if rng.random() < 0.22:
                    d.rectangle([wx, wy, wx + 2, wy + 3], fill=P["win"])
        x += w + int(rng.integers(0, 8))
    # 공장 (좌/우)
    for fx in (40, 440):
        d.rectangle([fx, 720, fx + 80, 800], fill=P["wall"])
        d.polygon([(fx, 720), (fx + 20, 705), (fx + 20, 720), (fx + 40, 705), (fx + 40, 720),
                   (fx + 60, 705), (fx + 60, 720)], fill=P["wall"])
        d.rectangle([fx + 62, 610, fx + 72, 720], fill=P["steel3"])
        d.rectangle([fx + 62, 618, fx + 72, 622], fill=P["fire3"])
    # 도로
    d.rectangle([0, 800, 540, 960], fill=P["road"])
    d.line([0, 800, 540, 800], fill=P["wall3"])
    d.rectangle([0, 880, 540, 960], fill=P["floor"])
    # 시설 본체
    d.rectangle([200, 690, 345, 800], fill=P["wall3"])
    d.rectangle([200, 690, 345, 696], fill=P["steel"])
    for wx in range(212, 335, 22):
        d.rectangle([wx, 712, wx + 12, 724], fill=P["wall"])
    d.rectangle([255, 760, 290, 800], fill=P["steel3"])
    d.line([272, 760, 272, 800], fill=P["wall"])
    # 굴뚝
    d.rectangle([350, 520, 370, 800], fill=P["steel"])
    d.line([351, 520, 351, 800], fill=P["steel2"])
    for y in (528, 548):
        d.rectangle([350, y, 370, y + 8], fill=P["fire3"])
    d.rectangle([347, 516, 373, 521], fill=P["steel3"])
    # 간판 기둥
    d.rectangle([228, 664, 232, 690], fill=P["steel3"])
    d.rectangle([312, 664, 316, 690], fill=P["steel3"])
    return im


def s8_sky(f):
    yy, xx = grid(960, 540)
    t = f / S8_N
    stops = [P["sky1"], P["sky2"], P["sky3"], P["sky4"]]
    dirty = [P["smoke4"], P["smoke3"], P["sky2"], P["sky3"]]
    k = np.clip(yy / 800, 0, 1) * (len(stops) - 1)
    k = np.floor(k * 2 + bayer(960, 540)) / 2
    out = np.zeros((960, 540, 3), np.float32)
    for i in range(len(stops)):
        c = np.array(lerp(stops[i], dirty[i], ease(t * 1.2)), np.float32)
        w = np.clip(1 - np.abs(k - i), 0, 1)
        out += w[..., None] * c
    return out


def render_s8():
    base = s8_static()
    mask = Image.new("L", (540, 960), 0)
    ImageDraw.Draw(mask).rectangle([0, 0, 540, 800], fill=255)
    # 위로 갈수록 탁해지도록 base의 하늘 부분은 매 프레임 갈아끼움
    stack = Fire(81, 352, 368, 520, rate=0, smoke_rate=2.2, lift=1.4, smoke_max=26,
                 smoke_life=260, smoke_cols=[P["smoke1"], P["smoke2"], P["smoke2"], P["smoke3"]])
    facs = [Fire(82 + i, fx + 63, fx + 71, 610, rate=0, smoke_rate=1.0, lift=1.1, smoke_max=18,
                 smoke_life=260, smoke_cols=[P["smoke2"], P["smoke3"], P["smoke3"], P["smoke4"]])
            for i, fx in enumerate((40, 440))]
    cars = [dict(x=-40, v=1.6, y=834, c=P["car"]), dict(x=300, v=1.2, y=834, c=P["car3"]),
            dict(x=560, v=-1.4, y=856, c=P["car2"])]
    exh = Fire(85, 0, 1, 840, rate=0, smoke_rate=0, smoke_max=7, smoke_life=90)
    for fire in [stack] + facs:
        warm(fire, 240)
    icon_on = recycle_icon(44, P["green"])
    icon_dim = recycle_icon(44, P["green3"])
    icon_off = recycle_icon(44, P["steel3"])
    for f in range(S8_N):
        for fire in [stack] + facs + [exh]:
            fire.step()
        im = base.copy()
        sky = Image.fromarray(s8_sky(f).astype(np.uint8))
        # 하늘을 건물 뒤에 깔기: base에서 검정(하늘 자리)만 하늘로 교체
        b = np.asarray(im)
        sky_a = np.asarray(sky)
        is_sky = (b == np.array(P["black"])).all(-1)
        im = Image.fromarray(np.where(is_sky[..., None], sky_a, b))
        d = ImageDraw.Draw(im)
        for fire in facs:
            fire.draw_smoke(d)
        stack.draw_smoke(d)
        # 위쪽에 쌓이는 스모그
        r = np.random.default_rng(88)
        cover = ease(f / S8_N)
        for i in range(34):
            x = r.uniform(-20, 560)
            y = r.uniform(-30, 160) + 60 * (1 - cover)
            rad = r.uniform(30, 60) * (0.5 + 0.7 * cover)
            col = [P["smoke3"], P["smoke2"], P["smoke4"]][i % 3]
            d.ellipse([x - rad, y - rad - 80 * (1 - cover), x + rad, y + rad - 80 * (1 - cover)],
                      fill=col)
        # 자동차 + 배기가스
        for c in cars:
            c["x"] += c["v"]
            x = c["x"]
            d.rectangle([x, c["y"], x + 22, c["y"] + 8], fill=c["c"])
            d.rectangle([x + 5, c["y"] - 6, x + 17, c["y"]], fill=c["c"])
            d.rectangle([x + 7, c["y"] - 4, x + 15, c["y"] - 1], fill=P["bottle2"])
            d.rectangle([x + 3, c["y"] + 8, x + 6, c["y"] + 11], fill=P["black"])
            d.rectangle([x + 16, c["y"] + 8, x + 19, c["y"] + 11], fill=P["black"])
            if f % 5 == 0:
                ex = x - 3 if c["v"] > 0 else x + 25
                exh.s.append([ex, c["y"] + 6, -c["v"] * 0.3, -0.5, 0, 90, 7, 0.3])
        exh.draw_smoke(d)
        # 간판
        st = s8_sign(f)
        d.rectangle([214, 638, 330, 670], fill=P["night"])
        d.rectangle([214, 638, 330, 670], outline=P["steel3"])
        icon = [icon_off, icon_dim, icon_on][st]
        paste(im, icon, 272 - icon.width / 2, 654 - icon.height / 2)
        arr = np.asarray(im, np.float32).copy()
        if st == 2:
            glow(arr, 272, 654, 70, P["green"], 0.55, mix=0.5)
        elif st == 1:
            glow(arr, 272, 654, 45, P["green"], 0.3, mix=0.4)
        im = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
        # 카메라: 간판·굴뚝 클로즈업 → 전체
        z = ease((f - 30) / 95)
        cw = 270 + 270 * z
        ch = cw * 16 / 9
        cx = 292 + (270 - 292) * z
        cy = 650 + (480 - 650) * z
        box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
        yield im.resize((OW, OH), Image.NEAREST, box=box), True


# ================================================================ SCENE 9
# 화면 분할(위: 석유 / 아래: 플라스틱 병). 같은 불, 같은 연기.
# 135x240 캔버스 → 8배 확대 (물체가 크게 보이도록)
S9_N = 165
S9_IGN = 24
S9_MELT = (S9_IGN, S9_IGN + 70)
PW, PH = 135, 120          # 패널 하나
TX, TY = 67, 96            # 쟁반 중심


def s9_panel(f, plastic, fire):
    im = Image.new("RGB", (PW, PH), P["night"])
    d = ImageDraw.Draw(im)
    d.rectangle([0, 102, PW, PH], fill=P["floor"])
    d.line([0, 102, PW, 102], fill=P["wall"])
    lit = f >= S9_IGN
    # 정체를 알려주는 소품: 위=석유 드럼통, 아래=♻ 분리수거함 (같은 자리)
    bx, by = 6, 102
    if plastic:
        d.rectangle([bx, by - 26, bx + 20, by], fill=P["green2"])
        d.rectangle([bx - 1, by - 29, bx + 21, by - 25], fill=P["green"])
        d.line([bx + 1, by - 22, bx + 1, by - 2], fill=P["green"])
        paste(im, recycle_icon(15, P["white"]), bx + 4, by - 19)
    else:
        d.rectangle([bx, by - 28, bx + 20, by], fill=P["steel3"])
        d.line([bx + 2, by - 27, bx + 2, by - 1], fill=P["steel"])
        for ry in (by - 21, by - 8):
            d.rectangle([bx - 1, ry, bx + 21, ry + 1], fill=P["steel"])
        d.rectangle([bx, by - 29, bx + 20, by - 28], fill=P["steel"])
        # 기름 방울 마크
        d.ellipse([bx + 7, by - 16, bx + 13, by - 10], fill=P["oil"])
        d.polygon([(bx + 10, by - 19), (bx + 13, by - 13), (bx + 7, by - 13)], fill=P["oil"])
        d.point([(bx + 9, by - 13)], fill=P["oilhi2"])
    if lit:
        fire.draw_smoke(d)
    # 쟁반
    d.rectangle([TX - 40, TY, TX + 40, TY + 4], fill=P["steel"])
    d.line([TX - 40, TY, TX + 40, TY], fill=P["steel2"])
    d.rectangle([TX - 42, TY + 4, TX + 42, TY + 6], fill=P["steel3"])
    # 검은 웅덩이 (플라스틱 쪽은 녹으면서 생김)
    k = ease((f - S9_MELT[0]) / (S9_MELT[1] - S9_MELT[0])) if plastic else 1.0
    if k > 0:
        pw = max(1, int(36 * k))
        d.ellipse([TX - pw - 1, TY - 4, TX + pw + 1, TY + 2], fill=P["oilhi"])
        d.ellipse([TX - pw, TY - 3, TX + pw, TY + 2], fill=P["oil"])
        if pw > 8:
            d.line([TX - pw // 2, TY - 2, TX - pw // 2 + pw // 3, TY - 2], fill=P["oilhi"])
            d.point([(TX + pw // 3, TY - 1)], fill=P["oilhi2"])
    if plastic:
        m = (f - S9_MELT[0] + 4) / (S9_MELT[1] - S9_MELT[0])
        for i, bx in enumerate((TX - 24, TX - 6, TX + 12)):
            mi = ease(m * 1.1 - i * 0.07)
            if mi >= 0.96:
                continue
            hh = max(2, int(26 * (1 - mi)))
            ww = int(12 * (1 + 0.6 * mi))
            b = BOTTLE2.resize((ww, hh), Image.NEAREST)
            a = np.asarray(b).astype(np.float32)
            a[..., :3] = a[..., :3] * (1 - mi) + np.array(P["oil"]) * mi
            paste(im, Image.fromarray(a.astype(np.uint8), "RGBA"), bx + 6 - ww / 2, TY - hh)
    if lit:
        fire.draw_fire(d)
    arr = np.asarray(im, np.float32).copy()
    if lit:
        fl = 0.05 * math.sin(f * 1.3) + 0.04 * math.sin(f * 0.71)
        glow(arr, TX, TY - 16, 90, P["glow"], 0.6 + fl, mix=0.55)
    return arr


def render_s9():
    fire = Fire(9, TX - 30, TX + 30, TY - 2, rate=7, smoke_rate=1.1, lift=0.9,
                smoke_max=13, smoke_life=150,
                smoke_cols=[P["smoke2"], P["smoke3"], P["smoke4"], P["oil"]])
    for f in range(S9_N):
        if f == S9_IGN:
            fire.burst(TX, TY - 8, 70, vx=(-2, 2), vy=(-4, -1.2))
        if f >= S9_IGN:
            fire.step()
        top = s9_panel(f, False, fire)
        bot = s9_panel(f, True, fire)
        arr = np.concatenate([top, bot], axis=0)
        # 검은 연기가 위에서부터 화면을 덮음
        if f > 95:
            im = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
            d = ImageDraw.Draw(im)
            k = ease((f - 95) / (S9_N - 95))
            r = np.random.default_rng(99)
            for i in range(36):
                x = r.uniform(-10, 145)
                y = r.uniform(-20, 70) + 150 * k - 90
                rad = r.uniform(14, 26) * (0.4 + k)
                d.ellipse([x - rad, y - rad, x + rad, y + rad],
                          fill=[P["smoke3"], P["smoke4"], P["oil"]][i % 3])
            arr = np.asarray(im, np.float32).copy()
        # 가운데 경계선: 연기가 합쳐질 무렵 사라짐
        div = 1 - ease((f - 105) / 25)
        if div > 0:
            arr[PH, :] = np.array(lerp(P["night"], P["steel2"], div), np.float32)
        yield Image.fromarray(arr.clip(0, 255).astype(np.uint8))


# ================================================================ SCENE 10
# 연기가 한 점으로 뭉쳐 검은 방울 → 똑 (처음 장면으로 루프)
S10_N = 96
S10_FORM, S10_FALL, S10_HIT = 44, 58, 74
DROP_TOP, DROP_HIT = 92, 150


def drop_img():
    im = Image.new("RGBA", (11, 15), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([0, 4, 10, 14], fill=P["oilhi"])
    d.polygon([(5, 0), (9, 8), (1, 8)], fill=P["oilhi"])
    d.ellipse([1, 5, 9, 13], fill=P["oil"])
    d.polygon([(5, 2), (8, 8), (2, 8)], fill=P["oil"])
    d.point([(3, 8), (3, 9)], fill=P["oilhi2"])
    return im


DROP = drop_img().resize((22, 30), Image.NEAREST)


def render_s10():
    r = np.random.default_rng(10)
    blobs = [(r.uniform(-10, 145), r.uniform(-20, 200), r.uniform(14, 26), i % 3)
             for i in range(40)]
    cx, cy = 67, DROP_TOP
    for f in range(S10_N):
        im = Image.new("RGB", (135, 240), P["black"])
        d = ImageDraw.Draw(im)
        k = ease(f / S10_FORM)
        d.rectangle([0, 0, 135, 240], fill=lerp(P["night"], P["black"], k))
        if f < S10_FORM + 4:
            for bx, by, br, ci in blobs:
                x = bx + (cx - bx) * k
                y = by + (cy - by) * k
                rad = br * (1 - k) ** 1.3
                if rad >= 1:
                    d.ellipse([x - rad, y - rad, x + rad, y + rad],
                              fill=[P["smoke3"], P["smoke4"], P["oil"]][ci])
        if S10_FORM - 6 <= f < S10_HIT:
            g = ease((f - (S10_FORM - 6)) / 10)
            dw, dh = max(1, round(22 * g)), max(1, round(30 * g))
            dimg = DROP.resize((dw, dh), Image.NEAREST)
            if f >= S10_FALL:
                t = (f - S10_FALL) / (S10_HIT - S10_FALL)
                y = DROP_TOP + (DROP_HIT - DROP_TOP) * t * t
            else:
                y = DROP_TOP
            paste(im, dimg, cx - dw / 2, y - dh / 2)
        if S10_HIT <= f < S10_HIT + 18:
            t = (f - S10_HIT) / 18
            rw, rh = 5 + 34 * t, 2 + 4 * t
            col = lerp(P["oilhi"], P["black"], t)
            d.ellipse([cx - rw, DROP_HIT + 7 - rh, cx + rw, DROP_HIT + 7 + rh], outline=col)
            if t < 0.5:
                for sx in (-1, 1):
                    px = cx + sx * (3 + 10 * t)
                    py = DROP_HIT + 4 - 10 * t + 16 * t * t
                    d.point([(px, py)], fill=P["oilhi"])
        yield im


# ================================================================ AUDIO
SR = 44100


def tone(freq, dur, kind="sq", duty=0.5, vol=0.2):
    t = np.arange(int(SR * dur)) / SR
    if kind == "sq":
        w = np.where((t * freq) % 1 < duty, 1.0, -1.0)
    elif kind == "tri":
        w = 2 * np.abs(2 * ((t * freq) % 1) - 1) - 1
    else:
        w = np.sin(2 * np.pi * freq * t)
    env = np.minimum(1, t / 0.005) * np.exp(-t * 6)
    return w * env * vol


def lowpass(x, cutoff, hp=0):
    X = np.fft.rfft(x)
    fr = np.fft.rfftfreq(len(x), 1 / SR)
    g = 1 / (1 + (fr / cutoff) ** 4)
    if hp:
        g *= 1 - 1 / (1 + (fr / hp) ** 4)
    return np.fft.irfft(X * g, len(x))


def noise(n, seed):
    return np.random.default_rng(seed).uniform(-1, 1, n)


def place(buf, clip, t, gain=1.0):
    i = int(t * SR)
    j = min(len(buf), i + len(clip))
    if j > i:
        buf[i:j] += clip[: j - i] * gain


def crackle(n, seed, rate=18, vol=0.35, cut=900):
    base = lowpass(noise(n, seed), cut) * 2.2
    out = base * 0.5
    r = np.random.default_rng(seed + 1)
    for _ in range(int(rate * n / SR)):
        i = int(r.integers(0, n))
        L = int(r.integers(80, 600))
        c = noise(L, int(r.integers(0, 1 << 30))) * np.exp(-np.arange(L) / (L / 5))
        out[i:i + L] += c[: len(out[i:i + L])] * r.uniform(0.3, 1.0)
    return out * vol


def whoomph(seed, dur=1.6, vol=0.9):
    n = int(SR * dur)
    t = np.arange(n) / SR
    env = np.minimum(1, t / 0.02) * np.exp(-t * 2.6)
    x = lowpass(noise(n, seed), 260) * 3.0 * env
    x += np.sin(2 * np.pi * (70 - 30 * t) * t) * env * 0.6
    return x * vol


def audio_s7():
    n = int(SR * S7_N / FPS)
    L = np.zeros(n)
    tD = S7_D / FPS
    # 경쾌한 칩튠 (불 속으로 떨어지는 순간 끊김)
    beat = 60 / 150 / 2
    mel = [72, 76, 79, 76, 77, 81, 79, 76, 74, 77, 81, 77, 76, 79, 84, 79,
           72, 76, 79, 76, 77, 81, 79, 76, 74, 77, 79, 83, 84, 84, 84, 84]
    bass = [48, 48, 53, 53, 50, 50, 55, 55]
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    music = np.zeros(n)
    for i, m in enumerate(mel):
        place(music, tone(hz(m), beat * 0.95, duty=0.25, vol=0.16), i * beat)
    for i in range(len(mel) // 2):
        place(music, tone(hz(bass[i % len(bass)]), beat * 1.9, kind="tri", vol=0.32), i * 2 * beat)
    for i in range(len(mel)):
        if i % 2 == 0:
            c = lowpass(noise(1500, i), 6000, hp=2000) * np.exp(-np.arange(1500) / 200) * 0.18
            place(music, c, i * beat)
    music[int(tD * SR):] = 0
    L += music * 0.55
    # 벨트 소리
    for t in np.arange(0, tD, 0.2):
        place(L, lowpass(noise(900, int(t * 100)), 1500) * np.exp(-np.arange(900) / 150) * 0.25, t)
    # 병이 굴러떨어지는 "통"
    fall = np.sin(2 * np.pi * np.cumsum(np.linspace(900, 400, 4000)) / SR) * \
        np.exp(-np.arange(4000) / 900) * 0.25
    place(L, fall, tD - 0.3)
    # 화염
    m = int(tD * SR)
    pre = crackle(n, 70, rate=4, vol=0.08, cut=500)
    pre[m:] = 0
    L += pre
    post = crackle(n - m, 71, rate=30, vol=0.6, cut=1100)
    post *= np.minimum(1, np.arange(n - m) / 400)
    L[m:] += post
    place(L, whoomph(72, vol=1.4), tD)
    return np.stack([L, L], 1)


def audio_s8():
    n = int(SR * S8_N / FPS)
    t = np.arange(n) / SR
    drone = (np.sin(2 * np.pi * 55 * t) * 0.18 + np.sin(2 * np.pi * 82.4 * t) * 0.08)
    wind = lowpass(noise(n, 80), 350) * 2.5 * (0.6 + 0.4 * np.sin(2 * np.pi * 0.3 * t))
    distant = crackle(n, 81, rate=10, vol=0.12, cut=600)
    x = drone + wind * 0.35 + distant
    # 간판 지지직
    buzz = np.zeros(n)
    hum = np.sign(np.sin(2 * np.pi * 120 * t)) * 0.06 + lowpass(noise(n, 82), 5000, hp=1500) * 0.15
    for f in range(S8_N):
        st = s8_sign(f)
        i, j = int(f / FPS * SR), int((f + 1) / FPS * SR)
        if f >= 30 and st:
            buzz[i:j] = hum[i:j] * (1.0 if st == 2 else 0.5)
    x += lowpass(buzz, 4000)
    x[:2000] *= np.linspace(0, 1, 2000)
    return np.stack([x, x], 1)


def audio_s9():
    n = int(SR * S9_N / FPS)
    t = np.arange(n) / SR
    tI = S9_IGN / FPS
    room = lowpass(noise(n, 90), 200) * 0.25
    fireL = crackle(n, 91, rate=22, vol=0.4, cut=1000)  # 같은 seed → 양쪽 같은 소리
    m = int(tI * SR)
    fireL[:m] = 0
    fireL[m:] *= np.minimum(1, np.arange(n - m) / 600)
    who = np.zeros(n)
    place(who, whoomph(92, vol=0.75), tI)
    sizzle = lowpass(noise(n, 93), 9000, hp=3000) * 0.12
    s0, s1 = int(S9_MELT[0] / FPS * SR), int(S9_MELT[1] / FPS * SR)
    sizzle[:s0] = 0
    sizzle[s1:] *= np.exp(-np.arange(n - s1) / (SR * 0.3))
    drone = np.sin(2 * np.pi * 41 * t) * 0.2 * np.clip((t - 3.0) / 2, 0, 1)
    # 경계선이 사라지면 좌우가 가운데로 합쳐짐
    merge = np.clip((t - 105 / FPS) / (25 / FPS), 0, 1)
    side = fireL + who
    Lc = room + side * (1 - 0.5 * merge) + side * 0.5 * merge + drone
    Rc = room + side * (1 - 0.5 * merge) + side * 0.5 * merge + drone + sizzle
    # 경계선이 있을 땐 왼쪽 화면 소리는 왼쪽, 오른쪽 화면 소리는 오른쪽에 조금 더 실음
    pan = 0.3 * (1 - merge)
    Lc = Lc * (1 + pan) - sizzle * 0.5
    Rc = Rc * (1 + pan)
    return np.stack([Lc, Rc], 1)


def audio_s10():
    n = int(SR * S10_N / FPS)
    t = np.arange(n) / SR
    fade = np.clip(1 - t / 1.4, 0, 1) ** 2
    x = crackle(n, 100, rate=16, vol=0.35, cut=900) * fade
    x += np.sin(2 * np.pi * 41 * t) * 0.2 * fade
    th = S10_HIT / FPS
    L = 3500
    fr = np.linspace(1500, 480, L)
    drip = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-np.arange(L) / 600) * 0.5
    for k, g in enumerate((1.0, 0.35, 0.15, 0.06)):
        place(x, drip * g, th + k * 0.13)
    return np.stack([x, x], 1)


def write_wav(path, st):
    st = st / max(1e-9, np.abs(st).max()) * 0.89
    pcm = (st * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


# ================================================================ MAIN
def frames():
    for im in render_s7():
        yield im
    for im, _ in render_s8():
        yield im
    for im in render_s9():
        yield im.resize((OW, OH), Image.NEAREST)
    for im in render_s10():
        yield im.resize((OW, OH), Image.NEAREST)


def total_frames():
    return S7_N + S8_N + S9_N + S10_N


def contact_sheet(path, every=12, cols=8):
    thumbs = [im.resize((135, 240), Image.NEAREST)
              for i, im in enumerate(frames()) if i % every == 0]
    rows = math.ceil(len(thumbs) / cols)
    sheet = Image.new("RGB", (cols * 135, rows * 240), (0, 0, 0))
    for i, t in enumerate(thumbs):
        sheet.paste(t, ((i % cols) * 135, (i // cols) * 240))
    sheet.save(path)


def main():
    os.makedirs(OUT, exist_ok=True)
    if "--sheet" in sys.argv:
        contact_sheet(os.path.join(OUT, "sheet.png"))
        return
    wav = os.path.join(OUT, "twist_audio.wav")
    write_wav(wav, np.concatenate([audio_s7(), audio_s8(), audio_s9(), audio_s10()]))
    mp4 = os.path.join(OUT, "twist_prototype.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-", "-i", wav,
           "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", mp4]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = total_frames()
    for i, im in enumerate(frames()):
        p.stdin.write(im.tobytes())
        if i % 60 == 0:
            print(f"frame {i}/{n}", flush=True)
    p.stdin.close()
    p.wait()
    print("wrote", mp4)


if __name__ == "__main__":
    main()
