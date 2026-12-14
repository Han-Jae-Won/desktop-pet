"""그림: 도트 스프라이트, 캐릭터 그림·그룹·애니메이션, 성장 단계, 효과 그림"""
import os
import sys
import time
import tkinter as tk
from collections import OrderedDict
from ctypes import wintypes as wt

from PIL import Image, ImageDraw, ImageTk

import productivity as prod

from winapi import user32


# ---------------------------------------------------------------- 스프라이트 --
S = 4                    # 픽셀 확대 배율
KEY = "#ff00ff"          # 투명 처리 색
W, H = 180, 160          # 펫 창 크기 (말풍선 공간 포함)
TICK = 30                # ms
SLOW_STEP = 4            # 모두 쉴 때는 틱을 이만큼 느리게 (120ms)
GRAVITY = 0.7

# 그림 문자: K 외곽선, W 털색, D 진한 색, B 배/주둥이, E 눈, H 눈 반짝,
#            P 볼/코, O 부리/발.  각 캐릭터는 몸통 13줄(0~12) + 다리 2줄.
#            눈은 5~6번째 줄, 입은 8번째 줄 (깜빡임/입 벌림 자동 생성).
LEGS_STAND = ["..KWWK....KWWK..", "..KKKK....KKKK.."]
LEGS_A = [".KWWK......KWWK.", ".KKKK......KKKK."]
LEGS_B = ["...KWWK..KWWK...", "...KKKK..KKKK..."]
COMMON_LINES = ["안녕!", "심심해...", "여기 높다!", "일 열심히 해!",
                "산책 중~", "쉬엄쉬엄 해요", "뭐 해?", "같이 놀자!"]

SPECIES = {
    "고양이": dict(
        rows=[
            "..K.........K...",
            ".KWK.......KWK..",
            ".KWWK.....KWWK..",
            ".KWWWKKKKKWWWK..",
            "KWWWWWWWWWWWWWK.",
            "KWWEHWWWWWEHWWK.",
            "KWWEEWWWWWEEWWK.",
            "KWPWWWWKWWWWPWK.",
            "KWWWWWKWKWWWWWK.",
            ".KWWWWWWWWWWWK.K",
            ".KWWWWWWWWWWWKWK",
            ".KWWWWWWWWWWWWK.",
            "..KWWWWWWWWWWK..",
        ],
        mouth_o="KWWWWWKKKWWWWWK.",
        coats=[{"W": c} for c in ("#ffc46b", "#d9d9d9", "#fff1dc", "#f6b0c8", "#a8d8ea")],
        lines=["냐옹~", "냥냥", "골골골..."], hello="냐옹!", speed=2.0),
    "강아지": dict(
        rows=[
            "................",
            "....KKKKKKK.....",
            "..KKWWWWWWWKK...",
            ".KDDKWWWWWKDDK..",
            "KDDDKWWWWWKDDDK.",
            "KDDKWEHWWEHWKDDK",
            "KDDKWEEWWEEWKDDK",
            ".KDKWBBKKBBWKDK.",
            "..KKWBBBBBBWKK..",
            "..KWWWWWWWWWK.K.",
            "..KWWWBBBWWWKKWK",
            "..KWWBBBBBWWWK..",
            "..KWWWWWWWWWWK..",
        ],
        mouth_o="..KKWBBKKBBWKK..",
        coats=[{"W": "#d9a066", "D": "#7a4a2a"}, {"W": "#f0d9b5", "D": "#a0522d"},
               {"W": "#ffffff", "D": "#5a4636"}],
        lines=["멍멍!", "산책 가자!", "꼬리 살랑살랑~"], hello="멍!", speed=2.6),
    "토끼": dict(
        rows=[
            "...KK.....KK....",
            "..KWPK...KPWK...",
            "..KWPK...KPWK...",
            "..KWPK...KPWK...",
            ".KKWWKKKKKWWKK..",
            "KWWEHWWWWWEHWWK.",
            "KWWEEWWWWWEEWWK.",
            "KWPWWWWPWWWWPWK.",
            "KWWWWWKWKWWWWWK.",
            ".KWWWWWWWWWWWK..",
            ".KWWWWWWWWWWWKK.",
            ".KWWWWWWWWWWWKWK",
            "..KWWWWWWWWWWKK.",
        ],
        mouth_o="KWWWWWKKKWWWWWK.",
        coats=[{"W": "#ffffff", "P": "#ffb3c6"}, {"W": "#f2e6d9", "P": "#ffb3c6"},
               {"W": "#ded5ee", "P": "#ff9fbf"}],
        lines=["깡총깡총", "당근 줘~", "귀 쫑긋!"], hello="깡총!", speed=2.2),
    "병아리": dict(
        rows=[
            "................",
            ".......K........",
            "......K.........",
            "....KKKKKKK.....",
            "..KKWWWWWWWKK...",
            ".KWWEHWWWEHWWK..",
            ".KWWEEWWWEEWWK..",
            ".KWPWWOOOWWPWK..",
            "KWWWWWWOWWWWWWK.",
            "KDWWWWWWWWWWWDK.",
            "KDDWWWWWWWWWDDK.",
            ".KDWWWWWWWWWDK..",
            "..KKWWWWWWWKK...",
        ],
        mouth_o="KWWWWWOOOWWWWWK.",
        legs=([".....O...O......", "....OOO.OOO....."],
              ["....O.....O.....", "...OOO...OOO...."],
              ["......O.O.......", ".....OOOOOO....."]),
        sleep_row="...KKKKKKKKK....",
        coats=[{"W": "#ffe066", "D": "#f2c230"}, {"W": "#fff3a8", "D": "#f5d76e"}],
        lines=["삐약삐약", "삐약!", "엄마 어딨어?"], hello="삐약!", speed=3.0),
    "곰": dict(
        rows=[
            "................",
            ".KKK.......KKK..",
            "KWDWK.....KWDWK.",
            "KWWWKKKKKKKWWWK.",
            "KWWWWWWWWWWWWWK.",
            "KWWEHWWWWWEHWWK.",
            "KWWEEWWWWWEEWWK.",
            "KWWWWBBKBBWWWWK.",
            "KWWWWBKBKBWWWWK.",
            ".KWWWWWWWWWWWK..",
            ".KWWWBBBBBWWWK..",
            ".KWWWBBBBBWWWK..",
            "..KWWWWWWWWWWK..",
        ],
        mouth_o="KWWWWBKKKBWWWWK.",
        coats=[{"W": "#9c6b45", "B": "#e8c9a0", "D": "#5b3a24"},
               {"W": "#5b4636", "B": "#c9a27e", "D": "#2e2018"},
               {"W": "#f5f5f5", "B": "#e2e2e2", "D": "#c8c8c8"}],
        lines=["꿀 먹고 싶다", "졸려...", "어흥? 아니 곰이야"], hello="안녕~", speed=1.6),
}
SPR_W, SPR_H = 16 * S, 15 * S


# 산타 모자 (머리 위 0~3줄, 3~14번째 칸을 덮어씀)
SANTA_HAT = ["..........KKKww.",
             "......KKKKRRK...",
             "....KKRRRRRRK...",
             "...KwwwwwwwwwK.."]


def put_hat(rows):
    rows = list(rows)
    for r, hat_row in enumerate(SANTA_HAT):
        rows[r] = rows[r][:3] + hat_row[3:15] + rows[r][15:]
    return rows


def make_frames(sp, hat=False):
    rows = put_hat(sp["rows"]) if hat else sp["rows"]
    shut = list(rows)
    shut[5] = rows[5].replace("E", "W").replace("H", "W")
    shut[6] = rows[6].replace("E", "K").replace("H", "W")

    def mouth_o(g):
        g = list(g)
        g[8] = sp["mouth_o"]
        return g

    stand, a, b = sp.get("legs", (LEGS_STAND, LEGS_A, LEGS_B))
    return {
        "idle":  rows + stand,
        "blink": shut + stand,
        "walk1": rows + a,
        "walk2": rows + b,
        "fall":  mouth_o(rows) + a,
        "happy": mouth_o(shut) + stand,
        "sleep": ["." * 16] + shut + [sp.get("sleep_row", "..KKKKKKKKKKKK..")],
    }


def palette(coat):
    pal = {"K": "#3a2a20", "W": "#ffffff", "D": "#7a4a2a", "B": "#fff4e6",
           "E": "#1b1b1b", "H": "#ffffff", "P": "#ff8fa0", "O": "#ff9a3c",
           "R": "#e53935", "w": "#ffffff"}            # R, w: 산타 모자
    pal.update(coat)
    return pal


def tray_icon_image(size=64, names=None):
    """트레이·exe 아이콘: 첫 번째 그림 캐릭터 (names 를 주면 그중 첫 그림 캐릭터, 없으면 도트 고양이)."""
    pics = [n for n in (names or IMAGE_CHARS) if "image" in SPECIES[n]] or IMAGE_CHARS
    if pics:
        src = load_char_image(SPECIES[pics[0]]["image"]).copy()
        src.thumbnail((size, size), Image.LANCZOS)
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        out.paste(src, ((size - src.width) // 2, (size - src.height) // 2), src)
        return out
    return sprite_to_pil("고양이", {"W": "#ffc46b"})


def sprite_to_pil(species, coat, frame="idle", scale=4):
    """트레이/exe 아이콘용 PIL 이미지 (정사각형, 투명 배경)."""
    grid = make_frames(SPECIES[species])[frame]
    pal = palette(coat)
    size = 16 * scale
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            if ch != ".":
                y = (r + 1) * scale
                d.rectangle([c * scale, y, c * scale + scale - 1, y + scale - 1], fill=pal[ch])
    return img


# 붙어 있는 면: 바닥 / 왼쪽 벽 / 오른쪽 벽 / 천장.
# dir=+1 일 때 화면에서 움직이는 방향 (그림을 회전한 방향과 일치시켜
# 모서리를 돌아도 dir 값이 그대로 이어짐: 바닥→벽→천장→반대쪽 벽→바닥)
ORIENTS = ("floor", "lwall", "rwall", "ceil")
CLIMB = ("lwall", "rwall", "ceil")
# 창 옆면: "wl" = 창의 왼쪽 면(펫은 창 바깥 왼쪽, 발이 오른쪽을 향함),
#          "wr" = 창의 오른쪽 면.  그림 방향은 화면 벽과 같음.
WSIDE = ("wl", "wr")
ORIENT_OF = {"lwall": "lwall", "rwall": "rwall", "ceil": "ceil", "wl": "rwall", "wr": "lwall"}
VEC = {"floor": (1, 0), "lwall": (0, 1), "rwall": (0, -1), "ceil": (-1, 0)}
CORNER = SPR_H // 2 + 4   # 모서리에서 면을 바꾸는 지점


def orient_grid(grid, orient):
    """발이 바닥/왼쪽/오른쪽/위를 향하도록 그림을 회전."""
    h, w = len(grid), len(grid[0])
    if orient == "floor":
        return grid
    if orient == "ceil":                      # 180도
        return [row[::-1] for row in grid[::-1]]
    if orient == "lwall":                     # 시계 방향 90도 (발이 왼쪽)
        return ["".join(grid[h - 1 - c][r] for c in range(h)) for r in range(w)]
    return ["".join(grid[c][w - 1 - r] for c in range(h)) for r in range(w)]  # 반시계


def grid_to_pil(grid, pal, scale):
    img = Image.new("RGBA", (len(grid[0]) * scale, len(grid) * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            if ch != ".":
                d.rectangle([c * scale, r * scale, c * scale + scale - 1, r * scale + scale - 1],
                            fill=pal[ch])
    return img


ROT_STEPS = 16          # 곡예용 회전 그림: 한 바퀴를 16단계(22.5도)로
FRAME_NAMES = ("idle", "blink", "walk1", "walk2", "fall", "happy", "sleep")
# 바닥 그림을 벽/천장용으로 돌리는 방법 (lwall: 시계 방향 90도 = 발이 왼쪽)
ORIENT_TRANSPOSE = {"lwall": Image.Transpose.ROTATE_270, "rwall": Image.Transpose.ROTATE_90,
                    "ceil": Image.Transpose.ROTATE_180}


def hard_alpha(img):
    """반투명 가장자리를 없앰 (투명색 키 창에서 분홍 테두리가 생기지 않게)."""
    r, g, b, a = img.split()
    return Image.merge("RGBA", (r, g, b, a.point(lambda v: 255 if v >= 128 else 0)))


def smooth_rotate(img, angle):
    """그림 캐릭터를 부드럽게 돌리고 가장자리는 딱 떨어지게."""
    return hard_alpha(img.rotate(angle, resample=Image.BICUBIC, expand=True))


class LRU:
    """오래 안 쓴 것부터 버리는 작은 캐시. 가장 최근 것(지금 화면에 있는 그림)은 버리지 않음."""

    def __init__(self, size):
        self.size = size
        self.data = OrderedDict()
        self.used = time.monotonic()

    def get(self, key):
        val = self.data.get(key)
        if val is not None:
            self.data.move_to_end(key)
            self.used = time.monotonic()
        return val

    def __setitem__(self, key, val):
        self.data[key] = val
        self.data.move_to_end(key)
        self.used = time.monotonic()
        while len(self.data) > self.size:
            self.data.popitem(last=False)

    def __getitem__(self, key):
        return self.data[key]

    def __len__(self):
        return len(self.data)

    def clear(self):
        self.data.clear()

    def trim_idle(self, secs):
        """secs 초 넘게 안 썼으면 가장 최근 하나만 남기고 비움. 비운 개수를 돌려줌."""
        if len(self.data) <= 1 or time.monotonic() - self.used < secs:
            return 0
        n = len(self.data) - 1
        last = next(reversed(self.data))
        keep = self.data[last]
        self.data.clear()
        self.data[last] = keep
        return n


_char_cache = LRU(48)                   # 그림 캐릭터 원본 (그룹을 바꾸면 예전 것부터 빠짐)


def load_char_image(path):
    img = _char_cache.get(path)
    if img is None:
        img = Image.open(path).convert("RGBA")
        # 투명한 부분의 색을 흰색으로 (줄일 때 가장자리가 검게 번지지 않게)
        white = Image.new("RGBA", img.size, (255, 255, 255, 0))
        white.paste(img, (0, 0), img)
        _char_cache[path] = img = white
    return img


def trim_char_cache(secs):
    return _char_cache.trim_idle(secs)


def lift_img(img, px):
    """아래에 투명한 줄을 덧대 그림을 px 만큼 띄움 (바닥 기준으로 그리므로)."""
    px = int(round(px))
    if px <= 0:
        return img
    out = Image.new("RGBA", (img.width, img.height + px), (0, 0, 0, 0))
    out.paste(img, (0, 0))
    return out


def squash_img(img, sx, sy):
    return hard_alpha(img.resize((max(1, round(img.width * sx)), max(1, round(img.height * sy))),
                                 Image.LANCZOS))


def gait_frames(base, gait):
    """걸음걸이별 걷기 그림 (기본 그림은 왼쪽을 봄: 앞으로 숙이기 = 반시계 = +각도).
    반환: {동작: 그림} — idle/blink/happy 도 떠 있는 친구는 띄워서."""
    h = base.height
    if gait == "hop":            # 깡충: 한 발은 공중, 한 발은 착지하며 납작
        return {"walk1": lift_img(base, h * 0.14), "walk2": squash_img(base, 1.06, 0.94)}
    if gait == "drive":          # 바퀴: 기울지 않고 덜덜덜
        return {"walk1": base, "walk2": lift_img(base, max(1, h * 0.025))}
    if gait == "robot":          # 로봇: 뻣뻣하게 살짝
        return {"walk1": lift_img(smooth_rotate(base, 2), max(1, h * 0.03)),
                "walk2": smooth_rotate(base, -2)}
    if gait == "stomp":          # 쿵쿵: 납작-길쭉
        return {"walk1": smooth_rotate(squash_img(base, 1.05, 0.95), 3),
                "walk2": smooth_rotate(squash_img(base, 0.97, 1.03), -3)}
    if gait == "inch":           # 꼬물꼬물: 늘었다 줄었다
        return {"walk1": squash_img(base, 1.12, 0.92), "walk2": squash_img(base, 0.92, 1.06)}
    if gait == "sway":           # 크게 흔들흔들 (굴러가는 느낌)
        return {"walk1": smooth_rotate(base, 11), "walk2": smooth_rotate(base, -11)}
    if gait in ("float", "fly"):  # 둥실 / 날기: 늘 떠 있음
        up, tilt = (h * 0.12, 4) if gait == "float" else (h * 0.22, 8)
        still = lift_img(base, up)
        return {"idle": still, "blink": still, "happy": lift_img(squash_img(base, 1.06, 0.94), up),
                "walk1": lift_img(smooth_rotate(base, tilt), up + h * 0.05),
                "walk2": lift_img(smooth_rotate(base, tilt / 2), up)}
    return {"walk1": smooth_rotate(base, 6), "walk2": smooth_rotate(base, -6)}   # 뒤뚱


def put_image_hat(img):
    """그림 캐릭터에 산타 모자: 크기는 그림의 짧은 쪽에 맞추고(옆으로 긴 그림에 큰 모자가 되지 않게),
    자리는 윤곽이 가장 높은 곳(머리·지붕) 위에, 모자 아래쪽 1/3이 겹치게."""
    w, h = img.size
    hs = max(2, round(min(w, h) * 0.55 / 12))        # 모자 그림은 12칸 폭
    hat = grid_to_pil([row[3:15] for row in SANTA_HAT], palette({}), hs)
    hw, hh = hat.size
    a = img.getchannel("A").load()
    tops = []                                        # 열마다 그림이 시작하는 높이 (없으면 h)
    for x in range(w):
        y = 0
        while y < h and a[x, y] < 128:
            y += 1
        tops.append(y)
    win = max(1, min(w, hw))
    best_x, best_top = 0, h
    for x0 in range(0, w - win + 1):                 # 모자 폭만큼 가장 높은(위쪽) 자리
        part = sorted(tops[x0:x0 + win])
        top = part[len(part) // 2]                   # 가운데 값: 안테나 같은 가는 끝은 무시
        if top < best_top:
            best_x, best_top = x0, top
    hx = max(0, min(w - hw, best_x + (win - hw) // 2))
    hy = best_top + hh // 3 - hh                     # 모자 아래 1/3이 머리에 겹침
    lift = max(0, -hy)
    canvas = Image.new("RGBA", (w, h + lift), (0, 0, 0, 0))
    canvas.paste(img, (0, lift))
    canvas.alpha_composite(hat, (hx, hy + lift))
    return canvas


def image_frames(path, height, hat=False, gait="waddle"):
    """그림 캐릭터 한 장으로 동작별 그림 만들기: 걷기는 걸음걸이(gait)대로, 기쁨은 납작,
    떨어질 땐 길쭉, 잘 땐 옆으로 누움. "base" 는 특기 동작용 원래 그림."""
    src = load_char_image(path)
    k = min(height / src.height, 1.3 * height / src.width)
    base = hard_alpha(src.resize((max(1, round(src.width * k)), max(1, round(src.height * k))),
                                 Image.LANCZOS))
    if hat:
        base = put_image_hat(base)
    w, h = base.size
    frames = {
        "base": base,
        "idle": base,
        "blink": base,
        "fall": hard_alpha(base.resize((round(w * 0.92), round(h * 1.08)), Image.LANCZOS)),
        "happy": hard_alpha(base.resize((round(w * 1.08), round(h * 0.92)), Image.LANCZOS)),
        "sleep": smooth_rotate(base, 90),
    }
    frames.update(gait_frames(base, gait))
    return frames


def frame_pils(species, coat, height=72, hat=False):
    """{(동작, 방향): 바닥용 PIL 그림} (키 height px). 기본 그림은 왼쪽을 봄(-1), 오른쪽(+1)은 좌우 반전."""
    sp = SPECIES[species]
    if "image" in sp:                                # 그림 캐릭터
        frames = image_frames(sp["image"], height, hat, sp.get("anim", DEFAULT_ANIM)[0])
    else:                                            # 도트 동물 (도트 한 칸 크기로 맞춤)
        pal, s = palette(coat), max(2, round(height / 15))
        frames = {n: grid_to_pil(g, pal, s) for n, g in make_frames(sp, hat).items()}
        frames["base"] = frames["idle"]
    out = {}
    for name, img in frames.items():
        out[(name, -1)] = img
        out[(name, 1)] = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return out


def build_images(pils):
    """바닥/벽/천장 x 동작 x 방향 별 tk 그림."""
    imgs = {}
    for (name, d), img in pils.items():
        if name == "base":                           # 특기 동작에서 그때그때 변형해 씀
            continue
        for o in ORIENTS:
            im = img if o == "floor" else img.transpose(ORIENT_TRANSPOSE[o])
            imgs[(name, d, o)] = ImageTk.PhotoImage(im)
    return imgs


# ---------------------------------------------------------------- 그림 캐릭터 --
def resource_path(*parts):
    """exe(PyInstaller)로 묶였을 때도 함께 넣은 파일을 찾음."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


# 캐릭터별 인사·말버릇 (나머지는 MBTI 소개로 채움)
CHAR_EXTRA = {
    "치이카와": ("흐엥…", ["흐엥…", "울 것 같아…", "에헤헤", "풀 뽑기 하러 가야지"]),
    "하치와레": ("안녕~!", ["어떻게든 될 거야!", "오늘도 힘내자~", "노래 부르고 싶다"]),
    "우사기": ("우라!", ["우라!", "하!", "야하~!", "후후"]),
    "모몽가": ("나 귀엽지?", ["나 귀엽지?", "이거 줘!", "흥!"]),
    "쿠리만쥬": ("하아~", ["하아~ 맛있다", "한 잔 더…", "조용한 게 좋아"]),
    "랏코": ("훈련 시작", ["단련이 필요해", "오늘도 수행", "흐음."]),
    "시사": ("어서 와!", ["열심히 할게!", "맛있는 거 먹자!", "잘 부탁해!"]),
    "카니": ("안녕", ["책 읽는 중…", "옆에 있을게", "조용히 응원해"]),
    "아노코": ("헤헤", ["이건 뭐지?", "궁금해…", "헤헤"]),
    "데카츠요": ("크앙!", ["계획대로야", "크앙!", "다 생각이 있어"]),
    "세이렌": ("안녕하세요", ["노래할까?", "꿈은 크게!", "후훗"]),
    "인어들": ("뻐끔!", ["뻐끔뻐끔", "같이 헤엄치자", "반짝반짝"]),
    "홀랑맨": ("힘내!", ["내가 지켜 줄게!", "힘내!", "다 같이 가자!"]),
    "노동갑옷씨": ("수고하십니다", ["오늘도 노동", "책임은 내가 진다", "출근 완료"]),
    "오데": ("오데~", ["오데~", "같이 놀자!", "신난다~"]),
    "시야지료": ("흠흠", ["든든하게 먹자", "흠흠", "걱정 마"]),
}
OLD_TO_NEW = {"고양이": "하치와레", "강아지": "치이카와", "토끼": "우사기",
              "병아리": "모몽가", "곰": "쿠리만쥬"}     # 예전 도트 동물 -> 새 캐릭터

# ---------------------------------------------------------------- 캐릭터별 움직임 --
# "걸음걸이/특기/효과"
#  걸음걸이: waddle(뒤뚱) hop(깡충) drive(바퀴 덜덜) robot(뻣뻣) stomp(쿵쿵) inch(꼬물)
#            sway(크게 흔들) float(둥실 떠 있음) fly(높이 날기)
#  특기: dash(돌진) hop(제자리 콩콩) spin(빙글) roll(구르기) shake(부르르) wiggle(흔들춤)
#        pulse(두근두근 커짐) boing(띠용) float(떠올랐다 내려옴) bow(꾸벅 인사) stretch(쭉 늘어남)
#  효과: smoke dust fire steam notes sparkle stars bubbles drops rain leaves petals flakes
#        zap confetti hearts siren
GAITS = ("waddle", "hop", "drive", "robot", "stomp", "inch", "sway", "float", "fly")
MOVES = ("dash", "hop", "spin", "roll", "shake", "wiggle", "pulse", "boing", "float", "bow", "stretch")
EFFECTS = ("smoke", "dust", "fire", "steam", "notes", "sparkle", "stars", "bubbles", "drops", "rain",
           "leaves", "petals", "flakes", "zap", "confetti", "hearts", "siren")
DEFAULT_ANIM = ("waddle", "boing", "sparkle")
CHAR_ANIM = {
    # 치이카와 친구들
    "치이카와": "waddle/shake/drops", "하치와레": "waddle/wiggle/notes", "우사기": "hop/spin/zap",
    "모몽가": "waddle/pulse/hearts", "쿠리만쥬": "waddle/bow/steam", "랏코": "stomp/shake/dust",
    "시사": "hop/wiggle/hearts", "카니": "waddle/wiggle/bubbles", "아노코": "waddle/boing/sparkle",
    "데카츠요": "stomp/pulse/dust", "세이렌": "float/float/notes", "인어들": "float/wiggle/bubbles",
    "홀랑맨": "hop/spin/sparkle", "노동갑옷씨": "robot/shake/dust", "오데": "hop/wiggle/notes",
    "시야지료": "stomp/pulse/steam",
    # 공룡 친구들
    "티노": "stomp/hop/dust", "트리": "stomp/dash/dust", "롱이": "waddle/stretch/leaves",
    "뾰족이": "stomp/pulse/sparkle", "피피": "fly/wiggle/sparkle", "안키": "stomp/shake/dust",
    "알콩이": "hop/wiggle/sparkle",
    # 자동차 친구들
    "택시씨": "drive/dash/smoke", "딱정이": "drive/hop/hearts", "서핑밴": "drive/wiggle/notes",
    "지프": "drive/hop/dust", "불끄미": "drive/dash/siren", "포크레니": "drive/shake/dust",
    "아이스크림차": "drive/boing/notes", "칠공칠": "drive/dash/fire", "로켓카": "float/dash/fire",
    "우편이": "drive/dash/hearts", "산악이": "drive/hop/dust", "콩알이": "drive/pulse/zap",
    "클래식씨": "drive/bow/smoke", "순찰이": "drive/dash/siren", "깨끗이": "drive/shake/sparkle",
    "불꽃이": "drive/shake/fire",
    # 로봇 친구들
    "깡통이": "robot/shake/zap", "민트봇": "drive/spin/hearts", "스페이스봇": "robot/float/fire",
    "단추봇": "robot/wiggle/notes", "굴착봇": "drive/shake/dust", "새싹봇": "robot/boing/leaves",
    "잠수봇": "float/float/bubbles", "레드봇": "robot/spin/sparkle", "태엽신사": "robot/bow/steam",
    "냥봇": "hop/wiggle/hearts", "탐사봇": "drive/dash/dust", "디제이봇": "robot/wiggle/notes",
    "셰프봇": "robot/shake/steam", "우주인": "float/float/stars", "레트로컴": "robot/boing/zap",
    "블록봇": "robot/hop/confetti",
    # 문구 친구들
    "깎깎이": "robot/shake/dust", "테이프멍": "hop/wiggle/hearts", "철컥악어": "stomp/boing/dust",
    "연필통봇": "robot/shake/sparkle", "지우니": "waddle/wiggle/dust", "싹둑이": "robot/spin/confetti",
    "자벌레": "inch/stretch/dust", "클립이": "robot/boing/zap", "메모삐약": "hop/hop/confetti",
    "만년필씨": "waddle/bow/drops", "계산이": "robot/hop/zap", "꾹토끼": "hop/boing/hearts",
    "잉크냥": "waddle/wiggle/drops", "콕콕이": "waddle/shake/sparkle", "돌돌이": "sway/roll/confetti",
    "공책이": "robot/bow/sparkle",
    # 우주 친구들
    "우주토끼": "float/hop/stars", "로버": "drive/dash/dust", "뿅UFO": "float/spin/sparkle",
    "곰비행사": "float/wiggle/stars", "외눈이": "hop/boing/sparkle", "토성이": "float/spin/stars",
    "운석봇": "stomp/shake/dust", "별똥이": "fly/dash/stars", "별자리봇": "robot/spin/stars",
    "은하냥": "float/wiggle/stars", "안테나봇": "robot/spin/zap", "로켓이": "float/float/fire",
    "둥실이": "float/pulse/bubbles", "정거장": "float/spin/sparkle", "화분외계인": "waddle/wiggle/leaves",
    "은하젤리": "float/boing/bubbles",
    # 정원 친구들
    "선인이": "robot/shake/petals", "다육고슴": "waddle/pulse/leaves", "새싹펭귄": "waddle/hop/leaves",
    "버섯집": "waddle/boing/sparkle", "물코": "stomp/wiggle/drops", "테라봇": "robot/pulse/sparkle",
    "도토리": "sway/roll/leaves", "붕붕이": "fly/wiggle/petals", "무당이": "drive/dash/petals",
    "솜토끼": "hop/float/flakes", "개굴이": "hop/hop/drops", "흙봇": "robot/shake/dust",
    "이끼돌": "stomp/pulse/leaves", "해사자": "stomp/pulse/sparkle", "그루부엉": "waddle/bow/leaves",
    "무지개구름": "float/float/rain",
    # 디저트 친구들
    "커피머신": "robot/shake/steam", "컵케이크곰": "hop/boing/confetti", "마카롱거북": "waddle/wiggle/hearts",
    "식빵이": "hop/hop/steam", "크루쥐": "waddle/bow/hearts", "커피봇": "robot/shake/steam",
    "팬케이크": "stomp/boing/hearts", "아이스바펭": "waddle/wiggle/flakes", "생크림냥": "waddle/pulse/hearts",
    "도넛햄찌": "sway/roll/confetti", "티문어": "inch/wiggle/steam", "초코토끼": "hop/hop/hearts",
    "메이플봇": "robot/bow/drops", "밀크셰이크": "waddle/shake/bubbles", "타르트고슴": "waddle/hop/confetti",
    "아이스티": "robot/wiggle/bubbles",
}


def parse_anim(spec):
    """'걸음걸이/특기/효과' -> 튜플 (모르는 값은 기본값으로)."""
    parts = str(spec or "").split("/")
    parts += [""] * (3 - len(parts))
    gait, move, fx = parts[:3]
    return (gait if gait in GAITS else DEFAULT_ANIM[0], move if move in MOVES else DEFAULT_ANIM[1],
            fx if fx in EFFECTS else DEFAULT_ANIM[2])


USER_GROUPS_DIR = os.path.join(prod.DATA_DIR, "groups")   # 직접 등록하는 그룹 폴더


def group_sources():
    """[(그룹 id, 이름, 폴더)].
    - chars/groups.json 에 적힌 그룹 (없으면 chars/ 하나가 그룹 하나)
    - %LOCALAPPDATA%\\DesktopPets\\groups\\<폴더>\\chars.json 이 있으면 그 폴더도 그룹으로 등록"""
    out = []
    cfg = prod.load_json(resource_path("chars", "groups.json"), None)
    if isinstance(cfg, list) and cfg:
        for g in cfg:
            if isinstance(g, dict) and g.get("id"):
                out.append((str(g["id"]), str(g.get("name") or g["id"]),
                            resource_path("chars", *[p for p in [g.get("dir", "")] if p])))
    else:
        out.append(("main", "친구들", resource_path("chars")))
    try:
        subs = sorted(os.listdir(USER_GROUPS_DIR))
    except OSError:
        subs = []
    for sub in subs:
        folder = os.path.join(USER_GROUPS_DIR, sub)
        if os.path.isfile(os.path.join(folder, "chars.json")):
            out.append(("user:" + sub, sub, folder))
    return out


def load_image_chars():
    """그룹별 chars.json 의 그림 캐릭터들을 SPECIES 에 추가.
    반환: [{"id", "name", "chars": [캐릭터 이름]}] (캐릭터가 하나도 없는 그룹은 뺌).
    chars.json 은 캐릭터 목록, 또는 {"name": 그룹 이름, "chars": [...]}.
    캐릭터: {"id"(그림 파일 이름), "name", "mbti", "desc", "hello", "lines", "speed",
             "anim"("걸음걸이/특기/효과", 없으면 CHAR_ANIM 또는 기본값)}"""
    groups, seen = [], set()
    for gid, gname, folder in group_sources():
        if gid in seen:
            continue
        seen.add(gid)
        meta = prod.load_json(os.path.join(folder, "chars.json"), [])
        if isinstance(meta, dict):
            gname = str(meta.get("name") or gname)
            meta = meta.get("chars", [])
        names = []
        for m in meta if isinstance(meta, list) else []:
            if not isinstance(m, dict) or not m.get("name"):
                continue
            path = os.path.join(folder, str(m.get("id", "")) + ".png")
            name = str(m["name"])
            if not os.path.exists(path) or name in SPECIES:   # 이름이 겹치면 먼저 온 쪽만
                continue
            mbti, desc = str(m.get("mbti", "")), str(m.get("desc", ""))
            hello, extra = CHAR_EXTRA.get(name, ("안녕!", []))
            if isinstance(m.get("lines"), list):
                extra = [str(t) for t in m["lines"]]
            lines = extra + [t for t in (desc, f"나는 {mbti}야!" if mbti else "") if t]
            speed = m.get("speed")
            SPECIES[name] = dict(image=path, mbti=mbti, desc=desc, coats=[{}], group=gid,
                                 anim=parse_anim(m.get("anim") or CHAR_ANIM.get(name)),
                                 hello=str(m.get("hello") or hello), lines=lines or ["안녕!"],
                                 speed=float(speed) if isinstance(speed, (int, float))
                                 else (2.3 if mbti.startswith("E") else 1.9))
            names.append(name)
        if names:
            groups.append({"id": gid, "name": gname, "chars": names})
    return groups


# ---------------------------------------------------------------- 성장 -----
# (이름, "~가/이" 붙은 이름, 시작 레벨, 픽셀 배율, 걸음 속도 배수)
STAGES = [("아기", "아기가", 1, 3, 0.85),
          ("어린이", "어린이가", 4, 4, 1.0),
          ("어른", "어른이", 8, 5, 1.1),
          ("대장", "대장이", 15, 6, 1.1),
          ("거인", "거인이", 22, 8, 1.0),
          ("전설", "전설이", 30, 10, 1.0)]
MAX_LEVEL = 30
BASE_HEIGHT = 54             # Lv.1 키(px). 레벨마다 조금씩 커져 Lv.30에 3배
MAX_GROWTH = 3.0


def body_height(level):
    return round(BASE_HEIGHT * (1 + (MAX_GROWTH - 1) * (level - 1) / (MAX_LEVEL - 1)))
EXP = {"chat": 10, "trick": 12, "trick_fail": 4, "tag": 6, "game": 5, "greet": 2, "time": 2}


def exp_need(level):
    return 40 + level * 20


def stage_of(level):
    return max(i for i, st in enumerate(STAGES) if level >= st[2])



CROWN = ["Y..Y..Y", "YY.Y.YY", "YYYYYYY", "YRYBYRY", "YYYYYYY"]      # 슈퍼 비서 표시
TIMER_COLOR = "#ef6c00"
CROWN_PAL = {"Y": "#ffc107", "R": "#e53935", "B": "#1e88e5"}
HEART_PAL = {"R": "#ff5c7a"}
HEART = [".RR.RR.", "RRRRRRR", "RRRRRRR", ".RRRRR.", "..RRR..", "...R..."]

# 특기·걸음 효과 그림 (도트라서 투명 창에서도 가장자리가 깔끔): 이름: (그림, [색 묶음...], 배율)
PUFF = ["..GGG..", ".GLLGG.", "GLLGGGG", "GGGGGGG", ".GGGGG.", "..GGG.."]
LEAF = ["...GG", "..GGG", ".GGG.", "GGG..", "G...."]
FX_ART = {
    "note": (["...KK.", "...KKK", "...K.K", "...K..", ".KKK..", "KKKK..", ".KK..."],
             [{"K": "#8e5bd6"}, {"K": "#e0538f"}, {"K": "#3d8be0"}], 2),
    "spark": (["...Y...", "...Y...", "..YWY..", "YYWWWYY", "..YWY..", "...Y...", "...Y..."],
              [{"Y": "#ffd54f", "W": "#fffbe6"}, {"Y": "#8fd3ff", "W": "#f0faff"},
               {"Y": "#ff9ecf", "W": "#fff0f7"}], 2),
    "bubble": ([".BBBB.", "BW...B", "BW...B", "B....B", "B....B", ".BBBB."],
               [{"B": "#6bb8ec", "W": "#ffffff"}], 2),
    "smoke": (PUFF, [{"G": "#9e9e9e", "L": "#cfcfcf"}], 3),
    "steam": (PUFF, [{"G": "#d9d9d9", "L": "#f7f7f7"}], 2),
    "dust": (PUFF, [{"G": "#b08f66", "L": "#d6bf9b"}], 2),
    "drop": ([".B.", ".B.", "BBB", "BWB", ".B."], [{"B": "#3f9be6", "W": "#bfe6ff"}], 2),
    "leaf": (LEAF, [{"G": "#5fb544"}, {"G": "#9bd35a"}], 2),
    "petal": (LEAF, [{"G": "#ff9cc4"}, {"G": "#ffc8de"}, {"G": "#fff176"}], 2),
    "flake": (["W.W.W", ".WWW.", "WWWWW", ".WWW.", "W.W.W"], [{"W": "#a9dcff"}], 2),
    "bolt": (["..YY", ".YY.", "YYYY", ".YY.", "YY..", "Y..."], [{"Y": "#ffcf00"}], 2),
    "flame": (["..R..", ".RR..", ".ROR.", "RYOR.", "RYYOR", ".YYO.", "..Y.."],
              [{"R": "#e53935", "O": "#ff7043", "Y": "#ffd54f"}], 2),
    "confetti": (["CC", "CC"], [{"C": c} for c in ("#e53935", "#ffd54f", "#4caf50", "#1e88e5",
                                                    "#ab47bc", "#ff80ab")], 2),
    "siren": ([".CC.", "CCCC", "CCCC", ".CC."], [{"C": "#ff3b30"}, {"C": "#2f7bff"}], 3),
}


def build_fx_images():
    """{이름: [tk 그림, ...]} (색 묶음마다 하나). tk 창이 만들어진 뒤에 불러야 함."""
    imgs = {k: [grid_image(g, pal, s) for pal in pals] for k, (g, pals, s) in FX_ART.items()}
    imgs["star"] = [grid_image(STAR, STAR_PAL, 2)]
    imgs["heart"] = [grid_image(HEART, HEART_PAL, 2)]
    return imgs

# 고를 수 있는 캐릭터: 그림 캐릭터 그룹들, 하나도 없으면 예전 도트 동물 한 그룹
CHAR_GROUPS = load_image_chars()
IMAGE_CHARS = [n for g in CHAR_GROUPS for n in g["chars"]]
if not CHAR_GROUPS:
    CHAR_GROUPS = [{"id": "dot", "name": "도트 동물",
                    "chars": [n for n in SPECIES if "image" not in SPECIES[n]]}]
CHAR_LIST = [n for g in CHAR_GROUPS for n in g["chars"]]     # 모든 그룹의 캐릭터
GROUP_ALL = "all"                                             # 설정값: 모든 그룹 섞기


def group_chars(gid):
    """그룹의 캐릭터 이름들 (GROUP_ALL 이면 전부, 모르는 id 면 첫 그룹)."""
    if gid == GROUP_ALL:
        return CHAR_LIST
    for g in CHAR_GROUPS:
        if g["id"] == gid:
            return g["chars"]
    return CHAR_GROUPS[0]["chars"]


def char_label(name):
    mbti = SPECIES[name].get("mbti")
    return f"{name} ({mbti})" if mbti else name


def grid_image(grid, pal, scale, skip=lambda c: False):
    img = tk.PhotoImage(width=len(grid[0]) * scale, height=len(grid) * scale)
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            if ch != "." and not skip(c):
                img.put(pal[ch], to=(c * scale, r * scale, c * scale + scale, r * scale + scale))
    return img


def wrap_text(text, font, maxw, max_lines):
    """글을 maxw 픽셀 폭에 맞게 줄바꿈 (띄어쓰기 기준, 긴 단어는 글자 단위)."""
    lines, cur = [], ""
    for word in text.split(" "):
        cand = (cur + " " + word) if cur else word
        if font.measure(cand) <= maxw:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        cur = ""
        for ch in word:                           # 한 단어가 너무 길면 글자 단위로
            if font.measure(cur + ch) > maxw and cur:
                lines.append(cur)
                cur = ""
            cur += ch
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:                    # 자리가 모자라면 마지막 줄 줄임
        lines = lines[:max_lines]
        last = lines[-1]
        while last and font.measure(last + "…") > maxw:
            last = last[:-1]
        lines[-1] = last + "…"
    return lines or [""]


def is_outer(x, y):
    """(x, y)가 어떤 모니터에도 속하지 않음 = 진짜 화면 바깥."""
    return not user32.MonitorFromPoint(wt.POINT(int(x), int(y)), 0)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


# 면별 스프라이트 위치(캔버스 안)와 창 위치 (x, y = 발이 닿는 점)
ANCHOR = {"floor": (W / 2, H, "s"), "ceil": (W / 2, 0, "n"),
          "lwall": (0, H / 2, "w"), "rwall": (W, H / 2, "e")}



STAR = ["....Y....",
        "...YOY...",
        "Y..YOY..Y",
        ".YYOWOYY.",
        "YOOWWWOOY",
        ".YYOWOYY.",
        "Y..YOY..Y",
        "...YOY...",
        "....Y...."]
STAR_PAL = {"Y": "#ffd54f", "O": "#ff7043", "W": "#ffffff"}
NOTE = ["KKKKKKK.",              # 메모지 (메모를 맡은 친구가 들고 다님)
        "KYYYYYKK",
        "KYLLLYYK",
        "KYYYYYYK",
        "KYLLLLYK",
        "KYYYYYYK",
        "KYLLYYYK",
        "KKKKKKKK"]
NOTE_PAL = {"K": "#5d4a1f", "Y": "#fff176", "L": "#c9a227"}
