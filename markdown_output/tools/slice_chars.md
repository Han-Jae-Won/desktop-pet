# slice_chars.py

## 파일 정보
- 파일명: slice_chars.py
- 언어: Python
- 원본 파일: tools/slice_chars.py

## 소스 코드

````python
"""캐릭터 한 장짜리 이미지(4x4 카드)를 캐릭터별 투명 PNG로 잘라 chars/ 에 저장.

사용: python tools/slice_chars.py <원본 이미지>
- 카드 위치: 채도(파스텔 배경) 프로필로 자동 검출
- 캐릭터 영역: 카드 위쪽 ~ 이름 글자 바로 위 (어두운 픽셀이 없는 가장 넓은 빈 줄)
- 배경 제거: 가장자리에서 시작하는 flood fill (이웃과 색이 비슷하면 배경) + 1px 다듬기
"""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "chars")

CHARS = [  # (id, 이름, MBTI, 한 줄 소개) — 원본 카드 순서 (왼쪽 위부터)
    ("chiikawa", "치이카와", "INFP", "다정하고 순수한 마음의 소유자"),
    ("hachiware", "하치와레", "ENFP", "언제나 밝고 에너지가 넘쳐요"),
    ("usagi", "우사기", "ESTP", "지금 이 순간을 즐기는 자유로운 영혼"),
    ("momonga", "모몽가", "ENTP", "호기심 많고 엉뚱한 아이디어 뱅크"),
    ("kurimanju", "쿠리만쥬", "ISTP", "조용하지만 자신만의 세계가 확실해요"),
    ("rakko", "랏코", "ISTJ", "성실하고 믿음직한 현실파"),
    ("shisa", "시사", "ESFJ", "따뜻하고 사람들을 챙기는 리더"),
    ("kani", "카니", "ISFJ", "조용히 곁을 지키는 다정한 친구"),
    ("anoko", "아노코", "INTP", "호기심 많은 조용한 탐구자"),
    ("dekatsuyo", "데카츠요", "INTJ", "깊이 생각하고 계획하는 전략가"),
    ("seiren", "세이렌", "INFJ", "조용하지만 강한 신념을 가진 이상주의자"),
    ("ningyo", "인어들", "ISFP", "감성이 풍부한 자유로운 예술가"),
    ("horangman", "홀랑맨", "ENFJ", "따뜻한 마음으로 사람들을 이끄는 존재"),
    ("roudou", "노동갑옷씨", "ESTJ", "책임감 강한 든든한 현실 리더"),
    ("ode", "오데", "ESFP", "유쾌하고 사람들을 즐겁게 하는 분위기 메이커"),
    ("shisaryo", "시야지료", "ESTJ", "든든하고 믿음직한 현실주의자"),
]


def runs(profile, thr, minlen):
    out, start = [], None
    for i, v in enumerate(list(profile) + [0]):
        if v > thr and start is None:
            start = i
        elif v <= thr and start is not None:
            if i - start >= minlen:
                out.append((start, i))
            start = None
    return out


def name_top(rgb, x0, x1, y0, y1):
    """카드 안에서 이름 글자가 시작하는 y.
    이름 바로 아래의 진한 색 MBTI 알약(카드 폭의 40% 넘는 채도 높은 줄)을 찾아 그 위 40px."""
    band = rgb[y0:y1, x0:x1].astype(int)
    sat = band.max(axis=2) - band.min(axis=2)
    wide = (sat > 70).mean(axis=1) > 0.40
    h = y1 - y0
    for i in range(int(h * 0.45), int(h * 0.85)):
        if wide[i] and wide[i + 1]:
            return y0 + i - 40
    return y0 + int(h * 0.52)


def cut_out(crop):
    """선 틈이 넓은 그림도 몸통이 비지 않도록, 막는 두께를 키워 가며 가운데가 채워지는 첫 결과를 씀."""
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    ys, xs = np.nonzero(gray < 185)
    cy, cx = (ys.min() + ys.max()) // 2, (xs.min() + xs.max()) // 2
    # 외곽선을 감싸는 볼록 껍질: 이 안이 대부분 채워져야 몸통이 빈 게 아님
    hull = np.zeros(gray.shape, np.uint8)
    cv2.fillConvexPoly(hull, cv2.convexHull(np.column_stack([xs, ys]).astype(np.int32)), 1)
    for k in (5, 7, 9, 11, 13, 15, 17, 21, 25):
        rgba = cut_out_k(crop, k)
        center = rgba[cy - 8:cy + 8, cx - 8:cx + 8, 3]
        filled = ((rgba[:, :, 3] > 0) & (hull > 0)).sum() / max(1, hull.sum())
        if (center > 0).mean() >= 0.9 and filled >= 0.8:
            return rgba, k
    return rgba, k


def cut_out_k(crop, k):
    """가장자리와 이어진 배경을 투명하게. 반환: RGBA numpy.
    손그림 선에 틈이 있어서, 선을 k px 두께로 잠깐 막아 둔 채 배경을 채우고 나중에 되돌림."""
    h, w = crop.shape[:2]
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    lines = gray < 185                                         # 외곽선 (옅은 선 포함)
    barrier = cv2.dilate(lines.astype(np.uint8), np.ones((k, k), np.uint8)) > 0
    # 몸 아래가 이름 칸에 가려 외곽선이 열려 있으면 (선이 아래 가장자리에 닿음)
    # 가장 왼쪽~오른쪽 선 사이를 아래에서 막아 몸 안쪽이 배경으로 새지 않게
    bottom = lines[h - 10:h]
    xs = np.nonzero(bottom.any(axis=0))[0]
    if len(xs) >= 2 and lines[h - 3:h].any():
        barrier[h - 3:h, xs.min():xs.max() + 1] = True
    img = crop.copy()
    img[barrier] = 0                                           # 틈 막기
    mask = np.zeros((h + 2, w + 2), np.uint8)
    flags = 4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8)
    seeds = [(x, 0) for x in range(w)] + [(x, h - 1) for x in range(w)] + \
            [(0, y) for y in range(h)] + [(w - 1, y) for y in range(h)]
    # 배경색 견본: 네 모서리 + 좌우 가장자리 중간 (페이지 배경·카드 파스텔 배경)
    samples = np.array([crop[y, x] for y, x in ((1, 1), (1, w - 2), (h - 2, 1), (h - 2, w - 2),
                                                 (h // 3, 1), (h // 3, w - 2),
                                                 (2 * h // 3, 1), (2 * h // 3, w - 2))], int)
    for x, y in seeds:
        if mask[y + 1, x + 1] or barrier[y, x]:
            continue
        # 가장자리에 걸린 캐릭터 부분(예: 위쪽이 잘린 우사기 귀 속)에서는 채우기를 시작하지 않음
        if np.abs(samples - crop[y, x].astype(int)).sum(axis=1).min() > 36:
            continue
        cv2.floodFill(img, mask, (x, y), 0, (6, 6, 6), (6, 6, 6), flags)
    bg = (mask[1:-1, 1:-1] > 0).astype(np.uint8)
    # 막느라 두껍게 했던 선 바깥쪽 테두리는 다시 배경으로 (진짜 선은 남김)
    halo = (barrier & ~lines).astype(np.uint8)
    for _ in range(k // 2 + 1):
        bg |= cv2.dilate(bg, np.ones((3, 3), np.uint8)) & halo
    alpha = np.where(bg > 0, 0, 255).astype(np.uint8)
    # 배경과 선 사이의 옅은 테두리 1px 다듬기
    alpha = cv2.erode(alpha, np.ones((3, 3), np.uint8), iterations=1)
    # 떨어져 있는 작은 점(먼지)은 지움
    n, labels, stats, _ = cv2.connectedComponentsWithStats((alpha > 0).astype(np.uint8), 8)
    keep = np.zeros(n, bool)
    for i in range(1, n):
        keep[i] = stats[i, cv2.CC_STAT_AREA] >= 60
    alpha = np.where(keep[labels], 255, 0).astype(np.uint8)
    return np.dstack([crop, alpha])


def main(src):
    rgb = np.asarray(Image.open(src).convert("RGB"))
    sat = rgb.max(axis=2).astype(int) - rgb.min(axis=2)
    card = sat > 10
    cols = runs(card.mean(axis=0), 0.35, 100)
    rows = runs(card.mean(axis=1), 0.35, 100)
    assert len(cols) == 4 and len(rows) == 4, (cols, rows)
    os.makedirs(OUT, exist_ok=True)
    meta = []
    for r, (y0, y1) in enumerate(rows):
        for c, (x0, x1) in enumerate(cols):
            cid, name, mbti, desc = CHARS[r * 4 + c]
            top = max(0, y0 - 12)                        # 카드 밖으로 삐져나온 귀 등 포함
            bottom = name_top(rgb, x0, x1, y0, y1)
            rgba, k = cut_out(rgb[top:bottom, x0 - 4:x1 + 4])
            ys, xs = np.nonzero(rgba[:, :, 3])
            rgba = rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
            Image.fromarray(rgba, "RGBA").save(os.path.join(OUT, cid + ".png"))
            meta.append({"id": cid, "name": name, "mbti": mbti, "desc": desc,
                         "size": [int(rgba.shape[1]), int(rgba.shape[0])]})
            print(f"{name:6} {mbti}  {rgba.shape[1]}x{rgba.shape[0]}  (선 막기 {k}px)")
    with open(os.path.join(OUT, "chars.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
````
