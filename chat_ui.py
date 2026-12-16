"""
펫 대화 창 UI (ChatWindow). chatbot.py 에서 ChatWindow 를 그대로 re-export 함.
"""
import os
import re
import time
import tkinter as tk

import net
import productivity as prod
import shell
from chat_data import EXAMPLE_HEADS, LINK_RE, ROLES, SUPER, SUPER_HINTS
from productivity import FONT, SMALL, Window


class ChatWindow(Window):
    """펫을 왼쪽 클릭하면 열리는 대화 창 (펫마다 하나). 크기는 설정(chat_w, chat_h), 끌어서 바꾸면 기억."""
    title = "대화"
    auto_size = False
    centered = False                 # 펫이 있는 모니터의 가운데에 스스로 놓음 (place_centered)

    def __init__(self, app, pet):
        self.pet = pet
        self.hint_role = None
        super().__init__(app)
        self.place_centered()
        self.win.attributes("-topmost", True)        # 열릴 때만 맨 앞으로
        self.win.after(300, self.drop_topmost)
        self.entry.focus_set()

    def build(self):
        w = self.win
        w.minsize(320, 300)
        self.head = tk.Label(w, font=prod.BOLD, anchor="w", padx=12, pady=8)
        self.head.pack(fill="x")
        bar = tk.Frame(w, padx=12)
        bar.pack(side="bottom", fill="x", pady=(0, 12))
        self.entry = tk.Entry(bar, font=FONT)
        self.entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.entry.bind("<Return>", lambda e: self.send())
        self.entry.bind("<Up>", lambda e: self.history_step(-1))
        self.entry.bind("<Down>", lambda e: self.history_step(1))
        self.entry.bind("<Escape>", lambda e: self.entry.delete(0, "end"))
        tk.Button(bar, text="보내기", font=FONT, command=self.send).pack(side="left", padx=(6, 0))
        self.hints = tk.Frame(w, padx=12, pady=6)
        self.hints.pack(side="bottom", fill="x")
        self.sugg = tk.Frame(w, padx=12)                # 못 알아들었을 때 '이걸 말한 건가요?' 단추
        self.sugg.pack(side="bottom", fill="x")
        self.sugg_shown = None
        box = tk.Frame(w, padx=12)
        box.pack(fill="both", expand=True)
        sb = tk.Scrollbar(box, orient="vertical")
        sb.pack(side="right", fill="y")
        self.log = tk.Text(box, font=FONT, width=42, height=15, wrap="word", state="disabled", bg="#fafafa",
                           relief="flat", padx=8, pady=8, spacing3=4, yscrollcommand=sb.set)
        self.log.pack(side="left", fill="both", expand=True)
        sb.config(command=self.log.yview)
        self.log.tag_configure("me", justify="right", foreground="#1a4f8a", lmargin1=60, lmargin2=60)
        self.log.tag_configure("pet", foreground="#222222", rmargin=40, lmargin2=10)
        self.log.tag_configure("name", foreground="#6d5ba8", font=SMALL)
        self.log.tag_configure("url", foreground="#1a5fb4", underline=True)
        self.log.tag_configure("cmd", foreground="#2e7d32", underline=True)
        if not self.pet.chat_log:
            self.pet.chat_log.append((self.pet.species, self.greeting()))
        self.refresh()

    def drop_topmost(self):
        if self.alive():
            self.win.attributes("-topmost", False)

    def greeting(self):
        if self.pet.role == SUPER:
            return f"{self.pet.hello} 슈퍼 비서예요. 무엇이든 시키면 담당 친구를 불러 처리할게요. ('도움말'로 자세히)"
        label, what, _ = ROLES[self.pet.role]
        return f"{self.pet.hello} {label} 담당이에요. {what} ('도움말'로 자세히)"

    def chat_size(self, area):
        s = self.app.settings
        l, t, r, b = area
        return min(s.get("chat_w", 800), r - l - 20), min(s.get("chat_h", 800), b - t - 20)

    def apply_chat_size(self):
        x, y = self.pet.center()
        w, h = self.chat_size(self.app.work_area(x, y))
        self.win.geometry(f"{w}x{h}")

    def on_resize(self, e):
        """사용자가 끌어서 크기를 바꾸면 잠깐 뒤에 설정으로 저장."""
        if e.widget is not self.win or not getattr(self, "placed", False):
            return
        if self.size_job:
            self.win.after_cancel(self.size_job)
        self.size_job = self.win.after(600, self.remember_size)

    def remember_size(self):
        self.size_job = None
        if not self.alive():
            return
        if time.monotonic() - getattr(self, "moved_at", -9) < 2:
            return                                     # 다른 모니터로 옮기느라 맞춰 줄인 크기는 기억하지 않음
        w, h = self.win.winfo_width(), self.win.winfo_height()
        s = self.app.settings
        if (w, h) != (s.get("chat_w"), s.get("chat_h")) and w >= 300 and h >= 280:
            s["chat_w"], s["chat_h"] = w, h
            self.app.save_settings()

    def place_centered(self):
        """펫이 있는 모니터의 가운데에 (설정한 크기로). 다른 대화 창이 열려 있으면 조금씩 비켜서."""
        self.win.update_idletasks()
        x, y = self.pet.center()
        l, t, r, b = self.app.work_area(x, y)
        w, h = self.chat_size((l, t, r, b))
        others = sum(1 for c in self.app.chats.values() if c is not self and c.alive())
        step = 30 * (others % 6)
        left = max(l, min((l + r - w) / 2 + step, r - w))
        top = max(t, min((t + b - h) / 2 + step, b - h))
        geo = f"{int(w)}x{int(h)}+{int(left)}+{int(top)}"
        self.win.geometry(geo)
        self.win.update_idletasks()
        self.win.after(1, lambda: self.alive() and self.win.geometry(geo))    # 창이 뜬 뒤 Windows 가 옮기지 않게
        self.size_job = None
        self.win.after(400, lambda: setattr(self, "placed", True))    # 처음 놓을 때는 기억하지 않음
        self.win.bind("<Configure>", self.on_resize, add="+")

    def refresh(self):
        """이름·담당·대화를 다시 그림."""
        if not self.alive():
            return
        p = self.pet
        from petbody import ROLE_LOOK
        icon = ROLE_LOOK.get(p.role, ("", ""))[0]
        who = f"{icon} {p.name} · {self.app.role_label(p)}".strip()
        self.win.title(who)
        self.head.config(text=who)
        if self.hint_role != p.role:
            self.hint_role = p.role
            for c in self.hints.winfo_children():
                c.destroy()
            hints = SUPER_HINTS if p.role == SUPER else ROLES[p.role][2]
            for i, h in enumerate(hints):   # 한 줄에 셋
                tk.Button(self.hints, text=h.strip(), font=SMALL, relief="groove",
                          command=lambda h=h: self.use_hint(h)).grid(row=i // 3, column=i % 3, sticky="ew",
                                                                     padx=(0, 4), pady=1)
            if p.role == SUPER:                               # 친구 보내기: 누르면 화면의 친구 목록
                mb = tk.Menubutton(self.hints, text="🐾 친구 보내기 ▾", font=SMALL, relief="groove", bg="#eef4ff")
                mb.menu = tk.Menu(mb, tearoff=0, postcommand=lambda mb=mb: self.fill_send_menu(mb.menu))
                mb["menu"] = mb.menu
                mb.grid(row=len(hints) // 3, column=len(hints) % 3, sticky="ew", padx=(0, 4), pady=1)
                self.send_button = mb
        sugg = list(getattr(p.brain, "suggestions", []))
        title = getattr(p.brain, "suggest_title", "이걸 말한 건가요?")
        if sugg != self.sugg_shown:
            self.sugg_shown = sugg
            for c in self.sugg.winfo_children():
                c.destroy()
            if sugg and len(sugg) <= 4:                       # 몇 개면 제목과 한 줄에
                tk.Label(self.sugg, text=title, font=SMALL, fg="#8a4b00").pack(side="left", padx=(0, 4))
                for label, send in sugg:
                    tk.Button(self.sugg, text=label, font=SMALL, relief="groove", bg="#fff4e0",
                              command=lambda s=send: self.use_hint(s)).pack(side="left", padx=(0, 4), pady=(4, 0))
            elif sugg:                                        # 많으면 제목 아래에 다섯 개씩 줄바꿈
                tk.Label(self.sugg, text=title, font=SMALL, fg="#8a4b00").pack(anchor="w", pady=(4, 0))
                box = tk.Frame(self.sugg)
                box.pack(fill="x")
                for c in range(5):
                    box.columnconfigure(c, weight=1, uniform="s")
                for i, (label, send) in enumerate(sugg):
                    tk.Button(box, text=label, font=SMALL, relief="groove", bg="#fff4e0",
                              command=lambda s=send: self.use_hint(s)).grid(row=i // 5, column=i % 5, sticky="ew",
                                                                           padx=(0, 4), pady=(2, 0))
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        for t in self.log.tag_names():
            if t.startswith("L") and t[1:].isdigit():
                self.log.tag_delete(t)
        self.links = 0
        last = max((i for i, (n, _) in enumerate(p.chat_log) if n is not None), default=-1)
        for i, (name, text) in enumerate(p.chat_log):
            if name is None:
                self.log.insert("end", text + "\n", "me")
            else:
                self.log.insert("end", name + "\n", "name")
                self.insert_rich(text, numbers=i == last)
        self.log.config(state="disabled")
        self.log.see("end")

    # ----- 대화 속 링크: 주소·파일은 열고, 예문은 입력 칸에 넣음
    def insert_rich(self, text, numbers=False):
        """numbers: 마지막 대답의 '1. …' 목록 번호를 누를 수 있게 (누르면 입력 칸에 '1번 ')."""
        examples = False
        for line in text.split("\n"):
            stripped = line.strip()
            if stripped in EXAMPLE_HEADS:
                examples = True
            elif not stripped:
                examples = False
            if examples and stripped.startswith("· "):
                body = stripped[2:]
                said = re.split(r"\s{2,}→|\s→\s", body)[0].strip()
                rest = body[len(said):] if body.startswith(said) else ""
                self.log.insert("end", line[:len(line) - len(stripped)] + "· ", "pet")
                parts = said.split(" / ")
                for i, part in enumerate(parts):
                    if i:
                        self.log.insert("end", " / ", "pet")
                    self.add_link(part, "cmd", lambda s=part: self.use_example(s))
                self.log.insert("end", rest + "\n", "pet")
                continue
            m = re.match(r"(\s*)(\d{1,2})\. (?=\S)", line) if numbers else None
            if m:
                self.log.insert("end", m.group(1), "pet")
                self.add_link(f"{m.group(2)}.", "cmd", lambda n=m.group(2): self.use_example(f"{n}번 "))
                line = line[m.end() - 1:]
            self.insert_urls(line + "\n")

    def insert_urls(self, line):
        pos = 0
        for m in LINK_RE.finditer(line):
            target = m.group(0).rstrip(".,)]}'\"…”’>")
            self.log.insert("end", line[pos:m.start()], "pet")
            if target.lower().startswith(("http://", "https://")):
                self.add_link(target, "url", lambda u=target: net.open_url(u))
            else:
                self.add_link(target, "url", lambda p=target: self.open_path(p))
            pos = m.start() + len(target)
        self.log.insert("end", line[pos:], "pet")

    def add_link(self, text, style, action):
        tag = f"L{self.links}"
        self.links += 1
        self.log.insert("end", text, ("pet", style, tag))
        self.log.tag_bind(tag, "<Button-1>", lambda e: action())
        self.log.tag_bind(tag, "<Enter>", lambda e: self.log.config(cursor="hand2"))
        self.log.tag_bind(tag, "<Leave>", lambda e: self.log.config(cursor=""))

    def use_example(self, said):
        """예문을 누르면 입력 칸에 넣음 (Enter 로 보내거나 고쳐서 보내기). ':' 로 끝나면 이어서 적게."""
        said = said.strip()
        self.entry.delete(0, "end")
        self.entry.insert(0, said + (" " if said.endswith((":", "：")) else ""))
        self.entry.icursor("end")
        self.entry.focus_set()

    def open_path(self, path):
        path = os.path.expandvars(path)
        if os.path.exists(path):
            shell.startfile(path)
        else:
            self.app.notify(f"찾을 수 없어요: {path}")

    def use_hint(self, hint):
        """끝이 빈칸이면 이어서 적도록 입력 칸에, 아니면 바로 보냄."""
        self.entry.delete(0, "end")
        self.entry.insert(0, hint)
        self.entry.focus_set()
        if not hint.endswith(" "):
            self.send()

    def fill_send_menu(self, menu):
        """'친구 보내기' 단추의 목록 (누를 때마다 새로)."""
        from petbody import ROLE_LOOK
        menu.delete(0, "end")
        others = [q for q in self.app.pets if q is not self.pet]
        if not others:
            menu.add_command(label="화면에 다른 친구가 없어요", state="disabled")
            return
        for q in others:
            icon = ROLE_LOOK.get(q.role, ("•", ""))[0]
            menu.add_command(label=f"{icon} {q.name} · {self.app.role_label(q)}", command=lambda q=q: self.send_one(q))
        menu.add_separator()
        menu.add_command(label=f"모두 보내기 ({len(others)}명)", command=lambda: self.use_hint("모두 보내줘"))

    def send_one(self, q):
        """단추로 친구 하나 보내기: 대화에도 남김."""
        if q not in self.app.pets:
            return
        reply = self.pet.brain.send_pet(q, self.pet)
        self.pet.chat_log.append((None, f"{q.name} 보내기"))
        self.pet.chat_log.append((self.pet.species, reply))
        self.refresh()

    def history_step(self, d):
        """↑/↓: 이 창에서 보낸 말 다시 불러오기."""
        sent = [t for n, t in self.pet.chat_log if n is None]
        if not sent:
            return "break"
        pos = getattr(self, "hist_pos", None)
        self.hist_pos = max(0, min(len(sent), (len(sent) if pos is None else pos) + d))
        self.entry.delete(0, "end")
        if self.hist_pos < len(sent):
            self.entry.insert(0, sent[self.hist_pos])
        return "break"

    def send(self):
        text = self.entry.get().strip()
        self.hist_pos = None
        if text:
            self.entry.delete(0, "end")
            self.app.chat_send(self.pet, text)
        return "break"
