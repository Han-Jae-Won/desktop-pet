"""
온보딩 및 단축키 UI 창:
- ShortcutWindow: 전역 단축키와 마우스·창 조작 팁 치트시트
- HotkeyConfigWindow: 사용자가 직접 키 조합을 눌러 전역 단축키를 지정·해제·초기화하는 창
- WelcomeWindow: 최초 실행 시 1회 표시되는 시작 가이드
"""
import tkinter as tk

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
        tk.Label(body, text="어느 앱에서 작업 중이든 바로 열 수 있어요. '단축키 지정'에서 원하는 키로 바꿀 수 있어요.",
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
        tk.Button(bar, text="단축키 지정...", font=FONT, cursor="hand2", bg="#eef4ff",
                  command=lambda: self.app.open_window("hotkeys")).pack(side="left", padx=(0, 6))
        tk.Button(bar, text="통합 설정 열기", font=FONT, cursor="hand2",
                  command=lambda: (self.close(), self.app.open_window("settings"))).pack(side="left")
        tk.Button(bar, text="닫기", font=FONT, width=8, cursor="hand2", command=self.close).pack(side="right")
        self.refresh()

    def refresh(self):
        if not self.alive():
            return
        pal = theme.palette(self.is_dark())
        for c in self.grid_box.winfo_children():
            c.destroy()
        bindings = self.app.hotkey_bindings() if hasattr(self.app, "hotkey_bindings") else prod.resolve_hotkeys()
        fails = set(self.app.hotkeys.failed) if getattr(self.app, "hotkeys", None) else set()
        for i, (aid, _, desc) in enumerate(HOTKEY_DEFS):
            r, c = divmod(i, 2)
            cell = tk.Frame(self.grid_box, pady=3, padx=4, bg=pal["bg"])
            cell.grid(row=r, column=c, sticky="w", padx=(0, 18))
            combo = bindings.get(aid, "")
            badge = combo or "(사용 안 함)"
            fg = pal["warn"] if aid in fails else (pal["muted"] if not combo else pal["chat_url"])
            tk.Label(cell, text=badge, font=BOLD, width=16, anchor="w", bg=pal["bg"], fg=fg).pack(side="left")
            note = f"{desc} (충돌)" if aid in fails else desc
            tk.Label(cell, text=note, font=FONT, anchor="w", bg=pal["bg"], fg=pal["fg"]).pack(side="left")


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

    def _refresh_btn(self, aid):
        pal = theme.palette(self.is_dark())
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

        # 테마 빠른 선택
        tk.Label(body, text="화면 테마", font=BOLD).pack(anchor="w", pady=(10, 4))
        self.theme_var = tk.StringVar(value=self.app.settings.get("theme", "auto"))
        tbox = tk.Frame(body)
        tbox.pack(anchor="w")
        for val, label in (("auto", "Windows 설정 따름"), ("light", "라이트"), ("dark", "다크")):
            tk.Radiobutton(tbox, text=label, value=val, variable=self.theme_var, font=SMALL,
                           command=lambda v=val: self.app.set_theme(v)).pack(side="left", padx=(0, 12))

        bar = tk.Frame(body)
        bar.pack(fill="x", pady=(16, 0))
        tk.Button(bar, text="단축키 전체 보기", font=FONT, cursor="hand2",
                  command=lambda: (self.finish(), self.app.open_window("shortcuts"))).pack(side="left")
        tk.Button(bar, text="시작하기", font=FONT, width=9, cursor="hand2",
                  command=self.finish).pack(side="right")
        tk.Button(bar, text="슈퍼 비서와 대화하기", font=FONT, cursor="hand2", bg="#eef4ff",
                  command=self.start_chat).pack(side="right", padx=(0, 8))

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
