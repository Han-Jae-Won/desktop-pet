"""
바탕화면 빈 곳 더블클릭 알아채기 (펫 멈추기 / 다시 움직이기).

- 따로 도는 스레드가 왼쪽 버튼 상태를 봄 (마우스 훅을 걸지 않아서 다른 프로그램 입력을 늦추지 않음)
  · 마우스가 움직이거나 눌리면 10ms 마다, 2초 넘게 가만히 있으면 50ms, 30초 넘으면 100ms 마다
  · 느리게 볼 때 놓친 짧은 누름은 GetAsyncKeyState 의 '그새 눌렸음' 표시로 잡음
- 누른 곳이 바탕화면(Progman/WorkerW 안의 아이콘 목록)이고, 더블클릭 시간·거리 안에 두 번 눌렸으며,
  두 번째로 뗀 뒤 아이콘이 하나도 선택되어 있지 않으면 = 빈 곳 더블클릭
  (아이콘을 더블클릭하면 그 아이콘이 선택되므로 건너뜀)
"""
import ctypes
import threading
import time
from ctypes import wintypes as wt

user32 = ctypes.windll.user32
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.GetAncestor.restype = wt.HWND
user32.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT, wt.UINT,
                                       ctypes.POINTER(ctypes.c_size_t)]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]

VK_LBUTTON = 0x01
LVM_GETSELECTEDCOUNT = 0x1032
SMTO_ABORTIFHUNG = 0x0002
GA_ROOT = 2
DESKTOP_ROOTS = {"Progman", "WorkerW"}


def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, buf, 64)
    return buf.value


def desktop_list_at(x, y):
    """(x, y) 가 바탕화면이면 (아이콘 목록 창 또는 None, True), 아니면 (None, False)."""
    hwnd = user32.WindowFromPoint(wt.POINT(int(x), int(y)))
    if not hwnd:
        return None, False
    cls = class_name(hwnd)
    root = user32.GetAncestor(hwnd, GA_ROOT)
    if class_name(root) not in DESKTOP_ROOTS:
        return None, False
    if cls == "SysListView32" and class_name(user32.GetParent(hwnd)) == "SHELLDLL_DefView":
        return hwnd, True
    if cls in ("SHELLDLL_DefView", "Progman", "WorkerW"):
        return None, True                               # 아이콘을 숨긴 바탕화면
    return None, False


def selected_icons(listview):
    """바탕화면에서 선택된 아이콘 수 (모르면 0)."""
    if not listview:
        return 0
    out = ctypes.c_size_t(0)
    if not user32.SendMessageTimeoutW(listview, LVM_GETSELECTEDCOUNT, 0, 0, SMTO_ABORTIFHUNG, 200,
                                      ctypes.byref(out)):
        return 0
    return int(out.value)


class DesktopDoubleClick:
    """바탕화면 빈 곳을 더블클릭하면 on_double() 을 부름 (이 스레드에서. 받는 쪽이 tk 스레드로 넘길 것)."""
    POLL = 0.01                                         # 마우스를 쓰는 중
    POLL_IDLE = ((30.0, 0.1), (2.0, 0.05))              # (가만히 있은 초, 간격)

    def __init__(self, on_double):
        self.on_double = on_double
        self.running = False
        self.thread = None

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False

    def work(self):
        dbl_time = user32.GetDoubleClickTime() / 1000.0
        dx, dy = max(4, user32.GetSystemMetrics(36)), max(4, user32.GetSystemMetrics(37))   # SM_CXDOUBLECLK
        was_down = False
        last = None                                     # 앞선 누름 (시각, x, y)
        armed = None                                    # 두 번째 누름: 뗄 때 확인
        pt = wt.POINT()
        last_pos, still_since = None, time.time()
        while self.running:
            state = user32.GetAsyncKeyState(VK_LBUTTON)
            down = bool(state & 0x8000)
            user32.GetCursorPos(ctypes.byref(pt))
            now = time.time()
            if (pt.x, pt.y) != last_pos or down or was_down or state & 1:
                last_pos, still_since = (pt.x, pt.y), now
            if not down and not was_down and state & 1:  # 느리게 보는 사이 눌렀다 뗌
                self.press(pt, now, dbl_time, dx, dy, last, armed)
                last, armed = self.pressed
                if armed is not None:
                    (lv,), armed = armed, None
                    self.release(lv)
            elif down and not was_down:
                self.press(pt, now, dbl_time, dx, dy, last, armed)
                last, armed = self.pressed
            elif was_down and not down and armed is not None:
                (lv,), armed = armed, None
                self.release(lv)
            was_down = down
            time.sleep(self.interval(now - still_since))

    def interval(self, still):
        for secs, gap in self.POLL_IDLE:
            if still >= secs:
                return gap
        return self.POLL

    def press(self, pt, now, dbl_time, dx, dy, last, armed):
        """누름 하나를 반영. 결과 (last, armed) 는 self.pressed 에."""
        lv, on_desk = desktop_list_at(pt.x, pt.y)
        if not on_desk:
            last = armed = None
        elif last and now - last[0] <= dbl_time and abs(pt.x - last[1]) <= dx and abs(pt.y - last[2]) <= dy:
            armed, last = (lv,), None
        else:
            last, armed = (now, pt.x, pt.y), None
        self.pressed = (last, armed)

    def release(self, lv):
        time.sleep(0.06)                                # 바탕화면이 선택을 바꿀 틈
        if selected_icons(lv) == 0:
            try:
                self.on_double()
            except Exception:
                pass
