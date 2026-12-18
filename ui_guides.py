"""
온보딩 및 단축키 UI 창:
- ShortcutWindow: 전역 단축키와 마우스·창 조작 팁 치트시트
- HotkeyConfigWindow: 사용자가 직접 키 조합을 눌러 전역 단축키를 지정·해제·초기화하는 창
- WelcomeWindow: 최초 실행 시 1회 표시되는 시작 가이드
"""
import tkinter as tk
from tkinter import ttk

import productivity as prod
import theme
from productivity import BOLD, DEFAULT_HOTKEY_MAP, FONT, HOTKEY_DEFS, SMALL, Window


MOUSE_TIPS = [
    ("펫 왼쪽 클릭", "그 펫과 대화 창 열기 (왕관 쓴 펫 = 슈퍼 비서)"),
    ("펫 오른쪽 클릭", "맡은 일 바로가기 · 이름 · 멈추기 · 모니터 이동 메뉴"),
    ("바탕화면 빈 곳 더블클릭", "모든 펫 그 자리에 멈추기 (얼음) / 다시 움직이기"),
    ("보조 창 제목표시줄 더블클릭", "다음 모니터로 창 이동 (다중 모니터 환경)"),
    ("대화 창 ↑ / ↓ / Esc", "보낸 말 다시 불러오기 / 입력 비우기·닫기"),
    ("메모 창 Enter / Shift+Enter", "줄바꿈 / 바로 저장"),
]

_MOD_KEYSYMS = {"Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R",
                "Super_L", "Super_R", "Win_L", "Win_R", "Meta_L", "Meta_R"}

# Tk keysym -> 정규화 키 이름 (영문/숫자/특수키)
_TK_KEYSYM = {
    "space": "Space", "Tab": "Tab", "Return": "Enter", "Insert": "Insert", "Delete": "Delete",
    "Home": "Home", "End": "End", "Prior": "PageUp", "Next": "PageDown",
    "Up": "Up", "Down": "Down", "Left": "Left", "Right": "Right", "Print": "PrintScreen",
    **{f"F{i}": f"F{i}" for i in range(1, 13)},
}


def event_to_hotkey(event):
    """Tk KeyPress 이벤트 -> 정규화된 단축키 문자열 (예: 'Ctrl+Alt+X').
    보조키만 눌렸으면 None, 지원하지 않는 조합이면 ValueError."""
    sym = getattr(event, "keysym", "") or ""
    if sym in _MOD_KEYSYMS:
        return None
    state = int(getattr(event, "state", 0))
    mods = []
    if state & 0x0004:
        mods.append("Ctrl")
    if state & 0x0008 or state & 0x20000:
        mods.append("Alt")
    if state & 0x0001:
        mods.append("Shift")

    key = None
    kc = int(getattr(event, "keycode", 0))
    if 0x41 <= kc <= 0x5A:                     # 한/영 상태와 무관하게 영문 A~Z 인식
        key = chr(kc)
    elif 0x30 <= kc <= 0x39:                   # 숫자 0~9
        key = chr(kc)
    elif sym in _TK_KEYSYM:
        key = _TK_KEYSYM[sym]
    elif len(sym) == 1 and sym.isalnum() and sym.isascii():
        key = sym.upper()
    if not key:
        raise ValueError(f"지원하지 않는 키예요: {sym or kc}")
    if not mods:
        raise ValueError("Ctrl, Alt, Shift 중 하나 이상과 함께 눌러 주세요.")
    return prod.parse_hotkey("+".join(mods + [key]))[2]


class ShortcutWindow(Window):
    """전역 단축키와 핵심 조작을 한눈에 보는 치트시트."""
    title = "단축키 · 조작 안내"

    def build(self):
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=18, pady=14)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="⌨ 전역 단축키", font=BOLD).pack(anchor="w")
        tk.Label(body, text="어느 앱에서 작업 중이든 바로 열 수 있어요. 항목 클릭 = 바로 실행 · 우클릭 = 단축키 변경",
                 font=SMALL, fg="#777777").pack(anchor="w", pady=(2, 8))

        self.grid_box = tk.Frame(body)
        self.grid_box.pack(fill="x")

        tk.Label(body, text="🖱 마우스 · 창 조작", font=BOLD).pack(anchor="w", pady=(14, 6))
        for action, desc in MOUSE_TIPS:
            row = tk.Frame(body)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=action, font=BOLD, width=24, anchor="w").pack(side="left")
            tk.Label(row, text=desc, font=FONT, anchor="w").pack(side="left")

        bar = tk.Frame(body)
        bar.pack(fill="x", pady=(14, 0))
        tk.Button(bar, text="그림 도움말", font=FONT, cursor="hand2",
                  command=lambda: self.app.open_window("help")).pack(side="left", padx=(0, 6))
        tk.Button(bar, text="단축키 지정...", font=FONT, cursor="hand2", bg="#eef4ff",
                  command=lambda: self.app.open_window("hotkeys")).pack(side="left", padx=(0, 6))
        tk.Button(bar, text="통합 설정 열기", font=FONT, cursor="hand2",
                  command=lambda: (self.close(), self.app.open_window("settings"))).pack(side="left")
        tk.Button(bar, text="닫기", font=FONT, width=8, cursor="hand2", command=self.close).pack(side="right")
        self.refresh()

    def apply_theme(self):
        super().apply_theme()
        self.refresh()

    def refresh(self):
        if not self.alive():
            return
        pal = theme.palette(self.theme_mode())
        f_bold = theme.font_spec("bold", self.font_scale(), self.font_family(), self.win)
        f_body = theme.font_spec("body", self.font_scale(), self.font_family(), self.win)
        for c in self.grid_box.winfo_children():
            c.destroy()
        bindings = self.app.hotkey_bindings() if hasattr(self.app, "hotkey_bindings") else prod.resolve_hotkeys()
        fails = set(self.app.hotkeys.failed) if getattr(self.app, "hotkeys", None) else set()
        for i, (aid, _, desc) in enumerate(HOTKEY_DEFS):
            r, c = divmod(i, 2)
            cell = tk.Frame(self.grid_box, pady=3, padx=4, bg=pal["bg"], cursor="hand2")
            cell.grid(row=r, column=c, sticky="ew", padx=(0, 18))
            combo = bindings.get(aid, "")
            badge = combo or "(사용 안 함)"
            fg = pal["warn"] if aid in fails else (pal["muted"] if not combo else pal["chat_url"])
            b_lbl = tk.Label(cell, text=badge, font=f_bold, width=16, anchor="w", bg=pal["bg"], fg=fg, cursor="hand2")
            b_lbl.pack(side="left")
            note = f"{desc} (충돌)" if aid in fails else desc
            d_lbl = tk.Label(cell, text=note, font=f_body, anchor="w", bg=pal["bg"], fg=pal["fg"], cursor="hand2")
            d_lbl.pack(side="left")
            for w_part in (cell, b_lbl, d_lbl):
                w_part.bind("<Button-1>", lambda e, a=aid: self._run_action(a))
                w_part.bind("<Button-3>", lambda e: self.app.open_window("hotkeys"))
            cell.bind("<Enter>", lambda e, parts=(cell, b_lbl, d_lbl): [p.configure(bg=pal["surface_alt"]) for p in parts])
            cell.bind("<Leave>", lambda e, parts=(cell, b_lbl, d_lbl): [p.configure(bg=pal["bg"]) for p in parts])

    def _run_action(self, aid):
        if hasattr(self.app, "on_hotkey"):
            self.app.on_hotkey(aid)


class HotkeyConfigWindow(Window):
    """전역 단축키 지정·해제·초기화 창."""
    title = "단축키 지정"

    def build(self):
        w = self.win
        w.resizable(False, False)
        self.recording = None
        self._paused_global = False
        bindings = self.app.hotkey_bindings() if hasattr(self.app, "hotkey_bindings") else prod.resolve_hotkeys()
        self.draft = dict(bindings)
        self._initial = dict(bindings)
        self.btns = {}

        body = tk.Frame(w, padx=16, pady=14)
        body.pack(fill="both", expand=True)
        tk.Label(body, text="원하는 기능의 단축키 단추를 누른 뒤 새 키 조합을 누르세요.", font=BOLD).pack(anchor="w")
        tk.Label(body, text="Ctrl · Alt · Shift 중 하나 이상 + 영문/숫자/F1~F12/Space 등 (Esc = 입력 취소)",
                 font=SMALL, fg="#777777").pack(anchor="w", pady=(2, 10))

        grid = tk.Frame(body)
        grid.pack(fill="x")
        for i, (aid, _, desc) in enumerate(HOTKEY_DEFS):
            r, col = divmod(i, 2)
            cell = tk.Frame(grid, pady=3, padx=4)
            cell.grid(row=r, column=col, sticky="ew", padx=(0, 14))
            tk.Label(cell, text=desc, font=FONT, width=22, anchor="w").pack(side="left")
            btn = tk.Button(cell, text=self.draft.get(aid) or "사용 안 함", font=SMALL, width=16,
                            relief="groove", cursor="hand2", command=lambda a=aid: self.start_record(a))
            btn.pack(side="left", padx=(4, 4))
            tk.Button(cell, text="끔", font=SMALL, width=3, relief="flat", cursor="hand2", fg="#888888",
                      command=lambda a=aid: self.clear_one(a)).pack(side="left")
            self.btns[aid] = btn

        self.msg = tk.Label(body, text=" ", font=SMALL, fg="#c62828")
        self.msg.pack(anchor="w", pady=(8, 0))

        bar = tk.Frame(body)
        bar.pack(fill="x", pady=(8, 0))
        tk.Button(bar, text="기본값 복원", font=FONT, cursor="hand2", command=self.reset_defaults).pack(side="left")
        tk.Button(bar, text="취소", font=FONT, width=8, cursor="hand2", command=self.close_if_safe).pack(side="right")
        tk.Button(bar, text="저장", font=FONT, width=8, cursor="hand2", bg="#eef4ff",
                  command=self.save).pack(side="right", padx=(0, 6))
        w.bind("<KeyPress>", self.on_key)
        w.bind("<Control-s>", lambda e: None if self.recording else self.save())
        w.bind("<Control-Return>", lambda e: None if self.recording else self.save())

    def _refresh_btn(self, aid):
        pal = theme.palette(self.theme_mode())
        btn = self.btns[aid]
        if self.recording == aid:
            btn.config(text="키를 누르세요…", bg=pal["sugg_bg"], fg=pal["sugg_fg"])
        else:
            val = self.draft.get(aid, "")
            btn.config(text=val or "사용 안 함", bg=pal["btn_bg"], fg=pal["fg"] if val else pal["muted"])

    def start_record(self, aid):
        prev = self.recording
        self.recording = aid
        if prev and prev in self.btns:
            self._refresh_btn(prev)
        self._refresh_btn(aid)
        self.msg.config(text="새 키 조합을 누르세요. (Esc 를 누르면 취소)")
        # 녹음 중 기존 전역 단축키가 가로채지 않도록 잠시 멈춤
        if not self._paused_global and getattr(self.app, "hotkeys", None):
            self.app.stop_hotkeys()
            self._paused_global = True
        self.win.focus_force()

    def stop_record(self):
        prev = self.recording
        self.recording = None
        if prev and prev in self.btns:
            self._refresh_btn(prev)

    def on_key(self, event):
        if not self.recording:
            return None
        if event.keysym == "Escape":
            self.stop_record()
            self.msg.config(text="입력을 취소했어요.")
            return "break"
        try:
            combo = event_to_hotkey(event)
        except ValueError as e:
            self.msg.config(text=str(e))
            return "break"
        if combo is None:
            return "break"                          # 보조키만 눌림 -> 본 키 대기
        aid = self.recording
        dup = next((k for k, v in self.draft.items() if k != aid and v == combo), None)
        if dup:
            dup_name = next((d for k, _, d in HOTKEY_DEFS if k == dup), dup)
            self.msg.config(text=f"'{combo}'는 이미 '{dup_name}'에 지정되어 있어요.")
            return "break"
        self.draft[aid] = combo
        self.stop_record()
        self.msg.config(text=f"'{combo}'로 지정했어요. '저장'을 누르면 적용돼요.")
        return "break"

    def clear_one(self, aid):
        if self.recording == aid:
            self.stop_record()
        self.draft[aid] = ""
        self._refresh_btn(aid)
        self.msg.config(text="단축키를 껐어요. '저장'을 누르면 적용돼요.")

    def reset_defaults(self):
        self.stop_record()
        self.draft = dict(DEFAULT_HOTKEY_MAP)
        for aid in self.btns:
            self._refresh_btn(aid)
        self.msg.config(text="기본 단축키로 되돌렸어요. '저장'을 누르면 적용돼요.")

    def has_unsaved(self):
        return self.draft != self._initial

    def close_if_safe(self):
        if self.recording:
            self.stop_record()
            self.msg.config(text="입력을 취소했어요.")
            return
        super().close_if_safe()

    def close(self):
        self.stop_record()
        if self._paused_global and self.app.settings.get("hotkeys", True) and not getattr(self.app, "hotkeys", None):
            self.app.start_hotkeys()
        self._paused_global = False
        super().close()

    def save(self):
        self.stop_record()
        self._paused_global = False                 # set_hotkeys 가 새로 등록함
        self.app.set_hotkeys(self.draft)
        self._initial = dict(self.draft)
        fails = self.app.hotkeys.failed if getattr(self.app, "hotkeys", None) else []
        if fails:
            names = ", ".join(self.draft.get(f, f) for f in fails)
            self.msg.config(text=f"저장했지만 다른 프로그램이 사용 중이에요: {names}")
            return
        self.close()


class WelcomeWindow(Window):
    """첫 실행 시 1회 표시되는 온보딩 가이드."""
    title = "데스크톱 펫에 오신 걸 환영해요!"
    topmost = True

    def build(self):
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=20, pady=16)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="🐾 바탕화면 친구들이 도착했어요!", font=("Malgun Gothic", 13, "bold")).pack(anchor="w")
        tk.Label(body, text="바탕화면 위를 돌아다니며 할 일·메모·타이머·캡처·로컬 AI까지 챙겨 주는 비서예요.",
                 font=FONT, fg="#555555").pack(anchor="w", pady=(4, 12))

        tips = [
            ("1. 말 걸기", "왕관 쓴 슈퍼 비서를 왼쪽 클릭하거나 Ctrl+Alt+C 를 누르세요."),
            ("2. 명령 팔레트", "Ctrl+Alt+Space 로 프로그램 실행과 앱의 모든 기능을 바로 찾아요."),
            ("3. 방해될 때", "바탕화면 더블클릭이나 Ctrl+Alt+F 로 얼음! Ctrl+Alt+H 로 숨길 수도 있어요."),
        ]
        for head, desc in tips:
            row = tk.Frame(body)
            row.pack(fill="x", pady=3)
            tk.Label(row, text=head, font=BOLD, width=13, anchor="w", fg="#1a5fb4").pack(side="left")
            tk.Label(row, text=desc, font=FONT, anchor="w").pack(side="left")

        # 캐릭터 그룹 빠른 선택
        tk.Label(body, text="캐릭터 그룹 고르기", font=BOLD).pack(anchor="w", pady=(12, 4))
        self.group_var = tk.StringVar(value=self.app.settings.get("char_group", ""))
        gbox = tk.Frame(body)
        gbox.pack(fill="x")
        for i, (gid, label) in enumerate(self.app.group_choices()):
            tk.Radiobutton(gbox, text=label, value=gid, variable=self.group_var, font=SMALL,
                           command=lambda g=gid: self.app.set_group(g)).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 10))

        # 테마 · 글자 크기 빠른 선택
        tk.Label(body, text="화면 테마 · 글자 크기", font=BOLD).pack(anchor="w", pady=(10, 4))
        self.theme_var = tk.StringVar(value=self.app.settings.get("theme", "high_contrast_dark"))
        tbox = tk.Frame(body)
        tbox.pack(anchor="w")
        for i, (val, label) in enumerate((("high_contrast_dark", "고대비 다크"),
                                          ("high_contrast_light", "고대비 라이트"),
                                          ("dark", "다크"), ("light", "라이트"), ("auto", "자동"))):
            tk.Radiobutton(tbox, text=label, value=val, variable=self.theme_var, font=SMALL,
                           command=lambda v=val: self.app.set_theme(v)).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 12))
        self.scale_var = tk.StringVar(value=self.app.settings.get("font_scale", "large"))
        sbox = tk.Frame(body)
        sbox.pack(anchor="w", pady=(4, 0))
        for val, label in (("normal", "글자 보통"), ("large", "글자 크게 (추천)"), ("xlarge", "글자 아주 크게")):
            tk.Radiobutton(sbox, text=label, value=val, variable=self.scale_var, font=SMALL,
                           command=lambda v=val: hasattr(self.app, "set_font_scale") and self.app.set_font_scale(v)).pack(
                side="left", padx=(0, 12))

        bar = tk.Frame(body)
        bar.pack(fill="x", pady=(16, 0))
        tk.Button(bar, text="그림 도움말", font=FONT, cursor="hand2",
                  command=lambda: (self.finish(), self.app.open_window("help"))).pack(side="left", padx=(0, 6))
        tk.Button(bar, text="단축키 전체 보기", font=FONT, cursor="hand2",
                  command=lambda: (self.finish(), self.app.open_window("shortcuts"))).pack(side="left")
        tk.Button(bar, text="시작하기", font=FONT, width=9, cursor="hand2",
                  command=self.finish).pack(side="right")
        tk.Button(bar, text="슈퍼 비서와 대화하기", font=FONT, cursor="hand2", bg="#eef4ff",
                  command=self.start_chat).pack(side="right", padx=(0, 8))
        w.bind("<Return>", lambda e: self.finish())

    def finish(self):
        if not self.app.settings.get("welcomed"):
            self.app.settings["welcomed"] = True
            self.app.save_settings()
        self.close()

    def start_chat(self):
        self.finish()
        self.app.open_super_chat()

    def close(self):
        if not self.app.settings.get("welcomed"):
            self.app.settings["welcomed"] = True
            self.app.save_settings()
        super().close()


class HelpGuideWindow(Window):
    """그림(시각 다이어그램)으로 기능을 쉽게 설명하는 도움말 창."""
    title = "그림으로 보는 쉬운 도움말"

    def build(self):
        w = self.win
        w.minsize(760, 560)
        outer = tk.Frame(w, padx=16, pady=12)
        outer.pack(fill="both", expand=True)

        head = tk.Frame(outer)
        head.pack(fill="x")
        tk.Label(head, text="📖 그림으로 보는 데스크톱 펫 · 포스트잇 사용법",
                 font=("Malgun Gothic", 14, "bold")).pack(side="left")
        tk.Label(head, text="⌨ 1~4 · ←/→ 탭 전환 · 그림 클릭 = 바로 실행",
                 font=SMALL, fg="#777777").pack(side="right", pady=(4, 0))
        self._default_tip = "탭을 고르거나 그림 속 항목을 직접 클릭해 기능을 바로 실행해 보세요."
        self.tip_lbl = tk.Label(outer, text=self._default_tip, font=SMALL, fg="#777777", anchor="w")
        self.tip_lbl.pack(fill="x", pady=(2, 8))

        self.nb = ttk.Notebook(outer)
        self.nb.pack(fill="both", expand=True)
        self.canvases = []
        self._scroll_canvases = []

        self._build_tab_pet()
        self._build_tab_sticky()
        self._build_tab_split()
        self._build_tab_keys()

        bar = tk.Frame(outer)
        bar.pack(fill="x", pady=(10, 0))
        tk.Button(bar, text="◀ 이전 탭", font=SMALL, cursor="hand2",
                  command=lambda: self.step_tab(-1)).pack(side="left", padx=(0, 4))
        tk.Button(bar, text="다음 탭 ▶", font=SMALL, cursor="hand2",
                  command=lambda: self.step_tab(1)).pack(side="left", padx=(0, 10))
        tk.Button(bar, text="단축키 · 조작 안내...", font=FONT, cursor="hand2",
                  command=lambda: self.app.open_window("shortcuts")).pack(side="left", padx=(0, 6))
        tk.Button(bar, text="통합 설정 열기", font=FONT, cursor="hand2",
                  command=lambda: self.app.open_window("settings")).pack(side="left", padx=(0, 6))
        tk.Button(bar, text="🔑 라이선스 · 정품 등록", font=FONT, cursor="hand2",
                  command=lambda: hasattr(self.app, "open_license_window") and self.app.open_license_window()).pack(side="left")
        tk.Button(bar, text="닫기", font=FONT, width=9, cursor="hand2",
                  command=self.close).pack(side="right")

        for idx in range(4):
            w.bind(str(idx + 1), lambda e, i=idx: self.select_tab(i))
            w.bind(f"<Control-Key-{idx + 1}>", lambda e, i=idx: self.select_tab(i))
        w.bind("<Left>", lambda e: self.step_tab(-1))
        w.bind("<Right>", lambda e: self.step_tab(1))
        w.bind("<Control-Tab>", lambda e: self.step_tab(1))
        w.bind("<Control-Shift-Tab>", lambda e: self.step_tab(-1))
        w.bind("<MouseWheel>", self._on_wheel)

    def select_tab(self, idx):
        tabs = self.nb.tabs()
        if 0 <= idx < len(tabs):
            self.nb.select(idx)
        return "break"

    def step_tab(self, delta):
        tabs = self.nb.tabs()
        if not tabs:
            return "break"
        cur = self.nb.index(self.nb.select())
        self.nb.select((cur + delta) % len(tabs))
        return "break"

    def _on_wheel(self, e):
        if not self.alive() or not self._scroll_canvases:
            return
        idx = self.nb.index(self.nb.select())
        if 0 <= idx < len(self._scroll_canvases):
            sc, inner = self._scroll_canvases[idx]
            if inner.winfo_reqheight() > sc.winfo_height():
                sc.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def apply_theme(self):
        super().apply_theme()
        pal = theme.palette(self.theme_mode())
        for sc, inner in getattr(self, "_scroll_canvases", ()):
            sc.configure(bg=pal["bg"])
            inner.configure(bg=pal["bg"])
        self.redraw_diagrams()

    def _make_tab(self, title, draw_fn):
        wrap = tk.Frame(self.nb)
        self.nb.add(wrap, text=f"  {title}  ")
        sc = tk.Canvas(wrap, highlightthickness=0, bd=0)
        sb = tk.Scrollbar(wrap, orient="vertical", command=sc.yview)
        sc.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        sc.pack(side="left", fill="both", expand=True)
        f = tk.Frame(sc, padx=14, pady=12)
        win_id = sc.create_window((0, 0), window=f, anchor="nw")
        f.bind("<Configure>", lambda e, c=sc: c.configure(scrollregion=c.bbox("all")))
        sc.bind("<Configure>", lambda e, c=sc, wid=win_id: c.itemconfigure(wid, width=e.width))
        self._scroll_canvases.append((sc, f))

        cv = tk.Canvas(f, width=700, height=250, highlightthickness=1, bd=0)
        cv.pack(fill="x", pady=(0, 10))
        self.canvases.append((cv, draw_fn))
        return f

    def _bind_hotspot(self, c, x0, y0, x1, y1, action, tip):
        """그림(Canvas) 위의 특정 사각형 영역을 클릭·호버 가능하게 연결."""
        tag = f"hs_{len(c.find_all())}"
        c.create_rectangle(x0, y0, x1, y1, fill="", outline="", tags=(tag,))
        c.tag_bind(tag, "<Enter>", lambda e, t=tip: (c.configure(cursor="hand2"),
                                                     self.tip_lbl.configure(text=f"💡 클릭하면 바로 실행: {t}")))
        c.tag_bind(tag, "<Leave>", lambda e: (c.configure(cursor=""),
                                              self.tip_lbl.configure(text=self._default_tip)))
        c.tag_bind(tag, "<Button-1>", lambda e: action())

    def _add_steps(self, parent, items):
        for badge, desc in items:
            row = tk.Frame(parent)
            row.pack(fill="x", pady=3)
            tk.Label(row, text=badge, font=BOLD, width=18, anchor="w", fg="#1a5fb4").pack(side="left")
            tk.Label(row, text=desc, font=FONT, anchor="w", justify="left", wraplength=520).pack(side="left", fill="x", expand=True)

    def _build_tab_pet(self):
        f = self._make_tab("🐾 펫 · 대화", self._draw_pet_diagram)
        self._add_steps(f, [
            ("① 펫 왼쪽 클릭", "그 펫과 대화 창을 열어요. 왕관 쓴 슈퍼 비서는 무엇이든 말하면 담당 친구를 불러 처리해요."),
            ("② 펫 오른쪽 클릭", "할 일·메모·포스트잇·집중 타이머·이름 바꾸기 등 빠른 메뉴가 바로 떠요."),
            ("③ 바탕화면 더블클릭", "바탕화면 빈 곳을 두 번 클릭하면 펫들이 제자리에 얼음(정지)! 다시 두 번 클릭하면 움직여요."),
            ("④ 메모 챗봇 자동 저장", "메모 담당 펫에게 아무 내용이나 적고 Enter를 누르면 묻지 않고 바로 메모·포스트잇에 자동 저장돼요."),
            ("⑤ 여러 모니터 산책", "모니터가 여러 대면 펫이 옆 화면으로 걸어서 건너가요. 옆 모니터 바닥이 조금 높으면 폴짝 점프해서 넘어가요."),
        ])
        act = tk.Frame(f)
        act.pack(fill="x", pady=(10, 0))
        tk.Button(act, text="💬 슈퍼 비서와 대화하기", font=FONT, bg="#eef4ff", cursor="hand2",
                  command=lambda: self.app.open_super_chat()).pack(side="left")

    def _build_tab_sticky(self):
        f = self._make_tab("📌 포스트잇 · 할 일/메모", self._draw_sticky_diagram)
        self._add_steps(f, [
            ("① 기한 · 중요 · #태그", "할 일 옆 ☆/★(우클릭=#중요·#업무 태그), 📅(오늘/내일/금요일 등 기한)로 지정하고 상단 칩으로 바로 필터링해요."),
            ("② 📝 할 일↔메모 연결", "할 일의 📝 클릭 = 연결된 메모 열기(없으면 자동 생성·연결)! 메모 수정 창에서도 '✅ 할 일로 등록'으로 바로 연결돼요."),
            ("③ 수정 · 복사 · 연동 삭제", "✎ 인라인 수정, 📋 클립보드 복사, ✕ 삭제! 메모 수정 창에서 '🗑 삭제'하면 바탕화면 포스트잇에서도 즉시 함께 사라져요."),
            ("④ 다른 곳 클릭 = 저장", "메모는 입력하는 동안엔 그대로 두고, 다른 곳을 클릭하면(또는 Shift+Enter·닫기) 자동 저장돼요. 메모 수정 창은 포스트잇 뒤로 숨지 않아요."),
            ("⑤ 펫을 종료해도 유지", "트레이 '종료 (포스트잇 유지)'를 눌러도 포스트잇은 바탕화면에 남아 계속 쓸 수 있어요."),
        ])
        act = tk.Frame(f)
        act.pack(fill="x", pady=(10, 0))
        tk.Button(act, text="📌 오늘 할 일 포스트잇 열기", font=FONT, bg="#eef4ff", cursor="hand2",
                  command=lambda: hasattr(self.app, "sticky_open_todo") and self.app.sticky_open_todo()).pack(side="left", padx=(0, 8))
        tk.Button(act, text="📝 메모 모음 포스트잇 열기", font=FONT, cursor="hand2",
                  command=lambda: hasattr(self.app, "sticky_open_memos") and self.app.sticky_open_memos()).pack(side="left")

    def _build_tab_split(self):
        f = self._make_tab("🖥 모니터 이동 · 분할", self._draw_split_diagram)
        self._add_steps(f, [
            ("① 모니터 번호 클릭", "포스트잇 상단 '모니터 1 2 …' 숫자를 누르면 해당 모니터로 즉시 이동해요. (현재 모니터 강조) 메모 포스트잇을 옮기면 그 모니터를 기억해서 새 메모도 거기서 열려요."),
            ("② ◫ 좌우 2·3·4분할", "'◫ 좌우▾'를 눌러 현재 모니터를 2열·3열·4열로 나누거나 원하는 칸으로 딱 맞춰 배치해요."),
            ("③ ⬓ 상하 2·3·4분할", "'⬓ 상하▾'를 눌러 현재 모니터를 2행·3행·4행으로 깔끔하게 쌓아 배치해요."),
            ("④ ⊞ 2×2 · ↺ 원복", "'⊞ 2×2'는 4분할 격자 배치, '↺'는 원래 포스트잇 크기로 되돌려요."),
        ])
        act = tk.Frame(f)
        act.pack(fill="x", pady=(10, 0))
        tk.Button(act, text="✨ 포스트잇 가지런히 정렬", font=FONT, bg="#eef4ff", cursor="hand2",
                  command=lambda: hasattr(self.app, "sticky_arrange") and self.app.sticky_arrange()).pack(side="left")

    def _build_tab_keys(self):
        f = self._make_tab("⌨ 단축키 · 캡처 · 집중", self._draw_keys_diagram)
        self._add_steps(f, [
            ("Ctrl+Alt+C / Space", "어디서든 슈퍼 비서 대화 창 열기 / 모든 기능을 바로 찾는 명령 팔레트 열기."),
            ("Ctrl+Alt+N / M / L", "새 바탕화면 포스트잇 / 빠른 메모(자동 저장) / 할 일 목록 창 바로 열기."),
            ("Ctrl+Alt+X (캡처·OCR)", "원하는 영역을 드래그 캡처하면 한글·영문 글자를 뽑아 클립보드에 바로 복사해 줘요."),
            ("Ctrl+Alt+P (뽀모도로)", "25분 집중 + 5분 휴식 타이머 시작·일시정지! 집중 중엔 펫이 조용히 팻말만 들고 응원해요."),
            ("🔑 라이선스 · 정품 등록", "무료 체험 30회 후에는 트레이 메뉴 또는 아래 '라이선스 · 정품 등록'에서 이 PC 전용 키를 입력해 계속 사용할 수 있어요."),
        ])
        act = tk.Frame(f)
        act.pack(fill="x", pady=(10, 0))
        tk.Button(act, text="⌨ 단축키 직접 지정하기...", font=FONT, bg="#eef4ff", cursor="hand2",
                  command=lambda: self.app.open_window("hotkeys")).pack(side="left")

    def redraw_diagrams(self):
        pal = theme.palette(self.theme_mode())
        fam = theme.resolve_font_family(self.font_family(), self.win)
        for cv, draw_fn in self.canvases:
            cv.delete("all")
            cv.configure(bg=pal["surface"], highlightbackground=pal["border"])
            draw_fn(cv, pal, fam)

    # ----- Canvas 일러스트 4종
    def _draw_pet_diagram(self, c, p, fam):
        f_b, f_s = (fam, 10, "bold"), (fam, 9)
        # 왼쪽: 펫 캐릭터 + 왕관 + 말풍선
        c.create_rectangle(36, 20, 206, 62, fill=p["bubble_bg"], outline=p["bubble_border"], width=2)
        c.create_text(121, 41, text="무엇이든 시켜 주세요!", font=f_b, fill=p["bubble_fg"])
        # 왕관
        c.create_polygon(98, 92, 106, 74, 121, 86, 136, 74, 144, 92, fill="#ffd54f", outline="#b45309", width=2)
        # 귀여운 펫 얼굴
        c.create_oval(76, 92, 166, 174, fill="#fff6d6", outline="#8a6d3b", width=2)
        c.create_oval(82, 82, 102, 106, fill="#fff6d6", outline="#8a6d3b", width=2)
        c.create_oval(140, 82, 160, 106, fill="#fff6d6", outline="#8a6d3b", width=2)
        c.create_oval(102, 124, 110, 132, fill="#1a1a1a", outline="")
        c.create_oval(132, 124, 140, 132, fill="#1a1a1a", outline="")
        c.create_arc(112, 134, 130, 148, start=200, extent=140, style="arc", outline="#5c3a21", width=2)
        # 발밑 이름표
        c.create_rectangle(68, 184, 174, 210, fill="#e0a800", outline=p["tag_outline"], width=2)
        c.create_text(121, 197, text="👑 슈퍼 비서", font=f_b, fill="#ffffff")

        # 화살표 1 -> 대화 창
        c.create_line(174, 122, 266, 74, arrow="last", fill=p["accent"], width=3)
        c.create_text(215, 76, text="① 왼쪽 클릭", font=f_b, fill=p["accent"])
        c.create_rectangle(270, 22, 476, 126, fill=p["bg"], outline=p["accent"], width=2)
        c.create_rectangle(270, 22, 476, 48, fill=p["accent_bg"], outline=p["accent"])
        c.create_text(373, 35, text="💬 슈퍼 비서 대화 창", font=f_b, fill=p["accent_fg"])
        c.create_text(282, 68, text="나: 오늘 할 일 알려줘", font=f_s, fill=p["chat_me"], anchor="w")
        c.create_text(282, 90, text="비서: 남은 할 일 3개예요!", font=f_s, fill=p["chat_pet"], anchor="w")
        c.create_rectangle(282, 102, 464, 118, fill=p["entry_bg"], outline=p["border"])

        # 화살표 2 -> 오른쪽 클릭 메뉴
        c.create_line(174, 152, 266, 174, arrow="last", fill=p["ok"], width=3)
        c.create_text(218, 184, text="② 오른쪽 클릭", font=f_b, fill=p["ok"])
        c.create_rectangle(270, 144, 476, 226, fill=p["bg"], outline=p["ok"], width=2)
        c.create_text(284, 162, text="▸ 📌 오늘 할 일 포스트잇", font=f_s, fill=p["fg"], anchor="w")
        c.create_text(284, 184, text="▸ 📝 메모 모음 포스트잇", font=f_s, fill=p["fg"], anchor="w")
        c.create_text(284, 206, text="▸ 🍅 집중 시작 / 이름 붙이기", font=f_s, fill=p["muted"], anchor="w")

        # 오른쪽: 바탕화면 더블클릭 = 얼음
        c.create_rectangle(500, 20, 678, 232, fill=p["surface_alt"], outline=p["border"], width=2)
        c.create_text(589, 38, text="③ 바탕화면 빈 곳 더블클릭", font=f_b, fill=p["fg"])
        c.create_text(589, 66, text="❄ 얼음 (정지)", font=(fam, 13, "bold"), fill=p["chat_url"])
        c.create_text(589, 96, text="다시 더블클릭하면 풀려요", font=f_s, fill=p["muted"])
        c.create_line(512, 116, 666, 116, fill=p["border"], dash=(4, 3))
        # ⑤ 여러 모니터 건너가기 (옆 모니터 바닥이 높으면 점프)
        c.create_text(589, 132, text="⑤ 옆 모니터로 산책", font=f_b, fill=p["fg"])
        c.create_rectangle(512, 150, 586, 216, fill=p["bg"], outline=p["border"], width=2)
        c.create_rectangle(592, 162, 666, 204, fill=p["bg"], outline=p["border"], width=2)
        c.create_text(549, 206, text="1", font=(fam, 8, "bold"), fill=p["muted"])
        c.create_text(629, 196, text="2", font=(fam, 8, "bold"), fill=p["muted"])
        c.create_oval(556, 196, 570, 210, fill="#fff6d6", outline="#8a6d3b", width=2)
        c.create_line(566, 196, 584, 168, 606, 192, smooth=True, arrow="last", fill=p["ok"], width=2)
        c.create_text(589, 160, text="폴짝!", font=(fam, 8, "bold"), fill=p["ok"])
        self._bind_hotspot(c, 36, 20, 476, 130, lambda: self.app.open_super_chat(), "슈퍼 비서 대화 창 열기")
        self._bind_hotspot(c, 270, 144, 476, 226,
                           lambda: hasattr(self.app, "sticky_open_todo") and self.app.sticky_open_todo(),
                           "오늘 할 일 포스트잇 열기")
        self._bind_hotspot(c, 500, 20, 678, 116,
                           lambda: hasattr(self.app, "toggle_freeze") and self.app.toggle_freeze(),
                           "펫 얼음(정지) / 다시 움직이기")

    def _draw_sticky_diagram(self, c, p, fam):
        f_b, f_s = (fam, 10, "bold"), (fam, 9)
        # 왼쪽: 노란 오늘 할 일 포스트잇 (기한·중요·#태그 필터 포함)
        c.create_rectangle(20, 14, 336, 236, fill="#fff6c2", outline="#c99700", width=3)
        c.create_rectangle(20, 14, 336, 44, fill="#ffdf6b", outline="#c99700", width=2)
        c.create_text(30, 29, text="📌 오늘 할 일 (2)", font=f_b, fill="#1a1608", anchor="w")
        c.create_text(328, 29, text="+ 📋 ● 🔓 📌 — ✕", font=(fam, 8, "bold"), fill="#5c4b0c", anchor="e")
        # 모니터/분할 바
        c.create_rectangle(26, 48, 330, 68, fill="#fff0a6", outline="")
        c.create_text(32, 58, text="모니터 [1][2]", font=(fam, 8, "bold"), fill="#5c4b0c", anchor="w")
        c.create_text(324, 58, text="◫좌우▾  ⬓상하▾  ⊞2×2", font=(fam, 8, "bold"), fill="#5c4b0c", anchor="e")
        # 중요 / #태그 필터 칩 바
        c.create_rectangle(28, 73, 76, 91, fill="#c99700", outline="")
        c.create_text(52, 82, text="전체 2", font=(fam, 8, "bold"), fill="#ffffff")
        c.create_rectangle(82, 73, 148, 91, fill="#ffdf6b", outline="#c99700")
        c.create_text(115, 82, text="⭐ 중요 1", font=(fam, 8, "bold"), fill="#1a1608")
        c.create_rectangle(154, 73, 212, 91, fill="#ffdf6b", outline="#c99700")
        c.create_text(183, 82, text="#업무 1", font=(fam, 8, "bold"), fill="#1a1608")
        # 할 일 항목 1 (중요★ + 오늘 기한 + 메모 연결)
        c.create_text(28, 114, text="☐ 견적서 #업무", font=f_b, fill="#1a1608", anchor="w")
        c.create_text(152, 114, text="★", font=(fam, 9, "bold"), fill="#d97706")
        c.create_rectangle(164, 104, 198, 124, fill="#ffffff", outline="#c62828")
        c.create_text(181, 114, text="오늘", font=(fam, 8, "bold"), fill="#c62828")
        c.create_rectangle(204, 104, 226, 124, fill="#c99700", outline="")
        c.create_text(215, 114, text="📝", font=(fam, 8), fill="#ffffff")
        c.create_text(282, 114, text="✎  📋  ✕", font=(fam, 8, "bold"), fill="#5c4b0c")
        # 할 일 항목 2
        c.create_text(28, 148, text="☑ 회의 정리", font=f_s, fill="#5c4b0c", anchor="w")
        c.create_text(152, 148, text="☆", font=(fam, 9), fill="#5c4b0c")
        c.create_rectangle(164, 138, 198, 158, fill="#ffdf6b", outline="#c99700")
        c.create_text(181, 148, text="📅", font=(fam, 8), fill="#5c4b0c")
        c.create_rectangle(204, 138, 226, 158, fill="#ffdf6b", outline="#c99700")
        c.create_text(215, 148, text="📝", font=(fam, 8), fill="#5c4b0c")
        c.create_text(282, 148, text="✎  📋  ✕", font=(fam, 8, "bold"), fill="#5c4b0c")
        # 하단 입력 칸
        c.create_rectangle(28, 192, 266, 218, fill="#ffffff", outline="#c99700")
        c.create_text(36, 205, text="새 할 일 #중요 적고 Enter", font=(fam, 8), fill="#777777", anchor="w")
        c.create_rectangle(272, 192, 326, 218, fill="#c99700", outline="")
        c.create_text(299, 205, text="추가", font=(fam, 8, "bold"), fill="#ffffff")

        # 중앙 연결 화살표
        c.create_line(340, 114, 398, 114, arrow="both", fill=p["accent"], width=3)
        c.create_text(369, 86, text="② 연결\n📝 ↔ ✅", font=f_b, fill=p["accent"], justify="center")

        # 오른쪽: 초록 메모 포스트잇 + 메모 수정창 기능 요약
        c.create_rectangle(402, 14, 680, 236, fill="#dcf8e4", outline="#1e8e48", width=3)
        c.create_rectangle(402, 14, 680, 44, fill="#9be7b0", outline="#1e8e48", width=2)
        c.create_text(414, 29, text="📝 메모 · 수정 창 연동", font=f_b, fill="#0d2415", anchor="w")
        c.create_text(670, 29, text="+ 📋 ● 🔓 📌 — ✕", font=(fam, 8, "bold"), fill="#2d5c3c", anchor="e")
        # 메모 카드 1 (할 일 연결 배지)
        c.create_rectangle(414, 56, 668, 132, fill="#ffffff", outline="#9be7b0", width=2)
        c.create_rectangle(420, 62, 662, 82, fill="#9be7b0", outline="")
        c.create_text(426, 72, text="🔗 할 일: 견적서 #업무", font=(fam, 8, "bold"), fill="#15803d", anchor="w")
        c.create_text(424, 106, text="• 클릭하면 메모 수정 창 열림\n• 다른 곳 클릭하면 자동 저장", font=(fam, 8), fill="#1a1a1a", anchor="w")
        # 메모 수정 창 액션 버튼 안내 박스
        c.create_rectangle(414, 142, 668, 202, fill="#ffffff", outline="#1e8e48", width=2)
        c.create_text(424, 156, text="메모 수정 창 하단 버튼:", font=(fam, 8, "bold"), fill="#0d2415", anchor="w")
        c.create_rectangle(424, 168, 520, 192, fill="#fff4e0", outline="#c99700")
        c.create_text(472, 180, text="✅ 할 일로 등록", font=(fam, 8, "bold"), fill="#8a4b00")
        c.create_rectangle(526, 168, 594, 192, fill="#ffe4e6", outline="#c62828")
        c.create_text(560, 180, text="🗑 삭제", font=(fam, 8, "bold"), fill="#c62828")
        c.create_rectangle(600, 168, 660, 192, fill="#e8f0fe", outline="#1d6fd6")
        c.create_text(630, 180, text="📋 복사", font=(fam, 8, "bold"), fill="#1a4f8a")
        c.create_text(414, 220, text="✓ 삭제 시 수정창·포스트잇 즉시 동기화", font=(fam, 8, "bold"), fill="#15803d", anchor="w")
        self._bind_hotspot(c, 20, 14, 336, 236,
                           lambda: hasattr(self.app, "sticky_open_todo") and self.app.sticky_open_todo(),
                           "오늘 할 일 포스트잇 열기")
        self._bind_hotspot(c, 402, 14, 680, 236,
                           lambda: hasattr(self.app, "sticky_open_memos") and self.app.sticky_open_memos(),
                           "메모 모음 포스트잇 열기")

    def _draw_split_diagram(self, c, p, fam):
        f_b, f_s = (fam, 10, "bold"), (fam, 9)
        # 상단: 모니터 1 -> 모니터 2 클릭 이동
        c.create_rectangle(36, 18, 186, 98, fill=p["surface_alt"], outline=p["border"], width=2)
        c.create_text(111, 34, text="모니터 1", font=f_b, fill=p["fg"])
        c.create_rectangle(52, 48, 116, 86, fill="#fff6c2", outline="#c99700", width=2)
        c.create_text(84, 67, text="[1] [2]", font=(fam, 8, "bold"), fill="#1a1608")

        c.create_line(192, 58, 280, 58, arrow="last", fill=p["accent"], width=3)
        c.create_text(236, 40, text="번호 [2] 클릭!", font=f_b, fill=p["accent"])

        c.create_rectangle(286, 18, 436, 98, fill=p["surface_alt"], outline=p["accent"], width=2)
        c.create_text(361, 34, text="모니터 2", font=f_b, fill=p["accent"])
        c.create_rectangle(306, 48, 370, 86, fill="#fff6c2", outline="#c99700", width=2)
        c.create_text(338, 67, text="이동 완료!", font=(fam, 8, "bold"), fill="#1a1608")

        c.create_rectangle(466, 14, 668, 52, fill=p["accent_bg"], outline=p["accent"], width=2)
        c.create_text(567, 26, text="↺ 원복 버튼", font=f_b, fill=p["accent_fg"])
        c.create_text(567, 42, text="분할 전 원래 크기로 되돌려요", font=(fam, 8), fill=p["accent_fg"])
        c.create_rectangle(466, 58, 668, 100, fill="#dcf8e4", outline="#1e8e48", width=2)
        c.create_text(567, 71, text="📝 모니터 기억", font=f_b, fill="#0d2415")
        c.create_text(567, 89, text="새 메모도 마지막 고른 모니터에서", font=(fam, 8), fill="#15803d")

        # 하단: 분할 3종 미리보기 (좌우 2/3/4, 상하 2/3/4, 2x2)
        boxes = [
            (28, "◫ 좌우 2·3·4분할", "h3"),
            (256, "⬓ 상하 2·3·4분할", "v3"),
            (484, "⊞ 격자 4분할 (2×2)", "q4"),
        ]
        cols = ("#fff6c2", "#dcf8e4", "#dceeff", "#efe2ff")
        bdr = ("#c99700", "#1e8e48", "#1d6fd6", "#7c3aed")
        for bx, label, kind in boxes:
            c.create_text(bx + 94, 124, text=label, font=f_b, fill=p["fg"])
            c.create_rectangle(bx, 138, bx + 188, 232, fill=p["surface_alt"], outline=p["border"], width=2)
            if kind == "h3":
                for i in range(3):
                    x0 = bx + 6 + i * 60
                    c.create_rectangle(x0, 144, x0 + 54, 226, fill=cols[i], outline=bdr[i], width=2)
                    c.create_text(x0 + 27, 185, text=f"{i + 1}/3", font=f_b, fill="#1a1a1a")
            elif kind == "v3":
                for i in range(3):
                    y0 = 144 + i * 28
                    c.create_rectangle(bx + 6, y0, bx + 182, y0 + 24, fill=cols[i], outline=bdr[i], width=2)
                    c.create_text(bx + 94, y0 + 12, text=f"{i + 1}/3", font=(fam, 8, "bold"), fill="#1a1a1a")
            else:
                coords = [(6, 144, 91, 183), (97, 144, 182, 183), (6, 188, 91, 226), (97, 188, 182, 226)]
                for i, (dx0, y0, dx1, y1) in enumerate(coords):
                    c.create_rectangle(bx + dx0, y0, bx + dx1, y1, fill=cols[i], outline=bdr[i], width=2)
                    c.create_text(bx + (dx0 + dx1) / 2, (y0 + y1) / 2, text=f"{i + 1}/4", font=(fam, 8, "bold"), fill="#1a1a1a")
        self._bind_hotspot(c, 28, 14, 672, 234,
                           lambda: hasattr(self.app, "sticky_arrange") and self.app.sticky_arrange(),
                           "바탕화면 포스트잇 가지런히 정렬하기")

    def _draw_keys_diagram(self, c, p, fam):
        f_b, f_s = (fam, 9, "bold"), (fam, 9)
        bindings = self.app.hotkey_bindings() if hasattr(self.app, "hotkey_bindings") else prod.resolve_hotkeys()
        keys = [
            ("chat", "Ctrl+Alt+C", "슈퍼 비서 대화"),
            ("sticky", "Ctrl+Alt+N", "새 포스트잇"),
            ("memo", "Ctrl+Alt+M", "빠른 메모"),
            ("todo", "Ctrl+Alt+L", "할 일 목록"),
            ("capture", "Ctrl+Alt+X", "영역 캡처·OCR"),
            ("pomo", "Ctrl+Alt+P", "뽀모도로 집중"),
            ("freeze", "Ctrl+Alt+F", "펫 얼음/풀기"),
            ("launcher", "Ctrl+Alt+Space", "명령 팔레트"),
        ]
        for i, (aid, fallback, desc) in enumerate(keys):
            combo = bindings.get(aid) or fallback
            r, col = divmod(i, 4)
            x0, y0 = 20 + col * 168, 22 + r * 66
            c.create_rectangle(x0, y0, x0 + 156, y0 + 54, fill=p["surface_alt"], outline=p["border"], width=2)
            c.create_rectangle(x0 + 8, y0 + 6, x0 + 148, y0 + 28, fill=p["accent_bg"], outline=p["accent"])
            c.create_text(x0 + 78, y0 + 17, text=combo, font=(fam, 8, "bold"), fill=p["accent_fg"])
            c.create_text(x0 + 78, y0 + 41, text=desc, font=f_s, fill=p["fg"])
            self._bind_hotspot(c, x0, y0, x0 + 156, y0 + 54,
                               lambda a=aid: hasattr(self.app, "on_hotkey") and self.app.on_hotkey(a),
                               f"{desc} ({combo})")

        # 하단: 캡처 -> OCR -> 자동 복사 흐름
        c.create_rectangle(20, 166, 680, 232, fill=p["surface_alt"], outline=p["border"], width=2)
        steps = [
            (40, "📷 영역 드래그 캡처", "#dceeff", "#1d6fd6"),
            (258, "🔎 한글·영문 OCR 추출", "#efe2ff", "#7c3aed"),
            (476, "📋 클립보드 자동 복사", "#dcf8e4", "#1e8e48"),
        ]
        for x0, txt, bg, bd in steps:
            c.create_rectangle(x0, 180, x0 + 186, 218, fill=bg, outline=bd, width=2)
            c.create_text(x0 + 93, 199, text=txt, font=f_b, fill="#111111")
        c.create_line(228, 199, 254, 199, arrow="last", fill=p["accent"], width=3)
        c.create_line(446, 199, 472, 199, arrow="last", fill=p["accent"], width=3)
        self._bind_hotspot(c, 20, 166, 680, 232,
                           lambda: hasattr(self.app, "start_capture") and self.app.start_capture(),
                           "영역 선택 캡처 시작하기")
