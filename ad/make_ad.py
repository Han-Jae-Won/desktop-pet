"""
상용 업그레이드 버전 홍보 영상 생성기 (릴스/쇼츠 세로 1080x1920, 30fps, 21초).

최신 업그레이드 핵심 기능 6장면:
  1. 8개 캐릭터 그룹(오리지널 스타들) + 왕관 슈퍼 비서 등장
  2. 바탕화면 포스트잇 (할 일↔메모 양방향 연동 · 기한 · ★중요 · #태그 · 펫 꺼도 유지)
  3. 멀티 모니터 원클릭 이동 + 좌우/상하 2·3·4분할 & 2×2 격자 분할
  4. 슈퍼 비서 오프라인 챗봇 + 메모 자동 저장 + 로컬 AI (Ollama/LM Studio)
  5. 영역 캡처 → RapidOCR 한글 자동 복사 + 뽀모도로·집중 통계
  6. 30회 무료 체험 + 정품 라이선스 CTA 엔딩

사용:
  python ad/make_ad.py                  -> ad/desktop_pet_ad.mp4 (+ desktop_pet_ad_9x16.mp4)
  python ad/make_ad.py --stills         -> 장면별 미리보기 PNG 만 (ad/stills/)
  python ad/make_ad.py --cast chiikawa  -> 1그룹 캐릭터 캐스트로 생성 (비상업 참고용)
"""
import math
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import art  # noqa: E402

W, H, FPS = 1080, 1920, 30
FLOOR = 1410                                   # 작업 표시줄 윗면 (인스타/쇼츠 하단 UI 회피)
INK = (26, 28, 42)
DARK_BG = (19, 23, 34)
DARK_SURF = (30, 36, 52)
DARK_BORDER = (82, 100, 138)
ACCENT = (86, 180, 255)
GOLD = (255, 206, 68)
CORAL = (232, 86, 74)
MINT = (46, 178, 120)
VIOLET = (130, 102, 236)

FONT_B = r"C:\Windows\Fonts\malgunbd.ttf"
FONT_R = r"C:\Windows\Fonts\malgun.ttf"
_fonts = {}


def font(size, bold=True):
    key = (size, bold)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(FONT_B if bold else FONT_R, size)
    return _fonts[key]


# ---------------------------------------------------------------- 캐릭터 캐스트 (기본: 상용 안전 오리지널)
CASTS = {
    "original": {
        "trio": ["티노", "우주토끼", "컵케이크곰"],
        "five": ["티노", "우주토끼", "컵케이크곰", "민트봇", "새싹펭귄"],
        "hello": {"티노": "안녕~! 비서 도착!", "우주토끼": "할 일 찰칵!", "컵케이크곰": "메모 자동저장!"},
    },
    "chiikawa": {
        "trio": ["치이카와", "하치와레", "우사기"],
        "five": ["치이카와", "하치와레", "우사기", "모몽가", "쿠리만쥬"],
        "hello": {"치이카와": "흐엥…", "하치와레": "안녕~!", "우사기": "우라!"},
    },
}

ACTIVE_CAST = "original"
if "--cast" in sys.argv:
    _ci = sys.argv.index("--cast")
    if _ci + 1 < len(sys.argv) and sys.argv[_ci + 1] in CASTS:
        ACTIVE_CAST = sys.argv[_ci + 1]

CAST = CASTS[ACTIVE_CAST]
TRIO = CAST["trio"]
FIVE = CAST["five"]
HELLO = CAST["hello"]

_frames = {}


def frames(name, height):
    key = (name, height)
    if key not in _frames:
        _frames[key] = art.frame_pils(name, {}, height, False)
    return _frames[key]


def sprite(name, frame="idle", height=220, d=-1):
    fmap = frames(name, height)
    return fmap.get((frame, d)) or fmap.get(("idle", d)) or next(iter(fmap.values()))


CROWN = art.grid_to_pil(art.CROWN, art.CROWN_PAL, 8)
STAR = art.grid_to_pil(art.STAR, art.STAR_PAL, 9)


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
    im = pil
    if scale != 1.0:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)
    if angle:
        h0 = im.height
        im = im.rotate(-angle, resample=Image.BICUBIC, expand=True)
        bottom += (im.height - h0) / 2
    if alpha < 1.0:
        a = im.split()[3].point(lambda v: int(v * alpha))
        im = im.copy()
        im.putalpha(a)
    img.alpha_composite(im, (int(cx - im.width / 2), int(bottom - im.height)))


def text_w(text, f):
    return f.getlength(text)


def caption(img, lines, y, size=86, color=(255, 255, 255), stroke=INK, t=1.0):
    d = ImageDraw.Draw(img)
    f = font(size)
    k = ease_out(t)
    dy = (1 - k) * 38
    for i, line in enumerate(lines):
        tw = text_w(line, f)
        d.text(((W - tw) / 2, y + i * (size * 1.24) + dy), line, font=f,
               fill=color + (int(255 * k),), stroke_width=max(6, size // 10),
               stroke_fill=stroke + (int(255 * k),))


def badge(img, text, y, fill=(26, 34, 54), fg=GOLD, size=34, t=1.0):
    k = ease_out(t)
    if k <= 0:
        return
    f = font(size)
    tw = text_w(text, f)
    pw, ph = tw + 56, size * 1.75
    x0 = (W - pw) / 2
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x0, y, x0 + pw, y + ph], radius=ph / 2,
                        fill=fill + (int(235 * k),), outline=fg + (int(255 * k),), width=3)
    d.text((x0 + 28, y + (ph - size * 1.2) / 2), text, font=f, fill=fg + (int(255 * k),))


def bubble(img, cx, bottom, text, size=38, fill=(255, 255, 255), fg=INK, t=1.0):
    if t <= 0:
        return
    k = ease_out(t)
    f = font(size)
    tw = text_w(text, f)
    pw, ph = tw + size * 1.1, size * 1.75
    x0 = max(20, min(W - 20 - pw, cx - pw / 2))
    y1 = bottom - 16
    y0 = y1 - ph
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([x0, y0, x0 + pw, y1], radius=ph / 2.4, fill=fill + (255,), outline=INK + (255,), width=4)
    d.polygon([(cx - 13, y1 - 3), (cx + 13, y1 - 3), (cx, y1 + 15)], fill=fill + (255,), outline=INK + (255,))
    d.rectangle([cx - 10, y1 - 7, cx + 10, y1 - 1], fill=fill + (255,))
    d.line([(cx - 13, y1), (cx, y1 + 15), (cx + 13, y1)], fill=INK + (255,), width=4)
    d.text((x0 + (pw - tw) / 2, y0 + (ph - size * 1.22) / 2), text, font=f, fill=fg + (255,))
    if k < 1:
        s = 0.6 + 0.4 * k
        box = layer.crop((int(x0 - 10), int(y0 - 10), int(x0 + pw + 10), int(y1 + 28)))
        box = box.resize((max(1, int(box.width * s)), max(1, int(box.height * s))), Image.LANCZOS)
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        layer.alpha_composite(box, (int(cx - box.width / 2), int(bottom - box.height + 10)))
    img.alpha_composite(layer)


def sign(img, cx, bottom, text, color, size=40):
    bubble(img, cx, bottom, text, size=size, fill=color, fg=(255, 255, 255))


def chip(img, x, y, text, color, size=32):
    d = ImageDraw.Draw(img)
    f = font(size)
    tw = text_w(text, f)
    d.rounded_rectangle([x, y, x + tw + 46, y + size * 1.72], radius=size, fill=color + (255,))
    d.text((x + 23, y + size * 0.28), text, font=f, fill=(255, 255, 255, 255))
    return tw + 46


def sticky_card(img, rect, header_txt, bg, hdr, border, title_fg=(26, 22, 8)):
    x0, y0, x1, y1 = rect
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 8, y0 + 14, x1 + 8, y1 + 14], radius=24, fill=(10, 12, 24, 95))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(rect, radius=24, fill=bg + (255,), outline=border + (255,), width=4)
    d.rounded_rectangle([x0, y0, x1, y0 + 62], radius=24, fill=hdr + (255,), outline=border + (255,), width=4)
    d.rectangle([x0 + 4, y0 + 40, x1 - 4, y0 + 62], fill=hdr + (255,))
    d.text((x0 + 22, y0 + 13), header_txt, font=font(30), fill=title_fg + (255,))
    return d


def dark_window(img, rect, title):
    x0, y0, x1, y1 = rect
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 10, y0 + 16, x1 + 10, y1 + 16], radius=24, fill=(0, 0, 0, 120))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(rect, radius=24, fill=DARK_BG + (252,), outline=ACCENT + (255,), width=4)
    d.rounded_rectangle([x0, y0, x1, y0 + 64], radius=24, fill=DARK_SURF + (255,))
    d.rectangle([x0 + 4, y0 + 40, x1 - 4, y0 + 64], fill=DARK_SURF + (255,))
    d.text((x0 + 26, y0 + 14), title, font=font(30), fill=(242, 246, 255, 255))
    for i, c in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        d.ellipse([x1 - 126 + i * 36, y0 + 22, x1 - 104 + i * 36, y0 + 44], fill=c + (255,))
    return d


# ---------------------------------------------------------------- 배경 (고대비 모던 데스크톱)
def make_desktop():
    bg = Image.new("RGBA", (W, H))
    top, mid, bot = (22, 32, 62), (48, 42, 92), (78, 54, 112)
    px = bg.load()
    for y in range(H):
        t = y / H
        c = [int(lerp(top[i], mid[i], t * 2)) if t < 0.5 else int(lerp(mid[i], bot[i], (t - 0.5) * 2))
             for i in range(3)]
        for x in range(W):
            px[x, y] = (*c, 255)
    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(deco)
    for cx, cy, r, col in (
        (160, 560, 290, (90, 175, 255, 45)),
        (940, 1020, 340, (255, 130, 190, 42)),
        (760, 440, 180, (120, 230, 190, 35)),
        (240, 1350, 240, (160, 120, 255, 38)),
    ):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
    bg.alpha_composite(deco.filter(ImageFilter.GaussianBlur(42)))
    d = ImageDraw.Draw(bg)
    # 하단 작업표시줄 & 릴스 여백
    d.rectangle([0, FLOOR + 100, W, H], fill=(16, 20, 34, 255))
    d.rectangle([0, FLOOR, W, FLOOR + 100], fill=(24, 30, 48, 248))
    d.line([(0, FLOOR), (W, FLOOR)], fill=(86, 120, 180, 255), width=3)
    for i, c in enumerate(((0, 145, 255), (255, 196, 46), (54, 204, 132), (242, 96, 118), (144, 118, 255))):
        x = W / 2 - 230 + i * 100
        d.rounded_rectangle([x, FLOOR + 18, x + 64, FLOOR + 82], radius=16, fill=c + (255,))
    d.text((W - 185, FLOOR + 30), "오후 2:30", font=font(30, False), fill=(210, 222, 245, 255))
    return bg


# ---------------------------------------------------------------- 장면 6종 (총 630f = 21.0s)
SCENES = []


def scene(n):
    def deco(fn):
        SCENES.append((n, fn))
        return fn
    return deco


@scene(90)
def s1_hook(img, f):
    badge(img, "★ 2026 대폭 업그레이드 · 8개 캐릭터 그룹", 230, t=f / 10)
    caption(img, ["바탕화면 AI 비서 +", "포스트잇을 한 번에!"], 315, 92, t=f / 12)
    # 뒤쪽에 살짝 떠있는 미니 포스트잇 예고
    k_p = ease_out((f - 28) / 14)
    if k_p > 0:
        d = sticky_card(img, (110, 610, 520, 860), "오늘 할 일 (3)", (255, 246, 194), (255, 223, 107), (201, 151, 0))
        d.text((136, 692), "★ 기획서 마감  [오늘]", font=font(28), fill=(180, 40, 20, 255))
        d.text((136, 742), "□ 회의록 정리  #업무", font=font(26, False), fill=(40, 35, 20, 255))
        d.text((136, 790), "✓ 메일 회신 완료", font=font(26, False), fill=(120, 115, 90, 255))
        d2 = sticky_card(img, (560, 635, 970, 880), "메모 자동 연동", (220, 248, 228), (156, 226, 178), (30, 142, 72))
        d2.text((586, 718), "3시 회의 핵심 정리", font=font(28), fill=(18, 45, 28, 255))
        d2.text((586, 768), "→ 할 일로 바로 등록!", font=font(26, False), fill=(25, 110, 60, 255))
    # 캐릭터 셋 착지 + 왕관 슈퍼 비서
    for i, name in enumerate(TRIO):
        start = 6 + i * 10
        cx = 240 + i * 300
        t = (f - start) / 16
        if t < 0:
            continue
        if t < 1:
            y = lerp(-200, FLOOR, t * t)
            paste(img, sprite(name, "fall", 220), cx, y)
            continue
        land = f - start - 16
        squash = max(0.0, 1 - land / 6)
        im = sprite(name, "happy" if land < 10 else ("walk1" if (f // 8) % 2 else "idle"), 220)
        im = im.resize((int(im.width * (1 + 0.14 * squash)), int(im.height * (1 - 0.14 * squash))), Image.LANCZOS)
        paste(img, im, cx, FLOOR)
        if i == 0:
            paste(img, CROWN, cx, FLOOR - im.height + 16)
        bubble(img, cx, FLOOR - im.height - 28, HELLO[name], 34, t=(land - 12) / 8)


@scene(120)
def s2_sticky_sync(img, f):
    badge(img, "NEW · 바탕화면 포스트잇", 225, t=f / 10)
    caption(img, ["할 일 ↔ 메모가", "실시간 양방향 연동!"], 305, 88, t=f / 12)

    # 왼쪽: 노란 할 일 포스트잇
    k1 = ease_out((f - 8) / 14)
    if k1 > 0:
        dx = int(lerp(-520, 52, k1))
        r = (dx, 565, dx + 500, 1020)
        d = sticky_card(img, r, "오늘 할 일  [1][2]", (255, 246, 194), (255, 223, 107), (201, 151, 0))
        # 필터 칩
        d.rounded_rectangle([r[0] + 20, r[1] + 74, r[0] + 125, r[1] + 110], radius=14, fill=(235, 168, 0, 255))
        d.text((r[0] + 38, r[1] + 78), "★ 중요", font=font(22), fill=(255, 255, 255, 255))
        d.rounded_rectangle([r[0] + 135, r[1] + 74, r[0] + 235, r[1] + 110], radius=14, fill=(255, 232, 150, 255))
        d.text((r[0] + 152, r[1] + 78), "#업무", font=font(22), fill=(80, 62, 10, 255))
        d.rounded_rectangle([r[0] + 245, r[1] + 74, r[0] + 345, r[1] + 110], radius=14, fill=(255, 232, 150, 255))
        d.text((r[0] + 266, r[1] + 78), "오늘 마감", font=font(20), fill=(80, 62, 10, 255))
        items = [
            ("신제품 런칭 발표", "오늘", True, True),
            ("견적서 회신", "D-1", True, False),
            ("거래처 미팅", "", False, False),
        ]
        for i, (txt, due, imp, linked) in enumerate(items):
            y = r[1] + 134 + i * 86
            done = (i == 2 and f >= 52)
            d.rounded_rectangle([r[0] + 20, y, r[0] + 54, y + 34], radius=7, outline=(160, 120, 10, 255), width=3,
                                fill=(30, 142, 72, 255) if done else None)
            if done:
                d.line([(r[0] + 26, y + 17), (r[0] + 35, y + 26), (r[0] + 49, y + 8)], fill=(255, 255, 255, 255), width=4)
            d.text((r[0] + 68, y - 2), ("★ " if imp else "") + txt, font=font(28),
                   fill=(130, 120, 95, 255) if done else (28, 22, 8, 255))
            if due:
                d.text((r[0] + 365, y + 2), due, font=font(24), fill=(210, 50, 30, 255))
            if linked:
                # 메모 연결 아이콘 강조
                pulse = 1.0 if f < 52 else (1.0 + 0.15 * math.sin(f * 0.4))
                bx0, by0 = r[0] + 426, y - 4
                d.rounded_rectangle([bx0, by0, bx0 + 54, by0 + 42], radius=10,
                                    fill=(30, 142, 72, 255) if f >= 52 else (255, 226, 120, 255))
                d.text((bx0 + 11, by0 + 5), "메모", font=font(18), fill=(255, 255, 255, 255) if f >= 52 else (80, 55, 0, 255))

    # 오른쪽: 민트 메모 포스트잇
    k2 = ease_out((f - 24) / 14)
    if k2 > 0:
        dx = int(lerp(W + 40, 582, k2))
        r2 = (dx, 610, dx + 446, 1020)
        d2 = sticky_card(img, r2, "연결된 메모 · 자동저장", (220, 248, 228), (156, 226, 178), (30, 142, 72))
        d2.text((r2[0] + 24, r2[1] + 84), "신제품 런칭 발표 포인트", font=font(28), fill=(18, 45, 28, 255))
        d2.text((r2[0] + 24, r2[1] + 132), "1. 데모 영상 시연", font=font(25, False), fill=(35, 65, 45, 255))
        d2.text((r2[0] + 24, r2[1] + 172), "2. 포스트잇 4분할 소개", font=font(25, False), fill=(35, 65, 45, 255))
        d2.text((r2[0] + 24, r2[1] + 212), "3. Q&A 및 가격 안내", font=font(25, False), fill=(35, 65, 45, 255))
        d2.rounded_rectangle([r2[0] + 24, r2[1] + 286, r2[0] + 220, r2[1] + 340], radius=14, fill=(30, 142, 72, 255))
        d2.text((r2[0] + 42, r2[1] + 298), "+ 할 일로 등록", font=font(23), fill=(255, 255, 255, 255))
        d2.rounded_rectangle([r2[0] + 232, r2[1] + 286, r2[0] + 332, r2[1] + 340], radius=14, fill=(215, 236, 220, 255))
        d2.text((r2[0] + 256, r2[1] + 298), "복사", font=font(23), fill=(20, 70, 40, 255))
        d2.rounded_rectangle([r2[0] + 344, r2[1] + 286, r2[0] + 424, r2[1] + 340], radius=14, fill=(255, 218, 218, 255))
        d2.text((r2[0] + 362, r2[1] + 298), "삭제", font=font(23), fill=(180, 35, 35, 255))

    # 양방향 화살표
    if f >= 52:
        ka = ease_out((f - 52) / 10)
        d = ImageDraw.Draw(img)
        d.line([(536, 720), (594, 720)], fill=(255, 220, 70, int(255 * ka)), width=8)
        d.polygon([(598, 720), (580, 708), (580, 732)], fill=(255, 220, 70, int(255 * ka)))
        d.polygon([(532, 720), (550, 708), (550, 732)], fill=(255, 220, 70, int(255 * ka)))

    # 하단 기능 칩 & 펫
    chips = [("기한·★중요·#태그", CORAL), ("펫 꺼도 포스트잇 유지", MINT), ("인라인 수정·복사", VIOLET)]
    x = 56
    for i, (txt, col) in enumerate(chips):
        if f >= 66 + i * 8:
            x += chip(img, x, 1058, txt, col, 28) + 14
    paste(img, sprite(TRIO[1], "happy" if f > 52 else "idle", 195, d=1), 240, FLOOR)
    paste(img, sprite(TRIO[2], "walk1" if (f // 6) % 2 else "walk2", 190, d=-1), 820, FLOOR)
    if f >= 78:
        bubble(img, 240, FLOOR - 210, "삭제도 양쪽 동시 반영!", 34, t=(f - 78) / 8)


@scene(105)
def s3_monitor_split(img, f):
    badge(img, "멀티 모니터 · 화면 분할", 225, t=f / 10)
    caption(img, ["클릭 한 번에 모니터 이동,", "2·3·4분할 자동 정렬!"], 305, 84, t=f / 12)

    d = ImageDraw.Draw(img)
    # 상단: 모니터 1 -> 모니터 2 이동
    d.rounded_rectangle([54, 550, 470, 790], radius=22, fill=DARK_SURF + (255,), outline=DARK_BORDER + (255,), width=4)
    d.text((80, 566), "모니터 1", font=font(28), fill=(180, 195, 225, 255))
    d.rounded_rectangle([610, 550, 1026, 790], radius=22, fill=DARK_SURF + (255,), outline=ACCENT + (255,), width=4)
    d.text((636, 566), "모니터 2  [활성]", font=font(28), fill=ACCENT + (255,))
    # 이동하는 미니 포스트잇
    tm = ease_in_out((f - 18) / 22)
    mx = int(lerp(130, 690, tm))
    d.rounded_rectangle([mx, 628, mx + 230, 756], radius=16, fill=(255, 246, 194, 255), outline=(201, 151, 0, 255), width=4)
    d.text((mx + 22, 646), "모니터 [1] [2]", font=font(24), fill=(90, 70, 10, 255))
    d.text((mx + 22, 692), "원클릭 즉시 이동!", font=font(24), fill=(26, 22, 8, 255))
    d.line([(486, 670), (592, 670)], fill=GOLD + (255,), width=7)
    d.polygon([(598, 670), (576, 656), (576, 684)], fill=GOLD + (255,))

    # 하단: 분할 3종 (좌우 3분할, 상하 3분할, 2x2 격자 4분할)
    cols = ((255, 246, 194), (220, 248, 228), (220, 238, 255), (239, 226, 255))
    bdrs = ((201, 151, 0), (30, 142, 72), (29, 111, 214), (124, 58, 237))
    panels = [
        (54, "좌우 2·3·4분할", "h3", 40),
        (386, "상하 2·3·4분할", "v3", 56),
        (718, "2×2 격자 4분할", "q4", 72),
    ]
    for bx, label, kind, start_f in panels:
        kp = ease_out((f - start_f) / 14)
        if kp <= 0:
            continue
        d.text((bx + 20, 825), label, font=font(30), fill=(255, 255, 255, int(255 * kp)))
        d.rounded_rectangle([bx, 872, bx + 308, 1112], radius=20, fill=DARK_SURF + (int(255 * kp),),
                            outline=ACCENT + (int(255 * kp),), width=3)
        if kind == "h3":
            for i in range(3):
                x0 = bx + 12 + i * 96
                d.rounded_rectangle([x0, 886, x0 + 88, 1098], radius=12, fill=cols[i] + (int(255 * kp),),
                                    outline=bdrs[i] + (255,), width=3)
                d.text((x0 + 20, 976), f"{i + 1}/3", font=font(26), fill=INK + (255,))
        elif kind == "v3":
            for i in range(3):
                y0 = 886 + i * 72
                d.rounded_rectangle([bx + 12, y0, bx + 296, y0 + 62], radius=12, fill=cols[i] + (int(255 * kp),),
                                    outline=bdrs[i] + (255,), width=3)
                d.text((bx + 125, y0 + 16), f"{i + 1}/3", font=font(24), fill=INK + (255,))
        else:
            coords = [(12, 886, 148, 988), (158, 886, 296, 988), (12, 998, 148, 1098), (158, 998, 296, 1098)]
            for i, (dx0, y0, dx1, y1) in enumerate(coords):
                d.rounded_rectangle([bx + dx0, y0, bx + dx1, y1], radius=12, fill=cols[i] + (int(255 * kp),),
                                    outline=bdrs[i] + (255,), width=3)
                d.text((bx + (dx0 + dx1) // 2 - 22, (y0 + y1) // 2 - 14), f"{i + 1}/4", font=font(24), fill=INK + (255,))

    paste(img, sprite(FIVE[3], "happy" if f > 60 else "idle", 195, d=1), 300, FLOOR)
    paste(img, sprite(FIVE[1], "walk1" if (f // 6) % 2 else "walk2", 190, d=-1), 780, FLOOR)
    if f >= 74:
        bubble(img, 300, FLOOR - 210, "↺ 버튼으로 원복도 1초!", 36, t=(f - 74) / 8)


@scene(105)
def s4_chatbot_ai(img, f):
    badge(img, "오프라인 챗봇 · 로컬 AI", 225, t=f / 10)
    caption(img, ["말만 걸면 알아서 처리!", "고대비 다크 테마"], 305, 86, t=f / 12)

    rect = (62, 555, 1018, 1090)
    d = dark_window(img, rect, "★ 슈퍼 비서 대화 창  (Ctrl+Alt+C)")
    # 채팅 버블 1 (사용자)
    k1 = ease_out((f - 12) / 12)
    if k1 > 0:
        d.rounded_rectangle([390, 650, 976, 738], radius=22, fill=(38, 102, 206, int(255 * k1)))
        d.text((422, 676), "나: 3시 고객사 미팅 메모하고 할일 넣어줘", font=font(28), fill=(255, 255, 255, int(255 * k1)))
    # 채팅 버블 2 (슈퍼 비서)
    k2 = ease_out((f - 40) / 14)
    if k2 > 0:
        d.rounded_rectangle([96, 766, 920, 916], radius=22, fill=(36, 48, 72, int(255 * k2)),
                            outline=MINT + (int(255 * k2),), width=3)
        d.text((126, 788), "★ 슈퍼 비서:", font=font(28), fill=GOLD + (int(255 * k2),))
        d.text((126, 828), "✓ 메모 자동 저장 + 바탕화면 포스트잇 반영!", font=font(28), fill=(160, 255, 200, int(255 * k2)))
        d.text((126, 868), "✓ 오늘 할 일 등록 + 2:55 알림 예약 완료!", font=font(26, False), fill=(225, 235, 255, int(255 * k2)))
    # 하단 기능 칩
    chips = [("명령 팔레트 Ctrl+Alt+Space", VIOLET), ("Ollama·LM Studio 로컬 AI", (43, 123, 191)), ("메모 자동 저장", MINT)]
    x, y = 96, 948
    for i, (txt, col) in enumerate(chips):
        if f >= 58 + i * 8:
            wdt = font(26).getlength(txt) + 46
            if x + wdt > 980:
                x, y = 96, y + 58
            chip(img, x, y, txt, col, 26)
            x += wdt + 14

    paste(img, sprite(TRIO[0], "happy" if f >= 40 else "idle", 205, d=1), 300, FLOOR)
    paste(img, CROWN, 300, FLOOR - 196)
    paste(img, sprite(FIVE[4], "walk1" if (f // 6) % 2 else "walk2", 190, d=-1), 780, FLOOR)
    if f >= 68:
        bubble(img, 780, FLOOR - 205, "글자 크게·고대비 OK!", 34, t=(f - 68) / 8)


@scene(105)
def s5_ocr_focus(img, f):
    badge(img, "캡처 OCR · 뽀모도로 · 통계", 225, t=f / 10)
    caption(img, ["드래그하면 한글 추출,", "집중 관리까지 완벽!"], 305, 86, t=f / 12)

    # 상단: 캡처 -> RapidOCR -> 자동 복사 파이프라인
    d = dark_window(img, (62, 545, 1018, 790), "[캡처] 영역 캡처 · RapidOCR 한글 추출 (Ctrl+Alt+X)")
    steps = [
        (92, "1. 영역 드래그", (48, 120, 215), 14),
        (396, "2. 한글·영문 OCR", (124, 58, 237), 34),
        (700, "3. 클립보드 복사!", (30, 152, 86), 54),
    ]
    for sx, txt, col, sf in steps:
        ks = ease_out((f - sf) / 12)
        if ks <= 0:
            continue
        d.rounded_rectangle([sx, 636, sx + 286, 748], radius=18, fill=col + (int(245 * ks),))
        d.text((sx + 26, 672), txt, font=font(28), fill=(255, 255, 255, int(255 * ks)))
    if f >= 34:
        d.text((374, 670), "→", font=font(36), fill=GOLD + (255,))
    if f >= 54:
        d.text((678, 670), "→", font=font(36), fill=GOLD + (255,))

    # 중단: 집중 통계 카드 + 기능 칩
    r = (62, 822, 560, 1110)
    d2 = dark_window(img, r, "[통계] 주간 집중 리포트")
    for i, v in enumerate((0.55, 0.82, 0.50, 0.96, 0.78)):
        bh = 150 * v * ease_out((f - 20 - i * 4) / 15)
        bx = r[0] + 54 + i * 82
        d2.rounded_rectangle([bx, r[3] - 32 - bh, bx + 52, r[3] - 32], radius=10,
                             fill=CORAL + (255,) if i == 3 else ACCENT + (255,))

    # 오른쪽 생산성 칩 목록
    r_chips = [("● 뽀모도로 타이머", CORAL), ("● 회의 감지·자동 숨김", (43, 123, 191)),
               ("● 캡처 → PDF 변환", VIOLET), ("● 4탭 그림 도움말", MINT)]
    for i, (txt, col) in enumerate(r_chips):
        if f >= 24 + i * 10:
            chip(img, 594, 830 + i * 70, txt, col, 28)

    # 하단 펫 + 뽀모도로 팻말
    paste(img, sprite(FIVE[4], "walk1" if (f // 6) % 2 else "walk2", 195, d=1), 320, FLOOR)
    secs = max(0, 25 * 60 - 1 - f * 9)
    sign(img, 320, FLOOR - 208, f"집중 {secs // 60:02d}:{secs % 60:02d}", CORAL, 38)
    paste(img, sprite(FIVE[2], "happy", 190, d=-1), 760, FLOOR)
    if f >= 68:
        bubble(img, 760, FLOOR - 205, "퇴근까지 10분!", 36, t=(f - 68) / 8)


@scene(105)
def s6_cta(img, f):
    d = ImageDraw.Draw(img)
    k = ease_out(f / 14)
    f1 = font(124)
    title = "데스크톱 펫"
    tw = text_w(title, f1)
    d.text(((W - tw) / 2, 310 - (1 - k) * 36), title, font=f1, fill=(255, 255, 255, int(255 * k)),
           stroke_width=14, stroke_fill=INK + (int(255 * k),))
    caption(img, ["귀여운 AI 비서 + 포스트잇,", "업무 효율이 달라져요"], 500, 64, color=(235, 244, 255), t=(f - 6) / 12)

    # 5종 오리지널 캐릭터 총출동
    for i, name in enumerate(FIVE):
        cx = 160 + i * 190
        hop = abs(math.sin((f + i * 6) * 0.19)) * 72
        im = sprite(name, "happy" if hop > 32 else "idle", 175)
        paste(img, im, cx, FLOOR - hop)
        if i == 0:
            paste(img, CROWN, cx, FLOOR - hop - im.height + 14)

    if f >= 24:
        kk = ease_out((f - 24) / 10)
        bw, bh = 820, 134
        y0 = 760
        sc = 0.9 + 0.1 * kk + 0.025 * math.sin(f * 0.25)
        layer = Image.new("RGBA", (bw + 40, bh + 40), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.rounded_rectangle([20, 20, bw + 20, bh + 20], radius=67, fill=CORAL + (255,), outline=GOLD + (255,), width=5)
        t_cta = "★ 무료 체험 30회 · 프로필 링크!"
        ft = font(50)
        ld.text((20 + (bw - ft.getlength(t_cta)) / 2, 20 + (bh - 66) / 2), t_cta, font=ft, fill=(255, 255, 255, 255))
        layer = layer.resize((int(layer.width * sc), int(layer.height * sc)), Image.LANCZOS)
        layer.putalpha(layer.split()[3].point(lambda v: int(v * kk)))
        img.alpha_composite(layer, (int(W / 2 - layer.width / 2), int(y0 + bh / 2 - layer.height / 2)))

        sub1 = "Windows 10/11 · 설치 없이 단일 EXE · 정품 라이선스"
        d.text(((W - text_w(sub1, font(32, False))) / 2, 932), sub1, font=font(32, False),
               fill=(210, 224, 248, int(255 * kk)))
        sub2 = "포스트잇 · 4분할 · 한글 OCR · 로컬 AI · 8개 캐릭터 그룹"
        d.text(((W - text_w(sub2, font(30))) / 2, 982), sub2, font=font(30),
               fill=GOLD + (int(255 * kk),))


# ---------------------------------------------------------------- 렌더링
def render_frame(desktop, idx):
    n0 = 0
    for n, fn in SCENES:
        if idx < n0 + n:
            img = desktop.copy()
            local = idx - n0
            fn(img, local)
            fade = max(1 - local / 6, 0) if n0 else 0
            if fade > 0:
                img.alpha_composite(Image.new("RGBA", img.size, (255, 255, 255, int(190 * fade))))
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
        for old in os.listdir(out):
            if old.endswith(".png"):
                os.remove(os.path.join(out, old))
        n0 = 0
        for i, (n, _fn) in enumerate(SCENES):
            for frac in (0.4, 0.85):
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
    out_9x16 = os.path.join(HERE, "desktop_pet_ad_9x16.mp4")
    sys.path.insert(0, HERE)
    import music
    bgm, _, _ = music.render(os.path.join(HERE, "bgm.wav"))
    cmd = [
        ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-", "-i", bgm,
        "-shortest", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-profile:v", "high", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart", out,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = total_frames()
    for i in range(n):
        proc.stdin.write(render_frame(desktop, i).tobytes())
        if i % 90 == 0:
            print(f"  {i}/{n} frames")
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg 실패 (exit {rc})")
    shutil.copy2(out, out_9x16)
    print("done ->", out, f"({n / FPS:.1f}s, cast={ACTIVE_CAST})")


if __name__ == "__main__":
    main()
