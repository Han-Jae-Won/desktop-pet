"""
알림 팝업: 할 일 알림·타이머·건강 알림이 울리면 커서가 있는 모니터 오른쪽 아래에 작은 창을 띄움.

- 유형별 강조 색(reminder 빨강 / timer 주황 / health 초록 / info 파랑) + 다크·고대비 테마 및 글자 크기 연동
- 마우스를 올리면 자동 닫힘 타이머가 일시정지되고, 벗어나면 남은 시간만큼 다시 흐름
- 전체 화면(게임·발표)이나 방해 금지 중에는 기다렸다가 끝나면 띄움
- 여러 개면 위로 쌓이며(최대 4개), 2개 이상이면 '모두 닫기' 표시
"""
import time
import tkinter as tk

import theme
from winapi import cursor_pos

FONT, SMALL, BOLD = ("Malgun Gothic", 10), ("Malgun Gothic", 9), ("Malgun Gothic", 10, "bold")
MAX_SHOWN = 4
WIDTH = 340
SCALE_WIDTHS = {"normal": 324, "large": 352, "xlarge": 392}

# kind: (아이콘, 라이트 (테두리, 배경, 제목색, 글자색), 다크 (테두리, 배경, 제목색, 글자색))
STYLES = {
    "reminder": ("⏰", ("#e0533f", "#fffdf6", "#b03a2e", "#1e2329"), ("#e06655", "#2a2324", "#ff9a8b", "#f0f2f5")),
    "timer": ("⏱", ("#d9822b", "#fffaf2", "#9c5514", "#1e2329"), ("#e39a4b", "#2b2720", "#ffc680", "#f0f2f5")),
    "health": ("💧", ("#2e9d5b", "#f4fbf6", "#1e6e3e", "#1e2329"), ("#4cc37b", "#202b24", "#8ce8ae", "#f0f2f5")),
    "info": ("💬", ("#3b6fd8", "#f6f9ff", "#1f4d9e", "#1e2329"), ("#6aa1ff", "#212633", "#9ec2ff", "#f0f2f5")),
}

# 고대비 테마 전용 팝업 색상 (테두리, 배경, 제목색, 글자색)
HC_STYLES = {
    "high_contrast_dark": {
        "reminder": ("#ff5c5c", "#1b1116", "#ff8a80", "#ffffff"),
        "timer": ("#ffd54f", "#1c180c", "#ffe082", "#ffffff"),
        "health": ("#4dff9e", "#0d1f16", "#7dffb8", "#ffffff"),
        "info": ("#38e8ff", "#0c1824", "#7ceeff", "#ffffff"),
    },
    "high_contrast_light": {
        "reminder": ("#c62828", "#fff5f5", "#9b111e", "#000000"),
        "timer": ("#b45309", "#fffbeb", "#7c2d12", "#000000"),
        "health": ("#047857", "#ecfdf5", "#065f46", "#000000"),
        "info": ("#0044cc", "#eff6ff", "#002b80", "#000000"),
    },
}


class AlertPopup:
    def __init__(self, mgr, title, text, actions, timeout, kind="reminder"):
        self.mgr, self.born, self.kind = mgr, time.time(), kind
        self.left_ms = int(timeout * 1000) if timeout else 0
        self.timer_id = None
        self.timer_started = None

        app = mgr.app
        if hasattr(app, "theme_mode"):
            mode = app.theme_mode()
        elif hasattr(app, "is_dark"):
            mode = "dark" if app.is_dark() else "light"
        else:
            mode = "high_contrast_dark"
        scale = app.font_scale() if hasattr(app, "font_scale") else "large"
        fam = app.font_family() if hasattr(app, "font_family") else "auto"
        dark = theme.is_dark_mode(mode)
        hc = theme.is_high_contrast(mode)
        self.width = SCALE_WIDTHS.get(theme.normalize_font_scale(scale), WIDTH)

        icon, light_c, dark_c = STYLES.get(kind, STYLES["reminder"])
        if mode in HC_STYLES:
            border, bg, title_fg, fg = HC_STYLES[mode].get(kind, HC_STYLES[mode]["reminder"])
        else:
            border, bg, title_fg, fg = dark_c if dark else light_c
        p = theme.palette(mode)

        root = app.root
        f_title = theme.font_spec("bold", scale, fam, root)
        f_body = theme.font_spec("body", scale, fam, root)
        f_small = theme.font_spec("small", scale, fam, root)

        w = self.win = tk.Toplevel(root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=border)
        pad = 3 if hc else 2
        box = tk.Frame(w, bg=bg, padx=14, pady=12)
        box.pack(padx=pad, pady=pad, fill="both")
        top = tk.Frame(box, bg=bg)
        top.pack(fill="x")
        self.title_base = f"{icon} {title}"
        self.title_lbl = tk.Label(top, text=self.title_base, font=f_title, bg=bg, fg=title_fg, anchor="w")
        self.title_lbl.pack(side="left")
        tk.Button(top, text="✕", font=f_small, relief="flat", bg=bg, fg=fg, activebackground=bg,
                  activeforeground=title_fg, bd=0, padx=4, cursor="hand2", command=self.close).pack(side="right")
        self.close_all_btn = tk.Button(top, text="모두 닫기", font=f_small, relief="flat", bg=bg, fg=p["muted"],
                                       activebackground=bg, activeforeground=fg, bd=0, cursor="hand2",
                                       command=mgr.close_all)
        self.body_lbl = tk.Label(box, text=text, font=f_body, bg=bg, fg=fg, wraplength=self.width - 36, justify="left",
                                 anchor="w")
        self.body_lbl.pack(fill="x", pady=(8, 10))
        row = tk.Frame(box, bg=bg)
        row.pack(fill="x")
        tk.Button(row, text="📋 복사", font=f_small, relief="flat", bg=bg, fg=p["muted"],
                  activebackground=bg, activeforeground=fg, bd=0, cursor="hand2",
                  command=lambda t=text: self.copy_body(t)).pack(side="left")
        for label, fn in actions:
            tk.Button(row, text=label, font=f_small, relief="flat", bg=p["btn_bg"], fg=p["fg"],
                      activebackground=p["btn_active"], activeforeground=p["fg"],
                      highlightthickness=1, highlightbackground=border if hc else p["border"], padx=10, pady=3,
                      cursor="hand2", command=lambda f=fn: self.pick(f)).pack(side="right", padx=(6, 0))
        w.bind("<Enter>", self.pause_timer)
        w.bind("<Leave>", self.resume_timer)
        w.bind("<Escape>", lambda e: self.close())
        for part in (w, box, top, self.title_lbl, self.body_lbl):
            part.bind("<Button-3>", lambda e: self.close())
        self._schedule(self.left_ms)

    def copy_body(self, text):
        if not self.alive() or not text:
            return
        try:
            self.win.clipboard_clear()
            self.win.clipboard_append(text)
            self.title_lbl.config(text=f"{self.title_base}  ✓ 복사됨")
        except tk.TclError:
            pass

    def set_multi(self, multi):
        if not self.alive():
            return
        if multi:
            self.close_all_btn.pack(side="right", padx=(0, 6))
        else:
            self.close_all_btn.pack_forget()

    def _schedule(self, ms):
        if ms <= 0 or not self.alive():
            return
        self.timer_started = time.monotonic()
        self.timer_id = self.win.after(ms, self.close)

    def pause_timer(self, _e=None):
        if self.timer_id and self.alive():
            try:
                self.win.after_cancel(self.timer_id)
            except tk.TclError:
                pass
            self.timer_id = None
            if self.timer_started is not None:
                elapsed = int((time.monotonic() - self.timer_started) * 1000)
                self.left_ms = max(2000, self.left_ms - elapsed)
            if hasattr(self, "title_lbl"):
                self.title_lbl.config(text=f"{self.title_base}  ⏸")

    def resume_timer(self, _e=None):
        if self.timer_id is None and self.left_ms > 0 and self.alive():
            if hasattr(self, "title_lbl"):
                self.title_lbl.config(text=self.title_base)
            self._schedule(self.left_ms)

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
        if self.timer_id and self.alive():
            try:
                self.win.after_cancel(self.timer_id)
            except tk.TclError:
                pass
            self.timer_id = None
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.mgr.layout()


class Alerts:
    """App 이 가진 팝업 관리자."""

    def __init__(self, app):
        self.app, self.shown, self.waiting = app, [], []

    def show(self, title, text, actions=(), timeout=600, kind="reminder"):
        actions = list(actions) or [("확인", None)]
        item = (title, text, actions, timeout, kind)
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
        multi = len(self.shown) >= 2
        l, t, r, b = self.app.work_area(*self.target_point())
        y = b - 12
        for idx, p in enumerate(reversed(self.shown)):                 # 새것이 아래
            p.set_multi(multi and idx == len(self.shown) - 1)          # 맨 위 팝업에 '모두 닫기'
            p.win.update_idletasks()
            h = p.win.winfo_reqheight()
            w = getattr(p, "width", WIDTH)
            y -= h
            p.win.geometry(f"{w}x{h}+{int(r - w - 12)}+{int(y)}")
            y -= 8

    def target_point(self):
        """커서가 있는 모니터를 우선 사용 (실패 시 주 모니터)."""
        cx, cy = cursor_pos()
        if cx or cy:
            return cx, cy
        return self.primary_corner()

    def primary_corner(self):
        sw, sh = self.app.root.winfo_screenwidth(), self.app.root.winfo_screenheight()
        return sw - 10, sh - 10

    def close_all(self):
        for p in list(self.shown):
            p.close()
        self.waiting = []
