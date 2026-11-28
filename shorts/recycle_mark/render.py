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

def _sorted_box(fn):
    def wrap(self, xy, *a, **k):
        x0, y0, x1, y1 = xy
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        return fn(self, [x0, y0, x1, y1], *a, **k)
    return wrap


# 애니메이션 중 크기가 0 근처로 줄어드는 도형이 많아서 좌표 순서를 자동으로 맞춤
ImageDraw.ImageDraw.ellipse = _sorted_box(ImageDraw.ImageDraw.ellipse)
ImageDraw.ImageDraw.rectangle = _sorted_box(ImageDraw.ImageDraw.rectangle)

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
                lo, hi = self.x0 + 3, self.x1 - 3
                if hi < lo:
                    lo = hi = (self.x0 + self.x1) / 2
                self.s.append([r.uniform(lo, hi), self.y - 18 * self.lift,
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
S7_V = 3.2
S7_X0 = 250
S7_BELT_END = 430
S7_REACH = (S7_BELT_END - 6 - S7_X0) / S7_V   # (시뮬레이션 시간) 병이 끝에 닿는 순간
S7_SLOW0 = int(S7_REACH) - 2                  # 슬로모션 시작 (출력 프레임)
S7_SLOW = 3.0
S7_D = S7_SLOW0 + int((S7_REACH + 10 - S7_SLOW0) * S7_SLOW)   # 병이 불 속으로 사라지는 프레임
S7_N = S7_D + 48


def s7_time(o):
    """출력 프레임 → 시뮬레이션 시간. 떨어지기 직전 구간만 3배 느리게."""
    if o < S7_SLOW0:
        return o
    if o < S7_D:
        return S7_SLOW0 + (o - S7_SLOW0) / S7_SLOW
    return S7_REACH + 10 + (o - S7_D)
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
    for o in range(S7_N):
        f = s7_time(o)
        fire.step()
        if o == S7_D:
            fire.burst((x0 + x1) / 2, y0 + 30, 220)
            fire.rate, fire.smoke_rate, fire.lift = 14, 2.0, 1.4
        if o == S7_D + 25:
            fire.rate = 9
        im = base.copy()
        d = ImageDraw.Draw(im)
        # 소각로 내부 + 불
        d.rectangle(MOUTH, fill=P["fire4"] if o >= S7_D else P["mortar"])
        d.rectangle([x0, y1 - 14, x1, y1], fill=P["fire3"] if o >= S7_D else P["fire4"])
        burst = o >= S7_D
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
        lamp = s7_lamp(o)
        if lamp:
            a = (cone * 0.7 > bayer(480, 540)).astype(np.float32) * 0.16
            arr = arr * (1 - a[..., None]) + np.array(P["green"], np.float32) * a[..., None]
        flick = 0.04 * math.sin(o * 1.7) + 0.03 * math.sin(o * 0.53)
        slow = ease((o - S7_SLOW0) / 10) if o < S7_D else 0
        if o < S7_D:
            glow(arr, 480, 330, 150 + 60 * slow, P["glow"], 0.45 + flick + 0.25 * slow)
            if slow:
                tint(arr, P["black"], 0.3 * slow)
        else:
            k = (o - S7_D) / 25
            glow(arr, 480, 320, 460 - 120 * ease(k), P["glow"], 1.0 - 0.3 * ease(k) + flick)
            if lamp == 0:
                tint(arr, P["black"], 0.18)
        if o in (S7_D, S7_D + 1):
            tint(arr, P["fire0"], 0.75 if o == S7_D else 0.4)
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
        if o < S7_D:
            box = (cam, 162, cam + 135, 402)
            if slow:   # 슬로모션: 병에 바짝 다가감
                hy = hero_xy[1] if hero_xy else 300
                bw, bh = 135 * (1 - 0.4 * slow), 240 * (1 - 0.4 * slow)
                bx = cam + 67.5 + (hx - cam - 67.5) * slow
                by = 282 + (hy - 282) * slow
                box = (bx - bw / 2, by - bh / 2, bx + bw / 2, by + bh / 2)
        else:
            z = ease((o - S7_D - 3) / 22)
            cw, chh = 135 + 135 * z, 240 + 240 * z
            cx = cam + 67.5 + (405 - cam - 67.5) * z
            cy = 282 + (240 - 282) * z
            box = (cx - cw / 2, cy - chh / 2, cx + cw / 2, cy + chh / 2)
        frame = im.resize((OW, OH), Image.NEAREST, box=box)
        yield shake(frame, o, S7_D, 22, 18)


# ================================================================ SCENE 8
# 외부: ♻ 간판 + 굴뚝 → 줌아웃하면 도시의 다른 연기와 섞임
S8_N = 96


def s8_sign(f):
    """간판 상태: 2=켜짐, 1=희미, 0=꺼짐. 소리와 공유."""
    if f < 14:
        return 2
    pat = [2, 0, 2, 2, 1, 0, 0, 2, 0, 1, 2, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0]
    i = (f - 14) // 2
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
    cars = [dict(x=-40, v=3.2, y=834, c=P["car"]), dict(x=260, v=2.4, y=834, c=P["car3"]),
            dict(x=560, v=-2.8, y=856, c=P["car2"])]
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
        z = ease((f - 8) / 70)
        cw = 270 + 270 * z
        ch = cw * 16 / 9
        cx = 292 + (270 - 292) * z
        cy = 650 + (480 - 650) * z
        box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
        yield im.resize((OW, OH), Image.NEAREST, box=box), True


# ================================================================ SCENE 10
# 마지막: ♻ 위의 석유·플라스틱·불이 땅속 → 하늘로 한 줄로 펴짐.
# 땅속 석유는 줄어들고, 하늘에는 CO₂ 분자(O=C=O)가 쌓인다. 땅으로 돌아가는 화살표는 끊어짐.
S10_N = 166
S10_FADE = 134                   # 화면이 검게 꺼짐
S10_DRIP = 140                   # 위에서 석유 방울이 맺힘
S10_FALL = S10_N - 12            # 떨어지기 시작 → 영상 첫 프레임으로 그대로 이어짐
S10_ICON = (8, 12, 16)           # ♻ 꼭짓점에 아이콘이 톡톡
S10_GLITCH = 24                  # ♻ 지지직 → 꺼짐
S10_REVEAL = (28, 42)            # 땅속 단면이 드러남
S10_SLIDE = (32, 48)             # 삼각형 → 세로 한 줄
S10_ARROW = ((46, 52), (52, 58))
S10_BURN = 58
S10_CO2 = (60, 138, 3)           # CO₂ 분자: 시작, 끝, 간격
S10_BACK = (108, 126)            # 땅으로 돌아가려는 화살표
S10_BREAK = 126
S10_GROUND = 178
RC_X, RC_Y = 67, 92
V_POS = [(67, 213), (67, 162), (67, 106)]   # 석유(땅속) / 병(지면) / 불
DROP_HIT = 120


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

# 떨어지는 방울의 운동: 엔딩에서 12프레임 떨어진 속도/위치가 첫 장면 0프레임과 정확히 이어지도록.
# 엔딩: 위(DROP_HANG_Y)에서 12프레임 낙하 → 첫 장면: 이어서 6프레임 뒤 유전에 '똑'
DROP_HANG_Y = 9.5
_L, _H = 12, 6
DROP_A = (164 - DROP_HANG_Y) / (0.5 * _L * _L + _L * _H + 0.5 * _H * _H)   # 가속도
DROP_V0 = _L * DROP_A                                                    # 첫 프레임의 속도
DROP_Y0 = DROP_HANG_Y + 0.5 * DROP_A * _L * _L                           # 첫 프레임의 위치


def draw_falling_drop(im, y, v, cx=67, grow=1.0):
    d = ImageDraw.Draw(im)
    s = min(1.0, v / 16.5)
    dw = max(1, int((22 - 5 * s) * grow))
    dh = max(1, int((30 + 12 * s) * grow))
    paste(im, DROP.resize((dw, dh), Image.NEAREST), cx - dw / 2, y - dh / 2)
    if v > 5:
        for k in range(1, 4):
            yy = y - dh / 2 - k * 7
            d.line([cx, yy, cx, yy - 3], fill=P["oilhi"])




def s10_recycle_state(f):
    if f < S10_GLITCH:
        return 2
    pat = [2, 0, 2, 1, 0, 2, 0, 0, 1, 0, 0, 1, 0]
    i = f - S10_GLITCH
    return pat[i] if i < len(pat) else 0



def s10_layout():
    ic = recycle_icon(72, P["green"])
    w, h = ic.size
    tri = [(RC_X - w / 2 + 10, RC_Y + h / 2 - 10), (RC_X, RC_Y - h / 2 + 9),
           (RC_X + w / 2 - 10, RC_Y + h / 2 - 10)]
    cy = RC_Y + 3   # ♻ 모양이 가려지지 않게 바깥쪽으로
    tri = [(RC_X + (x - RC_X) * 1.45, cy + (y - cy) * 1.45) for x, y in tri]
    return ic, tri


def s10_ground():
    """지면 아래 단면 (석유 웅덩이는 매 프레임 따로 그림)."""
    if "s10g" in _cache:
        return _cache["s10g"]
    h = CH - S10_GROUND
    yy, xx = grid(h, CW)
    arr = np.zeros((h, CW, 3), np.float32)
    bands = [(0, C("#a87448")), (6, C("#8a5a3a")), (18, C("#6e4630")), (30, C("#553524")),
             (44, C("#3a281a"))]
    wav = yy + 2 * np.sin(xx * 0.15 + yy * 0.1) + 2 * (bayer(h, CW) - 0.5)
    for y0, c in bands:
        arr[wav >= y0] = c
    im = Image.fromarray(arr.astype(np.uint8))
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(3)
    for _ in range(26):
        x, y = rng.uniform(0, CW), rng.uniform(4, h - 2)
        rr = rng.uniform(1, 2.5)
        d.ellipse([x - rr, y - rr * 0.7, x + rr, y + rr * 0.7], fill=C("#9a7050") if y < 25 else C("#5e4430"))
    d.line([0, 0, CW, 0], fill=P["sand"])
    _cache["s10g"] = im
    return im


def co2_img(ang):
    """O=C=O 공-막대 모형 (글자 대신 기호)."""
    k = ("co2", round(ang, 1))
    if k in _cache:
        return _cache[k]
    S = 4   # 크게 그린 뒤 줄여서 또렷한 원을 얻음
    im = Image.new("RGBA", (20 * S, 20 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = cy = 10 * S
    dx, dy = math.cos(ang) * 6 * S, math.sin(ang) * 6 * S
    d.line([cx - dx, cy - dy, cx + dx, cy + dy], fill=C("#d8dce8") + (255,), width=2 * S)
    for sx, col, rad in ((-1, P["red"], 3.2), (1, P["red"], 3.2), (0, C("#4a4a56"), 3.4)):
        x, y = cx + sx * dx, cy + sx * dy
        d.ellipse([x - rad * S, y - rad * S, x + rad * S, y + rad * S], fill=col + (255,))
        d.ellipse([x - rad * S * 0.5 - S, y - rad * S * 0.5 - S, x - rad * S * 0.5 + S * 0.6,
                   y - rad * S * 0.5 + S * 0.6], fill=(255, 255, 255, 200))
    im = im.resize((20, 20), Image.NEAREST)
    a = np.asarray(im).copy()
    a[..., 3] = np.where(a[..., 3] > 100, 255, 0)
    im = Image.fromarray(a, "RGBA")
    _cache[k] = im
    return im


def s10_molecules():
    """분자마다 (태어나는 프레임, 도착 자리, 각도, 흔들림 위상)."""
    r = np.random.default_rng(1010)
    slots = []
    for row, y in enumerate((14, 30, 46, 62, 78)):
        xs = list(np.arange(14 + (row % 2) * 8, 126, 17))
        r.shuffle(xs)
        slots += [(float(x) + r.uniform(-3, 3), y + r.uniform(-3, 3)) for x in xs]
    out = []
    for i, t0 in enumerate(range(S10_CO2[0], S10_CO2[1], S10_CO2[2])):
        out.append((t0, slots[i % len(slots)], r.uniform(-0.6, 0.6), r.uniform(0, 6.28)))
    return out


S10_MOLS = s10_molecules()


def s10_back_pt(u):
    p0, c, p1 = (104, 92), (132, 150), (92, 208)
    x = (1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * c[0] + u * u * p1[0]
    y = (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * c[1] + u * u * p1[1]
    return x, y


def render_s10():
    r = np.random.default_rng(10)
    blobs = [(r.uniform(-10, 145), r.uniform(-20, 200), r.uniform(14, 26), i % 3)
             for i in range(40)]
    ic_on, tri = s10_layout()
    ic_dim = recycle_icon(72, P["green3"])
    ic_off = recycle_icon(72, P["green4"])
    ground = s10_ground()
    dimg = np.asarray(drop_img()).copy()
    rim = (dimg[..., :3] == np.array(P["oilhi"])).all(-1) & (dimg[..., 3] > 0)
    dimg[rim, :3] = P["steel2"]
    drop_s = Image.fromarray(dimg, "RGBA").resize((16, 22), Image.NEAREST)
    bottle_s = BOTTLE2.resize((15, 32), Image.NEAREST)
    fire = Fire(101, -6, 6, 9, rate=3, smoke_rate=0.0, lift=0.6, smoke_max=5, smoke_life=50)
    warm(fire, 20)
    crumbs = []
    for f in range(S10_N):
        fire.step()
        if f == S10_BURN:
            fire.burst(0, 4, 60, vx=(-1.6, 1.6), vy=(-4.5, -1.2))
            fire.rate = 8
        # 하늘: CO₂가 쌓일수록 탁해짐
        dirty = ease((f - S10_CO2[0]) / (S10_CO2[1] - S10_CO2[0]))
        sky = np.zeros((CH, CW, 3), np.float32)
        yy, _ = grid(CH, CW)
        top = np.array(lerp(P["black"], C("#3a2a2a"), dirty), np.float32)
        bot = np.array(lerp(P["night"], C("#2a2230"), dirty), np.float32)
        kk = np.floor(np.clip(yy / S10_GROUND, 0, 1) * 3 + bayer(CH, CW)) / 3
        sky[:] = top * (1 - kk[..., None]) + bot * kk[..., None]
        im = Image.fromarray(sky.astype(np.uint8))
        # 땅속 단면이 드러남
        rv = ease((f - S10_REVEAL[0]) / (S10_REVEAL[1] - S10_REVEAL[0]))
        if rv > 0:
            g = np.asarray(ground, np.float32)
            base = np.asarray(im, np.float32).copy()
            sub = base[S10_GROUND:]
            m = (bayer(CH - S10_GROUND, CW) < rv)[..., None]
            base[S10_GROUND:] = np.where(m, g, sub)
            im = Image.fromarray(base.astype(np.uint8))
        d = ImageDraw.Draw(im)
        # 앞 장면의 연기가 걷힘
        k = ease(f / 12)
        for bx, by, br, ci in blobs:
            rad = br * (1 - k) ** 1.2
            if rad >= 1:
                y = by - 30 * k
                d.ellipse([bx - rad, y - rad, bx + rad, y + rad],
                          fill=[P["smoke3"], P["smoke4"], P["oil"]][ci])
        # 땅속 석유 웅덩이: 타는 만큼 줄어듦
        px, py = V_POS[0]
        if rv > 0:
            shrink = ease((f - S10_BURN) / (S10_N - S10_BURN - 8))
            pw = max(3, int((44 * ease((f - S10_SLIDE[0]) / 14)) * (1 - 0.88 * shrink)))
            ph = max(1, int(10 * (1 - 0.7 * shrink)))
            if pw > 3:
                d.ellipse([px - pw - 1, py - ph - 1, px + pw + 1, py + ph + 1], fill=C("#1e150e"))
                d.ellipse([px - pw, py - ph, px + pw, py + ph], fill=P["oil"])
                d.line([px - pw // 2, py - ph // 2, px - pw // 2 + pw // 3, py - ph // 2], fill=P["oilhi"])
        # ♻
        st = s10_recycle_state(f)
        fade_in = ease((f - 2) / 8)
        fade_out = 1 - ease((f - S10_SLIDE[0]) / 12)
        if fade_in > 0 and fade_out > 0.25:
            ic = [ic_off, ic_dim, ic_on][st]
            if st == 2 and fade_in < 0.5:
                ic = ic_dim
            if fade_out < 1:
                ic = ic_off
            paste(im, ic, RC_X - ic.width / 2, RC_Y - ic.height / 2)
        # 아이콘: ♻ 꼭짓점 → 세로 한 줄
        m = ease((f - S10_SLIDE[0]) / (S10_SLIDE[1] - S10_SLIDE[0]))
        pos = [(tx + (lx - tx) * m, ty + (ly - ty) * m) for (tx, ty), (lx, ly) in zip(tri, V_POS)]
        # 위로 가는 화살표 + 그 위를 타고 올라가는 석유 방울
        spans = [(V_POS[0][1] - 10, V_POS[1][1] + 19), (V_POS[1][1] - 19, V_POS[2][1] + 15)]
        for i, ((fa, fb), (y0, y1)) in enumerate(zip(S10_ARROW, spans)):
            kk = min(1.0, max(0.0, (f - fa) / (fb - fa)))
            if kk <= 0:
                continue
            ye = y0 + (y1 - y0) * kk
            d.line([67, y0, 67, ye], fill=P["white"], width=2)
            if kk >= 1:
                d.polygon([(67.5, y1 - 2), (63, y1 + 4), (72, y1 + 4)], fill=P["white"])
                if f >= S10_BURN - 4:
                    L = y0 - y1
                    for j in range(3):
                        yy0 = y0 - ((f * 1.6 + j * L / 3) % L)
                        d.rectangle([66, yy0 - 1, 68, yy0 + 1], fill=P["oil"])
        # 땅으로 돌아가려는 화살표 → 중간에 끊어짐
        if S10_BACK[0] <= f < S10_BREAK:
            pg = 0.5 * ease((f - S10_BACK[0]) / (S10_BACK[1] - S10_BACK[0]))
            if not (f > S10_BREAK - 5 and f % 2):
                n = int(pg / 0.02)
                for i in range(n):
                    if (i // 2) % 2 == 0:
                        x, y = s10_back_pt(i * 0.02)
                        d.rectangle([x, y, x + 1, y + 1], fill=P["steel2"])
                (hx, hy), (qx, qy) = s10_back_pt(pg), s10_back_pt(max(0, pg - 0.03))
                ang = math.atan2(hy - qy, hx - qx)
                d.polygon([(hx + 4 * math.cos(ang), hy + 4 * math.sin(ang)),
                           (hx + 4 * math.cos(ang + 2.4), hy + 4 * math.sin(ang + 2.4)),
                           (hx + 4 * math.cos(ang - 2.4), hy + 4 * math.sin(ang - 2.4))],
                          fill=P["steel2"])
        if f == S10_BREAK:
            n = int(0.5 / 0.02)
            for i in range(n + 2):
                if (i // 2) % 2 == 0 or i >= n:
                    x, y = s10_back_pt(min(i, n) * 0.02)
                    crumbs.append([x, y, r.uniform(-0.4, 0.4), r.uniform(-0.6, 0.2), 0])
        for c in crumbs:
            c[0] += c[2]
            c[1] += c[3]
            c[3] += 0.12
            c[4] += 1
        crumbs = [c for c in crumbs if c[4] < 26]
        for c in crumbs:
            col = [P["steel2"], P["smoke1"], P["smoke2"], P["smoke3"]][min(3, c[4] // 7)]
            d.rectangle([c[0], c[1], c[0] + 1, c[1] + 1], fill=col)
        # 아이콘 그리기
        for i, ((x, y), t0) in enumerate(zip(pos, S10_ICON)):
            if f < t0:
                continue
            sc = min(1.0, 0.3 + (f - t0) / 4) * (1 + 0.25 * math.sin(min(1, (f - t0) / 5) * math.pi))
            if i == 0:
                # 석유 방울은 땅속 웅덩이로 스며들며 사라짐
                if m >= 1:
                    continue
                sc *= 1 - 0.6 * m
                img = drop_s
            elif i == 1:
                img = bottle_s
            else:
                fire.draw_smoke(d, x, y)
                rect(d, x - 7, y + 9, x + 7, y + 11, P["fire4"])
                fire.draw_fire(d, x, y)
                continue
            w, h = max(1, int(img.width * sc)), max(1, int(img.height * sc))
            paste(im, img.resize((w, h), Image.NEAREST), x - w / 2, y - h / 2)
        # CO₂ 분자: 불에서 나와 하늘에 쌓임
        fx, fy = V_POS[2]
        for t0, (sx, sy), ang, ph in S10_MOLS:
            if f < t0:
                continue
            age = f - t0
            u = ease(age / 30)
            x = fx + (sx - fx) * u + 4 * math.sin(age * 0.25 + ph) * (1 - u)
            y = fy - 8 + (sy - fy + 8) * u
            if u >= 1:
                x += math.sin(f * 0.1 + ph) * 0.8
                y += math.cos(f * 0.08 + ph) * 0.8
            mi = co2_img(ang + 0.15 * math.sin(f * 0.07 + ph))
            sc = min(1.0, 0.4 + age / 6)
            if sc < 1:
                mi = mi.resize((max(1, int(20 * sc)), max(1, int(20 * sc))), Image.NEAREST)
            paste(im, mi, x - mi.width / 2, y - mi.height / 2)
        arr = np.asarray(im, np.float32).copy()
        if st == 2 and fade_in > 0 and f < S10_SLIDE[0]:
            glow(arr, RC_X, RC_Y, 60, P["green"], 0.4 * fade_in, mix=0.4)
        if f >= S10_ICON[2]:
            x, y = pos[2]
            g = 0.45 + (0.35 if f >= S10_BURN else 0) + 0.05 * math.sin(f * 1.3)
            glow(arr, x, y, 38 + (22 if f >= S10_BURN else 0), P["glow"], g, mix=0.5)
        # 끝: 화면이 검게 꺼지고, 위에서 석유 방울이 맺혀 떨어짐 (첫 장면으로 루프)
        if f >= S10_FADE:
            k = ease((f - S10_FADE) / 14)
            m = (bayer(CH, CW) < k)[..., None]
            arr = np.where(m, np.array(P["black"], np.float32), arr)
        im = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
        if f >= S10_DRIP:
            d = ImageDraw.Draw(im)
            if f < S10_FALL:
                g = ease((f - S10_DRIP) / 12)
                y = DROP_HANG_Y - 6 * (1 - g)
                d.line([67, 0, 67, y - 10], fill=P["oilhi"], width=2)   # 맺히는 물줄기
                draw_falling_drop(im, y, 0, grow=0.4 + 0.6 * g)
            else:
                kf = f - S10_FALL
                draw_falling_drop(im, DROP_HANG_Y + 0.5 * DROP_A * kf * kf, DROP_A * kf)
        yield im


# ================================================================ 공통 (앞부분)
# 앞부분 장면은 모두 135x240 캔버스 → 8배 확대.
CW, CH = 135, 240

P.update(
    skin=C("#f2c29a"), hair=C("#2a1f1c"), shirt=C("#2fa39a"), shirt2=C("#1f7a73"),
    pants=C("#2b3150"), shoe=C("#151520"), heart=C("#ff5a7a"),
    sand=C("#c8945a"), wood=C("#8a5a3a"), wood2=C("#6a4029"), wood3=C("#4a2c1c"),
    roomwall=C("#5a4a6a"), roomwall2=C("#4c3e5c"), tile=C("#8fa6b8"), tile2=C("#7a92a6"),
    water=C("#6ac8f5"), day1=C("#7ec8f0"), day2=C("#d8f0f8"), facade=C("#cdd2de"),
    facade2=C("#a9b0c2"), leaf=C("#3a9a4a"), leaf2=C("#2a7038"), cloud=C("#f4f8fc"),
    red=C("#e04a3a"), blue=C("#3a7ad2"), yellow=C("#f0c040"), coffee=C("#7a4a2a"),
)


def rect(d, x0, y0, x1, y1, fill):
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    d.rectangle([x0, y0, x1, y1], fill=fill)


def vgrad(h, w, stops, steps=2):
    """세로 그라디언트를 Bayer 디더링으로 계단지게."""
    yy, _ = grid(h, w)
    k = np.clip(yy / max(1, h - 1), 0, 1) * (len(stops) - 1)
    k = np.floor(k * steps + bayer(h, w)) / steps
    out = np.zeros((h, w, 3), np.float32)
    for i, c in enumerate(stops):
        wgt = np.clip(1 - np.abs(k - i), 0, 1)
        out += wgt[..., None] * np.array(c, np.float32)
    return out


def bottle_sprite(label):
    k = ("bottle", label)
    if k not in _cache:
        a = np.asarray(BOTTLE2).copy()
        g = (a[..., :3] == np.array(P["green"])).all(-1)
        a[g, :3] = label
        _cache[k] = Image.fromarray(a, "RGBA")
    return _cache[k]


CUP = sprite([
    ".....r..",
    "....r...",
    ".wwwwww.",
    "wwwwwwww",
    ".bwwwwb.",
    ".bcccwb.",
    ".bcccwb.",
    "..bccb..",
    "..bccb..",
    "..bbbb..",
], {"r": P["red"], "w": P["white"], "b": P["bottle2"], "c": P["coffee"]}).resize((12, 15), Image.NEAREST)
BOX = sprite([
    ".bbbbbbbbbb.",
    "bwwwwwwwwwwb",
    "kkkkkkkkkkkk",
    ".kkkkkkkkkk.",
    ".kkkkkkkkkk.",
    ".kkkkkkkkkk.",
    "..kkkkkkkk..",
], {"b": P["bottle2"], "w": P["bottle"], "k": C("#1c1c24")}).resize((16, 9), Image.NEAREST)
BAG = sprite([
    ".ww....ww.",
    ".w.w..w.w.",
    ".w..ww..w.",
    "wwwwwwwwww",
    "wbwwwwwwbw",
    "wwwwwwwwww",
    "wwwwbwwwww",
    "wwwwwwwwww",
    "wbwwwwwwbw",
    "wwwwwwwwww",
    ".wwwwwwww.",
], {"w": C("#e8eef2"), "b": C("#b8c4cc")}).resize((14, 15), Image.NEAREST)
HEART = sprite([
    ".hh.hh.",
    "hhhhhhh",
    "hhhhhhh",
    ".hhhhh.",
    "..hhh..",
    "...h...",
], {"h": P["heart"]})

PERSON_ROWS = [
    "...hhhhhh...",
    "..hhhhhhhh..",
    "..hhsssssh..",
    "..hsesssse..",
    "..hsssssss..",
    "...ssssss...",
    ".....ss.....",
    "...tttttt...",
    "..tttttttt..",
    "..tttttttt..",
    "..tttttttt..",
    "..tttttttt..",
    "...pppppp...",
    "...pp..pp...",
    "...pp..pp...",
    "...pp..pp...",
    "..kkk..kkk..",
    "..kkk..kkk..",
]
_pc = {"h": P["hair"], "s": P["skin"], "e": P["hair"], "t": P["shirt"], "p": P["pants"],
       "k": P["shoe"]}
PERSON = sprite(PERSON_ROWS, _pc)
PERSON_BLINK = sprite([r.replace("e", "s") for r in PERSON_ROWS], _pc)


def draw_person(im, x, y, s=1, f=0, rows=18, arms=None):
    """x,y = 왼쪽 위. arms: [(목표x, 목표y), ...] 오른팔/왼팔 손 위치 (캔버스 좌표)."""
    spr = PERSON_BLINK if f % 70 in (0, 1, 2) else PERSON
    spr = spr.crop((0, 0, 12, rows)).resize((12 * s, rows * s), Image.NEAREST)
    d = ImageDraw.Draw(im)
    if arms is None:
        arms = [(x + 1.5 * s, y + 12.5 * s), (x + 10.5 * s, y + 12.5 * s)]
    shoulders = [(x + 2.5 * s, y + 8 * s), (x + 9.5 * s, y + 8 * s)]
    paste(im, spr, x, y)
    for (sx, sy), (hx, hy) in zip(shoulders, arms):
        d.line([sx, sy, hx, hy], fill=P["shirt2"], width=max(1, int(1.6 * s)))
        rect(d, hx - s / 2, hy - s / 2, hx + s / 2, hy + s / 2, P["skin"])


def star(d, x, y, r, col=None):
    col = col or P["white"]
    d.line([x - r, y, x + r, y], fill=col)
    d.line([x, y - r, x, y + r], fill=col)


def sparkles(d, f, pts, f0=0):
    for i, (x, y) in enumerate(pts):
        ph = (f - f0 + i * 5) % 16
        if ph < 10:
            star(d, x, y, 1 + (ph < 5) + (ph < 2), P["white"] if i % 2 else P["fire1"])


# ================================================================ SCENE 0
# 검은 화면, 석유 방울 하나가 떨어짐 → 떨어진 곳이 땅속 유전
S0_N = 26
S0_HIT = 6
S0_POOL_Y = 172


def render_s0():
    under = np.asarray(s1_view(0, s1_world()), np.float32)
    cx = 67
    for f in range(S0_N):
        arr = np.zeros((CH, CW, 3), np.float32) + np.array(P["black"], np.float32)
        if f > S0_HIT:
            k = ease((f - S0_HIT - 1) / 12)
            m = (bayer(CH, CW) < k)[..., None]
            arr = np.where(m, under, arr)
        im = Image.fromarray(arr.astype(np.uint8))
        d = ImageDraw.Draw(im)
        if f < S0_HIT:
            y = DROP_Y0 + DROP_V0 * f + 0.5 * DROP_A * f * f
            draw_falling_drop(im, y, DROP_V0 + DROP_A * f, cx)
        elif f < S0_HIT + 18:
            t = (f - S0_HIT) / 18
            rw, rh = 5 + 44 * t, 2 + 6 * t
            d.ellipse([cx - rw, S0_POOL_Y - rh, cx + rw, S0_POOL_Y + rh],
                      outline=lerp(P["oilhi2"], P["oilhi"], t))
        yield im


# ================================================================ SCENE 1
# 땅속 유전 → 파이프로 석유가 올라감 → 카메라 위로 → 노을 속 펌프잭
S1_N = 60
S1_RISE = 30
S1_SURF = 150


def s1_world():
    if "s1w" in _cache:
        return _cache["s1w"]
    h = 480
    arr = np.zeros((h, CW, 3), np.float32)
    arr[:S1_SURF] = vgrad(S1_SURF, CW, [P["sky1"], P["sky2"], P["sky3"], P["sky4"]], 2)
    yy, xx = grid(h, CW)
    bands = [(S1_SURF, C("#a87448")), (172, C("#8a5a3a")), (205, C("#6e4630")),
             (250, C("#7a5236")), (300, C("#553524")), (350, C("#46301f")), (395, C("#2e2016"))]
    wav = yy + 3 * np.sin(xx * 0.12 + yy * 0.05) + 2 * (bayer(h, CW) - 0.5)
    for y0, c in bands:
        arr[wav >= y0] = c
    im = Image.fromarray(arr.astype(np.uint8))
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(1)
    for _ in range(70):
        x, y = rng.uniform(0, CW), rng.uniform(S1_SURF + 6, 470)
        r = rng.uniform(1, 3)
        d.ellipse([x - r, y - r * 0.7, x + r, y + r * 0.7], fill=C("#9a7050") if y < 300 else C("#5e4430"))
    # 해
    d.ellipse([92, 104, 116, 128], fill=P["fire1"])
    d.rectangle([0, S1_SURF - 14, CW, S1_SURF], fill=P["sky4"])
    # 먼 언덕
    for x in range(CW):
        hh = 6 + 4 * math.sin(x * 0.07) + 3 * math.sin(x * 0.19)
        d.line([x, S1_SURF - hh, x, S1_SURF], fill=C("#7a4a3a"))
    d.line([0, S1_SURF, CW, S1_SURF], fill=P["sand"])
    # 유전 (석유 웅덩이)
    py = 240 + S0_POOL_Y
    d.ellipse([4, py - 22, 131, py + 20], fill=C("#1e150e"))
    d.ellipse([8, py - 18, 127, py + 16], fill=P["oil"])
    d.line([30, py - 10, 52, py - 10], fill=P["oilhi"])
    d.line([80, py - 4, 92, py - 4], fill=P["oilhi"])
    # 파이프
    rect(d, 57, S1_SURF - 4, 64, py - 10, P["steel3"])
    d.line([58, S1_SURF, 58, py - 10], fill=P["steel"])
    rect(d, 53, S1_SURF - 10, 68, S1_SURF - 2, P["steel"])
    _cache["s1w"] = im
    return im


def draw_pumpjack(d, f):
    col, col2 = C("#1a1420"), C("#2c2434")
    a = 0.2 * math.sin(f * 2 * math.pi / 30)
    px, py = 94, 108
    # A자 받침
    d.line([84, S1_SURF, px, py], fill=col, width=3)
    d.line([106, S1_SURF, px, py], fill=col, width=3)
    rect(d, 74, S1_SURF - 3, 126, S1_SURF, col)
    # 빔
    lx, ly = px - 34 * math.cos(a), py + 34 * math.sin(a)
    rx, ry = px + 22 * math.cos(a), py - 22 * math.sin(a)
    d.line([lx, ly, rx, ry], fill=col, width=4)
    # 말머리
    d.polygon([(lx - 3, ly - 6), (lx + 5, ly - 5), (lx + 4, ly + 8), (lx - 3, ly + 9)], fill=col)
    # 로드
    d.line([lx - 2, ly + 9, 60, S1_SURF - 10], fill=col2, width=1)
    # 크랭크 + 평형추
    cx, cy = 118, 132
    ca = f * 2 * math.pi / 30
    kx, ky = cx + 8 * math.cos(ca), cy + 8 * math.sin(ca)
    d.line([kx, ky, rx, ry], fill=col, width=2)
    d.ellipse([kx - 6, ky - 6, kx + 6, ky + 6], fill=col)
    rect(d, cx - 3, cy, cx + 3, S1_SURF, col)
    d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=col2)


def s1_view(f, world):
    im = world.copy()
    d = ImageDraw.Draw(im)
    py = 240 + S0_POOL_Y - 10
    k = min(1.0, (f / S1_RISE) ** 1.6)
    top = py - (py - S1_SURF) * k
    rect(d, 59, top, 62, py, P["oil"])
    for y in range(int(py) - ((f * 7) % 12), int(top), -12):
        d.line([60, y, 60, y - 4], fill=P["oilhi"])
    draw_pumpjack(d, f)
    # 지상으로 솟구치는 석유
    if f >= S1_RISE:
        r = np.random.default_rng(17)
        for i in range(18):
            vx, vy = r.uniform(-1.6, 1.6), r.uniform(-4.5, -2.2)
            age = (f - S1_RISE - i * 0.7) % 16
            if f - S1_RISE - i * 0.7 < 0:
                continue
            x = 60 + vx * age
            y = S1_SURF - 10 + vy * age + 0.28 * age * age
            if y < S1_SURF:
                rect(d, x, y, x + 1, y + 1, P["oil"] if i % 3 else P["oilhi"])
    cam = min(240, max(0, top - 150))
    return im.crop((0, int(cam), CW, int(cam) + CH))


def render_s1():
    world = s1_world()
    for f in range(S1_N):
        yield s1_view(f, world)


# ================================================================ SCENE 2
# 정유공장: 검은 석유가 들어가고 하얀 플라스틱 알갱이가 쏟아져 나옴
S2_N = 48


def s2_static():
    arr = vgrad(200, CW, [C("#6aa0c8"), C("#a8c4d4"), C("#e0d0b0")], 2)
    im = Image.new("RGB", (CW, CH), C("#4a4a56"))
    im.paste(Image.fromarray(arr.astype(np.uint8)), (0, 0))
    d = ImageDraw.Draw(im)
    for x in range(-10, CW, 18):
        d.line([x, 200, x - 12, CH], fill=C("#3e3e4a"))
    d.line([0, 200, CW, 200], fill=C("#6a6a78"))
    # 탑들
    for x0, x1, y0 in ((10, 26, 46), (32, 42, 78), (46, 54, 104)):
        rect(d, x0, y0, x1, 200, P["steel"])
        d.line([x0 + 1, y0, x0 + 1, 200], fill=P["steel2"])
        for y in range(y0 + 10, 200, 18):
            rect(d, x0 - 2, y, x1 + 2, y + 1, P["steel3"])
        d.ellipse([x0, y0 - 4, x1, y0 + 4], fill=P["steel2"])
    # 구형 탱크
    for x0 in (98,):
        rect(d, x0 + 4, 130, x0 + 6, 200, P["steel3"])
        rect(d, x0 + 24, 130, x0 + 26, 200, P["steel3"])
        d.ellipse([x0, 96, x0 + 30, 132], fill=P["steel2"])
        d.arc([x0 + 4, 100, x0 + 26, 128], 200, 280, fill=P["white"])
    # 배관
    rect(d, 26, 120, 100, 123, P["steel3"])
    rect(d, 42, 150, 100, 153, P["steel3"])
    # 플레어 스택
    rect(d, 126, 30, 128, 200, P["steel3"])
    # 처리 설비
    rect(d, 58, 150, 92, 196, P["steel"])
    rect(d, 58, 150, 92, 152, P["steel2"])
    rect(d, 62, 158, 88, 170, P["steel3"])
    # 석유 들어가는 관
    rect(d, 0, 182, 58, 188, P["steel3"])
    # 알갱이 나오는 슈트
    d.polygon([(90, 176), (96, 172), (108, 186), (102, 190)], fill=P["steel2"])
    return im


def render_s2():
    base = s2_static()
    flare = Fire(21, 125, 129, 30, rate=3, smoke_rate=0.3, lift=0.6, smoke_max=5, smoke_life=50)
    steam = Fire(22, 12, 24, 44, rate=0, smoke_rate=0.5, lift=0.5, smoke_max=8, smoke_life=70,
                 smoke_cols=[P["cloud"], P["day2"], C("#c8d4dc"), C("#b0bcc8")])
    warm(flare, 30)
    warm(steam, 80)
    r = np.random.default_rng(23)
    pellets = []
    for f in range(S2_N):
        flare.step()
        steam.step()
        im = base.copy()
        d = ImageDraw.Draw(im)
        steam.draw_smoke(d)
        flare.draw_smoke(d)
        flare.draw_fire(d)
        # 들어가는 석유
        rect(d, 0, 184, 57, 186, P["oil"])
        for x in range((f * 2) % 10 - 10, 57, 10):
            d.line([x, 185, x + 3, 185], fill=P["oilhi"])
        # 램프
        for i, x in enumerate((65, 72, 79)):
            on = (f // 6 + i) % 3 == 0
            d.point([(x, 164)], fill=P["green"] if on else P["steel"])
        # 알갱이
        if f > 3:
            for _ in range(6):
                pellets.append([104 + r.uniform(-2, 2), 188, r.uniform(-0.4, 0.6), r.uniform(0, 0.6)])
        for p in pellets:
            p[0] += p[2]
            p[1] += p[3]
            p[3] += 0.35
        pellets = [p for p in pellets if p[1] < 200]
        k = ease((f - 4) / 40)
        if k > 0:
            pw, ph = 4 + 20 * k, 1 + 9 * k
            d.ellipse([108 - pw, 201 - ph, 108 + pw, 201 + ph], fill=P["bottle2"])
            d.ellipse([108 - pw + 2, 201 - ph + 1, 108 + pw - 2, 201 + ph - 2], fill=P["white"])
            rr = np.random.default_rng(5)
            for _ in range(int(20 * k)):
                x = 108 + rr.uniform(-pw + 3, pw - 3)
                y = 201 - rr.uniform(0, ph - 1)
                d.point([(x, y)], fill=P["bottle2"])
        for p in pellets:
            d.point([(p[0], p[1])], fill=P["white"])
        yield im


# ================================================================ SCENE 3
# 성형 공장: 알갱이 → 병, 컵, 배달용기, 비닐이 뽁뽁 (점점 빨라짐). 마지막이 우리 병.
S3_N = 72
S3_V = 3.2
S3_HERO = 52
S3_FREEZE = 58


def s3_spawns():
    out, t, i = [], 4, 0
    kinds = ["bottle_r", "cup", "box", "bag", "bottle_b", "cup", "bag", "box", "bottle_y",
             "cup", "box", "bag", "bottle_r", "box", "cup", "bag", "bottle_b", "box"]
    while t < 48:
        out.append((int(t), kinds[i % len(kinds)]))
        t += max(2.4, 8 - i * 0.75)
        i += 1
    out.append((S3_HERO, "hero"))
    return out


S3_SPAWNS = s3_spawns()


def product_img(kind):
    return {"bottle_r": bottle_sprite(P["red"]), "bottle_b": bottle_sprite(P["blue"]),
            "bottle_y": bottle_sprite(P["yellow"]), "hero": BOTTLE2, "cup": CUP, "box": BOX,
            "bag": BAG}[kind]


def s3_static():
    im = Image.new("RGB", (CW, CH), C("#34324a"))
    d = ImageDraw.Draw(im)
    for y in range(20, 200, 30):
        d.line([0, y, CW, y], fill=C("#3c3a54"))
    rect(d, 0, 200, CW, CH, P["floor"])
    d.line([0, 200, CW, 200], fill=P["wall3"])
    # 호퍼
    d.polygon([(8, 36), (54, 36), (38, 74), (24, 74)], fill=P["steel"])
    d.polygon([(12, 38), (50, 38), (48, 44), (14, 44)], fill=P["white"])
    rect(d, 24, 74, 38, 82, P["steel3"])
    # 기계
    rect(d, 6, 82, 60, 196, P["steel"])
    rect(d, 6, 82, 60, 84, P["steel2"])
    rect(d, 12, 92, 40, 116, P["steel3"])
    rect(d, 14, 94, 38, 114, C("#1a2a2a"))
    for x in range(14, 58, 8):
        rect(d, x, 190, x + 4, 196, P["steel3"])
    # 프레스 기둥
    rect(d, 60, 96, 82, 100, P["steel3"])
    # 컨베이어
    rect(d, 60, 158, CW, 164, P["steel3"])
    for x in range(70, CW, 30):
        rect(d, x, 164, x + 3, 200, P["steel3"])
    return im


def render_s3():
    base = s3_static()
    r = np.random.default_rng(31)
    falling = []
    for f in range(S3_N):
        # 우리 병이 나오면 시간이 멈춘 듯 느려짐 (주인공 소개)
        ft = f if f < S3_FREEZE else S3_FREEZE + (f - S3_FREEZE) * 0.1
        im = base.copy()
        d = ImageDraw.Draw(im)
        # 호퍼로 떨어지는 알갱이
        for _ in range(3):
            falling.append([r.uniform(16, 46), -2, r.uniform(1.5, 3)])
        for p in falling:
            p[1] += p[2]
        falling = [p for p in falling if p[1] < 40]
        for p in falling:
            d.point([(p[0], p[1])], fill=P["white"])
        # 화면 데이터
        rr = np.random.default_rng(f // 3)
        for y in range(96, 114, 3):
            w = int(rr.integers(4, 22))
            d.line([16, y, 16 + w, y], fill=P["green"])
        # 프레스: 생산 직전 꽝
        last = max([s for s, _ in S3_SPAWNS if s <= ft + 2] or [-99])
        k = ft - (last - 2)
        press = 34 if 0 <= k < 3 else 22 + min(12, max(0, k - 3) * 2) if k >= 0 else 22
        press = min(press, 34)
        rect(d, 64, 100, 78, 100 + press, P["steel2"])
        rect(d, 62, 100 + press, 80, 104 + press, P["steel"])
        # 벨트
        sh = int(ft * S3_V) % 8
        rect(d, 60, 156, CW, 158, P["belt"])
        for x in range(60 - 8 + sh, CW, 8):
            d.line([max(60, x), 157, max(60, x + 3), 157], fill=P["belt2"])
        # 제품
        for s, kind in S3_SPAWNS:
            if ft < s:
                continue
            img = product_img(kind)
            age = ft - s
            x = 64 + age * S3_V
            hop = -8 * math.sin(min(1, age / 6) * math.pi) if age < 6 else 0
            paste(im, img, x, 156 - img.height + hop)
            if kind == "hero":
                hero = (x, 156 - img.height + hop)
        if f >= S3_FREEZE:   # 주변은 어둡게, 우리 병만 밝게
            arr = np.asarray(im, np.float32).copy()
            tint(arr, P["black"], 0.45 * ease((f - S3_FREEZE) / 4))
            im = Image.fromarray(arr.astype(np.uint8))
            d = ImageDraw.Draw(im)
            paste(im, BOTTLE2, *hero)
            hx, hy = hero
            sparkles(d, f, [(hx - 4, hy + 2), (hx + 16, hy + 8), (hx + 12, hy - 4),
                            (hx - 2, hy + 20)], S3_FREEZE)
        yield im


# ================================================================ SCENE 4
# 방: 창밖은 낮↔밤이 빠르게 반복, 플라스틱이 계속 쌓임
S4_N = 60


def s4_items():
    r = np.random.default_rng(41)
    kinds = ["box", "cup", "bottle_r", "bag", "box", "bottle_b", "cup", "box", "bag",
             "bottle_y", "box", "cup", "bag", "box", "bottle_r", "cup", "box", "bag",
             "bottle_b", "box", "cup", "bag", "box", "bottle_y", "box", "bag"]
    items, piles = [], {}
    slots = [(16, 150), (28, 150), (84, 150), (94, 150), (104, 200), (116, 200), (126, 200),
             (8, 200), (20, 200), (96, 200), (110, 200)]
    for i, kd in enumerate(kinds):
        sx, sy = slots[i % len(slots)]
        img = product_img(kd)
        h = piles.get((sx, sy), 0)
        x = sx + r.uniform(-3, 3) - img.width / 2
        y = sy - h - img.height
        piles[(sx, sy)] = h + img.height * 0.7
        items.append((2 + i * 2.1, img, x, y))
    return items


S4_ITEMS = s4_items()


def s4_sky(phase):
    stops = [(0.0, P["day1"]), (0.2, P["day1"]), (0.33, C("#f0a060")), (0.5, C("#141c3c")),
             (0.7, C("#141c3c")), (0.85, C("#c890b0")), (1.0, P["day1"])]
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if a <= phase <= b:
            return lerp(ca, cb, (phase - a) / (b - a or 1))
    return P["day1"]


def render_s4():
    for f in range(S4_N):
        phase = (f / S4_N * 3.0 + 0.05) % 1
        night = 0.5 - 0.5 * math.cos(2 * math.pi * phase)
        im = Image.new("RGB", (CW, CH), P["roomwall"])
        d = ImageDraw.Draw(im)
        for x in range(0, CW, 12):
            d.line([x, 0, x, 200], fill=P["roomwall2"])
        # 창
        wx0, wy0, wx1, wy1 = 74, 28, 124, 84
        rect(d, wx0 - 3, wy0 - 3, wx1 + 3, wy1 + 3, P["wood2"])
        rect(d, wx0, wy0, wx1, wy1, s4_sky(phase))
        ang = phase * 2 * math.pi
        bx, by = 99 - 26 * math.cos(ang * 2 % (2 * math.pi) / 2), 84 - 46 * abs(math.sin(ang))
        inside = wx0 + 4 < bx < wx1 - 4 and by < wy1 - 4
        if phase < 0.42 and inside:
            rect(d, bx - 4, by - 4, bx + 4, by + 4, P["fire1"])
        elif 0.45 < phase < 0.95 and inside:
            d.ellipse([bx - 4, by - 4, bx + 4, by + 4], fill=C("#f0f0d0"))
            d.ellipse([bx - 2, by - 5, bx + 5, by + 2], fill=s4_sky(phase))
        # 창밖 도시
        for i, (x, h) in enumerate([(74, 14), (84, 22), (96, 10), (104, 26), (116, 16)]):
            rect(d, x, wy1 - h, x + 10, wy1, lerp(C("#6a7a9a"), C("#1a1e30"), night))
            if night > 0.5:
                d.point([(x + 3, wy1 - h + 4), (x + 6, wy1 - h + 9)], fill=P["win"])
        d.line([99, wy0, 99, wy1], fill=P["wood2"])
        d.line([wx0, 56, wx1, 56], fill=P["wood2"])
        # 바닥
        rect(d, 0, 200, CW, CH, P["wood2"])
        for y in range(204, CH, 8):
            d.line([0, y, CW, y], fill=P["wood3"])
        # 사람 (앉아 있음)
        draw_person(im, 36, 124, s=2, f=f, rows=14, arms=[(40, 150), (62, 150)])
        # 테이블
        rect(d, 4, 150, 112, 155, P["wood"])
        rect(d, 4, 155, 112, 157, P["wood3"])
        rect(d, 10, 157, 13, 200, P["wood3"])
        rect(d, 103, 157, 106, 200, P["wood3"])
        # 우리 병
        paste(im, BOTTLE2, 58, 124)
        # 쌓이는 플라스틱
        for t0, img, x, y in S4_ITEMS:
            if f >= t0:
                age = f - t0
                s = min(1.0, 0.4 + age / 4)
                w, h = max(1, int(img.width * s)), max(1, int(img.height * s))
                paste(im, img.resize((w, h), Image.NEAREST), x + (img.width - w) / 2, y + img.height - h)
        arr = np.asarray(im, np.float32).copy()
        tint(arr, C("#0a1030"), 0.42 * night)
        if night > 0.55:
            glow(arr, 30, 20, 120, C("#ffd27a"), 0.5 * (night - 0.5) * 2, mix=0.4)
        im = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        d.line([30, 0, 30, 14], fill=P["steel3"])
        rect(d, 26, 14, 34, 18, P["win"] if night > 0.55 else P["steel"])
        yield im


# ================================================================ SCENE 5
# 부엌: 병을 헹궈서 ♻ 분리수거함에 쏙. 반짝, 하트.
S5_N = 72
S5_TAP_OFF, S5_THROW, S5_LAND = 18, 22, 40
BIN_X, BIN_Y = 102, 205


def draw_bin(im, x, y, bounce=0, big=True):
    d = ImageDraw.Draw(im)
    y = y - bounce
    rect(d, x, y - 30, x + 24, y, P["green2"])
    rect(d, x - 2, y - 34, x + 26, y - 29, P["green"])
    d.line([x + 2, y - 26, x + 2, y - 2], fill=P["green"])
    icon = recycle_icon(17, P["white"])
    paste(im, icon, x + 12 - icon.width / 2, y - 16 - icon.height / 2)


def render_s5():
    r = np.random.default_rng(51)
    drops = []
    for f in range(S5_N):
        im = Image.new("RGB", (CW, CH), P["tile"])
        d = ImageDraw.Draw(im)
        for y in range(0, 178, 10):
            d.line([0, y, CW, y], fill=P["tile2"])
        for x in range(0, CW, 10):
            d.line([x, 0, x, 178], fill=P["tile2"])
        # 창 + 화분
        rect(d, 54, 40, 112, 92, P["wood2"])
        rect(d, 57, 43, 109, 89, P["day1"])
        d.ellipse([62, 70, 90, 96], fill=P["cloud"])
        rect(d, 52, 92, 114, 96, P["wood"])
        rect(d, 92, 82, 102, 92, P["red"])
        d.ellipse([88, 70, 106, 84], fill=P["leaf"])
        # 바닥
        rect(d, 0, BIN_Y, CW, CH, P["wood2"])
        for y in range(BIN_Y + 4, CH, 8):
            d.line([0, y, CW, y], fill=P["wood3"])
        # 싱크대
        rect(d, 40, 178, 98, BIN_Y, C("#d8dce4"))
        rect(d, 40, 176, 98, 179, P["steel2"])
        rect(d, 52, 176, 82, 179, P["steel3"])
        d.line([69, 182, 69, BIN_Y - 3], fill=P["steel2"])
        # 수도꼭지
        rect(d, 86, 150, 89, 177, P["steel2"])
        rect(d, 66, 148, 89, 151, P["steel2"])
        rect(d, 66, 151, 68, 154, P["steel"])
        # 물
        if f < S5_TAP_OFF:
            for _ in range(3):
                drops.append([67 + r.uniform(-1, 1), 155, r.uniform(-0.2, 0.2), 2.5])
        for p in drops:
            p[0] += p[2]
            p[1] += p[3]
            p[3] += 0.2
            if 158 < p[1] < 162 and f < S5_THROW and abs(p[2]) < 0.5 and r.random() < 0.3:
                p[2] = r.uniform(-1.6, 1.6)
                p[3] = -r.uniform(0.5, 1.5)
        drops = [p for p in drops if p[1] < 177]
        # 병 위치
        if f < S5_THROW:
            bx, by = 61 + math.sin(f * 0.6) * 1.0, 156
            ang = 0
            hand = (bx + 2, by + 14)
        elif f < S5_LAND:
            t = (f - S5_THROW) / (S5_LAND - S5_THROW)
            bx = 61 + (BIN_X + 6 - 61) * t
            by = 156 - 40 * math.sin(t * math.pi) + (BIN_Y - 46 - 156) * t
            ang = -360 * t
            hand = (48 + 8 * (1 - t), 150 - 10 * (1 - t))
        else:
            bx = None
            hand = (40, 170)
        draw_person(im, 6, 151, s=3, f=f, arms=[(12, 188), hand])
        for p in drops:
            rect(d, p[0], p[1], p[0], p[1] + 1, P["water"] if int(p[1]) % 3 else P["white"])
        bounce = 2 if S5_LAND <= f < S5_LAND + 4 else 0
        if bx is not None and S5_THROW <= f < S5_LAND:   # 날아가는 궤적에 속도선
            def pos(tt):
                return (61 + (BIN_X + 6 - 61) * tt + 6,
                        156 - 40 * math.sin(tt * math.pi) + (BIN_Y - 46 - 156) * tt + 13)
            t = (f - S5_THROW) / (S5_LAND - S5_THROW)
            for kk in range(1, 5):
                ta, tb = t - 0.06 * kk, t - 0.06 * kk - 0.035
                if tb > 0:
                    (xa, ya), (xb, yb) = pos(ta), pos(tb)
                    d.line([xa, ya, xb, yb], fill=P["white"] if kk < 3 else P["day2"])
        if bx is not None and f < S5_LAND:
            img = BOTTLE2.rotate(ang, resample=Image.NEAREST, expand=True)
            paste(im, img, bx + 6 - img.width / 2, by + 13 - img.height / 2)
        draw_bin(im, BIN_X, BIN_Y, bounce)
        if f >= S5_LAND:
            sparkles(d, f, [(BIN_X - 4, BIN_Y - 40), (BIN_X + 28, BIN_Y - 36),
                            (BIN_X + 12, BIN_Y - 48), (BIN_X + 30, BIN_Y - 20)], S5_LAND)
            t = (f - S5_LAND) / 34
            if t < 1:
                hy = 140 - 18 * ease(t)
                if t < 0.8 or f % 2:
                    paste(im, HEART.resize((14, 12), Image.NEAREST), 18, hy)
        yield im


# ================================================================ SCENE 6
# 초록 수거차가 반짝이는 ♻ 시설로 들어감 (굴뚝은 아직 화면 밖)
S6_N = 60
S6_SHUT = 46


def draw_truck(im, x, y, f):
    d = ImageDraw.Draw(im)
    rect(d, x, y, x + 34, y + 20, P["green"])
    rect(d, x, y, x + 34, y + 2, C("#7af0a8"))
    rect(d, x, y + 16, x + 34, y + 18, P["green2"])
    icon = recycle_icon(15, P["white"])
    paste(im, icon, x + 17 - icon.width / 2, y + 8 - icon.height / 2)
    rect(d, x + 35, y + 4, x + 48, y + 20, P["green2"])
    rect(d, x + 38, y + 7, x + 46, y + 12, P["bottle2"])
    rect(d, x + 47, y + 16, x + 50, y + 20, P["steel2"])
    rect(d, x + 48, y + 13, x + 49, y + 14, P["fire1"])
    for wx in (x + 8, x + 26, x + 42):
        d.ellipse([wx - 4, y + 18, wx + 4, y + 26], fill=P["shoe"])
        a = f * 0.5
        d.point([(wx + 2 * math.cos(a), y + 22 + 2 * math.sin(a))], fill=P["steel2"])


def render_s6():
    sky = Image.fromarray(vgrad(170, CW, [P["day1"], P["day1"], P["day2"]], 2).astype(np.uint8))
    for f in range(S6_N):
        im = Image.new("RGB", (CW, CH), C("#5a5a66"))
        im.paste(sky, (0, 0))
        d = ImageDraw.Draw(im)
        for cx0, cy, w in ((10, 30, 26), (70, 18, 20), (110, 46, 18)):
            cx = (cx0 + f * 0.15) % (CW + 40) - 20
            d.ellipse([cx, cy, cx + w, cy + 8], fill=P["cloud"])
            d.ellipse([cx + w * 0.25, cy - 5, cx + w * 0.75, cy + 6], fill=P["cloud"])
        # 나무, 꽃
        for tx in (8, 30, 52):
            rect(d, tx + 5, 150, tx + 7, 170, P["wood2"])
            d.ellipse([tx, 132, tx + 13, 154], fill=P["leaf"])
            d.ellipse([tx + 2, 134, tx + 8, 142], fill=C("#5ab86a"))
        rect(d, 0, 170, CW, 172, P["leaf2"])
        rect(d, 0, 172, CW, CH, C("#4a4a56"))
        for x in range((-f * 2) % 16 - 16, CW, 16):
            pass
        for x in range(0, CW, 16):
            rect(d, x, 205, x + 8, 206, C("#9a9aa8"))
        # 수거차
        tx = -52 + f * 3.0
        rr = np.random.default_rng(f)
        for _ in range(5):   # 속도선
            ly = rr.uniform(146, 170)
            lx = tx - rr.uniform(4, 30)
            d.line([lx, ly, lx - rr.uniform(6, 16), ly], fill=P["white"])
        draw_truck(im, tx, 146, f * 2)
        # 시설 (트럭 위에 그려서 안으로 들어가는 것처럼)
        fx = 84
        rect(d, fx, 64, CW, 172, P["facade"])
        rect(d, fx, 64, CW, 68, P["facade2"])
        for wy in (120,):
            for wx in range(fx + 30, CW, 14):
                rect(d, wx, wy, wx + 8, wy + 10, C("#6a8ab0"))
        # 입구 (왼쪽 벽면)
        rect(d, fx, 136, fx + 4, 172, C("#2a2e40"))
        shut = min(1.0, max(0.0, (f - S6_SHUT) / 4)) ** 2
        if shut > 0:
            rect(d, fx, 136, fx + 4, 136 + 36 * shut, P["steel2"])
        rect(d, fx - 4, 132, fx + 8, 136, P["green2"])
        # 간판
        rect(d, fx + 6, 76, fx + 46, 112, P["green3"])
        rect(d, fx + 6, 76, fx + 46, 77, P["green"])
        icon = recycle_icon(30, P["green"])
        paste(im, icon, fx + 26 - icon.width / 2, 94 - icon.height / 2)
        rect(d, fx + 12, 112, fx + 14, 120, P["steel3"])
        rect(d, fx + 38, 112, fx + 40, 120, P["steel3"])
        # 꽃
        for x in range(fx + 8, CW, 6):
            d.point([(x, 169)], fill=[P["heart"], P["fire1"], P["white"]][x % 3])
            d.point([(x, 170)], fill=P["leaf"])
        arr = np.asarray(im, np.float32).copy()
        glow(arr, fx + 26, 94, 34, P["green"], 0.5 + 0.1 * math.sin(f * 0.3), mix=0.4)
        im = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        sparkles(d, f, [(fx + 4, 78), (fx + 48, 84), (fx + 30, 72)])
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
    # 벨트 소리
    tS = S7_SLOW0 / FPS
    for t in np.arange(0, tS, 0.15):
        place(L, lowpass(noise(900, int(t * 100)), 1500) * np.exp(-np.arange(900) / 150) * 0.25, t)
    # 슬로모션: 심장 박동 두 번 + 낮게 차오르는 소리
    for k, tt in enumerate((tS + 0.12, tS + 0.34, tS + 0.82, tS + 1.04)):
        place(L, blip(70, 38, 0.18, 0.8 if k % 2 == 0 else 0.55), tt)
    ns = int((tD - tS) * SR)
    swell = lowpass(noise(ns, 73), 200) * 2.0 * np.linspace(0, 1, ns) ** 2 * 0.5
    place(L, swell, tS)
    fall = np.sin(2 * np.pi * np.cumsum(np.linspace(500, 180, int(SR * 0.9))) / SR) * \
        np.exp(-np.arange(int(SR * 0.9)) / (SR * 0.3)) * 0.18
    place(L, fall, tS + 0.1)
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
        if f >= 14 and st:
            buzz[i:j] = hum[i:j] * (1.0 if st == 2 else 0.5)
    x += lowpass(buzz, 4000)
    x[:2000] *= np.linspace(0, 1, 2000)
    return np.stack([x, x], 1)


def audio_s10():
    n = int(SR * S10_N / FPS)
    t = np.arange(n) / SR
    x = np.zeros(n)
    # ♻ 웅 → 지지직 → 꺼짐
    hum = np.sign(np.sin(2 * np.pi * 120 * t)) * 0.05 + lowpass(noise(n, 101), 5000, hp=1500) * 0.08
    gate = np.zeros(n)
    for f in range(S10_N):
        st = s10_recycle_state(f) if f >= 4 else 0
        i, j = int(f / FPS * SR), int((f + 1) / FPS * SR)
        gate[i:j] = (1.0 if st == 2 else 0.5 if st == 1 else 0) * (1 if f < S10_SLIDE[0] else 0)
    x += lowpass(hum * gate, 4000)
    for k, f0 in enumerate(S10_ICON):
        place(x, blip(600 + k * 200, 1300 + k * 300, 0.06, 0.28), f0 / FPS)
    place(x, whoosh(0.45, 102, 0.4), S10_SLIDE[0] / FPS - 0.05)
    place(x, thump(106, 0.3, 0.5, 200), S10_REVEAL[0] / FPS)
    for k, (fa, fb) in enumerate(S10_ARROW):
        place(x, blip(300 + k * 250, 700 + k * 300, (fb - fa) / FPS, 0.12, "sq"), fa / FPS)
    tb = S10_BURN / FPS
    place(x, whoomph(103, dur=1.2, vol=0.9), tb)
    burn = crackle(n, 104, rate=16, vol=0.28, cut=900)
    burn[: int(tb * SR)] = 0
    x += burn
    # 석유가 빨려 올라가는 꿀렁
    r = np.random.default_rng(107)
    for tt in np.arange(tb, n / SR - 0.5, 0.11):
        place(x, blip(r.uniform(90, 140), r.uniform(180, 260), 0.07, 0.12), tt)
    # CO₂ 분자가 하나씩 퐁퐁
    for i, (t0, *_r) in enumerate(S10_MOLS):
        p = 500 + (i % 7) * 60
        place(x, blip(p, p * 1.6, 0.07, 0.11), t0 / FPS)
    # 땅으로 돌아가려는 화살표: 내려가다… 툭 끊김
    t0, t1 = S10_BACK[0] / FPS, S10_BREAK / FPS
    nn = int((t1 - t0) * SR)
    dn = np.sign(np.sin(2 * np.pi * np.cumsum(np.linspace(700, 420, nn)) / SR)) * 0.07
    place(x, lowpass(dn, 3000), t0)
    place(x, blip(420, 110, 0.35, 0.18, "sq"), t1)
    cr = lowpass(noise(int(SR * 0.6), 105), 6000, hp=1500) * np.exp(-np.arange(int(SR * 0.6)) / (SR * 0.15)) * 0.3
    place(x, cr, t1)
    drone = np.sin(2 * np.pi * 41 * t) * 0.2 * np.clip((t - tb) / 0.5, 0, 1)
    x += drone
    x *= np.clip(1 - (t - S10_FADE / FPS) / 0.5, 0.0, 1.0) ** 0.7   # 화면과 함께 소리도 꺼짐
    place(x, blip(160, 260, 0.35, 0.18), S10_DRIP / FPS + 0.1)          # 방울이 맺힘
    nf = int(SR * (n / SR - S10_FALL / FPS))
    fallw = lowpass(noise(nf, 108), 3000, hp=400) * np.linspace(0, 0.6, nf) ** 2 * 0.3
    place(x, fallw, S10_FALL / FPS)
    return np.stack([x, x], 1)

def blip(f0, f1, dur, vol=0.3, kind="sin"):
    n = int(SR * dur)
    fr = np.linspace(f0, f1, n)
    ph = 2 * np.pi * np.cumsum(fr) / SR
    w = np.sin(ph) if kind == "sin" else np.sign(np.sin(ph))
    return w * np.exp(-np.arange(n) / (n / 4)) * vol


def thump(seed, dur=0.25, vol=0.5, cut=300):
    n = int(SR * dur)
    return lowpass(noise(n, seed), cut) * 3 * np.exp(-np.arange(n) / (n / 6)) * vol


def drip(vol=0.5):
    L = 3500
    fr = np.linspace(1500, 480, L)
    return np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-np.arange(L) / 600) * vol


def mono(x):
    return np.stack([x, x], 1)


def audio_s0():
    n = int(SR * S0_N / FPS)
    x = np.zeros(n)
    th = S0_HIT / FPS
    place(x, blip(95, 32, 0.6, 0.9), th)            # 쿵 (첫 1초 훅)
    fallw = lowpass(noise(int(SR * th), 2), 3000, hp=400) * np.linspace(0.6, 1, int(SR * th)) ** 2 * 0.3
    place(x, fallw, 0)
    for k, g in enumerate((1.0, 0.35, 0.15, 0.06)):
        place(x, drip() * g, th + k * 0.13)
    t = np.arange(n) / SR
    rumble = lowpass(noise(n, 1), 120) * 3 * np.clip((t - th - 0.2) / 1.0, 0, 1) * 0.35
    return mono(x + rumble)


def audio_s1():
    n = int(SR * S1_N / FPS)
    t = np.arange(n) / SR
    cam = np.clip((t - 16 / FPS) / (62 / FPS), 0, 1)
    rumble = lowpass(noise(n, 11), 120) * 3 * 0.35 * (1 - cam)
    wind = lowpass(noise(n, 12), 500, hp=120) * 2.2 * cam * 0.4
    x = rumble + wind
    r = np.random.default_rng(13)
    rise = S1_RISE / FPS
    for k, tt in enumerate(np.arange(0.0, rise, 0.07)):  # 석유가 솟구치며 꿀렁 (점점 높게)
        p = tt / rise
        place(x, blip(140 + 300 * p, 260 + 500 * p, 0.06, 0.2), tt + r.uniform(0, 0.03))
    gush = lowpass(noise(int(SR * 1.0), 15), 900) * 2.5 * np.exp(-np.arange(int(SR * 1.0)) / (SR * 0.35))
    place(x, gush * 0.6, rise)
    place(x, blip(110, 50, 0.3, 0.6), rise)
    for k in range(3):  # 펌프잭 끼익
        tt = (S1_RISE + 6 + 15 * k) / FPS
        sq = blip(820, 1050, 0.18, 0.07, "sq") + lowpass(noise(int(SR * 0.18), 14 + k), 3000) * 0.05
        place(x, lowpass(sq, 2500), tt)
    return mono(x)


def audio_s2():
    n = int(SR * S2_N / FPS)
    t = np.arange(n) / SR
    hum = (np.sign(np.sin(2 * np.pi * 50 * t)) * 0.03 + lowpass(noise(n, 21), 250) * 0.5)
    pour = lowpass(noise(n, 22), 9000, hp=2500) * 0.12 * np.clip((t - 0.5) / 0.3, 0, 1)
    return mono(hum + pour)


def audio_s3():
    n = int(SR * S3_N / FPS)
    x = lowpass(noise(n, 31), 250) * 0.3
    for i, (s, kind) in enumerate(S3_SPAWNS):
        tt = s / FPS
        place(x, thump(300 + i, 0.15, 0.35, 220), tt - 2 / FPS)
        place(x, blip(600, 1200 + (i % 4) * 150, 0.05, 0.28), tt)
    tf = S3_FREEZE / FPS   # 멈춤 + 반짝 "띠링"
    place(x, blip(400, 2400, 0.12, 0.25), tf - 0.05)
    place(x, tone(2093, 0.3, "sin", vol=0.22), tf + 0.02)
    place(x, tone(2637, 0.5, "sin", vol=0.22), tf + 0.12)
    place(x, tone(3136, 0.6, "sin", vol=0.16), tf + 0.22)
    return mono(x)


def audio_s4():
    n = int(SR * S4_N / FPS)
    x = np.zeros(n)
    for i, (t0, *_r) in enumerate(S4_ITEMS):
        c = lowpass(noise(int(SR * 0.09), 400 + i), 7000, hp=1800)
        c *= np.exp(-np.arange(len(c)) / (len(c) / 5)) * 0.35
        place(x, c, t0 / FPS)
    return mono(x)


def audio_s5():
    n = int(SR * S5_N / FPS)
    t = np.arange(n) / SR
    water = lowpass(noise(n, 51), 3500, hp=500) * 0.35 * np.clip((S5_TAP_OFF / FPS - t) / 0.08, 0, 1)
    x = water
    sw = lowpass(noise(int(SR * 0.5), 52), 2500, hp=600) * np.sin(np.linspace(0, np.pi, int(SR * 0.5))) * 0.25
    place(x, sw, S5_THROW / FPS)
    tl = S5_LAND / FPS
    place(x, thump(53, 0.25, 0.9, 400), tl)
    place(x, blip(130, 50, 0.25, 0.6), tl)
    place(x, blip(500, 380, 0.08, 0.25, "sq"), tl)
    for k, m in enumerate((84, 88, 91, 96)):
        place(x, tone(440 * 2 ** ((m - 69) / 12), 0.35, "sin", vol=0.14), tl + 0.1 + k * 0.07)
    return mono(x)


def audio_s6():
    n = int(SR * S6_N / FPS)
    t = np.arange(n) / SR
    tx = -52 + t * FPS * 3.0 + 25
    vis = np.clip((84 - tx) / 20, 0, 1) * np.clip((tx + 20) / 30, 0, 1)
    eng = (lowpass(noise(n, 61), 160) * 2.5 + np.sin(2 * np.pi * 46 * t) * 0.25) * (0.25 + 0.75 * vis) * 0.5
    pan = np.clip(tx / CW, 0, 1)
    birds = np.zeros(n)
    for k, tt in enumerate((0.4, 0.55, 1.9, 2.05)):
        place(birds, blip(2600, 3400, 0.07, 0.06), tt)
    shut = np.zeros(n)
    st = S6_SHUT / FPS
    rat = lowpass(noise(int(SR * 0.13), 62), 3000, hp=300) * 0.2 * (np.sin(np.arange(int(SR * 0.13)) / SR * 2 * np.pi * 40) > 0)
    place(shut, rat, st)
    place(shut, thump(63, 0.3, 1.0, 300), st + 4 / FPS)
    place(shut, blip(100, 40, 0.35, 0.7), st + 4 / FPS)
    L = eng * (1.2 - 0.6 * pan) + birds + shut
    R = eng * (0.6 + 0.6 * pan) + birds + shut
    return np.stack([L, R], 1)


MUSIC_VOL = 0.5


def music_track(n, t_start, t_hat, t_mel, t_arp, t_cut):
    """유전 장면부터 소각로 직전까지 하나로 이어지는 칩튠. t_cut에서 레코드가 멈추듯 끊김."""
    x = np.zeros(n + SR)
    e = 60 / 150 / 2               # 8분음표 = 0.2초 = 6프레임
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    chords = [(48, [60, 64, 67]), (45, [57, 60, 64]), (41, [57, 60, 65]), (43, [59, 62, 67])]
    mel = [72, -1, 76, 79, 76, -1, 72, 74,
           76, -1, 72, 69, 72, -1, 76, -1,
           77, -1, 81, 77, 76, -1, 74, 72,
           74, -1, 79, -1, 83, 81, 79, -1]
    i = 0
    while True:
        t = t_start + i * e
        if t >= t_cut + 0.7:
            break
        bar = (i // 8) % 4
        root, tri = chords[bar]
        if i % 2 == 0:
            place(x, blip(130, 42, 0.12, 0.5), t)                       # 킥 (매 박)
            place(x, tone(hz(root), e * 0.9, "tri", vol=0.32), t)
        else:
            place(x, tone(hz(root + 12), e * 0.6, "tri", vol=0.18), t)  # 옥타브 베이스
        if t >= t_hat:
            for k in range(2):
                hat = lowpass(noise(1000, i * 2 + k), 9000, hp=4000) * np.exp(-np.arange(1000) / 140)
                place(x, hat * (0.13 if k else 0.08), t + k * e / 2)
            if i % 4 == 2:
                sn = lowpass(noise(5000, 900 + i), 5000, hp=900) * np.exp(-np.arange(5000) / 900)
                place(x, sn * 0.25, t)
        if t >= t_mel:
            m = mel[i % 32]
            if m > 0:
                place(x, tone(hz(m), e * 0.95, duty=0.25, vol=0.15), t)
        if t >= t_arp:
            for k in range(2):
                note = tri[(i * 2 + k) % 3] + 12
                place(x, tone(hz(note), e * 0.45, duty=0.125, vol=0.055), t + k * e / 2)
        i += 1
    # 레코드 멈춤: 재생 속도가 1 → 0 으로 떨어짐
    c = int(t_cut * SR)
    dur = 0.45
    tt = np.arange(int(SR * dur)) / SR
    pos = tt - tt ** 2 / (2 * dur)
    src = x[c:c + int(SR * 0.6)].copy()
    stop = np.interp(pos * SR, np.arange(len(src)), src) * (1 - tt / dur)
    x[c:] = 0
    x[c:c + len(stop)] = stop
    return x[:n] * MUSIC_VOL


def whoosh(dur=0.32, seed=5, vol=0.35):
    m = int(SR * dur)
    env = np.concatenate([np.linspace(0, 1, int(m * 0.75)) ** 2, np.linspace(1, 0, m - int(m * 0.75))])
    return lowpass(noise(m, seed), 4500, hp=700) * env * vol


def write_wav(path, st):
    # 전체 평균 음량을 맞춘 뒤 부드럽게 리미팅 (큰 소리 하나 때문에 전체가 작아지지 않게)
    rms = np.sqrt(np.mean(st ** 2))
    st = st / max(1e-9, rms) * 10 ** (-17 / 20)
    st = np.tanh(st * 1.15) / 1.15
    pcm = (st * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


# ================================================================ CAMERA
# 135x240 캔버스를 8배로 키운 뒤, 그 위에서 줌/펀치/흔들림/플래시/전환을 건다.
def punch(f, events, amp, dur):
    v = 0.0
    for e in events:
        k = f - e
        if 0 <= k < dur:
            v += amp * (1 - k / dur) ** 2
    return v


def apply_cam(hi, z=1.0, cx=None, cy=None, shake=0.0, flash=0.0, seed=0, blur=0.0):
    cx = OW / 2 if cx is None else cx
    cy = OH / 2 if cy is None else cy

    def crop(zz):
        w, h = OW / zz, OH / zz
        x0 = min(max(cx - w / 2, 0), OW - w)
        y0 = min(max(cy - h / 2, 0), OH - h)
        return hi.resize((OW, OH), Image.NEAREST, box=(x0, y0, x0 + w, y0 + h))

    out = crop(z) if z > 1.0001 or cx != OW / 2 or cy != OH / 2 else hi
    if blur > 0.05:   # 줌 방향 모션블러
        out = Image.blend(out, crop(z * (1 + 0.07 * blur)), 0.5)
        out = Image.blend(out, crop(z * (1 + 0.15 * blur)), 0.33)
    if shake > 0.5:
        r = np.random.default_rng(seed)
        out = ImageChops.offset(out, int(r.uniform(-shake, shake)), int(r.uniform(-shake, shake)))
    if flash > 0:
        out = Image.blend(out, Image.new("RGB", (OW, OH), (255, 255, 255)), flash)
    return out


def cam8(z=1.0, cx=67.5, cy=120, shake=0.0, flash=0.0):
    return dict(z=z, cx=cx * SCALE * 2, cy=cy * SCALE * 2, shake=shake, flash=flash)


def flash_at(f, events, a=0.55):
    return max([a if f == e else a * 0.45 if f == e + 1 else 0 for e in events] + [0])


def cam_s0(f):
    return cam8(1 + punch(f, [S0_HIT], 0.15, 10), 67, S0_POOL_Y,
                shake=punch(f, [S0_HIT], 28, 10), flash=flash_at(f, [S0_HIT], 0.5))


def cam_s1(f):
    return cam8(1.0 + 0.06 * f / S1_N + punch(f, [S1_RISE], 0.08, 10), 67, 150,
                shake=punch(f, [S1_RISE], 14, 12))


def cam_s2(f):
    return cam8(1.0 + 0.14 * ease(f / S2_N), 100, 185)


def cam_s3(f):
    sp = [s for s, _ in S3_SPAWNS]
    z = 1.0 + punch(f, sp, 0.05, 5)
    cx, cy = 67.5, 140
    if f >= S3_FREEZE:
        k = ease((f - S3_FREEZE) / 7)
        hx = 64 + (S3_FREEZE + (f - S3_FREEZE) * 0.1 - S3_HERO) * S3_V + 6
        z += 1.0 * k
        cx, cy = 67.5 + (hx - 67.5) * k, 140 + (143 - 140) * k
    return cam8(z, cx, cy, shake=punch(f, sp, 5, 4), flash=flash_at(f, [S3_FREEZE], 0.35))


def cam_s4(f):
    pops = [t0 for t0, *_ in S4_ITEMS]
    return cam8(1.0 + 0.3 * ease(f / S4_N) + punch(f, pops, 0.025, 4), 64, 148)


def cam_s5(f):
    if f < S5_THROW:
        z, cx, cy = 1.35, 62, 166
    else:
        k = ease((f - S5_THROW) / 8)
        z, cx, cy = 1.35 - 0.35 * k, 62 + 6 * k, 166 - 20 * k
    z += punch(f, [S5_LAND], 0.2, 9)
    return cam8(z, cx, cy, shake=punch(f, [S5_LAND], 22, 9), flash=flash_at(f, [S5_LAND], 0.4))


def cam_s6(f):
    tx = -52 + f * 3.0
    k = ease((f - 26) / 16)
    cx = (tx + 25) * (1 - k) + 105 * k
    return cam8(1.25 + punch(f, [S6_SHUT + 4], 0.12, 8), cx, 140,
                shake=punch(f, [S6_SHUT + 4], 26, 9))


def cam_s10(f):
    z = 1.0 + punch(f, list(S10_ICON), 0.04, 5) + punch(f, [S10_REVEAL[0]], 0.05, 8) \
        + punch(f, [S10_BURN], 0.1, 10) + punch(f, [S10_BREAK], 0.04, 6)
    return cam8(z, 67, 120, shake=punch(f, [S10_BURN], 18, 10) + punch(f, [S10_BREAK], 6, 6),
                flash=flash_at(f, [S10_BURN], 0.35))


# ================================================================ MAIN
def up8(im):
    return im.resize((OW, OH), Image.NEAREST)


SCENES = [  # (이름, 프레임 수, 렌더러, 카메라, 소리)
    ("0 석유 방울", S0_N, lambda: map(up8, render_s0()), cam_s0, audio_s0),
    ("1 유전/펌프잭", S1_N, lambda: map(up8, render_s1()), cam_s1, audio_s1),
    ("2 정유공장", S2_N, lambda: map(up8, render_s2()), cam_s2, audio_s2),
    ("3 성형공장", S3_N, lambda: map(up8, render_s3()), cam_s3, audio_s3),
    ("4 방", S4_N, lambda: map(up8, render_s4()), cam_s4, audio_s4),
    ("5 분리수거", S5_N, lambda: map(up8, render_s5()), cam_s5, audio_s5),
    ("6 수거차", S6_N, lambda: map(up8, render_s6()), cam_s6, audio_s6),
    ("7 소각로", S7_N, render_s7, None, audio_s7),
    ("8 굴뚝", S8_N, lambda: (im for im, _ in render_s8()), None, audio_s8),
    ("9 한 줄", S10_N, lambda: map(up8, render_s10()), cam_s10, audio_s10),
]
TRANS = {"1", "2", "3", "4", "5", "6", "7", "8"}   # 이 장면 → 다음 장면은 줌으로 빨려 들어가듯 전환
TR = 4


def scene_start(name_prefix):
    t = 0
    for name, n, *_ in SCENES:
        if name.startswith(name_prefix + " "):
            return t / FPS
        t += n
    raise KeyError(name_prefix)


def frames(only=None):
    for idx, (name, n, rend, cam, _) in enumerate(SCENES):
        key = name.split()[0]
        if only is not None and key not in only:
            continue
        tin = idx > 0 and SCENES[idx - 1][0].split()[0] in TRANS
        tout = key in TRANS
        for f, hi in enumerate(rend()):
            c = cam(f) if cam else {}
            z, blur = c.get("z", 1.0), 0.0
            if tout and f >= n - TR:
                k = (f - (n - TR) + 1) / TR
                z *= 1 + 0.5 * k * k
                blur = k
            if tin and f < TR:
                k = 1 - f / TR
                z *= 1 + 0.5 * k * k
                blur = k
            yield apply_cam(hi, z, c.get("cx"), c.get("cy"), c.get("shake", 0), c.get("flash", 0),
                            seed=idx * 1000 + f, blur=blur)


def total_frames():
    return sum(sc[1] for sc in SCENES)


def build_audio():
    st = np.concatenate([sc[4]()[: int(SR * sc[1] / FPS)] for sc in SCENES])
    music = music_track(len(st), scene_start("1"), scene_start("2"), scene_start("3"),
                        scene_start("5"), scene_start("7") + S7_SLOW0 / FPS)
    st += music[:, None]
    t = 0
    for name, n, *_ in SCENES:
        t += n
        if name.split()[0] in TRANS:
            w = whoosh(seed=n)
            i = int((t / FPS - 0.24) * SR)
            st[i:i + len(w)] += w[:, None][: len(st) - i]
    return st


def contact_sheet(path, every=12, cols=8, only=None):
    thumbs = [im.resize((135, 240), Image.NEAREST)
              for i, im in enumerate(frames(only)) if i % every == 0]
    rows = math.ceil(len(thumbs) / cols)
    sheet = Image.new("RGB", (cols * 135, rows * 240), (0, 0, 0))
    for i, t in enumerate(thumbs):
        sheet.paste(t, ((i % cols) * 135, (i // cols) * 240))
    sheet.save(path)


def main():
    os.makedirs(OUT, exist_ok=True)
    if "--sheet" in sys.argv:
        only = sys.argv[sys.argv.index("--sheet") + 1:] or None
        contact_sheet(os.path.join(OUT, "sheet.png"), only=only)
        return
    wav = os.path.join(OUT, "audio.wav")
    write_wav(wav, build_audio())
    mp4 = os.path.join(OUT, "recycle_mark.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-", "-i", wav,
           "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", mp4]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = total_frames()
    for i, im in enumerate(frames()):
        p.stdin.write(im.tobytes())
        if i % 150 == 0:
            print(f"frame {i}/{n}", flush=True)
    p.stdin.close()
    p.wait()
    print("wrote", mp4, f"({n / FPS:.1f}s)")


if __name__ == "__main__":
    main()
