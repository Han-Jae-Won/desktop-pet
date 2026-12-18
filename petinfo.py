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
        tk.Label(right, text=f"함께한 지 {days}일째",
                 font=SMALL, fg="#777777").pack(anchor="w", pady=(8, 4))

        # 빠른 상태 토글 + 맡은 일 바로 변경
        ctrl = tk.Frame(right)
        ctrl.pack(anchor="w", pady=(0, 4))
        self.frozen_var = tk.BooleanVar(w, value=bool(p.frozen))
        self.stay_var = tk.BooleanVar(w, value=bool(p.stay))
        tk.Checkbutton(ctrl, text="얼음 (멈추기)", variable=self.frozen_var, font=SMALL, cursor="hand2",
                       command=lambda: p.set_frozen(self.frozen_var.get())).pack(side="left", padx=(0, 8))
        tk.Checkbutton(ctrl, text="이 자리 머무르기", variable=self.stay_var, font=SMALL, cursor="hand2",
                       command=lambda: p.set_stay(self.stay_var.get())).pack(side="left")

        if hasattr(self.app, "give_role") and hasattr(self.app, "role_name"):
            r_row = tk.Frame(right)
            r_row.pack(anchor="w", pady=(2, 4))
            tk.Label(r_row, text="맡은 일 변경:", font=SMALL).pack(side="left", padx=(0, 6))
            role_choices = [(r, f"{ROLE_LOOK.get(r, ('', ''))[0]} {self.app.role_name(r)}".strip())
                            for r in (bot.SUPER, *bot.ROLES)]
            cur_label = next((lb for rk, lb in role_choices if rk == p.role), role_choices[0][1])
            self.role_var = tk.StringVar(w, value=cur_label)
            opt = tk.OptionMenu(r_row, self.role_var, *[lb for _, lb in role_choices],
                                command=lambda chosen, cs=role_choices: self._on_role_pick(chosen, cs))
            opt.config(font=SMALL)
            opt.pack(side="left")

        row = tk.Frame(right)
        row.pack(anchor="w", pady=(8, 0))
        tk.Button(row, text="💬 대화하기", font=FONT, cursor="hand2",
                  command=lambda: (self.close(), self.app.open_chat(p))).pack(side="left")
        tk.Button(row, text="이름 붙이기...", font=FONT, cursor="hand2",
                  command=lambda: (self.close(), p.ask_nick())).pack(side="left", padx=6)
        tk.Button(row, text="닫기", font=FONT, cursor="hand2", command=self.close).pack(side="left")

    def _on_role_pick(self, chosen_label, choices):
        rk = next((k for k, lb in choices if lb == chosen_label), None)
        if rk:
            self.app.give_role(self.pet, rk)
            self.close()
            self.app.open_pet_info(self.pet)
