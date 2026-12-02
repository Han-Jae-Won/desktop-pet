"""
데스크톱 펫 - 화면 맨 위(항상 위)에서 돌아다니는 동물 친구들
(고양이, 강아지, 토끼, 병아리, 곰).

- 작업 표시줄 위, 그리고 열려 있는 창의 제목 표시줄 위를 걸어다닙니다.
- 창을 움직이면 위에 탄 고양이도 같이 움직이고, 창이 사라지면 떨어집니다.
- 왼쪽 클릭: 대화 창 (chatbot.py, 오프라인) / 끌기: 들어서 던지기
- 한 마리는 슈퍼 비서(왕관): 무슨 일이든 받아 담당 펫을 불러 시킴. 다른 펫은 담당 하나씩
- 성장: 대화·곡예·술래잡기·시간으로 경험치 -> 레벨 업, 아기(Lv1) -> 어린이(Lv4) -> 어른(Lv8)
  점점 커짐. 친구들 상태는 %LOCALAPPDATA%\\DesktopPets\\pets.json 에 저장
- 뽀모도로: 친구가 '집중 24:59' 팻말을 들고 다니다가 끝나면 알려 줌 (25/5분, 4번마다 15분)
- 할 일 알림: '오후 3시', '30분 후' 처럼 적어 두면 그 시간(과 5분 전)에 말풍선+트레이 알림
  (반복: 매일/평일/주말/매주/요일 선택)
- 생산성 (productivity.py): 집중 중 조용히, 단축키 Ctrl+Alt+P/R/H/L/S/M, 할 일 목록,
  집중 통계, 앱 사용 시간, 딴짓 감지, 눈·물·자세 알림, 퇴근 카운트다운과 하루 요약,
  회의 감지(카메라·마이크), 하루 목표·연속 기록, 빠른 메모, 아침 계획·저녁 회고,
  주간 리포트·CSV, 할 일별 시간, 집중 배경음, 손목 휴식, 몇 분마다 반복 알림
- 캐릭터 그룹: chars/groups.json (+ %LOCALAPPDATA%\\DesktopPets\\groups\\*) 의 그룹 중 하나만
  골라서 내보냄 (1번 치이카와 친구들, 2번 공룡 친구들). 다른 그룹 친구는 레벨 그대로 쉬는 중
- 캐릭터별 움직임: 걸음걸이·특기·효과가 캐릭터마다 다름 (CHAR_ANIM, 예: 택시 = 바퀴/돌진/매연)
- 오른쪽 클릭: 메뉴 (점프, 곡예, 특기, 잠자기, 친구 추가, 캐릭터 그룹, 보내기, 모두 종료)
- 트레이 아이콘: 보이기/숨기기(아이콘 클릭), 친구 추가, 모두 재우기/깨우기,
  Windows 시작 시 실행, 종료

실행: pythonw pet.pyw  (또는 파일 더블클릭) / exe 빌드: python build.py
"""
import ctypes
import json
import math
import os
import queue
import random
import re
import sys
import threading
import time
import traceback
import winreg
import winsound
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes as wt

import pystray
from PIL import Image, ImageDraw, ImageTk

import productivity as prod
import extras as ex
import programs as pg
import shell
import net
import capture as cap
import phrases as ph
import fun
import chatbot as bot
from productivity import fmt_when, fmt_minutes, parse_when  # noqa: F401 (parse_when: 테스트용)

APP_NAME = "DesktopPets"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

# 콘솔 없이(pythonw / exe) 실행되면 stderr가 없으므로 오류를 로그 파일로 남김
if sys.stderr is None or sys.stdout is None:
    _logdir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP_NAME)
    os.makedirs(_logdir, exist_ok=True)
    _log = open(os.path.join(_logdir, "error.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log

# ---------------------------------------------------------------- Win32 ----
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # 좌표를 실제 픽셀로
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", RECT),
                ("rcWork", RECT), ("dwFlags", wt.DWORD)]


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
for _f in ("IsWindowVisible", "IsIconic", "IsWindow", "GetWindowTextLengthW"):
    getattr(user32, _f).argtypes = [wt.HWND]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND
user32.SetWindowPos.argtypes = [wt.HWND, ctypes.c_ssize_t, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_uint]
user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
user32.MonitorFromPoint.restype = ctypes.c_void_p
user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]
dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = -1
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14
MY_PID = os.getpid()
IGNORED_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


def window_rect(hwnd):
    """창의 실제 보이는 테두리 (그림자 제외)."""
    r = RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS,
                                    ctypes.byref(r), ctypes.sizeof(r)) != 0:
        if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
            return None
    return (r.left, r.top, r.right, r.bottom)


def enum_windows():
    """보이는 최상위 창 목록, Z순서(맨 앞이 0)."""
    out = []

    def cb(hwnd, _lp):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == MY_PID:
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True
        cloaked = ctypes.c_int(0)
        dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), 4)
        if cloaked.value:
            return True
        if user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value in IGNORED_CLASSES:
            return True
        r = window_rect(hwnd)
        if r and r[2] - r[0] >= 120 and r[3] - r[1] >= 60:
            out.append((hwnd, r))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def monitor_at(x, y):
    """(x, y)가 들어 있는 모니터의 (전체, 작업 영역). 모니터 밖이면 None."""
    hmon = user32.MonitorFromPoint(wt.POINT(int(x), int(y)), 0)  # DEFAULTTONULL
    return _hmon_info(hmon) if hmon else None


def all_monitors():
    """모든 모니터의 전체 영역 목록."""
    out = []
    proc = ctypes.WINFUNCTYPE(wt.BOOL, ctypes.c_void_p, ctypes.c_void_p,
                              ctypes.POINTER(RECT), wt.LPARAM)

    def cb(hmon, hdc, rect, lp):
        r = rect.contents
        out.append((r.left, r.top, r.right, r.bottom))
        return True
    user32.EnumDisplayMonitors(None, None, proc(cb), 0)
    return out


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def idle_seconds():
    """마지막 키보드/마우스 입력 후 지난 시간(초)."""
    li = LASTINPUTINFO()
    li.cbSize = ctypes.sizeof(li)
    if not user32.GetLastInputInfo(ctypes.byref(li)):
        return 0
    return ((ctypes.windll.kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000


user32.GetForegroundWindow.restype = wt.HWND
user32.IsZoomed.argtypes = [wt.HWND]
WS_CAPTION = 0x00C00000
GWL_STYLE = -16


def fullscreen_monitor():
    """맨 앞 창이 모니터 전체를 덮고 있으면(게임·동영상·발표) 그 모니터 영역."""
    fg = user32.GetForegroundWindow()
    if not fg:
        return None
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
    if pid.value == MY_PID:
        return None
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(fg, cls, 64)
    if cls.value in IGNORED_CLASSES:
        return None
    r = RECT()
    if not user32.GetWindowRect(fg, ctypes.byref(r)):
        return None
    mon, _ = monitor_info((r.left + r.right) // 2, (r.top + r.bottom) // 2)
    covers = r.left <= mon[0] and r.top <= mon[1] and r.right >= mon[2] and r.bottom >= mon[3]
    if not covers:
        return None
    style = user32.GetWindowLongW(fg, GWL_STYLE)
    if (style & WS_CAPTION) == WS_CAPTION and user32.IsZoomed(fg):
        return None          # 작업표시줄 자동 숨김 + 그냥 최대화한 창
    return mon


def monitor_info(x, y):
    """(x, y)에서 가장 가까운 모니터의 (전체 영역, 작업 영역)."""
    return _hmon_info(user32.MonitorFromPoint(wt.POINT(int(x), int(y)), 2))  # NEAREST


def _hmon_info(hmon):
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
    m, w = mi.rcMonitor, mi.rcWork
    return (m.left, m.top, m.right, m.bottom), (w.left, w.top, w.right, w.bottom)


# ---------------------------------------------------------------- 스프라이트 --
S = 4                    # 픽셀 확대 배율
KEY = "#ff00ff"          # 투명 처리 색
W, H = 180, 160          # 펫 창 크기 (말풍선 공간 포함)
TICK = 30                # ms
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


_char_cache = {}


def load_char_image(path):
    if path not in _char_cache:
        img = Image.open(path).convert("RGBA")
        # 투명한 부분의 색을 흰색으로 (줄일 때 가장자리가 검게 번지지 않게)
        white = Image.new("RGBA", img.size, (255, 255, 255, 0))
        white.paste(img, (0, 0), img)
        _char_cache[path] = white
    return _char_cache[path]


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


def image_frames(path, height, hat=False, gait="waddle"):
    """그림 캐릭터 한 장으로 동작별 그림 만들기: 걷기는 걸음걸이(gait)대로, 기쁨은 납작,
    떨어질 땐 길쭉, 잘 땐 옆으로 누움. "base" 는 특기 동작용 원래 그림."""
    src = load_char_image(path)
    k = min(height / src.height, 1.3 * height / src.width)
    base = hard_alpha(src.resize((max(1, round(src.width * k)), max(1, round(src.height * k))),
                                 Image.LANCZOS))
    if hat:                                          # 산타 모자를 머리 위에 씌움
        hs = max(3, round(base.width / 14))
        hat_img = grid_to_pil([row[3:15] for row in SANTA_HAT], palette({}), hs)
        top = hat_img.height * 2 // 3                # 모자 아래쪽 1/3은 머리에 겹침
        canvas = Image.new("RGBA", (base.width, base.height + top), (0, 0, 0, 0))
        canvas.paste(base, (0, top))
        canvas.alpha_composite(hat_img, ((base.width - hat_img.width) // 2, 0))
        base = canvas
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


SAVE_FILE = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                         APP_NAME, "pets.json")
SETTINGS_FILE = os.path.join(os.path.dirname(SAVE_FILE), "settings.json")
MAX_RESTING = 60             # 쉬는 친구 보관 수 (그룹마다 키운 친구를 남겨 두려고 넉넉히)
DEFAULT_SETTINGS = {"hide_fullscreen": True,   # 전체 화면 창이 있는 모니터에선 숨기
                    "break_reminder": True,    # 오래 일하면 휴식 알림
                    "break_minutes": 50,
                    "season": "auto",          # auto(12~2월 눈, 12월 산타 모자) / on / off
                    "pomo_focus": 25,          # 뽀모도로: 집중 / 짧은 휴식 / 긴 휴식(4번마다), 분
                    "pomo_break": 5,
                    "pomo_long": 15,
                    "pomo_auto": False,        # 휴식이 끝나면 다음 집중 자동 시작
                    "pomo_date": "",           # (예전 버전 호환용, 지금은 stats.json 사용)
                    "pomo_count": 0,
                    "pomo_quiet": True,        # 1. 집중 중엔 친구들 조용히
                    "hotkeys": True,           # 2. 전역 단축키
                    "todo_sign": True,         # 3. 다음 할 일 팻말
                    "track_apps": True,        # 5. 앱 사용 시간 기록
                    "distract_on": True,       # 6. 딴짓 감지
                    "distract_words": ["youtube", "netflix", "twitch", "instagram", "tiktok",
                                       "facebook", "웹툰", "steam"],
                    "health_eye_on": True, "health_eye_min": 20,        # 7. 건강 알림
                    "health_water_on": True, "health_water_min": 60,
                    "health_posture_on": False, "health_posture_min": 45,
                    "workday_on": True,        # 9. 퇴근 카운트다운
                    "workday_end": "18:00",
                    "workday_weekdays": True,
                    "workday_last": "",        # 마지막으로 하루 요약을 알려 준 날짜
                    "pet_count": 3,            # 화면에 나오는 캐릭터 수
                    "char_group": "",          # 고른 캐릭터 그룹 id ("" = 첫 그룹, "all" = 모두 섞기)
                    "net_on": True,            # 검색·크롤링·뉴스 펫이 시켰을 때 인터넷을 씀
                    "water_goal": 8, "stretch_goal": 5,   # 하루 물(잔)·스트레칭(번) 목표
                    "moments_on": True,        # 점심·간식·금요일 같은 때 한마디
                    "moment_last": {},         #    {이름: 마지막으로 한 날짜}
                    "weather_on": True,        # 날씨에 따라 반응 (30분마다 Open-Meteo, 인터넷 기능이 켜져 있을 때)
                    "weather_place": "서울", "weather_lat": 37.5665, "weather_lon": 126.978,
                    "phrase_on": True,         # 명언·영어 회화·책 제목을 풍선으로
                    "phrase_quote": True, "phrase_english": True, "phrase_book": True,
                    "phrase_sec": 30,          # 몇 초마다
                    "role_tips": True,         # 맡은 일을 풍선 도움말로 번갈아 보여 주기
                    "battle_on": True,         # 친구끼리 부딪히면 가끔 한판 승부
                    "meeting_on": True,        # 1. 카메라·마이크를 쓰면 회의 중
                    "meeting_mode": "hide",    #    hide(숨기기) / quiet(조용히만)
                    "meeting_ignore": [],      #    회의로 보지 않을 앱
                    "goal_pomos": 6,           # 2. 하루 뽀모도로 목표 (0 = 끄기)
                    "goal_last": "",           #    목표 달성 축하를 한 날짜
                    "morning_plan": True,      # 4. 아침 계획 / 저녁 회고
                    "evening_review": True,
                    "plan_date": "",
                    "weekly_report": True,     # 5. 금요일 퇴근 때 주간 리포트
                    "focus_sound": "off",      # 7. 집중 배경음 off/rain/white/brown
                    "typing_on": True,         # 8. 쉬지 않고 오래 쓰면 손목 휴식
                    "typing_min": 30,
                    # ---- 추가 생산성 (extras.py)
                    "week_warn": True,         # 주 근무 40/48/52시간 알림
                    "week_limit": 52,
                    "week_warned": "",
                    "heat_suggest": True,      # 집중 잘 되는 시간에 뽀모도로 권하기
                    "heat_last": "",
                    "due_remind": True,        # 할 일 마감 알림
                    "habit_remind": True,      # 습관 저녁 알림
                    "habit_time": "20:00",
                    "habit_last": "",
                    "meeting_notes": True,     # 회의 메모 도우미
                    "workset": [],             # 출근 세트 [{name, target}]
                    "workset_suggest": True,
                    "clip_on": False,          # 클립보드 기록 (기본 끔)
                    "dl_on": True,             # 다운로드 폴더 정리 알림
                    "dl_max_gb": 2,
                    "dl_max_files": 200,
                    "dl_last": ""}
REMINDERS_FILE = os.path.join(os.path.dirname(SAVE_FILE), "reminders.json")
POMO_COLORS = {"focus": "#e0533f", "break": "#2e9d5b", "long": "#2b7bbf", "paused": "#8a8a8a",
               "todo": "#6d5ba8", "workday": "#d9822b"}
HEALTH = {  # 종류: (말풍선, 끝났을 때 말, 끝 말까지 초)
    "eye": ("눈 쉬어요! 20초 동안 먼 곳 보기~", "다 됐어요! 눈이 좀 편해졌죠?", 20),
    "water": ("물 한 잔 마셔요~", None, 0),
    "posture": ("허리 쭉! 자세 바르게 앉아요~", None, 0),
}
AWAY_SECONDS = 180          # 이만큼 입력이 없으면 자리 비움 -> 모두 잠
ROLE_TIP_SECONDS = 10       # 맡은 일 풍선: 이만큼마다 한 마리씩
ROLE_TIP_TICKS = 130        # 풍선이 떠 있는 시간 (약 4초)
BREAK_COUNTS_SECONDS = 300 # 이만큼 자리를 비우면 휴식한 것으로 침


def season_now(mode):
    """(눈 내림, 산타 모자)"""
    if mode == "on":
        return True, True
    if mode == "off":
        return False, False
    month = time.localtime().tm_mon
    return month in (12, 1, 2), month == 12


def is_night():
    h = time.localtime().tm_hour
    return h >= 23 or h < 6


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


# ---------------------------------------------------------------- 펫 -------
class Pet:
    def __init__(self, app, species=None, saved=None):
        self.app = app
        saved = saved or {}
        self.species = saved.get("species") or species or random.choice(app.char_list())
        sp = SPECIES[self.species]
        self.coat = saved.get("coat") or random.choice(sp["coats"])
        self.hat = app.hat_on
        self.auto_hidden = False   # 전체 화면 모니터에 있어서 잠시 숨김
        self.ball = None           # 쫓고 있는 공
        self.ball_ticks = 0
        self.kick_cool = 0
        self.away_sleep = False    # 자리 비움으로 잠든 상태
        self.ceil_cross = (False, False)
        self.speed_k = saved.get("speed_k") or random.uniform(0.85, 1.15)
        self.level = clamp(int(saved.get("level", 1)), 1, MAX_LEVEL)
        self.exp = max(0, int(saved.get("exp", 0)))
        self.stage = stage_of(self.level)
        self.levelup_pending, self.pending_stage = False, None
        self.set_scale()
        self.trick_kind = None     # 지금 하는 곡예
        self.trick_air = None      # 공중 곡예 정보 {"spins", "T", "sign"}
        self.trick_t = 0
        self.lines = COMMON_LINES + sp["lines"] * 2
        self.hello = sp["hello"]
        self.greet_cool = 0
        role = saved.get("role")
        self.role = role if role == bot.SUPER or role in bot.ROLES else None   # 맡은 일
        self.auto_super = False                # 슈퍼 비서가 없어서 잠깐 맡은 것
        self.chat_log = []                     # [(말한 이름 / None=나, 글)] (저장하지 않음)
        self.brain = bot.Brain(app)
        self.chat_exp_at = 0.0                 # 대화로 경험치를 받은 시각
        self.called, self.call_ticks = None, 0     # 불려 가는 중: 누구에게
        self.crown_item = None
        self.tip_at, self.tip_n = 0.0, 0       # 맡은 일 풍선: 마지막으로 말한 시각, 말한 횟수
        self.hearts = []                       # [(캔버스 아이템, 남은 틱)]
        self.gait, self.move, self.fx_kind = sp.get("anim", DEFAULT_ANIM)
        self.fx = []                           # 효과 조각 [아이템, x, y, vx, vy, 남은 틱, 중력, 흔들림, 깜빡임]
        self.sig_t = 0                         # 특기 동작 진행 틱
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", KEY)
        self.win.configure(bg=KEY)
        self.canvas = tk.Canvas(self.win, width=self.cw, height=self.ch, bg=KEY,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self.dir = random.choice((-1, 1))
        self.frame = "fall"
        self.shown = (self.frame, self.dir, "floor")
        self.sprite = self.canvas.create_image(self.cw // 2, self.ch, anchor="s",
                                               image=self.imgs[self.shown])
        self.bubble = []
        self.bubble_ticks = 0
        self.bubble_text = ""
        self.pages = []            # 긴 말의 다음 쪽들
        self.sign = None           # (글, 색) — 뽀모도로 팻말
        self.sign_items = []
        self.climber = False
        self.sticky = False
        self.note_item = None      # 들고 있는 메모지 그림
        self.battle = None         # 진행 중인 전투
        self.battle_cool = 0       # 전투 끝난 뒤 쉬는 틱
        self.y_off = 0             # 전투 중 폴짝 뜨는 높이 (그림만, 위치는 그대로)
        self.chase = None          # 술래잡기 상대
        self.chase_role = None     # "it"(술래) / "run"(도망)
        self.chase_wait = 0
        self.game = None           # 두 펫이 공유: {"tags": 남은 횟수, "ticks": 남은 시간}

        # 떨어지며 등장
        vl, vt, vr, vb = app.virtual
        _, work = monitor_info(0, 0)
        self.x = random.randint(work[0] + 100, work[2] - 100)
        self.y = work[1] + self.sh
        self.vx, self.vy = 0.0, 0.0
        self.state = "air"          # air / ground / drag
        self.ground = None          # ("floor", None) / ("win", hwnd)
        self.ground_left = 0
        self.act, self.act_ticks, self.brave = "idle", 0, False
        self.t = 0
        self.last_geo = None

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", self.on_menu)

        self.place()
        self.win.update_idletasks()
        self.hwnd = user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
        self.apply_style()

    # ----- 성장
    def set_scale(self):
        """레벨에 맞게 키(Lv.1 54px -> Lv.30 3배)·창 크기·속도·그림을 다시 만듦."""
        speed_x = STAGES[self.stage][4]
        height = body_height(self.level)
        self.s = max(2, round(height / 15))
        self.pils = frame_pils(self.species, self.coat, height, self.hat)
        self.sw, self.sh = self.pils[("idle", -1)].size
        self.corner = self.sh // 2 + 4
        # 캐릭터 창: 벽 타기(가로세로가 바뀜)·곡예 회전·말풍선이 들어갈 만큼
        big = max(self.sw, self.sh)
        self.cw = max(W, int(big * 1.5) + 10)
        self.ch = max(H, int(big * 1.25) + 70)
        self.speed = SPECIES[self.species]["speed"] * self.speed_k * speed_x
        self.imgs = build_images(self.pils)
        self.rot_cache = {}
        self.xf_cache = {}                              # 특기 동작용 변형 그림
        # 떠 있는 친구(float/fly)는 기본 그림이 바닥에서 이만큼 떠 있음
        self.base_lift = self.pils[("idle", -1)].height - self.pils[("base", -1)].height
        if getattr(self, "canvas", None):               # 이미 화면에 있으면 바로 반영
            self.canvas.config(width=self.cw, height=self.ch)
            self.last_geo = None
            self.shown = ("", "", "")
            self.set_frame(self.frame)
            self.place()

    def anchor(self, o):
        """면별 스프라이트 위치(캔버스 안). x, y = 발이 닿는 점."""
        return {"floor": (self.cw / 2, self.ch, "s"), "ceil": (self.cw / 2, 0, "n"),
                "lwall": (0, self.ch / 2, "w"), "rwall": (self.cw, self.ch / 2, "e")}[o]

    def set_hat(self, on):
        if on == self.hat:
            return
        self.hat = on
        self.set_scale()

    def to_dict(self):
        return {"species": self.species, "coat": self.coat, "level": self.level,
                "exp": self.exp, "role": self.role, "speed_k": round(self.speed_k, 3)}

    def gain_exp(self, n):
        if self.level >= MAX_LEVEL:
            return
        self.exp += n
        while self.level < MAX_LEVEL and self.exp >= exp_need(self.level):
            self.exp -= exp_need(self.level)
            self.level += 1
            self.levelup_pending = True
            st = stage_of(self.level)
            if st != self.stage:
                self.pending_stage = st
        if self.level >= MAX_LEVEL:
            self.exp = 0

    def show_levelup(self):
        """하던 일이 끝나면 레벨 업 / 성장 연출."""
        self.levelup_pending = False
        if self.pending_stage is not None:
            self.stage, self.pending_stage = self.pending_stage, None
        self.frame = "happy"
        self.set_scale()                              # 레벨마다 조금씩 커짐
        if self.level >= MAX_LEVEL:
            self.say(f"Lv.{self.level} 전설이 됐어! ({MAX_GROWTH:g}배!)", 100)
        elif self.stage == stage_of(self.level) and STAGES[self.stage][2] == self.level:
            self.say(f"쑥쑥! {STAGES[self.stage][1]} 됐어!", 90)
        else:
            self.say(f"Lv.{self.level} 레벨 업! 쑥 컸다", 70)
        self.add_hearts()
        if self.state == "ground":
            self.act, self.act_ticks = "happy", 60
        self.app.save()

    def status_text(self):
        name = STAGES[self.stage][0]
        mbti = SPECIES[self.species].get("mbti")
        who = f"{self.species} ({mbti})" if mbti else self.species
        if self.level >= MAX_LEVEL:
            return f"{who}  Lv.{self.level} {name} (최고 레벨)"
        return f"{who}  Lv.{self.level} {name}  EXP {self.exp}/{exp_need(self.level)}"

    def apply_style(self):
        ex = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE,
                              ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)

    def set_visible(self, on):
        if on:
            self.win.deiconify()
            self.apply_style()
            self.keep_on_top()
            self.last_geo = None
            self.place()
        else:
            self.win.withdraw()

    # ----- 표시
    def orient(self):
        g = self.ground
        return ORIENT_OF.get(g[0], "floor") if g else "floor"

    def center(self):
        """스프라이트 중심의 화면 좌표."""
        o, h = self.orient(), self.sh / 2
        return {"floor": (self.x, self.y - h), "ceil": (self.x, self.y + h),
                "lwall": (self.x + h, self.y), "rwall": (self.x - h, self.y)}[o]

    def place(self):
        o = self.orient()
        if o == "floor":
            geo = (self.x - self.cw / 2, self.y - self.ch + self.y_off)   # y_off: 전투 중 폴짝
        elif o == "ceil":
            geo = (self.x - self.cw / 2, self.y)
        elif o == "lwall":
            geo = (self.x, self.y - self.ch / 2)
        else:
            geo = (self.x - self.cw, self.y - self.ch / 2)
        geo = (int(geo[0]), int(geo[1]))
        if geo != self.last_geo:
            self.win.geometry(f"{self.cw}x{self.ch}+{geo[0]}+{geo[1]}")
            self.last_geo = geo

    def keep_on_top(self):
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def set_frame(self, name):
        o = self.orient()
        key = (name, self.dir, o)
        if key != self.shown:
            turned = key[2] != self.shown[2]
            self.shown = key
            self.frame = name
            self.canvas.itemconfigure(self.sprite, image=self.imgs[key])
            if turned:
                ax, ay, anc = self.anchor(o)
                self.canvas.coords(self.sprite, ax, ay)
                self.canvas.itemconfigure(self.sprite, anchor=anc)
                if self.bubble:
                    self.say(self.bubble_text, self.bubble_ticks)
                elif self.sign:
                    self.draw_sign()

    def draw_box(self, text, fill, line, textcolor):
        """말풍선/팻말 공용: 머리 쪽에 상자를 그리고 (아이템들, 상자 폭) 반환.
        긴 글은 여러 줄로 줄바꿈하고, 공간이 모자라면 마지막 줄을 '…'로 줄임."""
        font = self.app.font
        o = self.orient()
        below = o == "ceil"                       # 천장에선 말풍선이 아래로
        if o == "floor":
            cx, edge = self.cw / 2, self.ch - self.sh
        elif o == "ceil":
            cx, edge = self.cw / 2, self.sh
        elif o == "lwall":
            cx, edge = self.sh / 2, self.ch / 2 - self.sw / 2
        else:
            cx, edge = self.cw - self.sh / 2, self.ch / 2 - self.sw / 2
        room = (self.ch - edge if below else edge) - 8 - 12
        lh = font.metrics("linespace")
        most = max(1, int(room // lh))
        lines = [s for part in text.split("\n") for s in wrap_text(part, font, self.cw - 24, most)]
        if len(lines) > most:
            lines = wrap_text(" ".join(lines), font, self.cw - 24, most)
        bw = max(font.measure(s) for s in lines) + 18
        bh = lh * len(lines) + 8
        x0 = clamp(cx - bw / 2, 2, self.cw - 2 - bw)
        x1 = x0 + bw
        tx = clamp(cx, x0 + 9, x1 - 9)
        if below:
            y0 = edge + 8
            y1, ty, tip = y0 + bh, y0 + 1, y0 - 6
        else:
            y1 = edge - 8
            y0, ty, tip = y1 - bh, y1 - 1, y1 + 6
        c = self.canvas
        items = [
            c.create_rectangle(x0, y0, x1, y1, fill=fill, outline=line, width=2),
            c.create_polygon(tx - 5, ty, tx + 5, ty, tx, tip, fill=fill, outline=line, width=2),
            c.create_rectangle(tx - 4, min(ty, ty + (2 if below else -2)),
                               tx + 4, max(ty, ty + (2 if below else -2)),
                               fill=fill, outline=""),
            c.create_text((x0 + x1) / 2, (y0 + y1) / 2, text="\n".join(lines), font=font,
                          fill=textcolor, justify="center"),
        ]
        return items, bw

    def say_long(self, text):
        """풍선 하나에 안 들어가는 긴 말은 여러 풍선으로 나눠 이어서 말함."""
        font = self.app.font
        room = self.ch - self.sh - 8 - 8 - 12             # draw_box 와 같은 자리 (바닥에 섰을 때)
        per = max(1, int(room // font.metrics("linespace")))
        lines = wrap_text(" ".join(text.split()), font, self.cw - 24, 10**6)
        pages = [lines[i:i + per] for i in range(0, len(lines), per)]
        texts = ["\n".join(p) for p in pages]
        self.say(texts[0], self.read_ticks(texts[0]))
        self.pages = texts[1:]

    @staticmethod
    def read_ticks(text):
        return 110 + 3 * len(text)

    def say(self, text, ticks=80):
        self.pages = []
        self.clear_bubble()
        self.hide_sign()                          # 말하는 동안 팻말은 잠깐 내림
        self.bubble, self.bubble_w = self.draw_box(text, "white", "#3a2a20", "#3a2a20")
        self.bubble_text = text
        self.bubble_ticks = ticks

    def clear_bubble(self):
        for i in self.bubble:
            self.canvas.delete(i)
        self.bubble = []
        self.bubble_ticks = 0
        if self.sign and not self.sign_items:     # 말이 끝나면 팻말 다시 들기
            self.draw_sign()

    # ----- 팻말 (뽀모도로 타이머)
    def set_sign(self, text, color):
        if self.sign == (text, color) and (self.sign_items or self.bubble):
            return
        self.sign = (text, color)
        if not self.bubble:
            self.draw_sign()

    def draw_sign(self):
        self.hide_sign()
        text, color = self.sign
        self.sign_items, _ = self.draw_box(text, color, "#3a2a20", "white")

    def hide_sign(self):
        for i in self.sign_items:
            self.canvas.delete(i)
        self.sign_items = []

    def clear_sign(self):
        self.sign = None
        self.hide_sign()

    # ----- 상태 전환
    def fall(self, vx=0.0, vy=0.0):
        o = self.orient()
        if o != "floor":                          # 벽/천장에서 떨어지면 똑바로 서게
            cx, cy = self.center()
            self.x, self.y = cx, cy + self.sh / 2
            if vx == 0:
                vx = {"lwall": 2.5, "rwall": -2.5}.get(o, 0)
        self.state, self.ground = "air", None
        self.vx, self.vy = vx, vy
        self.set_frame(self.frame)

    def attach(self, kind, x, y, hwnd=None, ref=0):
        """벽/천장/바닥/창에 달라붙기 (모서리 돌기, 던져서 붙기).
        ref: 창 윗면이면 창의 left, 창 옆면이면 창의 top (창 이동 추적용)."""
        self.state, self.ground = "ground", (kind, hwnd)
        self.ground_left = ref
        self.x, self.y = x, y
        self.vx = self.vy = 0
        self.set_frame(self.frame)

    def land(self, kind, hwnd, top, rect=None):
        self.state, self.ground = "ground", (kind, hwnd)
        self.sticky = False
        self.y = top
        self.ground_left = rect[0] if rect else 0
        hard = self.vy > 16
        self.vx = self.vy = 0
        if self.trick_air:                        # 공중제비 착지: 가끔 실패
            fail = 0.3 if self.trick_air["spins"] > 1 else 0.15
            self.finish_trick(random.random() >= fail)
            return
        if self.trick_kind:                       # 곡예 중에 떨어졌으면 취소
            self.trick_kind = None
        if self.chase:                            # 술래잡기 중이면 바로 다시 달리기
            self.act, self.act_ticks = "walk", 10**6
        else:
            self.choose()
        if hard and random.random() < 0.5 and not self.app.quiet():
            self.say(random.choice(["착지!", "아야...", "휴~"]), 50)

    def choose(self):
        if self.act == "sleep":
            self.clear_bubble()
        if is_night() and random.random() < 0.3:          # 밤엔 자주 졸음
            self.act, self.act_ticks = "sleep", random.randint(400, 900)
            self.say(random.choice(["Zzz...", "졸려... Zzz"]), self.act_ticks)
            return
        r = random.random()
        if r < 0.5:
            self.act, self.act_ticks = "walk", random.randint(60, 240)
            if random.random() < 0.35:
                self.dir *= -1
            self.brave = random.random() < 0.3
            self.climber = random.random() < 0.6
        elif r < 0.76:
            self.act, self.act_ticks = "idle", random.randint(30, 110)
        elif r < 0.86:
            self.act, self.act_ticks = "sleep", random.randint(200, 500)
            if not self.app.quiet():
                self.say("Zzz...", self.act_ticks)
        elif self.app.quiet():                            # 집중 중엔 점프·곡예·특기 대신 가만히
            self.act, self.act_ticks = "idle", random.randint(60, 150)
        elif r < 0.93:
            self.act, self.act_ticks = "siggo", 1         # 캐릭터마다 다른 특기
        elif r < 0.96:
            self.act, self.act_ticks = "jump", 1
        else:
            self.act, self.act_ticks = "trickgo", 1      # 가끔 곡예

    def jump(self):
        if self.state != "ground":
            return
        if self.orient() != "floor":              # 벽/천장에선 손 놓기
            self.fall()
        else:
            self.fall(self.dir * 3.0, -11.0)

    # ----- 매 틱
    def update(self):
        self.t += 1
        if self.t % 1800 == 0:                         # 1분마다 조금씩 자람
            self.gain_exp(EXP["time"])
        if (self.levelup_pending and self.state == "ground"
                and self.act not in ("trick", "trickgo", "dizzy", "battle")):
            self.show_levelup()
        if self.hearts:
            self.update_hearts()
        if self.fx:
            self.update_fx()
        if self.bubble_ticks > 0:
            self.bubble_ticks -= 1
            if self.bubble_ticks == 0:
                self.clear_bubble()
                if self.pages:                            # 긴 말 이어서
                    rest = self.pages[1:]
                    self.say(self.pages[0], self.read_ticks(self.pages[0]))
                    self.pages = rest
        if self.state == "air":
            self.update_air()
        elif self.state == "ground":
            self.update_ground()
        else:
            self.set_frame("fall")
        self.place()
        self.update_note()
        self.update_crown()
        self.update_umbrella()

    def update_note(self):
        """메모를 맡았으면 손 옆에 메모지를 들고 다님 (바닥에 서 있을 때만)."""
        want = (self.app.memo_holder is self and self.app.memos.items
                and self.orient() == "floor" and self.shown[0] != "rot")
        if not want:
            if self.note_item:
                self.canvas.delete(self.note_item)
                self.note_item = None
            return
        x, y = self.cw / 2 + self.dir * self.sw * 0.42, self.ch - self.sh * 0.3 + self.y_off
        if self.note_item:
            self.canvas.coords(self.note_item, x, y)
        else:
            self.note_item = self.canvas.create_image(x, y, image=self.app.note_img)

    def update_umbrella(self):
        """비·천둥이면 우산을 씀 (바닥에 서 있을 때)."""
        w = self.app.weather
        want = (w and w["kind"] in ("rain", "storm") and self.app.settings["weather_on"] and self.orient() == "floor"
                and self.state != "drag" and self.shown[0] in ("idle", "blink", "walk1", "walk2", "happy", "sleep"))
        item = getattr(self, "umbrella_item", None)
        if not want:
            if item:
                self.canvas.delete(item)
                self.umbrella_item = None
            return
        x, y = self.cw / 2 - self.dir * self.sw * 0.18, self.ch - self.sh * 0.72   # 머리 위에 (얼굴을 가리지 않게)
        if item:
            self.canvas.coords(item, x, y)
        else:
            self.umbrella_item = self.canvas.create_image(x, y, anchor="s", image=self.app.umbrella_img)

    def update_crown(self):
        """슈퍼 비서는 머리 위에 왕관 (바닥에 똑바로 서 있고 말풍선·팻말이 없을 때)."""
        want = (self.role == bot.SUPER and self.orient() == "floor" and self.state != "drag"
                and self.shown[0] in ("idle", "blink", "walk1", "walk2", "happy")
                and not self.bubble and not self.sign_items)
        if not want:
            if self.crown_item:
                self.canvas.delete(self.crown_item)
                self.crown_item = None
            return
        y = self.ch - self.sh + 5
        if self.crown_item:
            self.canvas.coords(self.crown_item, self.cw / 2, y)
        else:
            self.crown_item = self.canvas.create_image(self.cw / 2, y, anchor="s", image=self.app.crown_img)

    # ----- 불려 가기 (슈퍼 비서가 부름)
    def come_to(self, target, text=None):
        """target 옆으로 달려감. text 가 있으면 말풍선으로 대답."""
        if target is None or target is self:
            return
        if self.battle:
            self.battle.cancel()
        if self.chase:
            self.chase.end_chase()
            self.end_chase()
        self.ball = None
        if self.act == "sleep":
            self.away_sleep = False
            self.clear_bubble()
        self.say(text if text else "부르셨어요?", 120 if text else 60)
        if self.state == "drag":
            return
        self.called, self.call_ticks = target, 500
        if self.state == "ground":
            self.trick_kind = None
            self.shown = ("", "", "")
            self.act, self.act_ticks = "walk", 10**6
            if self.orient() != "floor":              # 벽·천장이면 내려와서
                self.fall()

    def call_update(self):
        t = self.called
        self.call_ticks -= 1
        if t not in self.app.pets or self.call_ticks <= 0:
            self.called = None
            self.act, self.act_ticks = "idle", 40
            return
        if self.orient() != "floor":
            return self.fall()
        dx = t.x - self.x
        if abs(dx) < (self.sw + t.sw) / 2 + 12:         # 도착
            self.called = None
            self.dir = 1 if dx > 0 else -1
            self.act, self.act_ticks = "idle", 60
            return
        self.dir = 1 if dx > 0 else -1
        self.act, self.act_ticks = "walk", 10**6
        self.climber, self.brave = False, True           # 벽을 타지 않고, 창 끝에선 뛰어내림

    def update_air(self):
        self.vy = min(self.vy + GRAVITY, 24)
        nx, ny = self.x + self.vx, self.y + self.vy
        cy = ny - self.sh / 2
        _, (L, T, R, B) = monitor_info(nx, cy)
        # 던져져서 벽/천장에 부딪히면 달라붙기
        if self.sticky:
            hit = None
            if self.vx < -1 and nx - self.sw / 2 <= L and is_outer(L - 5, cy):
                hit = ("lwall", L, clamp(cy, T + self.corner, B - self.corner))
            elif self.vx > 1 and nx + self.sw / 2 >= R and is_outer(R + 5, cy):
                hit = ("rwall", R, clamp(cy, T + self.corner, B - self.corner))
            elif self.vy < -1 and ny - self.sh <= T and is_outer(nx, T - 5):
                hit = ("ceil", clamp(nx, L + self.corner, R - self.corner), T)
            if hit:
                self.sticky = False
                self.attach(*hit)
                self.act, self.act_ticks = "walk", random.randint(80, 200)
                self.dir = random.choice((-1, 1))
                self.say(random.choice(["찰싹!", "붙었다!", "벽 타기~"]), 50)
                return
        if ny - self.sh < T and is_outer(nx, T - 5):     # 화면 위로 날아가지 않게
            ny, self.vy = T + self.sh, 0
        vl, vt, vr, vb = self.app.virtual
        if nx < vl + self.sw / 2 or nx > vr - self.sw / 2:
            self.vx = -self.vx * 0.5
            nx = max(vl + self.sw / 2, min(vr - self.sw / 2, nx))
            self.dir = 1 if self.vx > 0 else -1
        if self.vy > 0:
            hit = self.app.find_landing(nx, self.y, ny)
            if hit:
                self.x = nx
                self.land(*hit)
                return
        self.x, self.y = nx, ny
        if self.trick_air:
            self.air_trick()
        else:
            self.set_frame("fall")

    def update_ground(self):
        kind, hwnd = self.ground
        if kind == "win":
            idx = self.app.z_index.get(hwnd)
            rect = window_rect(hwnd) if idx is not None and user32.IsWindow(hwnd) else None
            if rect is None or user32.IsIconic(hwnd) or not user32.IsWindowVisible(hwnd):
                return self.fall()
            l, t, r, b = rect
            self.x += l - self.ground_left       # 창이 움직이면 같이 이동
            self.ground_left = l
            self.y = t
            if not (l <= self.x <= r) or self.app.occluded(idx, self.x, t):
                return self.fall(self.dir * 1.5 if self.act == "walk" else 0)
            left_edge, right_edge = l + 8, r - 8
            _, work = monitor_info(self.x, self.y - 5)
        elif kind in WSIDE:                         # 창 옆면
            idx = self.app.z_index.get(hwnd)
            rect = window_rect(hwnd) if idx is not None and user32.IsWindow(hwnd) else None
            if rect is None or user32.IsIconic(hwnd) or not user32.IsWindowVisible(hwnd):
                return self.fall()
            l, t, r, b = rect
            self.y += t - self.ground_left           # 창이 움직이면 같이 이동
            self.ground_left = t
            self.x = l if kind == "wl" else r
            if self.app.occluded_pt(idx, self.x + (3 if kind == "wl" else -3), self.y):
                return self.fall()                   # 다른 창에 가려지면 떨어짐
            _, work = monitor_info(*self.center())
            if random.random() < 0.0008:
                if random.random() < 0.5:
                    self.say(random.choice(["으앗!", "미끄러워!"]), 40)
                return self.fall()
        elif kind == "floor":
            _, work = monitor_info(self.x, self.y - 5)
            if work[3] - self.y > self.sh / 2:      # 옆 모니터 바닥이 더 낮으면 뛰어내림
                return self.fall(self.dir * self.spd(), 0)
            self.y = work[3]
            # 옆에 모니터가 이어져 있으면 경계에서 멈추지 않고 건너감
            left_edge = -1e9 if self.floor_neighbor(work[0] - 5) else work[0] + self.corner
            right_edge = 1e9 if self.floor_neighbor(work[2] + 5) else work[2] - self.corner
            self.x = clamp(self.x, left_edge, right_edge)
        else:                                       # 벽 / 천장
            _, work = monitor_info(*self.center())
            L, T, R, B = work
            if kind == "lwall":
                self.x, self.y = L, clamp(self.y, T + self.corner, B - self.corner)
            elif kind == "rwall":
                self.x, self.y = R, clamp(self.y, T + self.corner, B - self.corner)
            else:
                self.ceil_cross = (self.ceil_neighbor(L - 5, T), self.ceil_neighbor(R + 5, T))
                lo = -1e9 if self.ceil_cross[0] else L + self.corner
                hi = 1e9 if self.ceil_cross[1] else R - self.corner
                self.x, self.y = clamp(self.x, lo, hi), T
            if random.random() < (0.0012 if kind == "ceil" else 0.0008):
                if random.random() < 0.5:
                    self.say(random.choice(["으앗!", "손 미끄러졌다!", "에잇!"]), 40)
                return self.fall()

        if self.battle:                     # 전투 중엔 위치·그림을 전투가 맡음
            return
        if self.chase:
            self.chase_update()
            if self.state != "ground":
                return
        elif self.called:
            self.call_update()
            if self.state != "ground":
                return
        elif self.ball:
            self.ball_update()

        self.act_ticks -= 1
        if self.act_ticks <= 0:
            self.choose()

        if self.act == "walk":
            if kind in CLIMB:
                self.climb_step(kind, work)
            elif kind in WSIDE:
                self.side_step(kind, hwnd, rect, work)
            else:
                nx = self.x + self.dir * self.spd()
                side_hit = self.climber and self.app.find_side(
                    self.x, self.y, nx, self.dir, hwnd if kind == "win" else None, self)
                if side_hit:                         # 앞에 창 옆면 -> 올라타기
                    h, sx, (l, t, r, b), sy = side_hit
                    self.attach("wl" if self.dir > 0 else "wr", sx, sy, h, t)
                elif nx < left_edge or nx > right_edge:
                    side = "lwall" if nx < left_edge else "rwall"
                    if kind == "win" and self.climber and self.can_descend(hwnd, rect, side):
                        # 창 윗면 끝에서 옆면으로 내려가기 (dir 그대로 = 아래로)
                        l, t, r, b = rect
                        self.attach("wr" if side == "rwall" else "wl",
                                    r if side == "rwall" else l, t + self.corner, hwnd, t)
                    elif kind == "win" and self.brave:
                        self.x = nx                   # 가장자리에서 뛰어내림
                    elif (kind == "floor" and self.climber and is_outer(
                            work[0] - 5 if side == "lwall" else work[2] + 5, self.y - 30)):
                        # 화면 모서리에서 벽으로 올라타기 (dir 그대로 = 위로)
                        self.attach(side, work[0] if side == "lwall" else work[2],
                                    work[3] - self.corner)
                    else:
                        self.dir *= -1
                else:
                    self.x = nx
            fast = self.chase or self.ball
            self.set_frame("walk1" if (self.t // (3 if fast else 6)) % 2 else "walk2")
            self.ambient_fx("walk")
        elif self.act == "sig" and kind in ("floor", "win"):
            self.sig_step(left_edge, right_edge)
        elif self.act == "sig":                           # 특기가 끊겼으면 정리
            self.end_sig()
        elif self.act == "siggo":
            if not self.start_sig():
                self.act, self.act_ticks = "idle", 30
        elif self.act == "sleep":
            self.set_frame("sleep",)
        elif self.act == "jump":
            self.act = "idle"
            self.set_frame("idle")
            self.jump()
        elif self.act == "happy":
            self.set_frame("happy")
        elif self.act == "trick" and kind in ("floor", "win") and self.trick_kind:
            self.ground_trick(left_edge, right_edge)
        elif self.act == "trick":                         # 곡예가 끊겼으면 정리
            self.trick_kind = None
            self.act, self.act_ticks = "idle", 30
        elif self.act == "trickgo":
            if not self.start_trick():
                self.act, self.act_ticks = "idle", 30
        elif self.act == "dizzy":                         # 실패: 거꾸로 처박혔다가 일어남
            if self.act_ticks > 30:
                self.show_rot("blink", ROT_STEPS // 2)
            else:
                self.set_frame("blink")
                if self.act_ticks == 30:
                    self.say(random.choice(["괜찮아!", "다시 해볼래!", "히잉..."]), 40)
        else:
            self.set_frame("blink" if self.t % 90 < 5 else "idle")
            self.ambient_fx("idle")
            if self.app.quiet():                          # 집중 중엔 혼잣말 안 함
                pass
            elif is_night() and random.random() < 0.002:
                self.say(random.choice(["늦었어요, 이제 자요~", "하암~ 졸려", "밤이 깊었네..."]))
            elif random.random() < 0.002:
                self.say(random.choice(self.lines))
        self.meet_friends()

    def floor_neighbor(self, x):
        """x 쪽에 이어진 모니터가 있고, 그 바닥이 너무 높지 않으면 건너갈 수 있음."""
        m = monitor_at(x, self.y - 30)
        return m is not None and m[1][3] >= self.y - self.sh / 2

    def ceil_neighbor(self, x, top):
        """x 쪽 모니터의 천장 높이가 같으면 천장을 타고 건너갈 수 있음."""
        m = monitor_at(x, top + 40)
        return m is not None and abs(m[1][1] - top) <= 4

    def can_descend(self, hwnd, rect, side):
        l, t, r, b = rect
        if b - t < self.corner * 3:
            return False
        idx = self.app.z_index.get(hwnd)
        sx = r - 3 if side == "rwall" else l + 3
        return idx is not None and not self.app.occluded_pt(idx, sx, t + self.corner)

    def side_step(self, kind, hwnd, rect, work):
        """창 옆면 오르내리기. 위에 닿으면 제목 표시줄 위로, 아래 끝이면 바닥/낙하."""
        l, t, r, b = rect
        vy = VEC[ORIENT_OF[kind]][1]
        ny = self.y + vy * self.dir * self.spd() * 0.75
        if ny < t + self.corner:                          # 꼭대기 -> 창 윗면
            mon, _ = monitor_info(self.x, t + 1)
            idx = self.app.z_index.get(hwnd)
            tx = l + self.corner if kind == "wl" else r - self.corner
            if t >= mon[1] + self.sh and idx is not None and not self.app.occluded(idx, tx, t):
                self.attach("win", tx, t, hwnd, l)
            else:
                self.dir *= -1                       # 위가 막혀 있으면 다시 내려감
        elif ny > min(b, work[3]) - self.corner:          # 아래 끝
            if b >= work[3] - self.corner:
                self.attach("floor", l - self.corner if kind == "wl" else r + self.corner, work[3])
            else:
                self.fall()                          # 창 아래는 허공 -> 뛰어내림
        else:
            self.y = ny

    def climb_step(self, kind, work):
        """벽/천장 이동. 끝에 닿으면 모서리를 돌아 다음 면으로."""
        L, T, R, B = work
        vx, vy = VEC[kind]
        sp = self.spd() * 0.75
        nx, ny = self.x + vx * self.dir * sp, self.y + vy * self.dir * sp
        if kind == "lwall":
            if ny < T + self.corner:
                self.attach("ceil", L + self.corner, T)
            elif ny > B - self.corner:
                self.attach("floor", L + self.corner, B)
            else:
                self.y = ny
        elif kind == "rwall":
            if ny < T + self.corner:
                self.attach("ceil", R - self.corner, T)
            elif ny > B - self.corner:
                self.attach("floor", R - self.corner, B)
            else:
                self.y = ny
        else:  # ceil
            if nx < L + self.corner or nx > R - self.corner:
                side = "lwall" if nx < L + self.corner else "rwall"
                wx = L if side == "lwall" else R
                if self.ceil_cross[0 if side == "lwall" else 1]:
                    self.x = nx                     # 옆 모니터 천장으로 건너감
                elif is_outer(wx + (-5 if side == "lwall" else 5), T + 40):
                    self.attach(side, wx, T + self.corner)
                else:
                    self.dir *= -1                  # 옆에 모니터가 더 있으면 돌아섬
            else:
                self.x = nx

    # ----- 곡예
    TRICK_NAMES = {"flip": "공중제비!", "backflip": "뒤로 공중제비!", "double": "공중 2회전!",
                   "spin": "빙글빙글~", "handstand": "물구나무서기!", "cartwheel": "옆돌기!"}

    def show_rot(self, frame, step):
        """frame을 step*22.5도 시계 방향으로 돌린 그림을 스프라이트 중심에 표시."""
        key = (frame, self.dir, step % ROT_STEPS)
        img = self.rot_cache.get(key)
        if img is None:
            src = self.pils[(frame, self.dir)]
            angle = -key[2] * 360 / ROT_STEPS
            if "image" in SPECIES[self.species]:      # 그림 캐릭터는 부드럽게
                pil = smooth_rotate(src, angle)
            else:                                      # 도트는 도트답게
                pil = src.rotate(angle, resample=Image.NEAREST, expand=True)
            img = self.rot_cache[key] = ImageTk.PhotoImage(pil, master=self.canvas)
        if self.shown != ("rot",) + key:
            if self.shown[0] != "rot":
                self.canvas.coords(self.sprite, self.cw / 2, self.ch - self.sh / 2)
                self.canvas.itemconfigure(self.sprite, anchor="center")
            self.canvas.itemconfigure(self.sprite, image=img)
            self.shown = ("rot",) + key

    def start_trick(self, kind=None):
        if (self.state != "ground" or self.orient() != "floor" or self.chase
                or self.act in ("sleep", "trick", "dizzy", "battle") or self.battle):
            return False
        kind = kind or random.choice(["flip", "flip", "backflip", "double",
                                      "spin", "handstand", "cartwheel"])
        self.trick_kind, self.trick_t = kind, 0
        self.say(self.TRICK_NAMES[kind], 45)
        self.act, self.act_ticks = "trick", 10**6
        if kind in ("flip", "backflip", "double"):
            vy = -17.0 if kind == "double" else -13.0
            sign = -1 if kind == "backflip" else 1        # 앞으로 / 뒤로 돌기
            self.trick_air = {"spins": 2 if kind == "double" else 1,
                              "T": 2 * abs(vy) / GRAVITY, "sign": sign}
            self.fall(self.dir * 1.5 * sign, vy)
        return True

    def air_trick(self):
        """공중제비: 체공 시간 동안 정해진 바퀴 수만큼 회전."""
        ta = self.trick_air
        self.trick_t += 1
        prog = min(1.0, self.trick_t / ta["T"])
        step = round(ROT_STEPS * ta["spins"] * prog) * ta["sign"] * self.dir
        self.show_rot("happy", step)

    def ground_trick(self, left_edge, right_edge):
        self.trick_t += 1
        t, k = self.trick_t, self.trick_kind
        if k == "spin":                                   # 제자리 빙글빙글
            if t % 4 == 0:
                self.dir *= -1
            self.set_frame("happy")
            if t >= 48:
                self.finish_trick(True)
        elif k == "handstand":                            # 물구나무 -> 버티기 -> 복귀
            half = ROT_STEPS // 2
            if t <= 8:
                step = round(half * t / 8)
            elif t <= 80:
                step = half + {1: 1, 3: -1}.get((t // 10) % 4, 0)   # 휘청휘청
            else:
                step = half + round(half * min(1, (t - 80) / 8))
            self.show_rot("idle", step * self.dir)
            if t >= 88:
                self.finish_trick(True)
        elif k == "cartwheel":                            # 앞으로 구르며 옆돌기
            self.show_rot("happy", round(ROT_STEPS * t / 32) * self.dir)
            nx = self.x + self.dir * 3.5
            if left_edge <= nx <= right_edge:
                self.x = nx
            if t >= 32:
                self.finish_trick(True)
        else:
            self.finish_trick(True)

    def finish_trick(self, success):
        self.trick_kind, self.trick_air = None, None
        self.shown = ("", "", "")                         # 다음 set_frame에서 원래 그림으로
        self.gain_exp(EXP["trick"] if success else EXP["trick_fail"])
        if success:
            self.act, self.act_ticks = "happy", 45
            self.set_frame("happy")
            self.say(random.choice(["짠!", "어때?", "10점 만점!", "완벽해!", "박수~!"]), 55)
            self.cheer()
        else:
            self.act, self.act_ticks = "dizzy", 60
            self.say(random.choice(["아야... 실패!", "으앗 머리 박았다", "어지러워~"]), 45)

    def cheer(self):
        """근처에서 보던 친구들이 박수."""
        sc = self.center()
        for o in self.app.pets:
            if (o is self or o.state != "ground" or o.orient() != "floor" or o.chase
                    or o.act not in ("idle", "walk", "happy")):
                continue
            oc = o.center()
            if abs(oc[0] - sc[0]) < 450 and abs(oc[1] - sc[1]) < 150:
                o.dir = 1 if sc[0] > oc[0] else -1
                o.act, o.act_ticks = "happy", 45
                o.say(random.choice(["짝짝짝!", "멋지다!", "우와~", "브라보!"]), 45)

    # ----- 특기 (캐릭터마다 다른 동작 + 효과)
    SIG_TICKS = {"dash": 40, "hop": 45, "spin": 32, "roll": 36, "shake": 36, "wiggle": 40,
                 "pulse": 40, "boing": 36, "float": 70, "bow": 40, "stretch": 40}

    def start_sig(self):
        if (self.state != "ground" or self.orient() != "floor" or self.chase or self.battle
                or self.act in ("sleep", "trick", "dizzy", "battle", "sig")):
            return False
        self.act, self.act_ticks, self.sig_t = "sig", 10**6, 0
        if not self.bubble and random.random() < 0.6:
            self.say(self.hello, 40)
        return True

    def end_sig(self):
        self.shown = ("", "", "")                         # 다음 set_frame 에서 원래 그림·위치로
        self.act, self.act_ticks = "happy", 20
        self.set_frame("happy")
        self.gain_exp(EXP["greet"])

    def sig_step(self, left_edge, right_edge):
        """특기 한 틱: 그림을 늘이고·돌리고·띄우고, 효과를 뿌림."""
        self.sig_t += 1
        t, m, h = self.sig_t, self.move, self.sh
        total = self.SIG_TICKS.get(m, 40)
        fwd = -self.dir                                   # 앞으로 숙이는 회전 방향
        sx = sy = 1.0
        ang = lift = dx = 0.0
        every = 4                                         # 효과를 몇 틱마다 뿌릴지
        if m == "dash":                                   # 움찔 -> 돌진 -> 끼익
            if t < 7:
                sx, sy, ang = 1.05, 0.95, -4 * fwd
            elif t < 28:
                ang = 7 * fwd
                nx = self.x + self.dir * 7
                if left_edge <= nx <= right_edge:
                    self.x = nx
                every = 2
            else:
                ang = -5 * fwd * (total - t) / (total - 28)
        elif m == "hop":                                  # 제자리 콩콩콩
            p = t % 15
            lift = math.sin(math.pi * p / 15) * h * 0.35
            if p < 2:
                sx, sy = 1.1, 0.88
            every = 15
        elif m == "spin":
            self.show_rot("happy", round(ROT_STEPS * t / total) * self.dir)
        elif m == "roll":                                 # 앞으로 데굴데굴
            self.show_rot("happy", round(ROT_STEPS * t / 18) * self.dir)
            nx = self.x + self.dir * 3.5
            if left_edge <= nx <= right_edge:
                self.x = nx
        elif m == "shake":                                # 부르르
            dx = 2 if t % 4 < 2 else -2
            ang = 2 if t % 4 < 2 else -2
            every = 3
        elif m == "wiggle":                               # 좌우로 흔들흔들 춤
            ang = 12 * math.sin(t * math.pi / 5)
            lift = abs(math.sin(t * math.pi / 5)) * h * 0.06
            every = 5
        elif m == "pulse":                                # 두근두근 커졌다 작아짐 (2번)
            sx = sy = 1 + 0.15 * abs(math.sin(t * math.pi / 20))
            every = 6
        elif m == "boing":                                # 띠용~ 용수철
            k = 0.24 * math.sin(t * math.pi / 6) * math.exp(-t / 16)
            sy, sx = 1 + k, 1 - k * 0.5
            every = 6
        elif m == "float":                                # 둥실 떠올랐다 내려옴
            lift = math.sin(math.pi * t / total) * h * 0.5
            ang = 6 * math.sin(t * math.pi / 12)
            every = 6
        elif m == "bow":                                  # 꾸벅 꾸벅
            ang = 18 * math.sin(math.pi * t / 20) ** 2 * fwd
            every = 10
        elif m == "stretch":                              # 쭈욱 늘어났다 돌아옴
            k = math.sin(math.pi * t / total)
            sy, sx = 1 + 0.3 * k, 1 - 0.08 * k
            every = 6
        if m not in ("spin", "roll"):
            self.show_xform(sx, sy, ang, lift, dx)
        if t % every == 1 or every == 1:
            self.spawn_fx(self.fx_kind, lift=lift)
        if t >= total:
            self.end_sig()

    def show_xform(self, sx, sy, ang, lift=0.0, dx=0.0):
        """원래 그림을 늘이고(sx, sy) 돌려서(ang, 반시계 +) 바닥에서 lift 만큼 띄워 표시."""
        key = (self.dir, round(sx * 50), round(sy * 50), round(ang / 2))
        img = self.xf_cache.get(key)
        if img is None:
            if len(self.xf_cache) > 240:
                self.xf_cache.clear()
            src = self.pils[("base", self.dir)]
            pic = "image" in SPECIES[self.species]
            w, h = src.size
            if key[1] != 50 or key[2] != 50:
                size = (max(1, round(w * key[1] / 50)), max(1, round(h * key[2] / 50)))
                src = hard_alpha(src.resize(size, Image.LANCZOS)) if pic else src.resize(size)
            if key[3]:
                src = (smooth_rotate(src, key[3] * 2) if pic
                       else src.rotate(key[3] * 2, resample=Image.NEAREST, expand=True))
            img = self.xf_cache[key] = ImageTk.PhotoImage(src, master=self.canvas)
        self.canvas.coords(self.sprite, self.cw / 2 + dx, self.ch - self.base_lift - lift)
        self.canvas.itemconfigure(self.sprite, image=img, anchor="s")
        self.shown = ("x", self.dir, "xf", key)

    def ambient_fx(self, when):
        """걷거나 서 있을 때 가끔 나오는 효과 (자동차 매연, 커피 김 등)."""
        rate = self.AMBIENT.get(self.fx_kind)
        if (not rate or rate[0] != when or self.orient() != "floor" or self.t % rate[1]
                or random.random() > rate[2]):
            return
        self.spawn_fx(self.fx_kind, small=True)

    # 효과: (걸을 때 walk / 서 있을 때 idle, 몇 틱마다, 확률)
    AMBIENT = {"smoke": ("walk", 12, 0.6), "dust": ("walk", 10, 0.3), "fire": ("walk", 6, 0.3),
               "steam": ("idle", 30, 0.5), "bubbles": ("idle", 25, 0.4), "notes": ("idle", 40, 0.3),
               "stars": ("idle", 30, 0.35), "sparkle": ("idle", 30, 0.25), "rain": ("idle", 8, 0.5),
               "leaves": ("idle", 50, 0.3), "petals": ("idle", 50, 0.3), "flakes": ("idle", 45, 0.3)}

    def spawn_fx(self, kind, lift=0.0, small=False):
        """효과 조각 뿌리기 (캔버스 좌표, 바닥에 선 그림 기준)."""
        if len(self.fx) > 28 or self.orient() != "floor":
            return
        imgs = self.app.fx_imgs
        cw, ch, sw, sh, d = self.cw / 2, self.ch - self.base_lift - lift, self.sw, self.sh, self.dir
        top, n = ch - sh + self.base_lift, (1 if small else random.randint(1, 2))
        R = random.uniform
        parts = []        # (그림, x, y, vx, vy, 수명, 중력, 흔들림, 깜빡임)
        for _ in range(n):
            if kind == "smoke":
                parts.append((imgs["smoke"][0], cw - d * sw * 0.48, ch - sh * 0.18, -d * R(0.5, 1.2),
                              -R(0.3, 0.8), 26, 0, 0, False))
            elif kind == "dust":
                s = random.choice((-1, 1))
                parts.append((imgs["dust"][0], cw + s * sw * R(0.2, 0.4), ch - 4, s * R(0.4, 1.1),
                              -R(0.2, 0.6), 18, 0, 0, False))
            elif kind == "fire":
                parts.append((imgs["flame"][0], cw - d * sw * 0.5, ch - sh * R(0.15, 0.35),
                              -d * R(1.5, 2.6), R(-0.3, 0.3), 10, 0, 0, False))
            elif kind == "steam":
                parts.append((imgs["steam"][0], cw + R(-0.2, 0.2) * sw, top + 4, R(-0.3, 0.3),
                              -R(0.6, 1.0), 34, 0, 0.5, False))
            elif kind == "notes":
                parts.append((random.choice(imgs["note"]), cw + d * sw * R(0.2, 0.45), top + 10,
                              R(-0.4, 0.4), -1.0, 40, 0, 0.6, False))
            elif kind in ("sparkle", "stars", "zap"):
                img = {"sparkle": random.choice(imgs["spark"]), "stars": imgs["star"][0],
                       "zap": imgs["bolt"][0]}[kind]
                parts.append((img, cw + R(-0.6, 0.6) * sw, top + R(-0.1, 0.7) * sh, 0,
                              -0.3 if kind == "stars" else 0, 8 if kind == "zap" else 18, 0, 0, True))
            elif kind == "bubbles":
                parts.append((imgs["bubble"][0], cw + R(-0.4, 0.4) * sw, ch - sh * R(0.2, 0.6), 0,
                              -R(0.7, 1.1), 40, 0, 0.6, False))
            elif kind == "drops":
                parts.append((imgs["drop"][0], cw + R(-0.25, 0.25) * sw, ch - sh * 0.6, R(-0.4, 0.4),
                              0.4, 20, 0.15, 0, False))
            elif kind == "rain":
                parts.append((imgs["drop"][0], cw + R(-0.35, 0.35) * sw, ch - sh * 0.35, 0, 1.5,
                              12, 0.2, 0, False))
            elif kind in ("leaves", "petals", "flakes"):
                img = random.choice(imgs[{"leaves": "leaf", "petals": "petal", "flakes": "flake"}[kind]])
                parts.append((img, cw + R(-0.55, 0.55) * sw, top - 6, R(-0.5, 0.5), 0.6, 45, 0, 0.8,
                              False))
            elif kind == "confetti":
                parts.append((random.choice(imgs["confetti"]), cw + R(-0.2, 0.2) * sw, top + 6,
                              R(-2.2, 2.2), -R(2.0, 3.5), 40, 0.22, 0, False))
            elif kind == "hearts":
                parts.append((imgs["heart"][0], cw + R(-0.4, 0.4) * sw, top + 4, R(-0.3, 0.3), -1.2,
                              36, 0, 0.5, False))
            elif kind == "siren":                         # 빨강·파랑 경광등 번갈아
                red, blue = imgs["siren"]
                a, b = (red, blue) if (self.t // 6) % 2 else (blue, red)
                parts.append((a, cw - sw * 0.18, top - 4, 0, 0, 6, 0, 0, False))
                parts.append((b, cw + sw * 0.18, top - 4, 0, 0, 6, 0, 0, False))
                break
        for img, x, y, vx, vy, life, g, sway, blink in parts:
            item = self.canvas.create_image(x, y, image=img)
            self.fx.append([item, x, y, vx, vy, life, g, sway, blink, random.uniform(0, 6)])

    def update_fx(self):
        for p in self.fx[:]:
            item, x, y, vx, vy, life, g, sway, blink, ph = p
            life -= 1
            if life <= 0:
                self.canvas.delete(item)
                self.fx.remove(p)
                continue
            vy += g
            x += vx + (math.sin(life / 4 + ph) * sway if sway else 0)
            y += vy
            p[1], p[2], p[4], p[5] = x, y, vy, life
            self.canvas.coords(item, x, y)
            if blink:
                self.canvas.itemconfigure(item, state="hidden" if life % 4 < 2 else "normal")

    def clear_fx(self):
        for p in self.fx:
            self.canvas.delete(p[0])
        self.fx = []

    def add_hearts(self):
        half = min(self.cw / 2 - 10, self.bubble_w / 2 + 12) if self.bubble else 40
        for dx, delay in ((-half, 0), (half, 8), (-half + 8, 16)):   # 말풍선 양옆으로
            item = self.canvas.create_image(self.cw / 2 + dx, self.ch - self.sh + 6, anchor="s",
                                            image=self.app.heart_img,
                                            state="hidden" if delay else "normal")
            self.hearts.append([item, 36 + delay, delay])

    def update_hearts(self):
        for h in self.hearts[:]:
            item, ticks, delay = h
            if delay > 0:
                h[2] -= 1
                if h[2] == 0:
                    self.canvas.itemconfigure(item, state="normal")
                continue
            self.canvas.move(item, 0, -1.5)
            h[1] -= 1
            if h[1] <= delay:
                self.canvas.delete(item)
                self.hearts.remove(h)

    # ----- 공놀이
    def start_ball(self, ball):
        if self.act == "sleep":
            self.clear_bubble()
        self.ball, self.ball_ticks = ball, random.randint(300, 700)
        self.act, self.act_ticks = "walk", 10**6
        self.climber, self.brave = True, False
        if random.random() < 0.6:
            self.say(random.choice(["공이다!", "내 공이야!", "같이 놀자!"]), 40)

    def stop_ball(self):
        self.ball = None
        if self.act == "walk":
            self.act, self.act_ticks = "idle", random.randint(20, 50)

    def ball_update(self):
        b = self.ball
        self.ball_ticks -= 1
        if b not in self.app.balls or b.hidden or self.ball_ticks <= 0:
            return self.stop_ball()
        if self.act in ("idle", "jump"):        # 잠깐 멈췄으면 다시 공 쫓기
            self.act, self.act_ticks = "walk", 10**6
        elif self.act != "walk":                # 곡예·잠 등 다른 일을 시작했으면 그만
            if self.act != "happy":
                self.ball = None
            return
        if self.kick_cool > 0:
            self.kick_cool -= 1
        sc = self.center()
        vx, vy = VEC[self.orient()]
        proj = (b.x - sc[0]) * vx + (b.y - sc[1]) * vy
        if abs(proj) > 6:
            self.dir = 1 if proj > 0 else -1
        dx, dy = b.x - sc[0], b.y - sc[1]
        dist = (dx * dx + dy * dy) ** 0.5
        if dist < self.sw / 2 + BALL_R + 4 and self.kick_cool == 0 and b.state != "drag":
            n = dist or 1
            power = random.uniform(5, 9)
            b.kick(dx / n * power + self.dir * 2, min(-3.0, dy / n * power - random.uniform(3, 7)))
            self.kick_cool = 25
            self.gain_exp(3)
            if random.random() < 0.35:
                self.say(random.choice(["뻥!", "슛~!", "받아라!"]), 30)

    # ----- 술래잡기
    def spd(self):
        if self.chase_role == "it" and self.chase:     # 느린 동물도 결국 따라잡게
            return max(self.speed, self.chase.speed) * 1.8
        if self.chase_role == "run":
            return self.speed * 1.3
        if self.ball:
            return self.speed * 1.7
        return self.speed * (1.8 if self.called else 1.0)      # 불려 가는 중이면 서둘러

    def start_chase(self, other, role, game):
        self.chase, self.chase_role, self.game = other, role, game
        self.chase_wait = 30 if role == "it" else 0     # 술래는 잠깐 세고 출발
        if self.act == "sleep":
            self.clear_bubble()
        self.act, self.act_ticks = ("idle" if self.chase_wait else "walk"), 10**6
        self.climber, self.brave = True, False          # 벽/창도 타고 도망·추격
        self.say("잡아라~!" if role == "it" else random.choice(["으악 도망가!", "못 잡지롱~"]), 45)

    def end_chase(self, msg=None):
        self.chase = self.chase_role = self.game = None
        self.act, self.act_ticks = "happy", 50
        if msg:
            self.say(msg, 70)
            self.gain_exp(EXP["game"])

    def chase_update(self):
        o, game = self.chase, self.game
        if o not in self.app.pets or o.chase is not self:
            return self.end_chase()
        if self.chase_role == "it":
            game["ticks"] -= 1
            if game["ticks"] <= 0:
                o.end_chase(random.choice(["헥헥... 재밌었다!", "휴~ 살았다"]))
                return self.end_chase(random.choice(["헥헥... 힘들어", "다음에 잡을 거야!"]))
        if self.chase_wait > 0:                         # 제자리에서 열 세기
            self.chase_wait -= 1
            self.act = "idle"
            return
        self.act, self.act_ticks = "walk", 10**6
        # 상대 쪽(도망이면 반대쪽)으로 방향 잡기: 지금 면의 이동축에 투영
        sc, oc = self.center(), o.center()
        vx, vy = VEC[self.orient()]
        proj = (oc[0] - sc[0]) * vx + (oc[1] - sc[1]) * vy
        if abs(proj) > 8:
            toward = 1 if proj > 0 else -1
            self.dir = toward if self.chase_role == "it" else -toward
        dist = abs(oc[0] - sc[0]) + abs(oc[1] - sc[1])
        if self.chase_role == "it" and dist < self.sw * 0.8 and o.state != "drag":
            self.tag(o, game)

    def tag(self, o, game):
        self.gain_exp(EXP["tag"])
        game["tags"] -= 1
        if game["tags"] <= 0:
            o.end_chase(random.choice(["으앙 잡혔다!", "다음엔 안 질 거야!"]))
            return self.end_chase(random.choice(["잡았다! 내가 이겼다!", "에헴, 잡았다!"]))
        self.say("잡았다!", 40)
        self.chase_role, o.chase_role = "run", "it"
        o.chase_wait = 45                               # 새 술래는 잠깐 멈췄다 출발
        o.say(random.choice(["앗! 이번엔 내가 술래!", "으앙~ 거기 서!"]), 45)
        self.dir = -self.dir

    def meet_friends(self):
        """같은 면에서 친구와 마주치면 인사."""
        if self.greet_cool > 0:
            self.greet_cool -= 1
            return
        busy = ("sleep", "trick", "trickgo", "dizzy", "battle")
        if self.act in busy or self.chase or self.ball or self.called or self.app.quiet():
            return
        sc = self.center()
        for o in self.app.pets:
            if (o is self or o.state != "ground" or o.ground != self.ground
                    or o.act in busy or o.chase or o.ball or o.called):
                continue
            oc = o.center()
            if abs(oc[0] - sc[0]) + abs(oc[1] - sc[1]) < self.sw * 0.9:
                # 가끔은 인사 대신 한판 승부
                if random.random() < 0.45 and self.app.can_battle(self, o):
                    self.app.start_battle(self, o)
                    return
                self.greet_cool = o.greet_cool = random.randint(250, 500)
                for p, q in ((self, o), (o, self)):
                    pc, qc = p.center(), q.center()
                    vx, vy = VEC[p.orient()]
                    p.dir = 1 if (qc[0] - pc[0]) * vx + (qc[1] - pc[1]) * vy > 0 else -1
                    p.act, p.act_ticks = "happy", 45
                    p.gain_exp(EXP["greet"])
                    p.say(p.hello, 45)
                return

    # ----- 마우스
    def on_press(self, e):
        self.pressed = True
        self.prev_state = self.state
        self.press = (e.x_root, e.y_root)
        self.off = (self.x - e.x_root, self.y - e.y_root)
        self.moved = False
        self.drag_v = [0.0, 0.0]
        self.state = "drag"

    def on_drag(self, e):
        if not getattr(self, "pressed", False):     # 다른 곳에서 누른 채 들어온 경우
            return
        if not self.moved and abs(e.x_root - self.press[0]) + abs(e.y_root - self.press[1]) < 6:
            return
        if not self.moved:
            self.moved = True
            self.ball = self.called = None
            if self.battle:                               # 싸우다 들어 올리면 전투 중단
                self.battle.cancel("앗, 어디 가!")
            if self.trick_kind or self.trick_air or self.act in ("trick", "dizzy"):
                self.trick_kind = self.trick_air = None
                self.act = "idle"
            if self.orient() != "floor":          # 벽에서 떼어내면 똑바로
                cx, cy = self.center()
                self.x, self.y = cx, cy + self.sh / 2
                self.off = (self.x - self.press[0], self.y - self.press[1])
            self.ground = None
            self.say(random.choice(["으앗!", "놔줘~", "높다!"]), 40)
            if self.act == "sleep":
                self.act = "idle"
        nx, ny = e.x_root + self.off[0], e.y_root + self.off[1]
        self.drag_v = [0.6 * self.drag_v[0] + 0.4 * (nx - self.x),
                       0.6 * self.drag_v[1] + 0.4 * (ny - self.y)]
        if abs(nx - self.x) > 1:
            self.dir = 1 if nx > self.x else -1
        self.x, self.y = nx, ny
        self.place()

    def on_release(self, e):
        if not getattr(self, "pressed", False):     # 누른 기록 없이 뗀 경우는 무시
            return
        self.pressed = False
        if self.moved:
            vx = max(-18, min(18, self.drag_v[0]))
            vy = max(-20, min(20, self.drag_v[1]))
            self.fall(vx, vy)
            self.sticky = random.random() < 0.8     # 벽에 던지면 대부분 달라붙음
            return
        self.state = self.prev_state
        if self.act == "sleep":
            self.away_sleep = False
            self.act, self.act_ticks = "idle", 60
            self.say("깜짝이야!", 50)
        self.app.open_chat(self)                        # 클릭 = 대화 창

    def on_menu(self, e):
        m = tk.Menu(self.win, tearoff=0)
        m.add_command(label=self.status_text(), state="disabled")
        m.add_command(label=f"맡은 일: {self.app.role_label(self)}", state="disabled")
        m.add_separator()
        m.add_command(label="대화하기", command=lambda: self.app.open_chat(self))
        roles = tk.Menu(m, tearoff=0)
        for r in (bot.SUPER, *bot.ROLES):
            mark = "✓ " if self.role == r else "    "
            roles.add_command(label=mark + self.app.role_name(r),
                              command=lambda r=r: self.app.give_role(self, r))
        m.add_cascade(label="맡은 일 바꾸기", menu=roles)
        m.add_command(label="점프!", command=self.jump)
        m.add_command(label="곡예 보여줘!", command=self.show_off)
        m.add_command(label="특기 보여줘!", command=self.show_sig)
        m.add_command(label="잠자기", command=self.go_sleep)
        m.add_command(label="말 걸기", command=lambda: self.say(random.choice(self.lines)))
        m.add_command(label="술래잡기 하자!", command=lambda: self.app.start_chase(self))
        m.add_command(label="한판 붙자!", command=lambda: self.app.start_battle_any(self))
        m.add_separator()
        if self.app.pomo_phase is None:
            m.add_command(label=f"뽀모도로 시작 ({self.app.settings['pomo_focus']}분 집중)",
                          command=lambda: self.app.pomo_start(self))
        else:
            m.add_command(label=self.app.pomo_status(), state="disabled")
            m.add_command(label="계속" if self.app.pomo_paused is not None else "일시정지",
                          command=self.app.pomo_toggle_pause)
            m.add_command(label="뽀모도로 중지", command=self.app.pomo_stop)
        m.add_command(label="할 일 알림 추가...", command=self.app.open_reminder_form)
        m.add_command(label="빠른 메모...", command=lambda: self.app.open_window("memo"))
        m.add_command(label="오늘 일정...", command=lambda: self.app.open_window("timebox"))
        m.add_command(label="습관 체크...", command=lambda: self.app.open_window("habits"))
        if self.app.memos.items:
            m.add_command(label=f"메모 목록 ({len(self.app.memos.items)}개)",
                          command=lambda: self.app.open_window("memos"))
        progs = tk.Menu(m, tearoff=0)
        for it in self.app.programs.items:
            progs.add_command(label=it["name"], command=lambda it=it: self.app.run_program(it, tell=True))
        if self.app.programs.items:
            progs.add_separator()
        progs.add_command(label="프로그램 등록·편집...", command=lambda: self.app.open_window("programs"))
        m.add_cascade(label="프로그램 실행", menu=progs)
        caps = tk.Menu(m, tearoff=0)
        caps.add_command(label="영역 선택 캡처", command=self.app.start_capture)
        caps.add_command(label="전체 화면 캡처", command=lambda: self.app.start_capture(full=True))
        caps.add_command(label="캡처 목록 · PDF · 텍스트 추출...", command=lambda: self.app.open_window("captures"))
        m.add_cascade(label="화면 캡처", menu=caps)
        phr = tk.Menu(m, tearoff=0)
        for k, (name, _, _) in ph.KINDS.items():
            phr.add_command(label=f"{name} 보여줘", command=lambda k=k: self.app.phrase_now(k, pet=self))
        phr.add_command(label="등록·편집...", command=lambda: self.app.open_window("phrases"))
        m.add_cascade(label="명언 · 영어 회화 · 책 제목", menu=phr)
        care = tk.Menu(m, tearoff=0)
        care.add_command(label="물 마셨어 (+1잔)", command=lambda: self.app.record_health("water", 1, self))
        care.add_command(label="스트레칭 했어 (+1번)", command=lambda: self.app.record_health("stretch", 1, self))
        care.add_command(label=self.app.health_status(), state="disabled")
        care.add_separator()
        for secs, label in ((60, "1분"), (180, "3분 (라면)"), (300, "5분"), (600, "10분"), (1800, "30분")):
            care.add_command(label=f"타이머 {label}",
                             command=lambda s=secs, l=label: self.say(self.app.start_timer(s, l.split()[-1].strip("()") if "라면" in l else "타이머", prefer=self), 70))
        if self.app.timers:
            care.add_command(label="타이머 모두 취소", command=lambda: self.say(self.app.cancel_timer("모두"), 60))
        m.add_cascade(label="물 · 스트레칭 · 타이머", menu=care)
        m.add_command(label=f"할 일 목록... ({len(self.app.todos.pending())}개 남음)",
                      command=lambda: self.app.open_window("todo"))
        m.add_separator()
        sub = tk.Menu(m, tearoff=0)
        sub.add_command(label="아무나", command=self.app.add_pet)
        for name in self.app.char_list():
            sub.add_command(label=char_label(name), command=lambda n=name: self.app.add_pet(n))
        m.add_cascade(label="친구 추가", menu=sub)
        if IMAGE_CHARS:
            sub2 = tk.Menu(m, tearoff=0)
            for name in self.app.char_list():
                if name != self.species:
                    sub2.add_command(label=char_label(name),
                                     command=lambda n=name: self.app.change_char(self, n))
            m.add_cascade(label="다른 캐릭터로 바꾸기", menu=sub2)
        if len(CHAR_GROUPS) > 1:
            sub3 = tk.Menu(m, tearoff=0)
            for gid, label in self.app.group_choices():
                mark = "✓ " if self.app.settings["char_group"] == gid else "    "
                sub3.add_command(label=mark + label, command=lambda g=gid: self.app.set_group(g))
            m.add_cascade(label="캐릭터 그룹", menu=sub3)
        m.add_command(label="이 친구 쉬게 하기", command=lambda: self.app.remove_pet(self))
        m.add_command(label="모두 종료", command=self.app.quit)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def show_sig(self):
        if not self.start_sig():
            if self.state == "ground" and self.orient() != "floor":
                self.say("여기선 못 해~", 40)
            elif self.act != "sig":
                self.say("지금은 바빠!", 40)

    def show_off(self):
        if not self.start_trick():
            if self.state == "ground" and self.orient() != "floor":
                self.say("여기선 못 해~", 40)
            elif self.act in ("trick", "dizzy"):
                pass
            else:
                self.say("지금은 바빠!", 40)

    def go_sleep(self):
        if self.chase:
            self.chase.end_chase()
            self.end_chase()
        if self.state == "ground":
            self.act, self.act_ticks = "sleep", 400
            self.say("Zzz...", 400)


# ---------------------------------------------------------------- 공 -------
BALL_S = 3
BALL_GRID = ["..KKKK..",
             ".KRRwwK.",
             "KRRRwwwK",
             "KRRRwwwK",
             "KYYYBBBK",
             "KYYYBBBK",
             ".KYYBBK.",
             "..KKKK.."]
BALL_PAL = {"K": "#3a2a20", "R": "#e53935", "w": "#ffffff", "Y": "#ffd54f", "B": "#1e88e5"}
BALL_R = len(BALL_GRID) * BALL_S // 2


class Ball:
    """던지면 튕기고 굴러가는 공. 펫들이 쫓아가서 참."""

    def __init__(self, app, x, y, vx=0.0, vy=0.0):
        self.app = app
        self.x, self.y, self.vx, self.vy = x, y, vx, vy      # x, y = 공 중심
        self.state = "air"
        self.roll = 0.0
        self.hidden = False
        size = BALL_R * 2
        # 굴러가는 느낌: 90도씩 돌린 그림 4장 (시계 방향 순서)
        self.imgs = [grid_image(orient_grid(BALL_GRID, o), BALL_PAL, BALL_S)
                     for o in ("floor", "lwall", "ceil", "rwall")]
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", KEY)
        self.win.configure(bg=KEY)
        self.canvas = tk.Canvas(self.win, width=size, height=size, bg=KEY,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self.item = self.canvas.create_image(0, 0, anchor="nw", image=self.imgs[0])
        self.frame = 0
        self.last_geo = None
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", lambda e: app.remove_ball(self))
        self.place()
        self.win.update_idletasks()
        self.hwnd = user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
        ex = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)

    def place(self):
        geo = (int(self.x - BALL_R), int(self.y - BALL_R))
        if geo != self.last_geo:
            self.win.geometry(f"{BALL_R * 2}x{BALL_R * 2}+{geo[0]}+{geo[1]}")
            self.last_geo = geo

    def set_visible(self, on):
        self.hidden = not on
        if on:
            self.win.deiconify()
            self.last_geo = None
            self.place()
        else:
            self.win.withdraw()

    def kick(self, vx, vy):
        self.vx, self.vy, self.state = vx, vy, "air"

    def update(self):
        if self.state == "drag":
            return
        self.vy = min(self.vy + GRAVITY, 24)
        nx, ny = self.x + self.vx, self.y + self.vy
        _, (L, T, R, B) = monitor_info(nx, ny)
        # 화면 바깥 벽·천장에 튕김 (모니터끼리 이어진 쪽은 통과)
        if nx - BALL_R < L and is_outer(L - 5, ny):
            nx, self.vx = L + BALL_R, abs(self.vx) * 0.7
        elif nx + BALL_R > R and is_outer(R + 5, ny):
            nx, self.vx = R - BALL_R, -abs(self.vx) * 0.7
        if ny - BALL_R < T and is_outer(nx, T - 5):
            ny, self.vy = T + BALL_R, abs(self.vy) * 0.5
        if self.vy > 0:                                       # 바닥·창 윗면에 튕김
            hit = self.app.find_landing(nx, self.y + BALL_R, ny + BALL_R)
            if hit:
                ny = hit[2] - BALL_R
                if self.vy > 3:
                    self.vy = -self.vy * 0.55
                    self.vx *= 0.85
                else:
                    self.vy = 0.0
                    self.vx *= 0.96                           # 굴러가며 서서히 멈춤
                    if abs(self.vx) < 0.05:
                        self.vx = 0.0
        self.x, self.y = nx, ny
        self.roll += self.vx / BALL_R
        frame = int(self.roll / 1.5708) % 4
        if frame != self.frame:
            self.frame = frame
            self.canvas.itemconfigure(self.item, image=self.imgs[frame])
        self.place()

    # ----- 마우스: 끌어서 던지기 / 클릭하면 통통
    def on_press(self, e):
        self.pressed = True
        self.state = "drag"
        self.press = (e.x_root, e.y_root)
        self.off = (self.x - e.x_root, self.y - e.y_root)
        self.drag_v = [0.0, 0.0]
        self.moved = False

    def on_drag(self, e):
        if not getattr(self, "pressed", False):
            return
        if abs(e.x_root - self.press[0]) + abs(e.y_root - self.press[1]) >= 4:
            self.moved = True
        nx, ny = e.x_root + self.off[0], e.y_root + self.off[1]
        self.drag_v = [0.6 * self.drag_v[0] + 0.4 * (nx - self.x),
                       0.6 * self.drag_v[1] + 0.4 * (ny - self.y)]
        self.x, self.y = nx, ny
        self.place()

    def on_release(self, e):
        if not getattr(self, "pressed", False):
            return
        self.pressed = False
        if self.moved:
            self.kick(clamp(self.drag_v[0], -22, 22), clamp(self.drag_v[1], -24, 24))
        else:
            self.kick(random.uniform(-4, 4), -11)
        self.app.call_ball_friends(self)


# ---------------------------------------------------------------- 전투 -----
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
BATTLE_CRY = ["한판 붙자!", "덤벼!", "승부다!", "각오해!"]
BATTLE_REPLY = ["좋아, 덤벼!", "질 수 없지!", "받아 주지!", "후회할걸?"]
ATTACK_NAMES = {"headbutt": "박치기!", "jump": "점프 공격!", "spin": "회전 공격!"}


class Battle:
    """두 친구의 한판 승부. 다가가기 -> 준비 -> 번갈아 공격(물러섰다 돌진 -> 타격 ->
    맞은 쪽이 튕겨 나감) -> HP 0이면 끝. 창 위에서 밀려 떨어지면 장외패."""

    def __init__(self, app, a, b):
        self.app, self.a, self.b = app, a, b
        self.ground = a.ground
        self.phase, self.t = "approach", 0
        self.hp = {a: 100, b: 100}
        self.turn = random.choice((a, b))
        self.kind = None
        self.fx = []                       # [펫, 아이템, 남은 틱]
        self.bars = {}                     # 펫: (배경, 채움)
        self.shown_bars = False
        for p in (a, b):
            p.battle, p.ball, p.y_off = self, None, 0
            if p.act == "sleep":
                p.clear_bubble()
            p.act, p.act_ticks = "battle", 10**6
        a.say(random.choice(BATTLE_CRY), 50)
        b.say(random.choice(BATTLE_REPLY), 50)

    def other(self, p):
        return self.b if p is self.a else self.a

    def gap(self):
        return (self.a.sw + self.b.sw) / 2 - 6

    def valid(self):
        return all(p in self.app.pets and p.state == "ground" and p.ground == self.ground
                   and not p.auto_hidden and p.orient() == "floor" for p in (self.a, self.b))

    # ----- 화면 효과
    def draw_bars(self):
        for p in (self.a, self.b):
            c = p.canvas
            x0, y = p.cw / 2 - 24, p.ch - p.sh - 8
            if p not in self.bars:
                self.bars[p] = (c.create_rectangle(x0, y, x0 + 48, y + 7, fill="#3a2a20", outline=""),
                                c.create_rectangle(x0 + 1, y + 1, x0 + 47, y + 6, fill="#4caf50",
                                                   outline=""))
            hp = max(0, self.hp[p])
            color = "#4caf50" if hp > 50 else "#ffb300" if hp > 25 else "#e53935"
            c.coords(self.bars[p][1], x0 + 1, y + 1, x0 + 1 + 46 * hp / 100, y + 6)
            c.itemconfigure(self.bars[p][1], fill=color)

    def hit_fx(self, df, toward, big):
        c = df.canvas
        x = df.cw / 2 - toward * df.sw / 2           # 맞은 쪽 몸의 공격받은 옆구리
        y = df.ch - df.sh * 0.55
        img = self.app.star_imgs[1 if big else 0]
        self.fx.append([df, c.create_image(x, y, image=img), 10])

    def clear_fx(self):
        for p, item, _ in self.fx:
            try:
                p.canvas.delete(item)
            except tk.TclError:
                pass
        self.fx = []
        for p, items in self.bars.items():
            for item in items:
                try:
                    p.canvas.delete(item)
                except tk.TclError:
                    pass
        self.bars = {}

    # ----- 매 틱
    def update(self):
        """False를 돌려주면 끝."""
        self.t += 1
        for f in list(self.fx):
            f[2] -= 1
            if f[2] == 5:
                f[0].canvas.itemconfigure(f[1], image=self.app.star_imgs[0])
            if f[2] <= 0:
                f[0].canvas.delete(f[1])
                self.fx.remove(f)
        if not self.valid():
            fell = [p for p in (self.a, self.b) if p in self.app.pets and p.state != "ground"]
            stay = [p for p in (self.a, self.b) if p in self.app.pets and p.state == "ground"]
            if len(fell) == 1 and len(stay) == 1 and self.phase == "attack":
                self.finish(stay[0], fell[0], ringout=True)
            else:
                self.cancel()
            return False
        a, b = self.a, self.b
        a.dir = 1 if b.x > a.x else -1
        b.dir = -a.dir
        if self.phase == "approach":
            d = abs(b.x - a.x)
            if d > self.gap() + 2:
                step = min(3.0, (d - self.gap()) / 2)
                a.x += a.dir * step
                b.x += b.dir * step
                for p in (a, b):
                    p.set_frame("walk1" if (p.t // 4) % 2 else "walk2")
            else:
                self.phase, self.t = "ready", 0
            if self.t > 400:
                self.cancel()
                return False
        elif self.phase == "ready":
            for p in (a, b):
                p.set_frame("idle")
            if not self.shown_bars:
                self.draw_bars()
                self.shown_bars = True
            if self.t >= (24 if self.kind is None else 8):
                self.phase, self.t = "attack", 0
                self.kind = random.choice(list(ATTACK_NAMES))
        elif self.phase == "attack":
            return self.attack_step()
        return True

    def attack_step(self):
        atk, df = self.turn, self.other(self.turn)
        d, t = atk.dir, self.t
        if t == 1:
            self.ax0, self.dx0 = atk.x, df.x
            if random.random() < 0.4:
                atk.say(ATTACK_NAMES[self.kind], 30)
        if t <= 6:                                   # 살짝 물러서며 힘 모으기
            atk.x = self.ax0 - d * t
            atk.set_frame("happy")
        elif t <= 12:                                # 돌진
            p = (t - 6) / 6
            atk.x = self.ax0 - 6 * d + d * 18 * p
            if self.kind == "spin":
                atk.show_rot("happy", round(ROT_STEPS * p) * d)
            else:
                atk.set_frame("fall")
            if self.kind == "jump":
                atk.y_off = -round(math.sin(math.pi * p) * 26)
            if t == 12:
                self.impact(atk, df)
        elif t <= 24:                                # 맞은 쪽은 튕겨 나가고, 때린 쪽은 제자리로
            q = (t - 12) / 12
            df.x = self.dx0 + d * 16 * (1 - (1 - q) ** 2)
            df.y_off = -round(math.sin(math.pi * q) * 10)
            df.set_frame("fall")
            atk.x = self.ax0 + d * 12 * (1 - q)
            atk.y_off = 0
            atk.set_frame("idle")
        elif t == 25:
            df.y_off = 0
            df.set_frame("idle")
            if self.hp[df] <= 0:
                self.finish(atk, df)
                return False
        elif t >= 34:                                # 차례 바꾸고 다시 붙기
            self.turn = df
            self.kind = random.choice(list(ATTACK_NAMES))
            self.phase, self.t = "approach", 0
        return True

    def impact(self, atk, df):
        level_k = clamp(1 + 0.04 * (atk.level - df.level), 0.6, 1.6)
        dmg = random.randint(18, 34) * level_k + (4 if self.kind == "spin" else 0)
        crit = random.random() < 0.12
        if crit:
            dmg *= 1.5
        self.hp[df] -= round(dmg)
        self.hit_fx(df, atk.dir, big=True)
        self.draw_bars()
        if crit:
            atk.say("크리티컬!", 30)
        elif random.random() < 0.35:
            df.say(random.choice(["아야!", "윽!", "꺅!", "아얏!"]), 25)

    def cleanup(self):
        self.clear_fx()
        for p in (self.a, self.b):
            p.battle, p.y_off = None, 0
            p.battle_cool = random.randint(900, 1600)       # 30~50초는 다시 안 싸움
            p.greet_cool = max(p.greet_cool, 300)
            if p.act == "battle":
                p.act, p.act_ticks = "idle", 30
            p.shown = ("", "", "")
            if p in self.app.pets:
                p.set_frame("idle")
        if self in self.app.battles:
            self.app.battles.remove(self)

    def finish(self, winner, loser, ringout=False):
        self.cleanup()
        winner.gain_exp(10)
        loser.gain_exp(4)
        if winner.state == "ground":
            winner.start_trick(random.choice(["flip", "spin", "double"]))
            winner.say("장외 승리!" if ringout else random.choice(["이겼다!", "내가 최고야!", "브이~"]), 70)
        if ringout:
            loser.say("으악, 떨어졌다!", 50)
        elif loser.state == "ground":
            loser.act, loser.act_ticks = "dizzy", 60
            loser.say(random.choice(["졌다…", "다음엔 이길 거야!", "어지러워~"]), 60)
        self.app.stats.add("battles")

    def cancel(self, msg=None):
        self.cleanup()
        if msg:
            other = self.a if self.a.state == "ground" and self.a.battle is None else self.b
            other.say(msg, 40)


# ---------------------------------------------------------------- 눈 -------
WS_EX_TRANSPARENT, WS_EX_LAYERED = 0x20, 0x80000


class SnowLayer:
    """모니터 하나를 덮는 투명 창(클릭 통과)에 내리는 눈.
    성능 메모: Tk 캔버스는 움직인 아이템들을 '한 사각형으로 묶어' 다시 그려서, 눈송이가
    화면 곳곳에 있으면 매번 모니터 전체를 다시 그림(4K에서 프레임당 ~40ms).
    눈송이 하나 옮길 때마다 바로 그리게 하면 그 작은 영역만 다시 그려서 훨씬 가벼움."""

    def __init__(self, app, rect):
        self.rect = rect
        L, T, R, B = rect
        self.w, self.h = R - L, B - T
        self.hidden = False
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", KEY)
        self.win.configure(bg=KEY)
        self.win.geometry(f"{self.w}x{self.h}+{L}+{T}")
        self.wins = [self.win]
        self.canvas = tk.Canvas(self.win, width=self.w, height=self.h, bg=KEY,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self.flakes = []        # [아이템, x, y, 낙하 속도, 흔들림 위상, 크기]
        scale = max(1, round(self.h / 1080))
        for _ in range(max(8, self.w * self.h // 350000)):
            s = random.choice((4, 5, 5, 6, 7)) * scale
            x, y = random.uniform(0, self.w), random.uniform(0, self.h)
            item = self.canvas.create_rectangle(x, y, x + s, y + s, fill="#ffffff",
                                                outline="#a9c1d9")
            self.flakes.append([item, x, y, random.uniform(0.5, 1.2) * scale * s / 5,
                                random.uniform(0, 6.28), s])
        self.win.update_idletasks()
        hwnd = user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
                              | WS_EX_TRANSPARENT | WS_EX_LAYERED)

    def update(self, steps):
        """steps 틱만큼 한 번에 진행 (모니터들을 번갈아 갱신하므로)."""
        if self.hidden:
            return
        c = self.canvas
        for f in self.flakes:
            f[2] += f[3] * steps
            f[4] += 0.05 * steps
            if f[2] > self.h:
                f[2], f[1] = -f[5], random.uniform(0, self.w)
            x = f[1] + 14 * math.sin(f[4])
            c.coords(f[0], x, f[2], x + f[5], f[2] + f[5])
            c.update_idletasks()            # 이 눈송이 자리만 바로 다시 그리기

    def set_visible(self, on):
        self.hidden = not on
        self.win.deiconify() if on else self.win.withdraw()

    def destroy(self):
        self.win.destroy()


# ---------------------------------------------------------------- 앱 -------
class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.font = tkfont.Font(family="Malgun Gothic", size=-13, weight="bold")
        self.crown_img = grid_image(CROWN, CROWN_PAL, 3)
        self.umbrella_img = grid_image(fun.UMBRELLA, fun.UMBRELLA_PAL, 3)
        self.heart_img = grid_image(HEART, HEART_PAL, 3)
        self.star_imgs = (grid_image(STAR, STAR_PAL, 3), grid_image(STAR, STAR_PAL, 5))
        self.note_img = grid_image(NOTE, NOTE_PAL, 3)
        self.fx_imgs = build_fx_images()          # 캐릭터별 특기·걸음 효과
        sm = user32.GetSystemMetrics
        self.virtual = (sm(76), sm(77), sm(76) + sm(78), sm(77) + sm(79))
        self.windows, self.z_index = [], {}
        self.refresh_windows()
        self.pets = []
        self.balls = []
        self.battles = []
        self.snow = []                    # 모니터별 눈 레이어
        self.visible = True
        self.closed = False
        self.tasks = queue.Queue()        # 트레이 스레드 -> tk 스레드
        self.settings = self.load_settings()
        self.snow_on, self.hat_on = season_now(self.settings["season"])
        self.fullscreen = None            # 전체 화면 창이 있는 모니터 영역
        # 자리 비움 / 휴식 알림
        self.away, self.away_since = False, 0.0
        self.active_start = time.time()
        self.next_break = self.active_start + self.settings["break_minutes"] * 60
        # 9. 뽀모도로: phase = None / "focus" / "break" / "long"
        self.pomo_phase, self.pomo_end, self.pomo_paused = None, 0.0, None
        self.pomo_holder = None           # 타이머 팻말을 든 친구
        # 10. 할 일 알림
        self.reminders = self.load_reminders()
        self.reminder_form = None
        self.last_second = 0.0
        # 생산성: 통계·할 일·단축키·건강 알림·퇴근
        self.stats = prod.Stats()
        self.todos = prod.TodoList()
        self.pomo_task = None              # 지금 집중 중인 할 일 id
        self.chats = {}                    # 펫 -> 대화 창
        self.ui_windows = {}               # 열린 보조 창 (종류별 하나)
        self.health = {k: 0 for k in HEALTH}   # 자리에 있던 초 (종류별)
        self.last_distract = {}            # 딴짓 단어별 마지막 경고 시각
        self.sec = 0                       # 1초 단위 카운터
        self.memos = prod.MemoStore()      # 3. 빠른 메모
        self.memo_holder = None            #    메모지를 든 친구
        self.journal = prod.Journal()      # 4. 아침 계획 / 저녁 회고
        self.meeting = False               # 1. 회의 중 (카메라·마이크 사용)
        self.meeting_apps = []
        self.meeting_seen = 0              #    켜짐/꺼짐이 몇 번 연속 보였는지 (깜빡임 무시)
        self.typing_secs = 0               # 8. 쉬지 않고 입력한 초
        self.sound = "off"                 # 7. 지금 틀고 있는 배경음
        # ---- 추가 생산성 (extras.py)
        self.habits = ex.HabitStore()
        self.launcher = ex.Launcher()
        self.phrases = ph.PhraseStore()    # 명언·영어 회화·책 제목
        self.timers, self.timer_seq = [], 0  # 빠른 타이머 [{id, label, end, secs, pet}]
        self.weather = None                # 마지막 날씨 {temp, name, kind, ...}
        self.weather_at = 0.0
        self.weather_mood = None
        self.weather_task = None
        self.phrase_at = time.time()       # 마지막으로 보여 준 시각
        self.picker = None                 # 캡처 영역을 고르는 중
        self.capturing = False
        self.ocr_task = None               # 뒤에서 하는 글자 추출
        self.net_task = None               # 뒤에서 하는 크롤링·뉴스 (한 번에 하나)
        self.bash_job = None               # 대화에서 시킨 bash 명령 (한 번에 하나)
        self.programs = pg.ProgramStore()  # 실행 담당이 실행할 프로그램
        self.clip = ex.Clipboard(self)
        self.meeting_rec, self.meeting_done = {}, {}
        self.best_slots, self.best_slots_at = [], 0.0
        self.block_task = None             # 지금 시간 블록의 할 일 (Ctrl+Alt+P 로 바로 집중)
        self.hotkeys = None
        if self.settings["hotkeys"]:
            self.start_hotkeys()
        # 저장된 친구들을 불러와 '캐릭터 수'(기본 3)만큼 내보냄.
        # 많으면 나머지는 쉬게 하고, 모자라면 쉬던 친구 -> 새 캐릭터 순으로 채움
        # 고른 그룹이 아닌 친구는 쉬게 함 (그룹을 다시 고르면 돌아옴)
        active, self.resting = self.load()
        n = self.settings["pet_count"]
        allowed = set(self.char_list())
        mine = [d for d in active if d["species"] in allowed]
        self.resting = mine[n:] + [d for d in active if d["species"] not in allowed] + self.resting
        spawn = [(None, d) for d in mine[:n]]
        while len(spawn) < n:
            d = self.take_resting()
            if d is None:
                break
            spawn.append((None, d))
        planned = {d["species"] for _, d in spawn}
        for name in self.char_list():
            if len(spawn) >= n:
                break
            if name not in planned:
                spawn.append((name, None))
        self.restoring = True                  # 다 불러오기 전엔 저장하지 않음
        for i, (name, d) in enumerate(spawn):
            self.root.after(i * 600, lambda n=name, d=d: self.add_pet(n, d, count=False))
        self.root.after(len(spawn) * 600 + 200, self.done_restoring)
        self.n = 0
        self.tray = self.make_tray()
        self.tray.run_detached()
        self.root.after(1500, self.welcome)
        if self.snow_on:
            self.root.after(500, self.start_snow)
        self.root.after(TICK, self.loop)

    # ----- 트레이
    def make_tray(self):
        def act(f):
            return lambda icon, item: self.tasks.put(f)

        def friends():                   # 고른 그룹의 캐릭터 (그룹을 바꾸면 메뉴도 바뀜)
            return [pystray.MenuItem("아무나", act(lambda: self.add_pet()))] + \
                   [pystray.MenuItem(char_label(n), act(lambda n=n: self.add_pet(n)))
                    for n in self.char_list()]

        groups = [pystray.MenuItem(label, act(lambda g=gid: self.set_group(g)), radio=True,
                                   checked=lambda i, g=gid: self.settings["char_group"] == g)
                  for gid, label in self.group_choices()]
        menu = pystray.Menu(
            pystray.MenuItem(lambda i: self.meeting_label() + (" — 친구들 숨김" if self.meeting_hide()
                                                               else " — 조용히"),
                             None, enabled=False, visible=lambda i: self.meeting),
            pystray.MenuItem("보이기", act(self.toggle_visible),
                             checked=lambda i: self.visible, default=True),
            pystray.MenuItem(lambda i: f"캐릭터 수: {len(self.pets)}명", pystray.Menu(
                *[pystray.MenuItem(f"{c}명" + ("  (기본)" if c == 3 else ""),
                                   act(lambda c=c: self.set_pet_count(c)), radio=True,
                                   checked=lambda i, c=c: self.settings["pet_count"] == c)
                  for c in self.COUNT_CHOICES],
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(lambda i: f"쉬는 친구 {len(self.resting)}명 (수를 늘리면 먼저 돌아와요)",
                                 None, enabled=False))),
            pystray.MenuItem(lambda i: f"캐릭터 그룹: {self.group_name()}", pystray.Menu(*groups),
                             visible=len(CHAR_GROUPS) > 1),
            pystray.MenuItem("친구 추가", pystray.Menu(friends)),
            pystray.MenuItem("슈퍼 비서와 대화...", act(self.open_super_chat)),
            pystray.MenuItem("술래잡기 시작", act(lambda: self.start_chase())),
            pystray.MenuItem("모두 곡예!", act(lambda: [p.start_trick() for p in self.pets])),
            pystray.MenuItem("모두 특기 자랑!", act(lambda: [p.start_sig() for p in self.pets])),
            pystray.MenuItem("한판 붙이기!", act(lambda: self.start_battle_any())),
            pystray.MenuItem("뽀모도로 타이머", pystray.Menu(
                pystray.MenuItem(lambda i: self.pomo_status(), None, enabled=False),
                pystray.MenuItem(lambda i: self.goal_status() or "하루 목표 없음 (생산성 설정에서 정해요)",
                                 None, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(lambda i: f"집중 시작 ({self.settings['pomo_focus']}분)",
                                 act(lambda: self.pomo_start()),
                                 enabled=lambda i: self.pomo_phase is None),
                pystray.MenuItem(lambda i: "계속" if self.pomo_paused is not None else "일시정지",
                                 act(self.pomo_toggle_pause),
                                 enabled=lambda i: self.pomo_phase is not None),
                pystray.MenuItem("이번 단계 건너뛰기", act(self.pomo_skip),
                                 enabled=lambda i: self.pomo_phase is not None),
                pystray.MenuItem("중지", act(self.pomo_stop),
                                 enabled=lambda i: self.pomo_phase is not None),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("휴식 후 다음 집중 자동 시작", act(lambda: self.toggle("pomo_auto")),
                                 checked=lambda i: self.settings["pomo_auto"]),
                pystray.MenuItem("집중 배경음", pystray.Menu(
                    *[pystray.MenuItem(label, act(lambda k=k: self.set_sound(k)), radio=True,
                                       checked=lambda i, k=k: self.settings["focus_sound"] == k)
                      for k, label in prod.SOUNDS])),
            )),
            pystray.MenuItem("화면 캡처", pystray.Menu(
                pystray.MenuItem("영역 선택 캡처", act(self.start_capture)),
                pystray.MenuItem("전체 화면 캡처", act(lambda: self.start_capture(full=True))),
                pystray.MenuItem("캡처 목록 · PDF · 텍스트 추출...", act(lambda: self.open_window("captures"))))),
            pystray.MenuItem("물 · 스트레칭 · 타이머", pystray.Menu(
                pystray.MenuItem(lambda i: self.health_status(), None, enabled=False),
                pystray.MenuItem("물 마셨어 (+1잔)", act(lambda: self.record_health("water", 1))),
                pystray.MenuItem("스트레칭 했어 (+1번)", act(lambda: self.record_health("stretch", 1))),
                pystray.Menu.SEPARATOR,
                *[pystray.MenuItem(f"타이머 {lb}", act(lambda s=s, n=n: self.start_timer(s, n, tell=True)))
                  for s, lb, n in ((60, "1분", "타이머"), (180, "3분 (라면)", "라면"), (300, "5분", "타이머"),
                                   (600, "10분", "타이머"), (1800, "30분", "타이머"))],
                pystray.MenuItem("타이머 모두 취소", act(lambda: self.cancel_timer("모두")),
                                 enabled=lambda i: bool(self.timers)),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(lambda i: "오늘 날씨" + (f": {self.weather['temp']:.0f}°C {self.weather['name']}" if self.weather else ""),
                                 act(lambda: self.weather_report(None, None, tell=True))))),
            pystray.MenuItem("명언 · 영어 회화 · 책 제목", pystray.Menu(
                pystray.MenuItem("지금 보여줘", act(self.phrase_now)),
                pystray.MenuItem("등록·편집...", act(lambda: self.open_window("phrases"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("번갈아 보여 주기", act(lambda: self.toggle("phrase_on")),
                                 checked=lambda i: self.settings["phrase_on"]),
                *[pystray.MenuItem(ph.KINDS[k][0], act(lambda k=k: self.toggle("phrase_" + k)),
                                   checked=lambda i, k=k: self.settings["phrase_" + k]) for k in ph.KINDS],
                pystray.Menu.SEPARATOR,
                *[pystray.MenuItem(label, act(lambda n=n: self.set_phrase_sec(n)), radio=True,
                                   checked=lambda i, n=n: self.settings["phrase_sec"] == n)
                  for n, label in ((15, "15초마다"), (30, "30초마다"), (60, "1분마다"), (300, "5분마다"), (600, "10분마다"))])),
            pystray.MenuItem("프로그램 실행", pystray.Menu(lambda: self.program_menu_items(act))),
            pystray.MenuItem("할 일 알림", pystray.Menu(lambda: self.reminder_menu_items(act))),
            pystray.MenuItem(lambda i: f"할 일 목록...  ({len(self.todos.pending())}개 남음)",
                             act(lambda: self.open_window("todo"))),
            pystray.MenuItem("집중 통계...", act(lambda: self.open_window("stats"))),
            pystray.MenuItem("업무 도구", pystray.Menu(
                pystray.MenuItem("오늘 일정 (타임박싱)...  Ctrl+Alt+T", act(lambda: self.open_window("timebox"))),
                pystray.MenuItem(lambda i: f"습관 체크...  ({len(self.habits.undone_today())}개 남음)",
                                 act(lambda: self.open_window("habits"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("출근 세트 열기  Ctrl+Alt+W", act(self.open_workset)),
                pystray.MenuItem("출근 세트 편집...", act(lambda: self.open_window("workset"))),
                pystray.MenuItem("빠른 실행...  Ctrl+Alt+Space", act(lambda: self.open_window("launcher"))),
                pystray.MenuItem("클립보드 기록...  Ctrl+Alt+V", act(lambda: self.open_window("clip"))),
                pystray.MenuItem("다운로드 폴더 정리...", act(lambda: self.open_window("downloads"))),
            )),
            pystray.MenuItem("빠른 메모...  (Ctrl+Alt+M)", act(lambda: self.open_window("memo"))),
            pystray.MenuItem(lambda i: f"메모 목록...  ({len(self.memos.items)}개)",
                             act(lambda: self.open_window("memos"))),
            pystray.MenuItem("하루 기록", pystray.Menu(
                pystray.MenuItem("오늘 요약 듣기", act(self.say_summary)),
                pystray.MenuItem("오늘의 계획 세우기...", act(lambda: self.open_window("plan"))),
                pystray.MenuItem("오늘의 회고 쓰기...", act(lambda: self.open_window("review"))),
                pystray.MenuItem("일지 보기...", act(lambda: self.open_window("journal"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("이번 주 리포트 열기", act(self.open_weekly_report)),
                pystray.MenuItem("통계 CSV로 저장", act(self.export_csv)),
            )),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("공 던지기", act(self.spawn_ball)),
            pystray.MenuItem("공 치우기", act(self.clear_balls),
                             enabled=lambda i: bool(self.balls)),
            pystray.MenuItem("모두 재우기", act(lambda: [p.go_sleep() for p in self.pets])),
            pystray.MenuItem("모두 깨우기", act(self.wake_all)),
            pystray.MenuItem("모두 쉬게 하기", act(self.clear_pets)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("설정", pystray.Menu(
                pystray.MenuItem("생산성 설정...", act(lambda: self.open_window("settings"))),
                pystray.MenuItem("인터넷 기능 (검색·크롤링·뉴스)", act(lambda: self.toggle("net_on")),
                                 checked=lambda i: self.settings["net_on"]),
                pystray.MenuItem("날씨 반응 (우산 등, 인터넷 사용)", act(lambda: self.toggle("weather_on")),
                                 checked=lambda i: self.settings["weather_on"]),
                pystray.MenuItem("시간 반응 (점심·간식·금요일)", act(lambda: self.toggle("moments_on")),
                                 checked=lambda i: self.settings["moments_on"]),
                pystray.MenuItem("맡은 일 풍선 도움말", act(lambda: self.toggle("role_tips")),
                                 checked=lambda i: self.settings["role_tips"]),
                pystray.MenuItem("친구끼리 부딪히면 싸우기", act(lambda: self.toggle("battle_on")),
                                 checked=lambda i: self.settings["battle_on"]),
                pystray.MenuItem("클립보드 기록 (메모리에만)", act(lambda: self.toggle("clip_on")),
                                 checked=lambda i: self.settings["clip_on"]),
                pystray.MenuItem("회의 메모 도우미", act(lambda: self.toggle("meeting_notes")),
                                 checked=lambda i: self.settings["meeting_notes"]),
                pystray.MenuItem("집중하는 동안 조용히", act(lambda: self.toggle("pomo_quiet")),
                                 checked=lambda i: self.settings["pomo_quiet"]),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("전체 화면일 때 숨기기", act(lambda: self.toggle("hide_fullscreen")),
                                 checked=lambda i: self.settings["hide_fullscreen"]),
                pystray.MenuItem(lambda i: f"휴식 알림 ({self.settings['break_minutes']}분마다)",
                                 act(lambda: self.toggle("break_reminder")),
                                 checked=lambda i: self.settings["break_reminder"]),
                pystray.MenuItem("계절 효과 (눈·산타 모자)", pystray.Menu(
                    *[pystray.MenuItem(label, act(lambda m=m: self.set_season(m)), radio=True,
                                       checked=lambda i, m=m: self.settings["season"] == m)
                      for m, label in (("auto", "자동 (12~2월 눈, 12월 모자)"),
                                       ("on", "항상 켜기"), ("off", "끄기"))])),
                pystray.MenuItem("Windows 시작 시 실행", act(self.toggle_autostart),
                                 checked=lambda i: autostart_enabled()),
            )),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("저작권 안내...", act(lambda: self.open_window("notice"))),
            pystray.MenuItem("종료", act(self.quit)),
        )
        return pystray.Icon(APP_NAME, tray_icon_image(names=self.char_list()), "데스크톱 펫", menu)

    def welcome(self):
        try:
            self.tray.notify("트레이 아이콘을 클릭하면 숨기거나 보일 수 있어요.\n"
                             "오른쪽 클릭으로 친구를 추가해 보세요!", "데스크톱 펫")
        except Exception:
            pass

    def toggle_visible(self):
        self.set_visible(not self.visible)

    def set_visible(self, on):
        self.visible = on
        for p in self.pets:
            p.set_visible(on and not p.auto_hidden)
        for b in self.balls:
            b.set_visible(on and not self.in_fullscreen(b.x, b.y))
        self.tray.update_menu()

    # ----- 설정
    def load_settings(self):
        s = dict(DEFAULT_SETTINGS)
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if k in s and type(v) is type(s[k]):
                    s[k] = v
        except (OSError, ValueError, AttributeError):
            pass
        if s["season"] not in ("auto", "on", "off"):
            s["season"] = "auto"
        s["break_minutes"] = clamp(s["break_minutes"], 10, 240)
        s["pet_count"] = clamp(s["pet_count"], 0, 20)
        s["phrase_sec"] = clamp(s["phrase_sec"], 10, 3600)
        s["water_goal"], s["stretch_goal"] = clamp(s["water_goal"], 1, 30), clamp(s["stretch_goal"], 1, 30)
        for k in ("weather_lat", "weather_lon"):
            if isinstance(s[k], int):
                s[k] = float(s[k])
        if s["char_group"] not in [g["id"] for g in CHAR_GROUPS] + [GROUP_ALL]:
            s["char_group"] = CHAR_GROUPS[0]["id"]
        if s["focus_sound"] not in dict(prod.SOUNDS):
            s["focus_sound"] = "off"
        if s["meeting_mode"] not in ("hide", "quiet"):
            s["meeting_mode"] = "hide"
        s["goal_pomos"] = clamp(s["goal_pomos"], 0, 30)
        s["typing_min"] = clamp(s["typing_min"], 10, 180)
        return s

    def save_settings(self):
        try:
            os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=1)
        except OSError:
            traceback.print_exc()

    def toggle(self, key):
        self.settings[key] = not self.settings[key]
        self.save_settings()
        if key == "hide_fullscreen":
            self.check_fullscreen()
        if key == "break_reminder":
            self.next_break = time.time() + self.settings["break_minutes"] * 60
        if key == "pomo_quiet" and self.settings[key] and self.pomo_phase == "focus":
            self.enter_quiet()
        if key == "clip_on" and not self.settings[key]:
            self.clip.clear()
        if key == "net_on" and not self.settings[key]:
            self.stop_net()
        self.tray.update_menu()

    # ----- 1. 전체 화면이면 숨기기
    def in_fullscreen(self, x, y):
        f = self.fullscreen
        return bool(f) and f[0] <= x < f[2] and f[1] <= y < f[3]

    def check_fullscreen(self):
        self.fullscreen = fullscreen_monitor() if self.settings["hide_fullscreen"] else None
        for p in self.pets:
            hide = self.in_fullscreen(*p.center()) or self.meeting_hide()
            if hide != p.auto_hidden:
                p.auto_hidden = hide
                p.set_visible(self.visible and not hide)
        for b in self.balls:
            hide = self.in_fullscreen(b.x, b.y) or self.meeting_hide()
            if hide != b.hidden and self.visible:
                b.set_visible(not hide)
        for layer in self.snow:
            L, T, R, B = layer.rect
            hide = (self.in_fullscreen((L + R) / 2, (T + B) / 2) or not self.visible
                    or self.meeting_hide())
            if hide != layer.hidden:
                layer.set_visible(not hide)

    # ----- 2. 자리 비움 / 휴식 알림
    def check_away(self):
        idle, now = idle_seconds(), time.time()
        if not self.away and idle >= AWAY_SECONDS:
            self.away, self.away_since = True, now - idle
            for bt in list(self.battles):
                bt.cancel()
            for p in self.pets:
                if p.chase:
                    p.chase.end_chase()
                    p.end_chase()
                if p.state == "ground" and p.act not in ("trick", "dizzy"):
                    p.ball = None
                    p.act, p.act_ticks, p.away_sleep = "sleep", 10**6, True
                    p.say("Zzz...", 10**6)
        elif self.away and idle < 2:
            self.away = False
            if now - self.away_since >= BREAK_COUNTS_SECONDS:      # 충분히 쉬었음
                self.active_start = now
                self.next_break = now + self.settings["break_minutes"] * 60
                self.reset_health()                               # 눈·물·자세 알림도 새로
            sleepers = [p for p in self.pets if p.away_sleep]
            for p in sleepers:
                p.away_sleep = False
                if p.act == "sleep":
                    p.clear_bubble()
                    p.act, p.act_ticks = "happy", 50
            greeters = [p for p in sleepers if not p.auto_hidden] or sleepers
            random.shuffle(greeters)
            for i, p in enumerate(greeters[:3]):
                p.say(["어서 와!", "보고 싶었어!", "왔다~!"][i] if i else
                      random.choice(["어서 와!", "다녀왔어?", "기다렸어!"]), 70)
        elif (not self.away and self.settings["break_reminder"]
                and self.pomo_phase is None and now >= self.next_break):
            self.break_reminder(int((now - self.active_start) / 60))
            self.next_break = now + 15 * 60                        # 안 쉬면 15분 뒤 다시

    def break_reminder(self, minutes):
        shown = [p for p in self.pets if not p.auto_hidden and p.state == "ground"
                 and p.act not in ("sleep",)]
        if not shown:
            shown = [p for p in self.pets if not p.auto_hidden]
        random.shuffle(shown)
        for i, p in enumerate(shown[:3]):
            if p.act == "sleep":
                p.act, p.act_ticks = "idle", 30
            p.start_trick(random.choice(["spin", "handstand", "flip"]))
            if i == 0:                       # 곡예 이름 말풍선 대신 휴식 메시지
                p.say(f"{minutes}분째 일했어요! 잠깐 쉬어요~", 200)
            else:
                p.say(random.choice(["스트레칭!", "물 한 잔 마셔요~", "기지개 쭉~"]), 120)
        try:
            self.tray.notify(f"{minutes}분 동안 쉬지 않았어요. 잠깐 일어나서 스트레칭해요!",
                             "데스크톱 펫 - 휴식 시간")
        except Exception:
            pass

    # ----- 6. 공
    def spawn_ball(self):
        if len(self.balls) >= 3:
            return
        if not self.visible:
            self.set_visible(True)
        _, (L, T, R, B) = monitor_info(0, 0)
        b = Ball(self, random.uniform(L + 200, R - 200), T + 60,
                 random.uniform(-7, 7), random.uniform(-2, 2))
        self.balls.append(b)
        for p in self.pets:
            p.keep_on_top()
        self.call_ball_friends(b)
        self.tray.update_menu()

    def remove_ball(self, b):
        if b in self.balls:
            self.balls.remove(b)
            b.win.destroy()
            for p in self.pets:
                if p.ball is b:
                    p.stop_ball()
        self.tray.update_menu()

    def clear_balls(self):
        for b in list(self.balls):
            self.remove_ball(b)

    def call_ball_friends(self, b, n=2):
        """공 근처의 한가한 친구들을 불러 공을 쫓게 함."""
        if self.away:
            return
        chasing = sum(1 for p in self.pets if p.ball is b)
        free = [p for p in self.pets if p.state == "ground" and not p.ball and not p.chase
                and not p.auto_hidden and p.act in ("idle", "walk", "happy")]
        free.sort(key=lambda p: abs(p.center()[0] - b.x) + abs(p.center()[1] - b.y))
        for p in free[:max(0, n - chasing)]:
            if abs(p.center()[0] - b.x) + abs(p.center()[1] - b.y) < 2500:
                p.start_ball(b)

    # ----- 10. 계절
    def set_season(self, mode):
        self.settings["season"] = mode
        self.save_settings()
        snow, hat = season_now(mode)
        if snow and not self.snow_on:
            self.start_snow()
        elif not snow and self.snow_on:
            self.stop_snow()
        self.snow_on, self.hat_on = snow, hat
        for p in self.pets:
            p.set_hat(hat)
        self.tray.update_menu()

    def start_snow(self):
        self.stop_snow()
        self.snow = [SnowLayer(self, r) for r in all_monitors()]
        self.snow_on = True
        for p in self.pets:                 # 눈은 펫·공보다 뒤에
            p.keep_on_top()
        for b in self.balls:
            user32.SetWindowPos(b.hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        self.check_fullscreen()

    def stop_snow(self):
        for layer in self.snow:
            layer.destroy()
        self.snow = []
        self.snow_on = False

    # ----- 9. 뽀모도로
    POMO_LABEL = {"focus": "집중", "break": "휴식", "long": "긴 휴식"}

    def pomo_minutes(self, phase):
        return self.settings[{"focus": "pomo_focus", "break": "pomo_break",
                              "long": "pomo_long"}[phase]]

    def pomo_today(self):
        return self.stats.day()["pomo"]

    def pomo_left(self):
        if self.pomo_paused is not None:
            return self.pomo_paused
        return max(0.0, self.pomo_end - time.time())

    def pomo_status(self):
        done = self.pomo_today()
        if self.pomo_phase is None:
            return f"대기 중 · 오늘 {done}개 완료"
        m, s = divmod(int(self.pomo_left() + 0.999), 60)
        paused = " (일시정지)" if self.pomo_paused is not None else ""
        return f"{self.POMO_LABEL[self.pomo_phase]} {m:02d}:{s:02d} 남음{paused} · 오늘 {done}개"

    def task_text(self, short=14):
        it = self.todos.get(self.pomo_task) if self.pomo_task else None
        if not it or it["done"]:
            return None
        t = it["text"]
        return t if len(t) <= short else t[:short - 1] + "…"

    def pick_holder(self, prefer=None):
        """팻말을 들 친구: 보이는 친구 중 깨어 있는 친구 우선 (타이머를 든 친구는 되도록 빼고)."""
        seen = [p for p in self.pets if not p.auto_hidden]
        busy = {t["pet"] for t in getattr(self, "timers", [])}
        seen = [p for p in seen if p not in busy] or seen
        if prefer in seen:
            return prefer
        awake = [p for p in seen if p.act != "sleep"]
        return random.choice(awake or seen) if seen else None

    def set_pomo_holder(self, p):
        if self.pomo_holder and self.pomo_holder is not p:
            self.pomo_holder.clear_sign()
        self.pomo_holder = p

    def pomo_start(self, holder=None, phase="focus", announce=True, task=None):
        if not self.pets:
            return
        if not self.visible:
            self.set_visible(True)
        if phase == "focus":
            if task is not None:
                self.pomo_task = task
            self.enter_quiet()
        self.pomo_phase, self.pomo_paused = phase, None
        self.pomo_end = time.time() + self.pomo_minutes(phase) * 60
        self.set_pomo_holder(self.pick_holder(holder or self.pomo_holder))
        h = self.pomo_holder
        if announce and h:
            if h.act == "sleep":
                h.act, h.act_ticks = "idle", 30
            task = self.task_text(20)
            if phase != "focus":
                h.say(f"{self.pomo_minutes(phase)}분 쉬어요~", 70)
            elif task:
                h.say(f"'{task}' 집중 시작! 화이팅!", 90)
            else:
                h.say(random.choice(["집중 시작! 화이팅!", "같이 집중해 봐요!", "시작~ 힘내요!"]), 70)
        self.update_sign()
        self.tray.update_menu()
        self.refresh_windows_ui()

    def pomo_tick(self):
        """1초마다: 단계가 끝났으면 다음 단계로."""
        if self.pomo_phase is not None and self.pomo_paused is None and self.pomo_left() <= 0:
            self.pomo_phase_done()

    def update_sign(self):
        """팻말 우선순위: 뽀모도로 > 퇴근 카운트다운 > 다음 할 일."""
        text = color = None
        if self.pomo_phase is not None:
            m, s = divmod(int(self.pomo_left() + 0.999), 60)
            if self.pomo_paused is not None:
                text, color = f"일시정지 {m:02d}:{s:02d}", POMO_COLORS["paused"]
            else:
                text = f"{self.POMO_LABEL[self.pomo_phase]} {m:02d}:{s:02d}"
                color = POMO_COLORS[self.pomo_phase]
            goal = self.settings["goal_pomos"]
            if goal:                                   # 2. 하루 목표 진행도
                text += f" · {self.pomo_today()}/{goal}"
        else:
            left = self.workday_left()
            if left is not None and 0 < left <= 3600:
                text, color = f"퇴근까지 {int(left // 60) + 1}분", POMO_COLORS["workday"]
            elif self.settings["todo_sign"] and self.todos.pending():
                first = self.todos.pending_sorted()[0]       # 가장 급하고 중요한 일
                t = first["text"]
                text = "할 일: " + (t if len(t) <= 12 else t[:11] + "…")
                label, _ = prod.due_label(first.get("due"))
                if label:
                    text += f" ({label})"
                color = POMO_COLORS["todo"]
        h = self.pomo_holder
        if text is None:
            if h:
                h.clear_sign()
            return
        if h not in self.pets or (h and h.auto_hidden):   # 든 친구가 사라지거나 숨으면 교대
            new = self.pick_holder()
            if new is not h:
                self.set_pomo_holder(new)
            h = self.pomo_holder
        if h:
            h.set_sign(text, color)

    def pomo_phase_done(self, counted=True):
        h = self.pomo_holder
        if self.pomo_phase == "focus":
            if counted:
                self.stats.add("pomo")
                self.stats.add("focus_min", self.pomo_minutes("focus"))
            done = self.pomo_today()
            nxt = "long" if counted and done and done % 4 == 0 else "break"
            mins = self.pomo_minutes(nxt)
            task = self.task_text(16)
            if counted:
                it = self.todos.get(self.pomo_task) if self.pomo_task else None
                if it:
                    it["pomos"] += 1
                    self.todos.save()
                if h:
                    h.start_trick(random.choice(["flip", "double", "cartwheel"]))
                    h.say((f"'{task}' 집중 끝! " if task else "집중 끝! ") + f"{mins}분 쉬어요~", 160)
                    h.gain_exp(10)
                others = [p for p in self.pets if p is not h and not p.auto_hidden
                          and p.state == "ground" and p.act not in ("sleep", "trick")]
                for p in random.sample(others, min(3, len(others))):
                    p.act, p.act_ticks = "happy", 60
                    p.say(random.choice(["수고했어요!", "잘했어요!", "최고야!", "짝짝짝!"]), 70)
                self.notify(f"{done}번째 뽀모도로 완료! {mins}분 동안 쉬어요."
                            + (f"\n({task})" if task else ""), "뽀모도로")
            # 뽀모도로 중엔 50분 휴식 알림 대신 타이머가 휴식을 챙김
            self.active_start = time.time()
            self.next_break = self.active_start + self.settings["break_minutes"] * 60
            self.pomo_start(h, nxt, announce=not counted)
            if counted:
                self.check_goal()
        else:
            if self.settings["pomo_auto"]:
                if h:
                    h.say("쉬는 시간 끝! 다시 집중!", 120)
                self.notify("쉬는 시간이 끝났어요. 다음 집중을 시작해요!", "뽀모도로")
                self.pomo_start(h, "focus", announce=False)
            else:
                self.pomo_phase, self.pomo_paused = None, None
                if h:
                    h.clear_sign()
                    h.say("쉬는 시간 끝! 다시 집중해요?", 160)
                self.notify("쉬는 시간이 끝났어요. 트레이 메뉴(또는 Ctrl+Alt+P)로 다음 집중을 "
                            "시작하세요.", "뽀모도로")
                self.update_sign()
                self.tray.update_menu()
        self.refresh_windows_ui()

    def pomo_toggle_pause(self):
        if self.pomo_phase is None:
            return
        if self.pomo_paused is None:
            self.pomo_paused = self.pomo_left()
        else:
            self.pomo_end = time.time() + self.pomo_paused
            self.pomo_paused = None
        self.update_sign()
        self.tray.update_menu()

    def pomo_skip(self):
        if self.pomo_phase is not None:
            self.pomo_paused = None
            self.pomo_phase_done(counted=False)

    def pomo_stop(self):
        if self.pomo_phase is None:
            return
        self.pomo_phase, self.pomo_paused = None, None
        if self.pomo_holder:
            self.pomo_holder.clear_sign()
            self.pomo_holder.say("타이머 끝!", 50)
        self.update_sign()
        self.tray.update_menu()
        self.refresh_windows_ui()

    # ----- 1. 집중 중 조용히
    def quiet(self):
        if self.meeting and self.settings["meeting_mode"] == "quiet":
            return True
        return self.settings["pomo_quiet"] and self.pomo_phase == "focus" \
            and self.pomo_paused is None

    # ----- 1. 회의 감지
    def meeting_hide(self):
        return self.meeting and self.settings["meeting_mode"] == "hide"

    def check_meeting(self):
        """5초마다: 카메라·마이크를 쓰는 앱이 있으면 회의 중. 두 번 연속 같아야 바뀜."""
        if not self.settings["meeting_on"]:
            apps = []
        else:
            try:
                apps = prod.devices_in_use(self.settings["meeting_ignore"])
            except Exception:
                traceback.print_exc()
                apps = []
        now_in = bool(apps)
        if now_in == self.meeting:
            self.meeting_seen = 0
            self.meeting_apps = apps or self.meeting_apps
            return
        self.meeting_seen += 1
        if self.meeting_seen < 2:
            return
        self.meeting_seen = 0
        self.meeting = now_in
        self.meeting_apps = apps
        if now_in:
            for bt in list(self.battles):
                bt.cancel()
            self.enter_quiet_force()
            self.meeting_started()                       # 회의 메모 도우미
        else:
            p = self.pick_holder()
            if p:
                p.say(random.choice(["회의 수고했어요!", "회의 끝! 고생했어요~", "휴~ 회의 끝났다!"]), 90)
            self.meeting_ended()
        self.check_fullscreen()
        self.tray.update_menu()

    def meeting_label(self):
        names = sorted({app for _, app in self.meeting_apps})
        return "회의 중" + (f" ({', '.join(names)})" if names else "")

    def enter_quiet_force(self):
        """회의를 시작하면 놀던 친구들 정리 (조용히 모드 설정과 상관없이)."""
        for p in self.pets:
            if p.chase:
                p.chase.end_chase()
                p.end_chase()
            if p.ball:
                p.stop_ball()

    # ----- 2. 하루 목표 / 연속 기록
    def goal_status(self):
        goal = self.settings["goal_pomos"]
        if not goal:
            return ""
        streak = self.stats.streak(goal, self.settings["workday_weekdays"])
        return f"목표 {self.pomo_today()}/{goal}" + (f" · 연속 {streak}일" if streak else "")

    def check_goal(self):
        goal, today = self.settings["goal_pomos"], time.strftime("%Y-%m-%d")
        if not goal or self.pomo_today() < goal or self.settings["goal_last"] == today:
            return
        self.settings["goal_last"] = today
        self.save_settings()
        streak = self.stats.streak(goal, self.settings["workday_weekdays"])
        for i, p in enumerate(p for p in self.pets if not p.auto_hidden):
            p.gain_exp(20)
            if p.state == "ground" and p.act not in ("sleep",):
                self.root.after(1500 + i * 300, lambda p=p: p.start_trick(random.choice(["double", "flip"])))
            p.say("오늘 목표 달성!" if i == 0 else random.choice(["대단해요!", "최고!", "짝짝짝!"]), 120)
        self.notify(f"오늘 뽀모도로 목표 {goal}개 달성! 연속 {streak}일째예요. (친구들 경험치 +20)",
                    "데스크톱 펫 - 목표 달성")

    # ----- 3. 빠른 메모
    def memo_add(self, text):
        self.memos.add(text)
        p = self.memo_holder if self.memo_holder in self.pets else self.pick_holder()
        self.memo_holder = p
        if p:
            short = text.replace("\n", " ")
            p.say("메모했어요: " + (short if len(short) <= 20 else short[:19] + "…"), 90)
        self.after_memo_change()

    def memo_update(self, memo, text):
        if self.memos.update(memo, text):
            self.after_memo_change()

    def memo_delete(self, i):
        self.memos.delete(i)
        self.after_memo_change()

    def memo_to_todo(self, i):
        if 0 <= i < len(self.memos.items):
            text = self.memos.items[i]["text"].replace("\n", " ")
            self.memos.delete(i)
            self.todo_add(text)
            self.after_memo_change()

    def after_memo_change(self):
        if not self.memos.items:
            self.memo_holder = None
        self.tray.update_menu()
        w = self.ui_windows.get("memos")
        if w and w.alive():
            w.refresh()

    # ----- 4. 아침 계획 / 저녁 회고
    def check_morning(self):
        today = time.strftime("%Y-%m-%d")
        if (not self.settings["morning_plan"] or self.settings["plan_date"] == today
                or not 5 <= time.localtime().tm_hour < 15 or self.sec < 20 or self.meeting):
            return
        self.settings["plan_date"] = today              # 하루에 한 번만 물어봄
        self.save_settings()
        p = self.pick_holder()
        if p:
            p.say("오늘 가장 중요한 일 3가지는?", 150)
        self.open_window("plan")

    def plan_save(self, items):
        self.journal.day()["plan"] = items
        self.journal.save()
        for text in reversed(items):                   # 할 일 목록 맨 위에
            it = self.todos.add(text)
            self.todos.items.remove(it)
            self.todos.items.insert(0, it)
        self.todos.save()
        p = self.pick_holder()
        if p:
            p.say(f"좋아요! 오늘은 '{items[0][:14]}'부터!", 110)
        self.after_todo_change()

    def review_save(self, text, mood):
        j = self.journal.day()
        j["review"], j["mood"] = text, mood
        self.journal.save()
        p = self.pick_holder()
        if p:
            p.say({"좋음": "좋은 하루였네요!", "보통": "무난한 하루, 수고했어요!",
                   "아쉬움": "내일은 더 좋을 거예요!"}.get(mood, "기록했어요!"), 100)

    # ----- 5. 주간 리포트 / CSV
    def open_weekly_report(self):
        self.stats.save(force=True)
        path = prod.weekly_report(self.stats, self.journal, self.settings["goal_pomos"],
                                  self.settings["workday_weekdays"])
        shell.startfile(path)
        return path

    def export_csv(self):
        self.stats.save(force=True)
        path = prod.export_csv(self.stats)
        shell.startfile(os.path.dirname(path))
        return path

    # ----- 7. 집중 배경음
    def update_sound(self):
        want = self.settings["focus_sound"]
        if self.pomo_phase != "focus" or self.pomo_paused is not None or self.meeting:
            want = "off"                                # 집중 중에만, 회의 땐 끔
        if want == self.sound:
            return
        try:
            if want == "off":
                winsound.PlaySound(None, 0)
            else:
                winsound.PlaySound(prod.sound_file(want),
                                   winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
        except Exception:
            traceback.print_exc()
        self.sound = want

    def set_sound(self, kind):
        self.settings["focus_sound"] = kind
        self.save_settings()
        self.update_sound()
        self.tray.update_menu()

    # ----- 8. 손목·타이핑 휴식
    def check_typing(self, idle):
        if not self.settings["typing_on"] or self.meeting:
            self.typing_secs = 0
            return
        if idle >= 60:                                  # 1분 넘게 손을 쉬었으면 처음부터
            self.typing_secs = 0
            return
        if idle < 3:
            self.typing_secs += 1
        if self.typing_secs >= self.settings["typing_min"] * 60:
            self.typing_secs = 0
            p = self.pick_holder()
            if p and not p.auto_hidden:
                if p.act == "sleep":
                    p.clear_bubble()
                    p.act, p.act_ticks = "idle", 30
                p.start_trick("spin")
                p.say(random.choice(["손목 한 번 돌려요~", "손 털기! 털털", "손가락 쭉 펴요~"]), 160)
            else:
                self.notify("오래 쉬지 않고 키보드·마우스를 썼어요. 손목 한 번 돌려 주세요!",
                            "데스크톱 펫 - 손목 휴식")

    def enter_quiet(self):
        """집중을 시작하면 놀던 친구들을 차분하게."""
        if not self.settings["pomo_quiet"]:
            return
        for bt in list(self.battles):
            bt.cancel()
        for p in self.pets:
            if p.chase:
                p.chase.end_chase()
                p.end_chase()
            if p.ball:
                p.stop_ball()
            if p.act in ("trickgo", "jump"):
                p.act, p.act_ticks = "idle", 40

    # ----- 3. 할 일 목록
    def todo_add(self, text):
        it = self.todos.add(text)
        p = self.pick_holder()
        if p:
            p.say(f"할 일 추가: {it['text']}", 80)
        self.after_todo_change()

    def todo_set_done(self, tid, done):
        it = self.todos.set_done(tid, done)
        if it and done:
            self.stats.add("todos_done")
            p = self.pick_holder(self.pomo_holder)
            if p:
                if p.act == "sleep":
                    p.clear_bubble()
                    p.act, p.act_ticks = "idle", 30
                p.start_trick(random.choice(["flip", "spin", "cartwheel"]))
                p.say(f"'{it['text'][:16]}' 완료! 최고!", 110)
                p.gain_exp(15)
            fans = [o for o in self.pets if o is not p and not o.auto_hidden
                    and o.state == "ground" and o.act not in ("sleep",)]
            for o in random.sample(fans, min(2, len(fans))):
                o.act, o.act_ticks = "happy", 50
                o.say(random.choice(["짝짝짝!", "잘했어요!", "멋져요!"]), 60)
            if self.pomo_task == tid:
                self.pomo_task = None
        elif it and not done:
            self.stats.add("todos_done", -1 if self.stats.day()["todos_done"] > 0 else 0)
        self.after_todo_change()

    def todo_delete(self, tid):
        self.todos.delete(tid)
        if self.pomo_task == tid:
            self.pomo_task = None
        self.after_todo_change()

    def todo_focus(self, tid):
        """할 일 목록의 ▶: 그 일로 뽀모도로 집중 (이미 집중 중이면 일만 바꿈)."""
        self.pomo_task = tid
        if self.pomo_phase == "focus":
            h = self.pomo_holder
            if h:
                h.say(f"'{self.task_text(20)}'에 집중!", 80)
        else:
            if self.pomo_phase is not None:
                self.pomo_phase = None
            self.pomo_start(task=tid)
        self.after_todo_change()

    def after_todo_change(self):
        self.update_sign()
        self.tray.update_menu()
        self.refresh_windows_ui()

    # ----- 4. 마감일·중요도
    def todo_star(self, tid):
        it = self.todos.get(tid)
        if it:
            it["star"] = (it.get("star", 0) + 1) % 4
            self.todos.save()
            self.after_todo_change()

    def todo_set_due(self, tid, text):
        it = self.todos.get(tid)
        if not it:
            return
        text = text.strip()
        it["due"] = (text if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else prod.parse_due(text)) if text else None
        it["warned"] = ""
        self.todos.save()
        if it["due"]:
            p = self.pick_holder()
            if p:
                label, _ = prod.due_label(it["due"])
                p.say(f"'{it['text'][:12]}' 마감: {label}", 70)
        self.after_todo_change()

    def check_due(self):
        """마감 하루 전·당일·지남: 하루에 한 번씩 알려 줌."""
        if not self.settings["due_remind"] or time.localtime().tm_hour < 8 or self.meeting:
            return
        today = time.strftime("%Y-%m-%d")
        tomorrow = prod.today_str(time.time() + 86400)
        msgs = []
        for it in self.todos.pending():
            due = it.get("due")
            kind = ("tomorrow" if due == tomorrow else "today" if due == today
                    else "late" if due and due < today else None)
            if kind and it.get("warned") != f"{today}:{kind}":
                it["warned"] = f"{today}:{kind}"
                msgs.append(({"tomorrow": "내일 마감", "today": "오늘 마감", "late": "마감 지남"}[kind], it["text"]))
        if not msgs:
            return
        self.todos.save()
        p = self.pick_holder()
        if p:
            if p.act == "sleep":
                p.clear_bubble()
                p.act, p.act_ticks = "idle", 30
            p.say(f"{msgs[0][0]}: {msgs[0][1]}" + (f" 외 {len(msgs) - 1}개" if len(msgs) > 1 else ""), 220)
        self.notify("\n".join(f"{k}: {t}" for k, t in msgs[:6]), "데스크톱 펫 - 마감 알림")
        self.refresh_windows_ui()

    # ----- 1. 출퇴근 기록 / 주 근무 시간
    def on_first_presence(self):
        """오늘 처음 PC를 쓴 순간: 출근 기록 + 출근 세트 권하기."""
        start = self.stats.day().get("start", time.time())
        p = self.pick_holder()
        if p:
            p.say(f"좋은 아침! {time.strftime('%H:%M', time.localtime(start))} 출근 기록했어요", 120)
        if self.settings["workset_suggest"] and self.settings["workset"]:
            self.root.after(5000, lambda: (self.pick_holder() or p) and
                            (self.pick_holder() or p).say("출근 세트 열까요? (Ctrl+Alt+W)", 150))
            self.notify("출근 세트를 열려면 Ctrl+Alt+W (또는 트레이 → 업무 도구)", "데스크톱 펫 - 출근")

    def check_week_hours(self):
        if not self.settings["week_warn"]:
            return
        mins, limit = self.stats.week_work_minutes(), self.settings["week_limit"]
        week = time.strftime("%G-W%V")
        warned = self.settings["week_warned"]
        if not warned.startswith(week + ":"):
            warned = week + ":"
        steps = [(40 * 60, "40", f"이번 주 근무가 40시간을 넘었어요 ({fmt_minutes(mins)})"),
                 ((limit - 4) * 60, "near", f"주 {limit}시간까지 4시간 남았어요. 무리하지 마세요!"),
                 (limit * 60, "over", f"이번 주 근무가 {limit}시간을 넘었어요! 꼭 쉬어 주세요")]
        for need, key, msg in steps:
            if mins >= need and f",{key}," not in "," + warned.split(":", 1)[1] + ",":
                warned += key + ","
                p = self.pick_holder()
                if p:
                    p.say(msg, 200)
                self.notify(msg, "데스크톱 펫 - 근무 시간")
        if warned != self.settings["week_warned"]:
            self.settings["week_warned"] = warned
            self.save_settings()

    # ----- 2. 집중 잘 되는 시간
    def check_heat_suggest(self):
        if not self.settings["heat_suggest"] or self.pomo_phase or self.meeting or self.away:
            return
        if time.time() - self.best_slots_at > 600:
            self.best_slots, self.best_slots_at = self.stats.best_slots(3), time.time()
        lt = time.localtime()
        key = f"{time.strftime('%Y-%m-%d')}-{lt.tm_hour}"
        if (lt.tm_wday, lt.tm_hour) in self.best_slots and self.settings["heat_last"] != key \
                and lt.tm_min < 30:
            self.settings["heat_last"] = key
            self.save_settings()
            p = self.pick_holder()
            if p:
                p.say("지금은 집중이 잘 되는 시간이에요! 뽀모도로 할까요? (Ctrl+Alt+P)", 200)

    # ----- 3. 타임박싱
    def check_timebox(self):
        blocks = self.journal.day().get("blocks", [])
        now, changed = time.time(), False
        self.block_task = None
        for b in blocks:
            start = prod.time_today(b["start"])
            if start is None:
                continue
            end = start + b["minutes"] * 60
            if start <= now < end:
                self.block_task = b.get("todo")
            if not b.get("fired") and start <= now < end:
                b["fired"], changed = True, True
                if not self.meeting:
                    p = self.pick_holder()
                    if p:
                        if p.act == "sleep":
                            p.clear_bubble()
                            p.act, p.act_ticks = "idle", 30
                        p.say(f"이제 '{b['text']}' 시간이에요 ({ex.min_to_hm(ex.hm_to_min(b['start']) + b['minutes'])}까지)"
                              + (" · Ctrl+Alt+P 로 바로 집중!" if self.pomo_phase is None else ""), 240)
                self.notify(f"{b['start']} '{b['text']}' 시간이에요. Ctrl+Alt+P 로 바로 뽀모도로를 시작할 수 있어요.",
                            "데스크톱 펫 - 오늘 일정")
            elif not b.get("ended") and now >= end:
                b["ended"], changed = True, True
                if b.get("fired") and not self.meeting:
                    p = self.pick_holder()
                    if p:
                        p.say(f"'{b['text']}' 시간 끝!", 80)
        if changed:
            self.journal.save()
            w = self.ui_windows.get("timebox")
            if w and w.alive():
                w.refresh()

    def start_block_pomo(self, b):
        if self.pomo_phase == "focus":
            self.todo_focus(b["todo"]) if b.get("todo") else None
        else:
            self.pomo_phase = None
            self.pomo_start(task=b.get("todo"))

    def after_timebox_change(self):
        self.check_timebox()

    # ----- 5. 습관
    def habit_toggle(self, hid):
        done = self.habits.toggle_today(hid)
        it = self.habits.get(hid)
        if done and it:
            p = self.pick_holder()
            if p:
                s = self.habits.streak(it)
                p.start_trick("spin")
                p.say(f"'{it['name']}' 완료!" + (f" 연속 {s}일" if s > 1 else ""), 100)
                p.gain_exp(5)
        w = self.ui_windows.get("habits")
        if w and w.alive():
            w.refresh()

    def check_habits(self):
        if not self.settings["habit_remind"] or self.meeting:
            return
        at = prod.time_today(self.settings["habit_time"])
        today = time.strftime("%Y-%m-%d")
        undone = self.habits.undone_today()
        if at is None or time.time() < at or self.settings["habit_last"] == today or not undone:
            return
        self.settings["habit_last"] = today
        self.save_settings()
        names = ", ".join(f"'{h['name']}'" for h in undone[:3])
        p = self.pick_holder()
        if p:
            p.say(f"오늘 {names} 아직이에요!", 200)
        self.notify(f"오늘 아직 안 한 습관: {names}", "데스크톱 펫 - 습관")

    # ----- 6. 회의 메모 도우미
    def meeting_started(self):
        self.meeting_rec = {"title": f"{self.meeting_label().replace('회의 중', '').strip(' ()') or '회의'} "
                                     f"{time.strftime('%H:%M')}", "start": time.time(), "notes": ""}
        if self.settings["meeting_notes"]:
            w = self.open_window("meeting_prompt")
            try:                                      # 화면 오른쪽 아래 구석에
                _, (L, T, R, B) = monitor_info(0, 0)
                w.win.update_idletasks()
                w.win.geometry(f"+{R - w.win.winfo_width() - 24}+{B - w.win.winfo_height() - 60}")
            except Exception:
                pass

    def meeting_ended(self):
        rec = self.meeting_rec
        if not rec:
            return
        notes = self.ui_windows.get("meeting_notes")
        if notes and notes.alive():
            notes.save()
        rec["end"] = time.time()
        rec["minutes"] = round((rec["end"] - rec["start"]) / 60)
        self.meeting_rec = {}
        if rec["minutes"] < 3:                        # 마이크 테스트 같은 짧은 건 기록 안 함
            return
        self.meeting_done = rec
        if self.settings["meeting_notes"]:
            self.open_window("followup")
        else:
            self.meeting_followups(rec.get("title", "회의"), [])

    def meeting_followups(self, title, items):
        rec = self.meeting_done
        rec["title"] = title or rec.get("title", "회의")
        rec["followups"] = items
        self.journal.day().setdefault("meetings", []).append(
            {k: rec.get(k) for k in ("title", "start", "end", "minutes", "notes", "followups")})
        self.journal.save()
        for text in items:
            self.todo_add(text)
        if items:
            p = self.pick_holder()
            if p:
                p.say(f"후속 할 일 {len(items)}개 넣었어요!", 90)
        self.meeting_done = {}

    # ----- 7. 출근 세트
    def open_workset(self):
        items = self.settings["workset"]
        if not items:
            self.open_window("workset")
            return
        ok = sum(ex.launch(it["target"]) for it in items)
        p = self.pick_holder()
        if p:
            p.say(f"출근 세트 {ok}개 열었어요! 오늘도 화이팅", 100)

    # ----- 10. 다운로드 폴더
    def check_downloads(self):
        if not self.settings["dl_on"] or self.settings["dl_last"] == time.strftime("%Y-%m-%d") \
                or self.meeting:
            return

        def work():                                   # 폴더 훑기는 오래 걸릴 수 있어 따로
            try:
                total, count, old = ex.scan_downloads()
            except Exception:
                traceback.print_exc()
                return
            self.tasks.put(lambda: self.downloads_result(total, count, old))
        threading.Thread(target=work, daemon=True).start()

    def downloads_result(self, total, count, old):
        s = self.settings
        if total < s["dl_max_gb"] * 1024 ** 3 and count < s["dl_max_files"]:
            return
        s["dl_last"] = time.strftime("%Y-%m-%d")
        self.save_settings()
        msg = f"다운로드 폴더가 {ex.fmt_size(total)}예요 (항목 {count}개). 정리할까요?"
        p = self.pick_holder()
        if p:
            p.say(msg, 200)
        self.notify(msg + "\n트레이 → 업무 도구 → 다운로드 폴더 정리", "데스크톱 펫 - 다운로드 폴더")

    def downloads_cleaned(self, n, size, ok):
        p = self.pick_holder()
        if p:
            p.say(f"{n}개 ({ex.fmt_size(size)}) 휴지통으로 보냈어요!" if ok else "일부 파일은 못 옮겼어요", 100)

    # ----- 보조 창 (할 일 목록 / 통계 / 알림 추가 / 설정)
    def open_window(self, kind):
        cls = {"todo": prod.TodoWindow, "stats": prod.StatsWindow,
               "reminder": prod.ReminderForm, "settings": prod.SettingsWindow,
               "memo": prod.MemoInput, "memos": prod.MemoListWindow, "plan": prod.PlanWindow,
               "review": prod.ReviewWindow, "journal": prod.JournalWindow,
               "timebox": ex.TimeboxWindow, "habits": ex.HabitWindow,
               "meeting_prompt": ex.MeetingPrompt, "meeting_notes": ex.MeetingNotesWindow,
               "followup": ex.FollowupWindow, "workset": ex.WorksetWindow,
               "launcher": ex.LauncherWindow, "clip": ex.ClipWindow,
               "downloads": ex.DownloadsWindow, "programs": pg.ProgramWindow,
               "captures": cap.CaptureWindow, "notice": prod.NoticeWindow, "phrases": ph.PhraseWindow}[kind]
        w = self.ui_windows.get(kind)
        if w and w.alive():
            w.show()
            if hasattr(w, "refresh"):
                w.refresh()
            return w
        w = self.ui_windows[kind] = cls(self)
        return w

    def open_reminder_form(self):
        self.open_window("reminder")

    def refresh_windows_ui(self):
        for kind in ("todo", "stats", "memos"):
            w = self.ui_windows.get(kind)
            if w and w.alive():
                w.refresh()

    # ----- 4·9. 하루 요약 / 퇴근
    def workday_left(self):
        """퇴근까지 남은 초 (오늘 퇴근 알림 대상이 아니면 None)."""
        s = self.settings
        if not s["workday_on"] or (s["workday_weekdays"] and time.localtime().tm_wday >= 5):
            return None
        end = prod.time_today(s["workday_end"])
        return None if end is None else end - time.time()

    def say_summary(self, closing=False):
        text = self.stats.summary()
        p = self.pick_holder(self.pomo_holder)
        if p:
            if p.act == "sleep":
                p.clear_bubble()
                p.act, p.act_ticks = "idle", 40
            p.say(("오늘도 수고했어요! " if closing else "") + text, 330)
        return text

    def check_workday(self):
        left = self.workday_left()
        today = time.strftime("%Y-%m-%d")
        if left is None or left > 0 or left < -3 * 3600 or self.settings["workday_last"] == today:
            return
        self.settings["workday_last"] = today
        self.save_settings()
        text = self.say_summary(closing=True)
        for p in self.pets:
            if p is not self.pomo_holder and not p.auto_hidden and p.state == "ground" \
                    and p.act not in ("sleep",):
                p.start_trick(random.choice(["spin", "flip"]))
        self.notify(f"퇴근 시간이에요. 오늘도 수고했어요!\n{text}", "데스크톱 펫 - 퇴근")
        if self.settings["evening_review"]:              # 4. 오늘 한 줄 회고
            self.root.after(4000, lambda: self.open_window("review"))
        lt = time.localtime()
        last_workday = 4 if self.settings["workday_weekdays"] else 6
        if self.settings["weekly_report"] and lt.tm_wday == last_workday:   # 5. 금요일 주간 리포트
            try:
                self.stats.save(force=True)
                prod.weekly_report(self.stats, self.journal, self.settings["goal_pomos"],
                                   self.settings["workday_weekdays"])
                self.notify("이번 주 리포트를 만들었어요. 트레이 → '이번 주 리포트 열기'로 볼 수 있어요.",
                            "데스크톱 펫 - 주간 리포트")
            except Exception:
                traceback.print_exc()
        self.update_sign()

    # ----- 5·6. 앱 사용 시간 / 딴짓 감지
    def check_foreground(self, seconds):
        app, title = prod.foreground_app(MY_PID)
        if not app:
            return
        if self.settings["track_apps"]:
            self.stats.add_app(app, seconds)
        if not (self.settings["distract_on"] and self.pomo_phase == "focus"
                and self.pomo_paused is None) or self.meeting:
            return
        hay = f"{app} {title}".lower()
        for word in self.settings["distract_words"]:
            if word and word.lower() in hay:
                now = time.time()
                if now - self.last_distract.get(word, 0) >= 120:   # 같은 딴짓은 2분에 한 번
                    self.last_distract[word] = now
                    self.stats.add("distract")
                    p = self.pick_holder(self.pomo_holder)
                    if p:
                        p.say(random.choice([f"집중 중이에요~! ({word})", f"앗, {word}는 쉬는 시간에!",
                                             "조금만 더 집중해요!"]), 150)
                    if not p or p.auto_hidden:
                        self.notify(f"집중 시간이에요. {word}는 쉬는 시간에 봐요!", "뽀모도로")
                break

    # ----- 7. 건강 알림
    def check_health(self):
        for kind, (msg, done_msg, done_after) in HEALTH.items():
            if not self.settings[f"health_{kind}_on"]:
                self.health[kind] = 0
                continue
            self.health[kind] += 1
            if self.health[kind] < self.settings[f"health_{kind}_min"] * 60 or self.meeting:
                continue                                     # 회의 중엔 끝날 때까지 미룸
            self.health[kind] = 0
            p = self.pick_holder()
            if p and not p.auto_hidden:
                if p.act == "sleep":
                    p.clear_bubble()
                    p.act, p.act_ticks = "idle", 30
                p.say(msg, 200)
                if done_msg:
                    self.root.after(done_after * 1000,       # (메시지는 지금 값으로 묶어 둠)
                                    lambda p=p, m=done_msg: p in self.pets and p.say(m, 90))
            else:
                self.notify(msg, "데스크톱 펫 - 건강")

    def reset_health(self):
        for k in self.health:
            self.health[k] = 0

    # ----- 1초마다
    def second_tick(self):
        self.sec += 1
        if self.sec % 5 == 0:
            self.check_meeting()                        # 1. 회의 감지
        self.pomo_tick()
        self.check_reminders()
        idle = idle_seconds()
        present = idle < AWAY_SECONDS
        if present:
            now = time.time()
            if self.stats.mark_present(now, idle):      # 출퇴근 기록 (오늘 첫 사용 = 출근)
                self.root.after(1500, self.on_first_presence)
            self.check_health()
            if self.sec % 5 == 0:
                self.check_foreground(5)
            if self.sec % 60 == 0:
                self.stats.add("active_min")
                self.check_week_hours()                 # 주 근무 시간 알림
                self.check_due()                        # 마감 알림
                self.check_habits()                     # 습관 저녁 알림
                self.check_heat_suggest()               # 집중 잘 되는 시간
            if self.sec % 7200 == 60:
                self.check_downloads()                  # 다운로드 폴더 (2시간마다)
            self.check_morning()                        # 4. 아침 계획
        if self.pomo_phase == "focus" and self.pomo_paused is None:
            self.stats.add_focus_second(time.time())    # 시간대별 집중 (히트맵)
        self.check_timebox()                            # 오늘 일정 블록
        if self.settings["clip_on"]:
            self.clip.poll()                            # 클립보드 기록
        self.check_typing(idle)                         # 8. 손목 휴식
        if self.meeting and self.sec % 60 == 0:
            self.stats.add("meeting_min")
        # 6. 할 일에 집중한 시간 쌓기
        if self.pomo_phase == "focus" and self.pomo_paused is None and self.pomo_task:
            it = self.todos.get(self.pomo_task)
            if it and not it["done"]:
                it["secs"] = it.get("secs", 0) + 1
                self.stats.add_task(it["text"], 1)
                if self.sec % 30 == 0:
                    self.todos.save()
        self.update_sound()                             # 7. 집중 배경음
        if self.memos.items and self.memo_holder not in self.pets:   # 3. 메모 맡을 친구
            self.memo_holder = self.pick_holder()
        self.check_workday()
        self.update_sign()
        if self.sec % ROLE_TIP_SECONDS == 0:
            self.role_tip()                             # 맡은 일 풍선 도움말
        self.phrase_tip()                               # 명언·영어 회화·책 제목
        self.timer_tick()                               # 빠른 타이머
        if self.sec % 60 == 30:
            self.check_moments()                        # 점심·간식·금요일 한마디
        if self.sec % 60 == 5:
            self.check_weather()                        # 30분마다 날씨
        if self.sec % 60 == 0:
            self.stats.save()
            self.todos.rollover()
        if self.sec % 30 == 0:
            self.refresh_windows_ui()
            for kind in ("habits", "timebox"):
                w = self.ui_windows.get(kind)
                if w and w.alive():
                    w.refresh()
        if self.pomo_phase and self.sec % 5 == 0:
            self.tray.update_menu()            # 트레이 메뉴의 남은 시간 갱신

    # ----- 2. 단축키
    def start_hotkeys(self):
        self.stop_hotkeys()
        self.hotkeys = prod.Hotkeys(lambda key: self.tasks.put(lambda: self.on_hotkey(key)))
        self.hotkeys.start()
        self.hotkeys.ready.wait(2)

    def stop_hotkeys(self):
        if self.hotkeys:
            self.hotkeys.stop()
            self.hotkeys = None

    def on_hotkey(self, key):
        if key == "P":
            if self.pomo_phase is None:
                self.pomo_start(task=self.block_task)    # 지금 시간 블록의 일이 있으면 그 일로
            else:
                self.pomo_toggle_pause()
                h = self.pomo_holder
                if h:
                    h.say("일시정지!" if self.pomo_paused is not None else "다시 시작!", 40)
        elif key == "R":
            self.open_window("reminder")
        elif key == "H":
            self.toggle_visible()
        elif key == "L":
            self.open_window("todo")
        elif key == "S":
            self.open_window("stats")
        elif key == "M":
            self.open_window("memo")
        elif key == "W":
            self.open_workset()
        elif key == "Space":
            self.open_window("launcher")
        elif key == "V":
            self.open_window("clip")
        elif key == "T":
            self.open_window("timebox")

    def apply_settings(self, new):
        old = dict(self.settings)
        self.settings.update(new)
        self.save_settings()
        self.update_sound()
        if new.get("meeting_on") is False and self.meeting:
            self.meeting, self.meeting_apps = False, []
            self.check_fullscreen()
        if new.get("meeting_mode") != old["meeting_mode"]:
            self.check_fullscreen()
        if new.get("clip_on") is False:
            self.clip.clear()                           # 끄면 기록도 바로 비움
        if new.get("hotkeys") != old["hotkeys"]:
            self.start_hotkeys() if new.get("hotkeys") else self.stop_hotkeys()
        for kind in HEALTH:                       # 간격을 바꾸면 새로 셈
            if new.get(f"health_{kind}_min") != old[f"health_{kind}_min"]:
                self.health[kind] = 0
        if self.pomo_phase == "focus" and new.get("pomo_quiet") and not old["pomo_quiet"]:
            self.enter_quiet()
        self.update_sign()
        self.tray.update_menu()

    # ----- 10. 할 일 알림 (8. 반복: 매일/평일/주말/매주/요일)
    def load_reminders(self):
        try:
            with open(REMINDERS_FILE, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return []
        out = []
        for i, d in enumerate(data if isinstance(data, list) else []):
            if isinstance(d, dict) and isinstance(d.get("at"), (int, float)) \
                    and isinstance(d.get("text"), str):
                rep = d.get("repeat")
                if not isinstance(rep, dict):            # 예전 형식: daily True/False
                    rep = {"type": "daily" if d.get("daily") else "none"}
                out.append({"id": i + 1, "at": float(d["at"]), "text": d["text"][:200],
                            "repeat": rep, "pre": bool(d.get("pre"))})
        return out

    def save_reminders(self):
        prod.save_json(REMINDERS_FILE, [{k: r[k] for k in ("at", "text", "repeat", "pre")}
                                        for r in self.reminders])

    def add_reminder(self, at, text, repeat=None):
        if isinstance(repeat, bool) or repeat is None:   # 예전 호출 호환
            repeat = {"type": "daily" if repeat else "none"}
        rid = max((r["id"] for r in self.reminders), default=0) + 1
        # 10분 안쪽으로 남은 알림·'몇 분마다' 알림은 '5분 전 미리 알림'을 건너뜀
        self.reminders.append({"id": rid, "at": at, "text": text, "repeat": repeat,
                               "pre": at - time.time() <= 10 * 60 or repeat.get("type") == "interval"})
        self.save_reminders()
        self.tray.update_menu()
        p = self.pick_holder()
        if p:
            rl = prod.repeat_label(repeat)
            p.say(f"알겠어요! {fmt_when(at)}에 알려 줄게요" + (f" ({rl})" if rl else ""), 110)

    def delete_reminder(self, rid):
        self.reminders = [r for r in self.reminders if r["id"] != rid]
        self.save_reminders()
        self.tray.update_menu()

    def check_reminders(self):
        now, changed = time.time(), False
        for r in list(self.reminders):
            if not r["pre"] and 0 < r["at"] - now <= 5 * 60:      # 5분 전 미리 알림
                r["pre"], changed = True, True
                self.announce_reminder(r, pre=True)
            if now >= r["at"]:
                interval = r["repeat"].get("type") == "interval"
                if interval and self.meeting and r["repeat"].get("skip_meeting"):
                    continue                                     # 회의가 끝나면 그때 알림
                self.announce_reminder(r, missed=now - r["at"] > 120 and not interval)
                changed = True
                if prod.is_repeating(r["repeat"]):               # 반복: 다음 시각으로
                    base = now if interval else r["at"]          # 간격 반복은 울린 때부터 다시 셈
                    r["at"] = prod.next_occurrence(base, r["repeat"], now)
                    r["pre"] = interval or r["at"] - now <= 10 * 60
                else:
                    self.reminders.remove(r)
        if changed:
            self.save_reminders()
            self.tray.update_menu()

    def announce_reminder(self, r, pre=False, missed=False):
        when = fmt_when(r["at"])
        if pre:
            bubble, title = f"5분 뒤 ({when}): {r['text']}", "할 일 알림 - 5분 전"
        elif missed:
            bubble, title = f"놓친 알림 ({when}): {r['text']}", "할 일 알림 - 놓친 알림"
        else:
            bubble, title = f"알림! {r['text']}", f"할 일 알림 - {when}"
        p = self.pick_holder()
        if p:
            if p.act == "sleep":
                p.clear_bubble()
                p.act, p.act_ticks, p.away_sleep = "idle", 40, False
            if not pre:
                p.start_trick("spin")
            p.say(bubble, 330)
            others = [o for o in self.pets if o is not p and not o.auto_hidden
                      and o.state == "ground" and o.act not in ("sleep",)]
            for o in random.sample(others, min(2, len(others))) if not pre else []:
                o.say(random.choice(["알림이에요!", "잊지 마요~", "시간 됐어요!"]), 90)
        self.notify(r["text"], title)

    # ----- 프로그램 실행 (programs.py)
    def program_menu_items(self, act):
        """트레이 '프로그램 실행' 메뉴 (열 때마다 새로 만듦)."""
        for it in list(self.programs.items):
            yield pystray.MenuItem(it["name"].replace("&", "&&"),
                                   act(lambda it=it: self.run_program(it, tell=True)))
        if self.programs.items:
            yield pystray.Menu.SEPARATOR
        yield pystray.MenuItem("프로그램 등록·편집...", act(lambda: self.open_window("programs")))

    def run_program(self, it, tell=False):
        """등록한 프로그램 실행. 실행 담당(없으면 다른 친구)이 말해 줌. 반환: 문제(문자열) 또는 None.
        tell: 문제가 있으면 트레이 알림으로도 알림 (메뉴에서 실행했을 때)."""
        why = self.programs.run(it)
        why = bot.josa(why) if why else None
        p = self.role_pet("run") or self.pick_holder()
        if p:
            if p.act == "sleep":
                p.clear_bubble()
                p.act, p.act_ticks = "idle", 30
            p.say(why.split(":")[0] if why else f"{it['name']} 실행!", 110 if why else 80)
            if not why:
                p.start_sig()
        if why and tell:
            self.notify(why, "데스크톱 펫 - 프로그램 실행")
        return why

    # ----- bash 명령 (shell.py)
    def start_bash(self, cmd, pet, worker=None):
        """bash 명령을 뒤에서 실행하고 끝나면 그 대화에 출력을 적음. 반환: 바로 할 대답."""
        if self.bash_job:
            return f"아직 다른 명령이 돌고 있어요: {self.bash_job.command}\n'bash 중지'라고 하면 멈춰요."
        try:
            # 작업 스레드에서 끝나므로 tk 스레드로 넘김
            self.bash_job = shell.Job(cmd, lambda job: self.tasks.put(lambda: self.bash_done(job, pet, worker)))
        except OSError as e:
            return str(e) if isinstance(e, FileNotFoundError) else f"bash를 실행하지 못했어요: {e.strerror or e}"
        return f"실행 중이에요… (최대 {shell.TIMEOUT}초, 'bash 중지'로 멈춤)"

    def stop_bash(self):
        job = self.bash_job
        if job:
            threading.Thread(target=job.kill, daemon=True).start()
        return bool(job)

    def bash_done(self, job, pet, worker=None):
        if self.bash_job is job:
            self.bash_job = None
        ok = job.code == 0 and not job.why
        self.chat_post(pet, worker, job.report(), "명령 끝!" if ok else "명령이 실패했거나 멈췄어",
                       "데스크톱 펫 - bash")

    def chat_post(self, pet, worker, text, short, title):
        """뒤에서 하던 일의 결과를 그 대화에 적음 (대화 창이 닫혀 있으면 트레이로 알림)."""
        if pet not in self.pets:                      # 캐릭터가 바뀌었으면 같은 대화를 이어받은 펫에게
            pet = next((p for p in self.pets if p.chat_log is pet.chat_log), None)
        if not pet:
            self.notify(short, title)
            return
        who = worker if worker in self.pets else pet
        pet.chat_log.append((who.species, text))
        del pet.chat_log[:-200]
        who.say(short + " 결과는 대화 창에!", 90)
        w = self.chats.get(pet)
        if w and w.alive():
            w.refresh()
        else:
            self.notify(f"{short} {pet.species} 대화 창에서 볼 수 있어요.", title)

    # ----- 인터넷 (net.py)
    def start_net(self, label, work, finish, pet, worker, answer):
        """work 를 뒤에서 하고 finish(결과, 문제) 의 글을 대화에 적음. 반환: 바로 할 대답."""
        if self.net_task:
            return f"아직 {self.net_task.label} 중이에요. 끝나면 다시 말해 주세요."

        def done(task, result, why):                  # 작업 스레드 -> tk 스레드
            self.tasks.put(lambda: self.net_done(task, result, why, finish, pet, worker))
        self.net_task = net.Task(label, work, done)
        return answer

    def net_done(self, task, result, why, finish, pet, worker):
        if self.net_task is task:
            self.net_task = None
        stopped = task.stop.is_set()
        try:
            text = ("멈췄어요.\n" if stopped else "") + finish(result, why)
        except OSError as e:
            text, why = f"파일로 저장하지 못했어요: {e.strerror or e}", "save"
        self.chat_post(pet, worker, text, f"{task.label} " + ("멈췄어" if stopped else "실패했어" if why else "끝!"),
                       f"데스크톱 펫 - {task.label}")

    def stop_net(self):
        if self.net_task:
            self.net_task.stop.set()
        return bool(self.net_task)

    def open_crawl_folder(self):
        return os.path.isdir(net.CRAWL_DIR) and ex.launch(net.CRAWL_DIR)

    def notice_text(self):
        try:
            with open(resource_path("NOTICE.md"), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ("# 저작권 및 비상업적 이용 안내\n개인이 비상업적 목적으로 만든 비공식 프로그램이며 상업용으로 배포하지 않아요.\n"
                    "캐릭터와 상표의 권리는 각 권리자에게 있고, 권리자와 제휴하거나 허락받은 공식 제품이 아니에요.")

    # ----- 화면 캡처 (capture.py)
    def start_capture(self, full=False, pet=None, worker=None):
        """펫과 우리 창을 잠깐 숨기고 화면을 찍음. 반환: 바로 할 대답."""
        if self.capturing:
            return "이미 캡처하는 중이에요."
        self.capturing = True
        was_visible = self.visible
        if was_visible:
            self.set_visible(False)
        hidden = []
        for w in [*self.chats.values(), self.ui_windows.get("captures")]:
            try:
                if w and w.alive() and w.win.state() == "normal":
                    w.win.withdraw()
                    hidden.append(w)
            except tk.TclError:
                pass

        def restore():
            self.picker, self.capturing = None, False
            if was_visible:
                self.set_visible(True)
            for w in hidden:
                if w.alive():
                    w.win.deiconify()

        def done(img):
            restore()
            path = why = None
            try:
                path = cap.save_png(img) if img else None
            except OSError as e:
                why = f"캡처를 저장하지 못했어요: {e.strerror or e}"
            if path:
                self.open_window("captures").refresh(select=path)
            text = why or (f"캡처했어요! 'PDF로 만들어줘'나 '텍스트 추출'이라고 해 보세요.\n저장: {path}" if path
                           else "캡처를 취소했어요.")
            if pet:
                self.chat_post(pet, worker, text, "캡처 실패!" if why else "캡처 끝!" if path else "캡처 취소!", "데스크톱 펫 - 캡처")
            elif why:
                self.notify(why, "데스크톱 펫 - 캡처")

        def shoot():
            if self.closed:
                return
            try:
                shot, origin = cap.grab_screen()
                if full:
                    done(shot)
                else:
                    self.picker = cap.RegionPicker(self.root, shot, origin, done)
            except Exception as e:
                traceback.print_exc()
                restore()
                why = str(e) if isinstance(e, cap.CaptureError) else "화면을 캡처하지 못했어요."
                if pet:
                    self.chat_post(pet, worker, why, "캡처 실패!", "데스크톱 펫 - 캡처")
                else:
                    self.notify(why, "데스크톱 펫 - 캡처")
        self.root.update_idletasks()
        self.root.after(350, shoot)                   # 숨긴 창이 화면에서 사라질 시간
        return "화면 전체를 캡처할게요." if full else "캡처할 영역을 끌어서 골라 주세요. (Esc 취소)"

    def start_ocr(self, path, callback):
        """path 의 글자를 뒤에서 뽑아 callback(글자, 문제). 반환: 바로 할 대답."""
        if self.ocr_task:
            return "아직 다른 글자를 뽑는 중이에요. 끝나면 다시 말해 주세요."

        def finish(task, result, why):
            self.ocr_task = None
            callback(result, why)
        self.ocr_task = net.Task("텍스트 추출", lambda stop: cap.ocr(path),
                                 lambda task, result, why: self.tasks.put(lambda: finish(task, result, why)))
        return "글자를 뽑는 중이에요…"

    def open_capture_folder(self):
        return os.path.isdir(cap.DIR) and ex.launch(cap.DIR)

    def refresh_captures(self):
        w = self.ui_windows.get("captures")
        if w and w.alive():
            w.refresh()

    def after_program_change(self):
        self.tray.update_menu()
        w = self.ui_windows.get("programs")
        if w and w.alive():
            w.refresh()

    def reminder_menu_items(self, act):
        """트레이 '할 일 알림' 메뉴 (열 때마다 새로 만듦)."""
        yield pystray.MenuItem("새 알림 추가...  (Ctrl+Alt+R)", act(self.open_reminder_form))
        yield pystray.Menu.SEPARATOR
        upcoming = sorted(list(self.reminders), key=lambda r: r["at"])
        if not upcoming:
            yield pystray.MenuItem("예정된 알림 없음", None, enabled=False)
        for r in upcoming:
            text = r["text"] if len(r["text"]) <= 24 else r["text"][:23] + "…"
            rl = prod.repeat_label(r["repeat"])
            label = f"{fmt_when(r['at'])}  {text}" + (f"  ({rl})" if rl else "")
            yield pystray.MenuItem(label, pystray.Menu(
                pystray.MenuItem("지우기", act(lambda rid=r["id"]: self.delete_reminder(rid)))))

    def notify(self, text, title="데스크톱 펫"):
        try:
            self.tray.notify(text, title)
        except Exception:
            pass

    # ----- 전투
    def can_battle(self, a, b, forced=False):
        """둘 다 바닥(또는 같은 창 윗면)에서 한가하고, 최근에 안 싸웠으면 가능."""
        if not forced and (not self.settings["battle_on"] or self.quiet() or self.away):
            return False
        for p in (a, b):
            if (p.battle or p.chase or p.ball or p.state != "ground" or p.orient() != "floor"
                    or p.auto_hidden or p.act in ("sleep", "trick", "trickgo", "dizzy")
                    or p.trick_air or (p.battle_cool > 0 and not forced)):
                return False
        return a.ground == b.ground

    def start_battle(self, a, b):
        bt = Battle(self, a, b)
        self.battles.append(bt)
        return bt

    def start_battle_any(self, a=None):
        """메뉴에서: a(없으면 아무나)와 같은 곳에 있는 가장 가까운 친구가 한판."""
        cands = [a] if a else list(self.pets)
        best = None
        for p in cands:
            for o in self.pets:
                if o is not p and self.can_battle(p, o, forced=True):
                    d = abs(o.x - p.x)
                    if best is None or d < best[0]:
                        best = (d, p, o)
        if best:
            self.start_battle(best[1], best[2])
        elif a:
            a.say("같은 곳에 싸울 친구가 없어…", 50)
        else:
            p = self.pick_holder()
            if p:
                p.say("같은 바닥에 있는 친구가 없어요", 50)

    def start_chase(self, it=None):
        """술래잡기 시작. it을 안 주면 아무나 골라 가장 가까운 친구를 쫓게 함."""
        free = [p for p in self.pets if p.state == "ground" and not p.chase and not p.ball
                and not p.auto_hidden and p.act not in ("trick", "dizzy", "sleep")
                and not p.trick_air]
        if it is None:
            if len(free) < 2:
                return False
            it = random.choice(free)
        elif it.chase or it.state != "ground":
            return False
        others = [p for p in free if p is not it]
        if not others:
            it.say("같이 놀 친구가 없어...", 60)
            return False
        ic = it.center()
        runner = min(others, key=lambda p: abs(p.center()[0] - ic[0]) + abs(p.center()[1] - ic[1]))
        game = {"tags": random.randint(3, 6), "ticks": random.randint(700, 1200)}
        it.start_chase(runner, "it", game)
        runner.start_chase(it, "run", game)
        return True

    def wake_all(self):
        for p in self.pets:
            if p.act == "sleep":
                p.clear_bubble()
                p.act, p.act_ticks = "idle", 30

    def clear_pets(self):
        """모두 보내기: 지우지 않고 '쉬는 친구'로 (캐릭터 수를 늘리면 다시 나옴)."""
        for p in list(self.pets):
            self.retire(p)
        self.settings["pet_count"] = 0
        self.save_settings()
        self.save()
        self.tray.update_menu()

    # ----- 캐릭터 수 (기본 3) / 쉬는 친구
    COUNT_CHOICES = (1, 2, 3, 4, 5, 6, 8, 10)

    def retire(self, pet):
        """화면에서 내리고 쉬는 친구 목록 맨 앞에 보관 (레벨·경험치 그대로)."""
        if pet.battle:
            pet.battle.cancel()
        if self.pomo_holder is pet:
            pet.clear_sign()
            self.pomo_holder = None
        w = self.chats.pop(pet, None)
        if w:
            w.close()
        pet.win.destroy()
        if pet in self.pets:
            self.pets.remove(pet)
        self.resting.insert(0, pet.to_dict())
        del self.resting[MAX_RESTING:]

    # ----- 대화 (chatbot.py) / 맡은 일
    def role_name(self, role):
        return "슈퍼 비서" if role == bot.SUPER else bot.ROLES[role][0] + " 담당"

    def role_label(self, pet):
        return self.role_name(pet.role) if pet.role else "아직 없음"

    def super_pet(self):
        return next((p for p in self.pets if p.role == bot.SUPER), None)

    def role_pet(self, role):
        return next((p for p in self.pets if p.role == role), None)

    def assign_roles(self, force=False):
        """화면의 펫에게 맡길 일을 나눔: 슈퍼 비서는 꼭 하나, 나머지는 겹치지 않게 하나씩 (다 찼으면 겹침)."""
        if not self.pets or (getattr(self, "restoring", False) and not force):
            return
        supers = [p for p in self.pets if p.role == bot.SUPER]
        if supers:                                # 여럿이면 원래 슈퍼 비서였던 쪽
            boss = next((p for p in supers if not p.auto_super), supers[0])
        else:
            boss = self.pets[0]
            boss.role, boss.auto_super = bot.SUPER, True
        used = {}
        waiting = []
        for p in self.pets:
            if p is boss:
                continue
            if p.role in bot.ROLES and p.role not in used:
                used[p.role] = 1
            else:
                waiting.append(p)
        for p in waiting:
            role = min(bot.ROLES, key=lambda r: used.get(r, 0))
            p.role, p.auto_super = role, False
            used[role] = used.get(role, 0) + 1
        for w in self.chats.values():
            w.refresh()
        w = self.ui_windows.get("programs")          # '실행 담당 부르기' 단추
        if w and w.alive():
            w.refresh()

    def talkers(self):
        """지금 풍선으로 말을 걸어도 되는 친구들."""
        if (not self.visible or self.away or self.quiet() or self.meeting
                or getattr(self, "restoring", False)):
            return []
        return [p for p in self.pets if not p.auto_hidden and not p.bubble and not p.pages and not p.battle
                and not p.chase and not p.called and p.state == "ground"
                and p.act in ("idle", "walk", "happy") and p.orient() == "floor"
                and not is_outer(p.x - p.cw / 2, p.y - 20)      # 화면 끝이면 풍선이 잘리니 다음에
                and not is_outer(p.x + p.cw / 2, p.y - 20)]

    # ----- 빠른 타이머 (fun.py)
    def start_timer(self, secs, label="타이머", prefer=None, tell=False):
        """팻말을 든 친구가 남은 시간을 보여 주다 끝나면 알림. 반환: 대답."""
        if len(self.timers) >= fun.MAX_TIMERS:
            return f"타이머는 {fun.MAX_TIMERS}개까지예요. '타이머 목록'으로 확인해 주세요."
        if not self.pets:
            if tell:
                self.notify("타이머를 들 친구가 없어요.")
            return "타이머를 들 친구가 없어요."
        self.timer_seq += 1
        t = {"id": self.timer_seq, "label": label, "secs": secs, "end": time.time() + secs, "pet": None}
        t["pet"] = self.timer_holder(prefer)
        self.timers.append(t)
        self.timer_tick(show_only=True)
        if t["pet"]:
            if t["pet"].act == "sleep":
                t["pet"].away_sleep = False
                t["pet"].act, t["pet"].act_ticks = "idle", 40
            t["pet"].start_sig()
        self.tray.update_menu()
        return f"{label} {fun.fmt_dur(secs)} 타이머 시작! 끝나면 알려 줄게요."

    def timer_holder(self, prefer=None):
        busy = {t["pet"] for t in self.timers}
        free = [p for p in self.pets if p not in busy and not p.auto_hidden]
        if prefer in free:
            return prefer
        return next((p for p in free if p is not self.pomo_holder), None) or (free[0] if free else None) \
            or (self.pets[0] if self.pets else None)

    def timer_tick(self, show_only=False):
        now = time.time()
        for t in list(self.timers):
            p = t["pet"]
            if p not in self.pets or (p and p.auto_hidden):      # 든 친구가 쉬러 가거나 숨으면 교대
                if p in self.pets:
                    p.clear_sign()
                t["pet"] = p = self.timer_holder()
            left = t["end"] - now
            if left > 0 or show_only:
                if p:
                    p.set_sign(f"{t['label']} {fun.fmt_left(left)}", TIMER_COLOR)
                continue
            self.timers.remove(t)
            self.tray.update_menu()
            msg = f"{t['label']} 다 됐어요! ({fun.fmt_dur(t['secs'])})"
            try:
                winsound.MessageBeep(0x40)
            except Exception:
                pass
            if p and p in self.pets:
                p.clear_sign()
                if p.act == "sleep":
                    p.away_sleep = False
                    p.act, p.act_ticks = "idle", 60
                p.say(msg, 200)
                p.start_sig()
            if not (p and self.visible and not p.auto_hidden):
                self.notify(msg, "데스크톱 펫 - 타이머")
            self.update_sign()                            # 뽀모도로 팻말이 다시 보이게

    def timer_status(self):
        if not self.timers:
            return "돌고 있는 타이머가 없어요."
        now = time.time()
        return "타이머예요.\n" + "\n".join(f"{i}. {t['label']} {fun.fmt_left(t['end'] - now)} 남음"
                                           + (f" ({t['pet'].species})" if t["pet"] else "") for i, t in enumerate(self.timers, 1))

    def cancel_timer(self, text):
        """'타이머 취소'(하나면 그것, 여럿이면 번호·이름을 물음), '모두', '2번', '라면 타이머 취소'."""
        if not self.timers:
            return "돌고 있는 타이머가 없어요."
        n = bot.number(text)
        if re.search(r"모두|전부|다\s", text) or len(self.timers) == 1 and n is None:
            gone = self.timers[:]
        elif n is not None:
            gone = [self.timers[n - 1]] if 1 <= n <= len(self.timers) else []
            if not gone:
                return f"{n}번 타이머가 없어요.\n" + self.timer_status()
        else:
            gone = [t for t in self.timers if t["label"] != "타이머" and t["label"] in text]
            if not gone:
                return "어떤 타이머를 취소할까요? 번호로 말해 주세요.\n" + self.timer_status()
        for t in gone:
            self.timers.remove(t)
            if t["pet"] in self.pets:
                t["pet"].clear_sign()
        self.update_sign()
        self.tray.update_menu()
        return ", ".join(t["label"] for t in gone) + " 타이머를 취소했어요."

    # ----- 물·스트레칭 (fun.py)
    def health_status(self):
        d = self.stats.day()
        return (f"오늘 물 {d['water']}/{self.settings['water_goal']}잔 · "
                f"스트레칭 {d['stretch']}/{self.settings['stretch_goal']}번")

    def record_health(self, kind, n, pet=None):
        d = self.stats.day()
        goal = self.settings[kind + "_goal"]
        before = d[kind]
        d[kind] = max(0, before + n)
        self.stats.dirty = True
        self.stats.save(force=True)
        if n > 0:                                         # 했으면 그 알림은 처음부터 다시 셈
            self.health["water" if kind == "water" else "posture"] = 0
        name, unit = ("물", "잔") if kind == "water" else ("스트레칭", "번")
        msg = (f"{name} {d[kind]}/{goal}{unit}!" if n > 0 else f"{name} {before - d[kind]}{unit} 뺐어요. 지금 {d[kind]}/{goal}{unit}")
        p = pet if pet in self.pets else (self.role_pet("health") or self.pick_holder())
        if n > 0 and before < goal <= d[kind]:            # 목표 달성: 다 같이 축하
            msg = f"오늘 {name} 목표 {goal}{unit} 달성! 최고예요"
            for q in [q for q in self.pets if not q.auto_hidden and q.state == "ground"]:
                q.act, q.act_ticks = "happy", 60
                q.spawn_fx("confetti")
                q.spawn_fx("hearts")
            if p:
                p.start_trick("spin")
        elif n > 0 and p:
            p.act, p.act_ticks = "happy", 40
            p.spawn_fx("drops" if kind == "water" else "sparkle")
        if p:
            p.say(msg if n < 0 or d[kind] >= goal else msg + (" 잘했어요" if kind == "water" else " 몸이 가벼워졌죠?"), 90)
        self.tray.update_menu()
        return msg if n < 0 or before >= goal or d[kind] < goal else msg

    # ----- 시간 반응·날씨 (fun.py)
    def check_moments(self):
        if not self.settings["moments_on"]:
            return
        ready = self.talkers()
        due, today = fun.due_moments(time.localtime(), self.settings["moment_last"])
        if not due or not ready:
            return
        name, _, _, _, _, _, lines, sig = due[0]
        p = random.choice(ready)
        p.say(random.choice(lines), 160)
        if sig:
            p.start_sig()
        self.settings["moment_last"] = dict(self.settings["moment_last"], **{name: today})
        self.save_settings()

    def check_weather(self, force=False, done=None):
        """30분마다 날씨를 뒤에서 가져와 반응. done(문제) 는 끝났을 때."""
        if not (self.settings["weather_on"] and self.settings["net_on"]) or self.weather_task:
            if done and not self.weather_task:
                done("날씨 기능이나 인터넷 기능이 꺼져 있어요. 트레이 설정에서 켜 주세요.")
            return False
        if not force and time.time() - self.weather_at < 1800:
            return False
        lat, lon = self.settings["weather_lat"], self.settings["weather_lon"]

        def finish(task, result, why):
            self.weather_task = None
            self.weather_at = time.time()
            if result:
                self.weather = result
                self.react_weather()
            if done:
                done(why)
        self.weather_task = net.Task("날씨", lambda stop: fun.weather(lat, lon),
                                     lambda task, result, why: self.tasks.put(lambda: finish(task, result, why)))
        return True

    def react_weather(self):
        mood, line = fun.weather_mood(self.weather)
        if mood == self.weather_mood:
            return
        self.weather_mood = mood
        ready = self.talkers()
        if line and ready:
            p = random.choice(ready)
            p.say(line, 160)
            if mood in ("hot", "cold", "storm"):
                p.spawn_fx("drops" if mood == "hot" else "flakes" if mood == "cold" else "zap")

    def weather_report(self, pet, worker, tell=False):
        """대화·메뉴의 '오늘 날씨'. 10분 안에 가져온 게 있으면 바로, 아니면 가져와서 대화에 적음."""
        place = self.settings["weather_place"]
        if self.weather and time.time() - self.weather_at < 600:
            text = fun.describe(self.weather, place) + f"\n({fun.CREDIT})"
            if tell:
                self.notify(text, "데스크톱 펫 - 날씨")
            return text

        def done(why):
            text = why or fun.describe(self.weather, place) + f"\n({fun.CREDIT})"
            if pet:
                self.chat_post(pet, worker, text, "날씨 " + ("못 가져왔어" if why else "알려 줄게!"), "데스크톱 펫 - 날씨")
            elif tell:
                self.notify(text, "데스크톱 펫 - 날씨")
        if not self.check_weather(force=True, done=done):
            return "날씨 기능이나 인터넷 기능이 꺼져 있어요. 트레이 설정에서 켜 주세요." \
                if not (self.settings["weather_on"] and self.settings["net_on"]) else "날씨를 가져오는 중이에요…"
        return f"{place} 날씨를 가져오는 중이에요…"

    def set_weather_place(self, name, pet, worker):
        if not self.settings["net_on"]:
            return "인터넷 기능이 꺼져 있어요. 트레이 설정에서 켜 주세요."

        def finish(task, result, why):
            if result:
                label, lat, lon = result
                self.settings.update(weather_place=label, weather_lat=lat, weather_lon=lon)
                self.save_settings()
                self.weather, self.weather_at, self.weather_mood = None, 0.0, None
                text = f"날씨 지역을 '{label}'(으)로 바꿨어요."
                self.check_weather(force=True)
            else:
                text = why
            if pet:
                self.chat_post(pet, worker, text, "지역 " + ("바꿨어!" if result else "못 찾았어"), "데스크톱 펫 - 날씨")
        net.Task("지역 찾기", lambda stop: fun.find_place(name),
                 lambda task, result, why: self.tasks.put(lambda: finish(task, result, why)))
        return f"'{name}' 지역을 찾는 중이에요…"

    # ----- 명언·영어 회화·책 제목 (phrases.py)
    def phrase_tip(self):
        """정한 시간마다 아무 친구나 하나를 들려줌 (켜 둔 종류 중에서)."""
        if not self.settings["phrase_on"] or time.time() - self.phrase_at < self.settings["phrase_sec"]:
            return
        kinds = [k for k in ph.KINDS if self.settings["phrase_" + k]]
        ready = self.talkers()
        got = self.phrases.pick(kinds) if kinds and ready else None
        if got:
            self.phrase_at = time.time()
            random.choice(ready).say_long(ph.show(*got))

    def phrase_now(self, kind=None, it=None, pet=None):
        """바로 들려줌 (it 를 주면 그것). 들려줬으면 True."""
        pet = pet if pet in self.pets else None
        pet = pet or next(iter(random.sample(self.talkers(), 1) if self.talkers() else []), None) or self.pick_holder()
        got = (kind, it) if it else self.phrases.pick([kind] if kind else list(ph.KINDS))
        if not pet or not self.visible:
            return False
        if pet.act == "sleep":
            pet.away_sleep = False
            pet.act, pet.act_ticks = "idle", 60
        pet.say_long(ph.show(*got) if got else "아직 등록한 것이 없어. '등록·편집'에서 넣어 줘!")
        self.phrase_at = time.time()
        return bool(got)

    def set_phrase_sec(self, n):
        self.settings["phrase_sec"] = n
        self.save_settings()
        self.tray.update_menu()

    def refresh_phrases(self):
        w = self.ui_windows.get("phrases")
        if w and w.alive():
            w.refresh()

    def role_tip(self):
        """한 마리씩 돌아가며 맡은 일을 풍선으로. 같은 친구는 차례마다 '맡은 일' / '이렇게 말해 보세요'를 번갈아.
        집중·회의·자리 비움이거나, 자는 중·바쁜 중·다른 말을 하는 중인 친구는 건너뜀."""
        ready = [p for p in self.talkers() if p.role] if self.settings["role_tips"] else []
        if not ready:
            return
        p = min(ready, key=lambda q: q.tip_at)           # 가장 오래전에 말한 친구 차례
        p.tip_at = time.time()
        p.tip_n += 1
        if p.tip_n % 2:
            p.say(f"나는 {self.role_label(p)}!" if p.role == bot.SUPER
                  else f"나는 {self.role_label(p)}이야!", ROLE_TIP_TICKS)
        else:
            hints = bot.SUPER_HINTS if p.role == bot.SUPER else bot.ROLES[p.role][2]
            hint = hints[(p.tip_n // 2 - 1) % len(hints)].strip().rstrip(":")
            p.say(f"나를 클릭해서 '{hint}' 하고 말해 봐!", ROLE_TIP_TICKS)

    def give_role(self, pet, role):
        """맡은 일 바꾸기: 그 일을 하던 친구와 서로 바꿈."""
        if pet not in self.pets or pet.role == role:
            return
        other = self.role_pet(role)
        if other:
            other.role = pet.role
            other.auto_super = False
        pet.role, pet.auto_super = role, False
        self.assign_roles()
        pet.say(f"이제 {self.role_label(pet)}이에요!", 70)
        self.save()

    def summon(self, species=None, role=None):
        """화면에 없는 친구를 데려옴 (캐릭터 수가 하나 늘어남). 못 데려오면 None."""
        if len(self.pets) >= 20:
            return None
        ok = set(self.char_list())
        i = next((i for i, d in enumerate(self.resting) if d["species"] in ok
                  and (d["species"] == species if species else d.get("role") == role)), None)
        saved = self.resting.pop(i) if i is not None else None
        if not saved and not species:
            species = self.new_species()
        self.add_pet(species, saved)
        p = self.pets[-1]
        if role and p.role != role:
            p.role, p.auto_super = role, False
            self.assign_roles()
        self.save()
        return p

    def work_area(self, x, y):
        return monitor_info(x, y)[1]

    def open_chat(self, pet):
        if pet not in self.pets:
            return
        if pet.role is None:
            self.assign_roles(force=True)
        w = self.chats.get(pet)
        if w and w.alive():
            w.show()
            w.entry.focus_set()
            return
        for p, old in list(self.chats.items()):         # 닫힌 창 정리
            if not old.alive():
                del self.chats[p]
        self.chats[pet] = bot.ChatWindow(self, pet)

    def open_super_chat(self):
        if not self.pets:
            self.notify("화면에 친구가 없어요. '친구 추가'로 먼저 불러 주세요.")
            return
        if not self.visible:
            self.set_visible(True)
        self.assign_roles(force=True)
        self.open_chat(self.super_pet())

    def chat_send(self, pet, text):
        if pet not in self.pets:
            return
        pet.chat_log.append((None, text))
        try:
            answers = pet.brain.handle(text, pet.role, pet)
        except Exception:
            traceback.print_exc()
            answers = [(None, "앗, 처리하다가 문제가 생겼어요. 다르게 말해 주세요.")]
        for who, answer in answers:
            pet.chat_log.append(((who or pet).species, answer))
        del pet.chat_log[:-200]
        if pet in self.pets:
            if answers:
                first = answers[0][1].split("\n")[0]
                pet.say(first if len(first) <= 40 else first[:39] + "…", 90)
            if time.time() - pet.chat_exp_at >= 60:      # 대화하면 조금 자람 (1분에 한 번)
                pet.chat_exp_at = time.time()
                pet.gain_exp(EXP["chat"])
            w = self.chats.get(pet)
            if w:
                w.refresh()

    # ----- 캐릭터 그룹
    def char_list(self):
        """지금 고른 그룹의 캐릭터들."""
        return group_chars(self.settings["char_group"])

    def group_choices(self):
        """[(설정값, 메뉴 글)] 그룹들 + 모두 섞기."""
        out = [(g["id"], f"{g['name']} ({len(g['chars'])})") for g in CHAR_GROUPS]
        return out + [(GROUP_ALL, f"모두 섞기 ({len(CHAR_LIST)})")]

    def group_name(self):
        gid = self.settings["char_group"]
        return next((g["name"] for g in CHAR_GROUPS if g["id"] == gid), "모두 섞기")

    def take_resting(self):
        """쉬는 친구 중 지금 그룹에 속한 첫 친구를 꺼냄 (없으면 None)."""
        allowed = set(self.char_list())
        for i, d in enumerate(self.resting):
            if d["species"] in allowed:
                return self.resting.pop(i)
        return None

    def set_group(self, gid):
        """그룹을 바꿈: 다른 그룹 친구들은 쉬러 가고(레벨 그대로), 이 그룹 친구들이 같은 수만큼 나옴."""
        if gid == self.settings["char_group"]:
            return
        self.settings["char_group"] = gid
        self.save_settings()
        allowed = set(self.char_list())
        for p in list(self.pets):
            if p.species not in allowed:
                self.retire(p)
        if not self.visible:
            self.set_visible(True)
        self.assign_roles()
        self.adjust_pet_count()
        try:
            self.tray.icon = tray_icon_image(names=self.char_list())
        except Exception:
            traceback.print_exc()
        self.tray.update_menu()

    def new_species(self):
        """아직 화면에 없는 캐릭터 중에서 하나 (지금 그룹에서)."""
        shown = {p.species for p in self.pets}
        names = self.char_list()
        return random.choice([c for c in names if c not in shown] or names)

    def set_pet_count(self, n):
        self.settings["pet_count"] = n
        self.save_settings()
        self.adjust_pet_count()
        self.tray.update_menu()

    def adjust_pet_count(self):
        """설정한 수에 맞게: 많으면 나중에 온 친구부터 쉬게, 적으면 쉬던 친구부터 데려옴."""
        n = self.settings["pet_count"]
        while len(self.pets) > n:
            p = self.pets[-1]
            p.say("잠깐 쉬러 갈게~", 30)
            self.retire(p)
        self.assign_roles()
        for i in range(n - len(self.pets)):     # 하나씩 시간차로 등장 (나올 때 다시 확인)
            self.root.after(i * 400, self.fill_one)
        self.save()

    def fill_one(self):
        """캐릭터 수가 모자라면 한 명 데려옴: 지금 그룹의 쉬던 친구 -> 없으면 새 캐릭터.
        (그 사이 그룹이나 수가 바뀌었어도 지금 설정 기준으로)"""
        if len(self.pets) >= self.settings["pet_count"]:
            return
        d = self.take_resting()
        if d is not None:
            self.add_pet(saved=d, count=False)
        else:
            self.add_pet(self.new_species(), count=False)

    # ----- 저장 / 불러오기
    def clean_pet(self, d):
        """저장된 친구 하나 검사. 예전 도트 동물은 새 그림 캐릭터로 (레벨·경험치는 그대로)."""
        if isinstance(d, dict) and IMAGE_CHARS and d.get("species") in OLD_TO_NEW \
                and OLD_TO_NEW[d["species"]] in SPECIES:
            d = dict(d, species=OLD_TO_NEW[d["species"]], coat={})
        if (isinstance(d, dict) and d.get("species") in SPECIES
                and isinstance(d.get("coat"), dict)
                and all(isinstance(v, str) for v in d["coat"].values())):
            return d
        return None

    def load(self):
        """(화면에 나올 친구들, 쉬는 친구들). 예전 형식(목록 하나)도 읽음."""
        try:
            with open(SAVE_FILE, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return [], []
        if isinstance(data, dict):
            active, resting = data.get("active", []), data.get("resting", [])
        else:
            active, resting = data, []
        clean = lambda lst: [d for d in map(self.clean_pet, lst if isinstance(lst, list) else []) if d]
        return clean(active)[:20], clean(resting)[:MAX_RESTING]

    def done_restoring(self):
        self.restoring = False
        self.assign_roles()
        self.save()

    def save(self):
        if getattr(self, "restoring", False):
            return
        try:
            os.makedirs(os.path.dirname(SAVE_FILE), exist_ok=True)
            tmp = SAVE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"active": [p.to_dict() for p in self.pets],
                           "resting": self.resting}, f, ensure_ascii=False, indent=1)
            os.replace(tmp, SAVE_FILE)
        except OSError:
            traceback.print_exc()

    def toggle_autostart(self):
        set_autostart(not autostart_enabled())
        self.tray.update_menu()

    def refresh_windows(self):
        self.windows = enum_windows()
        self.z_index = {h: i for i, (h, _) in enumerate(self.windows)}

    def occluded(self, idx, x, top):
        """idx번 창의 (x, top) 지점을 더 앞의 창이 가리고 있는가."""
        return self.occluded_pt(idx, x, top + 3)

    def occluded_pt(self, idx, x, y):
        for j in range(idx):
            l, t, r, b = self.windows[j][1]
            if l <= x <= r and t <= y <= b:
                return True
        return False

    def find_side(self, x, y, nx, d, exclude, pet):
        """(x, y)에서 d 방향으로 걷다가 nx까지 가는 사이에 부딪히는 창 옆면.
        반환: (hwnd, 옆면 x, rect, 붙을 y) 또는 None."""
        SPR_W, SPR_H, CORNER = pet.sw, pet.sh, pet.corner   # 펫 크기(성장 단계)별
        front, nfront = x + d * SPR_W / 2, nx + d * SPR_W / 2
        lo, hi = min(front, nfront), max(front, nfront)
        for i, (h, (l, t, r, b)) in enumerate(self.windows):
            if h == exclude:
                continue
            sx = l if d > 0 else r
            if not lo <= sx <= hi:
                continue
            if t > y - SPR_H - 40 or b < y - SPR_H:  # 낮은 창이거나 발보다 한참 위에 떠 있음
                continue
            sy = min(y, b) - CORNER                  # 창 아래가 살짝 떠 있으면 폴짝
            if self.occluded_pt(i, sx + (3 if d > 0 else -3), sy):
                continue
            return h, sx, (l, t, r, b), sy
        return None

    def find_landing(self, x, y0, y1):
        _, work = monitor_info(x, y0)
        best = ("floor", None, work[3], None) if y1 >= work[3] else None
        for i, (hwnd, rect) in enumerate(self.windows):
            l, t, r, b = rect
            if not (l + 6 <= x <= r - 6 and y0 <= t <= y1):
                continue
            if best and t >= best[2]:
                continue
            mon, _ = monitor_info(x, t + 1)
            if t < mon[1] + SPR_H:      # 최대화 창 위는 화면 밖이라 패스
                continue
            if not self.occluded(i, x, t):
                best = ("win", hwnd, t, rect)
        return best

    def loop(self):
        self.n += 1
        try:
            while True:
                try:
                    task = self.tasks.get_nowait()
                except queue.Empty:
                    break
                task()
            if self.closed:
                return
            now = time.time()
            if now - self.last_second >= 1:     # 1초마다: 타이머·알림·기록 (숨겨져 있어도)
                self.last_second = now
                self.second_tick()
            if not self.visible:
                for layer in self.snow:
                    if not layer.hidden:
                        layer.set_visible(False)
                self.root.after(TICK * 5, self.loop)
                return
            if self.n % 5 == 0:
                self.refresh_windows()
            if self.n % 30 == 0:                # 1초마다: 전체 화면·자리 비움 확인
                self.check_fullscreen()
                self.check_away()
            if self.n % 70 == 0:                # 겹치는 순서: 눈 < 공 < 펫
                for w in [w for l in self.snow for w in l.wins] + [b.win for b in self.balls]:
                    h = user32.GetParent(w.winfo_id()) or w.winfo_id()
                    user32.SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0,
                                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
                for p in self.pets:
                    p.keep_on_top()
            if self.n % 1000 == 0:              # 30초마다 자동 저장
                self.save()
            if self.n % 18000 == 0 and self.settings["season"] == "auto":
                snow, hat = season_now("auto")  # 날짜가 바뀌어 계절이 바뀌었으면 반영
                if (snow, hat) != (self.snow_on, self.hat_on):
                    self.set_season("auto")
            if not self.away and not self.quiet() and random.random() < 1 / 1500:
                self.start_chase()                              # 가끔 저절로 술래잡기
            if self.n % 20 == 0 and not self.quiet() and random.random() < 0.3:
                # 공 근처 친구 부르기
                for b in self.balls:
                    if not b.hidden:
                        self.call_ball_friends(b)
            for b in list(self.balls):
                if not b.hidden:
                    b.update()
            if self.snow:                       # 모니터별 눈을 한 틱에 하나씩 번갈아 갱신
                self.snow[self.n % len(self.snow)].update(len(self.snow))
            for p in list(self.pets):
                if not p.auto_hidden:
                    p.update()
                if p.battle_cool > 0:
                    p.battle_cool -= 1
            for bt in list(self.battles):       # 전투는 펫들이 움직인 뒤에 진행
                if not bt.update() and bt in self.battles:
                    self.battles.remove(bt)
        except Exception:
            traceback.print_exc()
        self.root.after(TICK, self.loop)

    def change_char(self, pet, name):
        """친구의 캐릭터만 바꿈 (레벨·경험치·위치는 그대로)."""
        if pet not in self.pets or name not in SPECIES:
            return
        if pet.battle:
            pet.battle.cancel()
        d = dict(pet.to_dict(), species=name, coat={})
        x, y, ground, state, grnd_left = pet.x, pet.y, pet.ground, pet.state, pet.ground_left
        holder = self.pomo_holder is pet
        i = self.pets.index(pet)
        pet.win.destroy()
        new = Pet(self, None, d)
        new.x, new.y, new.ground, new.state, new.ground_left = x, y, ground, state, grnd_left
        new.act, new.act_ticks = "happy", 50
        self.pets[i] = new
        new.auto_super, new.chat_log, new.brain = pet.auto_super, pet.chat_log, pet.brain
        chat = self.chats.pop(pet, None)               # 열린 대화는 그대로 이어감
        if chat:
            chat.pet, self.chats[new] = new, chat
            chat.refresh()
        for p in self.pets:
            if p.called is pet:
                p.called = new
        if holder:
            self.pomo_holder = new
        new.place()
        new.say(f"{new.hello} 나는 {char_label(name)}!", 80)
        self.update_sign()
        self.save()

    def add_pet(self, species=None, saved=None, count=True):
        """count=True: 직접 친구를 추가한 것이니 캐릭터 수 설정도 하나 늘림."""
        if not self.visible:
            self.set_visible(True)
        if len(self.pets) < 20:
            self.pets.append(Pet(self, species, saved))
            self.assign_roles()
            if count:
                self.settings["pet_count"] = len(self.pets)
                self.save_settings()
                self.tray.update_menu()
            self.save()

    def remove_pet(self, pet):          # 쉬는 친구로 보관, 캐릭터 수도 하나 줄임
        self.retire(pet)
        self.assign_roles()
        self.settings["pet_count"] = len(self.pets)
        self.save_settings()
        self.save()
        self.tray.update_menu()

    def quit(self):
        self.save()
        self.stats.save(force=True)
        if self.bash_job:
            self.bash_job.kill()
        self.stop_net()
        self.stop_hotkeys()
        try:
            winsound.PlaySound(None, 0)                 # 배경음 끄기
        except Exception:
            pass
        self.closed = True
        try:
            self.tray.stop()
        except Exception:
            pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


# ---------------------------------------------------------------- 자동 실행 --
def launch_command():
    if getattr(sys, "frozen", False):          # PyInstaller exe
        return f'"{sys.executable}"'
    exe = sys.executable
    pythonw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pythonw):
        exe = pythonw
    return f'"{exe}" "{os.path.abspath(__file__)}"'


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


def already_running():
    """한 번에 하나만 실행 (이미 실행 중이면 True)."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    global _MUTEX
    _MUTEX = k32.CreateMutexW(None, False, "Local\\DesktopPets_SingleInstance")
    return ctypes.get_last_error() == 183      # ERROR_ALREADY_EXISTS


if __name__ == "__main__":
    if already_running():
        user32.MessageBoxW(None, "데스크톱 펫이 이미 실행 중이에요.\n트레이 아이콘을 확인해 주세요.",
                           "데스크톱 펫", 0x40)
    else:
        App().run()
