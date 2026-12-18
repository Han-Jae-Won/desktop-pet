"""
펫 대화 창 UI (ChatWindow). chatbot.py 에서 ChatWindow 를 그대로 re-export 함.

- 상단 툴바: 도움말 / 대화 지우기 / 로컬 AI ON·OFF 배지
- 실행 상태 바: bash·크롤링·로컬 AI 진행 중 표시 및 [중지] 단추
- 입력 자동완성: 입력 중 관련 명령 예문을 최대 4개 칩으로 제안
- 답변 헤더: 시각 표시 + 원클릭 [복사] 링크
- 다크 모드 팔레트 자동 연동
"""
import os
import re
import time
import tkinter as tk

import net
import productivity as prod
import shell
import theme
from chat_data import EXAMPLE_HEADS, HELP, LINK_RE, ROLES, SUPER, SUPER_HINTS
from productivity import FONT, SMALL, Window


def autocomplete_matches(query, role, limit=4):
    """입력 중인 글자에 어울리는 명령 예문 후보(최대 limit개)를 돌려줌."""
    q = " ".join((query or "").split()).casefold()
    if not q or len(q) > 18:
        return []
    seen, out = set(), []
    roles = list(HELP) if role == SUPER else ([role] if role in HELP else [])
    candidates = []
    if role == SUPER:
        candidates.extend(SUPER_HINTS)
        candidates.extend(["오늘 날씨", "오늘 통계", "일정 캘린더로 내보내줘", "기록 마크다운으로 내보내줘",
                           "말 목록", "전체 기능 도움말", "AI 켜줘", "AI 꺼줘"])
    for r in roles:
        for cmd, _ in HELP[r][1]:
            for part in cmd.split(" / "):
                candidates.append(part.strip())
    for c in candidates:
        k = c.casefold()
        if q in k and k != q and k not in seen:
            seen.add(k)
            out.append(c)
            if len(out) >= limit:
                break
    return out


class ChatWindow(Window):
    """펫을 왼쪽 클릭하면 열리는 대화 창 (펫마다 하나). 크기는 설정(chat_w, chat_h), 끌어서 바꾸면 기억."""
    title = "대화"
    auto_size = False
    centered = False                 # 펫이 있는 모니터의 가운데에 스스로 놓음 (place_centered)

    def __init__(self, app, pet):
        self.pet = pet
        self.hint_role = None
        self.msg_times = {}          # id/index -> "HH:MM"
        self.ac_shown = []
        self._ac_cycle_idx = -1
        self._ac_cycle_list = []
        self._last_log_len = 0
        self.status_shown = None
        self._copy_toast_job = None
        super().__init__(app)
        self.place_centered()
        self.win.attributes("-topmost", True)        # 열릴 때만 맨 앞으로
        self.win.after(300, self.drop_topmost)
        self.entry.focus_set()

    def build(self):
        w = self.win
        w.minsize(480, 400)
        # ----- 상단 헤더 + 툴바
        header = tk.Frame(w, padx=12, pady=8)
        header.pack(fill="x")
        self.head = tk.Label(header, font=prod.BOLD, anchor="w")
        self.head.pack(side="left", fill="x", expand=True)
        self.ai_btn = tk.Button(header, text="AI OFF", font=SMALL, relief="groove", cursor="hand2",
                                padx=6, command=self.toggle_ai)
        self.ai_btn.pack(side="right", padx=(4, 0))
        tk.Button(header, text="지우기", font=SMALL, relief="groove", cursor="hand2",
                  padx=6, command=self.clear_chat).pack(side="right", padx=(4, 0))
        tk.Button(header, text="답변 복사", font=SMALL, relief="groove", cursor="hand2",
                  padx=6, command=self.copy_last_reply).pack(side="right", padx=(4, 0))
        tk.Button(header, text="🔎 찾기", font=SMALL, relief="groove", cursor="hand2",
                  padx=6, command=self.toggle_find_bar).pack(side="right", padx=(4, 0))
        tk.Button(header, text="그림 도움말", font=SMALL, relief="groove", cursor="hand2",
                  padx=6, command=lambda: self.app.open_window("help")).pack(side="right", padx=(4, 0))
        tk.Button(header, text="도움말", font=SMALL, relief="groove", cursor="hand2",
                  padx=6, command=lambda: self.use_hint("도움말")).pack(side="right")

        # ----- 대화 내 검색 바 (Ctrl+F 토글, 기본 숨김)
        self.find_bar = tk.Frame(w, padx=12, pady=4)
        self.find_var = tk.StringVar(master=w)
        tk.Label(self.find_bar, text="🔎 대화 찾기:", font=SMALL).pack(side="left")
        self.find_entry = tk.Entry(self.find_bar, textvariable=self.find_var, font=SMALL, width=24)
        self.find_entry.pack(side="left", padx=(6, 4))
        tk.Button(self.find_bar, text="▲", font=SMALL, width=2, relief="groove", cursor="hand2",
                  command=lambda: self.find_step(-1)).pack(side="left", padx=(0, 2))
        tk.Button(self.find_bar, text="▼", font=SMALL, width=2, relief="groove", cursor="hand2",
                  command=lambda: self.find_step(1)).pack(side="left", padx=(0, 6))
        self.find_info = tk.Label(self.find_bar, text="", font=SMALL, fg="#777777")
        self.find_info.pack(side="left")
        tk.Button(self.find_bar, text="✕", font=SMALL, width=2, relief="flat", cursor="hand2",
                  command=self.hide_find_bar).pack(side="right")
        self._find_hits = []
        self._find_idx = -1
        self.find_var.trace_add("write", lambda *_: self._update_find_highlights())
        self.find_entry.bind("<Return>", lambda e: self.find_step(-1 if (e.state & 0x1) else 1))
        self.find_entry.bind("<Escape>", lambda e: self.hide_find_bar())

        # ----- 하단 입력 칸
        bar = tk.Frame(w, padx=12)
        bar.pack(side="bottom", fill="x", pady=(0, 10))
        self.entry = tk.Entry(bar, font=FONT)
        self.entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.entry.bind("<Return>", lambda e: self.send())
        self.entry.bind("<Up>", lambda e: self.history_step(-1))
        self.entry.bind("<Down>", lambda e: self.history_step(1))
        self.entry.bind("<Tab>", self.on_entry_tab)
        self.entry.bind("<Escape>", self.on_entry_escape)
        self.entry.bind("<KeyRelease>", self.update_autocomplete)
        tk.Button(bar, text="보내기", font=FONT, cursor="hand2", padx=10, command=self.send).pack(side="left", padx=(6, 0))
        w.bind("<Control-l>", lambda e: (self.clear_chat(), "break")[1])
        w.bind("<Control-L>", lambda e: (self.clear_chat(), "break")[1])
        w.bind("<Control-Shift-C>", lambda e: (self.copy_last_reply(), "break")[1])
        w.bind("<Control-Shift-c>", lambda e: (self.copy_last_reply(), "break")[1])
        w.bind("<Control-f>", lambda e: self.toggle_find_bar(show=True))
        w.bind("<Control-F>", lambda e: self.toggle_find_bar(show=True))

        # ----- 입력 자동완성 칩 / 진행 상태 바 / 힌트 / 추천 단추
        self.ac_bar = tk.Frame(w, padx=12)
        self.ac_bar.pack(side="bottom", fill="x")
        self.status_bar = tk.Frame(w, padx=12)
        self.status_bar.pack(side="bottom", fill="x")
        self.hints = tk.Frame(w, padx=12, pady=6)
        self.hints.pack(side="bottom", fill="x")
        for c in range(3):
            self.hints.columnconfigure(c, weight=1, uniform="h")
        self.sugg = tk.Frame(w, padx=12)                # 못 알아들었을 때 '이걸 말한 건가요?' 단추
        self.sugg.pack(side="bottom", fill="x")
        self.sugg_shown = None

        # ----- 대화 로그
        box = tk.Frame(w, padx=12)
        box.pack(fill="both", expand=True)
        sb = tk.Scrollbar(box, orient="vertical")
        sb.pack(side="right", fill="y")
        self.log = tk.Text(box, font=FONT, width=58, height=20, wrap="word", state="disabled", bg="#fafafa",
                           relief="flat", padx=14, pady=10, spacing1=2, spacing2=2, spacing3=5, yscrollcommand=sb.set)
        self.log.pack(side="left", fill="both", expand=True)
        sb.config(command=self.log.yview)
        self.log.bind("<Button-3>", self._log_context_menu)
        if not self.pet.chat_log:
            self.pet.chat_log.append((self.pet.species, self.greeting()))
        self.apply_log_tags()
        self.refresh()

    def apply_theme(self):
        super().apply_theme()
        self.apply_log_tags()
        self.update_ai_badge()
        self.status_shown = None
        self.ac_shown = None
        self.hint_role = None
        self.sugg_shown = None
        self.refresh()
        self.update_autocomplete()

    def apply_log_tags(self):
        mode = self.theme_mode()
        scale, fam = self.font_scale(), self.font_family()
        p = theme.palette(mode)
        chat_f = theme.font_spec("chat", scale, fam, self.win)
        chat_bold = (chat_f[0], chat_f[1], "bold")
        small_f = theme.font_spec("small", scale, fam, self.win)
        bold_f = theme.font_spec("bold", scale, fam, self.win)
        mono_f = theme.font_spec("mono", scale, fam, self.win)
        self.log.configure(bg=p["surface"], fg=p["fg"], font=chat_f)
        self.log.tag_configure("me", justify="right", foreground=p["chat_me"], background=p["chat_me_bg"],
                               font=chat_bold, lmargin1=56, lmargin2=56, rmargin=6, spacing1=4, spacing3=4)
        self.log.tag_configure("pet", foreground=p["chat_pet"], font=chat_f, rmargin=36, lmargin2=10)
        self.log.tag_configure("name", foreground=p["chat_name"], font=bold_f, spacing1=6)
        self.log.tag_configure("head", foreground=p["chat_head"], font=chat_bold, spacing1=4)
        self.log.tag_configure("code", foreground=p["term_cmd"] if theme.is_dark_mode(mode) else p["accent_fg"],
                               background=p["chat_code_bg"], font=mono_f)
        self.log.tag_configure("meta", foreground=p["muted"], font=small_f)
        self.log.tag_configure("copy", foreground=p["accent_fg"], font=small_f, underline=True)
        self.log.tag_configure("url", foreground=p["chat_url"], font=chat_bold, underline=True)
        self.log.tag_configure("cmd", foreground=p["chat_cmd"], font=chat_bold, underline=True)
        self.log.tag_configure("hit", background="#fde047", foreground="#111111")
        self.log.tag_configure("hit_cur", background="#f97316", foreground="#ffffff")

    def toggle_find_bar(self, show=None):
        visible = bool(self.find_bar.winfo_ismapped())
        want = (not visible) if show is None else bool(show)
        if want:
            if not visible:
                self.find_bar.pack(fill="x", before=self.log.master)
            self.find_entry.focus_set()
            self.find_entry.select_range(0, "end")
            self._update_find_highlights()
        else:
            self.hide_find_bar()
        return "break"

    def hide_find_bar(self):
        self.find_var.set("")
        self._clear_find_highlights()
        if self.find_bar.winfo_ismapped():
            self.find_bar.pack_forget()
        if self.alive():
            self.entry.focus_set()
        return "break"

    def _clear_find_highlights(self):
        self.log.tag_remove("hit", "1.0", "end")
        self.log.tag_remove("hit_cur", "1.0", "end")
        self._find_hits = []
        self._find_idx = -1
        if hasattr(self, "find_info"):
            self.find_info.config(text="")

    def _update_find_highlights(self):
        self._clear_find_highlights()
        q = self.find_var.get().strip()
        if not q:
            return
        pos = "1.0"
        while True:
            idx = self.log.search(q, pos, stopindex="end", nocase=True)
            if not idx:
                break
            end = f"{idx}+{len(q)}c"
            self.log.tag_add("hit", idx, end)
            self._find_hits.append((idx, end))
            pos = end
        if self._find_hits:
            self._find_idx = len(self._find_hits) - 1
            self._focus_find_hit()
        else:
            self.find_info.config(text="일치 없음")

    def _focus_find_hit(self):
        self.log.tag_remove("hit_cur", "1.0", "end")
        if not self._find_hits or not (0 <= self._find_idx < len(self._find_hits)):
            return
        start, end = self._find_hits[self._find_idx]
        self.log.tag_add("hit_cur", start, end)
        self.log.tag_raise("hit_cur")
        self.log.see(start)
        self.find_info.config(text=f"{self._find_idx + 1} / {len(self._find_hits)}")

    def find_step(self, delta):
        if not self._find_hits:
            self._update_find_highlights()
            return "break"
        self._find_idx = (self._find_idx + delta) % len(self._find_hits)
        self._focus_find_hit()
        return "break"

    def on_entry_escape(self, _e=None):
        """입력 칸에 글이 있으면 비우고, 이미 비어 있으면 창을 닫음."""
        if self.entry.get():
            self.entry.delete(0, "end")
            self.update_autocomplete()
            return "break"
        self.close()
        return "break"

    def close_if_safe(self):
        if self.alive() and self.entry.get():
            self.entry.delete(0, "end")
            self.update_autocomplete()
            return
        self.close()

    def toggle_ai(self):
        on = not bool(self.app.settings.get("llm_on"))
        self.app.set_llm(on, self.pet)
        self.update_ai_badge()

    def update_ai_badge(self):
        if not self.alive() or not hasattr(self, "ai_btn"):
            return
        on = bool(self.app.settings.get("llm_on"))
        p = theme.palette(self.theme_mode())
        if on:
            self.ai_btn.config(text="🤖 AI ON", bg=p["accent_bg"], fg=p["accent_fg"])
        else:
            self.ai_btn.config(text="AI OFF", bg=p["btn_bg"], fg=p["muted"])

    def clear_chat(self):
        self.msg_times.clear()
        self._last_log_len = 0
        self.app.chat_send(self.pet, "clear")
        if self.alive():
            self.entry.focus_set()

    def copy_last_reply(self):
        replies = [txt for name, txt in self.pet.chat_log if name is not None and txt]
        if not replies:
            self.update_status("복사할 답변이 없어요.")
            return
        self.copy_text(replies[-1])

    def copy_all_chat(self):
        lines = []
        for name, txt in self.pet.chat_log:
            who = "나" if name is None else name
            lines.append(f"[{who}] {txt}")
        if lines:
            self.copy_text("\n\n".join(lines))

    def _log_context_menu(self, e):
        m = tk.Menu(self.win, tearoff=0)
        sel = ""
        try:
            if self.log.tag_ranges("sel"):
                sel = self.log.get("sel.first", "sel.last")
        except tk.TclError:
            sel = ""
        if sel:
            m.add_command(label="📋 선택한 글 복사", command=lambda s=sel: self.copy_text(s))
            m.add_separator()
        m.add_command(label="📋 마지막 답변 복사 (Ctrl+Shift+C)", command=self.copy_last_reply)
        m.add_command(label="📋 대화 전체 복사", command=self.copy_all_chat)
        m.add_separator()
        m.add_command(label="🧹 대화 지우기 (Ctrl+L)", command=self.clear_chat)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def on_entry_tab(self, _e=None):
        """추천 자동완성 칩이 있을 때 Tab 을 누르면 순서대로 입력 칸에 채움."""
        pool = self._ac_cycle_list if self._ac_cycle_list else list(self.ac_shown or [])
        if not pool:
            return "break"
        if not self._ac_cycle_list:
            self._ac_cycle_list = pool
            self._ac_cycle_idx = 0
        else:
            self._ac_cycle_idx = (self._ac_cycle_idx + 1) % len(self._ac_cycle_list)
        chosen = self._ac_cycle_list[self._ac_cycle_idx]
        self.entry.delete(0, "end")
        self.entry.insert(0, chosen + (" " if chosen.endswith((":", "：")) else ""))
        self.entry.icursor("end")
        return "break"

    def active_work(self):
        """현재 진행 중인 백그라운드 작업 (라벨, 중지 함수) 또는 None."""
        a = self.app
        if getattr(a, "bash_job", None):
            return ("bash 명령 실행 중…", lambda: a.stop_bash())
        if getattr(a, "net_task", None):
            return (f"{a.net_task.label} 중…", lambda: a.stop_net())
        if getattr(a, "llm_task", None):
            return ("로컬 AI 생각 중…", lambda: a.llm_task and a.llm_task.stop.set())
        if getattr(a, "ocr_task", None):
            return ("글자 추출(OCR) 중…", None)
        return None

    def update_status(self, toast=None):
        """실행 상태 바 또는 잠깐 안내(예: 복사됨!)를 갱신."""
        if not self.alive() or not hasattr(self, "status_bar"):
            return
        work = self.active_work()
        state = ("toast", toast) if toast else (("work", work[0]) if work else None)
        if state == self.status_shown:
            return
        self.status_shown = state
        for c in self.status_bar.winfo_children():
            c.destroy()
        p = theme.palette(self.theme_mode())
        small_f = theme.font_spec("small", self.font_scale(), self.font_family(), self.win)
        if toast:
            tk.Label(self.status_bar, text=toast, font=small_f, bg=p["bg"], fg=p["ok"]).pack(side="left", pady=(2, 2))
        elif work:
            label, stop_fn = work
            tk.Label(self.status_bar, text="⏳ " + label, font=small_f, bg=p["bg"], fg=p["accent_fg"]).pack(
                side="left", pady=(2, 2))
            if stop_fn:
                tk.Button(self.status_bar, text="중지", font=small_f, relief="groove", cursor="hand2",
                          bg=p["btn_bg"], fg=p["warn"], padx=6,
                          command=lambda fn=stop_fn: (fn(), self.update_status("중지를 요청했어요."))).pack(
                    side="right", pady=(2, 2))

    def update_autocomplete(self, _e=None):
        if not self.alive() or not hasattr(self, "ac_bar"):
            return
        if _e is None or getattr(_e, "keysym", "") != "Tab":
            self._ac_cycle_list = []
            self._ac_cycle_idx = -1
        matches = autocomplete_matches(self.entry.get(), self.pet.role, limit=4)
        if matches == self.ac_shown:
            return
        self.ac_shown = matches
        for c in self.ac_bar.winfo_children():
            c.destroy()
        if not matches:
            return
        p = theme.palette(self.theme_mode())
        small_f = theme.font_spec("small", self.font_scale(), self.font_family(), self.win)
        tk.Label(self.ac_bar, text="추천(Tab):", font=small_f, bg=p["bg"], fg=p["muted"]).pack(side="left", padx=(0, 4), pady=(0, 4))
        for cmd in matches:
            tk.Button(self.ac_bar, text=cmd, font=small_f, relief="groove", cursor="hand2",
                      bg=p["surface_alt"], fg=p["fg"], activebackground=p["btn_active"],
                      command=lambda s=cmd: self.use_example(s)).pack(side="left", padx=(0, 4), pady=(0, 4))

    def copy_text(self, text):
        try:
            self.win.clipboard_clear()
            self.win.clipboard_append(text)
        except tk.TclError:
            return
        if self._copy_toast_job:
            try:
                self.win.after_cancel(self._copy_toast_job)
            except tk.TclError:
                pass
        self.update_status("✓ 클립보드에 복사했어요.")
        self._copy_toast_job = self.win.after(1800, lambda: self.update_status())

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
        return min(s.get("chat_w", 980), r - l - 20), min(s.get("chat_h", 900), b - t - 20)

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
        pal = theme.palette(self.theme_mode())
        small_f = theme.font_spec("small", self.font_scale(), self.font_family(), self.win)
        from petbody import ROLE_LOOK
        icon = ROLE_LOOK.get(p.role, ("", ""))[0]
        who = f"{icon} {p.name} · {self.app.role_label(p)}".strip()
        self.win.title(who)
        self.head.config(text=who)
        self.update_ai_badge()
        self.update_status()
        if self.hint_role != p.role:
            self.hint_role = p.role
            for c in self.hints.winfo_children():
                c.destroy()
            hints = SUPER_HINTS if p.role == SUPER else ROLES[p.role][2]
            for i, h in enumerate(hints):   # 한 줄에 셋 (균등 폭)
                tk.Button(self.hints, text=h.strip(), font=small_f, relief="groove", cursor="hand2",
                          bg=pal["btn_bg"], fg=pal["fg"], activebackground=pal["btn_active"],
                          command=lambda h=h: self.use_hint(h)).grid(row=i // 3, column=i % 3, sticky="ew",
                                                                     padx=(0, 4), pady=1)
            if p.role == SUPER:                               # 친구 보내기: 누르면 화면의 친구 목록
                mb = tk.Menubutton(self.hints, text="🐾 친구 보내기 ▾", font=small_f, relief="groove",
                                   bg=pal["accent_bg"], fg=pal["accent_fg"], cursor="hand2")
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
                tk.Label(self.sugg, text=title, font=small_f, bg=pal["bg"], fg=pal["sugg_fg"]).pack(side="left", padx=(0, 4))
                for label, send in sugg:
                    tk.Button(self.sugg, text=label, font=small_f, relief="groove", cursor="hand2",
                              bg=pal["sugg_bg"], fg=pal["sugg_fg"],
                              command=lambda s=send: self.use_hint(s)).pack(side="left", padx=(0, 4), pady=(4, 0))
            elif sugg:                                        # 많으면 제목 아래에 다섯 개씩 줄바꿈
                tk.Label(self.sugg, text=title, font=small_f, bg=pal["bg"], fg=pal["sugg_fg"]).pack(anchor="w", pady=(4, 0))
                box = tk.Frame(self.sugg, bg=pal["bg"])
                box.pack(fill="x")
                for c in range(5):
                    box.columnconfigure(c, weight=1, uniform="s")
                for i, (label, send) in enumerate(sugg):
                    tk.Button(box, text=label, font=small_f, relief="groove", cursor="hand2",
                              bg=pal["sugg_bg"], fg=pal["sugg_fg"],
                              command=lambda s=send: self.use_hint(s)).grid(row=i // 5, column=i % 5, sticky="ew",
                                                                           padx=(0, 4), pady=(2, 0))
        prev_yview = self.log.yview()
        at_bottom = prev_yview[1] >= 0.98
        cur_len = len(p.chat_log)
        has_new = cur_len != getattr(self, "_last_log_len", 0)
        self._last_log_len = cur_len
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        for t in self.log.tag_names():
            if t.startswith("L") and t[1:].isdigit():
                self.log.tag_delete(t)
        self.links = 0
        now_hm = time.strftime("%H:%M")
        last = max((i for i, (n, _) in enumerate(p.chat_log) if n is not None), default=-1)
        for i, item in enumerate(p.chat_log):
            name, text = item[0], item[1]
            key = (i, name, text[:24])
            ts = self.msg_times.setdefault(key, now_hm)
            if name is None:
                self.log.insert("end", f"{text}  ", "me")
                self.log.insert("end", f"{ts}\n", ("me", "meta"))
            else:
                self.log.insert("end", name, "name")
                self.log.insert("end", f"  {ts}  ", "meta")
                self.add_link("복사", "copy", lambda txt=text: self.copy_text(txt))
                self.log.insert("end", "\n", "meta")
                self.insert_rich(text, numbers=i == last)
        self.log.config(state="disabled")
        if has_new or at_bottom:
            self.log.see("end")
        else:
            self.log.yview_moveto(prev_yview[0])
        if hasattr(self, "find_var") and self.find_var.get().strip():
            self._update_find_highlights()

    # ----- 대화 속 링크: 주소·파일은 열고, 예문은 입력 칸에 넣음
    def insert_rich(self, text, numbers=False):
        """numbers: 마지막 대답의 '1. …' 목록 번호를 누를 수 있게 (누르면 입력 칸에 '1번 ')."""
        examples = False
        for line in text.split("\n"):
            stripped = line.strip()
            if stripped in EXAMPLE_HEADS:
                examples = True
                self.log.insert("end", line + "\n", ("pet", "head"))
                continue
            elif not stripped:
                examples = False
            if stripped.startswith(("── ", "■ ", "▶ ")) or (stripped.startswith("[") and stripped.endswith("]") and len(stripped) <= 32):
                self.log.insert("end", line + "\n", ("pet", "head"))
                continue
            if stripped.startswith("$ "):
                self.log.insert("end", line + "\n", ("pet", "code"))
                continue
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
            self._insert_text_with_code(line[pos:m.start()])
            if target.lower().startswith(("http://", "https://")):
                self.add_link(target, "url", lambda u=target: net.open_url(u))
            else:
                self.add_link(target, "url", lambda p=target: self.open_path(p))
            pos = m.start() + len(target)
        self._insert_text_with_code(line[pos:])

    def _insert_text_with_code(self, chunk):
        if "`" not in chunk:
            self.log.insert("end", chunk, "pet")
            return
        pos = 0
        for m in re.finditer(r"`([^`\n]+)`", chunk):
            if m.start() > pos:
                self.log.insert("end", chunk[pos:m.start()], "pet")
            self.log.insert("end", f" {m.group(1)} ", ("pet", "code"))
            pos = m.end()
        if pos < len(chunk):
            self.log.insert("end", chunk[pos:], "pet")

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
        self.update_autocomplete()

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
        self.update_autocomplete()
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
        self.update_autocomplete()
        return "break"

    def send(self):
        text = self.entry.get().strip()
        self.hist_pos = None
        if text:
            self.entry.delete(0, "end")
            self.update_autocomplete()
            self.app.chat_send(self.pet, text)
        return "break"
