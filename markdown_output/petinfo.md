# petinfo.py

## 파일 정보
- 파일명: petinfo.py
- 언어: Python
- 원본 파일: petinfo.py

## 소스 코드

````python
"""펫 정보 창: 그림, 이름·별명, 캐릭터 소개, 레벨·경험치, 맡은 일, 함께한 날 (오른쪽 클릭 > 정보 보기)."""
import time
import tkinter as tk

from PIL import ImageTk

import chatbot as bot
from art import MAX_LEVEL, SPECIES, STAGES, exp_need
from productivity import BOLD, FONT, SMALL, Window


class PetInfoWindow(Window):
    title = "친구 정보"

    def __init__(self, app, pet):
        self.pet = pet
        super().__init__(app)

    def build(self):
        from petbody import ROLE_LOOK
        p, w = self.pet, self.win
        w.title(f"{p.name} 정보")
        w.resizable(False, False)
        body = tk.Frame(w, padx=16, pady=12)
        body.pack()
        left = tk.Frame(body)
        left.pack(side="left", anchor="n", padx=(0, 14))
        img = p.pils[("idle", 1)].copy()
        img.thumbnail((120, 120))
        self.photo = ImageTk.PhotoImage(img, master=w)
        tk.Label(left, image=self.photo).pack()
        right = tk.Frame(body)
        right.pack(side="left", anchor="n")
        sp = SPECIES[p.species]
        title = p.nick + f"  ({p.species})" if p.nick else p.species
        tk.Label(right, text=title, font=("Malgun Gothic", 13, "bold"), anchor="w").pack(anchor="w")
        if sp.get("mbti") or sp.get("desc"):
            tk.Label(right, text=" · ".join(x for x in (sp.get("mbti"), sp.get("desc")) if x), font=SMALL,
                     fg="#666666", wraplength=300, justify="left").pack(anchor="w", pady=(2, 6))
        # 레벨
        if p.level >= MAX_LEVEL:
            lv = f"Lv.{p.level} {STAGES[p.stage][0]} (최고 레벨)"
            frac = 1.0
        else:
            need = exp_need(p.level)
            lv = f"Lv.{p.level} {STAGES[p.stage][0]}  ·  경험치 {p.exp}/{need}"
            frac = p.exp / need if need else 0
        tk.Label(right, text=lv, font=FONT).pack(anchor="w")
        bar = tk.Canvas(right, width=260, height=10, bg="#eeeeee", highlightthickness=0)
        bar.pack(anchor="w", pady=(2, 8))
        bar.create_rectangle(0, 0, int(260 * frac), 10, fill="#ef8a3c", outline="")
        # 맡은 일
        icon, color = ROLE_LOOK.get(p.role, ("", "#777777"))
        if p.role == bot.SUPER:
            role, what = "슈퍼 비서", "무엇이든 받아 담당 친구를 불러 시켜요."
        elif p.role in bot.ROLES:
            role, what = bot.ROLES[p.role][0] + " 담당", bot.ROLES[p.role][1]
        else:
            role, what = "맡은 일 없음", ""
        tk.Label(right, text=f" {icon} {role} ", font=BOLD, bg=color, fg="#ffffff").pack(anchor="w")
        if what:
            tk.Label(right, text=what, font=FONT, wraplength=300, justify="left").pack(anchor="w", pady=(2, 0))
        days = max(1, int((time.time() - p.born) // 86400) + 1)
        state = [s for s, on in (("얼음 중", p.frozen), ("이 자리에 머무는 중", p.stay)) if on]
        tk.Label(right, text=f"함께한 지 {days}일째" + (" · " + ", ".join(state) if state else ""),
                 font=SMALL, fg="#777777").pack(anchor="w", pady=(8, 0))
        row = tk.Frame(right)
        row.pack(anchor="w", pady=(10, 0))
        tk.Button(row, text="대화하기", font=FONT, command=lambda: (self.close(), self.app.open_chat(p))).pack(side="left")
        tk.Button(row, text="이름 붙이기...", font=FONT,
                  command=lambda: (self.close(), p.ask_nick())).pack(side="left", padx=6)
        tk.Button(row, text="닫기", font=FONT, command=self.close).pack(side="left")
````
