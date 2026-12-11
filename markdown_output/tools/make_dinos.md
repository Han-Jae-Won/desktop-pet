# make_dinos.py

## 파일 정보
- 파일명: make_dinos.py
- 언어: Python
- 원본 파일: tools/make_dinos.py

## 소스 코드

````python
"""두 번째 그룹 '공룡 친구들' 그림을 그려서 chars/dino/ 에 저장.

사용: python tools/make_dinos.py
- 200x200 칸 좌표로 몸 부분(타원·다각형)을 뒤에서 앞 순서로 겹쳐 그림
- 부분마다 바깥에 같은 두께의 외곽선, 모서리는 둥글게 (cv2 로 팽창·흐림)
- 크게(4배) 그린 뒤 줄여서 가장자리를 부드럽게. 얼굴은 왼쪽을 봄 (앱의 기본 방향)
"""
import json
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "chars", "dino")

U = 4                      # 좌표 1칸 = 4px 로 그림
SIZE = 220 * U
LINE = "#4a3f3a"           # 외곽선
LW = 3.2                   # 외곽선 두께 (칸). 작게(Lv.1 54px) 줄여도 선이 남도록 굵게
FINAL_H = 165              # 저장할 그림 높이(px)


def hexrgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


class Art:
    def __init__(self):
        self.rgb = np.zeros((SIZE, SIZE, 3), np.uint8)
        self.alpha = np.zeros((SIZE, SIZE), np.uint8)

    # ----- 모양 만들기 (칸 좌표 -> 마스크)
    @staticmethod
    def mask(draw_fn, rnd=0):
        img = Image.new("L", (SIZE, SIZE), 0)
        draw_fn(ImageDraw.Draw(img), lambda pts: [(x * U, y * U) for x, y in pts])
        m = np.asarray(img).copy()
        if rnd:                                     # 뾰족한 모서리를 둥글게
            k = int(rnd * U) * 2 + 1
            m = np.where(cv2.GaussianBlur(m, (k, k), 0) > 127, 255, 0).astype(np.uint8)
        return m

    def paint(self, m, fill, outline=True, lw=LW):
        if outline:
            k = int(lw * U) * 2 + 1
            ring = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
            self._put(ring, LINE)
        self._put(m, fill)

    def _put(self, m, color):
        on = m > 127
        self.rgb[on] = hexrgb(color)
        self.alpha[on] = 255

    def _put_inside(self, m, color):
        """이미 그린 곳 안쪽에만 (볼터치·무늬가 몸 밖으로 안 나가게)."""
        on = (m > 127) & (self.alpha > 0)
        self.rgb[on] = hexrgb(color)

    # ----- 자주 쓰는 부분
    def ellipse(self, box, fill, outline=True, lw=LW):
        x0, y0, x1, y1 = box
        self.paint(self.mask(lambda d, s: d.ellipse(s([(x0, y0), (x1, y1)]), fill=255)), fill,
                   outline, lw)

    def poly(self, pts, fill, rnd=2, outline=True):
        self.paint(self.mask(lambda d, s: d.polygon(s(pts), fill=255), rnd), fill, outline)

    def spot(self, box, color):
        x0, y0, x1, y1 = box
        self._put_inside(self.mask(lambda d, s: d.ellipse(s([(x0, y0), (x1, y1)]), fill=255)), color)

    @staticmethod
    def oval_pts(cx, cy, rx, ry, deg):
        """기울어진 타원 (deg 도 만큼 돌림)."""
        t = np.radians(deg)
        return [(cx + rx * np.cos(a) * np.cos(t) - ry * np.sin(a) * np.sin(t),
                 cy + rx * np.cos(a) * np.sin(t) + ry * np.sin(a) * np.cos(t))
                for a in np.linspace(0, 2 * np.pi, 72, endpoint=False)]

    def oval(self, cx, cy, rx, ry, deg, fill, outline=True):
        self.poly(self.oval_pts(cx, cy, rx, ry, deg), fill, rnd=0, outline=outline)

    def gloss(self, box, k=0.45):
        """윗부분 반짝임: 그 자리 색을 흰색 쪽으로 k 만큼."""
        x0, y0, x1, y1 = box
        m = self.mask(lambda d, s: d.ellipse(s([(x0, y0), (x1, y1)]), fill=255)) > 127
        on = m & (self.alpha > 0)
        self.rgb[on] = (self.rgb[on] * (1 - k) + 255 * k).astype(np.uint8)

    def stroke(self, pts, width=1.6):
        """얇은 선 (날개 뼈·발가락 등)."""
        m = self.mask(lambda d, s: d.line(s(pts), fill=255, width=int(width * U), joint="curve"))
        self._put_inside(m, LINE)

    def toes(self, x, y, n=3, gap=6):
        """다리 아래쪽 발톱 (작은 크림색 점)."""
        for i in range(n):
            cx = x + (i - (n - 1) / 2) * gap
            self.spot((cx - 2.4, y - 2.6, cx + 2.4, y + 2.6), "#fff6e0")

    def eye(self, x, y, r=8.4):
        self._put(self.mask(lambda d, s: d.ellipse(s([(x - r, y - r * 1.15), (x + r, y + r * 1.15)]),
                                                   fill=255)), "#2b2321")
        h = r * 0.45
        self._put(self.mask(lambda d, s: d.ellipse(s([(x - h * 0.1, y - r * 0.9),
                                                      (x + h * 1.9, y - r * 0.9 + h * 2)]),
                                                   fill=255)), "#ffffff")
        h2 = r * 0.18                                     # 아래쪽 작은 반짝임
        self._put(self.mask(lambda d, s: d.ellipse(s([(x - r * 0.55, y + r * 0.25),
                                                      (x - r * 0.55 + h2 * 2, y + r * 0.25 + h2 * 2)]),
                                                   fill=255)), "#ffffff")

    def happy_eye(self, x, y, r=8):
        """웃는 눈 (∩ 모양)."""
        m = self.mask(lambda d, s: d.arc(s([(x - r, y - r * 0.6), (x + r, y + r * 1.2)]), 200, 340,
                                         fill=255, width=int(3.4 * U)))
        self._put(m, "#2b2321")

    def blush(self, x, y, w=9.5, h=5.2):
        self.spot((x - w, y - h, x + w, y + h), "#ff9fb2")

    def smile(self, x, y, w=6):
        """작은 ω 입."""
        m = self.mask(lambda d, s: (d.arc(s([(x - w, y - w * 0.8), (x, y + w * 0.6)]), 10, 170,
                                          fill=255, width=int(1.6 * U)),
                                    d.arc(s([(x, y - w * 0.8), (x + w, y + w * 0.6)]), 10, 170,
                                          fill=255, width=int(1.6 * U))))
        self._put(m, LINE)

    def open_mouth(self, x, y, w=6):
        m = self.mask(lambda d, s: d.chord(s([(x - w, y - w * 0.7), (x + w, y + w * 0.9)]), 0, 180,
                                           fill=255))
        self.paint(m, "#ff7d8f", lw=1.4)

    def face(self, lx, rx, y, mx=None, my=None, open_=False, happy=False, r=8.4):
        """두 눈, 볼터치, 입. 왼쪽을 보도록 입은 두 눈 사이에서 약간 왼쪽."""
        for x in (lx, rx):
            (self.happy_eye(x, y, r) if happy else self.eye(x, y, r))
        self.blush(lx - 5, y + 14)
        self.blush(rx + 5, y + 14)
        mx = (lx + rx) / 2 - 1 if mx is None else mx
        my = y + 13 if my is None else my
        (self.open_mouth if open_ else self.smile)(mx, my)

    # ----- 저장
    def save(self, path):
        img = Image.fromarray(np.dstack([self.rgb, self.alpha]), "RGBA")
        img = img.crop(img.getbbox())
        k = FINAL_H / img.height
        img = img.resize((round(img.width * k), FINAL_H), Image.LANCZOS)
        img.save(path)
        return img.size


# ---------------------------------------------------------------- 공룡들 ----
def tino(a):        # 아기 티라노
    body, dark, belly = "#9fe3b6", "#6fc795", "#f3fff0"
    for x, y in ((150, 112), (168, 122), (184, 135)):                  # 등 가시
        a.poly([(x - 8, y + 10), (x + 1, y - 9), (x + 10, y + 10)], dark, rnd=1.5)
    a.poly([(125, 140), (196, 132), (202, 142), (138, 182)], body, rnd=3)   # 꼬리
    a.ellipse((112, 160, 138, 196), body)                              # 뒷다리
    a.ellipse((62, 98, 162, 192), body)                                # 몸
    a.spot((80, 128, 135, 188), belly)
    a.ellipse((72, 160, 100, 197), body)                               # 앞다리
    for x, y in ((62, 30), (80, 22), (100, 22)):                       # 머리 가시
        a.poly([(x - 8, y + 10), (x + 1, y - 8), (x + 10, y + 10)], dark, rnd=1.5)
    a.ellipse((18, 26, 130, 128), body)                                # 머리
    a.ellipse((56, 128, 74, 142), body)                                # 짧은 팔
    a.spot((98, 42, 112, 54), dark)
    a.spot((112, 60, 122, 70), dark)
    a.gloss((34, 34, 72, 56))
    a.toes(86, 192)
    a.face(44, 86, 80, open_=True)


def tri(a):         # 트리케라톱스
    body, frill, horn, dot = "#ffcaa6", "#ffa57d", "#ffe4ad", "#ffe2cf"
    a.poly([(160, 140), (204, 152), (165, 172)], body, rnd=3)          # 꼬리
    a.ellipse((140, 160, 166, 197), body)                              # 뒷다리
    a.ellipse((106, 162, 132, 197), body)
    a.ellipse((66, 104, 186, 190), body)                               # 몸
    a.spot((128, 120, 146, 134), dot)
    a.spot((150, 136, 166, 148), dot)
    a.ellipse((86, 162, 112, 198), body)                               # 앞다리
    a.ellipse((54, 160, 80, 198), body)
    a.ellipse((52, 22, 150, 124), frill)                               # 목 주름
    for x, y in ((70, 32), (100, 26), (128, 40), (140, 70)):
        a.spot((x - 5, y - 5, x + 5, y + 5), "#ffd2b8")
    a.poly([(52, 52), (46, 10), (66, 46)], horn, rnd=1.2)              # 뿔 두 개
    a.poly([(88, 48), (92, 8), (104, 50)], horn, rnd=1.2)
    a.ellipse((14, 44, 116, 142), body)                                # 머리
    a.poly([(24, 92), (6, 76), (32, 82)], horn, rnd=1.2)               # 코뿔
    a.gloss((30, 52, 62, 72))
    a.toes(67, 193)
    a.toes(99, 193)
    a.face(40, 78, 94, happy=True)


def longi(a):       # 브라키오사우루스 (목이 길어요)
    body, spot = "#cdb9f3", "#b39be6"
    a.poly([(170, 150), (210, 176), (206, 184), (165, 176)], body, rnd=3)   # 꼬리
    a.ellipse((150, 160, 174, 198), body)                              # 뒷다리
    a.ellipse((114, 162, 138, 198), body)
    a.poly([(78, 150), (40, 58), (72, 52), (118, 140)], body, rnd=4)   # 목
    a.ellipse((72, 112, 188, 190), body)                               # 몸
    a.spot((120, 124, 140, 140), spot)
    a.spot((148, 136, 164, 150), spot)
    a.spot((100, 140, 114, 152), spot)
    a.ellipse((94, 162, 118, 199), body)                               # 앞다리
    a.ellipse((70, 160, 94, 199), body)
    a.spot((58, 76, 70, 88), spot)
    a.spot((66, 100, 78, 112), spot)
    a.ellipse((10, 12, 98, 78), body)                                  # 머리
    a.gloss((22, 18, 48, 32))
    a.toes(82, 195)
    a.toes(106, 195)
    a.face(33, 65, 44, my=58, r=7.6)


def ppojok(a):      # 스테고사우루스
    body, plate, belly = "#ffe08c", "#ff9f8c", "#fff6d1"
    for x, y, s in ((78, 92, 15), (104, 74, 18), (132, 76, 18), (158, 94, 15)):   # 등판
        a.poly([(x - s, y + s), (x, y - s), (x + s, y + s)], plate, rnd=2.5)
    a.poly([(168, 140), (198, 122), (201, 132), (174, 164)], body, rnd=3)  # 꼬리
    a.poly([(186, 120), (192, 102), (194, 124)], "#fff2d4", rnd=1)         # 꼬리 가시
    a.poly([(194, 126), (206, 112), (200, 132)], "#fff2d4", rnd=1)
    a.ellipse((140, 158, 166, 197), body)                              # 뒷다리
    a.ellipse((60, 92, 186, 186), body)                                # 몸
    a.spot((80, 140, 150, 184), belly)
    a.ellipse((78, 160, 104, 198), body)                               # 앞다리
    a.ellipse((4, 96, 92, 168), body)                                  # 머리
    a.gloss((16, 102, 44, 118))
    a.toes(91, 193)
    a.face(27, 61, 126)


def pipi(a):        # 프테라노돈
    body, wing, beak, belly = "#a9d9f6", "#7dbfe9", "#ffd36b", "#eef9ff"
    a.oval(158, 118, 44, 21, -28, wing)                                # 뒤쪽 날개
    a.stroke([(132, 136), (176, 110)])
    a.stroke([(140, 140), (186, 124)])
    a.poly([(110, 34), (168, 20), (124, 58)], body, rnd=2)             # 볏
    a.ellipse((96, 168, 120, 198), beak)                               # 다리
    a.ellipse((64, 168, 88, 198), beak)
    a.ellipse((48, 90, 146, 186), body)                                # 몸
    a.spot((66, 112, 128, 180), belly)
    a.poly([(4, 70), (34, 56), (40, 84)], beak, rnd=2)                 # 부리
    a.ellipse((26, 18, 132, 116), body)                                # 머리
    a.gloss((40, 26, 74, 46))
    a.oval(50, 146, 38, 18, 28, wing)                                  # 앞쪽 날개 (접음)
    a.stroke([(76, 160), (30, 136)])
    a.stroke([(70, 166), (24, 150)])
    a.face(52, 92, 68)


def anki(a):        # 안킬로사우루스
    body, armor, club = "#ffc3d7", "#f39abb", "#e98aae"
    a.poly([(146, 140), (172, 136), (174, 150), (150, 164)], body, rnd=2)  # 꼬리
    a.ellipse((164, 120, 192, 158), club)                              # 꼬리 곤봉
    a.ellipse((124, 160, 150, 197), body)                              # 뒷다리
    a.ellipse((44, 96, 162, 188), body)                                # 몸
    for x, y in ((74, 108), (100, 100), (126, 104), (146, 120), (90, 126), (116, 122), (136, 140)):
        a.ellipse((x - 9, y - 7, x + 9, y + 7), armor, lw=1.8)         # 등껍질 혹
    a.ellipse((72, 162, 98, 198), body)                                # 앞다리
    a.ellipse((8, 96, 90, 170), body)                                  # 머리
    a.poly([(70, 100), (84, 84), (86, 108)], armor, rnd=1)             # 머리 뿔
    a.gloss((18, 102, 46, 118))
    a.toes(85, 193)
    a.face(29, 63, 130)


def alkong(a):      # 알에서 막 나온 아기 공룡
    head, shell, sdot = "#c6eea0", "#fffaf0", "#bfe3ff"
    a.ellipse((44, 14, 156, 120), head)                                # 머리
    a.spot((104, 28, 118, 40), "#a7df78")
    a.spot((118, 46, 128, 56), "#a7df78")
    a.gloss((60, 22, 92, 42))
    a.face(68, 110, 70, r=9.5)
    zig = [(30, 112)]                                                  # 깨진 알 껍데기
    for i in range(9):
        zig.append((40 + i * 15, 98 if i % 2 == 0 else 116))
    zig += [(170, 112), (170, 210), (30, 210)]
    egg = Art.mask(lambda d, s: d.ellipse(s([(30, 62), (170, 200)]), fill=255))
    top = Art.mask(lambda d, s: d.polygon(s(zig), fill=255), rnd=1.2)
    a.paint(np.minimum(egg, top), shell)
    a.spot((54, 140, 72, 156), sdot)
    a.spot((118, 156, 140, 172), sdot)
    a.spot((92, 176, 106, 188), sdot)


DINOS = [  # (id, 이름, MBTI, 소개, 인사, 말버릇, 그리는 함수)
    ("tino", "티노", "ENFP", "작은 팔로 큰 꿈을 꾸는 아기 티라노",
     "크앙!", ["크앙~", "나 무섭지? 아니야?", "팔이 짧아서 안 닿아…", "고기 말고 젤리!"], tino),
    ("tri", "트리", "ISTJ", "뿔 세 개가 자랑인 꼼꼼한 친구",
     "뿔 인사!", ["뿔 세 개 반짝반짝", "차근차근 가자", "풀이 제일 맛있어"], tri),
    ("longi", "롱이", "INFP", "목이 길어서 하늘과 가까운 몽상가",
     "위에서 안녕~", ["여기선 다 보여", "구름 맛이 나…", "천천히 가도 괜찮아"], longi),
    ("ppojok", "뾰족이", "ISFJ", "등은 뾰족해도 마음은 말랑해요",
     "안녕, 친구!", ["등이 뾰족뾰족", "내가 지켜 줄게", "꼬옥 안아 줄까?"], ppojok),
    ("pipi", "피피", "ESFP", "어디든 날아가고 싶은 하늘 공룡",
     "날아왔어!", ["날아 볼까?", "바람 좋다~", "위에서 내려다보는 중!"], pipi),
    ("anki", "안키", "ISTP", "단단한 등껍질 속 다정한 마음",
     "단단해!", ["나 단단하지?", "꼬리 방망이 붕붕!", "조용히 있을게"], anki),
    ("alkong", "알콩이", "INFJ", "알에서 막 나온 세상 구경꾼",
     "삐약? 아니, 크앙!", ["아직 알에서 덜 나왔어", "세상은 넓구나…", "엄마 어딨어?"], alkong),
]


def main():
    os.makedirs(OUT, exist_ok=True)
    meta = []
    for cid, name, mbti, desc, hello, lines, fn in DINOS:
        a = Art()
        fn(a)
        w, h = a.save(os.path.join(OUT, cid + ".png"))
        meta.append({"id": cid, "name": name, "mbti": mbti, "desc": desc,
                     "hello": hello, "lines": lines, "size": [w, h]})
        print(f"{name:4} {mbti}  {w}x{h}")
    with open(os.path.join(OUT, "chars.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
````
