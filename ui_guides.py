"""
온보딩 및 사용 가이드 창:
- ShortcutWindow: 전역 단축키와 마우스·창 조작 팁 치트시트 (Ctrl+Alt+K)
- WelcomeWindow: 최초 실행 시 1회 표시되는 시작 가이드 (캐릭터 그룹·테마 선택 + 슈퍼 비서 바로 열기)
"""
import tkinter as tk

import productivity as prod
import theme
from productivity import BOLD, FONT, HOTKEYS, SMALL, Window


MOUSE_TIPS = [
    ("펫 왼쪽 클릭", "그 펫과 대화 창 열기 (왕관 쓴 펫 = 슈퍼 비서)"),
    ("펫 오른쪽 클릭", "맡은 일 바로가기 · 이름 · 멈추기 · 모니터 이동 메뉴"),
    ("바탕화면 빈 곳 더블클릭", "모든 펫 그 자리에 멈추기 (얼음) / 다시 움직이기"),
    ("보조 창 제목표시줄 더블클릭", "다음 모니터로 창 이동 (다중 모니터 환경)"),
    ("대화 창 ↑ / ↓ / Esc", "보낸 말 다시 불러오기 / 입력 비우기·닫기"),
    ("메모 창 Enter / Shift+Enter", "줄바꿈 / 바로 저장"),
]


class ShortcutWindow(Window):
    """전역 단축키와 핵심 조작을 한눈에 보는 치트시트."""
    title = "단축키 · 조작 안내"

    def build(self):
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=18, pady=14)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="⌨ 전역 단축키", font=BOLD).pack(anchor="w")
        tk.Label(body, text="어느 앱에서 작업 중이든 바로 열 수 있어요 (통합 설정에서 켜고 끌 수 있음).",
                 font=SMALL, fg="#777777").pack(anchor="w", pady=(2, 8))

        grid = tk.Frame(body)
        grid.pack(fill="x")
        fails = set(self.app.hotkeys.failed) if getattr(self.app, "hotkeys", None) else set()
        for i, (key, desc) in enumerate(HOTKEYS):
            r, c = divmod(i, 2)
            cell = tk.Frame(grid, pady=3, padx=4)
            cell.grid(row=r, column=c, sticky="w", padx=(0, 18))
            badge = f"Ctrl+Alt+{key}"
            tk.Label(cell, text=badge, font=BOLD, width=15, anchor="w",
                     fg="#c62828" if key in fails else "#1a5fb4").pack(side="left")
            note = f"{desc} (충돌)" if key in fails else desc
            tk.Label(cell, text=note, font=FONT, anchor="w").pack(side="left")

        tk.Label(body, text="🖱 마우스 · 창 조작", font=BOLD).pack(anchor="w", pady=(14, 6))
        for action, desc in MOUSE_TIPS:
            row = tk.Frame(body)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=action, font=BOLD, width=24, anchor="w").pack(side="left")
            tk.Label(row, text=desc, font=FONT, anchor="w").pack(side="left")

        bar = tk.Frame(body)
        bar.pack(fill="x", pady=(14, 0))
        tk.Button(bar, text="통합 설정 열기", font=FONT, cursor="hand2",
                  command=lambda: (self.close(), self.app.open_window("settings"))).pack(side="left")
        tk.Button(bar, text="닫기", font=FONT, width=8, cursor="hand2", command=self.close).pack(side="right")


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
            ("3. 방해될 때", "바탕화면 빈 곳을 더블클릭하면 얼음! Ctrl+Alt+H 로 숨길 수도 있어요."),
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
