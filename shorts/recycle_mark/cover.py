"""「재활용 마크」 쇼츠 표지 (1080x1920).

    python3 cover.py            # out/cover.png
    python3 cover.py "첫 줄," "둘째 줄" 강조어   # 제목 바꿔서

배경은 영상의 재활용 라인(초록 조명) + 오른쪽 끝에 소각로 불빛 암시,
앨지닥터 캐릭터가 "?" 말풍선을 띄우고 병을 바라본다.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import render as R
from render import P, C, rect, paste, glow, tint, bayer, recycle_icon, BOTTLE2, Fire, warm

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_PX = os.path.join(HERE, "fonts", "Galmuri11-Bold.ttf")
CW, CH = 135, 240
OW, OH = 1080, 1920

G = dict(  # 앨지닥터 색 (참고 캐릭터 시트 기준)
    out=C("#5e9442"), body=C("#b4d98a"), light=C("#d6eeaf"), light2=C("#c6e59c"),
    shade=C("#9cc670"), spot=C("#6caa4a"), eye=C("#111511"), mouth=C("#1d2a1a"),
)


# ---------------------------------------------------------------- 캐릭터
def algae_char():
    """초록 앨지닥터: 동그란 몸, 점박이, 큰 반짝 눈, 작은 미소, 짧은 팔다리. 44x40 RGBA."""
    im = Image.new("RGBA", (44, 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    o, b = G["out"] + (255,), G["body"] + (255,)
    X = 2   # 몸 x 오프셋
    # 다리 (몸 뒤)
    for lx in (13 + X, 22 + X):
        d.rounded_rectangle([lx, 27, lx + 5, 38], 2, fill=o)
        d.rounded_rectangle([lx + 1, 27, lx + 4, 37], 2, fill=b)
        d.line([lx + 1, 36, lx + 4, 36], fill=G["shade"] + (255,))
    # 팔: 몸 옆에서 아래 바깥쪽으로 늘어진 작은 캡슐
    for (x0, y0), (x1, y1) in (((7 + X, 16), (3, 24)), ((32 + X, 16), (36 + 2 * X, 24))):
        d.line([x0, y0, x1, y1], fill=o, width=6)
        d.ellipse([x1 - 3, y1 - 3, x1 + 3, y1 + 3], fill=o)
        d.line([x0, y0, x1, y1], fill=b, width=4)
        d.ellipse([x1 - 2, y1 - 2, x1 + 2, y1 + 2], fill=b)
    # 몸
    d.ellipse([4 + X, 0, 35 + X, 31], fill=o)
    d.ellipse([5 + X, 1, 34 + X, 30], fill=b)
    d.chord([5 + X, 1, 34 + X, 30], 20, 160, fill=G["shade"] + (255,))
    d.ellipse([6 + X, 2, 33 + X, 27], fill=b)
    d.ellipse([10 + X, 3, 27 + X, 13], fill=G["light2"] + (255,))
    d.ellipse([13 + X, 4, 23 + X, 9], fill=G["light"] + (255,))
    # 점박이
    for x, y, r in ((10, 6, 1), (14, 4, 0), (8, 19, 1), (12, 21, 0), (16, 23, 1), (21, 22, 0),
                    (25, 24, 1), (29, 19, 1), (27, 21, 0), (31, 16, 0), (19, 26, 0), (11, 24, 0),
                    (24, 18, 0), (30, 9, 0)):
        x += X
        if r:
            d.rectangle([x, y, x + 1, y + 1], fill=G["spot"] + (255,))
        else:
            d.point([(x, y)], fill=G["spot"] + (255,))
    # 큰 눈 + 반짝
    for ex in (11 + X, 23 + X):
        d.rectangle([ex + 1, 11, ex + 4, 16], fill=G["eye"] + (255,))
        d.rectangle([ex, 12, ex + 5, 15], fill=G["eye"] + (255,))
        d.rectangle([ex + 1, 12, ex + 2, 13], fill=(255, 255, 255, 255))
        d.point([(ex + 4, 15)], fill=(70, 78, 70, 255))
    # 미소
    d.point([(18 + X, 16), (21 + X, 16)], fill=G["mouth"] + (255,))
    d.line([19 + X, 17, 20 + X, 17], fill=G["mouth"] + (255,))
    return im


def question_bubble():
    im = Image.new("RGBA", (18, 21), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    o = G["out"] + (255,)
    d.rounded_rectangle([0, 0, 17, 16], 3, fill=o)
    d.rounded_rectangle([1, 1, 16, 15], 2, fill=(255, 255, 255, 255))
    d.polygon([(4, 15), (9, 15), (4, 20)], fill=o)
    d.polygon([(5, 15), (8, 15), (5, 18)], fill=(255, 255, 255, 255))
    q = [".ooo.", "o...o", "....o", "...o.", "..o..", "..o..", ".....", "..o.."]
    for y, row in enumerate(q):
        for x, ch in enumerate(row):
            if ch == "o":
                d.point([(6 + x, 4 + y)], fill=o)
    return im


# ---------------------------------------------------------------- 배경
def background():
    im = Image.new("RGB", (CW, CH), P["wall"])
    d = ImageDraw.Draw(im)
    for y in range(8, 196, 26):
        d.line([0, y, CW, y], fill=P["wall2"])
    for x in range(0, CW, 34):
        d.line([x, 0, x, 196], fill=P["wall2"])
    # 벽 배관
    rect(d, 0, 84, 100, 88, P["steel3"])
    d.line([0, 85, 100, 85], fill=P["steel"])
    # 벽의 ♻
    paste(im, recycle_icon(34, P["green2"]), 13, 104)
    paste(im, recycle_icon(34, P["green"]), 12, 103)
    # 바닥
    rect(d, 0, 196, CW, CH, P["floor"])
    for x in range(-40, 160, 22):
        d.line([x, 196, x - 22, CH], fill=P["belt"])
    d.line([0, 196, CW, 196], fill=P["wall3"])
    # 소각로 (오른쪽 끝, 일부만)
    fx = 104
    rect(d, fx, 72, CW, 210, P["mortar"])
    for row, y in enumerate(range(72, 210, 8)):
        off = 0 if row % 2 else 8
        for x in range(fx - 16 + off, CW, 16):
            if x + 14 <= fx:
                continue
            d.rectangle([max(fx, x + 1), y + 1, x + 14, y + 6],
                        fill=P["brick2"] if (x // 16 + row) % 3 == 0 else P["brick"])
    mx0, my0, mx1, my1 = 112, 132, CW + 2, 186
    rect(d, mx0 - 4, my0 - 4, mx1, my1 + 4, P["steel"])
    rect(d, mx0 - 2, my0 - 2, mx1, my1 + 2, P["steel3"])
    rect(d, mx0, my0, mx1, my1, P["fire4"])
    rect(d, mx0, my1 - 10, mx1, my1, P["fire3"])
    # 컨베이어
    belt_y, belt_end = 152, 108
    for x in (14, 70):
        rect(d, x, 162, x + 3, 196, P["steel3"])
        rect(d, x - 3, 193, x + 6, 196, P["steel"])
    rect(d, 0, 158, belt_end, 166, P["steel3"])
    rect(d, 0, belt_y, belt_end, belt_y + 5, P["belt"])
    d.line([0, belt_y, belt_end, belt_y], fill=P["belt2"])
    for x in range(2, belt_end, 8):
        d.line([x, belt_y + 2, x + 3, belt_y + 2], fill=P["belt2"])
    for x in range(6, belt_end, 12):
        d.ellipse([x - 3, 159, x + 3, 165], fill=P["steel"])
    # 불
    fire = Fire(77, mx0 + 4, CW - 2, my1 - 3, rate=6, smoke_rate=0.0, lift=0.8)
    warm(fire, 60)
    fire.draw_fire(d, clip=(mx0, my0, CW, my1 + 1))
    # 병들: 우리 병은 벨트 끝에서 막 떨어지려는 참
    paste(im, BOTTLE2, 22, belt_y - 26)
    paste(im, BOTTLE2, 52, belt_y - 26)
    hero = BOTTLE2.rotate(-18, resample=Image.NEAREST, expand=True)
    hx, hy = belt_end - 5, belt_y - 16
    arr = np.asarray(im, np.float32).copy()
    # 초록 램프 빛 (왼쪽 위)
    m = Image.new("L", (CW, CH), 0)
    ImageDraw.Draw(m).polygon([(28, 70), (52, 70), (86, 152), (-8, 152)], fill=255)
    cone = np.asarray(m, np.float32) / 255
    a = (cone * 0.7 > bayer(CH, CW)).astype(np.float32) * 0.16
    arr = arr * (1 - a[..., None]) + np.array(P["green"], np.float32) * a[..., None]
    # 소각로 불빛 (오른쪽에서 새어 나옴)
    glow(arr, CW + 4, 160, 120, P["glow"], 0.75, mix=0.6)
    # 위쪽은 제목이 잘 보이게 살짝 어둡게
    yy = np.arange(CH)[:, None]
    dark = np.clip(1 - yy / 110, 0, 1) * 0.45
    arr = arr * (1 - dark[..., None]) + np.array(P["black"], np.float32) * dark[..., None]
    im = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    # 램프 갓
    d.line([40, 0, 40, 62], fill=P["steel3"])
    d.polygon([(32, 62), (48, 62), (54, 70), (26, 70)], fill=P["steel"])
    d.line([26, 70, 54, 70], fill=P["green"])
    # 우리 병 (조명 위에 깨끗하게) + 반짝
    paste(im, hero, belt_end - 12, belt_y - hero.height + 2)
    R.sparkles(d, 3, [(hx - 9, hy - 10), (hx + 7, hy - 14), (hx - 2, hy - 20)])
    # 앨지닥터 + 말풍선
    ch = algae_char()
    paste(im, ch, 34, 197 - 39)
    paste(im, question_bubble(), 70, 132)
    return im


# ---------------------------------------------------------------- 글자
def text_mask(text, font):
    w = int(font.getlength(text)) + 2
    m = Image.new("L", (w, 16), 0)
    d = ImageDraw.Draw(m)
    d.fontmode = "1"
    d.text((1, 1), text, font=font, fill=255)
    return np.asarray(m) > 127


def dilate(m, r=1):
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out |= np.roll(np.roll(m, dy, 0), dx, 1)
    return out


def title_line(parts, font, scale):
    """parts: [(글자, '흰'|'노랑'), ...] → RGBA (scale배 픽셀)."""
    masks = [text_mask(t, font) for t, _ in parts]
    h = 16
    w = sum(m.shape[1] for m in masks)
    fill = np.zeros((h + 4, w + 4, 4), np.uint8)
    full = np.zeros((h + 4, w + 4), bool)
    x = 2
    for (t, kind), m in zip(parts, masks):
        sub = np.zeros_like(full)
        sub[2:2 + h, x:x + m.shape[1]] = m
        full |= sub
        ys = np.nonzero(sub.any(1))[0]
        top, bot = (ys.min(), ys.max()) if len(ys) else (0, 0)
        for yy in range(fill.shape[0]):
            row = sub[yy]
            if not row.any():
                continue
            if kind == "노랑":
                col = (255, 214, 64) if yy < (top + bot) / 2 + 1 else (246, 168, 40)
            else:
                col = (255, 255, 255)
            fill[yy, row] = col + (255,)
        x += m.shape[1]
    outline = dilate(full, 1)
    shadow = np.zeros_like(outline)
    shadow[1:] = outline[:-1]
    img = np.zeros_like(fill)
    img[shadow & ~outline] = (12, 12, 22, 255)
    img[outline] = (24, 24, 38, 255)
    img[full] = fill[full]
    im = Image.fromarray(img, "RGBA")
    return im.resize((im.width * scale, im.height * scale), Image.NEAREST)


def badge(text, font, scale=3):
    m = text_mask(text, font)
    ys, xs = np.nonzero(m)
    m = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    tw, th = m.shape[1] * scale, m.shape[0] * scale
    pw, ph = tw + 64, th + 34
    im = Image.new("RGBA", (pw + 8, ph + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, pw + 7, ph + 7], (ph + 8) // 2, fill=(255, 255, 255, 255))
    d.rounded_rectangle([5, 5, pw + 2, ph + 2], (ph - 2) // 2, fill=(44, 104, 56, 255))
    t = Image.fromarray((m * 255).astype(np.uint8)).resize((tw, th), Image.NEAREST)
    im.paste((255, 255, 255, 255), ((pw + 8 - tw) // 2, (ph + 8 - th) // 2), t)
    return im


def make_cover(line1="분리수거한 병,", line2=("어디로", " 갈까요?"), out="cover.png"):
    font = ImageFont.truetype(FONT_PX, 12)
    bg = background().resize((OW, OH), Image.NEAREST)
    l1 = title_line([(line1, "흰")], font, 11)
    l2 = title_line([(line2[0], "노랑"), (line2[1], "흰")], font, 11)
    y = 250
    for ln in (l1, l2):
        paste(bg, ln, (OW - ln.width) / 2, y)
        y += ln.height - 22
    b = badge("앨지닥터", font, 3)
    paste(bg, b, (OW - b.width) / 2, 1700)
    path = os.path.join(R.OUT, out)
    os.makedirs(R.OUT, exist_ok=True)
    bg.save(path)
    return path


if __name__ == "__main__":
    if len(sys.argv) >= 4:
        l1, l2, hl = sys.argv[1], sys.argv[2], sys.argv[3]
        i = l2.index(hl)
        assert i == 0, "강조어는 둘째 줄 맨 앞에 오게 해 주세요"
        print(make_cover(l1, (hl, l2[len(hl):])))
    else:
        print(make_cover())
