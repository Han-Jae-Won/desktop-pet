"""
인스타그램 광고 영상 (릴스용 세로 1080x1920, 30fps, 약 21초) 만들기.

앱의 실제 캐릭터 그림·먹이·하트·별 그림을 써서 장면을 프레임 단위로 그리고
ffmpeg 로 H.264 MP4 를 만듦. 소리는 music.py 가 직접 작곡·합성한 배경음악 + 장면에 맞춘 효과음.

사용: python ad/make_ad.py            -> ad/desktop_pet_ad.mp4
      python ad/make_ad.py --stills   -> 장면별 미리보기 PNG 만 (ad/stills/)
"""
import math
import os
import runpy
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
P = runpy.run_path(os.path.join(ROOT, "pet.pyw"), run_name="ad")

W, H, FPS = 1080, 1920, 30
FLOOR = 1400                                   # 작업 표시줄 윗면 (캐릭터가 걷는 바닥)
# 릴스 화면 아래쪽 ~420px 과 오른쪽 아래는 인스타 버튼·글이 덮으므로 캐릭터·글은 그 위에 둠
INK = (58, 42, 32)
FONT_B = r"C:\Windows\Fonts\malgunbd.ttf"
FONT_R = r"C:\Windows\Fonts\malgun.ttf"
_fonts = {}


def font(size, bold=True):
    key = (size, bold)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(FONT_B if bold else FONT_R, size)
    return _fonts[key]


# ---------------------------------------------------------------- 캐릭터 그림
_frames = {}


def frames(name, height):
    key = (name, height)
    if key not in _frames:
        _frames[key] = P["frame_pils"](name, {}, height, False)
    return _frames[key]


def sprite(name, frame="idle", height=230, d=-1):
    return frames(name, height)[(frame, d)]


def grid(grid_rows, pal, scale):
    return P["grid_to_pil"](grid_rows, pal, scale)


FOOD = grid(P["FOODS"]["곰"][1], P["FOOD_PAL"], 13)          # 꿀단지
HEART = grid(P["HEART"], P["FOOD_PAL"], 7)
STAR = grid(P["STAR"], P["STAR_PAL"], 11)
STAR_S = grid(P["STAR"], P["STAR_PAL"], 6)


# ---------------------------------------------------------------- 그리기 도우미
def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    t = max(0.0, min(1.0, t))
    return 3 * t * t - 2 * t * t * t


def lerp(a, b, t):
    return a + (b - a) * t


def paste(img, pil, cx, bottom, scale=1.0, angle=0.0, alpha=1.0):
    """pil 을 (가로 중심 cx, 아래 끝 bottom)에 붙임. angle 은 시계 방향(도)."""
    im = pil
    if scale != 1.0:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)
    if angle:
        h0 = im.height
        im = im.rotate(-angle, resample=Image.BICUBIC, expand=True)
        bottom += (im.height - h0) / 2               # 회전은 몸 가운데 기준
    if alpha < 1.0:
        a = im.split()[3].point(lambda v: int(v * alpha))
        im = im.copy()
        im.putalpha(a)
    img.alpha_composite(im, (int(cx - im.width / 2), int(bottom - im.height)))


def text_w(text, f):
    return f.getlength(text)


def caption(img, lines, y, size=92, color=(255, 255, 255), stroke=INK, t=1.0):
    """화면 위쪽 큰 문구 (아래에서 살짝 올라오며 나타남)."""
    d = ImageDraw.Draw(img)
    f = font(size)
    k = ease_out(t)
    dy = (1 - k) * 40
    for i, line in enumerate(lines):
        tw = text_w(line, f)
        d.text(((W - tw) / 2, y + i * (size * 1.25) + dy), line, font=f,
               fill=color + (int(255 * k),), stroke_width=max(6, size // 10),
               stroke_fill=stroke + (int(255 * k),))


def bubble(img, cx, bottom, text, size=40, fill=(255, 255, 255), fg=INK, t=1.0):
    """말풍선 (아래 꼬리가 cx, bottom 을 가리킴). t: 0~1 뾰롱 나타나기."""
    if t <= 0:
        return
    k = ease_out(t)
    f = font(size)
    tw = text_w(text, f)
    pw, ph = tw + size * 1.1, size * 1.75
    x0 = max(20, min(W - 20 - pw, cx - pw / 2))
    y1 = bottom - 18
    y0 = y1 - ph
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([x0, y0, x0 + pw, y1], radius=ph / 2.4, fill=fill + (255,), outline=INK + (255,),
                        width=5)
    d.polygon([(cx - 14, y1 - 3), (cx + 14, y1 - 3), (cx, y1 + 16)], fill=fill + (255,), outline=INK + (255,))
    d.rectangle([cx - 11, y1 - 7, cx + 11, y1 - 1], fill=fill + (255,))
    d.line([(cx - 14, y1), (cx, y1 + 16), (cx + 14, y1)], fill=INK + (255,), width=5)
    d.text((x0 + (pw - tw) / 2, y0 + (ph - size * 1.25) / 2), text, font=f, fill=fg + (255,))
    if k < 1:
        s = 0.6 + 0.4 * k
        box = layer.crop((int(x0 - 10), int(y0 - 10), int(x0 + pw + 10), int(y1 + 30)))
        box = box.resize((max(1, int(box.width * s)), max(1, int(box.height * s))), Image.LANCZOS)
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        layer.alpha_composite(box, (int(cx - box.width / 2), int(bottom - box.height + 10)))
    img.alpha_composite(layer)


def sign(img, cx, bottom, text, color, size=44):
    """캐릭터가 머리 위에 드는 팻말."""
    bubble(img, cx, bottom, text, size=size, fill=color, fg=(255, 255, 255))


def hp_bar(img, cx, y, hp):
    d = ImageDraw.Draw(img)
    w = 150
    d.rounded_rectangle([cx - w / 2, y, cx + w / 2, y + 22], radius=11, fill=INK + (255,))
    color = (76, 175, 80) if hp > 50 else (255, 179, 0) if hp > 25 else (229, 57, 53)
    if hp > 0:
        d.rounded_rectangle([cx - w / 2 + 4, y + 4, cx - w / 2 + 4 + (w - 8) * hp / 100, y + 18], radius=7,
                            fill=color + (255,))


def window(img, rect, title, body=None):
    """앱 창 모양 (그림자 + 제목 표시줄)."""
    x0, y0, x1, y1 = rect
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 10, y0 + 16, x1 + 10, y1 + 16], radius=22, fill=(30, 30, 60, 70))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(rect, radius=22, fill=(255, 255, 255, 255))
    d.rounded_rectangle([x0, y0, x1, y0 + 64], radius=22, fill=(240, 236, 250, 255))
    d.rectangle([x0, y0 + 40, x1, y0 + 64], fill=(240, 236, 250, 255))
    d.text((x0 + 28, y0 + 12), title, font=font(30, False), fill=(90, 80, 110, 255))
    for i, c in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        d.ellipse([x1 - 130 + i * 38, y0 + 22, x1 - 108 + i * 38, y0 + 44], fill=c + (255,))
    if body:
        body(d, rect)


def cursor(img, x, y, press=0.0):
    d = ImageDraw.Draw(img)
    pts = [(x, y), (x, y + 64), (x + 17, y + 49), (x + 29, y + 76), (x + 40, y + 71), (x + 28, y + 45),
           (x + 49, y + 45)]
    d.polygon(pts, fill=(255, 255, 255, 255), outline=(20, 20, 20, 255))
    d.line(pts + [pts[0]], fill=(20, 20, 20, 255), width=4)
    if press > 0:
        r = 20 + 50 * press
        d.ellipse([x - r, y - r, x + r, y + r], outline=(255, 255, 255, int(255 * (1 - press))), width=6)


def chip(img, x, y, text, color, size=40):
    d = ImageDraw.Draw(img)
    f = font(size)
    tw = text_w(text, f)
    d.rounded_rectangle([x, y, x + tw + 52, y + size * 1.7], radius=size, fill=color + (255,))
    d.text((x + 26, y + size * 0.3), text, font=f, fill=(255, 255, 255, 255))
    return tw + 52


def card(img, rect, alpha=1.0):
    x0, y0, x1, y1 = rect
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 6, y0 + 12, x1 + 6, y1 + 12], radius=30,
                                         fill=(40, 30, 80, int(60 * alpha)))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12)))
    ImageDraw.Draw(img).rounded_rectangle(rect, radius=30, fill=(255, 255, 255, int(250 * alpha)))


# ---------------------------------------------------------------- 배경 (바탕화면)
def make_desktop():
    bg = Image.new("RGBA", (W, H))
    top, mid, bot = (186, 214, 255), (236, 214, 255), (255, 214, 228)
    px = bg.load()
    for y in range(H):
        t = y / H
        c = [int(lerp(top[i], mid[i], t * 2)) if t < 0.5 else int(lerp(mid[i], bot[i], (t - 0.5) * 2))
             for i in range(3)]
        for x in range(W):
            px[x, y] = (*c, 255)
    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(deco)
    for cx, cy, r, a in ((150, 700, 260, 50), (950, 1100, 320, 45), (700, 520, 160, 40), (260, 1450, 200, 40)):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, a))
    bg.alpha_composite(deco.filter(ImageFilter.GaussianBlur(30)))
    d = ImageDraw.Draw(bg)
    d.rectangle([0, FLOOR + 100, W, H], fill=(226, 216, 246, 255))  # 아래: 책상 (인스타 글이 덮는 자리)
    for y in range(FLOOR + 100, H, 6):
        a = int(40 * (y - FLOOR - 100) / (H - FLOOR - 100))
        d.line([(0, y), (W, y)], fill=(200, 186, 236, a))
    d.rectangle([0, FLOOR, W, FLOOR + 100], fill=(250, 248, 255, 245))  # 작업 표시줄
    d.line([(0, FLOOR), (W, FLOOR)], fill=(210, 200, 235, 255), width=3)
    for i, c in enumerate(((0, 120, 215), (255, 185, 0), (90, 200, 120), (230, 90, 120), (120, 110, 230))):
        x = W / 2 - 230 + i * 100
        d.rounded_rectangle([x, FLOOR + 18, x + 64, FLOOR + 82], radius=16, fill=c + (255,))
    d.text((W - 170, FLOOR + 30), "오후 2:30", font=font(30, False), fill=(90, 80, 110, 255))
    return bg


# ---------------------------------------------------------------- 장면
SCENES = []          # (길이 프레임, 함수)


def scene(n):
    def deco(fn):
        SCENES.append((n, fn))
        return fn
    return deco


TRIO = ["치이카와", "하치와레", "우사기"]
HELLO = {"치이카와": "흐엥…", "하치와레": "안녕~!", "우사기": "우라!"}


@scene(90)
def s_hook(img, f):
    caption(img, ["내 바탕화면에", "친구가 산다?!"], 300, 104, t=f / 12)
    for i, name in enumerate(TRIO):
        start = 8 + i * 10
        cx = 270 + i * 270
        t = (f - start) / 16
        if t < 0:
            continue
        if t < 1:                                    # 떨어짐
            y = lerp(-200, FLOOR, t * t)
            paste(img, sprite(name, "fall"), cx, y)
            continue
        land = f - start - 16
        squash = max(0.0, 1 - land / 6)
        im = sprite(name, "happy" if land < 8 else ("walk1" if (f // 8) % 2 else "idle"))
        im = im.resize((int(im.width * (1 + 0.15 * squash)), int(im.height * (1 - 0.15 * squash))),
                       Image.LANCZOS)
        paste(img, im, cx, FLOOR)
        bubble(img, cx, FLOOR - 240, HELLO[name], 44, t=(land - 14) / 8)


@scene(105)
def s_climb(img, f):
    caption(img, ["창 위를 걷고,", "벽도 타요"], 300, 100, t=f / 12)
    rect = (400, 840, 940, 1330)
    window(img, rect, "보고서.docx", lambda d, r: [d.rounded_rectangle(
        [r[0] + 40, r[1] + 110 + k * 70, r[2] - 40 - (k % 3) * 120, r[1] + 140 + k * 70], radius=12,
        fill=(232, 228, 245, 255)) for k in range(7)])
    name, h = "하치와레", 200
    x0, ytop = rect[0], rect[1]
    if f < 25:                                       # 바닥 걷기 -> 창 옆면
        cx = lerp(250, x0 - h * 0.45, f / 25)
        paste(img, sprite(name, "walk1" if (f // 5) % 2 else "walk2", h, d=1), cx, FLOOR)
    elif f < 70:                                     # 창 왼쪽 면 오르기 (발이 오른쪽)
        t = (f - 25) / 45
        cy = lerp(FLOOR - h * 0.5, ytop + h * 0.5, ease_in_out(t))
        im = sprite(name, "walk1" if (f // 5) % 2 else "walk2", h, d=1).transpose(Image.Transpose.ROTATE_90)
        img.alpha_composite(im, (int(x0 - im.width), int(cy - im.height / 2)))
    else:                                            # 제목 표시줄 위 걷기
        t = (f - 70) / 35
        cx = lerp(x0 + 90, x0 + 330, t)
        paste(img, sprite(name, "walk1" if (f // 5) % 2 else "walk2", h, d=1), cx, ytop + 6)
        bubble(img, cx, ytop - h - 6, "여기 높다!", 42, t=(f - 76) / 8)
    # 왼쪽 화면 벽을 타는 우사기 (발이 왼쪽)
    u = sprite("우사기", "walk1" if (f // 6) % 2 else "walk2", 170).transpose(Image.Transpose.ROTATE_270)
    uy = lerp(1120, 760, ease_in_out(f / 105))
    img.alpha_composite(u, (0, int(uy - u.height / 2)))


@scene(105)
def s_feed(img, f):
    caption(img, ["간식 주면", "쑥쑥 자라요"], 300, 100, t=f / 12)
    name, cx = "치이카와", 470
    grow = ease_out((f - 70) / 18) if f >= 70 else 0
    h = int(230 * (1 + 0.55 * grow))
    # 커서가 와서 클릭
    if f < 22:
        cursor(img, lerp(900, cx + 20, ease_in_out(f / 18)), lerp(1300, FLOOR - 140, ease_in_out(f / 18)))
    elif f < 30:
        cursor(img, cx + 20, FLOOR - 140, press=(f - 22) / 8)
    eating = 26 <= f < 66
    frame = ("happy" if (f // 5) % 2 else "blink") if eating else ("happy" if f >= 66 else "idle")
    paste(img, sprite(name, frame, h), cx, FLOOR)
    if 24 <= f < 66:                                 # 꿀단지 떨어지고 3번에 나눠 먹음
        fy = min(FLOOR, lerp(FLOOR - 260, FLOOR, (f - 24) / 8))
        stage = min(2, max(0, (f - 34) // 11))
        food = FOOD.crop((0, 0, FOOD.width - stage * FOOD.width // 3, FOOD.height))
        paste(img, food, cx + 175, fy)
        bubble(img, cx, FLOOR - h - 20, "냠냠", 46, t=(f - 30) / 6)
    for k in range(3):                               # 하트
        t = (f - 60 - k * 5) / 30
        if 0 < t < 1:
            paste(img, HEART, cx - 150 + k * 150, FLOOR - h - 30 - t * 160, alpha=1 - t * 0.7)
    if f >= 70:                                      # 레벨 업!
        bubble(img, cx, FLOOR - h - 20, "쑥쑥! 레벨 업!", 50, fill=(255, 214, 79), t=(f - 72) / 8)
        for k in range(6):
            a = k / 6 * math.tau + f * 0.08
            r = 180 + 40 * math.sin(f * 0.3 + k)
            paste(img, STAR_S, cx + math.cos(a) * r, FLOOR - h / 2 + math.sin(a) * r * 0.7, alpha=0.9)
    # 옆에서 구경하는 우사기
    paste(img, sprite("우사기", "idle", 170), 820, FLOOR)


@scene(105)
def s_play(img, f):
    caption(img, ["곡예도 하고,", "한판 승부도!"], 300, 100, t=f / 12)
    # 왼쪽: 우사기 공중제비
    t = (f % 52) / 34
    if t < 1:
        y = FLOOR - math.sin(math.pi * t) * 330
        paste(img, sprite("우사기", "happy", 180), 190, y, angle=360 * ease_in_out(t))
    else:
        paste(img, sprite("우사기", "happy", 180), 190, FLOOR)
        bubble(img, 190, FLOOR - 200, "짠!", 44, t=(f % 52 - 34) / 6)
    # 오른쪽: 치이카와 vs 하치와레 전투
    a_x, b_x = 500, 780
    hp = [100, 100]
    hits = [(20, 1, 34), (46, 0, 28), (72, 1, 41)]   # (프레임, 맞는 쪽, 피해)
    off = [0, 0]
    yoff = [0, 0]
    star = None
    for t0, who, dmg in hits:
        if f >= t0 + 6:
            hp[who] -= dmg
        k = f - t0
        atk = 1 - who
        if 0 <= k < 6:                               # 돌진
            off[atk] = (1 if atk == 0 else -1) * 40 * (k / 6)
            yoff[atk] = -math.sin(math.pi * k / 6) * 40
        elif 6 <= k < 18:                            # 맞고 튕겨 나감
            q = (k - 6) / 12
            off[who] = (1 if who == 1 else -1) * 30 * (1 - (1 - q) ** 2)
            yoff[who] = -math.sin(math.pi * q) * 30
            if k < 13:
                star = (b_x - 70 if who == 1 else a_x + 70, FLOOR - 120, 1 - (k - 6) / 7)
    names = ("치이카와", "하치와레")
    for i, (bx, name) in enumerate(((a_x, names[0]), (b_x, names[1]))):
        d = 1 if i == 0 else -1
        done = f >= 92
        frame = "happy" if done and i == 0 else ("fall" if any(0 <= f - t0 - 6 < 12 and w == i
                                                              for t0, w, _ in hits) else "idle")
        paste(img, sprite(name, frame, 190, d=d), bx + off[i], FLOOR + yoff[i])
        hp_bar(img, bx + off[i], FLOOR - 230 + yoff[i], max(0, hp[i]))
    if star:
        paste(img, STAR, star[0], star[1], scale=0.7 + 0.5 * star[2])
    if f >= 92:
        bubble(img, a_x, FLOOR - 250, "이겼다!", 44, t=(f - 92) / 6)


@scene(135)
def s_work(img, f):
    caption(img, ["일할 땐", "든든한 비서"], 300, 100, t=f / 12)
    # 왼쪽 위 카드: 오늘 할 일
    k1 = ease_out((f - 10) / 14)
    if k1 > 0:
        r = (int(lerp(-500, 60, k1)), 600, int(lerp(-500, 60, k1)) + 560, 940)
        card(img, r)
        d = ImageDraw.Draw(img)
        d.text((r[0] + 36, r[1] + 26), "오늘 할 일", font=font(40), fill=INK + (255,))
        rows = [("보고서 작성", "D-1", (239, 108, 0), "★★"), ("회의 자료 준비", "오늘", (230, 81, 0), "★"),
                ("메일 답장", "", (0, 0, 0), "")]
        for i, (txt, due, dc, st) in enumerate(rows):
            y = r[1] + 100 + i * 66
            done = i == 2 and f > 60
            d.rounded_rectangle([r[0] + 36, y, r[0] + 74, y + 38], radius=8, outline=(150, 140, 200, 255),
                                width=4, fill=(109, 91, 168, 255) if done else None)
            if done:
                d.line([(r[0] + 44, y + 19), (r[0] + 53, y + 29), (r[0] + 68, y + 9)], fill=(255, 255, 255, 255),
                       width=5)
            d.text((r[0] + 92, y - 2), txt, font=font(36, False), fill=(150, 150, 150, 255) if done else INK + (255,))
            if due:
                d.text((r[0] + 380, y), due, font=font(30), fill=dc + (255,))
            if st:
                d.text((r[0] + 470, y), st, font=font(30), fill=(242, 169, 0, 255))
    # 오른쪽 카드: 집중 통계
    k2 = ease_out((f - 24) / 14)
    if k2 > 0:
        x = int(lerp(W + 40, 650, k2))
        r = (x, 600, x + 370, 940)
        card(img, r)
        d = ImageDraw.Draw(img)
        d.text((r[0] + 30, r[1] + 26), "이번 주 집중", font=font(36), fill=INK + (255,))
        for i, v in enumerate((0.5, 0.8, 0.45, 0.95, 0.7)):
            bh = 200 * v * ease_out((f - 30 - i * 3) / 15)
            bx = r[0] + 40 + i * 62
            d.rounded_rectangle([bx, r[3] - 40 - bh, bx + 40, r[3] - 40], radius=10,
                                fill=(224, 83, 63, 255) if i == 3 else (122, 167, 216, 255))
    # 기능 칩
    chips = [("뽀모도로", (224, 83, 63)), ("할 일·마감", (109, 91, 168)), ("회의 감지", (43, 123, 191)),
             ("습관", (46, 157, 91)), ("퇴근 알림", (217, 130, 43))]
    x, y = 60, 962
    for i, (txt, col) in enumerate(chips):
        if f < 40 + i * 6:
            break
        wdt = font(32).getlength(txt) + 52
        if x + wdt > W - 60:
            x, y = 60, y + 70
        chip(img, x, y, txt, col, 32)
        x += wdt + 18
    # 아래: 팻말 든 하치와레 + 알림 말풍선 든 치이카와
    paste(img, sprite("하치와레", "walk1" if (f // 6) % 2 else "walk2", 200, d=1), 330, FLOOR)
    secs = max(0, 25 * 60 - 1 - f * 9)
    if f < 100:
        sign(img, 330, FLOOR - 212, f"집중 {secs // 60:02d}:{secs % 60:02d} · 3/6", (224, 83, 63), 42)
    else:
        sign(img, 330, FLOOR - 212, "퇴근까지 10분", (217, 130, 43), 42)
    paste(img, sprite("치이카와", "idle", 190), 740, FLOOR)
    if 60 <= f < 120:
        bubble(img, 740, FLOOR - 200, "3시 회의 5분 전!", 40, t=(f - 60) / 8)


@scene(90)
def s_cta(img, f):
    d = ImageDraw.Draw(img)
    k = ease_out(f / 14)
    f1 = font(130)
    title = "데스크톱 펫"
    tw = text_w(title, f1)
    d.text(((W - tw) / 2, 380 - (1 - k) * 40), title, font=f1, fill=(255, 255, 255, int(255 * k)),
           stroke_width=14, stroke_fill=INK + (int(255 * k),))
    caption(img, ["귀여움 + 생산성,", "바탕화면에 한 번에"], 590, 70, t=(f - 6) / 12)
    names = ["치이카와", "하치와레", "우사기", "모몽가", "쿠리만쥬"]
    for i, name in enumerate(names):
        cx = 170 + i * 175
        hop = abs(math.sin((f + i * 6) * 0.18)) * 70
        paste(img, sprite(name, "happy" if hop > 35 else "idle", 170), cx, FLOOR - hop)
    if f >= 30:
        kk = ease_out((f - 30) / 10)
        bw, bh = 760, 130
        x0, y0 = (W - bw) / 2, 900
        sc = 0.9 + 0.1 * kk + 0.03 * math.sin(f * 0.25)
        layer = Image.new("RGBA", (bw + 40, bh + 40), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.rounded_rectangle([20, 20, bw + 20, bh + 20], radius=65, fill=(224, 83, 63, 255))
        t = "프로필 링크에서 만나요!"
        ft = font(56)
        ld.text((20 + (bw - ft.getlength(t)) / 2, 20 + (bh - 74) / 2), t, font=ft, fill=(255, 255, 255, 255))
        layer = layer.resize((int(layer.width * sc), int(layer.height * sc)), Image.LANCZOS)
        layer.putalpha(layer.split()[3].point(lambda v: int(v * kk)))
        img.alpha_composite(layer, (int(W / 2 - layer.width / 2), int(y0 + bh / 2 - layer.height / 2)))
        d = ImageDraw.Draw(img)
        sub = "Windows 데스크톱용"
        d.text(((W - text_w(sub, font(38, False))) / 2, 1060), sub, font=font(38, False),
               fill=(90, 80, 110, int(255 * kk)))


# ---------------------------------------------------------------- 만들기
def render_frame(desktop, idx):
    """전체 타임라인의 idx 번째 프레임 (장면 사이 0.2초 흰 번쩍 전환)."""
    n0 = 0
    for n, fn in SCENES:
        if idx < n0 + n:
            img = desktop.copy()
            local = idx - n0
            fn(img, local)
            fade = max(1 - local / 6, 0) if n0 else 0
            if fade > 0:
                img.alpha_composite(Image.new("RGBA", img.size, (255, 255, 255, int(200 * fade))))
            return img.convert("RGB")
        n0 += n
    return desktop.convert("RGB")


def total_frames():
    return sum(n for n, _ in SCENES)


def main():
    desktop = make_desktop()
    if "--stills" in sys.argv:
        out = os.path.join(HERE, "stills")
        os.makedirs(out, exist_ok=True)
        n0 = 0
        for i, (n, fn) in enumerate(SCENES):
            for frac in (0.35, 0.8):
                idx = n0 + int(n * frac)
                render_frame(desktop, idx).save(os.path.join(out, f"scene{i + 1}_{int(frac * 100)}.png"))
            n0 += n
        print("stills ->", out)
        return
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    out = os.path.join(HERE, "desktop_pet_ad.mp4")
    sys.path.insert(0, HERE)
    import music                                   # 배경음악 + 효과음 (장면 타이밍에 맞춤)
    bgm, _, _ = music.render(os.path.join(HERE, "bgm.wav"))
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", bgm,
           "-shortest", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           "-profile:v", "high", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart", out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = total_frames()
    for i in range(n):
        proc.stdin.write(render_frame(desktop, i).tobytes())
        if i % 60 == 0:
            print(f"  {i}/{n} frames")
    proc.stdin.close()
    proc.wait()
    print("done ->", out, f"({n / FPS:.1f}s)")


if __name__ == "__main__":
    main()
