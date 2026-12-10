"""
프로그램 실행: 윈도우 프로그램 위치를 등록해 두고 '실행 담당' 펫에게 시켜 실행

- 등록한 것만 실행함 (이름 + 파일 위치 + 실행 옵션). programs.json 에 저장
- 등록·수정·삭제 창: 트레이/펫 메뉴의 '프로그램 실행 > 프로그램 등록·편집...'
"""
import os
import re
import tkinter as tk
import traceback
from tkinter import filedialog, messagebox

import productivity as prod
import shell
from productivity import BOLD, FONT, SMALL, Window, load_json, save_json

PROGRAMS_FILE = os.path.join(prod.DATA_DIR, "programs.json")
FILE_TYPES = [("프로그램", "*.exe *.lnk *.bat *.cmd *.sh *.msc *.url"), ("모든 파일", "*.*")]
ERROR_CANCELLED = 1223                           # 관리자 권한 창에서 '아니요'


def real_path(path):
    return os.path.expandvars(path.strip().strip('"').strip())


class ProgramStore:
    """[{id, name, path, args, default?}] 등록한 프로그램 (등록한 순서). default: 기본 프로그램 (하나만)."""
    MAX_NAME = 40

    def __init__(self):
        data = load_json(PROGRAMS_FILE, [])
        self.items = []
        for d in data if isinstance(data, list) else []:
            if (isinstance(d, dict) and isinstance(d.get("name"), str) and isinstance(d.get("path"), str)
                    and d["name"].strip() and d["path"].strip()):
                self.items.append({"id": len(self.items) + 1, "name": d["name"].strip()[:self.MAX_NAME],
                                   "path": d["path"], "args": str(d.get("args") or ""),
                                   "default": bool(d.get("default")) and not any(i["default"] for i in self.items)})

    def save(self):
        save_json(PROGRAMS_FILE, [dict({k: i[k] for k in ("name", "path", "args")}, **({"default": True} if i.get("default") else {}))
                                  for i in self.items])

    def default(self):
        """기본 프로그램 (없으면 None)."""
        return next((i for i in self.items if i.get("default")), None)

    def set_default(self, pid):
        """pid 를 기본으로 (None 이면 기본 없음). 바뀐 기본 프로그램 또는 None."""
        for i in self.items:
            i["default"] = i["id"] == pid
        self.save()
        return self.default()

    def get(self, pid):
        return next((i for i in self.items if i["id"] == pid), None)

    def by_name(self, name):
        return next((i for i in self.items if i["name"].casefold() == name.strip().casefold()), None)

    def problem(self, name, path, pid=None):
        """등록할 수 없는 까닭 (괜찮으면 None)."""
        name, path = name.strip(), real_path(path)
        if not name:
            return "이름을 적어 주세요."
        if len(name) > self.MAX_NAME:
            return f"이름은 {self.MAX_NAME}자까지예요."
        same = self.by_name(name)
        if same and same["id"] != pid:
            return f"'{name}'은(는) 이미 등록된 이름이에요."
        if not path:
            return "프로그램 위치를 골라 주세요."
        if not os.path.isfile(path):
            return f"파일을 찾을 수 없어요: {path}"
        return None

    def add(self, name, path, args=""):
        it = {"id": max((i["id"] for i in self.items), default=0) + 1, "name": name.strip(),
              "path": path.strip().strip('"').strip(), "args": args.strip(), "default": not self.items}
        self.items.append(it)
        self.save()
        return it

    def update(self, pid, name, path, args=""):
        it = self.get(pid)
        if it:
            it.update(name=name.strip(), path=path.strip().strip('"').strip(), args=args.strip())
            self.save()
        return it

    def delete(self, pid):
        self.items = [i for i in self.items if i["id"] != pid]
        self.save()

    def find_names(self, text):
        """문장에 이름이 나온 프로그램들 (나온 순서). 긴 이름부터 찾아 '메모장' 을 '메모' 로 보지 않음."""
        found, used = [], [False] * len(text)
        for it in sorted(self.items, key=lambda i: -len(i["name"])):
            pat = (r"(?<!\S)" + re.escape(it["name"]) + r"(?:을|를|좀|도|이랑|랑|하고|와|과|,)?"
                   r"(?=\s|,|$|실행|켜|열어|띄워)")
            for m in re.finditer(pat, text, re.I):
                if not any(used[m.start():m.end()]):
                    used[m.start():m.end()] = [True] * (m.end() - m.start())
                    found.append((m.start(), it))
                    break
        return [it for _, it in sorted(found, key=lambda x: x[0])]

    @staticmethod
    def run(it):
        """실행. 반환: 문제(문자열) 또는 None(성공)."""
        path = real_path(it["path"])
        if not os.path.isfile(path):
            return f"'{it['name']}' 파일을 찾을 수 없어요. 위치가 바뀌었다면 등록 창에서 고쳐 주세요: {path}"
        if path.lower().endswith(".sh"):           # 셸 스크립트는 Git Bash 로 (새 콘솔 창)
            why = shell.run_script(path, it["args"])
            return f"'{it['name']}': {why}" if why else None
        try:
            shell.startfile(path, "open", it["args"], os.path.dirname(path))
            return None
        except OSError as e:
            if getattr(e, "winerror", 0) == ERROR_CANCELLED:
                return f"'{it['name']}' 실행을 취소했어요."
            traceback.print_exc()
            return f"'{it['name']}'을(를) 실행하지 못했어요: {e.strerror or e}"


class ProgramForm(Window):
    """프로그램 하나 등록·수정."""
    title = "프로그램 등록"
    topmost = True

    def __init__(self, app, item=None, path=""):
        self.item, self.first_path = item, path
        super().__init__(app)
        self.entries["name"].focus_set()
        self.entries["name"].select_range(0, "end")

    def build(self):
        w = self.win
        w.resizable(False, False)
        if self.item:
            w.title("프로그램 수정")
        body = tk.Frame(w, padx=14, pady=12)
        body.pack()
        it = self.item or {"name": os.path.splitext(os.path.basename(self.first_path))[0],
                           "path": self.first_path, "args": ""}
        self.entries = {}
        for r, (key, label) in enumerate((("name", "이름"), ("path", "위치"), ("args", "실행 옵션 (선택)"))):
            tk.Label(body, text=label, font=FONT).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 8))
            e = self.entries[key] = tk.Entry(body, font=FONT, width=46)
            e.insert(0, it[key])
            e.grid(row=r, column=1, pady=3)
        tk.Button(body, text="찾기...", font=SMALL, command=self.browse).grid(row=1, column=2, padx=(6, 0))
        self.error = tk.Label(body, font=SMALL, fg="#c62828", anchor="w", justify="left", wraplength=420)
        self.error.grid(row=3, column=0, columnspan=3, sticky="w")
        bar = tk.Frame(body)
        bar.grid(row=4, column=0, columnspan=3, sticky="e", pady=(8, 0))
        tk.Button(bar, text="저장", font=FONT, width=7, command=self.submit).pack(side="left", padx=6)
        tk.Button(bar, text="취소", font=FONT, width=7, command=self.close).pack(side="left")
        w.bind("<Return>", lambda e: self.submit())

    def browse(self):
        path = filedialog.askopenfilename(parent=self.win, title="프로그램 고르기", filetypes=FILE_TYPES)
        if path:
            e = self.entries["path"]
            e.delete(0, "end")
            e.insert(0, os.path.normpath(path))
            if not self.entries["name"].get().strip():
                self.entries["name"].insert(0, os.path.splitext(os.path.basename(path))[0])

    def submit(self):
        v = {k: e.get() for k, e in self.entries.items()}
        store = self.app.programs
        why = store.problem(v["name"], v["path"], self.item["id"] if self.item else None)
        if why:
            self.error.config(text=why)
            return
        if self.item and store.get(self.item["id"]):
            store.update(self.item["id"], v["name"], v["path"], v["args"])
        else:                                    # 새 등록 (수정하는 동안 지워졌으면 다시 등록)
            store.add(v["name"], v["path"], v["args"])
        self.close()
        self.app.after_program_change()


class ProgramWindow(Window):
    title = "프로그램 등록·실행"

    def build(self):
        w = self.win
        w.minsize(520, 300)
        self.form = None
        top = tk.Frame(w, padx=12, pady=10)
        top.pack(fill="x")
        tk.Button(top, text="+ 프로그램 등록", font=BOLD, command=self.add).pack(side="left")
        self.call = tk.Button(top, text="실행 담당 부르기 (펫 +1)", font=FONT, command=self.call_pet)
        tk.Label(w, text="실행 담당이나 슈퍼 비서에게 '이름 실행' 이라고 말하면 켜 줘요. 예: 메모장 실행\n"
                         "★ 기본 프로그램은 실행 담당 펫을 오른쪽 클릭하면 바로 켜져요 (메뉴는 Shift+오른쪽 클릭).",
                 font=SMALL, fg="#777777", padx=12, justify="left").pack(anchor="w")
        box = tk.Frame(w, padx=12, pady=8)
        box.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(box, highlightthickness=0, width=560, height=240)
        sb = tk.Scrollbar(box, orient="vertical", command=self.canvas.yview)
        self.rows = tk.Frame(self.canvas)
        self.rows.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        row_win = self.canvas.create_window((0, 0), window=self.rows, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(row_win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        w.bind("<MouseWheel>", self.on_wheel)
        self.refresh()

    def on_wheel(self, e):
        if self.rows.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def add(self):
        path = filedialog.askopenfilename(parent=self.win, title="등록할 프로그램 고르기", filetypes=FILE_TYPES)
        if path:
            self.open_form(path=os.path.normpath(path))

    def open_form(self, item=None, path=""):
        if self.form and self.form.alive():
            self.form.close()
        self.form = ProgramForm(self.app, item, path)

    def call_pet(self):
        if not self.app.summon(role="run"):
            messagebox.showinfo(self.title, "화면에 친구가 너무 많아서 더 부를 수 없어요.", parent=self.win)
        self.refresh()

    def remove(self, it):
        if messagebox.askyesno(self.title, f"'{it['name']}' 등록을 지울까요?\n(프로그램 자체는 지워지지 않아요)",
                               parent=self.win):
            self.app.programs.delete(it["id"])
            self.app.after_program_change()

    def set_default(self, pid):
        self.app.programs.set_default(pid)
        self.app.after_program_change()

    def run(self, it):
        why = self.app.run_program(it)
        if why:
            messagebox.showinfo(self.title, why, parent=self.win)

    def refresh(self):
        if not self.alive():
            return
        if self.app.role_pet("run"):
            self.call.pack_forget()
        else:
            self.call.pack(side="right")
        for c in self.rows.winfo_children():
            c.destroy()
        items = self.app.programs.items
        if not items:
            tk.Label(self.rows, text="아직 등록한 프로그램이 없어요. '+ 프로그램 등록'을 눌러 보세요.",
                     font=FONT, fg="#888888").pack(anchor="w", pady=10)
        for n, it in enumerate(items, 1):
            row = tk.Frame(self.rows, pady=3)
            row.pack(fill="x")
            tk.Button(row, text="▶ 실행", font=SMALL, fg="#2e7d32",
                      command=lambda it=it: self.run(it)).pack(side="left", padx=(0, 8))
            for text, cmd in (("✕", lambda it=it: self.remove(it)), ("수정", lambda it=it: self.open_form(it))):
                tk.Button(row, text=text, font=SMALL, relief="flat", fg="#777777",
                          command=cmd).pack(side="right")
            is_def = bool(it.get("default"))
            tk.Button(row, text="★ 기본" if is_def else "☆ 기본으로", font=SMALL, relief="flat",
                      fg="#e0a800" if is_def else "#999999",
                      command=lambda it=it, d=is_def: self.set_default(None if d else it["id"])).pack(side="right")
            tk.Label(row, text=f"{n}. {it['name']}" + ("  ★" if is_def else ""), font=BOLD, anchor="w",
                     fg="#8a5a00" if is_def else "black").pack(side="left")
            ok = os.path.isfile(real_path(it["path"]))
            where = it["path"] + (f"  {it['args']}" if it["args"] else "")
            tk.Label(row, text=(where if len(where) <= 52 else "…" + where[-51:]) if ok else "파일을 찾을 수 없어요",
                     font=SMALL, fg="#999999" if ok else "#c62828", anchor="w").pack(side="left", padx=8)


# ---------------------------------------------------------------- bash 출력 창 --
class BashWindow(Window):
    """대화에서 시킨 bash 명령의 출력을 실시간으로 보여 줌 (오래 걸리거나 출력이 길 때 열림)."""
    title = "bash 출력"
    MAX_CHARS = 200000

    def build(self):
        w = self.win
        w.minsize(560, 320)
        top = tk.Frame(w, padx=12, pady=8)
        top.pack(fill="x")
        self.head = tk.Label(top, font=BOLD, anchor="w", justify="left")
        self.head.pack(side="left", fill="x", expand=True)
        self.stop_btn = tk.Button(top, text="멈추기", font=FONT, command=self.app.stop_bash)
        self.stop_btn.pack(side="right")
        tk.Button(top, text="복사", font=FONT, command=self.copy).pack(side="right", padx=6)
        box = tk.Frame(w, padx=12)
        box.pack(fill="both", expand=True, pady=(0, 12))
        sb = tk.Scrollbar(box, orient="vertical")
        sb.pack(side="right", fill="y")
        self.text = tk.Text(box, font=("Consolas", 10), bg="#1e1e1e", fg="#e6e6e6", insertbackground="#e6e6e6",
                            wrap="char", width=90, height=22, yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.config(command=self.text.yview)
        self.text.tag_configure("cmd", foreground="#8ec5ff")
        self.text.tag_configure("end", foreground="#9be09b")
        self.text.tag_configure("fail", foreground="#ff8a80")
        self.job = None

    def start(self, job, so_far=""):
        """새 명령: 창을 비우고 지금까지 나온 출력부터."""
        self.job = job
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", f"$ {job.command}\n", "cmd")
        self.text.config(state="disabled")
        self.head.config(text="실행 중…")
        self.stop_btn.config(state="normal")
        if so_far:
            self.append(job, so_far)

    def append(self, job, chunk):
        if job is not self.job or not self.alive():
            return
        chunk = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07", "", chunk).replace("\r\n", "\n")
        at_end = self.text.yview()[1] > 0.98
        self.text.config(state="normal")
        self.text.insert("end", chunk)
        if int(self.text.index("end-1c").split(".")[0]) > 5000:
            self.text.delete("1.0", "1000.0")
        self.text.config(state="disabled")
        if at_end:
            self.text.see("end")

    def finish(self, job):
        if job is not self.job or not self.alive():
            return
        ok = job.code == 0 and not job.why
        head = {"timeout": f"{shell.TIMEOUT}초가 넘어서 멈췄어요", "stop": "멈췄어요"}.get(
            job.why, "끝났어요" if ok else f"실패했어요 (종료 코드 {job.code})")
        self.text.config(state="normal")
        self.text.insert("end", f"\n[{head}]\n", "end" if ok else "fail")
        self.text.config(state="disabled")
        self.text.see("end")
        self.head.config(text=head)
        self.stop_btn.config(state="disabled")

    def copy(self):
        self.win.clipboard_clear()
        self.win.clipboard_append(self.text.get("1.0", "end-1c"))
