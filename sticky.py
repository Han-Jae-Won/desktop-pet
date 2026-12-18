"""
PC 바탕화면 포스트잇 (Sticky Notes) — 펫의 할 일(todos) · 메모(memos)와 실시간 양방향 연동.

- 앱 시작 시 바탕화면에 '📌 오늘 할 일'과 '📝 메모' 포스트잇이 바로 붙어서 출발
- DPI 배율과 글자 크기 설정에 맞춰 넉넉한 크기·시원한 폰트로 표시
- 기본은 바탕화면 레이어(HWND_BOTTOM, 작업표시줄 미표시)로 다른 창을 가리지 않으며,
  📌 버튼으로 '항상 위' 모드로 전환 가능
- 5가지 색상(노랑·초록·파랑·보라·분홍)으로 프로젝트/용도 구분
- 🔒 잠금/가리기 토글, — 접기/펼치기, 헤더 드래그 이동, 우하단 크기 조절, 위치·크기 자동 저장
"""
import os
import time
import tkinter as tk
import uuid

import productivity as prod
import theme
import winmove
from winapi import (
    GWL_EXSTYLE, HWND_BOTTOM, HWND_NOTOPMOST, HWND_TOPMOST,
    SWP_NOACTIVATE, SWP_NOMOVE, SWP_NOSIZE, WS_EX_TOOLWINDOW,
    monitor_info, user32,
)

STICKIES_FILE = os.path.join(prod.DATA_DIR, "stickies.json")
SCHEMA_VERSION = 2

# 색상 팔레트: key -> (한글 이름, (배경, 상단바, 테두리, 글자색, 보조글자, 강조색))
STICKY_COLORS = {
    "yellow": ("노랑", ("#fff6c2", "#ffdf6b", "#c99700", "#1a1608", "#5c4b0c", "#b45309")),
    "green":  ("초록", ("#dcf8e4", "#9be7b0", "#1e8e48", "#0d2415", "#2d5c3c", "#15803d")),
    "blue":   ("파랑", ("#dceeff", "#9fd0ff", "#1d6fd6", "#0d1f36", "#2c4d75", "#1d4ed8")),
    "purple": ("보라", ("#efe2ff", "#ceb0ff", "#7c3aed", "#1e1233", "#4c3575", "#6d28d9")),
    "pink":   ("분홍", ("#ffe0ec", "#ffafc9", "#d6336c", "#2e0f1c", "#6e3049", "#be185d")),
}
COLOR_ORDER = ("yellow", "green", "blue", "purple", "pink")

# 96 DPI 기준 넉넉한 논리 크기 (실제 표시 시 DPI 배율과 글자 크기 배율 반영)
BASE_W, BASE_H = 380, 420
BASE_MEMO_W, BASE_MEMO_H = 360, 360
BASE_MIN_W, BASE_MIN_H = 280, 220
BASE_HEADER_H = 44
BASE_CTRL_H = 30
BASE_FOOTER_H = 28

# 하위 호환 상수
DEFAULT_W, DEFAULT_H = BASE_W, BASE_H
MIN_W, MIN_H = BASE_MIN_W, BASE_MIN_H
COLLAPSED_H = BASE_HEADER_H + BASE_CTRL_H + 6

_FONT_UI_MULT = {"normal": 1.0, "large": 1.1, "xlarge": 1.22}


def get_monitors():
    """[(전체 영역, 작업 영역)] 왼쪽→오른쪽, 위→아래 순. 실패 시 기본 1개."""
    try:
        mons = winmove.monitors()
        if mons:
            return mons
    except Exception:
        pass
    try:
        full, work = monitor_info(10, 10)
        return [(tuple(full), tuple(work))]
    except Exception:
        return [((0, 0, 1280, 720), (0, 0, 1280, 720))]


def monitor_index_of(rec, mons):
    """포스트잇 중심 좌표가 속한 모니터 순번 (0-based)."""
    if not mons:
        return 0
    cx = rec.get("x", 0) + rec.get("w", DEFAULT_W) / 2
    cy = rec.get("y", 0) + rec.get("h", DEFAULT_H) / 2
    for i, (full, _) in enumerate(mons):
        if full[0] <= cx < full[2] and full[1] <= cy < full[3]:
            return i
    return min(
        range(len(mons)),
        key=lambda i: abs((mons[i][0][0] + mons[i][0][2]) / 2 - cx)
        + abs((mons[i][0][1] + mons[i][0][3]) / 2 - cy),
    )


def compute_move_to_monitor(rec, target_idx, mons, margin=12):
    """rec를 target_idx 모니터 작업 영역으로 옮긴 새 (x, y, w, h) 반환."""
    if not mons or not (0 <= target_idx < len(mons)):
        return int(rec.get("x", 0)), int(rec.get("y", 0)), int(rec.get("w", DEFAULT_W)), int(rec.get("h", DEFAULT_H))
    cur_idx = monitor_index_of(rec, mons)
    wl, wt, wr, wb = mons[cur_idx][1]
    nl, nt, nr, nb = mons[target_idx][1]
    w, h = int(rec.get("w", DEFAULT_W)), int(rec.get("h", DEFAULT_H))
    x, y = int(rec.get("x", wl)), int(rec.get("y", wt))
    fx = (x - wl) / max(1, (wr - wl) - w) if (wr - wl) > w else 0.5
    fy = (y - wt) / max(1, (wb - wt) - h) if (wb - wt) > h else 0.5
    fx, fy = min(1.0, max(0.0, fx)), min(1.0, max(0.0, fy))
    nw = min(w, max(200, (nr - nl) - 2 * margin))
    nh = min(h, max(160, (nb - nt) - 2 * margin))
    nx = nl + fx * max(0, (nr - nl) - nw)
    ny = nt + fy * max(0, (nb - nt) - nh)
    return int(round(nx)), int(round(ny)), int(round(nw)), int(round(nh))


def compute_split_rects(work_area, mode, count, offset=0, gap=10):
    """현재 모니터 작업 영역을 좌우('h2'/'h3'/'h4'), 상하('v2'/'v3'/'v4'), 2×2('q4') 분할한 (x, y, w, h) 목록 반환."""
    l, t, r, b = work_area
    ul, ut = l + gap, t + gap
    uw = max(240, (r - l) - 2 * gap)
    uh = max(200, (b - t) - 2 * gap)
    count = max(1, int(count))

    if mode in ("h2", "h3", "h4"):                         # 좌·우 N분할 (2/3/4열)
        n = int(mode[1])
        cw = max(120, (uw - gap * (n - 1)) // n)
        slots = []
        for k in range(n):
            x = ul + k * (cw + gap)
            w = (ul + uw - x) if k == n - 1 else cw
            slots.append((x, ut, max(120, w), uh))
        if count <= n:
            return [slots[(i + offset) % n] for i in range(count)]
        # n열에 균등 분배 (열 내부는 세로 행 분할)
        base, rem = divmod(count, n)
        per_col = [base + (1 if k < rem else 0) for k in range(n)]
        out = []
        for col_idx, n_in_col in enumerate(per_col):
            sx, sy, sw, sh = slots[(col_idx + offset) % n]
            rh = max(120, (sh - gap * (n_in_col - 1)) // n_in_col)
            for j in range(n_in_col):
                y = sy + j * (rh + gap)
                h = (sy + sh - y) if j == n_in_col - 1 else rh
                out.append((sx, y, sw, max(120, h)))
        return out

    if mode in ("v2", "v3", "v4"):                         # 상·하 N분할 (2/3/4행)
        n = int(mode[1])
        rh = max(100, (uh - gap * (n - 1)) // n)
        slots = []
        for k in range(n):
            y = ut + k * (rh + gap)
            h = (ut + uh - y) if k == n - 1 else rh
            slots.append((ul, y, uw, max(100, h)))
        if count <= n:
            return [slots[(i + offset) % n] for i in range(count)]
        # n행에 균등 분배 (행 내부는 가로 열 분할)
        base, rem = divmod(count, n)
        per_row = [base + (1 if k < rem else 0) for k in range(n)]
        out = []
        for row_idx, n_in_row in enumerate(per_row):
            sx, sy, sw, sh = slots[(row_idx + offset) % n]
            cw = max(140, (sw - gap * (n_in_row - 1)) // n_in_row)
            for j in range(n_in_row):
                x = sx + j * (cw + gap)
                w = (sx + sw - x) if j == n_in_row - 1 else cw
                out.append((x, sy, max(140, w), sh))
        return out

    # 기본 'q4': 2×2 4분할 (좌상, 우상, 좌하, 우하)
    cw = (uw - gap) // 2
    rh = (uh - gap) // 2
    cw2, rh2 = uw - cw - gap, uh - rh - gap
    slots = [
        (ul, ut, cw, rh),
        (ul + cw + gap, ut, cw2, rh),
        (ul, ut + rh + gap, cw, rh2),
        (ul + cw + gap, ut + rh + gap, cw2, rh2),
    ]
    out = []
    for i in range(count):
        sx, sy, sw, sh = slots[(i + offset) % 4]
        layer = i // 4
        if layer:
            shift = min(24 * layer, 72)
            out.append((sx + shift, sy + shift, max(160, sw - shift), max(120, sh - shift)))
        else:
            out.append((sx, sy, sw, sh))
    return out


def compute_snap_slot(work_area, axis, parts, index, gap=10):
    """단일 포스트잇을 현재 모니터 좌우('h') 또는 상하('v') parts분할의 index(0-based) 칸에 배치."""
    mode = f"{'h' if axis == 'h' else 'v'}{parts if parts in (2, 3, 4) else 2}"
    return compute_split_rects(work_area, mode, 1, offset=int(index), gap=gap)[0]


def compute_snap_rect(work_area, slot, gap=10):
    """단일 포스트잇을 모니터 특정 구역(left/right/top/bottom/tl/tr/bl/br)에 스냅."""
    if slot in ("left", "right"):
        return compute_split_rects(work_area, "h2", 1, offset=0 if slot == "left" else 1, gap=gap)[0]
    if slot in ("top", "bottom"):
        return compute_split_rects(work_area, "v2", 1, offset=0 if slot == "top" else 1, gap=gap)[0]
    q_idx = {"tl": 0, "tr": 1, "bl": 2, "br": 3}.get(slot, 0)
    return compute_split_rects(work_area, "q4", 1, offset=q_idx, gap=gap)[0]


def ensure_memo_id(memo):
    """메모 dict에 영구 연결용 sid 부여."""
    if not memo.get("sid"):
        memo["sid"] = uuid.uuid4().hex[:10]
    return memo["sid"]


def _dpi_scale(root):
    """Windows DPI 배율 (100%=1.0, 125%=1.25, 150%=1.5 ...)."""
    try:
        px = float(root.winfo_fpixels("1i"))
        if px > 0:
            return max(1.0, min(2.25, px / 96.0))
    except Exception:
        pass
    return 1.0


def _apply_toolwindow(win):
    """작업표시줄·Alt+Tab에 뜨지 않도록 WS_EX_TOOLWINDOW 적용."""
    try:
        win.update_idletasks()
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_TOOLWINDOW)
        return hwnd
    except Exception:
        return None


def _place_z_order(win, topmost, lift=False):
    """topmost=True면 항상 위, False면 일반 레이어(실행 직후엔 보이되 다른 창 클릭 시 자연스럽게 뒤로)."""
    try:
        win.attributes("-topmost", bool(topmost))
        win.update_idletasks()
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        if topmost:
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        else:
            user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            if lift:
                win.deiconify()
                win.lift()
    except Exception:
        pass


class StickyNoteWindow:
    """바탕화면에 붙는 개별 포스트잇 창 (kind='todo' | 'memo_board' | 'memo')."""

    def __init__(self, mgr, rec):
        self.mgr = mgr
        self.app = mgr.app
        self.rec = rec
        self._drag = None
        self._resize = None
        self._save_job = None
        self._syncing_text = False
        self._editing_todo_id = None
        self._todo_filter = ""
        self._memo_filter = ""
        self._default_status = ""
        self._build()

    def _theme_mode(self):
        return self.app.theme_mode() if hasattr(self.app, "theme_mode") else "high_contrast_dark"

    def _font_scale(self):
        return self.app.font_scale() if hasattr(self.app, "font_scale") else "large"

    def _font_family(self):
        return self.app.font_family() if hasattr(self.app, "font_family") else "auto"

    def _colors(self):
        ck = self.rec.get("color", "yellow")
        _, cols = STICKY_COLORS.get(ck, STICKY_COLORS["yellow"])
        return cols  # bg, bar, border, fg, muted, accent

    def _fonts(self):
        scale, fam = self._font_scale(), self._font_family()
        root = self.win
        f_body = theme.font_spec("chat", scale, fam, root)
        f_bold = (f_body[0], f_body[1] + 1, "bold")
        f_small = theme.font_spec("small", scale, fam, root)
        return f_body, f_bold, f_small

    def _bar_heights(self):
        s = self.mgr.ui_scale()
        return (
            max(42, int(round(BASE_HEADER_H * s))),
            max(28, int(round(BASE_CTRL_H * s))),
            max(26, int(round(BASE_FOOTER_H * s))),
        )

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def _build(self):
        bg, bar_bg, border, fg, muted, accent = self._colors()
        hc = theme.is_high_contrast(self._theme_mode())
        hdr_h, ctrl_h, ftr_h = self._bar_heights()

        w = self.win = tk.Toplevel(self.app.root)
        w.overrideredirect(True)
        w.configure(bg=border)
        pad = 3 if hc else 2

        self.shell = tk.Frame(w, bg=bg)
        self.shell.pack(fill="both", expand=True, padx=pad, pady=pad)

        # ----- 상단 헤더 바 (드래그 이동 + 제목 + 컨트롤)
        self.header = tk.Frame(self.shell, bg=bar_bg, height=hdr_h, padx=12, pady=6)
        self.header.pack(fill="x")
        self.header.pack_propagate(False)

        f_body, f_bold, f_small = self._fonts()
        self.title_lbl = tk.Label(self.header, text=self._header_title(), font=f_bold, bg=bar_bg, fg=fg,
                                  anchor="w", cursor="fleur")
        self.title_lbl.pack(side="left", fill="x", expand=True)

        # 우측 툴 버튼: [✕] [—] [📌] [🔒] [●색상] [📋] [+]
        btn_opts = dict(font=f_small, relief="flat", bd=0, bg=bar_bg, fg=fg,
                        activebackground=bg, activeforeground=fg, cursor="hand2", padx=7, pady=2)
        self.close_btn = tk.Button(self.header, text="✕", command=self.detach, **btn_opts)
        self.close_btn.pack(side="right")
        self.fold_btn = tk.Button(self.header, text="▸" if self.rec.get("collapsed") else "—",
                                  command=self.toggle_collapse, **btn_opts)
        self.fold_btn.pack(side="right")
        self.pin_btn = tk.Button(self.header, text="📌", command=self.toggle_topmost, **btn_opts)
        self.pin_btn.pack(side="right")
        self.lock_btn = tk.Button(self.header, text="🔒" if self.rec.get("locked") else "🔓",
                                  command=self.toggle_lock, **btn_opts)
        self.lock_btn.pack(side="right")
        self.color_btn = tk.Button(self.header, text="●", command=self.cycle_color,
                                   font=f_small, relief="flat", bd=0, bg=bar_bg, fg=border,
                                   activebackground=bg, activeforeground=border, cursor="hand2", padx=7, pady=2)
        self.color_btn.pack(side="right")
        self.color_btn.bind("<Button-3>", self._color_menu)
        self.copy_btn = tk.Button(self.header, text="📋", command=self.copy_all_content, **btn_opts)
        self.copy_btn.pack(side="right")
        self.add_btn = tk.Button(self.header, text="+", command=self.new_note, **btn_opts)
        self.add_btn.pack(side="right")

        for drag_w in (self.header, self.title_lbl):
            drag_w.bind("<ButtonPress-1>", self._start_drag)
            drag_w.bind("<B1-Motion>", self._on_drag)
            drag_w.bind("<ButtonRelease-1>", self._end_drag)
            drag_w.bind("<Double-Button-1>", lambda e: self.toggle_collapse())
            drag_w.bind("<Button-3>", self._popup_menu)

        # ----- 상단 모니터 이동 · 화면 분할 제어 바
        self.ctrl_bar = tk.Frame(self.shell, bg=bg, height=ctrl_h, padx=10, pady=3)
        self.ctrl_bar.pack(fill="x")
        self.ctrl_bar.pack_propagate(False)
        self.mon_box = tk.Frame(self.ctrl_bar, bg=bg)
        self.mon_box.pack(side="left")
        self.split_box = tk.Frame(self.ctrl_bar, bg=bg)
        self.split_box.pack(side="right")
        self.ctrl_bar.bind("<Button-3>", self._popup_menu)
        self._rebuild_ctrl_bar()

        # ----- 본문 컨테이너
        self.body = tk.Frame(self.shell, bg=bg, padx=14, pady=10)
        self.lock_frame = tk.Frame(self.shell, bg=bg, padx=14, pady=24)

        # 잠금 화면
        self.lock_icon = tk.Label(self.lock_frame, text="🔒", font=(f_bold[0], f_bold[1] + 10, "bold"),
                                  bg=bg, fg=accent)
        self.lock_icon.pack(pady=(12, 6))
        self.lock_title = tk.Label(self.lock_frame, text="잠긴 포스트잇", font=f_bold, bg=bg, fg=fg)
        self.lock_title.pack()
        self.lock_hint = tk.Label(self.lock_frame, text="클릭하면 내용을 다시 보여줘요",
                                  font=f_small, bg=bg, fg=muted)
        self.lock_hint.pack(pady=(6, 0))
        for lw in (self.lock_frame, self.lock_icon, self.lock_title, self.lock_hint):
            lw.configure(cursor="hand2")
            lw.bind("<Button-1>", lambda e: self.toggle_lock())
            lw.bind("<Button-3>", self._popup_menu)

        kind = self.rec["kind"]
        if kind == "todo":
            self._build_list_body(placeholder_btn="추가", on_add=self._add_todo_inline)
        elif kind == "memo_board":
            self._build_list_body(placeholder_btn="메모", on_add=self._add_memo_inline)
        else:
            self._build_memo_body()

        # ----- 하단 상태/크기 조절 핸들 바
        self.footer = tk.Frame(self.shell, bg=bg, height=ftr_h, padx=12)
        self.footer.pack(side="bottom", fill="x")
        self.footer.pack_propagate(False)
        self.status_lbl = tk.Label(self.footer, text="", font=f_small, bg=bg, fg=muted, anchor="w")
        self.status_lbl.pack(side="left", fill="x", expand=True)
        self.grip = tk.Label(self.footer, text="◢", font=f_bold, bg=bg, fg=muted, padx=6, cursor="size_nw_se")
        self.grip.pack(side="right")
        self.grip.bind("<ButtonPress-1>", self._start_resize)
        self.grip.bind("<B1-Motion>", self._on_resize)
        self.grip.bind("<ButtonRelease-1>", self._end_resize)
        self.grip.bind("<Double-Button-1>", lambda e: self.restore_default_size())
        for fw in (self.footer, self.status_lbl):
            fw.bind("<Button-3>", self._popup_menu)

        for btn_w, tip in (
            (self.add_btn, "새 메모 포스트잇 만들기 (Ctrl+N)"),
            (self.copy_btn, "포스트잇 전체 내용 복사 (Ctrl+Shift+C)"),
            (self.color_btn, "색상 바꾸기 (우클릭: 목록에서 선택)"),
            (self.lock_btn, "내용 가리기 · 잠금 (Ctrl+L)"),
            (self.pin_btn, "항상 위 고정 / 바탕화면 고정 (Ctrl+T)"),
            (self.fold_btn, "접기 / 펼치기 (제목줄 더블클릭)"),
            (self.close_btn, "바탕화면에서 떼기 (내용은 그대로 유지)"),
            (self.grip, "끌어서 크기 조절 · 더블클릭하면 기본 크기 복원"),
        ):
            self._bind_tip(btn_w, tip)

        w.bind("<Control-n>", lambda e: (self.new_note(), "break")[1])
        w.bind("<Control-N>", lambda e: (self.new_note(), "break")[1])
        w.bind("<Control-s>", lambda e: self._on_ctrl_s())
        w.bind("<Control-S>", lambda e: self._on_ctrl_s())
        w.bind("<Control-Shift-C>", lambda e: (self.copy_all_content(), "break")[1])
        w.bind("<Control-Shift-c>", lambda e: (self.copy_all_content(), "break")[1])
        w.bind("<Control-l>", lambda e: (self.toggle_lock(), "break")[1])
        w.bind("<Control-L>", lambda e: (self.toggle_lock(), "break")[1])
        w.bind("<Control-t>", lambda e: (self.toggle_topmost(), "break")[1])
        w.bind("<Control-T>", lambda e: (self.toggle_topmost(), "break")[1])
        w.bind("<Control-f>", lambda e: self._focus_input())
        w.bind("<Control-F>", lambda e: self._focus_input())
        if kind in ("todo", "memo_board"):
            w.bind("<Control-z>", self._on_ctrl_z)
            w.bind("<Control-Z>", self._on_ctrl_z)

        self._apply_geometry()
        self._apply_body_state()
        self._update_pin_visual()
        self.refresh_content()
        _apply_toolwindow(w)
        _place_z_order(w, self.rec.get("topmost", False), lift=True)
        w.bind("<FocusOut>", self._on_focus_out)

    def _header_title(self):
        kind = self.rec["kind"]
        if kind == "todo":
            return "📌 오늘 할 일"
        if kind == "memo_board":
            return "📝 메모"
        return self._memo_title()

    def _build_list_body(self, placeholder_btn, on_add):
        """할 일 포스트잇 / 메모 모음 포스트잇 공용 스크롤 리스트 + 하단 빠른 입력 바."""
        bg, _, border, fg, muted, accent = self._colors()
        f_body, _, f_small = self._fonts()

        self.add_bar = tk.Frame(self.body, bg=bg)
        self.add_bar.pack(side="bottom", fill="x", pady=(8, 0))
        self.todo_entry = tk.Entry(self.add_bar, font=f_body, bg="#ffffff", fg="#111111",
                                   insertbackground="#111111", relief="flat",
                                   highlightthickness=1, highlightbackground=border, highlightcolor=accent)
        self.todo_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.todo_entry.bind("<Return>", lambda e: on_add())
        self.todo_entry.bind("<Escape>", lambda e: (self.todo_entry.delete(0, "end"), "break")[1])
        self.todo_add_btn = tk.Button(self.add_bar, text=placeholder_btn, font=f_small, relief="flat",
                                      bg=border, fg="#ffffff", activebackground=accent, activeforeground="#ffffff",
                                      cursor="hand2", padx=10, pady=3, command=on_add)
        self.todo_add_btn.pack(side="left", padx=(6, 0))

        self.filter_bar = tk.Frame(self.body, bg=bg)
        if self.rec["kind"] in ("todo", "memo_board"):
            self.filter_bar.pack(fill="x", pady=(0, 6))

        self.list_wrap = tk.Frame(self.body, bg=bg)
        self.list_wrap.pack(fill="both", expand=True)
        self.todo_canvas = tk.Canvas(self.list_wrap, bg=bg, highlightthickness=0, bd=0)
        self.todo_sb = tk.Scrollbar(self.list_wrap, orient="vertical", command=self.todo_canvas.yview)
        self.todo_rows = tk.Frame(self.todo_canvas, bg=bg)
        self.todo_rows.bind("<Configure>", lambda e: self.todo_canvas.configure(scrollregion=self.todo_canvas.bbox("all")))
        self.todo_win_id = self.todo_canvas.create_window((0, 0), window=self.todo_rows, anchor="nw")
        self.todo_canvas.bind("<Configure>", lambda e: self.todo_canvas.itemconfigure(self.todo_win_id, width=e.width))
        self.todo_canvas.configure(yscrollcommand=self.todo_sb.set)
        self.todo_canvas.pack(side="left", fill="both", expand=True)
        self.todo_sb.pack(side="right", fill="y")
        self.todo_canvas.bind("<MouseWheel>", self._on_wheel)
        self.todo_rows.bind("<MouseWheel>", self._on_wheel)
        self.todo_canvas.bind("<Button-3>", self._popup_menu)

    def _build_memo_body(self):
        bg, _, _, fg, _, _ = self._colors()
        f_body, _, _ = self._fonts()
        self.text = tk.Text(self.body, font=f_body, bg=bg, fg=fg, insertbackground=fg,
                            relief="flat", bd=0, wrap="word", undo=True, spacing1=3, spacing3=4)
        self.text.pack(fill="both", expand=True)
        # 타이핑마다 저장·동기화하면 메모 창이 계속 갱신되므로, 포커스가 벗어날 때(또는 닫을 때)만 저장
        self.text.bind("<FocusOut>", lambda e: self._flush_memo_edit())
        self.text.bind("<Button-3>", self._popup_menu)

    def _on_wheel(self, e):
        if self.alive() and hasattr(self, "todo_canvas"):
            self.todo_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def _on_focus_out(self, _e=None):
        if self.rec["kind"] == "memo":
            self._flush_memo_edit()

    def _bind_tip(self, widget, tip):
        """마우스를 올렸을 때 하단 상태 바에 버튼 설명을 보여 주고 벗어나면 복원."""
        def _enter(_e):
            if self.alive() and hasattr(self, "status_lbl") and not getattr(self, "_toast_job", None):
                self.status_lbl.config(text=f"💡 {tip}")

        def _leave(_e):
            if self.alive() and hasattr(self, "status_lbl") and not getattr(self, "_toast_job", None):
                self.status_lbl.config(text=self._default_status)

        widget.bind("<Enter>", _enter, add="+")
        widget.bind("<Leave>", _leave, add="+")

    def _set_default_status(self, text):
        self._default_status = text
        if self.alive() and hasattr(self, "status_lbl"):
            self.status_lbl.config(text=text)

    def _color_menu(self, e):
        m = tk.Menu(self.win, tearoff=0)
        for ck in COLOR_ORDER:
            name = STICKY_COLORS[ck][0]
            mark = "✓ " if self.rec.get("color") == ck else "   "
            m.add_command(label=f"{mark}{name}", command=lambda c=ck: self.cycle_color(c))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _on_ctrl_s(self):
        if self.rec["kind"] == "memo":
            self._flush_memo_edit()
            self._flash_status("✓ 저장했어요!")
        elif hasattr(self, "todo_entry") and self.todo_entry.get().strip():
            if self.rec["kind"] == "todo":
                self._add_todo_inline()
            else:
                self._add_memo_inline()
        return "break"

    def _focus_input(self):
        if self.rec.get("collapsed"):
            self.toggle_collapse()
        if self.rec.get("locked"):
            return "break"
        if hasattr(self, "todo_entry"):
            self.todo_entry.focus_set()
            self.todo_entry.select_range(0, "end")
        elif hasattr(self, "text"):
            self.text.focus_set()
        return "break"

    def _clear_done_todos(self):
        done_ids = [it["id"] for it in self.app.todos.items if it.get("done")]
        if not done_ids:
            self._flash_status("정리할 완료 항목이 없어요.")
            return
        for tid in done_ids:
            self._delete_todo_by_id(tid)
        self._flash_status(f"✓ 완료한 할 일 {len(done_ids)}개를 정리했어요!")

    def _memo_obj(self):
        return self.mgr.find_memo(self.rec.get("memo_sid"))

    def _memo_title(self):
        memo = self._memo_obj()
        if not memo:
            return "📝 메모"
        first = next((ln.strip() for ln in memo["text"].splitlines() if ln.strip()), "")
        if not first:
            return "📝 새 메모"
        return "📝 " + (first if len(first) <= 16 else first[:15] + "…")

    # ----- 내용 동기화
    def refresh_content(self):
        if not self.alive():
            return
        kind = self.rec["kind"]
        if kind == "todo":
            self._refresh_todo()
        elif kind == "memo_board":
            self._refresh_memo_board()
        else:
            self._refresh_memo()

    def copy_text(self, text, label="클립보드에 복사했어요!"):
        """글을 클립보드에 복사하고 하단 상태 바에 잠깐 안내."""
        text = (text or "").strip()
        if not text:
            self._flash_status("복사할 내용이 없어요.")
            return False
        try:
            self.win.clipboard_clear()
            self.win.clipboard_append(text)
        except tk.TclError:
            return False
        self._flash_status(f"✓ {label}")
        return True

    def _flash_status(self, msg):
        if not self.alive() or not hasattr(self, "status_lbl"):
            return
        if getattr(self, "_toast_job", None):
            try:
                self.win.after_cancel(self._toast_job)
            except tk.TclError:
                pass
        def _clear_toast():
            self._toast_job = None
            if self.alive():
                self.refresh_content()

        self.status_lbl.config(text=msg)
        self._toast_job = self.win.after(1800, _clear_toast)

    def copy_all_content(self):
        """현재 포스트잇 전체 내용을 클립보드에 복사."""
        kind = self.rec["kind"]
        if kind == "todo":
            items = self.app.todos.sorted_items()
            lines = [f"- [{'x' if it['done'] else ' '}] {it['text']}" for it in items]
            return self.copy_text("\n".join(lines), f"할 일 {len(lines)}개 복사했어요!")
        if kind == "memo_board":
            found = self.app.memos.search("")
            lines = [m["text"].strip() for _, m in found if m["text"].strip()]
            return self.copy_text("\n\n---\n\n".join(lines), f"메모 {len(lines)}개 복사했어요!")
        memo = self._memo_obj()
        body = self.text.get("1.0", "end-1c").strip() if hasattr(self, "text") else (memo["text"] if memo else "")
        return self.copy_text(body, "메모 내용을 복사했어요!")

    def _linked_memo(self, todo_item):
        sid = todo_item.get("memo_sid")
        return self.mgr.find_memo(sid) if sid else None

    def _open_todo_memo(self, tid, force_new=False):
        if hasattr(self.app, "todo_open_memo"):
            return self.app.todo_open_memo(tid, force_new=force_new)
        it = self.app.todos.get(tid)
        if not it:
            return None
        memo = None if force_new else self._linked_memo(it)
        if memo is None:
            self.app.memos.add(f"[{it['text']}]\n")
            memo = self.app.memos.items[0]
            sid = ensure_memo_id(memo)
            self.app.memos.save()
            self.app.todos.set_memo_sid(tid, sid)
            self.mgr.sync_todos()
            self.mgr.sync_memos()
        return self.mgr.pin_memo(memo)

    def _link_todo_to_memo(self, tid, memo):
        if hasattr(self.app, "todo_link_memo"):
            self.app.todo_link_memo(tid, memo)
            return
        sid = ensure_memo_id(memo)
        self.app.memos.save()
        self.app.todos.set_memo_sid(tid, sid)
        self.mgr.sync_todos()
        self.mgr.sync_memos()

    def _unlink_todo_memo(self, tid):
        if hasattr(self.app, "todo_unlink_memo"):
            self.app.todo_unlink_memo(tid)
            return
        self.app.todos.set_memo_sid(tid, None)
        self.mgr.sync_todos()
        self.mgr.sync_memos()

    def _todo_memo_menu(self, e, tid):
        m = tk.Menu(self.win, tearoff=0)
        it = self.app.todos.get(tid)
        linked = self._linked_memo(it) if it else None
        if linked:
            m.add_command(label="📝 연결된 메모 포스트잇 열기", command=lambda: self._open_todo_memo(tid))
            m.add_command(label="✎ 연결된 메모 수정 창...", command=lambda: self._edit_memo(linked))
            m.add_command(label="연결 해제", command=lambda: self._unlink_todo_memo(tid))
            m.add_separator()
        m.add_command(label="+ 새 메모 만들어 연결", command=lambda: self._open_todo_memo(tid, force_new=True))
        if self.app.memos.items:
            sub = tk.Menu(m, tearoff=0)
            for item in self.app.memos.items[:15]:
                preview = " ".join(item["text"].split())[:28] or "(빈 메모)"
                mark = "✓ " if linked is item else "   "
                sub.add_command(label=f"{mark}{preview}",
                                command=lambda memo=item: self._link_todo_to_memo(tid, memo))
            m.add_cascade(label="🔗 기존 메모에서 골라 연결", menu=sub)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def start_edit_todo(self, tid):
        """포스트잇 안에서 할 일을 바로 인라인 수정."""
        self._editing_todo_id = tid
        self._refresh_todo()

    def _commit_edit_todo(self, tid, entry_widget):
        if self._editing_todo_id != tid:
            return
        new_text = entry_widget.get().strip()
        self._editing_todo_id = None
        if new_text:
            if hasattr(self.app, "todo_update"):
                self.app.todo_update(tid, new_text)
            else:
                self.app.todos.update(tid, new_text)
                self.mgr.sync_todos()
            self._flash_status("✓ 할 일을 수정했어요!")
        else:
            self._refresh_todo()

    def _cancel_edit_todo(self):
        if self._editing_todo_id is not None:
            self._editing_todo_id = None
            self._refresh_todo()

    def _open_todo_edit_dialog(self, tid):
        it = self.app.todos.get(tid)
        if it:
            prod.TodoEditWindow(self.app, it)

    def _delete_todo_by_id(self, tid):
        it = self.app.todos.get(tid)
        if hasattr(self.app, "todo_delete"):
            self.app.todo_delete(tid)
        else:
            if it:
                self.mgr._local_trash.append(("todo", dict(it)))
            self.app.todos.delete(tid)
            self.mgr.sync_todos()
        self._flash_undo_toast("할 일을 삭제했어요")

    def _set_todo_due(self, tid, text):
        if hasattr(self.app, "todo_set_due"):
            self.app.todo_set_due(tid, text)
            return
        it = self.app.todos.get(tid)
        if not it:
            return
        s = (text or "").strip()
        import re as _re
        it["due"] = (s if _re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) else prod.parse_due(s)) if s else None
        it["warned"] = ""
        self.app.todos.save()
        self.mgr.sync_todos()

    def _ask_todo_due(self, tid):
        from tkinter import simpledialog, messagebox
        import re as _re
        it = self.app.todos.get(tid)
        if not it:
            return
        raw = simpledialog.askstring(
            "기한 지정", "기한을 적어 주세요 (비우면 해제)\n예: 오늘, 내일, 금요일, 다음주 월요일, 3일 후, 12/25",
            initialvalue=it.get("due") or "", parent=self.win)
        if raw is None:
            return
        s = raw.strip()
        if s and not prod.parse_due(s) and not _re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            messagebox.showinfo("기한 지정", f"'{s}'를 날짜로 알아볼 수 없어요.", parent=self.win)
            return
        self._set_todo_due(tid, s)

    def _todo_due_menu(self, widget, tid):
        m = tk.Menu(self.win, tearoff=0)
        for lbl, val in (("오늘", "오늘"), ("내일", "내일"), ("모레", "모레"),
                         ("이번 주 금요일", "금요일"), ("다음 주 월요일", "다음주 월요일"), ("3일 후", "3일 후")):
            m.add_command(label=f"📅 {lbl}", command=lambda v=val: self._set_todo_due(tid, v))
        m.add_separator()
        m.add_command(label="✎ 날짜 직접 입력...", command=lambda: self._ask_todo_due(tid))
        m.add_command(label="✕ 기한 해제", command=lambda: self._set_todo_due(tid, ""))
        try:
            m.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())
        finally:
            m.grab_release()

    def _cycle_todo_star(self, tid):
        if hasattr(self.app, "todo_star"):
            self.app.todo_star(tid)
            return
        it = self.app.todos.get(tid)
        if it:
            it["star"] = (int(it.get("star", 0)) + 1) % 4
            self.app.todos.save()
            self.mgr.sync_todos()

    def _toggle_todo_tag(self, tid, tag):
        if hasattr(self.app, "todo_toggle_tag"):
            self.app.todo_toggle_tag(tid, tag)
            return
        it, _ = self.app.todos.toggle_tag(tid, tag)
        if it:
            self.mgr.sync_todos()

    def _ask_todo_tag(self, tid):
        from tkinter import simpledialog
        raw = simpledialog.askstring("중요 · 태그", "붙이거나 뗄 태그를 적어 주세요 (예: 중요, 업무, 긴급)", parent=self.win)
        if raw and raw.strip():
            self._toggle_todo_tag(tid, raw.strip())

    def _todo_tag_menu(self, e, tid):
        it = self.app.todos.get(tid)
        cur = set(prod.TodoList.item_tags(it)) if it else set()
        m = tk.Menu(self.win, tearoff=0)
        for t in ("중요", "긴급", "업무", "개인"):
            mark = "✓ " if t in cur else "   "
            m.add_command(label=f"{mark}#{t}", command=lambda tag=t: self._toggle_todo_tag(tid, tag))
        m.add_separator()
        m.add_command(label="+ #태그 직접 입력...", command=lambda: self._ask_todo_tag(tid))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _set_todo_filter(self, key):
        self._todo_filter = "" if self._todo_filter == key and key != "" else key
        self._refresh_todo()

    def _todo_edit_menu(self, e, tid):
        m = tk.Menu(self.win, tearoff=0)
        m.add_command(label="✎ 포스트잇에서 바로 수정", command=lambda: self.start_edit_todo(tid))
        m.add_command(label="📅 마감일 · 중요도까지 수정...", command=lambda: self._open_todo_edit_dialog(tid))
        m.add_command(label="🏷 #중요 태그 토글", command=lambda: self._toggle_todo_tag(tid, "중요"))
        m.add_separator()
        m.add_command(label="✕ 할 일 삭제", command=lambda: self._delete_todo_by_id(tid))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _refresh_todo(self):
        bg, bar_bg, border, fg, muted, accent = self._colors()
        f_body, _, f_small = self._fonts()
        mini_f = (f_small[0], max(8, f_small[1] - 1))
        mini_b = (f_small[0], max(8, f_small[1] - 1), "bold")
        f_done = (f_body[0], f_body[1], "overstrike")
        for c in self.todo_rows.winfo_children():
            c.destroy()
        all_items = self.app.todos.sorted_items()
        pending_n = len(self.app.todos.pending())
        done_n = len(all_items) - pending_n
        self.title_lbl.config(text=f"📌 오늘 할 일 ({pending_n})")
        self._set_default_status(f"남음 {pending_n} · 완료 {done_n} · ★중요(우클릭=#태그) · 📅기한 · 📝메모")

        # 중요 · #태그 필터 칩 바
        if hasattr(self, "filter_bar"):
            self.filter_bar.configure(bg=bg)
            for c in self.filter_bar.winfo_children():
                c.destroy()
            imp_n = sum(1 for it in all_items if prod.TodoList.is_important(it))
            chips = [("", f"전체 {len(all_items)}"), ("important", f"⭐ 중요 {imp_n}")]
            for tag, n in self.app.todos.tags(limit=5):
                if tag != "중요":
                    chips.append((f"#{tag}", f"#{tag} {n}"))
            for key, lbl in chips:
                active = self._todo_filter == key
                tk.Button(
                    self.filter_bar, text=lbl, font=mini_b if active else mini_f,
                    relief="flat", bd=0, padx=6, pady=1, cursor="hand2",
                    bg=border if active else bar_bg,
                    fg="#ffffff" if active else fg,
                    activebackground=accent, activeforeground="#ffffff",
                    command=lambda k=key: self._set_todo_filter(k),
                ).pack(side="left", padx=(0, 4))

        if self._todo_filter == "important":
            items = [it for it in all_items if prod.TodoList.is_important(it)]
        elif self._todo_filter.startswith("#"):
            want_tag = self._todo_filter[1:].casefold()
            items = [it for it in all_items if any(t.casefold() == want_tag for t in prod.TodoList.item_tags(it))]
        else:
            items = all_items

        if not items:
            empty_msg = "선택한 태그/중요 조건에 맞는 할 일이 없어요." if self._todo_filter else "할 일이 없어요.\n아래 칸에 적고 Enter!"
            lbl = tk.Label(self.todo_rows, text=empty_msg,
                           font=f_body, bg=bg, fg=muted, justify="left", anchor="w")
            lbl.pack(anchor="w", pady=10)
            lbl.bind("<Button-3>", self._popup_menu)
            return
        wrap = max(110, int(self.rec.get("w", DEFAULT_W)) - 220)
        for it in items:
            row = tk.Frame(self.todo_rows, bg=bg, pady=3)
            row.pack(fill="x")
            if self._editing_todo_id == it["id"]:
                e = tk.Entry(row, font=f_body, bg="#ffffff", fg="#111111", insertbackground="#111111",
                             relief="flat", highlightthickness=2, highlightbackground=accent, highlightcolor=accent)
                e.insert(0, it["text"])
                e.pack(side="left", fill="x", expand=True, ipady=2)
                tk.Button(row, text="취소", font=f_small, relief="flat", bd=0, padx=5, pady=1,
                          bg=bar_bg, fg=muted, cursor="hand2",
                          command=self._cancel_edit_todo).pack(side="right", padx=(2, 0))
                tk.Button(row, text="저장", font=f_small, relief="flat", bd=0, padx=6, pady=1,
                          bg=border, fg="#ffffff", activebackground=accent, activeforeground="#ffffff",
                          cursor="hand2",
                          command=lambda tid=it["id"], ent=e: self._commit_edit_todo(tid, ent)).pack(side="right", padx=(4, 0))
                e.bind("<Return>", lambda _ev, tid=it["id"], ent=e: self._commit_edit_todo(tid, ent))
                e.bind("<Escape>", lambda _ev: self._cancel_edit_todo())
                e.focus_set()
                e.icursor("end")
                e.select_range(0, "end")
                continue
            var = tk.BooleanVar(value=bool(it["done"]))
            star = int(it.get("star") or 0)
            due_txt, due_col = prod.due_label(it.get("due"))
            dbtn = tk.Button(
                row, text="✕", font=f_small, relief="flat", bd=0, padx=4, pady=1, cursor="hand2",
                bg=bar_bg, fg="#c62828", activebackground="#c62828", activeforeground="#ffffff",
                command=lambda tid=it["id"]: self._delete_todo_by_id(tid),
            )
            dbtn.pack(side="right", padx=(2, 2))
            dbtn.bind("<MouseWheel>", self._on_wheel)
            cbtn = tk.Button(
                row, text="📋", font=f_small, relief="flat", bd=0, padx=4, pady=1, cursor="hand2",
                bg=bar_bg, fg=muted, activebackground=accent, activeforeground="#ffffff",
                command=lambda t=it["text"]: self.copy_text(t, "할 일을 복사했어요!"),
            )
            cbtn.pack(side="right", padx=(2, 2))
            cbtn.bind("<MouseWheel>", self._on_wheel)
            ebtn = tk.Button(
                row, text="✎", font=f_small, relief="flat", bd=0, padx=4, pady=1, cursor="hand2",
                bg=bar_bg, fg=accent, activebackground=border, activeforeground="#ffffff",
                command=lambda tid=it["id"]: self.start_edit_todo(tid),
            )
            ebtn.pack(side="right", padx=(2, 2))
            ebtn.bind("<Button-3>", lambda e, tid=it["id"]: self._todo_edit_menu(e, tid))
            ebtn.bind("<MouseWheel>", self._on_wheel)
            linked = self._linked_memo(it)
            mbtn = tk.Button(
                row, text="📝", font=f_small, relief="flat", bd=0, padx=5, pady=1, cursor="hand2",
                bg=border if linked else bar_bg,
                fg="#ffffff" if linked else muted,
                activebackground=accent, activeforeground="#ffffff",
                command=lambda tid=it["id"]: self._open_todo_memo(tid),
            )
            mbtn.pack(side="right", padx=(2, 2))
            mbtn.bind("<Button-3>", lambda e, tid=it["id"]: self._todo_memo_menu(e, tid))
            mbtn.bind("<MouseWheel>", self._on_wheel)
            due_btn = tk.Button(
                row, text=due_txt or "📅", font=mini_b if due_txt else f_small,
                relief="flat", bd=0, padx=4, pady=1, cursor="hand2",
                bg="#ffffff" if due_txt else bar_bg,
                fg=due_col or muted, activebackground=accent, activeforeground="#ffffff",
            )
            due_btn.configure(command=lambda tid=it["id"], b=due_btn: self._todo_due_menu(b, tid))
            due_btn.pack(side="right", padx=(2, 2))
            due_btn.bind("<MouseWheel>", self._on_wheel)
            sbtn = tk.Button(
                row, text="★" * star if star else "☆", font=mini_b if star else f_small,
                relief="flat", bd=0, padx=4, pady=1, cursor="hand2",
                bg=bar_bg, fg="#d97706" if star else muted,
                activebackground=border, activeforeground="#ffffff",
                command=lambda tid=it["id"]: self._cycle_todo_star(tid),
            )
            sbtn.pack(side="right", padx=(2, 2))
            sbtn.bind("<Button-3>", lambda e, tid=it["id"]: self._todo_tag_menu(e, tid))
            sbtn.bind("<MouseWheel>", self._on_wheel)
            cb = tk.Checkbutton(
                row, text=it["text"], variable=var,
                font=f_done if it["done"] else f_body,
                bg=bg, fg=muted if it["done"] else fg,
                activebackground=bg, activeforeground=fg,
                selectcolor="#ffffff", anchor="w", justify="left", wraplength=wrap,
                cursor="hand2",
                command=lambda tid=it["id"], v=var: self.app.todo_set_done(tid, v.get()),
            )
            cb.pack(side="left", fill="x", expand=True)
            cb.bind("<MouseWheel>", self._on_wheel)
            cb.bind("<Button-3>", lambda e, tid=it["id"]: self._todo_edit_menu(e, tid))
            for btn_w, tip in (
                (sbtn, "클릭: 중요도 ★ 변경 · 우클릭: #중요/#업무 태그"),
                (due_btn, "마감 기한 지정 (오늘/내일/금요일 등)"),
                (mbtn, "클릭: 연결 메모 열기 · 우클릭: 메모 연결/해제"),
                (ebtn, "클릭: 바로 수정 · 우클릭: 상세 수정 메뉴"),
                (cbtn, "할 일 내용 클립보드 복사"),
                (dbtn, "이 할 일 삭제"),
            ):
                self._bind_tip(btn_w, tip)

    def _refresh_memo_board(self):
        bg, bar_bg, border, fg, muted, accent = self._colors()
        f_body, _, f_small = self._fonts()
        for c in self.todo_rows.winfo_children():
            c.destroy()
        found = self.app.memos.search(self._memo_filter)
        total = len(self.app.memos.items)
        self.title_lbl.config(text=f"📝 메모 ({total})")
        self._set_default_status(f"총 {total}개 · 📌 개별 카드로 떼어내기 · 클릭=수정")
        if hasattr(self, "filter_bar"):
            mini_f = (f_small[0], max(8, f_small[1] - 1))
            mini_b = (f_small[0], max(8, f_small[1] - 1), "bold")
            self.filter_bar.configure(bg=bg)
            for c in self.filter_bar.winfo_children():
                c.destroy()
            tags = self.app.memos.tags()[:5] if hasattr(self.app.memos, "tags") else []
            if tags or self._memo_filter:
                chips = [("", f"전체 {total}")] + [(f"#{t}", f"#{t} {n}") for t, n in tags]
                for key, lbl_txt in chips:
                    active = self._memo_filter.casefold() == key.casefold()
                    tk.Button(
                        self.filter_bar, text=lbl_txt, font=mini_b if active else mini_f,
                        relief="flat", bd=0, padx=6, pady=1, cursor="hand2",
                        bg=border if active else bar_bg,
                        fg="#ffffff" if active else fg,
                        activebackground=accent, activeforeground="#ffffff",
                        command=lambda k=key: self._set_memo_filter(k),
                    ).pack(side="left", padx=(0, 4))
        if not found:
            msg = f"'{self._memo_filter}' 태그가 있는 메모가 없어요." if self._memo_filter else "저장된 메모가 없어요.\n아래 칸에 바로 적고 Enter!"
            lbl = tk.Label(self.todo_rows, text=msg,
                           font=f_body, bg=bg, fg=muted, justify="left", anchor="w")
            lbl.pack(anchor="w", pady=10)
            lbl.bind("<Button-3>", self._popup_menu)
            return
        wrap = max(150, int(self.rec.get("w", DEFAULT_W)) - 118)
        for idx, m in found[:30]:
            card = tk.Frame(self.todo_rows, bg="#ffffff", padx=8, pady=6,
                            highlightthickness=1, highlightbackground=bar_bg)
            card.pack(fill="x", pady=(0, 6))
            linked_todos = self.app.todos.find_by_memo_sid(m.get("sid")) if hasattr(self.app.todos, "find_by_memo_sid") else []
            if linked_todos:
                lt = linked_todos[0]
                t_mark = "☑️" if lt.get("done") else "🔗"
                t_txt = lt["text"]
                badge_lbl = tk.Label(
                    card, text=f"{t_mark} 할 일: {t_txt[:22]}{'…' if len(t_txt) > 22 else ''}",
                    font=(f_small[0], max(8, f_small[1] - 1), "bold"),
                    bg=bar_bg, fg=accent, anchor="w", padx=5, pady=1, cursor="hand2",
                )
                badge_lbl.pack(fill="x", pady=(0, 4))
                badge_lbl.bind("<Button-1>", lambda e: self.mgr.open_todo_sticky())
                badge_lbl.bind("<MouseWheel>", self._on_wheel)
            body_row = tk.Frame(card, bg="#ffffff")
            body_row.pack(fill="x")
            raw = m["text"].strip()
            lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
            preview = "\n".join(lines[:3])
            if len(preview) > 95:
                preview = preview[:94] + "…"
            elif len(lines) > 3:
                preview += " …"
            prefix = "⭐ " if m.get("pinned") else ""
            btns = tk.Frame(body_row, bg="#ffffff")
            btns.pack(side="right", anchor="ne", padx=(4, 0))
            pinned_desk = self.mgr.is_memo_pinned(m)
            tk.Button(btns, text="📋", font=f_small, relief="flat", bd=0,
                      bg="#ffffff", fg=muted, activebackground=bar_bg, cursor="hand2", padx=3,
                      command=lambda t=m["text"]: self.copy_text(t, "메모를 복사했어요!")).pack(side="left")
            tk.Button(btns, text="✓" if pinned_desk else "📌", font=f_small, relief="flat", bd=0,
                      bg=bar_bg if pinned_desk else "#ffffff", fg=accent if pinned_desk else muted,
                      activebackground=bar_bg, cursor="hand2", padx=3,
                      command=lambda memo=m: self.mgr.toggle_memo_pin(memo)).pack(side="left")
            tk.Button(btns, text="✕", font=f_small, relief="flat", bd=0,
                      bg="#ffffff", fg=muted, activebackground=bar_bg, cursor="hand2", padx=3,
                      command=lambda i=idx: self._delete_memo_at(i)).pack(side="left")
            lbl = tk.Label(body_row, text=prefix + (preview or "(빈 메모)"), font=f_body,
                           bg="#ffffff", fg="#1a1a1a", anchor="w", justify="left",
                           wraplength=wrap, cursor="hand2")
            lbl.pack(side="left", fill="x", expand=True)
            for w_click in (card, body_row, lbl):
                w_click.bind("<Button-1>", lambda e, memo=m: self._edit_memo(memo))
                w_click.bind("<MouseWheel>", self._on_wheel)
                w_click.bind("<Button-3>", self._popup_menu)

    def _set_memo_filter(self, key):
        self._memo_filter = "" if self._memo_filter.casefold() == key.casefold() and key != "" else key
        self._refresh_memo_board()

    def _edit_memo(self, memo):
        prod.MemoEditWindow(self.app, memo)

    def _delete_memo_at(self, idx):
        if hasattr(self.app, "memo_delete"):
            self.app.memo_delete(idx)
        else:
            if 0 <= idx < len(self.app.memos.items):
                self.mgr._local_trash.append(("memo", dict(self.app.memos.items[idx])))
            self.app.memos.delete(idx)
            self.mgr.sync_memos()
        if self.alive():
            self._flash_undo_toast("메모를 삭제했어요")

    def _flash_undo_toast(self, prefix):
        if not self.alive() or not hasattr(self, "status_lbl"):
            return
        self._flash_status(f"🗑 {prefix} · 클릭 또는 Ctrl+Z 로 되돌리기")
        self.status_lbl.config(cursor="hand2")
        self.status_lbl.bind("<Button-1>", lambda e: self._undo_last_delete())

    def _on_ctrl_z(self, e=None):
        fw = self.win.focus_get() if self.alive() else None
        if isinstance(fw, (tk.Entry, tk.Text)) and fw.get() if isinstance(fw, tk.Entry) else False:
            return None
        return self._undo_last_delete()

    def _undo_last_delete(self):
        if hasattr(self.app, "undo_delete") and (not hasattr(self.app, "has_trash") or self.app.has_trash()):
            msg = self.app.undo_delete()
            self._flash_status(f"↩ {msg}")
            return "break"
        if self.mgr._local_trash:
            kind, it = self.mgr._local_trash.pop()
            if kind == "todo":
                it = dict(it, id=max((x["id"] for x in self.app.todos.items), default=0) + 1)
                self.app.todos.items.append(it)
                self.app.todos.save()
                self.mgr.sync_todos()
                self._flash_status(f"↩ 할 일 '{it['text'][:18]}' 되살렸어요!")
            else:
                self.app.memos.items.insert(0, it)
                self.app.memos.save()
                self.mgr.sync_memos()
                self._flash_status("↩ 삭제한 메모를 되살렸어요!")
            return "break"
        self._flash_status("되돌릴 삭제 항목이 없어요.")
        return "break"

    def _add_todo_inline(self):
        text = self.todo_entry.get().strip()
        if not text:
            return
        self.todo_entry.delete(0, "end")
        self.app.todo_add(text)

    def _add_memo_inline(self):
        text = self.todo_entry.get().strip()
        if not text:
            return
        self.todo_entry.delete(0, "end")
        if hasattr(self.app, "memo_add"):
            self.app.memo_add(text)
        else:
            self.app.memos.add(text)
            self.mgr.sync_memos()

    def _refresh_memo(self):
        memo = self._memo_obj()
        if not memo:
            return
        self.title_lbl.config(text=self._memo_title())
        when = time.strftime("%m/%d %H:%M", time.localtime(memo.get("created", time.time())))
        linked = self.app.todos.find_by_memo_sid(memo.get("sid")) if hasattr(self.app.todos, "find_by_memo_sid") else []
        if linked:
            t_txt = linked[0]["text"]
            st = f"🔗 할 일: {t_txt[:18]}{'…' if len(t_txt) > 18 else ''} · {when}"
            self._set_default_status(st)
            self.status_lbl.config(cursor="hand2")
            self.status_lbl.bind("<Button-1>", lambda e: self.mgr.open_todo_sticky())
        else:
            self._set_default_status(f"{when} · 자동 저장 (Ctrl+S 즉시 저장)")
            self.status_lbl.config(cursor="")
            self.status_lbl.unbind("<Button-1>")
        cur = self.text.get("1.0", "end-1c")
        try:
            typing = self.win.focus_get() is self.text
        except (KeyError, tk.TclError):
            typing = False
        if cur != memo["text"] and not typing:     # 입력 중(아직 저장 전)인 내용은 덮어쓰지 않음
            self._syncing_text = True
            try:
                self.text.delete("1.0", "end")
                self.text.insert("1.0", memo["text"])
            finally:
                self._syncing_text = False

    def _flush_memo_edit(self):
        if self._save_job:
            try:
                self.win.after_cancel(self._save_job)
            except tk.TclError:
                pass
            self._save_job = None
        if not self.alive() or self.rec["kind"] != "memo":
            return
        memo = self._memo_obj()
        if not memo:
            return
        txt = self.text.get("1.0", "end-1c").strip()
        if txt != memo["text"]:
            self.app.memos.update(memo, txt)
            self.title_lbl.config(text=self._memo_title())
            self.mgr.sync_memo_board()
            w = self.app.ui_windows.get("memos") if hasattr(self.app, "ui_windows") else None
            if w and w.alive():
                w.refresh()

    def _rebuild_ctrl_bar(self):
        """상단 모니터 번호 이동 버튼 + 현재 모니터 2분할(좌우/상하)·4분할·원복 버튼 구성."""
        if not self.alive() or not hasattr(self, "mon_box"):
            return
        bg, bar_bg, border, fg, muted, accent = self._colors()
        _, _, f_small = self._fonts()
        mini_f = (f_small[0], max(8, f_small[1] - 1))
        mini_bold = (f_small[0], max(8, f_small[1] - 1), "bold")

        self.ctrl_bar.configure(bg=bg)
        self.mon_box.configure(bg=bg)
        self.split_box.configure(bg=bg)
        for c in self.mon_box.winfo_children():
            c.destroy()
        for c in self.split_box.winfo_children():
            c.destroy()

        mons = get_monitors()
        cur_mon = monitor_index_of(self.rec, mons)
        tk.Label(self.mon_box, text="모니터", font=mini_f, bg=bg, fg=muted).pack(side="left", padx=(0, 4))
        for idx in range(len(mons)):
            active = idx == cur_mon
            m_btn = tk.Button(
                self.mon_box, text=str(idx + 1),
                font=mini_bold if active else mini_f,
                relief="flat", bd=0, padx=6, pady=0, cursor="hand2",
                bg=border if active else bar_bg,
                fg="#ffffff" if active else fg,
                activebackground=accent, activeforeground="#ffffff",
                command=lambda i=idx: self.move_to_monitor(i),
            )
            m_btn.pack(side="left", padx=(0, 3))
            self._bind_tip(m_btn, f"모니터 {idx + 1}로 포스트잇 이동")

        btn_h = tk.Button(
            self.split_box, text="◫ 좌우▾", font=mini_f,
            relief="flat", bd=0, padx=5, pady=0, cursor="hand2",
            bg=bar_bg, fg=fg, activebackground=border, activeforeground="#ffffff",
        )
        btn_h.configure(command=lambda b=btn_h: self._open_axis_split_menu(b, "h"))
        btn_h.pack(side="left", padx=(3, 0))
        self._bind_tip(btn_h, "현재 모니터 좌우 2·3·4분할 배치")

        btn_v = tk.Button(
            self.split_box, text="⬓ 상하▾", font=mini_f,
            relief="flat", bd=0, padx=5, pady=0, cursor="hand2",
            bg=bar_bg, fg=fg, activebackground=border, activeforeground="#ffffff",
        )
        btn_v.configure(command=lambda b=btn_v: self._open_axis_split_menu(b, "v"))
        btn_v.pack(side="left", padx=(3, 0))
        self._bind_tip(btn_v, "현재 모니터 상하 2·3·4분할 배치")

        for label, cmd, tip in (
            ("⊞ 2×2", lambda: self.split_current_monitor("q4"), "현재 모니터 4분할 격자(2×2) 배치"),
            ("↺", self.restore_default_size, "포스트잇 기본 크기로 되돌리기"),
        ):
            s_btn = tk.Button(
                self.split_box, text=label, font=mini_f,
                relief="flat", bd=0, padx=5, pady=0, cursor="hand2",
                bg=bar_bg, fg=fg, activebackground=border, activeforeground="#ffffff",
                command=cmd,
            )
            s_btn.pack(side="left", padx=(3, 0))
            self._bind_tip(s_btn, tip)

    def _open_axis_split_menu(self, widget, axis):
        """상단 '◫ 좌우▾' / '⬓ 상하▾' 클릭 시 2·3·4분할 + 개별 위치 스냅 드롭다운 표시."""
        is_h = axis == "h"
        title = "좌우" if is_h else "상하"
        unit = "열" if is_h else "행"
        m = tk.Menu(self.win, tearoff=0)
        for n in (2, 3, 4):
            m.add_command(label=f"{title} {n}분할 (현재 모니터 {n}{unit})",
                          command=lambda mode=f"{axis}{n}": self.split_current_monitor(mode))
        m.add_separator()
        for n in (2, 3, 4):
            sub = tk.Menu(m, tearoff=0)
            for idx in range(n):
                sub.add_command(label=f"{idx + 1}번째 칸 ({idx + 1}/{n})",
                                command=lambda p=n, i=idx: self.snap_to_axis_slot(axis, p, i))
            m.add_cascade(label=f"이 창만 {title} {n}분할 칸으로", menu=sub)
        try:
            x = widget.winfo_rootx()
            y = widget.winfo_rooty() + widget.winfo_height()
            m.tk_popup(x, y)
        finally:
            m.grab_release()

    def snap_to_axis_slot(self, axis, parts, index):
        """이 포스트잇 하나만 현재 모니터 좌우/상하 N분할의 특정 칸에 스냅."""
        mons = get_monitors()
        mon_idx = monitor_index_of(self.rec, mons)
        x, y, w, h = compute_snap_slot(mons[mon_idx][1], axis, parts, index)
        self.rec["x"], self.rec["y"], self.rec["w"], self.rec["h"] = int(x), int(y), int(w), int(h)
        self.rec["collapsed"] = False
        self.mgr.save()
        self._apply_body_state()
        self._rebuild_ctrl_bar()
        if self.rec["kind"] in ("todo", "memo_board"):
            self.refresh_content()

    def move_to_monitor(self, idx):
        """지정한 번호의 모니터로 이 포스트잇을 이동."""
        mons = get_monitors()
        if not (0 <= idx < len(mons)):
            return
        nx, ny, nw, nh = compute_move_to_monitor(self.rec, idx, mons)
        self.rec["x"], self.rec["y"], self.rec["w"], self.rec["h"] = nx, ny, nw, nh
        self.mgr.save()
        if self.rec["kind"] == "memo":
            self.mgr.set_memo_monitor(idx)        # 이후 새로 여는 메모 포스트잇도 이 모니터에서 열림
        self._apply_geometry()
        self._rebuild_ctrl_bar()
        if self.rec["kind"] in ("todo", "memo_board"):
            self.refresh_content()
        _place_z_order(self.win, self.rec.get("topmost", False), lift=True)

    def split_current_monitor(self, mode):
        """현재 이 포스트잇이 있는 모니터에서 2분할(좌우/상하) 또는 4분할 배치."""
        self.mgr.split_monitor_of(self.rec["id"], mode)

    def snap_to_slot(self, slot):
        """이 포스트잇 하나만 현재 모니터의 특정 절반/사분면에 스냅."""
        mons = get_monitors()
        idx = monitor_index_of(self.rec, mons)
        x, y, w, h = compute_snap_rect(mons[idx][1], slot)
        self.rec["x"], self.rec["y"], self.rec["w"], self.rec["h"] = int(x), int(y), int(w), int(h)
        self.rec["collapsed"] = False
        self.mgr.save()
        self._apply_body_state()
        self._rebuild_ctrl_bar()
        if self.rec["kind"] in ("todo", "memo_board"):
            self.refresh_content()

    def restore_default_size(self):
        """분할 후 기본 포스트잇 크기로 복원."""
        dw, dh = self.mgr.default_size(self.rec["kind"])
        self.rec["w"], self.rec["h"] = dw, dh
        self.rec["collapsed"] = False
        self.mgr.clamp_record(self.rec)
        self.mgr.save()
        self._apply_body_state()
        self._rebuild_ctrl_bar()
        if self.rec["kind"] in ("todo", "memo_board"):
            self.refresh_content()

    # ----- 테마 · 색상 · 상태 반영
    def apply_style(self):
        if not self.alive():
            return
        bg, bar_bg, border, fg, muted, accent = self._colors()
        hc = theme.is_high_contrast(self._theme_mode())
        f_body, f_bold, f_small = self._fonts()
        hdr_h, ctrl_h, ftr_h = self._bar_heights()

        self.win.configure(bg=border)
        pad = 3 if hc else 2
        self.shell.pack_configure(padx=pad, pady=pad)
        self.shell.configure(bg=bg)
        self.header.configure(bg=bar_bg, height=hdr_h)
        self.ctrl_bar.configure(bg=bg, height=ctrl_h)
        self.title_lbl.configure(bg=bar_bg, fg=fg, font=f_bold)
        for btn in (self.close_btn, self.fold_btn, self.pin_btn, self.lock_btn, self.copy_btn, self.add_btn):
            btn.configure(bg=bar_bg, fg=fg, activebackground=bg, activeforeground=fg, font=f_small)
        self.color_btn.configure(bg=bar_bg, fg=border, activebackground=bg, activeforeground=border, font=f_small)
        self.body.configure(bg=bg)
        self.lock_frame.configure(bg=bg)
        self.lock_icon.configure(bg=bg, fg=accent, font=(f_bold[0], f_bold[1] + 10, "bold"))
        self.lock_title.configure(bg=bg, fg=fg, font=f_bold)
        self.lock_hint.configure(bg=bg, fg=muted, font=f_small)
        self.footer.configure(bg=bg, height=ftr_h)
        self.status_lbl.configure(bg=bg, fg=muted, font=f_small)
        self.grip.configure(bg=bg, fg=muted, font=f_bold)
        if self.rec["kind"] in ("todo", "memo_board"):
            self.add_bar.configure(bg=bg)
            self.list_wrap.configure(bg=bg)
            self.todo_entry.configure(font=f_body, highlightbackground=border, highlightcolor=accent)
            self.todo_add_btn.configure(font=f_small, bg=border, activebackground=accent)
            self.todo_canvas.configure(bg=bg)
            self.todo_rows.configure(bg=bg)
        else:
            self.text.configure(bg=bg, fg=fg, insertbackground=fg, font=f_body)
        self._update_pin_visual()
        self._rebuild_ctrl_bar()
        self._apply_geometry()
        self.refresh_content()

    def _update_pin_visual(self):
        bg, bar_bg, border, fg, muted, accent = self._colors()
        pinned = bool(self.rec.get("topmost", False))
        self.pin_btn.configure(fg=accent if pinned else muted,
                               bg=bg if pinned else bar_bg)

    def _apply_body_state(self):
        self.body.pack_forget()
        self.lock_frame.pack_forget()
        if self.rec.get("collapsed"):
            self.footer.pack_forget()
            self.fold_btn.configure(text="▸")
        else:
            self.footer.pack(side="bottom", fill="x")
            if self.rec.get("locked"):
                self.lock_frame.pack(fill="both", expand=True)
            else:
                self.body.pack(fill="both", expand=True)
            self.fold_btn.configure(text="—")
        self.lock_btn.configure(text="🔒" if self.rec.get("locked") else "🔓")
        self._apply_geometry()

    def _apply_geometry(self):
        hdr_h, ctrl_h, _ = self._bar_heights()
        min_w, min_h = self.mgr.min_size()
        def_w, def_h = self.mgr.default_size(self.rec["kind"])
        x, y = int(self.rec.get("x", 100)), int(self.rec.get("y", 80))
        w = max(min_w, int(self.rec.get("w", def_w)))
        h = (hdr_h + ctrl_h + 6) if self.rec.get("collapsed") else max(min_h, int(self.rec.get("h", def_h)))
        self.win.geometry(f"{w}x{h}+{x}+{y}")

    # ----- 사용자 조작
    def cycle_color(self, color=None):
        if color and color in STICKY_COLORS:
            nxt = color
        else:
            cur = self.rec.get("color", "yellow")
            nxt = COLOR_ORDER[(COLOR_ORDER.index(cur) + 1) % len(COLOR_ORDER)] if cur in COLOR_ORDER else "yellow"
        self.rec["color"] = nxt
        self.mgr.save()
        self.apply_style()

    def toggle_topmost(self):
        self.rec["topmost"] = not bool(self.rec.get("topmost", False))
        self.mgr.save()
        self._update_pin_visual()
        _place_z_order(self.win, self.rec["topmost"])

    def toggle_lock(self):
        self.rec["locked"] = not bool(self.rec.get("locked", False))
        self.mgr.save()
        self._apply_body_state()

    def toggle_collapse(self):
        self.rec["collapsed"] = not bool(self.rec.get("collapsed", False))
        self.mgr.save()
        self._apply_body_state()

    def new_note(self):
        self.mgr.create_memo_sticky()

    def detach(self):
        if self.rec["kind"] == "memo":
            self._flush_memo_edit()
        self.mgr.detach(self.rec["id"])

    def _register_memo_as_todo(self):
        if self.rec["kind"] != "memo":
            return
        self._flush_memo_edit()
        memo = self._memo_obj()
        if not memo:
            return
        if hasattr(self.app, "memo_register_as_todo"):
            todo = self.app.memo_register_as_todo(memo)
        else:
            first = next((ln.strip() for ln in memo["text"].splitlines() if ln.strip()), "")
            todo = self.app.todos.add(first[:120]) if first else None
            if todo:
                sid = ensure_memo_id(memo)
                self.app.memos.save()
                self.app.todos.set_memo_sid(todo["id"], sid)
                self.mgr.sync_todos()
                self.mgr.sync_memos()
        if todo:
            self._flash_status(f"✓ 할 일로 등록·연결했어요!")

    def _delete_this_memo(self):
        if self.rec["kind"] != "memo":
            return
        memo = self._memo_obj()
        if not memo:
            self.mgr.detach(self.rec["id"])
            return
        idx = self.app.memos.index(memo)
        if idx >= 0:
            self._delete_memo_at(idx)

    def bring_to_front(self):
        if not self.alive():
            return
        self.win.deiconify()
        self.win.lift()
        if self.rec.get("topmost"):
            _place_z_order(self.win, True)

    def _start_drag(self, e):
        self._drag = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def _on_drag(self, e):
        if not self._drag:
            return
        dx, dy = self._drag
        nx, ny = int(e.x_root - dx), int(e.y_root - dy)
        self.rec["x"], self.rec["y"] = nx, ny
        self.win.geometry(f"+{nx}+{ny}")

    def _end_drag(self, _e):
        if self._drag:
            self._drag = None
            self.mgr.clamp_record(self.rec)
            self._apply_geometry()
            self._rebuild_ctrl_bar()
            self.mgr.save()

    def _start_resize(self, e):
        if self.rec.get("collapsed"):
            return
        self._resize = (e.x_root, e.y_root, self.win.winfo_width(), self.win.winfo_height())

    def _on_resize(self, e):
        if not self._resize:
            return
        x0, y0, w0, h0 = self._resize
        min_w, min_h = self.mgr.min_size()
        nw = max(min_w, min(1100, w0 + (e.x_root - x0)))
        nh = max(min_h, min(1100, h0 + (e.y_root - y0)))
        self.rec["w"], self.rec["h"] = int(nw), int(nh)
        self.win.geometry(f"{int(nw)}x{int(nh)}")

    def _end_resize(self, _e):
        if self._resize:
            self._resize = None
            self.mgr.save()
            if self.rec["kind"] in ("todo", "memo_board"):
                self.refresh_content()

    def _popup_menu(self, e):
        m = tk.Menu(self.win, tearoff=0)
        m.add_command(label="📋 클립보드에 복사", command=self.copy_all_content)
        m.add_command(label="+ 새 메모 포스트잇", command=self.new_note)
        can_undo = (hasattr(self.app, "has_trash") and self.app.has_trash()) or bool(self.mgr._local_trash)
        if can_undo:
            m.add_command(label="↩ 방금 지운 항목 되돌리기 (Ctrl+Z)", command=self._undo_last_delete)
        if self.rec["kind"] != "todo":
            m.add_command(label="📌 오늘 할 일 포스트잇 열기", command=self.mgr.open_todo_sticky)
        if self.rec["kind"] != "memo_board":
            m.add_command(label="📝 메모 모음 포스트잇 열기", command=self.mgr.open_memo_board_sticky)
        cm = tk.Menu(m, tearoff=0)
        for ck in COLOR_ORDER:
            name = STICKY_COLORS[ck][0]
            mark = "✓ " if self.rec.get("color") == ck else "   "
            cm.add_command(label=f"{mark}{name}", command=lambda c=ck: self.cycle_color(c))
        m.add_cascade(label="색상 바꾸기", menu=cm)
        m.add_command(label="📌 항상 위 풀기 (바탕화면 고정)" if self.rec.get("topmost") else "📌 항상 위 고정",
                      command=self.toggle_topmost)
        m.add_command(label="🔓 잠금 풀기" if self.rec.get("locked") else "🔒 내용 가리기 (잠금)",
                      command=self.toggle_lock)
        m.add_command(label="펼치기" if self.rec.get("collapsed") else "접기", command=self.toggle_collapse)
        m.add_separator()
        mons = get_monitors()
        if len(mons) > 1:
            mm = tk.Menu(m, tearoff=0)
            cur_mon = monitor_index_of(self.rec, mons)
            for idx in range(len(mons)):
                mark = "✓ " if idx == cur_mon else "   "
                mm.add_command(label=f"{mark}모니터 {idx + 1}", command=lambda i=idx: self.move_to_monitor(i))
            m.add_cascade(label="모니터 이동", menu=mm)
        sm = tk.Menu(m, tearoff=0)
        for n in (2, 3, 4):
            sm.add_command(label=f"◫ 좌우 {n}분할 ({n}열)", command=lambda mode=f"h{n}": self.split_current_monitor(mode))
        sm.add_separator()
        for n in (2, 3, 4):
            sm.add_command(label=f"⬓ 상하 {n}분할 ({n}행)", command=lambda mode=f"v{n}": self.split_current_monitor(mode))
        sm.add_separator()
        sm.add_command(label="⊞ 격자 4분할 (2×2)", command=lambda: self.split_current_monitor("q4"))
        sm.add_separator()
        for lb, sl in (("이 창만 왼쪽 절반", "left"), ("이 창만 오른쪽 절반", "right"),
                       ("이 창만 위쪽 절반", "top"), ("이 창만 아래쪽 절반", "bottom"),
                       ("이 창만 좌상 (1/4)", "tl"), ("이 창만 우상 (1/4)", "tr"),
                       ("이 창만 좌하 (1/4)", "bl"), ("이 창만 우하 (1/4)", "br")):
            sm.add_command(label=lb, command=lambda s=sl: self.snap_to_slot(s))
        sm.add_separator()
        sm.add_command(label="↺ 기본 크기로 복원", command=self.restore_default_size)
        m.add_cascade(label="현재 모니터 분할 배치", menu=sm)
        m.add_command(label="포스트잇 가지런히 정렬", command=self.mgr.arrange)
        if self.rec["kind"] == "todo":
            done_cnt = sum(1 for it in self.app.todos.items if it.get("done"))
            if done_cnt:
                m.add_command(label=f"🧹 완료한 할 일 정리 ({done_cnt}개)", command=self._clear_done_todos)
            m.add_command(label="할 일 전체 창 열기...", command=lambda: self.app.open_window("todo"))
        else:
            m.add_command(label="메모 목록 창 열기...", command=lambda: self.app.open_window("memos"))
        m.add_command(label="📖 그림 도움말...", command=lambda: self.app.open_window("help"))
        m.add_separator()
        if self.rec["kind"] == "memo":
            m.add_command(label="✅ 이 메모를 할 일로 등록 (연결)", command=self._register_memo_as_todo)
            m.add_command(label="🗑 메모 영구 삭제 (수정창·포스트잇 함께 삭제)", command=self._delete_this_memo)
            m.add_separator()
        m.add_command(label="바탕화면에서 떼기 (내용 유지)", command=self.detach)
        if getattr(self.app, "sticky_only", False):
            m.add_separator()
            if hasattr(self.app, "relaunch_from_sticky"):
                m.add_command(label="🐾 데스크톱 펫 다시 켜기", command=self.app.relaunch_from_sticky)
            m.add_command(label="포스트잇 모두 닫기 (완전 종료)", command=lambda: self.app.quit(keep_stickies=False))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def close(self):
        if self.rec["kind"] == "memo":
            self._flush_memo_edit()
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class StickyManager:
    """바탕화면 포스트잇 전체 관리자 (저장·복원·할 일/메모 양방향 동기화)."""

    def __init__(self, app, path=None):
        self.app = app
        self.path = path or STICKIES_FILE
        self.records = []          # [{id, kind, memo_sid?, color, x, y, w, h, topmost, locked, collapsed}]
        self.windows = {}          # id -> StickyNoteWindow
        self._split_state = {}     # (mon_idx, mode) -> 회전 오프셋
        self._local_trash = []     # 테스트/단독 모드용 삭제 복원 스택
        self.visible = bool(app.settings.get("sticky_on", True))
        self._load()

    def ui_scale(self):
        """DPI 배율 × 글자 크기 배율."""
        dpi = _dpi_scale(getattr(self.app, "root", None))
        sc = self.app.font_scale() if hasattr(self.app, "font_scale") else "large"
        return max(1.0, min(2.4, dpi * _FONT_UI_MULT.get(sc, 1.1)))

    def _primary_work_area(self):
        try:
            return monitor_info(10, 10)[1]
        except Exception:
            return (0, 0, 1280, 720)

    def min_size(self):
        s = self.ui_scale()
        return int(round(BASE_MIN_W * s)), int(round(BASE_MIN_H * s))

    def default_size(self, kind="memo"):
        s = self.ui_scale()
        l, t, r, b = self._primary_work_area()
        sw, sh = max(640, r - l), max(480, b - t)
        bw, bh = (BASE_MEMO_W, BASE_MEMO_H) if kind == "memo" else (BASE_W, BASE_H)
        w = min(int(sw * 0.42), max(int(round(bw * s)), 340))
        h = min(int(sh * 0.68), max(int(round(bh * s)), 340))
        return w, h

    def set_memo_monitor(self, idx):
        """개별 메모 포스트잇을 새로 열 때 쓸 모니터 순번(0-based) 기억."""
        settings = getattr(self.app, "settings", None)
        if isinstance(settings, dict) and settings.get("sticky_memo_monitor") != idx:
            settings["sticky_memo_monitor"] = int(idx)
            try:
                self.app.save_settings()
            except Exception:
                pass

    def _memo_work_area(self):
        """메모 포스트잇이 열릴 모니터 작업 영역 (마지막으로 이동 버튼으로 고른 모니터, 없으면 주 모니터)."""
        settings = getattr(self.app, "settings", None)
        idx = settings.get("sticky_memo_monitor", -1) if isinstance(settings, dict) else -1
        if isinstance(idx, int) and idx >= 0:
            mons = get_monitors()
            if idx < len(mons):
                return tuple(mons[idx][1])
        return self._primary_work_area()

    def _default_pos(self, index=0, kind="todo"):
        l, t, r, b = self._memo_work_area() if kind == "memo" else self._primary_work_area()
        w, h = self.default_size(kind)
        gap = max(18, int(round(20 * self.ui_scale())))
        per_col = max(1, (b - t - gap) // (h + gap))
        col, row = divmod(index, per_col)
        x = max(l + gap, r - w - gap - col * (w + gap))
        y = min(b - h - gap, t + gap + row * (h + gap))
        return int(x), int(max(t + gap, y))

    def clamp_record(self, rec):
        l, t, r, b = monitor_info(rec.get("x", 100), rec.get("y", 80))[1]
        min_w, min_h = self.min_size()
        def_w, def_h = self.default_size(rec.get("kind", "memo"))
        w = max(min_w, int(rec.get("w", def_w)))
        h = (int(round(BASE_HEADER_H * self.ui_scale())) + 6) if rec.get("collapsed") else max(min_h, int(rec.get("h", def_h)))
        rec["x"] = int(max(l, min(rec.get("x", l + 20), r - min(w, 100))))
        rec["y"] = int(max(t, min(rec.get("y", t + 20), b - min(h, 50))))

    def _pick_free_pos(self, kind, skip_id=None):
        """기존 포스트잇과 겹치지 않는 기본 배치 좌표 선택."""
        used = [(r.get("x", 0), r.get("y", 0)) for r in self.records if r.get("id") != skip_id]
        for idx in range(max(6, len(used) + 2)):
            x, y = self._default_pos(idx, kind=kind)
            if all(abs(x - ux) > 40 or abs(y - uy) > 40 for ux, uy in used):
                return x, y
        return self._default_pos(len(used), kind=kind)

    def _make_default_record(self, kind, index=0):
        w, h = self.default_size(kind)
        x, y = self._default_pos(index, kind=kind)
        if kind == "todo":
            return {"id": "todo", "kind": "todo", "memo_sid": None, "color": "yellow",
                    "x": x, "y": y, "w": w, "h": h,
                    "topmost": False, "locked": False, "collapsed": False}
        return {"id": "memo_board", "kind": "memo_board", "memo_sid": None, "color": "green",
                "x": x, "y": y, "w": w, "h": h,
                "topmost": False, "locked": False, "collapsed": False}

    def _load(self):
        existed = os.path.exists(self.path)
        raw = prod.load_json(self.path, None) if existed else None
        version = 1
        items_raw = None
        if isinstance(raw, dict) and isinstance(raw.get("items"), list):
            version = int(raw.get("v", 2))
            items_raw = raw["items"]
        elif isinstance(raw, list):
            version = 1
            items_raw = raw

        if items_raw is not None:
            min_w, min_h = self.min_size()
            out = []
            for d in items_raw:
                if not isinstance(d, dict) or d.get("kind") not in ("todo", "memo_board", "memo") or not d.get("id"):
                    continue
                kind = d["kind"]
                def_w, def_h = self.default_size(kind)
                w = int(d.get("w", def_w))
                h = int(d.get("h", def_h))
                # v1(너무 작았던 기본 크기) -> v2 자동 확대
                if version < SCHEMA_VERSION and w <= 300 and h <= 300:
                    w, h = def_w, def_h
                out.append({
                    "id": str(d["id"]),
                    "kind": kind,
                    "memo_sid": d.get("memo_sid"),
                    "color": d["color"] if d.get("color") in STICKY_COLORS else ("green" if kind == "memo_board" else "yellow"),
                    "x": int(d.get("x", 100)),
                    "y": int(d.get("y", 80)),
                    "w": max(min_w, w),
                    "h": max(min_h, h),
                    "topmost": bool(d.get("topmost", False)),
                    "locked": bool(d.get("locked", False)),
                    "collapsed": bool(d.get("collapsed", False)),
                })
            self.records = out
            if version < SCHEMA_VERSION:
                # v1 사용자도 '📝 메모' 모음 포스트잇을 자동 추가하고 넉넉한 위치로 정리
                if not any(r["kind"] == "memo_board" for r in self.records):
                    self.records.append(self._make_default_record("memo_board", len(self.records)))
                for i, r in enumerate(self.records):
                    r["x"], r["y"] = self._default_pos(i, kind=r["kind"])
                self.save()
        elif not existed:
            # 첫 실행: 바탕화면에서 바로 출발 — '📌 오늘 할 일' + '📝 메모' 나란히 배치
            self.records = [
                self._make_default_record("todo", 0),
                self._make_default_record("memo_board", 1),
            ]
            self.save()

    def save(self):
        prod.save_json(self.path, {"v": SCHEMA_VERSION, "items": self.records})

    def find_memo(self, sid):
        if not sid:
            return None
        for m in self.app.memos.items:
            if m.get("sid") == sid:
                return m
        return None

    def is_memo_pinned(self, memo):
        sid = memo.get("sid")
        return bool(sid and any(r["kind"] == "memo" and r.get("memo_sid") == sid for r in self.records))

    def has_todo_sticky(self):
        return any(r["kind"] == "todo" for r in self.records)

    def has_memo_board_sticky(self):
        return any(r["kind"] == "memo_board" for r in self.records)

    def start(self):
        """앱 시작 시 오늘 할 일·메모 포스트잇을 항상 함께 띄움 (누락 복원 + 완전 겹침 방지)."""
        if not self.visible:
            return
        self._prune_orphans()
        changed = False
        if not self.has_todo_sticky():
            rec = self._make_default_record("todo", 0)
            rec["x"], rec["y"] = self._pick_free_pos("todo")
            self.records.insert(0, rec)
            changed = True
        if not self.has_memo_board_sticky():
            rec = self._make_default_record("memo_board", len(self.records))
            rec["x"], rec["y"] = self._pick_free_pos("memo_board")
            self.records.append(rec)
            changed = True
        # 두 포스트잇이 정확히 같은 자리에 겹쳐 가려지지 않게 분리
        seen_pos = []
        for rec in self.records:
            rx, ry = rec.get("x", 0), rec.get("y", 0)
            if any(abs(rx - sx) <= 16 and abs(ry - sy) <= 16 for sx, sy in seen_pos):
                rec["x"], rec["y"] = self._pick_free_pos(rec["kind"], skip_id=rec["id"])
                changed = True
            seen_pos.append((rec["x"], rec["y"]))
        if changed:
            self.save()
        for rec in list(self.records):
            try:
                w = self._open_window(rec)
                if w and w.alive():
                    w.bring_to_front()
            except Exception:
                import traceback
                traceback.print_exc()

    def _prune_orphans(self):
        """이미 삭제된 메모를 가리키는 개별 포스트잇 기록 정리."""
        valid = []
        changed = False
        for r in self.records:
            if r["kind"] == "memo" and not self.find_memo(r.get("memo_sid")):
                changed = True
                w = self.windows.pop(r["id"], None)
                if w:
                    w.close()
                continue
            valid.append(r)
        if changed:
            self.records = valid
            self.save()

    def _open_window(self, rec):
        w = self.windows.get(rec["id"])
        if w and w.alive():
            w.bring_to_front()
            return w
        self.clamp_record(rec)
        w = StickyNoteWindow(self, rec)
        self.windows[rec["id"]] = w
        return w

    def _update_tray(self):
        if getattr(self.app, "tray", None) and not getattr(self.app, "sticky_only", False):
            self.app.tray.update_menu()

    def set_visible(self, on):
        self.visible = bool(on)
        self.app.settings["sticky_on"] = self.visible
        self.app.save_settings()
        if self.visible:
            if not self.records:
                self.records = [
                    self._make_default_record("todo", 0),
                    self._make_default_record("memo_board", 1),
                ]
                self.save()
            self.start()
        else:
            self.close_all()
        self._update_tray()

    def toggle_visible(self):
        self.set_visible(not self.visible)

    def open_todo_sticky(self):
        """'📌 오늘 할 일' 포스트잇을 바탕화면에 붙이거나 앞으로 가져옴."""
        self.visible = True
        self.app.settings["sticky_on"] = True
        self.app.save_settings()
        rec = next((r for r in self.records if r["kind"] == "todo"), None)
        if not rec:
            rec = self._make_default_record("todo", len(self.records))
            self.records.insert(0, rec)
            self.save()
        w = self._open_window(rec)
        w.refresh_content()
        self._update_tray()
        return w

    def open_memo_board_sticky(self):
        """'📝 메모' 모음 포스트잇을 바탕화면에 붙이거나 앞으로 가져옴."""
        self.visible = True
        self.app.settings["sticky_on"] = True
        self.app.save_settings()
        rec = next((r for r in self.records if r["kind"] == "memo_board"), None)
        if not rec:
            rec = self._make_default_record("memo_board", len(self.records))
            self.records.append(rec)
            self.save()
        w = self._open_window(rec)
        w.refresh_content()
        self._update_tray()
        return w

    def pin_memo(self, memo, color=None):
        """기존 메모를 개별 바탕화면 포스트잇 카드로 붙임."""
        sid = ensure_memo_id(memo)
        self.app.memos.save()
        self.visible = True
        self.app.settings["sticky_on"] = True
        self.app.save_settings()
        rec = next((r for r in self.records if r["kind"] == "memo" and r.get("memo_sid") == sid), None)
        if not rec:
            dw, dh = self.default_size("memo")
            x, y = self._default_pos(len(self.records), kind="memo")
            col = color if color in STICKY_COLORS else COLOR_ORDER[(len(self.records) + 1) % len(COLOR_ORDER)]
            rec = {"id": f"m_{sid}", "kind": "memo", "memo_sid": sid, "color": col,
                   "x": x, "y": y, "w": dw, "h": dh,
                   "topmost": False, "locked": False, "collapsed": False}
            self.records.append(rec)
            self.save()
        elif color in STICKY_COLORS:
            rec["color"] = color
            self.save()
        w = self._open_window(rec)
        w.apply_style()
        self.sync_memo_board()
        self._update_tray()
        return w

    def toggle_memo_pin(self, memo):
        """메모 목록 창·메모 모음 포스트잇용: 개별 카드로 붙어 있으면 떼고, 없으면 붙임."""
        sid = memo.get("sid")
        rec = next((r for r in self.records if r["kind"] == "memo" and r.get("memo_sid") == sid), None) if sid else None
        if rec:
            self.detach(rec["id"])
            return False
        self.pin_memo(memo)
        return True

    def create_memo_sticky(self, text="", color=None):
        """새 메모를 만들어 memos.json에 저장하고 곧바로 바탕화면 포스트잇으로 붙임."""
        self.app.memos.add(text)
        memo = self.app.memos.items[0]
        w = self.pin_memo(memo, color=color)
        if hasattr(self.app, "after_memo_change"):
            self.app.after_memo_change()
        if w and w.alive() and hasattr(w, "text") and not text:
            w.text.focus_set()
        return w

    def detach(self, rid):
        """바탕화면에서 포스트잇 하나를 뗌 (메모·할 일 원본 데이터는 유지)."""
        self.records = [r for r in self.records if r["id"] != rid]
        self.save()
        w = self.windows.pop(rid, None)
        if w:
            w.close()
        self.sync_memo_board()
        mw = self.app.ui_windows.get("memos") if hasattr(self.app, "ui_windows") else None
        if mw and mw.alive():
            mw.refresh()
        self._update_tray()
        if getattr(self.app, "sticky_only", False) and not any(w and w.alive() for w in self.windows.values()):
            self.app.quit(keep_stickies=False)

    def split_monitor_of(self, rid, mode="h2", mons=None):
        """rid 포스트잇이 위치한 모니터에서 포스트잇들을 2분할(h2/v2) 또는 4분할(q4) 배치."""
        mons = mons or get_monitors()
        target = next((r for r in self.records if r["id"] == rid), None)
        if not target or not mons:
            return []
        mon_idx = monitor_index_of(target, mons)
        work = mons[mon_idx][1]
        group = [r for r in self.records if monitor_index_of(r, mons) == mon_idx]
        if not group:
            group = [target]
        # 기준 포스트잇이 맨 앞에 오도록 유지
        if target in group:
            group = [target] + [r for r in group if r is not target]
        key = (mon_idx, mode)
        offset = self._split_state.get(key, 0)
        rects = compute_split_rects(work, mode, len(group), offset=offset)
        self._split_state[key] = offset + 1
        for rec, (x, y, w, h) in zip(group, rects):
            rec["x"], rec["y"], rec["w"], rec["h"] = int(x), int(y), int(w), int(h)
            rec["collapsed"] = False
            win = self.windows.get(rec["id"])
            if win and win.alive():
                win._apply_body_state()
                win._rebuild_ctrl_bar()
                win.refresh_content()
                _place_z_order(win.win, rec.get("topmost", False))
        self.save()
        return rects

    def arrange(self):
        """열려 있는 모든 포스트잇을 넉넉한 크기로 바탕화면 오른쪽에 가지런히 정렬."""
        for i, rec in enumerate(self.records):
            dw, dh = self.default_size(rec["kind"])
            rec["w"] = dw
            rec["h"] = dh
            rec["x"], rec["y"] = self._default_pos(i, kind=rec["kind"])
            rec["collapsed"] = False
            w = self.windows.get(rec["id"])
            if w and w.alive():
                w._apply_body_state()
                w._rebuild_ctrl_bar()
                w.refresh_content()
        self.save()

    def sync_todos(self):
        """할 일 변경 시 바탕화면 할 일 포스트잇 + 연결된 메모 배지 즉시 갱신."""
        w = self.windows.get("todo")
        if w and w.alive():
            w.refresh_content()
        self.sync_memo_board()
        for r in list(self.records):
            if r["kind"] == "memo":
                mw = self.windows.get(r["id"])
                if mw and mw.alive():
                    mw._refresh_memo()

    def sync_memo_board(self):
        """메모 모음 포스트잇 즉시 갱신."""
        w = self.windows.get("memo_board")
        if w and w.alive():
            w.refresh_content()

    def sync_memos(self):
        """메모 추가·수정·삭제 시 메모 모음 + 개별 메모 포스트잇 모두 즉시 동기화."""
        self._prune_orphans()
        self.sync_memo_board()
        for r in list(self.records):
            if r["kind"] == "memo":
                w = self.windows.get(r["id"])
                if w and w.alive():
                    w.refresh_content()

    def apply_theme(self):
        """앱 테마·글자 크기·폰트 변경 시 모든 포스트잇에 즉시 반영."""
        for w in list(self.windows.values()):
            if w and w.alive():
                w.apply_style()

    def close_all(self):
        for w in list(self.windows.values()):
            if w:
                w.close()
        self.windows.clear()
