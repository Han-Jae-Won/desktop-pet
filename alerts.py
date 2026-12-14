"""
알림 팝업: 할 일 알림·타이머가 울리면 화면 오른쪽 아래에 작은 창을 띄움 (5분 뒤·10분 뒤 미루기 단추).

- 펫을 숨겼거나 펫이 다른 모니터에 있어도 보임
- 전체 화면(게임·발표) 중에는 띄우지 않고 기다렸다가, 전체 화면이 끝나면 띄움 (트레이 알림은 바로 감)
- 여러 개면 위로 쌓임, 가장 오래된 것부터 최대 4개
"""
import time
import tkinter as tk

FONT, SMALL, BOLD = ("Malgun Gothic", 10), ("Malgun Gothic", 9), ("Malgun Gothic", 10, "bold")
MAX_SHOWN = 4
WIDTH = 300


class AlertPopup:
    def __init__(self, mgr, title, text, actions, timeout):
        self.mgr, self.born = mgr, time.time()
        root = mgr.app.root
        w = self.win = tk.Toplevel(root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg="#e0533f")
        box = tk.Frame(w, bg="#fffdf6", padx=12, pady=10)
        box.pack(padx=2, pady=2, fill="both")
        top = tk.Frame(box, bg="#fffdf6")
        top.pack(fill="x")
        tk.Label(top, text="⏰ " + title, font=BOLD, bg="#fffdf6", fg="#b03a2e", anchor="w").pack(side="left")
        tk.Button(top, text="✕", font=SMALL, relief="flat", bg="#fffdf6", bd=0, cursor="hand2",
                  command=self.close).pack(side="right")
        tk.Label(box, text=text, font=FONT, bg="#fffdf6", wraplength=WIDTH - 30, justify="left",
                 anchor="w").pack(fill="x", pady=(6, 8))
        row = tk.Frame(box, bg="#fffdf6")
        row.pack(fill="x")
        for label, fn in actions:
            tk.Button(row, text=label, font=SMALL, relief="groove", cursor="hand2",
                      command=lambda f=fn: self.pick(f)).pack(side="right", padx=(4, 0))
        if timeout:
            w.after(int(timeout * 1000), self.close)

    def pick(self, fn):
        self.close()
        if fn:
            fn()

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.mgr.layout()


class Alerts:
    """App 이 가진 팝업 관리자."""

    def __init__(self, app):
        self.app, self.shown, self.waiting = app, [], []

    def show(self, title, text, actions=(), timeout=600):
        actions = list(actions) or [("확인", None)]
        item = (title, text, actions, timeout)
        if self.blocked():
            self.waiting.append(item)
            del self.waiting[:-10]
            return
        self._open(item)

    def blocked(self):
        """전체 화면이거나 Windows 방해 금지 중이면 팝업을 미뤘다가 끝나면 띄움."""
        return bool(self.app.fullscreen) or bool(getattr(self.app, "dnd", False))

    def _open(self, item):
        self.shown = [p for p in self.shown if p.alive()]
        while len(self.shown) >= MAX_SHOWN:
            self.shown.pop(0).close()
        self.shown.append(AlertPopup(self, *item))
        self.layout()

    def tick(self):
        """1초마다: 전체 화면·방해 금지가 끝났으면 기다리던 팝업을 띄움."""
        if self.waiting and not self.blocked():
            items, self.waiting = self.waiting, []
            for it in items:
                self._open(it)

    def layout(self):
        self.shown = [p for p in self.shown if p.alive()]
        if not self.shown:
            return
        l, t, r, b = self.app.work_area(*self.primary_corner())
        y = b - 12
        for p in reversed(self.shown):                 # 새것이 아래
            p.win.update_idletasks()
            h = p.win.winfo_reqheight()
            y -= h
            p.win.geometry(f"{WIDTH}x{h}+{int(r - WIDTH - 12)}+{int(y)}")
            y -= 8

    def primary_corner(self):
        sw, sh = self.app.root.winfo_screenwidth(), self.app.root.winfo_screenheight()
        return sw - 10, sh - 10

    def close_all(self):
        for p in list(self.shown):
            p.close()
        self.waiting = []
