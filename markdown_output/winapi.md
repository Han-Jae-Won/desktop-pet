# winapi.py

## 파일 정보
- 파일명: winapi.py
- 언어: Python
- 원본 파일: winapi.py

## 소스 코드

````python
"""Win32 도우미: 창 목록, 모니터, 입력 없는 시간, 전체 화면 감지"""
import ctypes
import os
from ctypes import wintypes as wt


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
````
