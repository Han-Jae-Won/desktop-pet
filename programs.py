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
FILE_TYPES = [("프로그램·스크립트", "*.exe *.lnk *.bat *.cmd *.sh *.ps1 *.msc *.url"), ("모든 파일", "*.*")]
RUN_MODES = {"window": "새 창에서 (창이 남아 있어요)",
             "output": f"결과를 대화 창에 (창 없이, 최대 {shell.TIMEOUT}초 · 입력은 못 받아요)"}
ERROR_CANCELLED = 1223                           # 관리자 권한 창에서 '아니요'


def real_path(path):
    return os.path.expandvars(path.strip().strip('"').strip())


class ProgramStore:
    """[{id, name, path, args, default?}] 등록한 프로그램 (등록한 순서). default: 기본 프로그램 (하나만).
    쉘 명령은 kind="shell" 이고 path 대신 cmd(명령), shell(bash/powershell/cmd), cwd(작업 폴더), mode(window/output)."""
    SHELL_KEYS = ("cmd", "shell", "cwd", "mode")
    MAX_NAME = 40

    def __init__(self):
        data = load_json(PROGRAMS_FILE, [])
        self.items = []
        for d in data if isinstance(data, list) else []:
            if not isinstance(d, dict) or not isinstance(d.get("name"), str) or not d["name"].strip():
                continue
            it = {"id": len(self.items) + 1, "name": d["name"].strip()[:self.MAX_NAME],
                  "default": bool(d.get("default")) and not any(i["default"] for i in self.items)}
            if d.get("kind") == "shell":
                if not isinstance(d.get("cmd"), str) or not d["cmd"].strip():
                    continue
                it.update(kind="shell", cmd=d["cmd"], shell=d.get("shell") if d.get("shell") in shell.SHELLS else "bash",
                          cwd=str(d.get("cwd") or ""), mode=d.get("mode") if d.get("mode") in RUN_MODES else "window",
                          path="", args="")
            elif isinstance(d.get("path"), str) and d["path"].strip():
                it.update(path=d["path"], args=str(d.get("args") or ""))
            else:
                continue
            self.items.append(it)

    def save(self):
        out = []
        for i in self.items:
            if i.get("kind") == "shell":
                d = {"name": i["name"], "kind": "shell", **{k: i[k] for k in self.SHELL_KEYS}}
            else:
                d = {k: i[k] for k in ("name", "path", "args")}
            if i.get("default"):
                d["default"] = True
            out.append(d)
        save_json(PROGRAMS_FILE, out)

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
            for k in ("kind", *self.SHELL_KEYS):
                it.pop(k, None)
            it.update(name=name.strip(), path=path.strip().strip('"').strip(), args=args.strip())
            self.save()
        return it

    def shell_problem(self, name, cmd, cwd="", pid=None):
        """쉘 명령을 등록할 수 없는 까닭 (괜찮으면 None)."""
        name = name.strip()
        if not name:
            return "이름을 적어 주세요."
        if len(name) > self.MAX_NAME:
            return f"이름은 {self.MAX_NAME}자까지예요."
        same = self.by_name(name)
        if same and same["id"] != pid:
            return f"'{name}'은(는) 이미 등록된 이름이에요."
        if not cmd.strip():
            return "실행할 명령을 적어 주세요. 예: git pull"
        if cwd.strip() and not os.path.isdir(real_path(cwd)):
            return f"작업 폴더를 찾을 수 없어요: {real_path(cwd)}"
        return None

    def add_shell(self, name, cmd, kind="bash", cwd="", mode="window"):
        it = {"id": max((i["id"] for i in self.items), default=0) + 1, "name": name.strip(), "kind": "shell",
              "cmd": cmd.strip(), "shell": kind if kind in shell.SHELLS else "bash", "cwd": cwd.strip().strip('"'),
              "mode": mode if mode in RUN_MODES else "window", "path": "", "args": "", "default": not self.items}
        self.items.append(it)
        self.save()
        return it

    def update_shell(self, pid, name, cmd, kind="bash", cwd="", mode="window"):
        it = self.get(pid)
        if it:
            it.update(name=name.strip(), kind="shell", cmd=cmd.strip(), shell=kind if kind in shell.SHELLS else "bash",
                      cwd=cwd.strip().strip('"'), mode=mode if mode in RUN_MODES else "window", path="", args="")
            self.save()
        return it

    @staticmethod
    def describe(it):
        """목록에 보일 설명 한 줄."""
        if it.get("kind") == "shell":
            where = f"  (📁 {it['cwd']})" if it["cwd"] else ""
            how = "  → 대화 창" if it["mode"] == "output" else ""
            return f"[{shell.SHELLS[it['shell']].split('(')[0]}] {it['cmd']}{where}{how}"
        return it["path"] + (f"  {it['args']}" if it["args"] else "")

    @staticmethod
    def broken(it):
        """실행할 수 없으면 까닭 (파일·폴더가 없음)."""
        if it.get("kind") == "shell":
            if it["cwd"] and not os.path.isdir(real_path(it["cwd"])):
                return "작업 폴더를 찾을 수 없어요"
            return None
        return None if os.path.isfile(real_path(it["path"])) else "파일을 찾을 수 없어요"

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
        """실행. 반환: 문제(문자열) 또는 None(성공). 결과를 대화 창에 받는 쉘 명령은 App.run_program 이 함."""
        if it.get("kind") == "shell":
            cwd = real_path(it["cwd"]) if it["cwd"] else None
            if cwd and not os.path.isdir(cwd):
                return f"'{it['name']}'의 작업 폴더를 찾을 수 없어요: {cwd}"
            why = shell.run_console(it["shell"], it["cmd"], cwd)
            return f"'{it['name']}': {why}" if why else None
        path = real_path(it["path"])
        if not os.path.isfile(path):
            return f"'{it['name']}' 파일을 찾을 수 없어요. 위치가 바뀌었다면 등록 창에서 고쳐 주세요: {path}"
        if path.lower().endswith((".sh", ".ps1")):   # 셸 스크립트는 Git Bash·PowerShell 새 콘솔 창으로
            why = (shell.run_ps1 if path.lower().endswith(".ps1") else shell.run_script)(path, it["args"])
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
    """프로그램 하나 등록·수정. 종류: 프로그램·파일 / 쉘 명령."""
    title = "프로그램 등록"
    topmost = True
    auto_size = False                             # 종류를 바꾸면 칸이 달라지므로 크기는 저절로

    def __init__(self, app, item=None, path="", kind=None):
        self.item, self.first_path = item, path
        self.first_kind = kind or ("shell" if item and item.get("kind") == "shell" else "file")
        super().__init__(app)
        self.entries["name"].focus_set()
        self.entries["name"].select_range(0, "end")

    def build(self):
        w = self.win
        w.resizable(False, False)
        if self.item:
            w.title("프로그램 수정")
        body = self.body = tk.Frame(w, padx=14, pady=12)
        body.pack()
        it = dict({"name": os.path.splitext(os.path.basename(self.first_path))[0], "path": self.first_path, "args": "",
                   "cmd": "", "shell": "bash", "cwd": "", "mode": "window"}, **(self.item or {}))
        self.kind = tk.StringVar(w, self.first_kind)
        kr = tk.Frame(body)
        kr.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        tk.Label(kr, text="종류", font=FONT).pack(side="left", padx=(0, 8))
        for val, text in (("file", "프로그램·파일"), ("shell", "쉘 명령 (bash · PowerShell · cmd)")):
            tk.Radiobutton(kr, text=text, value=val, variable=self.kind, font=FONT,
                           command=self.show_kind).pack(side="left", padx=(0, 8))
        self.entries, self.rows = {}, {"file": [], "shell": []}

        def row(r, key, label, kind=None, width=46):
            lab = tk.Label(body, text=label, font=FONT)
            lab.grid(row=r, column=0, sticky="w", pady=3, padx=(0, 8))
            e = self.entries[key] = tk.Entry(body, font=FONT, width=width)
            e.insert(0, it[key])
            e.grid(row=r, column=1, pady=3, sticky="w")
            if kind:
                self.rows[kind] += [lab, e]
            return e
        row(1, "name", "이름")
        row(2, "path", "위치", "file")
        b = tk.Button(body, text="찾기...", font=SMALL, command=self.browse)
        b.grid(row=2, column=2, padx=(6, 0))
        self.rows["file"].append(b)
        row(3, "args", "실행 옵션 (선택)", "file")
        row(4, "cmd", "명령", "shell")
        lab = tk.Label(body, text="셸", font=FONT)
        lab.grid(row=5, column=0, sticky="w", pady=3)
        sh = tk.Frame(body)
        sh.grid(row=5, column=1, sticky="w")
        self.shell = tk.StringVar(w, it["shell"])
        for val, text in shell.SHELLS.items():
            tk.Radiobutton(sh, text=text, value=val, variable=self.shell, font=SMALL).pack(side="left", padx=(0, 6))
        self.rows["shell"] += [lab, sh]
        row(6, "cwd", "작업 폴더 (선택)", "shell")
        b = tk.Button(body, text="찾기...", font=SMALL, command=self.browse_dir)
        b.grid(row=6, column=2, padx=(6, 0))
        self.rows["shell"].append(b)
        lab = tk.Label(body, text="실행 방식", font=FONT)
        lab.grid(row=7, column=0, sticky="nw", pady=3)
        md = tk.Frame(body)
        md.grid(row=7, column=1, sticky="w")
        self.mode = tk.StringVar(w, it["mode"])
        for val, text in RUN_MODES.items():
            tk.Radiobutton(md, text=text, value=val, variable=self.mode, font=SMALL).pack(anchor="w")
        tip = tk.Label(body, font=SMALL, fg="#777777", justify="left", anchor="w",
                       text="예: git pull · npm run dev · ipconfig · Get-Process | Select -First 5\n"
                            "여러 줄은 ; (PowerShell·bash) 또는 & (cmd)로 이어요. Git Bash 는 ~/.bashrc 의 alias 도 써요.")
        tip.grid(row=8, column=0, columnspan=3, sticky="w", pady=(2, 0))
        self.rows["shell"] += [lab, md, tip]
        self.error = tk.Label(body, font=SMALL, fg="#c62828", anchor="w", justify="left", wraplength=440)
        self.error.grid(row=9, column=0, columnspan=3, sticky="w")
        bar = tk.Frame(body)
        bar.grid(row=10, column=0, columnspan=3, sticky="e", pady=(8, 0))
        tk.Button(bar, text="저장", font=FONT, width=7, command=self.submit).pack(side="left", padx=6)
        tk.Button(bar, text="취소", font=FONT, width=7, command=self.close).pack(side="left")
        w.bind("<Return>", lambda e: self.submit())
        self.show_kind()

    def show_kind(self):
        k = self.kind.get()
        for kind, widgets in self.rows.items():
            for wd in widgets:
                wd.grid() if kind == k else wd.grid_remove()
        self.error.config(text="")
        if k == "shell" and not self.entries["cmd"].get():
            self.entries["cmd"].focus_set()

    def browse(self):
        path = filedialog.askopenfilename(parent=self.win, title="프로그램 고르기", filetypes=FILE_TYPES)
        if path:
            e = self.entries["path"]
            e.delete(0, "end")
            e.insert(0, os.path.normpath(path))
            if not self.entries["name"].get().strip():
                self.entries["name"].insert(0, os.path.splitext(os.path.basename(path))[0])

    def browse_dir(self):
        path = filedialog.askdirectory(parent=self.win, title="작업 폴더 고르기")
        if path:
            e = self.entries["cwd"]
            e.delete(0, "end")
            e.insert(0, os.path.normpath(path))

    def submit(self):
        v = {k: e.get() for k, e in self.entries.items()}
        store = self.app.programs
        pid = self.item["id"] if self.item else None
        exists = self.item and store.get(self.item["id"])        # 수정하는 동안 지워졌으면 다시 등록
        if self.kind.get() == "shell":
            why = store.shell_problem(v["name"], v["cmd"], v["cwd"], pid)
            if why:
                self.error.config(text=why)
                return
            args = (v["name"], v["cmd"], self.shell.get(), v["cwd"], self.mode.get())
            store.update_shell(pid, *args) if exists else store.add_shell(*args)
        else:
            why = store.problem(v["name"], v["path"], pid)
            if why:
                self.error.config(text=why)
                return
            store.update(pid, v["name"], v["path"], v["args"]) if exists else store.add(v["name"], v["path"], v["args"])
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
        tk.Button(top, text="+ 프로그램 등록", font=BOLD, cursor="hand2", command=self.add).pack(side="left")
        tk.Button(top, text="+ 쉘 명령 등록", font=FONT, cursor="hand2",
                  command=lambda: self.open_form(kind="shell")).pack(side="left", padx=6)
        self.call = tk.Button(top, text="실행 담당 부르기 (펫 +1)", font=FONT, cursor="hand2", command=self.call_pet)
        find = tk.Frame(w, padx=12)
        find.pack(fill="x", pady=(0, 4))
        tk.Label(find, text="🔎 검색", font=SMALL).pack(side="left")
        self.q_var = tk.StringVar(master=w)
        self.q_entry = tk.Entry(find, textvariable=self.q_var, font=SMALL, width=24)
        self.q_entry.pack(side="left", padx=(6, 4))
        tk.Button(find, text="✕", font=SMALL, width=2, relief="flat", fg="#999999", cursor="hand2",
                  command=lambda: self.q_var.set("")).pack(side="left")
        self.q_var.trace_add("write", lambda *_: self.refresh())
        tk.Label(w, text="더블클릭/▶ = 바로 실행 · '이름 실행'이라고 펫에게 말해도 켜 줘요.\n"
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
        w.bind("<Control-f>", lambda e: (self.q_entry.focus_set(), self.q_entry.select_range(0, "end"), "break")[2])
        w.bind("<Control-F>", lambda e: (self.q_entry.focus_set(), self.q_entry.select_range(0, "end"), "break")[2])
        w.bind("<Control-n>", lambda e: (self.add(), "break")[1])
        w.bind("<Control-N>", lambda e: (self.add(), "break")[1])
        self.refresh()

    def apply_theme(self):
        super().apply_theme()
        self.refresh()

    def on_wheel(self, e):
        if self.rows.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def add(self):
        path = filedialog.askopenfilename(parent=self.win, title="등록할 프로그램 고르기", filetypes=FILE_TYPES)
        if path:
            self.open_form(path=os.path.normpath(path))

    def open_form(self, item=None, path="", kind=None):
        if self.form and self.form.alive():
            self.form.close()
        self.form = ProgramForm(self.app, item, path, kind)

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
        import theme
        pal = theme.palette(self.theme_mode())
        f_bold = theme.font_spec("bold", self.font_scale(), self.font_family(), self.win)
        f_small = theme.font_spec("small", self.font_scale(), self.font_family(), self.win)
        for c in self.rows.winfo_children():
            c.destroy()
        q = self.q_var.get().strip().casefold() if hasattr(self, "q_var") else ""
        items = [it for it in self.app.programs.items
                 if not q or q in it["name"].casefold() or q in ProgramStore.describe(it).casefold()]
        if not items:
            msg = f"'{self.q_var.get().strip()}' 검색 결과가 없어요." if q else "아직 등록한 프로그램이 없어요. '+ 프로그램 등록'을 눌러 보세요."
            tk.Label(self.rows, text=msg, font=FONT, bg=pal["bg"], fg=pal["muted"]).pack(anchor="w", pady=10)
        for n, it in enumerate(items, 1):
            row = tk.Frame(self.rows, pady=3, bg=pal["bg"])
            row.pack(fill="x")
            tk.Button(row, text="▶ 실행", font=f_small, bg=pal["btn_bg"], fg=pal["ok"], cursor="hand2",
                      command=lambda it=it: self.run(it)).pack(side="left", padx=(0, 8))
            for text, cmd in (("✕", lambda it=it: self.remove(it)), ("수정", lambda it=it: self.open_form(it))):
                tk.Button(row, text=text, font=f_small, relief="flat", bg=pal["bg"], fg=pal["muted"], cursor="hand2",
                          command=cmd).pack(side="right")
            is_def = bool(it.get("default"))
            tk.Button(row, text="★ 기본" if is_def else "☆ 기본으로", font=f_small, relief="flat", bg=pal["bg"],
                      fg="#f59e0b" if is_def else pal["muted"], cursor="hand2",
                      command=lambda it=it, d=is_def: self.set_default(None if d else it["id"])).pack(side="right")
            nlb = tk.Label(row, text=f"{n}. {it['name']}" + ("  ★" if is_def else ""), font=f_bold, anchor="w",
                           bg=pal["bg"], fg="#f59e0b" if is_def else pal["fg"], cursor="hand2")
            nlb.pack(side="left")
            bad = ProgramStore.broken(it)
            where = ProgramStore.describe(it)
            dlb = tk.Label(row, text=bad or (where if len(where) <= 52 else where[:51] + "…" if it.get("kind") == "shell"
                                             else "…" + where[-51:]),
                           font=f_small, bg=pal["bg"],
                           fg=pal["warn"] if bad else pal["chat_url"] if it.get("kind") == "shell" else pal["muted"],
                           anchor="w", cursor="hand2")
            dlb.pack(side="left", padx=8)
            for part in (nlb, dlb):
                part.bind("<Double-Button-1>", lambda e, it=it: self.run(it))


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
        self.stop_btn = tk.Button(top, text="멈추기", font=FONT, cursor="hand2", command=self.app.stop_bash)
        self.stop_btn.pack(side="right")
        tk.Button(top, text="지우기", font=FONT, cursor="hand2", command=self.clear_output).pack(side="right", padx=(6, 0))
        tk.Button(top, text="복사", font=FONT, cursor="hand2", command=self.copy).pack(side="right", padx=(6, 0))
        cmd_bar = tk.Frame(w, padx=12, pady=8)
        cmd_bar.pack(side="bottom", fill="x")
        tk.Label(cmd_bar, text="$", font=BOLD).pack(side="left", padx=(0, 6))
        self.cmd_entry = tk.Entry(cmd_bar, font=("Consolas", 11))
        self.cmd_entry.pack(side="left", fill="x", expand=True, ipady=2)
        self.cmd_entry.bind("<Return>", lambda e: self.run_direct())
        self.cmd_entry.bind("<Up>", lambda e: self._hist_step(-1))
        self.cmd_entry.bind("<Down>", lambda e: self._hist_step(1))
        tk.Button(cmd_bar, text="실행", font=FONT, cursor="hand2", command=self.run_direct).pack(side="left", padx=(6, 0))
        box = tk.Frame(w, padx=12)
        box.pack(fill="both", expand=True)
        sb = tk.Scrollbar(box, orient="vertical")
        sb.pack(side="right", fill="y")
        self.text = tk.Text(box, font=("Consolas", 11), bg="#070a10", fg="#f7fbff", insertbackground="#f7fbff",
                            wrap="char", width=90, height=22, padx=10, pady=8, spacing2=2, yscrollcommand=sb.set)
        self.text._terminal = True
        self.text.pack(side="left", fill="both", expand=True)
        sb.config(command=self.text.yview)
        self.text.bind("<Button-3>", self._popup_menu)
        w.bind("<Control-l>", lambda e: (self.clear_output(), "break")[1])
        w.bind("<Control-L>", lambda e: (self.clear_output(), "break")[1])
        self._cmd_history = []
        self._hist_pos = None
        self.job = None

    def apply_theme(self):
        import theme
        super().apply_theme()
        p = theme.palette(self.theme_mode())
        mono = theme.font_spec("mono", self.font_scale(), self.font_family(), self.win)
        mono_bold = (mono[0], mono[1], "bold")
        self.text.configure(bg=p["term_bg"], fg=p["term_fg"], insertbackground=p["term_fg"], font=mono)
        self.text.tag_configure("cmd", foreground=p["term_cmd"], font=mono_bold)
        self.text.tag_configure("end", foreground=p["term_ok"], font=mono_bold)
        self.text.tag_configure("fail", foreground=p["term_fail"], font=mono_bold)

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
        prev = self.head.cget("text")
        self.head.config(text="✓ 출력을 클립보드에 복사했어요")
        self.win.after(1600, lambda: self.alive() and self.head.config(text=prev))

    def clear_output(self):
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.config(state="disabled")
        self.head.config(text="화면을 비웠어요")

    def _popup_menu(self, e):
        m = tk.Menu(self.win, tearoff=0)
        try:
            sel = self.text.get("sel.first", "sel.last") if self.text.tag_ranges("sel") else ""
        except tk.TclError:
            sel = ""
        if sel:
            m.add_command(label="📋 선택한 출력 복사",
                          command=lambda s=sel: (self.win.clipboard_clear(), self.win.clipboard_append(s)))
        m.add_command(label="📋 전체 출력 복사", command=self.copy)
        m.add_command(label="🧹 화면 비우기 (Ctrl+L)", command=self.clear_output)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _hist_step(self, delta):
        if not self._cmd_history:
            return "break"
        pos = len(self._cmd_history) if self._hist_pos is None else self._hist_pos
        self._hist_pos = max(0, min(len(self._cmd_history), pos + delta))
        self.cmd_entry.delete(0, "end")
        if self._hist_pos < len(self._cmd_history):
            self.cmd_entry.insert(0, self._cmd_history[self._hist_pos])
        return "break"

    def run_direct(self):
        cmd = self.cmd_entry.get().strip()
        if not cmd or not hasattr(self.app, "start_bash"):
            return
        bad = shell.risky(cmd)
        if bad and not messagebox.askyesno("위험할 수 있는 명령", f"{bad}\n\n정말 실행할까요?\n$ {cmd}", parent=self.win):
            return
        self._cmd_history.append(cmd)
        self._hist_pos = None
        self.cmd_entry.delete(0, "end")
        pet = (self.app.role_pet("run") or self.app.super_pet() or (self.app.pets[0] if self.app.pets else None))
        msg = self.app.start_bash(cmd, pet)
        if getattr(self.app, "bash_job", None):
            self.start(self.app.bash_job)
        else:
            self.head.config(text=msg)
