"""
보조 창 제목 표시줄을 더블클릭하면 다음 모니터로 옮기기 (모니터가 여럿일 때만).

- 모니터는 왼쪽 -> 오른쪽(같으면 위 -> 아래) 순서로 돌아가며, 마지막 다음은 처음으로
- 창 크기는 그대로, 다음 모니터 작업 영역의 같은 상대 위치에. 작은 모니터에 안 들어가면 맞게 줄였다가,
  다시 큰 모니터로 가면 원래 크기로 되돌림. 최대화된 창은 최대화된 채로 옮김
- 모니터가 하나면 Windows 기본 동작(최대화/복원) 그대로
- tk 는 제목 표시줄(비클라이언트 영역) 이벤트를 받지 못해서, 창의 Win32 메시지 처리 함수를 감싸 WM_NCLBUTTONDBLCLK 만 가로챔.
  옮기기는 SetWindowPos 로 (사용자가 끌어서 옮긴 것과 같아서 tk 도 자기 위치를 맞춤)
"""
import ctypes
import time
from ctypes import wintypes as wt

from winapi import RECT, all_monitors, monitor_info

user32 = ctypes.windll.user32
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.CallWindowProcW.restype = LRESULT
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_void_p]
user32.SetWindowLongPtrW.restype = ctypes.c_void_p
user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND
user32.IsZoomed.argtypes = [wt.HWND]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]

GWLP_WNDPROC = -4
WM_NCLBUTTONDBLCLK, WM_NCDESTROY = 0x00A3, 0x0082
HTCAPTION = 2
SW_RESTORE, SW_MAXIMIZE = 9, 3
SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x0001, 0x0004, 0x0010

_hooks = {}                      # hwnd -> (새 처리 함수, 원래 처리 함수)  (콜백이 사라지지 않게 붙잡아 둠)
_owners = {}                     # hwnd -> 옮길 때 moved_at 을 적어 줄 객체 (크기 자동 기억을 잠깐 쉬게)
_want = {}                       # hwnd -> 작은 모니터에 맞추느라 줄이기 전 크기 (w, h)
MARGIN = 8


def monitors():
    """[(전체 영역, 작업 영역)] 왼쪽 -> 오른쪽, 위 -> 아래 순서."""
    out = []
    for l, t, r, b in sorted(all_monitors(), key=lambda m: (m[0], m[1])):
        full, work = monitor_info((l + r) // 2, (t + b) // 2)
        out.append((tuple(full), tuple(work)))
    return out


def next_place(rect, mons, want=None):
    """창 rect(왼, 위, 오른, 아래)를 다음 모니터로 옮길 (왼, 위, 폭, 높이, 다음 모니터 순번). 모니터가 하나면 None.
    want: 줄이기 전 원래 크기 (다음 모니터에 들어가면 그 크기로)."""
    if len(mons) < 2:
        return None
    l, t, r, b = rect
    w, h = r - l, b - t
    cx, cy = (l + r) / 2, (t + b) / 2
    cur = next((i for i, (f, _) in enumerate(mons) if f[0] <= cx < f[2] and f[1] <= cy < f[3]), None)
    if cur is None:                                # 가운데가 어느 모니터에도 없으면 가장 가까운 모니터
        cur = min(range(len(mons)), key=lambda i: abs((mons[i][0][0] + mons[i][0][2]) / 2 - cx)
                  + abs((mons[i][0][1] + mons[i][0][3]) / 2 - cy))
    nxt = (cur + 1) % len(mons)
    (wl, wt_, wr, wb), (nl, nt, nr, nb) = mons[cur][1], mons[nxt][1]
    # 지금 작업 영역 안에서의 상대 위치(0~1)를 다음 작업 영역에 그대로
    fx = (l - wl) / max(1, (wr - wl) - w) if (wr - wl) > w else 0.5
    fy = (t - wt_) / max(1, (wb - wt_) - h) if (wb - wt_) > h else 0.5
    fx, fy = min(1.0, max(0.0, fx)), min(1.0, max(0.0, fy))
    ww, wh = want or (w, h)
    w, h = min(ww, (nr - nl) - 2 * MARGIN), min(wh, (nb - nt) - 2 * MARGIN)   # 넘치면 줄임
    x = nl + fx * max(0, (nr - nl) - w)
    y = nt + fy * max(0, (nb - nt) - h)
    return int(x), int(y), int(w), int(h), nxt


def move_to_next_monitor(hwnd):
    """hwnd(최상위 창)를 다음 모니터로. 옮겼으면 True."""
    mons = monitors()
    if len(mons) < 2:
        return False
    zoomed = bool(user32.IsZoomed(hwnd))
    if zoomed:
        user32.ShowWindow(hwnd, SW_RESTORE)
    r = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    cur = (r.right - r.left, r.bottom - r.top)
    want = _want.get(hwnd) or cur
    place = next_place((r.left, r.top, r.right, r.bottom), mons, want)
    if not place:
        return False
    x, y, w, h, _ = place
    if (w, h) == tuple(want):
        _want.pop(hwnd, None)                          # 원래 크기로 돌아옴
    else:
        _want[hwnd] = tuple(want)                      # 작은 모니터라 줄임: 원래 크기를 기억
    owner = _owners.get(hwnd)
    if owner is not None:
        owner.moved_at = time.monotonic()
    flags = SWP_NOZORDER | SWP_NOACTIVATE | (SWP_NOSIZE if (w, h) == cur else 0)
    user32.SetWindowPos(hwnd, None, x, y, w, h, flags)
    if zoomed:
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
    return True


def hook(win, owner=None):
    """tk Toplevel 에 '제목 표시줄 더블클릭 = 다음 모니터' 를 붙임. 실패하면 조용히 넘어감.
    owner: 옮길 때마다 owner.moved_at(time.monotonic) 을 적어 줌."""
    try:
        win.update_idletasks()
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
    except Exception:
        return False
    if owner is not None:
        _owners[hwnd] = owner
    if hwnd in _hooks:
        return True

    def proc(h, msg, wp, lp):
        old = _hooks[h][1] if h in _hooks else None
        try:
            if msg == WM_NCLBUTTONDBLCLK and wp == HTCAPTION and move_to_next_monitor(h):
                return 0
        except Exception:
            pass
        if msg == WM_NCDESTROY and h in _hooks:          # 창이 사라지면 원래대로 돌려놓고 놓아 줌
            user32.SetWindowLongPtrW(h, GWLP_WNDPROC, old)
            res = user32.CallWindowProcW(old, h, msg, wp, lp)
            _hooks.pop(h, None)
            _owners.pop(h, None)
            _want.pop(h, None)
            return res
        return user32.CallWindowProcW(old, h, msg, wp, lp)

    cb = WNDPROC(proc)
    _hooks[hwnd] = (cb, None)
    old = user32.SetWindowLongPtrW(hwnd, GWLP_WNDPROC, ctypes.cast(cb, ctypes.c_void_p))
    if not old:
        _hooks.pop(hwnd, None)
        return False
    _hooks[hwnd] = (cb, old)
    return True
