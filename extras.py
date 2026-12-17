"""
데스크톱 펫 추가 생산성 기능 (pet.pyw 에서 불러 씀).

- 타임박싱: 오늘 일정표에 할 일을 시간대별로 끌어다 놓기
- 습관 트래커: 매일 체크, 습관별 연속 기록
- 회의 메모 도우미: 회의 시작 땐 메모 창 제안, 끝나면 후속 할 일 받기
- 업무 세트: 등록한 앱·폴더·사이트를 한 번에 열기
- 빠른 실행: 시작 메뉴 앱·업무 세트·즐겨찾기를 이름(초성 포함)으로 찾아 실행
- 클립보드 기록: 최근 복사한 글 20개 (메모리에만, 민감해 보이는 내용은 저장 안 함)
- 다운로드 폴더 정리: 오래된 큰 파일 목록 -> 고른 것만 휴지통으로
"""
import ctypes
import os
import re
import time
import tkinter as tk
import traceback
from ctypes import wintypes as wt
from tkinter import filedialog, messagebox, simpledialog

import productivity as prod
import shell
from productivity import BOLD, DAY_NAMES, FONT, SMALL, Window, fmt_minutes, load_json, save_json, today_str

HABITS_FILE = os.path.join(prod.DATA_DIR, "habits.json")
LAUNCH_FILE = os.path.join(prod.DATA_DIR, "launcher.json")
user32, kernel32, shell32 = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.shell32


def hm_to_min(hm):
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


def min_to_hm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


# ================================================================ 3. 타임박싱 ===
class TimeboxWindow(Window):
    """왼쪽 할 일을 오른쪽 시간표로 끌어다 놓기. 블록 클릭 = 길이·바로 시작·삭제 메뉴."""
    title = "오늘 일정 (타임박싱)"
    START, END, ROW = 7 * 60, 23 * 60, 30       # 7시~23시, 30분 칸
    ROW_H, TOP, LEFT, WIDTH = 20, 6, 52, 300

    def build(self):
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=12, pady=10)
        body.pack()
        left = tk.Frame(body)
        left.pack(side="left", anchor="n", padx=(0, 12))
        tk.Label(left, text="할 일 (시간표로 끌어다 놓기)", font=BOLD).pack(anchor="w")
        self.chips = tk.Frame(left)
        self.chips.pack(anchor="w", fill="x", pady=(4, 6))
        tk.Label(left, text="새 일정 적고 Enter", font=SMALL, fg="#777777").pack(anchor="w", pady=(8, 0))
        self.new = tk.Entry(left, font=FONT, width=22)
        self.new.pack(anchor="w")
        self.new.bind("<Return>", lambda e: self.add_custom())
        self.extra = []                          # 직접 적은 일정 칩
        tk.Label(left, text="칩을 끌어다 놓거나, 칩을 누른 뒤\n시간표 칸을 눌러도 돼요.\n"
                            "시간이 되면 친구가 알려 줘요.", font=SMALL, fg="#777777",
                 justify="left").pack(anchor="w", pady=(10, 0))
        right = tk.Frame(body)
        right.pack(side="left")
        rows = (self.END - self.START) // self.ROW
        self.canvas = tk.Canvas(right, width=self.LEFT + self.WIDTH + 10,
                                height=self.TOP + rows * self.ROW_H + 6, bg="white",
                                highlightthickness=1, highlightbackground="#dddddd")
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.drag = None                          # (글, 할 일 id)
        self.ghost = None
        self.picked = None
        self.refresh()

    # ----- 자료
    def blocks(self):
        return self.app.journal.day().setdefault("blocks", [])

    def add_custom(self):
        t = self.new.get().strip()
        if t:
            self.extra.append(t)
            self.new.delete(0, "end")
            self.refresh()

    def put_block(self, minute, text, todo_id):
        self.blocks().append({"start": min_to_hm(minute), "minutes": 60, "text": text,
                              "todo": todo_id, "fired": False, "ended": False})
        self.blocks().sort(key=lambda b: b["start"])
        self.app.journal.save()
        self.app.after_timebox_change()
        self.refresh()

    # ----- 그리기
    def refresh(self):
        if not self.alive():
            return
        for c in self.chips.winfo_children():
            c.destroy()
        items = [(it["text"], it["id"]) for it in self.app.todos.pending_sorted()[:12]]
        items += [(t, None) for t in self.extra]
        if not items:
            tk.Label(self.chips, text="할 일이 없어요", font=SMALL, fg="#999999").pack(anchor="w")
        for text, tid in items:
            chip = tk.Label(self.chips, text=text if len(text) <= 18 else text[:17] + "…", font=FONT,
                            bg="#efe9ff" if tid else "#fff3d6", padx=8, pady=3, cursor="hand2",
                            relief="ridge" if self.picked == (text, tid) else "flat")
            chip.pack(anchor="w", pady=2, fill="x")
            chip.bind("<ButtonPress-1>", lambda e, d=(text, tid): self.start_drag(e, d))
            chip.bind("<B1-Motion>", self.move_drag)
            chip.bind("<ButtonRelease-1>", self.end_drag)
        c = self.canvas
        c.delete("all")
        rows = (self.END - self.START) // self.ROW
        for r in range(rows + 1):
            y = self.TOP + r * self.ROW_H
            minute = self.START + r * self.ROW
            c.create_line(self.LEFT, y, self.LEFT + self.WIDTH, y,
                          fill="#e0e0e0" if minute % 60 else "#bdbdbd")
            if minute % 60 == 0 and r < rows:
                c.create_text(self.LEFT - 6, y + 2, text=min_to_hm(minute), anchor="ne", font=SMALL,
                              fill="#777777")
        for i, b in enumerate(self.blocks()):
            s = hm_to_min(b["start"])
            y0 = self.TOP + (s - self.START) / self.ROW * self.ROW_H
            y1 = y0 + b["minutes"] / self.ROW * self.ROW_H
            color = "#d7ccff" if b.get("todo") else "#ffe0a3"
            rect = c.create_rectangle(self.LEFT + 3, y0 + 1, self.LEFT + self.WIDTH - 3, y1 - 1,
                                      fill=color, outline="#9c89d9", tags=(f"b{i}",))
            c.create_text(self.LEFT + 10, y0 + 4, anchor="nw", tags=(f"b{i}",), font=SMALL,
                          text=f"{b['start']}~{min_to_hm(s + b['minutes'])}  {b['text']}",
                          width=self.WIDTH - 20)
            c.tag_bind(f"b{i}", "<Button-1>", lambda e, i=i: self.block_menu(e, i))
        lt = time.localtime()
        now_m = lt.tm_hour * 60 + lt.tm_min
        if self.START <= now_m <= self.END:
            y = self.TOP + (now_m - self.START) / self.ROW * self.ROW_H
            c.create_line(self.LEFT - 4, y, self.LEFT + self.WIDTH, y, fill="#e53935", width=2)

    # ----- 끌어다 놓기
    def start_drag(self, e, d):
        self.drag = d
        self.ghost = tk.Toplevel(self.win)
        self.ghost.overrideredirect(True)
        self.ghost.attributes("-topmost", True)
        tk.Label(self.ghost, text=d[0][:18], font=FONT, bg="#c5b6ff", padx=8, pady=3).pack()
        self.ghost.geometry(f"+{e.x_root + 8}+{e.y_root + 8}")

    def move_drag(self, e):
        if self.ghost:
            self.ghost.geometry(f"+{e.x_root + 8}+{e.y_root + 8}")

    def end_drag(self, e):
        if self.ghost:
            self.ghost.destroy()
            self.ghost = None
        d, self.drag = self.drag, None
        if not d:
            return
        minute = self.slot_at(e.x_root, e.y_root)
        if minute is None:                         # 시간표 밖에 놓음 = 그냥 클릭 -> 골라 두기
            self.picked = None if self.picked == d else d
            self.refresh()
            return
        self.picked = None
        self.put_block(minute, *d)

    def slot_at(self, x_root, y_root):
        c = self.canvas
        x, y = x_root - c.winfo_rootx(), y_root - c.winfo_rooty()
        if not (self.LEFT <= x <= self.LEFT + self.WIDTH and self.TOP <= y < c.winfo_height() - 6):
            return None
        r = int((y - self.TOP) // self.ROW_H)
        return self.START + r * self.ROW

    def on_canvas_click(self, e):
        if self.picked and not self.canvas.find_withtag("current"):
            minute = self.slot_at(e.x_root, e.y_root)
            if minute is not None:
                d, self.picked = self.picked, None
                self.put_block(minute, *d)

    def block_menu(self, e, i):
        b = self.blocks()[i]
        m = tk.Menu(self.win, tearoff=0)
        for mins in (30, 60, 90, 120, 180):
            m.add_radiobutton(label=f"{mins}분", command=lambda mins=mins: self.set_len(i, mins),
                              value=mins, variable=tk.IntVar(value=b["minutes"]))
        m.add_separator()
        m.add_command(label="지금 뽀모도로 시작", command=lambda: self.app.start_block_pomo(b))
        m.add_command(label="삭제", command=lambda: self.remove(i))
        m.tk_popup(e.x_root, e.y_root)
        return "break"

    def set_len(self, i, mins):
        self.blocks()[i]["minutes"] = mins
        self.app.journal.save()
        self.refresh()

    def remove(self, i):
        del self.blocks()[i]
        self.app.journal.save()
        self.app.after_timebox_change()
        self.refresh()


# ================================================================ 5. 습관 ======
class HabitStore:
    """[{id, name, days: [날짜...]}]"""

    def __init__(self):
        data = load_json(HABITS_FILE, [])
        self.items = []
        for d in data if isinstance(data, list) else []:
            if isinstance(d, dict) and isinstance(d.get("name"), str):
                self.items.append({"id": len(self.items) + 1, "name": d["name"][:40],
                                   "days": [x for x in d.get("days", []) if isinstance(x, str)][-400:]})

    def save(self):
        save_json(HABITS_FILE, [{"name": i["name"], "days": i["days"]} for i in self.items])

    def add(self, name):
        self.items.append({"id": max((i["id"] for i in self.items), default=0) + 1,
                           "name": name.strip()[:40], "days": []})
        self.save()

    def delete(self, hid):
        self.items = [i for i in self.items if i["id"] != hid]
        self.save()

    def get(self, hid):
        return next((i for i in self.items if i["id"] == hid), None)

    @staticmethod
    def done_today(it):
        return today_str() in it["days"]

    def toggle_today(self, hid):
        it = self.get(hid)
        if not it:
            return False
        if self.done_today(it):
            it["days"].remove(today_str())
        else:
            it["days"].append(today_str())
        self.save()
        return self.done_today(it)

    @staticmethod
    def streak(it):
        days, n, t = set(it["days"]), 0, time.time()
        if today_str(t) not in days:
            t -= 86400
        while today_str(t) in days:
            n += 1
            t -= 86400
        return n

    def undone_today(self):
        return [i for i in self.items if not self.done_today(i)]


class HabitWindow(Window):
    title = "습관 트래커"

    def build(self):
        w = self.win
        w.minsize(420, 200)
        top = tk.Frame(w, padx=12, pady=10)
        top.pack(fill="x")
        self.entry = tk.Entry(top, font=FONT)
        self.entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.entry.bind("<Return>", lambda e: self.add())
        tk.Button(top, text="습관 추가", font=FONT, command=self.add).pack(side="left", padx=(6, 0))
        self.rows = tk.Frame(w, padx=12, pady=4)
        self.rows.pack(fill="both", expand=True)
        tk.Label(w, text="오늘 했으면 체크! 저녁까지 안 하면 친구가 살짝 알려 줘요. (●: 최근 7일)",
                 font=SMALL, fg="#777777", padx=12, pady=8).pack(anchor="w")
        self.refresh()
        self.entry.focus_set()

    def add(self):
        t = self.entry.get().strip()
        if t:
            self.app.habits.add(t)
            self.entry.delete(0, "end")
            self.refresh()

    def refresh(self):
        if not self.alive():
            return
        for c in self.rows.winfo_children():
            c.destroy()
        hs = self.app.habits
        if not hs.items:
            tk.Label(self.rows, text="예: 운동 30분, 책 10쪽, 영양제", font=FONT, fg="#999999").pack(anchor="w")
        for it in hs.items:
            row = tk.Frame(self.rows, pady=2)
            row.pack(fill="x")
            var = tk.BooleanVar(value=hs.done_today(it))
            tk.Checkbutton(row, text=it["name"], variable=var, font=FONT, anchor="w",
                           command=lambda i=it["id"]: self.app.habit_toggle(i)).pack(side="left")
            tk.Button(row, text="✕", font=SMALL, relief="flat", fg="#999999",
                      command=lambda i=it["id"]: (hs.delete(i), self.refresh())).pack(side="right")
            dots = "".join("●" if today_str(time.time() - k * 86400) in it["days"] else "○"
                           for k in range(6, -1, -1))
            tk.Label(row, text=dots, font=SMALL, fg="#6d5ba8").pack(side="right", padx=6)
            s = hs.streak(it)
            tk.Label(row, text=f"연속 {s}일" if s else "", font=SMALL, fg="#e0533f").pack(side="right")


# ================================================================ 6. 회의 메모 ==
class MeetingPrompt(Window):
    """회의가 시작되면 화면 오른쪽 아래에 '회의 메모를 쓸까요?' (20초 뒤 저절로 닫힘)."""
    title = "회의 메모"
    topmost = True

    def build(self):
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=14, pady=10)
        body.pack()
        tk.Label(body, text=f"{self.app.meeting_label()} — 회의 메모를 쓸까요?", font=FONT).pack(anchor="w")
        row = tk.Frame(body)
        row.pack(anchor="e", pady=(8, 0))
        tk.Button(row, text="메모 열기", font=FONT, command=self.open_notes).pack(side="left", padx=4)
        tk.Button(row, text="괜찮아요", font=FONT, command=self.close).pack(side="left")
        w.after(20000, self.close)

    def open_notes(self):
        self.close()
        self.app.open_window("meeting_notes")


class MeetingNotesWindow(Window):
    title = "회의 메모"
    topmost = True

    def build(self):
        rec = self.app.meeting_rec
        w = self.win
        body = tk.Frame(w, padx=12, pady=10)
        body.pack(fill="both", expand=True)
        tk.Label(body, text="회의 이름", font=FONT).pack(anchor="w")
        self.title_e = tk.Entry(body, font=FONT, width=44)
        self.title_e.insert(0, rec.get("title", ""))
        self.title_e.pack(anchor="w", fill="x")
        tk.Label(body, text="메모 ('- 할 일' 처럼 적은 줄은 끝날 때 후속 할 일 후보가 돼요)",
                 font=SMALL, fg="#777777").pack(anchor="w", pady=(8, 2))
        self.text = tk.Text(body, font=FONT, width=44, height=12, wrap="word")
        self.text.insert("1.0", rec.get("notes", ""))
        self.text.pack(fill="both", expand=True)
        for wdg in (self.title_e, self.text):
            wdg.bind("<KeyRelease>", lambda e: self.save())
        self.text.focus_set()

    def save(self):
        rec = self.app.meeting_rec
        rec["title"] = self.title_e.get().strip() or rec.get("title", "회의")
        rec["notes"] = self.text.get("1.0", "end").strip()

    def close(self):
        if self.alive():
            self.save()
        super().close()


class FollowupWindow(Window):
    """회의가 끝나면: 회의 이름·시간 + 후속 할 일 (할 일 목록에 넣음) -> 일지에 회의 기록."""
    title = "회의 끝 - 후속 할 일"
    topmost = True

    def build(self):
        rec = self.app.meeting_done
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=16, pady=12)
        body.pack()
        tk.Label(body, text=f"회의 수고했어요! ({fmt_minutes(rec.get('minutes', 0))})", font=BOLD).pack(anchor="w")
        tk.Label(body, text="회의 이름", font=FONT).pack(anchor="w", pady=(8, 0))
        self.title_e = tk.Entry(body, font=FONT, width=40)
        self.title_e.insert(0, rec.get("title", "회의"))
        self.title_e.pack(anchor="w")
        tk.Label(body, text="후속 할 일이 있나요? (할 일 목록에 넣어 드려요)", font=FONT).pack(anchor="w", pady=(10, 2))
        cands = [re.sub(r"^\s*(?:[-*•]|\[ \]|할\s*일:?|todo:?)\s*", "", ln, flags=re.I).strip()
                 for ln in rec.get("notes", "").splitlines()
                 if re.match(r"^\s*(?:[-*•]|\[ \]|할\s*일|todo)", ln, re.I)]
        self.entries = []
        for i in range(4):
            e = tk.Entry(body, font=FONT, width=40)
            if i < len(cands):
                e.insert(0, cands[i])
            e.pack(anchor="w", pady=1)
            self.entries.append(e)
        row = tk.Frame(body)
        row.pack(anchor="e", pady=(10, 0))
        tk.Button(row, text="저장", font=FONT, width=8, command=self.submit).pack(side="left", padx=4)
        tk.Button(row, text="후속 할 일 없음", font=FONT, command=self.skip).pack(side="left")
        self.entries[0].focus_set()

    def submit(self):
        items = [e.get().strip() for e in self.entries if e.get().strip()]
        self.app.meeting_followups(self.title_e.get().strip(), items)
        self.close()

    def skip(self):
        self.app.meeting_followups(self.title_e.get().strip(), [])
        self.close()


# ================================================================ 7. 업무 세트 ==
def target_name(target):
    if re.match(r"https?://", target):
        return re.sub(r"^https?://(www\.)?", "", target).split("/")[0]
    return os.path.splitext(os.path.basename(target.rstrip("\\/")))[0] or target


def launch(target):
    """파일·폴더·프로그램·웹 주소 열기. 성공하면 True."""
    try:
        shell.startfile(target)
        return True
    except OSError:
        traceback.print_exc()
        return False


class WorksetWindow(Window):
    title = "출근 세트 (한 번에 열기)"

    def build(self):
        w = self.win
        w.minsize(460, 240)
        top = tk.Frame(w, padx=12, pady=10)
        top.pack(fill="x")
        for text, cmd in (("프로그램/파일", self.add_file), ("폴더", self.add_folder), ("웹 주소", self.add_url)):
            tk.Button(top, text="+ " + text, font=FONT, command=cmd).pack(side="left", padx=(0, 6))
        tk.Button(top, text="지금 모두 열기", font=BOLD, command=self.app.open_workset).pack(side="right")
        self.rows = tk.Frame(w, padx=12, pady=4)
        self.rows.pack(fill="both", expand=True)
        tk.Label(w, text="Ctrl+Alt+W 로 언제든 열 수 있고, 출근하면 친구가 먼저 권해요.", font=SMALL,
                 fg="#777777", padx=12, pady=8).pack(anchor="w")
        self.refresh()

    def items(self):
        return self.app.settings["workset"]

    def add(self, target):
        if target:
            self.items().append({"name": target_name(target), "target": target})
            self.app.save_settings()
            self.refresh()

    def add_file(self):
        self.add(filedialog.askopenfilename(parent=self.win, title="출근 세트에 넣을 프로그램이나 파일"))

    def add_folder(self):
        self.add(filedialog.askdirectory(parent=self.win, title="출근 세트에 넣을 폴더"))

    def add_url(self):
        url = simpledialog.askstring("웹 주소", "주소를 적어 주세요 (예: https://mail.google.com)",
                                     parent=self.win)
        if url:
            url = url.strip()
            self.add(url if re.match(r"https?://", url) else "https://" + url)

    def refresh(self):
        if not self.alive():
            return
        for c in self.rows.winfo_children():
            c.destroy()
        if not self.items():
            tk.Label(self.rows, text="아직 비어 있어요. 위 버튼으로 메일·메신저·업무 폴더를 넣어 보세요.",
                     font=FONT, fg="#999999").pack(anchor="w")
        for i, it in enumerate(self.items()):
            row = tk.Frame(self.rows, pady=2)
            row.pack(fill="x")
            tk.Label(row, text=it["name"], font=BOLD, width=14, anchor="w").pack(side="left")
            tk.Label(row, text=it["target"][:46], font=SMALL, fg="#777777", anchor="w").pack(side="left")
            tk.Button(row, text="✕", font=SMALL, relief="flat", fg="#999999",
                      command=lambda i=i: self.remove(i)).pack(side="right")

    def remove(self, i):
        del self.items()[i]
        self.app.save_settings()
        self.refresh()


# ================================================================ 8. 빠른 실행 ==
CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"


def chosung(s):
    return "".join(CHO[(ord(ch) - 0xAC00) // 588] if "가" <= ch <= "힣" else ch.lower() for ch in s)


class Launcher:
    """시작 메뉴 바로 가기 + 업무 세트 + 많이 쓴 것. counts 는 파일에 저장."""

    def __init__(self):
        data = load_json(LAUNCH_FILE, {})
        self.counts = data.get("counts", {}) if isinstance(data, dict) else {}
        self.index, self.built = [], 0

    def build_index(self, extra=()):
        if time.time() - self.built < 600 and self.index:
            return
        seen, items = set(), []
        roots = [os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"),
                              r"Microsoft\Windows\Start Menu\Programs"),
                 os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs")]
        for root in roots:
            for dirpath, _, files in os.walk(root):
                for f in files:
                    if f.lower().endswith((".lnk", ".url")):
                        name = os.path.splitext(f)[0]
                        low = name.lower()
                        if any(x in low for x in ("uninstall", "제거", "readme", "help", "도움말")):
                            continue
                        if low not in seen:
                            seen.add(low)
                            items.append({"name": name, "target": os.path.join(dirpath, f)})
        for it in extra:
            if it["name"].lower() not in seen:
                seen.add(it["name"].lower())
                items.append(dict(it))
        for it in items:
            it["low"], it["cho"] = it["name"].lower(), chosung(it["name"])
        self.index, self.built = items, time.time()

    def search(self, q, n=10, commands=()):
        q = q.strip().lower()
        out = []
        pool = list(commands) + list(self.index)
        for idx, it in enumerate(pool):
            used = self.counts.get(it["target"], 0)
            low = it.get("low") or it["name"].lower()
            cho = it.get("cho") or chosung(it["name"])
            tags = (it.get("tags") or "").lower()
            if not q:
                if used:
                    out.append((0, -used, it["name"], it))
                elif it.get("pinned"):
                    out.append((1, idx, it["name"], it))
                continue
            if low.startswith(q):
                score = 0
            elif q in low:
                score = 1
            elif tags and q in tags:
                score = 2
            elif all("ㄱ" <= ch <= "ㅎ" for ch in q) and (q in cho or (tags and q in chosung(tags))):
                score = 3
            else:
                continue
            out.append((0, score * 1000 - used, it["name"], it))
        return [it for *_, it in sorted(out, key=lambda x: (x[0], x[1], x[2]))[:n]]

    def run(self, it):
        self.counts[it["target"]] = self.counts.get(it["target"], 0) + 1
        save_json(LAUNCH_FILE, {"counts": self.counts})
        if callable(it.get("action")):
            it["action"]()
            return True
        return launch(it["target"])


def app_commands(app):
    """커맨드 팔레트에 함께 노출할 앱 내부 기능 목록."""
    raw = [
        ("⚡ 슈퍼 비서와 대화", "cmd:chat", "채팅 질문 비서 ai chat", True, app.open_super_chat),
        ("⚡ 집중 시작 / 일시정지 (뽀모도로)", "cmd:pomo", "뽀모도로 타이머 집중 focus", True,
         lambda: app.on_hotkey("P")),
        ("⚡ 할 일 목록", "cmd:todo", "투두 todo 할일", True, lambda: app.open_window("todo")),
        ("⚡ 빠른 메모", "cmd:memo", "메모 적기 memo", True, lambda: app.open_window("memo")),
        ("⚡ 바탕화면 포스트잇 — 새 메모", "cmd:sticky_new", "포스트잇 스티커 메모 바탕화면 sticky", True,
         lambda: hasattr(app, "sticky_new_memo") and app.sticky_new_memo()),
        ("⚡ 바탕화면 포스트잇 — 오늘 할 일", "cmd:sticky_todo", "포스트잇 할일 투두 바탕화면 sticky", False,
         lambda: hasattr(app, "sticky_open_todo") and app.sticky_open_todo()),
        ("⚡ 바탕화면 포스트잇 — 메모 모음", "cmd:sticky_memos", "포스트잇 메모 모음 목록 바탕화면 sticky", False,
         lambda: hasattr(app, "sticky_open_memos") and app.sticky_open_memos()),
        ("⚡ 바탕화면 포스트잇 보이기 / 숨기기", "cmd:sticky_toggle", "포스트잇 숨기기 토글 sticky", False,
         lambda: hasattr(app, "sticky_toggle_all") and app.sticky_toggle_all()),
        ("⚡ 영역 선택 캡처", "cmd:capture", "스크린샷 ocr pdf 캡쳐", True, app.start_capture),
        ("⚡ 통합 설정", "cmd:settings", "옵션 테마 다크모드 투명도 settings", True,
         lambda: app.open_window("settings")),
        ("⚡ 메모 목록", "cmd:memos", "메모 찾기 검색", False, lambda: app.open_window("memos")),
        ("⚡ 새 알림 추가", "cmd:reminder", "리마인더 알람", False, app.open_reminder_form),
        ("⚡ 오늘 일정 (타임박싱)", "cmd:timebox", "시간표 스케줄", False, lambda: app.open_window("timebox")),
        ("⚡ 습관 체크", "cmd:habits", "습관 habit", False, lambda: app.open_window("habits")),
        ("⚡ 집중 통계", "cmd:stats", "리포트 그래프 통계", False, lambda: app.open_window("stats")),
        ("⚡ 전체 화면 캡처", "cmd:capture_full", "전체 캡처 스크린샷", False,
         lambda: app.start_capture(full=True)),
        ("⚡ 캡처 목록 · PDF · OCR", "cmd:captures", "텍스트 추출 ocr pdf", False,
         lambda: app.open_window("captures")),
        ("⚡ 클립보드 기록", "cmd:clip", "복사 스니펫", False, lambda: app.open_window("clip")),
        ("⚡ 출근 세트 열기", "cmd:workset", "업무 시작 workset", False, app.open_workset),
        ("⚡ 그림 도움말 (쉬운 사용법)", "cmd:help", "도움말 가이드 그림 사용법 help", False,
         lambda: app.open_window("help")),
        ("🔑 라이선스 정보 · 정품 등록", "cmd:license", "라이선스 정품 키 등록 체험 기기코드 license key", False,
         lambda: hasattr(app, "open_license_window") and app.open_license_window()),
        ("⚡ 단축키 한눈에 보기", "cmd:shortcuts", "도움말 키보드 치트시트", False,
         lambda: app.open_window("shortcuts")),
        ("⚡ 단축키 지정 (커스터마이징)", "cmd:hotkeys", "단축키 변경 설정 키바인딩 hotkey", False,
         lambda: app.open_window("hotkeys")),
        ("⚡ 펫 보이기 / 숨기기", "cmd:visible", "숨김 토글 hide", False, app.toggle_visible),
        ("⚡ 펫 멈추기 / 다시 움직이기 (얼음)", "cmd:freeze", "얼음 정지 freeze", False, app.toggle_freeze),
        ("⚡ 테마 전환 (라이트 / 다크 / 자동)", "cmd:theme", "다크모드 밝게 어둡게 theme", False,
         app.cycle_theme),
        ("⚡ 기록 백업 · 복원", "cmd:backup", "백업 복구 backup", False, lambda: app.open_window("backup")),
        ("⚡ 프로그램 · 쉘 명령 등록", "cmd:programs", "실행 bash powershell", False,
         lambda: app.open_window("programs")),
        ("⚡ 명언 · 영어 · 책 관리", "cmd:phrases", "문장 글귀", False, lambda: app.open_window("phrases")),
        ("⚡ 다운로드 폴더 정리", "cmd:downloads", "정리 휴지통", False, lambda: app.open_window("downloads")),
        ("⚡ 오늘의 계획 / 회고 / 일지", "cmd:journal", "계획 회고 일지", False,
         lambda: app.open_window("journal")),
    ]
    for gid, label in app.group_choices():
        raw.append((f"🐾 캐릭터 그룹: {label}", f"cmd:group:{gid}", f"캐릭터 그룹 전환 {label}", False,
                    lambda g=gid: app.set_group(g)))
    return [{"name": n, "target": t, "tags": tags, "pinned": pin, "action": fn,
             "low": n.lower(), "cho": chosung(n)} for n, t, tags, pin, fn in raw]


class LauncherWindow(Window):
    title = "빠른 실행 · 명령 팔레트"
    topmost = True

    def build(self):
        w = self.win
        w.resizable(False, False)
        self.app.launcher.build_index(self.app.settings["workset"])
        self.commands = app_commands(self.app)
        body = tk.Frame(w, padx=12, pady=10)
        body.pack()
        self.q = tk.StringVar()
        e = tk.Entry(body, textvariable=self.q, font=("Malgun Gothic", 13), width=38)
        e.pack(fill="x", ipady=4)
        self.box = tk.Listbox(body, font=FONT, height=10, activestyle="none")
        self.box.pack(fill="x", pady=(6, 0))
        tk.Label(body, text="프로그램·앱 명령·초성(ㅋㅊ, ㅅㅈ) 검색 · ↑↓ 이동 · Enter 실행 · Esc 닫기",
                 font=SMALL, fg="#777777").pack(anchor="w", pady=(5, 0))
        self.q.trace_add("write", lambda *_: self.update())
        e.bind("<Down>", lambda ev: self.move(1))
        e.bind("<Up>", lambda ev: self.move(-1))
        e.bind("<Return>", lambda ev: self.run())
        self.box.bind("<Double-Button-1>", lambda ev: self.run())
        self.results = []
        self.update()
        e.focus_set()

    def update(self):
        self.results = self.app.launcher.search(self.q.get(), n=10, commands=self.commands)
        self.box.delete(0, "end")
        for it in self.results:
            self.box.insert("end", "  " + it["name"])
        if self.results:
            self.box.selection_set(0)

    def move(self, d):
        if not self.results:
            return "break"
        cur = (self.box.curselection() or (0,))[0]
        nxt = max(0, min(len(self.results) - 1, cur + d))
        self.box.selection_clear(0, "end")
        self.box.selection_set(nxt)
        self.box.see(nxt)
        return "break"

    def run(self):
        if not self.results:
            return
        it = self.results[(self.box.curselection() or (0,))[0]]
        self.close()
        self.app.launcher.run(it)


# ================================================================ 9. 클립보드 ==
user32.GetClipboardSequenceNumber.restype = wt.DWORD
user32.RegisterClipboardFormatW.argtypes = [wt.LPCWSTR]
user32.GetClipboardOwner.restype = wt.HWND
PASSWORD_APPS = ("keepass", "keepassxc", "1password", "bitwarden", "lastpass", "dashlane", "nordpass",
                 "roboform", "enpass", "proton pass")
_EXCLUDE_FORMATS = [user32.RegisterClipboardFormatW(n) for n in
                    ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore",
                     "CanIncludeInClipboardHistory")]


def _luhn(digits):
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        alt = not alt
    return total % 10 == 0


def looks_sensitive(text):
    """비밀번호·카드번호·주민번호·API 키·개인 키처럼 보이면 True (저장하지 않음)."""
    s = text.strip()
    if not s:
        return True
    digits = re.sub(r"[ -]", "", s)
    if re.fullmatch(r"\d{13,19}", digits) and _luhn(digits):
        return True                                               # 카드 번호
    if re.search(r"(?<!\d)\d{6}-?[1-4]\d{6}(?!\d)", s):
        return True                                               # 주민등록번호
    if "PRIVATE KEY" in s or re.search(r"\b(sk|pk|rk)[-_][A-Za-z0-9]{16,}", s) \
            or re.search(r"\b(ghp|gho|ghs|xox[abps])[-_A-Za-z0-9]{10,}", s) or re.search(r"\bAKIA[0-9A-Z]{16}\b", s):
        return True                                               # API 키 / 토큰
    if re.fullmatch(r"[A-Za-z0-9+/=_-]{32,}", s):
        return True                                               # 긴 토큰
    if re.fullmatch(r"\S{8,64}", s):                              # 공백 없는 짧은 글: 비밀번호처럼 생겼나
        kinds = sum(bool(re.search(p, s)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
        if kinds >= 3 and not re.match(r"https?://", s) and "@" not in s[1:-1]:
            return True
    return False


def _history_forbidden():
    """복사한 프로그램이 'CanIncludeInClipboardHistory = 0' 으로 기록하지 말라고 표시했나."""
    f = _EXCLUDE_FORMATS[2]
    if not f or not user32.IsClipboardFormatAvailable(f) or not user32.OpenClipboard(None):
        return False
    try:
        h = user32.GetClipboardData(f)
        if not h:
            return False
        p = kernel32.GlobalLock(h)
        if not p:
            return False
        try:
            return ctypes.c_uint32.from_address(p).value == 0
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


user32.GetClipboardData.restype = ctypes.c_void_p
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
SNIPPETS_FILE = os.path.join(prod.DATA_DIR, "snippets.json")
MAX_SNIPPETS = 30


class Clipboard:
    """최근 복사한 글 20개 (메모리에만 보관) + 고정한 글(스니펫, snippets.json 에 저장).
    멈춤: paused_until 까지는 아무것도 기록하지 않음."""

    def __init__(self, app):
        self.app, self.items, self.seq = app, [], user32.GetClipboardSequenceNumber()
        self.paused_until = 0.0
        data = load_json(SNIPPETS_FILE, [])
        self.snippets = [s for s in data if isinstance(s, dict) and isinstance(s.get("text"), str)][:MAX_SNIPPETS] \
            if isinstance(data, list) else []

    def paused(self):
        return time.time() < self.paused_until

    def pause(self, minutes=10):
        self.paused_until = time.time() + minutes * 60 if minutes else 0.0
        self.seq = user32.GetClipboardSequenceNumber()       # 멈춘 동안 복사한 건 나중에도 안 남김

    def pin(self, text):
        """(성공, 이유)"""
        text = text.strip("\n")
        if not text.strip():
            return False, "빈 글은 고정할 수 없어요"
        if looks_sensitive(text):
            return False, "비밀번호·카드번호처럼 보이는 글은 고정하지 않아요 (디스크에 저장되니까요)"
        if any(s["text"] == text for s in self.snippets):
            return False, "이미 고정된 글이에요"
        if len(self.snippets) >= MAX_SNIPPETS:
            return False, f"고정은 {MAX_SNIPPETS}개까지예요"
        self.snippets.insert(0, {"text": text[:5000], "time": time.time()})
        self.save()
        return True, "고정했어요"

    def unpin(self, text):
        self.snippets = [s for s in self.snippets if s["text"] != text]
        self.save()

    def save(self):
        save_json(SNIPPETS_FILE, self.snippets)

    def poll(self):
        seq = user32.GetClipboardSequenceNumber()
        if seq == self.seq:
            return
        self.seq = seq
        if self.paused():
            return
        if any(f and user32.IsClipboardFormatAvailable(f) for f in _EXCLUDE_FORMATS[:2]) or _history_forbidden():
            return                                                # 비밀번호 관리자 등이 '기록 말라'고 표시
        owner = user32.GetClipboardOwner()
        if owner:
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(owner, ctypes.byref(pid))
            name = (prod.process_name(pid.value) or "").lower()
            if any(p in name for p in PASSWORD_APPS):
                return
        try:
            text = self.app.root.clipboard_get()
        except tk.TclError:
            return                                                # 글자가 아님 (그림 등)
        if not isinstance(text, str) or len(text) > 5000 or looks_sensitive(text):
            return
        self.items = [i for i in self.items if i["text"] != text]
        self.items.insert(0, {"text": text, "time": time.time()})
        del self.items[20:]

    def clear(self):
        self.items = []


class ClipWindow(Window):
    """Ctrl+Alt+V: 골라서 원래 창에 다시 붙여 넣기 (Shift+Enter 는 복사만)."""
    title = "클립보드 기록"
    topmost = True

    def build(self):
        self.prev = user32.GetForegroundWindow()          # 붙여 넣을 원래 창
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=10, pady=10)
        body.pack()
        self.status = tk.Label(body, font=SMALL, fg="#b05000", anchor="w")
        self.status.pack(fill="x")
        self.box = tk.Listbox(body, font=FONT, width=56, height=12, activestyle="none")
        self.box.pack()
        self.fill()
        row = tk.Frame(body)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text="Enter 붙여 넣기 · Shift+Enter 복사만 · Esc 닫기", font=SMALL,
                 fg="#777777").pack(side="left")
        tk.Button(row, text="기록 지우기", font=SMALL,
                  command=lambda: (self.app.clip.clear(), self.fill())).pack(side="right")
        self.pause_btn = tk.Button(row, font=SMALL, command=self.toggle_pause)
        self.pause_btn.pack(side="right", padx=4)
        self.pin_btn = tk.Button(row, text="고정", font=SMALL, command=self.toggle_pin)
        self.pin_btn.pack(side="right")
        self.box.bind("<<ListboxSelect>>", lambda e: self.update_buttons())
        self.update_buttons()
        self.box.bind("<Return>", self.pick)
        self.box.bind("<Double-Button-1>", self.pick)
        self.box.focus_set()

    def rows(self):
        """목록 순서대로 (글, 고정인가)"""
        c = self.app.clip
        return [(s["text"], True) for s in c.snippets] + [(i["text"], False) for i in c.items] if c else []

    def fill(self, keep=0):
        self.box.delete(0, "end")
        c = self.app.clip
        for s in c.snippets:
            one = " ".join(s["text"].split())
            self.box.insert("end", f" 📌  {one[:62] + ('…' if len(one) > 62 else '')}")
            self.box.itemconfig("end", fg="#8a4b00")
        for it in c.items:
            one = " ".join(it["text"].split())
            self.box.insert("end", f" {time.strftime('%H:%M', time.localtime(it['time']))}  "
                                   f"{one[:60] + ('…' if len(one) > 60 else '')}")
        if self.rows():
            self.box.selection_set(min(keep, len(self.rows()) - 1))
        else:
            self.box.insert("end", "  아직 기록이 없어요" if self.app.settings["clip_on"]
                            else "  클립보드 기록이 꺼져 있어요 (트레이 → 설정에서 켜기)")
        if c.paused():
            self.status.config(text=f"기록을 멈췄어요 ({time.strftime('%H:%M', time.localtime(c.paused_until))}까지). "
                                    "이 동안 복사한 글은 남지 않아요.")
        else:
            self.status.config(text="")

    def selected(self):
        rows = self.rows()
        if not rows:
            return None
        i = (self.box.curselection() or (0,))[0]
        return rows[i] if i < len(rows) else None

    def update_buttons(self):
        sel = self.selected()
        self.pin_btn.config(text="고정 풀기" if sel and sel[1] else "고정", state="normal" if sel else "disabled")
        self.pause_btn.config(text="기록 다시 시작" if self.app.clip.paused() else "10분 멈춤")

    def toggle_pin(self):
        sel = self.selected()
        if not sel:
            return
        i = (self.box.curselection() or (0,))[0]
        if sel[1]:
            self.app.clip.unpin(sel[0])
        else:
            ok, why = self.app.clip.pin(sel[0])
            if not ok:
                messagebox.showinfo(self.title, why, parent=self.win)
                return
            i = 0
        self.fill(i)
        self.update_buttons()

    def toggle_pause(self):
        c = self.app.clip
        c.pause(0 if c.paused() else 10)
        self.fill()
        self.update_buttons()

    def pick(self, e=None):
        sel = self.selected()
        if not sel:
            return
        it = {"text": sel[0]}
        root = self.app.root
        root.clipboard_clear()
        root.clipboard_append(it["text"])
        root.update()
        paste = not (e is not None and getattr(e, "state", 0) & 0x1)
        prev = self.prev
        self.close()
        if paste and prev:
            user32.SetForegroundWindow(prev)
            root.after(150, self.send_ctrl_v)

    @staticmethod
    def send_ctrl_v():
        ke = user32.keybd_event
        ke(0x11, 0, 0, 0)
        ke(0x56, 0, 0, 0)
        ke(0x56, 0, 2, 0)
        ke(0x11, 0, 2, 0)


# ================================================================ 10. 다운로드 ==
class GUID(ctypes.Structure):
    _fields_ = [("a", wt.DWORD), ("b", wt.WORD), ("c", wt.WORD), ("d", ctypes.c_ubyte * 8)]


def downloads_dir():
    try:
        g = GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E,
                                                                    0x46, 0x7B))
        p = ctypes.c_wchar_p()
        if shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
            path = p.value
            ctypes.windll.ole32.CoTaskMemFree(p)
            return path
    except Exception:
        traceback.print_exc()
    return os.path.join(os.path.expanduser("~"), "Downloads")


def scan_downloads(path=None, old_days=30, limit_sec=3.0):
    """(전체 크기 바이트, 맨 위 항목 수, 오래된 파일 [(경로, 크기, 수정 시각)] 큰 순)."""
    path = path or downloads_dir()
    total, count, old, t0 = 0, 0, [], time.time()
    try:
        entries = list(os.scandir(path))
    except OSError:
        return 0, 0, []
    count = len(entries)
    cutoff = time.time() - old_days * 86400
    for e in entries:
        try:
            if e.is_file(follow_symlinks=False):
                st = e.stat()
                total += st.st_size
                if st.st_mtime < cutoff:
                    old.append((e.path, st.st_size, st.st_mtime))
            elif e.is_dir(follow_symlinks=False) and time.time() - t0 < limit_sec:
                for dp, _, files in os.walk(e.path):
                    for f in files:
                        try:
                            total += os.path.getsize(os.path.join(dp, f))
                        except OSError:
                            pass
                    if time.time() - t0 > limit_sec:
                        break
        except OSError:
            continue
    old.sort(key=lambda x: -x[1])
    return total, count, old[:300]


class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wt.HWND), ("wFunc", wt.UINT), ("pFrom", wt.LPCWSTR), ("pTo", wt.LPCWSTR),
                ("fFlags", wt.WORD), ("fAnyOperationsAborted", wt.BOOL), ("hNameMappings", wt.LPVOID),
                ("lpszProgressTitle", wt.LPCWSTR)]


def to_recycle_bin(paths):
    """휴지통으로 보냄 (되살릴 수 있음). 성공하면 True."""
    if not paths:
        return True
    op = SHFILEOPSTRUCTW()
    op.wFunc = 3                                               # FO_DELETE
    op.pFrom = "\0".join(paths) + "\0\0"
    op.fFlags = 0x40 | 0x10 | 0x4 | 0x400                     # 휴지통 사용, 확인 창·진행 창·오류 창 없음
    return shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.fAnyOperationsAborted


def fmt_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f}{unit}" if unit in ("MB", "GB") else f"{n:.0f}{unit}"
        n /= 1024


class DownloadsWindow(Window):
    title = "다운로드 폴더 정리"

    def build(self):
        w = self.win
        w.minsize(560, 380)
        self.path = downloads_dir()
        total, count, old = scan_downloads(self.path)
        self.old = old
        body = tk.Frame(w, padx=12, pady=10)
        body.pack(fill="both", expand=True)
        tk.Label(body, text=f"{self.path}\n전체 {fmt_size(total)} · 항목 {count}개 · "
                            f"30일 넘은 파일 {len(old)}개 ({fmt_size(sum(s for _, s, _ in old))})",
                 font=FONT, justify="left").pack(anchor="w")
        tk.Label(body, text="지울 파일을 고르세요 (큰 순서). 휴지통으로 가니까 되살릴 수 있어요.",
                 font=SMALL, fg="#777777").pack(anchor="w", pady=(6, 2))
        box = tk.Frame(body)
        box.pack(fill="both", expand=True)
        canvas = tk.Canvas(box, highlightthickness=0, height=240)
        sb = tk.Scrollbar(box, orient="vertical", command=canvas.yview)
        rows = tk.Frame(canvas)
        rows.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=rows, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.vars = []
        for p, size, mtime in old:
            v = tk.BooleanVar(value=False)
            self.vars.append(v)
            tk.Checkbutton(rows, variable=v, font=SMALL, anchor="w",
                           text=f"{fmt_size(size):>8}   {time.strftime('%Y-%m-%d', time.localtime(mtime))}   "
                                f"{os.path.basename(p)[:50]}").pack(anchor="w")
        if not old:
            tk.Label(rows, text="30일 넘은 파일이 없어요. 깔끔해요!", font=FONT, fg="#888888").pack(anchor="w")
        row = tk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        tk.Button(row, text="폴더 열기", font=FONT, command=lambda: launch(self.path)).pack(side="left")
        tk.Button(row, text="선택한 파일 휴지통으로", font=FONT, command=self.trash).pack(side="right")

    def trash(self):
        picked = [(p, s) for (p, s, _), v in zip(self.old, self.vars) if v.get()]
        if not picked:
            messagebox.showinfo("다운로드 정리", "고른 파일이 없어요.", parent=self.win)
            return
        size = sum(s for _, s in picked)
        if not messagebox.askyesno("다운로드 정리",
                                   f"{len(picked)}개 파일 ({fmt_size(size)})을 휴지통으로 옮길까요?\n"
                                   "휴지통에서 되살릴 수 있어요.", parent=self.win):
            return
        ok = to_recycle_bin([p for p, _ in picked])
        self.close()
        self.app.downloads_cleaned(len(picked), size, ok)


# ================================================================ 11. 백업 ==
class BackupWindow(Window):
    """기록 백업 목록: 지금 백업 / 골라서 되살리기 / 폴더 열기."""
    title = "기록 백업 · 복원"

    def build(self):
        import backup
        self.backup = backup
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=12, pady=10)
        body.pack()
        tk.Label(body, text="할 일·메모·통계·펫·설정 같은 기록 파일을 백업해요. 하루 한 번 자동으로 만들어요 (최근 7개).",
                 font=SMALL, fg="#555555", wraplength=460, justify="left").pack(anchor="w", pady=(0, 6))
        self.box = tk.Listbox(body, font=FONT, width=54, height=10, activestyle="none")
        self.box.pack()
        self.box.bind("<Double-Button-1>", lambda e: self.restore())
        row = tk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        tk.Button(row, text="지금 백업", font=FONT, command=self.make).pack(side="left")
        tk.Button(row, text="폴더 열기", font=FONT, command=self.open_folder).pack(side="left", padx=6)
        tk.Button(row, text="골라서 되살리기", font=FONT, command=self.restore).pack(side="right")
        self.refresh()

    def refresh(self):
        self.items = self.backup.list_backups()
        self.box.delete(0, "end")
        for b in self.items:
            self.box.insert("end", " " + self.backup.fmt_backup(b))
        if self.items:
            self.box.selection_set(0)
        else:
            self.box.insert("end", "  아직 백업이 없어요")

    def make(self):
        try:
            p = self.backup.make_backup("manual")
        except OSError as e:
            messagebox.showerror(self.title, f"백업하지 못했어요: {e}", parent=self.win)
            return
        self.refresh()
        if not p:
            messagebox.showinfo(self.title, "백업할 기록이 아직 없어요.", parent=self.win)

    def open_folder(self):
        os.makedirs(self.backup.BACKUP_DIR, exist_ok=True)
        launch(self.backup.BACKUP_DIR)

    def restore(self):
        if not self.items:
            return
        b = self.items[(self.box.curselection() or (0,))[0]]
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(b["time"]))
        if not messagebox.askyesno(self.title, f"{when} 백업으로 되살릴까요?\n\n"
                                   "지금 기록은 '복원 전' 백업으로 먼저 남겨 두고, 앱이 다시 시작돼요.",
                                   parent=self.win):
            return
        try:
            self.backup.restore(b["path"])
        except (OSError, ValueError, KeyError) as e:
            messagebox.showerror(self.title, f"되살리지 못했어요 (기록은 그대로예요): {e}", parent=self.win)
            return
        self.close()
        self.app.restart()
