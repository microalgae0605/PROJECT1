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

G = dict(  # 앨지닥터 색
    out=C("#2c6430"), body=C("#8fd06a"), light=C("#c8ee9c"), shade=C("#6cb04d"),
    eye=C("#1b261b"), coat=C("#f3f5f8"), coat2=C("#c9d1dc"), coatk=C("#7f8b9e"),
)


# ---------------------------------------------------------------- 캐릭터
def algae_doctor():
    """초록 앨지닥터 (흰 가운). 34x34 RGBA."""
    im = Image.new("RGBA", (34, 34), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    o = G["out"] + (255,)
    # 팔
    for x0 in (1, 28):
        d.rounded_rectangle([x0, 19, x0 + 4, 26], 2, fill=o)
        d.rounded_rectangle([x0 + 1, 20, x0 + 3, 25], 1, fill=G["body"] + (255,))
    # 몸 (둥근 찹쌀떡)
    d.ellipse([3, 0, 30, 29], fill=o)
    d.ellipse([4, 1, 29, 28], fill=G["body"] + (255,))
    # 윗부분 밝은 띠
    d.line([10, 4, 23, 4], fill=G["light"] + (255,))
    d.line([8, 5, 25, 5], fill=G["light"] + (255,))
    d.point([(7, 6), (26, 6)], fill=G["light"] + (255,))
    # 아래쪽 얼룩
    for x, y in ((7, 14), (9, 17), (25, 13), (23, 16), (26, 18), (6, 18)):
        d.point([(x, y)], fill=G["shade"] + (255,))
    # 눈, 눈썹, 입
    for ex in (11, 20):
        d.rectangle([ex, 12, ex + 1, 13], fill=G["eye"] + (255,))
        d.line([ex - 1, 10, ex + 1, 10], fill=G["shade"] + (255,))
    d.line([15, 16, 16, 16], fill=G["out"] + (255,))
    d.point([(14, 15), (17, 15)], fill=G["shade"] + (255,))
    # 가운
    d.polygon([(6, 19), (27, 19), (29, 30), (4, 30)], fill=G["coatk"] + (255,))
    d.polygon([(7, 20), (26, 20), (28, 29), (5, 29)], fill=G["coat"] + (255,))
    d.line([5, 28, 28, 28], fill=G["coat2"] + (255,))
    d.line([12, 20, 16, 25], fill=G["coatk"] + (255,))
    d.line([21, 20, 17, 25], fill=G["coatk"] + (255,))
    d.line([16, 25, 16, 29], fill=G["coatk"] + (255,))
    d.line([20, 25, 24, 25], fill=G["coatk"] + (255,))
    d.line([9, 23, 9, 26], fill=G["coat2"] + (255,))     # 청진기 느낌
    d.point([(9, 27)], fill=G["coatk"] + (255,))
    # 몸에서 흘러내린 초록 방울
    for x, y0, y1 in ((7, 19, 22), (14, 19, 21), (24, 19, 23)):
        d.rectangle([x, y0, x + 1, y1], fill=G["body"] + (255,))
        d.point([(x, y1 + 1), (x + 1, y1 + 1)], fill=G["out"] + (255,))
    # 발
    for fx in (9, 19):
        d.rounded_rectangle([fx, 29, fx + 5, 33], 2, fill=o)
        d.rectangle([fx + 1, 30, fx + 4, 31], fill=G["shade"] + (255,))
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
    doc = algae_doctor()
    paste(im, doc, 40, 196 - 32)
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
