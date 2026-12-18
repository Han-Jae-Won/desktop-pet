"""
펫이 번갈아 들려주는 명언·영어 회화 문장·책 제목 + 등록 창

- phrases.json: {"quote": [{text, note}], "english": [...], "book": [...]}
  note: 명언은 말한 사람, 영어는 뜻, 책은 지은이 (없어도 됨)
- 처음 한 번만 기본 문장을 넣어 줌 (지우거나 고칠 수 있음)
"""
import os
import random
import re
import tkinter as tk
from tkinter import filedialog, messagebox

import productivity as prod
from productivity import BOLD, FONT, SMALL, Window, load_json, save_json

PHRASES_FILE = os.path.join(prod.DATA_DIR, "phrases.json")
# 종류: (이름, 본문 칸 이름, 덧붙임 칸 이름)
KINDS = {"quote": ("명언", "명언", "말한 사람"), "english": ("영어 회화", "영어 문장", "뜻"),
         "book": ("책 제목", "책 제목", "지은이")}
MAX_TEXT, MAX_NOTE, MAX_ITEMS = 200, 100, 2000

DEFAULTS = {
    "quote": [("천 리 길도 한 걸음부터", "속담"), ("낙숫물이 댓돌을 뚫는다", "속담"), ("고생 끝에 낙이 온다", "속담"),
              ("백지장도 맞들면 낫다", "속담"), ("시작이 반이다", "속담"), ("너 자신을 알라", "델포이 신전의 격언"),
              ("아는 것이 힘이다", "프랜시스 베이컨"), ("배우고 때때로 익히면 또한 기쁘지 아니한가", "논어"),
              ("세 사람이 길을 가면 반드시 나의 스승이 있다", "논어"), ("나는 생각한다, 고로 존재한다", "르네 데카르트")],
    "english": [("How's it going?", "어떻게 지내?"), ("Let me think about it.", "생각해 볼게."),
                ("Could you say that again?", "다시 말해 줄래요?"), ("I'm on my way.", "가는 중이야."),
                ("It's up to you.", "너한테 달렸어."), ("Take your time.", "천천히 해."),
                ("That makes sense.", "이해가 되네."), ("Let's call it a day.", "오늘은 여기까지 하자."),
                ("I'm looking forward to it.", "기대하고 있어요."), ("Keep up the good work!", "계속 잘해 봐!")],
    "book": [("어린 왕자", "생텍쥐페리"), ("데미안", "헤르만 헤세"), ("노인과 바다", "어니스트 헤밍웨이"),
             ("이방인", "알베르 카뮈"), ("동물농장", "조지 오웰"), ("오만과 편견", "제인 오스틴"),
             ("죄와 벌", "도스토옙스키"), ("월든", "헨리 데이비드 소로"), ("하늘과 바람과 별과 시", "윤동주"),
             ("난중일기", "이순신")],
}


def one_line(s):
    return " ".join(str(s).split())


class PhraseStore:
    def __init__(self):
        data = load_json(PHRASES_FILE, None)
        self.bags = {}                           # 종류 -> 아직 안 보여 준 것들 (한 바퀴 돌 때까지 안 겹치게)
        self.items = {k: [] for k in KINDS}
        if isinstance(data, dict):
            for k in KINDS:
                for d in data.get(k, []) if isinstance(data.get(k), list) else []:
                    if isinstance(d, dict) and isinstance(d.get("text"), str) and one_line(d["text"]):
                        self.items[k].append({"text": one_line(d["text"])[:MAX_TEXT],
                                              "note": one_line(d.get("note") or "")[:MAX_NOTE]})
        elif not os.path.exists(PHRASES_FILE):   # 처음 (파일이 망가졌으면 덮어쓰지 않음)
            self.items = {k: [{"text": t, "note": n} for t, n in v] for k, v in DEFAULTS.items()}
            self.save()

    def save(self):
        save_json(PHRASES_FILE, self.items)

    def problem(self, kind, text, note="", me=None):
        """등록할 수 없는 까닭 (괜찮으면 None). me: 고치는 중인 것."""
        text, note = one_line(text), one_line(note)
        if not text:
            return f"{KINDS[kind][1]}을(를) 적어 주세요."
        if len(text) > MAX_TEXT or len(note) > MAX_NOTE:
            return f"{KINDS[kind][1]}은(는) {MAX_TEXT}자, {KINDS[kind][2]}은(는) {MAX_NOTE}자까지예요."
        if any(i is not me and i["text"].casefold() == text.casefold() for i in self.items[kind]):
            return "이미 등록되어 있어요."
        if me is None and len(self.items[kind]) >= MAX_ITEMS:
            return f"{MAX_ITEMS}개까지 등록할 수 있어요."
        return None

    def add(self, kind, text, note="", save=True):
        it = {"text": one_line(text), "note": one_line(note)}
        self.items[kind].append(it)
        if kind in self.bags:                    # 새로 넣은 것도 이번 바퀴에 나오게
            self.bags[kind].insert(random.randint(0, len(self.bags[kind])), it)
        if save:
            self.save()
        return it

    def index(self, kind, it):
        return next((n for n, i in enumerate(self.items[kind]) if i is it), -1)

    def update(self, kind, it, text, note=""):
        if self.index(kind, it) < 0:
            return False
        it.update(text=one_line(text), note=one_line(note))
        self.save()
        return True

    def delete(self, kind, its):
        gone = {id(i) for i in its}
        self.items[kind] = [i for i in self.items[kind] if id(i) not in gone]
        self.bags[kind] = [i for i in self.bags.get(kind, []) if id(i) not in gone]
        self.save()

    def pick(self, kinds):
        """고른 종류들 중에서 하나. 반환: (종류, 항목) 또는 None. 한 바퀴 돌 때까지 같은 것을 보여 주지 않음."""
        kinds = [k for k in kinds if self.items[k]]
        if not kinds:
            return None
        kind = random.choice(kinds)
        bag = self.bags.get(kind)
        if not bag:
            last = self.bags.get(kind + "_last")
            bag = self.bags[kind] = self.items[kind][:]
            random.shuffle(bag)
            if len(bag) > 1 and bag[-1] is last:
                bag.insert(0, bag.pop())
        it = self.bags[kind + "_last"] = bag.pop()
        return kind, it

    def import_lines(self, kind, text):
        """한 줄에 하나씩 '본문 | 덧붙임'. 반환: (넣은 수, 건너뛴 수)"""
        ok = bad = 0
        for line in text.splitlines():
            if not line.strip():
                continue
            body, _, note = line.partition("|")
            if self.problem(kind, body, note):
                bad += 1
            else:
                self.add(kind, body, note, save=False)
                ok += 1
        if ok:
            self.save()
        return ok, bad


def show(kind, it):
    """풍선에 보여 줄 글."""
    note = it["note"]
    if kind == "english":
        return it["text"] + (f" → {note}" if note else "")
    if kind == "book":
        return f"『{it['text']}』" + (f" {note}" if note else "")
    return f"“{it['text']}”" + (f" - {note}" if note else "")


class PhraseWindow(Window):
    title = "명언 · 영어 회화 · 책 제목"

    def build(self):
        w = self.win
        w.minsize(520, 420)
        self.kind = tk.StringVar(master=w, value="quote")
        self.editing, self.shown = None, []
        tabs = tk.Frame(w, padx=12, pady=10)
        tabs.pack(fill="x")
        for idx, (k, (name, _, _)) in enumerate(KINDS.items(), 1):
            tk.Radiobutton(tabs, text=f"{idx}. {name}", value=k, variable=self.kind, indicatoron=False,
                           font=BOLD, padx=14, pady=4, cursor="hand2",
                           command=self.change_kind).pack(side="left", padx=(0, 4))
            w.bind(f"<Alt-Key-{idx}>", lambda e, key=k: (self.kind.set(key), self.change_kind(), "break")[2])
        tk.Button(tabs, text="파일에서 불러오기...", font=SMALL, cursor="hand2", command=self.load).pack(side="right")
        form = tk.Frame(w, padx=12)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        self.labels = [tk.Label(form, font=FONT, width=9, anchor="w") for _ in range(2)]
        self.entries = [tk.Entry(form, font=FONT) for _ in range(2)]
        for r in range(2):
            self.labels[r].grid(row=r, column=0, sticky="w")
            self.entries[r].grid(row=r, column=1, sticky="ew", pady=2, ipady=2)
            self.entries[r].bind("<Return>", lambda e: self.submit())
            self.entries[r].bind("<Escape>", self._on_form_escape)
        btn_col = tk.Frame(form)
        btn_col.grid(row=0, column=2, rowspan=2, sticky="ns", padx=(8, 0), pady=2)
        self.button = tk.Button(btn_col, text="추가", font=BOLD, width=8, cursor="hand2", command=self.submit)
        self.button.pack(fill="both", expand=True)
        self.cancel_btn = tk.Button(btn_col, text="수정 취소", font=SMALL, width=8, cursor="hand2",
                                    command=self.change_kind)
        find = tk.Frame(w, padx=12)
        find.pack(fill="x", pady=(6, 0))
        tk.Label(find, text="🔎 검색", font=SMALL).pack(side="left")
        self.q_var = tk.StringVar(master=w)
        self.q_entry = tk.Entry(find, textvariable=self.q_var, font=SMALL, width=24)
        self.q_entry.pack(side="left", padx=(6, 4))
        tk.Button(find, text="✕", font=SMALL, width=2, relief="flat", fg="#999999", cursor="hand2",
                  command=lambda: self.q_var.set("")).pack(side="left")
        self.q_var.trace_add("write", lambda *_: self.refresh())
        self.info = tk.Label(w, font=SMALL, fg="#777777", anchor="w", padx=12)
        self.info.pack(fill="x", pady=(4, 0))
        bar = tk.Frame(w, padx=12, pady=10)
        bar.pack(side="bottom", fill="x")
        tk.Button(bar, text="수정", font=FONT, width=7, cursor="hand2", command=self.edit).pack(side="left")
        tk.Button(bar, text="지우기", font=FONT, width=7, cursor="hand2", command=self.remove).pack(side="left", padx=6)
        tk.Button(bar, text="📋 복사", font=FONT, width=7, cursor="hand2", command=self.copy_selected).pack(side="left")
        tk.Button(bar, text="펫에게 보여 달라고 하기", font=FONT, cursor="hand2", command=self.show_now).pack(side="right")
        box = tk.Frame(w, padx=12)
        box.pack(fill="both", expand=True, pady=(4, 0))
        sb = tk.Scrollbar(box, orient="vertical")
        sb.pack(side="right", fill="y")
        self.box = tk.Listbox(box, font=FONT, selectmode="extended", activestyle="none", exportselection=False,
                              yscrollcommand=sb.set, height=12, width=64)
        self.box.pack(side="left", fill="both", expand=True)
        sb.config(command=self.box.yview)
        self.box.bind("<Double-Button-1>", lambda e: self.edit())
        self.box.bind("<Delete>", lambda e: self.remove())
        self.box.bind("<Button-3>", self._popup_menu)
        w.bind("<Control-f>", lambda e: (self.q_entry.focus_set(), self.q_entry.select_range(0, "end"), "break")[2])
        w.bind("<Control-F>", lambda e: (self.q_entry.focus_set(), self.q_entry.select_range(0, "end"), "break")[2])
        self.change_kind()
        self.entries[0].focus_set()

    def _on_form_escape(self, _e=None):
        if self.editing is not None:
            self.change_kind()
            return "break"
        return None

    def _popup_menu(self, e):
        m = tk.Menu(self.win, tearoff=0)
        m.add_command(label="🐾 지금 펫에게 보여 달라고 하기", command=self.show_now)
        m.add_command(label="✎ 수정", command=self.edit)
        m.add_command(label="📋 클립보드 복사", command=self.copy_selected)
        m.add_separator()
        m.add_command(label="🗑 지우기", command=self.remove)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def copy_selected(self):
        sel = self.selected()
        if not sel:
            self.say("복사할 문장을 먼저 골라 주세요.", True)
            return
        lines = [fmt_phrase(self.kind.get(), it) for it in sel]
        self.win.clipboard_clear()
        self.win.clipboard_append("\n".join(lines))
        self.say(f"✓ {len(lines)}개 문장을 클립보드에 복사했어요.")

    def change_kind(self):
        self.editing = None
        _, a, b = KINDS[self.kind.get()]
        for lb, text in zip(self.labels, (a, b)):
            lb.config(text=text)
        for e in self.entries:
            e.delete(0, "end")
        self.button.config(text="추가")
        if hasattr(self, "cancel_btn"):
            self.cancel_btn.pack_forget()
        self.refresh()

    def refresh(self):
        if not self.alive():
            return
        k = self.kind.get()
        q = self.q_var.get().strip().casefold() if hasattr(self, "q_var") else ""
        keep = {id(self.shown[i]) for i in self.box.curselection() if i < len(self.shown)}
        all_items = self.app.phrases.items[k][:]
        self.shown = [it for it in all_items if not q or q in it["text"].casefold() or q in it.get("note", "").casefold()]
        self.box.delete(0, "end")
        for n, it in enumerate(self.shown, 1):
            self.box.insert("end", f"{n}. {it['text']}" + (f"   ({it['note']})" if it["note"] else ""))
        for i, it in enumerate(self.shown):
            if id(it) in keep:
                self.box.selection_set(i)
        cnt = f"{len(all_items)}개 중 {len(self.shown)}개" if q else f"{len(self.shown)}개"
        self.say(f"{KINDS[k][0]} {cnt} · 더블클릭=수정 · 우클릭=메뉴 · Alt+1~3=탭 전환")

    def say(self, text, bad=False):
        self.info.config(text=text, fg="#c62828" if bad else "#777777")

    def selected(self):
        return [self.shown[i] for i in self.box.curselection()]

    def submit(self):
        from chatbot import josa
        k, store = self.kind.get(), self.app.phrases
        text, note = (e.get() for e in self.entries)
        why = store.problem(k, text, note, self.editing)
        if why:
            self.say(josa(why), True)
            return
        if not (self.editing and store.update(k, self.editing, text, note)):
            store.add(k, text, note)             # 새로 추가 (고치는 동안 지워졌으면 다시 추가)
        self.change_kind()
        self.box.see("end")
        self.entries[0].focus_set()

    def edit(self):
        sel = self.selected()
        if len(sel) != 1:
            self.say("고칠 것을 하나만 골라 주세요.", True)
            return
        self.editing = sel[0]
        for e, v in zip(self.entries, (sel[0]["text"], sel[0]["note"])):
            e.delete(0, "end")
            e.insert(0, v)
        self.button.config(text="저장")
        if hasattr(self, "cancel_btn"):
            self.cancel_btn.pack(fill="x", pady=(2, 0))
        self.say("고친 뒤 저장을 눌러 주세요. (Esc = 수정 취소)")
        self.entries[0].focus_set()

    def remove(self):
        sel = self.selected()
        if sel and messagebox.askyesno(self.title, f"{len(sel)}개를 지울까요?\n{sel[0]['text'][:60]}"
                                       + (" 등" if len(sel) > 1 else ""), parent=self.win):
            self.app.phrases.delete(self.kind.get(), sel)
            self.change_kind()

    def load(self):
        path = filedialog.askopenfilename(parent=self.win, title="한 줄에 하나씩 적은 글 파일 ('본문 | 덧붙임')",
                                          filetypes=[("글 파일", "*.txt *.csv"), ("모든 파일", "*.*")])
        if not path:
            return
        try:
            if os.path.getsize(path) > 2_000_000:
                self.say("파일이 너무 커요 (2MB까지).", True)
                return
            with open(path, "rb") as f:
                data = f.read()
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("cp949")
        except (OSError, UnicodeDecodeError):
            self.say("파일을 읽지 못했어요.", True)
            return
        ok, bad = self.app.phrases.import_lines(self.kind.get(), text)
        self.change_kind()
        self.say(f"{ok}개를 넣었어요." + (f" (겹치거나 너무 긴 {bad}개는 건너뜀)" if bad else ""))

    def show_now(self):
        sel = self.selected()
        self.say("펫이 보여 줬어요." if self.app.phrase_now(self.kind.get(), sel[0] if sel else None)
                 else "지금 보여 줄 수 있는 펫이 없어요.")


def split_note(body):
    """'본문 = 덧붙임' / '본문 | 덧붙임' / '본문 - 덧붙임' -> (본문, 덧붙임)"""
    m = re.match(r"(.+?)\s*(?:=|\||\s[-–—]\s)\s*(.+)", body.strip(), re.S)
    return (m.group(1), m.group(2)) if m else (body.strip(), "")
