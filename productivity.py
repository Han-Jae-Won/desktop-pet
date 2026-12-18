"""
데스크톱 펫 생산성 기능 모음 (pet.pyw 에서 불러 씀).

- 시간 해석: '오후 3시', '30분 후', '내일 9시' -> 시각
- 반복 규칙: 매일 / 평일 / 주말 / 매주 / 요일 선택
- 통계: 하루별 뽀모도로·집중·자리에 있던 시간·할 일·딴짓·앱 사용 시간
- 앱 사용 시간: 맨 앞 창의 프로그램 이름 (창 제목은 저장하지 않음)
- 전역 단축키: Ctrl+Alt+P/R/H/L/S/M
- 창: 할 일 목록, 집중 통계, 할 일 알림 추가, 생산성 설정, 빠른 메모, 메모 목록,
      오늘 계획, 오늘 회고, 일지
- 회의 감지: 카메라·마이크를 쓰는 앱 (Windows 사용 기록 레지스트리)
- 집중 배경음: 빗소리·백색소음·갈색소음 (직접 만들어 저장)
- 주간 리포트(HTML) / 통계 CSV
모든 기록은 이 PC 안(%LOCALAPPDATA%\\DesktopPets)에만 저장됨.
"""
import array
import csv
import ctypes
import json
import math
import os
import random
import re
import threading
import time
import uuid
import tkinter as tk
import traceback
import wave
import winreg
from ctypes import wintypes as wt

DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "DesktopPets")
TODOS_FILE = os.path.join(DATA_DIR, "todos.json")
STATS_FILE = os.path.join(DATA_DIR, "stats.json")
MEMOS_FILE = os.path.join(DATA_DIR, "memos.json")
JOURNAL_FILE = os.path.join(DATA_DIR, "journal.json")
REPORTS_DIR = os.path.join(DATA_DIR, "reports")
SOUNDS_DIR = os.path.join(DATA_DIR, "sounds")
DAY_NAMES = "월화수목금토일"
FONT, SMALL, BOLD = ("Malgun Gothic", 10), ("Malgun Gothic", 9), ("Malgun Gothic", 10, "bold")


def load_json(path, default):
    """깨진 파일이면 가장 최근 백업에서 되살려 읽음 (backup.recover)."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return default
    except ValueError:
        import backup
        data = backup.recover(path)
        return default if data is None else data


def save_json(path, data):
    """임시 파일에 다 쓰고 디스크에 내린 뒤 바꿔치기 (쓰다가 꺼져도 원래 파일은 그대로)."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        return True
    except OSError:
        traceback.print_exc()
        return False


def today_str(t=None):
    return time.strftime("%Y-%m-%d", time.localtime(t))


def fmt_minutes(m):
    m = int(round(m))
    if m < 60:
        return f"{m}분"
    return f"{m // 60}시간" + (f" {m % 60}분" if m % 60 else "")


# ---------------------------------------------------------------- 시간 -----
def parse_when(text, now=None):
    """'15:30', '오후 3시', '3시 반', '30분 후', '1시간 20분 후', '내일 9시' -> 시각(epoch).
    알아볼 수 없으면 None. 오전/오후가 없는 1~12시는 가장 가까운 앞으로의 시각."""
    now = time.time() if now is None else now
    s = " ".join(text.split())
    if not s:
        return None
    days = 0
    m = re.fullmatch(r"(내일|모레)\s*(.*)", s)
    if m:
        days, s = (1 if m.group(1) == "내일" else 2), m.group(2)
    # 몇 분 / 몇 시간 뒤
    m = re.fullmatch(r"(?:(\d+)\s*시간)?\s*(?:(\d+)\s*분)?\s*(?:후|뒤|있다가)?", s)
    if m and (m.group(1) or m.group(2)) and not days:
        sec = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60
        return now + sec if sec > 0 else None
    # 시각
    m = re.fullmatch(r"(오전|오후|아침|저녁|밤|낮|새벽)?\s*(\d{1,2})\s*"
                     r"(?::\s*(\d{1,2})|시\s*(?:(\d{1,2})\s*분?|(반))?)\s*(?:에)?", s)
    if not m:
        return None
    ampm, h = m.group(1), int(m.group(2))
    mi = 30 if m.group(5) else int(m.group(3) or m.group(4) or 0)
    if h > 23 or mi > 59:
        return None
    if ampm in ("오후", "저녁", "밤") and h < 12:
        h += 12
    elif ampm in ("오전", "아침", "새벽") and h == 12:
        h = 0
    elif ampm == "낮" and h < 7:
        h += 12
    if ampm or h == 0 or h >= 13:
        hours = [h % 24]
    else:
        # 오전/오후가 없으면 가까운 쪽. 단 새벽(0~6시)은 '새벽'이라고 해야만 그렇게 봄
        hours = sorted(x for x in {h % 24, (h + 12) % 24} if x >= 7)
    lt = time.localtime(now)
    best = None
    for d in ((days,) if days else (0, 1)):
        for hh in hours:
            t = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + d, hh, mi, 0, 0, 0, -1))
            if t > now and (best is None or t < best):
                best = t
        if best:
            return best
    return best


def fmt_when(t, now=None):
    """'오후 3:30' / '내일 오전 9:00' / '11/28(토) 오후 3:00'"""
    now = time.time() if now is None else now
    lt, ln = time.localtime(t), time.localtime(now)
    ampm = "오전" if lt.tm_hour < 12 else "오후"
    hm = f"{ampm} {(lt.tm_hour % 12) or 12}:{lt.tm_min:02d}"
    day = round((time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
                 - time.mktime((ln.tm_year, ln.tm_mon, ln.tm_mday, 0, 0, 0, 0, 0, -1))) / 86400)
    if day == 0:
        return hm
    if day == 1:
        return "내일 " + hm
    return f"{lt.tm_mon}/{lt.tm_mday}({DAY_NAMES[lt.tm_wday]}) " + hm


def time_today(hhmm, now=None):
    """'18:00' -> 오늘 그 시각(epoch). 형식이 틀리면 None."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", hhmm or "")
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    lt = time.localtime(time.time() if now is None else now)
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, int(m.group(1)), int(m.group(2)),
                        0, 0, 0, -1))


# ---------------------------------------------------------------- 반복 -----
REPEAT_CHOICES = [("none", "반복 안 함"), ("daily", "매일"), ("weekdays", "평일만 (월~금)"),
                  ("weekends", "주말만 (토·일)"), ("weekly", "매주 같은 요일"),
                  ("days", "요일 직접 고르기"), ("interval", "몇 분마다")]


def is_repeating(rep):
    return (rep or {}).get("type", "none") != "none"


def repeat_days(rep):
    """반복하는 요일 집합(0=월). 반복 안 하면 None."""
    kind = (rep or {}).get("type", "none")
    if kind == "daily":
        return set(range(7))
    if kind == "weekdays":
        return {0, 1, 2, 3, 4}
    if kind == "weekends":
        return {5, 6}
    if kind in ("weekly", "days"):
        return set(rep.get("days") or []) or None
    return None


def add_day(t):
    lt = time.localtime(t)
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + 1, lt.tm_hour, lt.tm_min,
                        lt.tm_sec, 0, 0, -1))


def align_to_repeat(t, rep):
    """처음 시각이 반복 요일이 아니면 다음 반복 요일로 미룸 (예: 평일만인데 토요일)."""
    days = repeat_days(rep)
    if days:
        for _ in range(8):
            if time.localtime(t).tm_wday in days:
                break
            t = add_day(t)
    return t


def next_occurrence(t, rep, now):
    """반복 알림의 다음 시각 (now 이후, 반복 요일 중 / 간격 반복이면 n분 뒤)."""
    if (rep or {}).get("type") == "interval":
        step = max(1, int(rep.get("minutes", 60))) * 60
        while t <= now:
            t += step
        return t
    days = repeat_days(rep) or set(range(7))
    for _ in range(400):
        t = add_day(t)
        if t > now and time.localtime(t).tm_wday in days:
            return t
    return t


def repeat_label(rep):
    kind = (rep or {}).get("type", "none")
    if kind == "none":
        return ""
    if kind == "interval":
        return f"{rep.get('minutes', 60)}분마다" + (", 회의 땐 미룸" if rep.get("skip_meeting") else "")
    if kind in ("weekly", "days"):
        days = sorted(rep.get("days") or [])
        names = "·".join(DAY_NAMES[d] for d in days)
        return f"매주 {names}" if kind == "weekly" else names
    return {"daily": "매일", "weekdays": "평일", "weekends": "주말"}[kind]


# ---------------------------------------------------------------- 통계 -----
class Stats:
    """하루별 기록. {날짜: {pomo, focus_min, active_min, todos_done, distract, apps:{이름: 초}}}"""
    KEYS = ("pomo", "focus_min", "active_min", "todos_done", "distract", "battles", "meeting_min", "water", "stretch")

    def __init__(self):
        data = load_json(STATS_FILE, {})
        self.data = data if isinstance(data, dict) else {}
        self.dirty = False

    def day(self, date=None):
        date = date or today_str()
        d = self.data.setdefault(date, {})
        for k in self.KEYS:
            d.setdefault(k, 0)
        for k in ("apps", "tasks", "hours"):     # tasks: 할 일별 집중 초, hours: 시간대별 집중 초
            if not isinstance(d.get(k), dict):
                d[k] = {}
        return d

    # ----- 출퇴근 (그날 처음·마지막으로 PC를 쓴 시각)
    def mark_present(self, now, idle):
        d = self.day(today_str(now))
        if not d.get("start"):
            d["start"] = now - idle
            self.dirty = True
            return True                          # 오늘 첫 출근
        d["end"] = now
        self.dirty = True
        return False

    @staticmethod
    def work_minutes(d):
        if d.get("start") and d.get("end") and d["end"] > d["start"]:
            return (d["end"] - d["start"]) / 60
        return 0

    def week_work_minutes(self, t=None):
        return sum(self.work_minutes(d) for _, _, d in self.week_days(t))

    # ----- 시간대별 집중 (히트맵)
    def add_focus_second(self, now):
        hours = self.day(today_str(now))["hours"]
        h = str(time.localtime(now).tm_hour)
        hours[h] = hours.get(h, 0) + 1
        self.dirty = True

    def heat(self, weeks=4):
        """요일(0=월) x 시간(0~23) 평균 집중 분. 반환: (7x24 표, 날짜 수)."""
        sums = [[0.0] * 24 for _ in range(7)]
        counts = [0] * 7
        now = time.time()
        for i in range(weeks * 7):
            t = now - i * 86400
            d = self.data.get(today_str(t))
            wd = time.localtime(t).tm_wday
            counts[wd] += 1
            if d and isinstance(d.get("hours"), dict):
                for h, sec in d["hours"].items():
                    sums[wd][int(h)] += sec / 60
        return [[sums[w][h] / max(1, counts[w]) for h in range(24)] for w in range(7)], weeks

    def best_slots(self, n=3, min_total=50):
        """집중이 잘 된 (요일, 시) 상위 n개. 4주 합계가 min_total 분 이상인 칸만."""
        table, weeks = self.heat()
        slots = [(table[w][h] * weeks, w, h) for w in range(7) for h in range(24)]
        slots = [s for s in slots if s[0] >= min_total]
        return [(w, h) for _, w, h in sorted(slots, reverse=True)[:n]]

    def add_task(self, text, sec):
        tasks = self.day()["tasks"]
        tasks[text] = tasks.get(text, 0) + sec
        self.dirty = True

    def streak(self, goal, weekdays_only=True):
        """하루 목표(뽀모도로 goal개)를 며칠 연속 달성했는지. 오늘은 달성했으면 포함,
        아직이면 어제부터 셈. weekdays_only면 주말은 건너뜀."""
        if goal <= 0:
            return 0
        n, t = 0, time.time()
        if self.day()["pomo"] < goal:
            t -= 86400
        for _ in range(400):
            lt = time.localtime(t)
            if not (weekdays_only and lt.tm_wday >= 5):
                if self.data.get(today_str(t), {}).get("pomo", 0) >= goal:
                    n += 1
                else:
                    break
            t -= 86400
        return n

    def week_days(self, t=None):
        """t가 속한 주(월~일)의 [(epoch, 날짜, 기록)]."""
        lt = time.localtime(t or time.time())
        monday = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday - lt.tm_wday, 12, 0, 0, 0, 0, -1))
        out = []
        for i in range(7):
            day_t = monday + i * 86400
            out.append((day_t, today_str(day_t), self.day(today_str(day_t))))
        return out

    def add(self, key, n=1):
        self.day()[key] += n
        self.dirty = True

    def add_app(self, name, sec):
        apps = self.day()["apps"]
        apps[name] = apps.get(name, 0) + sec
        self.dirty = True

    def save(self, force=False):
        if not (self.dirty or force):
            return
        cutoff = today_str(time.time() - 90 * 86400)          # 90일 지난 기록은 정리
        self.data = {k: v for k, v in self.data.items() if k >= cutoff}
        save_json(STATS_FILE, self.data)
        self.dirty = False

    def last_days(self, n=7):
        out = []
        for i in range(n - 1, -1, -1):
            t = time.time() - i * 86400
            out.append((t, self.day(today_str(t))))
        return out

    def summary(self, date=None):
        d = self.day(date)
        parts = [f"뽀모도로 {d['pomo']}개"]
        if d["focus_min"]:
            parts.append(f"집중 {fmt_minutes(d['focus_min'])}")
        if d["todos_done"]:
            parts.append(f"할 일 {d['todos_done']}개 완료")
        if d["meeting_min"]:
            parts.append(f"회의 {fmt_minutes(d['meeting_min'])}")
        return "오늘 " + ", ".join(parts) + "!"


# ---------------------------------------------------------------- 앱 사용 --
_user32 = ctypes.windll.user32
_k32 = ctypes.windll.kernel32
_user32.GetForegroundWindow.restype = wt.HWND
_user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
_user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
_k32.OpenProcess.restype = wt.HANDLE
_k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
_k32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
_k32.CloseHandle.argtypes = [wt.HANDLE]
_pid_names = {}
APP_NAMES = {"chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "whale": "Whale",
             "code": "VS Code", "explorer": "파일 탐색기", "kakaotalk": "카카오톡",
             "excel": "Excel", "winword": "Word", "powerpnt": "PowerPoint", "onenote": "OneNote",
             "outlook": "Outlook", "olk": "Outlook", "notepad": "메모장", "slack": "Slack",
             "teams": "Teams", "ms-teams": "Teams", "discord": "Discord", "claude": "Claude",
             "windowsterminal": "터미널", "powershell": "PowerShell", "cmd": "명령 프롬프트",
             "hwp": "한글", "acrobat": "Acrobat", "notion": "Notion", "zoom": "Zoom"}


def process_name(pid):
    if pid in _pid_names:
        return _pid_names[pid]
    name = None
    h = _k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
    if h:
        buf = ctypes.create_unicode_buffer(520)
        size = wt.DWORD(520)
        if _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            base = os.path.splitext(os.path.basename(buf.value))[0]
            name = APP_NAMES.get(base.lower(), base)
        _k32.CloseHandle(h)
    if len(_pid_names) > 500:
        _pid_names.clear()
    _pid_names[pid] = name
    return name


def foreground_app(own_pid):
    """맨 앞 창의 (프로그램 이름, 창 제목). 우리 창이거나 알 수 없으면 (None, '')."""
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return None, ""
    pid = wt.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == own_pid:
        return None, ""
    buf = ctypes.create_unicode_buffer(300)
    _user32.GetWindowTextW(hwnd, buf, 300)
    return process_name(pid.value), buf.value


# ---------------------------------------------------------------- 회의 감지 --
CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"


def _in_use(key):
    try:
        start, _ = winreg.QueryValueEx(key, "LastUsedTimeStart")
        stop, _ = winreg.QueryValueEx(key, "LastUsedTimeStop")
        return start > 0 and stop == 0
    except OSError:
        return False


def _friendly(sub):
    """레지스트리 이름 -> 앱 이름. 'C:#Program Files#Zoom#bin#Zoom.exe' -> 'Zoom',
    'MSTeams_8wekyb3d8bbwe' -> 'Teams'."""
    if "#" in sub:
        base = os.path.splitext(sub.split("#")[-1])[0]
    else:
        base = sub.split("_")[0].split(".")[-1]
    return APP_NAMES.get(base.lower(), {"msteams": "Teams"}.get(base.lower(), base))


def devices_in_use(ignore=()):
    """지금 카메라·마이크를 쓰는 앱 [(장치, 앱 이름)]. ignore 에 든 앱은 뺌."""
    ignore = {x.lower() for x in ignore}
    out = []
    for dev, name in (("webcam", "카메라"), ("microphone", "마이크")):
        try:
            root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{CONSENT}\{dev}")
        except OSError:
            continue
        with root:
            subs = []
            i = 0
            while True:
                try:
                    subs.append(winreg.EnumKey(root, i))
                except OSError:
                    break
                i += 1
            for sub in subs:
                try:
                    with winreg.OpenKey(root, sub) as k:
                        if sub == "NonPackaged":
                            j = 0
                            while True:
                                try:
                                    s2 = winreg.EnumKey(k, j)
                                except OSError:
                                    break
                                j += 1
                                with winreg.OpenKey(k, s2) as k2:
                                    app = _friendly(s2)
                                    if _in_use(k2) and app.lower() not in ignore \
                                            and "desktoppets" not in s2.lower():
                                        out.append((name, app))
                        elif _in_use(k):
                            app = _friendly(sub)
                            if app.lower() not in ignore:
                                out.append((name, app))
                except OSError:
                    continue
    return out


# ---------------------------------------------------------------- 배경음 ----
SOUNDS = [("off", "끄기"), ("rain", "빗소리"), ("white", "백색소음"), ("brown", "갈색소음 (낮고 부드러움)")]


def sound_file(kind, rate=22050, seconds=12):
    """집중 배경음 WAV (처음 한 번만 만들어 저장). 끊김 없이 반복되게 끝과 처음을 겹쳐 이음."""
    path = os.path.join(SOUNDS_DIR, f"{kind}.wav")
    if os.path.exists(path):
        return path
    rnd = random.Random(7)
    n, fade = rate * seconds, rate // 2
    buf = [0.0] * (n + fade)
    if kind == "white":
        for i in range(len(buf)):
            buf[i] = rnd.uniform(-1, 1) * 0.35
    elif kind == "brown":
        y = 0.0
        for i in range(len(buf)):
            y = y * 0.996 + rnd.uniform(-1, 1) * 0.06
            buf[i] = y
    else:                                    # rain: 부드러운 쏴아 + 가끔 톡톡 빗방울
        low = hi_prev = drop = 0.0
        for i in range(len(buf)):
            w = rnd.uniform(-1, 1)
            low = low * 0.92 + w * 0.08
            hi = w - hi_prev
            hi_prev = w
            if rnd.random() < 0.0012:
                drop += rnd.uniform(0.3, 1.0)
            drop *= 0.992
            buf[i] = low * 1.6 + hi * 0.05 + drop * rnd.uniform(-1, 1) * 0.6
    peak = max(abs(x) for x in buf) or 1
    vol = 0.22 / peak
    for i in range(fade):                    # 루프 이음새: 끝 부분을 처음에 겹침
        k = i / fade
        buf[i] = buf[i] * k + buf[n + i] * (1 - k)
    pcm = array.array("h", (int(max(-1, min(1, x * vol)) * 32767) for x in buf[:n]))
    os.makedirs(SOUNDS_DIR, exist_ok=True)
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(pcm.tobytes())
    return path


# ---------------------------------------------------------------- 메모·일지 --
TAG = re.compile(r"(?<![\w#])#([0-9A-Za-z가-힣_]{1,20})")


class MemoStore:
    """[{text, created, pinned?}] 빠른 메모. 글 안의 #낱말 은 태그."""
    MAX_LEN = 2000

    def __init__(self):
        data = load_json(MEMOS_FILE, [])
        self.items = [d for d in data if isinstance(d, dict) and isinstance(d.get("text"), str)] \
            if isinstance(data, list) else []

    def save(self):
        save_json(MEMOS_FILE, self.items)

    def add(self, text):
        self.items.insert(0, {"text": text.strip()[:self.MAX_LEN], "created": time.time()})
        self.save()

    def index(self, memo):
        """메모의 지금 위치 (지워졌으면 -1). 내용이 같은 메모와 헷갈리지 않게 같은 객체인지로 찾음."""
        return next((i for i, m in enumerate(self.items) if m is memo), -1)

    def ensure_sid(self, memo):
        """메모에 포스트잇·할 일 연결용 영구 식별자(sid) 부여."""
        if not memo.get("sid"):
            memo["sid"] = uuid.uuid4().hex[:10]
            self.save()
        return memo["sid"]

    def find_by_sid(self, sid):
        if not sid:
            return None
        return next((m for m in self.items if m.get("sid") == sid), None)

    def update(self, memo, text):
        """내용만 바꿈 (적은 시각·순서는 그대로). 이미 지워진 메모면 False."""
        if self.index(memo) < 0:
            return False
        memo["text"] = text.strip()[:self.MAX_LEN]
        self.save()
        return True

    def search(self, query):
        """[(위치, 메모)] 띄어쓰기로 나눈 낱말이 모두 들어 있는 메모 (대소문자 무시, 빈 검색어면 전부).
        고정한 메모가 먼저 (위치는 원래 목록의 위치)."""
        words = query.casefold().split()
        hits = [(i, m) for i, m in enumerate(self.items)
                if all(w in m["text"].casefold() for w in words)]
        return [h for h in hits if h[1].get("pinned")] + [h for h in hits if not h[1].get("pinned")]

    def toggle_pin(self, memo):
        """고정 <-> 풀기. 바뀐 뒤 고정 상태 (지워진 메모면 None)."""
        if self.index(memo) < 0:
            return None
        memo["pinned"] = not memo.get("pinned")
        if not memo["pinned"]:
            memo.pop("pinned")
        self.save()
        return bool(memo.get("pinned"))

    def tags(self, limit=12):
        """[(태그, 개수)] 많이 쓴 것부터."""
        count = {}
        for m in self.items:
            for t in set(TAG.findall(m["text"])):
                count[t] = count.get(t, 0) + 1
        return sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]

    def to_markdown(self, memos):
        out = [f"# 메모 ({time.strftime('%Y-%m-%d %H:%M')} 내보냄, {len(memos)}개)", ""]
        for m in memos:
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(m.get("created", 0)))
            out += [f"## {when}" + ("  📌" if m.get("pinned") else ""), "", m["text"].rstrip(), ""]
        return "\n".join(out)

    def delete(self, i):
        if 0 <= i < len(self.items):
            del self.items[i]
            self.save()

    def clear(self):
        self.items = []
        self.save()


class Journal:
    """{날짜: {plan: [..], review: str, mood: str}} 아침 계획과 저녁 회고."""

    def __init__(self):
        data = load_json(JOURNAL_FILE, {})
        self.data = data if isinstance(data, dict) else {}

    def day(self, date=None):
        return self.data.setdefault(date or today_str(), {})

    def save(self):
        save_json(JOURNAL_FILE, self.data)


# ---------------------------------------------------------------- 리포트 ----
def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def week_chart(days, theme_mode="high_contrast_dark"):
    """하루별 집중·자리 시간 막대 그래프 (SVG, 파일 하나로 열리게 그림을 직접 그림)."""
    import theme
    mode = theme.resolve_theme(theme_mode)
    dark = theme.is_dark_mode(mode)
    hc = theme.is_high_contrast(mode)
    if mode == "high_contrast_dark":
        grid, axis, active_c, focus_c, focus_txt, lbl = "#2a3854", "#b8c7e0", "#2c4c7c", "#38e8ff", "#ffe270", "#ffffff"
    elif mode == "high_contrast_light":
        grid, axis, active_c, focus_c, focus_txt, lbl = "#cbd5e1", "#1e293b", "#93c5fd", "#d92d20", "#9b111e", "#000000"
    elif dark:
        grid, axis, active_c, focus_c, focus_txt, lbl = "#384152", "#a3aec0", "#3a547a", "#ff7b6b", "#ffb4a2", "#eef2f7"
    else:
        grid, axis, active_c, focus_c, focus_txt, lbl = "#e5e7eb", "#64748b", "#cfe0f5", "#e0533f", "#b03a2e", "#1e2329"
    W, H, top, bottom, left = 760, 232, 26, 36, 46
    vals = [(d["focus_min"], d["active_min"]) for _, _, d in days]
    peak = max([a for f, a in vals] + [f for f, a in vals] + [60])
    step = 60 if peak <= 360 else 120
    peak = (int(peak) // step + 1) * step
    ch = H - top - bottom
    slot = (W - left - 10) / len(days)
    fw = "font-weight='700'" if hc else "font-weight='600'"
    out = [f"<svg viewBox='0 0 {W} {H}' width='100%' role='img' aria-label='하루별 집중 시간'>"]
    for v in range(0, int(peak) + 1, step):
        y = top + ch - ch * v / peak
        out.append(f"<line x1={left} x2={W - 10} y1={y:.0f} y2={y:.0f} stroke='{grid}'/>"
                   f"<text x={left - 6} y={y + 4:.0f} text-anchor=end font-size=12 fill='{axis}'>{v // 60}h</text>")
    for i, ((day_t, _, d), (focus, active)) in enumerate(zip(days, vals)):
        x = left + slot * i + slot * 0.18
        bw = slot * 0.64
        for v, color, w_ in ((active, active_c, bw), (focus, focus_c, bw * 0.58)):
            hgt = ch * v / peak
            xx = x + (bw - w_) / 2
            out.append(f"<rect x={xx:.0f} y={top + ch - hgt:.0f} width={w_:.0f} height={hgt:.0f} rx=4 fill='{color}'>"
                       f"<title>{'집중' if color == focus_c else '자리'} {fmt_minutes(v)}</title></rect>")
        if focus:
            out.append(f"<text x={x + bw / 2:.0f} y={top + ch - ch * focus / peak - 6:.0f} text-anchor=middle "
                       f"font-size=12 {fw} fill='{focus_txt}'>{fmt_minutes(focus)}</text>")
        lt = time.localtime(day_t)
        out.append(f"<text x={x + bw / 2:.0f} y={H - 12} text-anchor=middle font-size=13 {fw} fill='{lbl}'>"
                   f"{lt.tm_mon}/{lt.tm_mday}({DAY_NAMES[lt.tm_wday]})</text>")
    out.append(f"<rect x={W - 220} y=4 width=12 height=12 fill='{focus_c}' rx=2/>"
               f"<text x={W - 203} y=14 font-size=12 {fw} fill='{lbl}'>집중</text>"
               f"<rect x={W - 156} y=4 width=12 height=12 fill='{active_c}' rx=2/>"
               f"<text x={W - 139} y=14 font-size=12 {fw} fill='{lbl}'>자리에 있던 시간</text></svg>")
    return "".join(out)


def week_health(days, goals):
    """물·스트레칭: 하루별 몇 번 / 목표."""
    wg, sg = goals
    cells = []
    for day_t, _, d in days:
        lt = time.localtime(day_t)
        w_ok = "ok" if wg and d["water"] >= wg else ""
        s_ok = "ok" if sg and d["stretch"] >= sg else ""
        cells.append(f"<td>{lt.tm_mon}/{lt.tm_mday}({DAY_NAMES[lt.tm_wday]})</td>"
                     f"<td class='{w_ok}'>{d['water']}/{wg}</td><td class='{s_ok}'>{d['stretch']}/{sg}</td>")
    return ("<table><tr><th>날짜</th><th>물 (잔/목표)</th><th>스트레칭 (번/목표)</th></tr>"
            + "".join(f"<tr>{c}</tr>" for c in cells) + "</table>")


def week_habits(days, habits):
    """습관 × 요일 체크표."""
    items = getattr(habits, "items", None) or []
    if not items:
        return "<p class=muted>등록한 습관이 없어요</p>"
    head = "".join(f"<th>{time.localtime(t).tm_mon}/{time.localtime(t).tm_mday}</th>" for t, _, _ in days)
    rows = []
    for h in items:
        done = set(h.get("days", []))
        n = sum(1 for _, date, _ in days if date in done)
        rows.append(f"<tr><td class=left>{_esc(h['name'])}</td>"
                    + "".join(f"<td class='{'ok' if date in done else ''}'>{'✔' if date in done else '·'}</td>"
                              for _, date, _ in days)
                    + f"<td>{n}/{len(days)}</td></tr>")
    return f"<table><tr><th class=left>습관</th>{head}<th>합계</th></tr>{''.join(rows)}</table>"


def weekly_report(stats, journal, goal, weekdays_only, t=None, habits=None, health_goals=(8, 5),
                  theme_mode="high_contrast_dark", font_scale="large"):
    """이번 주(월~일) 리포트를 HTML로 저장하고 경로를 돌려줌."""
    import theme
    mode = theme.resolve_theme(theme_mode)
    p = theme.palette(mode)
    hc = theme.is_high_contrast(mode)
    dark = theme.is_dark_mode(mode)
    base_px = {"normal": 14, "large": 16, "xlarge": 18}.get(theme.normalize_font_scale(font_scale), 16)
    days = stats.week_days(t)
    tot = {k: sum(d[k] for _, _, d in days) for k in Stats.KEYS}
    apps, tasks = {}, {}
    for _, _, d in days:
        for k, v in d["apps"].items():
            apps[k] = apps.get(k, 0) + v
        for k, v in d["tasks"].items():
            tasks[k] = tasks.get(k, 0) + v
    met = sum(1 for _, _, d in days if goal and d["pomo"] >= goal)
    start, end = days[0][1], days[-1][1]

    def bars(items, unit_sec=True):
        if not items:
            return "<p class=muted>기록이 없어요</p>"
        top = max(items.values()) or 1
        rows = []
        for k, v in sorted(items.items(), key=lambda kv: -kv[1])[:8]:
            rows.append(f"<div class=row><span class=name>{_esc(k)}</span>"
                        f"<span class=bar style='width:{max(4, 280 * v / top):.0f}px'></span>"
                        f"<span class=val>{fmt_minutes(v / 60 if unit_sec else v)}</span></div>")
        return "\n".join(rows)

    trs = []
    hm = lambda t: time.strftime("%H:%M", time.localtime(t)) if t else ""
    meetings = []
    for day_t, date, d in days:
        lt = time.localtime(day_t)
        goal_mark = " ✔" if goal and d["pomo"] >= goal else ""
        j = journal.data.get(date, {})
        for m in j.get("meetings", []):
            fu = " / 후속: " + ", ".join(_esc(x) for x in m.get("followups", [])) if m.get("followups") else ""
            meetings.append(f"<li><b>{date[5:]} {hm(m.get('start'))}</b> {_esc(m.get('title', '회의'))} "
                            f"({fmt_minutes(m.get('minutes', 0))}){fu}</li>")
        trs.append(
            f"<tr><td>{lt.tm_mon}/{lt.tm_mday}({DAY_NAMES[lt.tm_wday]})</td>"
            f"<td>{hm(d.get('start'))}</td><td>{hm(d.get('end'))}</td>"
            f"<td>{fmt_minutes(Stats.work_minutes(d)) if d.get('start') else ''}</td>"
            f"<td>{d['pomo']}{goal_mark}</td>"
            f"<td>{fmt_minutes(d['focus_min'])}</td><td>{fmt_minutes(d['active_min'])}</td>"
            f"<td>{fmt_minutes(d['meeting_min'])}</td><td>{d['todos_done']}</td><td>{d['distract']}</td>"
            f"<td class=left>{_esc(j.get('mood', ''))} {_esc(j.get('review', ''))}</td></tr>")
    plans = []
    for _, date, _ in days:
        j = journal.data.get(date, {})
        if j.get("plan"):
            plans.append(f"<li><b>{date[5:]}</b> " + " · ".join(_esc(x) for x in j["plan"]) + "</li>")
    ok_bg = "#123824" if dark else "#dcfce7"
    ok_fg = p["ok"]
    card_accent = p["chat_name"] if mode == "high_contrast_dark" else p["accent"]
    border_w = "2px" if hc else "1px"
    html = f"""<!doctype html><html lang=ko><head><meta charset=utf-8>
<title>주간 리포트 {start} ~ {end}</title><style>
:root{{--bg:{p['bg']};--surface:{p['surface']};--surface-alt:{p['surface_alt']};--fg:{p['fg']};--muted:{p['muted']};
--border:{p['border']};--accent:{p['accent']};--card-accent:{card_accent};--ok-bg:{ok_bg};--ok-fg:{ok_fg}}}
body{{font-family:'Pretendard','Noto Sans KR','Malgun Gothic','Segoe UI',sans-serif;font-size:{base_px}px;line-height:1.6;
background:var(--bg);color:var(--fg);margin:32px auto;padding:0 20px;max-width:980px}}
h1{{font-size:{base_px + 10}px;font-weight:800;letter-spacing:-0.02em;margin-bottom:18px;border-left:5px solid var(--accent);padding-left:14px}}
h2{{font-size:{base_px + 4}px;font-weight:700;margin-top:30px;margin-bottom:12px;color:var(--card-accent)}}
.cards{{display:flex;gap:12px;flex-wrap:wrap}}
.card{{background:var(--surface);border:{border_w} solid var(--border);border-radius:12px;padding:14px 18px;min-width:136px;font-weight:600}}
.card b{{display:block;font-size:{base_px + 9}px;font-weight:800;color:var(--card-accent);margin-top:4px}}
table{{border-collapse:collapse;width:100%;background:var(--surface);border:{border_w} solid var(--border);border-radius:12px;overflow:hidden}}
td,th{{padding:10px 12px;border-bottom:1px solid var(--border);text-align:center;font-size:{base_px - 1}px}}
th{{background:var(--surface-alt);font-weight:700;color:var(--fg)}}
tr:nth-child(even) td{{background:color-mix(in srgb,var(--surface-alt) 35%,var(--surface))}}
.left{{text-align:left}}
.row{{display:flex;align-items:center;gap:12px;margin:7px 0;font-size:{base_px - 1}px}}
.name{{width:180px;font-weight:600;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}}
.bar{{height:14px;background:var(--accent);border-radius:7px;display:inline-block}}
.val{{color:var(--fg);font-weight:700}} .muted{{color:var(--muted)}}
td.ok{{background:var(--ok-bg);color:var(--ok-fg);font-weight:800}}
.chart{{background:var(--surface);border:{border_w} solid var(--border);border-radius:12px;padding:14px 16px}}
ul{{padding-left:22px}} li{{margin:5px 0}}
@media print{{:root{{--bg:#ffffff;--surface:#ffffff;--surface-alt:#eef2f7;--fg:#000000;--muted:#334155;--border:#334155;--accent:#0044cc;--card-accent:#0033a0;--ok-bg:#dcfce7;--ok-fg:#006b2e}}
body{{margin:12px}}}}</style></head><body>
<h1>주간 리포트 · {start} ~ {end}</h1>
<div class=cards>
<div class=card>근무<b>{fmt_minutes(stats.week_work_minutes(t))}</b></div>
<div class=card>뽀모도로<b>{tot['pomo']}개</b></div>
<div class=card>집중<b>{fmt_minutes(tot['focus_min'])}</b></div>
<div class=card>자리에 있던 시간<b>{fmt_minutes(tot['active_min'])}</b></div>
<div class=card>회의<b>{fmt_minutes(tot['meeting_min'])}</b></div>
<div class=card>완료한 할 일<b>{tot['todos_done']}개</b></div>
<div class=card>목표 달성<b>{met}일</b>{'(목표 ' + str(goal) + '개)' if goal else ''}</div>
<div class=card>연속 달성<b>{stats.streak(goal, weekdays_only)}일</b></div>
<div class=card>물<b>{tot['water']}잔</b></div>
<div class=card>스트레칭<b>{tot['stretch']}번</b></div>
</div>
<h2>하루별 집중 시간</h2><div class=chart>{week_chart(days, theme_mode=mode)}</div>
<h2>하루별</h2><table><tr><th>날짜</th><th>출근</th><th>퇴근</th><th>근무</th><th>뽀모도로</th>
<th>집중</th><th>자리</th><th>회의</th><th>할 일</th><th>딴짓</th><th class=left>회고</th></tr>{''.join(trs)}</table>
<h2>물 · 스트레칭</h2>{week_health(days, health_goals)}
<h2>습관</h2>{week_habits(days, habits)}
<h2>회의</h2>{'<ul>' + ''.join(meetings) + '</ul>' if meetings else '<p class=muted>기록이 없어요</p>'}
<h2>할 일별 집중 시간</h2>{bars(tasks)}
<h2>많이 쓴 프로그램</h2>{bars(apps)}
<h2>아침 계획</h2>{'<ul>' + ''.join(plans) + '</ul>' if plans else '<p class=muted>기록이 없어요</p>'}
<p class=muted>데스크톱 펫이 만든 리포트 · 이 PC에만 저장됨</p></body></html>"""
    os.makedirs(REPORTS_DIR, exist_ok=True)
    path = os.path.join(REPORTS_DIR, f"주간리포트_{start}.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path


def export_csv(stats):
    os.makedirs(REPORTS_DIR, exist_ok=True)
    path = os.path.join(REPORTS_DIR, f"통계_{today_str()}.csv")
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["날짜", "출근", "퇴근", "근무(분)", "뽀모도로", "집중(분)", "자리(분)", "회의(분)",
                    "할 일 완료", "딴짓 경고", "전투"])
        hm = lambda t: time.strftime("%H:%M", time.localtime(t)) if t else ""
        for date in sorted(stats.data):
            d = stats.day(date)
            w.writerow([date, hm(d.get("start")), hm(d.get("end")), round(Stats.work_minutes(d)),
                        d["pomo"], d["focus_min"], d["active_min"], d["meeting_min"],
                        d["todos_done"], d["distract"], d["battles"]])
    return path


# ---------------------------------------------------------------- 단축키 ---
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
WM_HOTKEY, WM_QUIT = 0x312, 0x12

HOTKEY_DEFS = [
    ("chat", "Ctrl+Alt+C", "슈퍼 비서와 대화"),
    ("pomo", "Ctrl+Alt+P", "뽀모도로 시작 / 일시정지"),
    ("reminder", "Ctrl+Alt+R", "할 일 알림 추가"),
    ("visible", "Ctrl+Alt+H", "친구들 숨기기 / 보이기"),
    ("freeze", "Ctrl+Alt+F", "펫 동작 시작 / 정지 (얼음)"),
    ("capture", "Ctrl+Alt+X", "화면 캡처 (영역 선택)"),
    ("todo", "Ctrl+Alt+L", "할 일 목록"),
    ("stats", "Ctrl+Alt+S", "집중 통계"),
    ("memo", "Ctrl+Alt+M", "빠른 메모"),
    ("workset", "Ctrl+Alt+W", "출근 세트 열기"),
    ("launcher", "Ctrl+Alt+Space", "빠른 실행 · 명령 팔레트"),
    ("clip", "Ctrl+Alt+V", "클립보드 기록"),
    ("timebox", "Ctrl+Alt+T", "오늘 일정 (타임박싱)"),
    ("sticky", "Ctrl+Alt+N", "바탕화면 포스트잇 새 메모"),
    ("shortcuts", "Ctrl+Alt+K", "단축키 한눈에 보기"),
]
DEFAULT_HOTKEY_MAP = {aid: combo for aid, combo, _ in HOTKEY_DEFS}
HOTKEYS = [(combo.rsplit("+", 1)[-1], desc) for _, combo, desc in HOTKEY_DEFS]
HOTKEY_VK = {
    "Space": 0x20, "Tab": 0x09, "Enter": 0x0D, "Insert": 0x2D, "Delete": 0x2E,
    "Home": 0x24, "End": 0x23, "PageUp": 0x21, "PageDown": 0x22,
    "Up": 0x26, "Down": 0x28, "Left": 0x25, "Right": 0x27, "PrintScreen": 0x2C,
    **{f"F{i}": 0x6F + i for i in range(1, 13)},
}
_MOD_ALIASES = {
    "ctrl": ("Ctrl", MOD_CONTROL), "control": ("Ctrl", MOD_CONTROL),
    "alt": ("Alt", MOD_ALT),
    "shift": ("Shift", MOD_SHIFT),
    "win": ("Win", MOD_WIN), "super": ("Win", MOD_WIN),
}
_KEY_ALIASES = {k.lower(): k for k in HOTKEY_VK}
_KEY_ALIASES.update({"return": "Enter", "prior": "PageUp", "next": "PageDown",
                     "print": "PrintScreen", "snapshot": "PrintScreen", "prtsc": "PrintScreen"})


def parse_hotkey(combo):
    """'Ctrl+Alt+X' -> (mod_mask, vk_code, 정규화 문자열). 빈 문자열이면 None, 잘못되면 ValueError."""
    s = (combo or "").strip()
    if not s:
        return None
    parts = [p.strip() for p in s.split("+") if p.strip()]
    mods, mod_mask, key_name = [], 0, None
    for p in parts:
        low = p.lower()
        if low in _MOD_ALIASES:
            canon, bit = _MOD_ALIASES[low]
            if not (mod_mask & bit):
                mod_mask |= bit
                mods.append(canon)
        elif key_name is None:
            if len(p) == 1 and p.isalnum() and p.isascii():
                key_name = p.upper()
            elif low in _KEY_ALIASES:
                key_name = _KEY_ALIASES[low]
            else:
                raise ValueError(f"지원하지 않는 키예요: {p}")
        else:
            raise ValueError(f"키는 하나만 지정할 수 있어요: {combo}")
    if not key_name:
        raise ValueError("보조키 외에 키를 하나 눌러 주세요.")
    if not mod_mask:
        raise ValueError("Ctrl, Alt, Shift 중 하나 이상과 함께 지정해 주세요.")
    vk = HOTKEY_VK.get(key_name, ord(key_name[0]))
    ordered = [m for m in ("Ctrl", "Alt", "Shift", "Win") if m in mods]
    return mod_mask, vk, "+".join(ordered + [key_name])


def resolve_hotkeys(custom=None):
    """기본 단축키와 사용자 설정을 합쳐 {action_id: 정규화 문자열 또는 ''} 돌려줌."""
    custom = custom if isinstance(custom, dict) else {}
    out = {}
    for aid, default_combo, _ in HOTKEY_DEFS:
        raw = custom.get(aid, default_combo)
        if raw == "":
            out[aid] = ""
            continue
        try:
            parsed = parse_hotkey(raw)
            out[aid] = parsed[2] if parsed else ""
        except ValueError:
            out[aid] = default_combo
    return out


class Hotkeys(threading.Thread):
    """사용자 지정 전역 단축키. 눌리면 post(action_id)를 부름 (tk 스레드로 넘기는 건 호출한 쪽 몫)."""

    def __init__(self, post, bindings=None):
        super().__init__(daemon=True)
        self.post = post
        self.bindings = resolve_hotkeys(bindings)
        self.tid = None
        self.failed = []                  # 다른 프로그램이 이미 쓰고 있어 등록 못 한 action_id
        self.ready = threading.Event()

    def run(self):
        self.tid = _k32.GetCurrentThreadId()
        ok = {}
        for i, (aid, _, _) in enumerate(HOTKEY_DEFS, start=1):
            combo = self.bindings.get(aid, "")
            if not combo:
                continue
            try:
                parsed = parse_hotkey(combo)
            except ValueError:
                self.failed.append(aid)
                continue
            if not parsed:
                continue
            mod_mask, vk, _ = parsed
            if _user32.RegisterHotKey(None, i, mod_mask | MOD_NOREPEAT, vk):
                ok[i] = aid
            else:
                self.failed.append(aid)
        self.ready.set()
        msg = wt.MSG()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam in ok:
                self.post(ok[msg.wParam])
        for i in ok:
            _user32.UnregisterHotKey(None, i)

    def stop(self):
        if self.tid:
            _user32.PostThreadMessageW(self.tid, WM_QUIT, 0, 0)


# ---------------------------------------------------------------- 할 일 ----
def parse_due(text, now=None):
    """마감일: '오늘', '내일', '모레', '3일 후', '금요일', '다음주 월요일', '11/30', '12월 3일',
    '2026-12-03' -> 'YYYY-MM-DD'. 알아볼 수 없으면 None."""
    import datetime as dt
    s = re.sub(r"\s+", "", text or "")
    if not s:
        return None
    base = dt.date.fromtimestamp(time.time() if now is None else now)
    rel = {"오늘": 0, "내일": 1, "모레": 2, "글피": 3}
    if s in rel:
        return (base + dt.timedelta(days=rel[s])).isoformat()
    m = re.fullmatch(r"(\d+)일(?:후|뒤)", s)
    if m:
        return (base + dt.timedelta(days=int(m.group(1)))).isoformat()
    m = re.fullmatch(r"(다음주|담주|이번주)?([월화수목금토일])(?:요일)?", s)
    if m:
        wd = DAY_NAMES.index(m.group(2))
        if m.group(1) in ("다음주", "담주"):
            d = base + dt.timedelta(days=7 - base.weekday() + wd)
        else:
            d = base + dt.timedelta(days=(wd - base.weekday()) % 7)
        return d.isoformat()
    m = re.fullmatch(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})", s) or \
        re.fullmatch(r"()(\d{1,2})(?:[/.]|월)(\d{1,2})일?", s)
    if m:
        y = int(m.group(1)) if m.group(1) else base.year
        try:
            d = dt.date(y, int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
        if not m.group(1) and d < base - dt.timedelta(days=30):   # 한참 지난 날짜면 내년
            d = d.replace(year=y + 1)
        return d.isoformat()
    return None


def due_label(due, today=None):
    """('D-2' / '오늘 마감' / '2일 지남', 색)"""
    import datetime as dt
    if not due:
        return "", ""
    today = dt.date.fromisoformat(today or today_str())
    diff = (dt.date.fromisoformat(due) - today).days
    if diff < 0:
        return f"{-diff}일 지남", "#c62828"
    if diff == 0:
        return "오늘 마감", "#e65100"
    if diff == 1:
        return "내일 마감", "#ef6c00"
    return f"D-{diff}", "#6d5ba8"


class TodoList:
    """[{id, text, done, created, done_at, pomos, secs, due, star, warned}] — 완료한 일은 다음 날 정리.
    secs: 그 일로 뽀모도로 집중한 시간(초), due: 마감일, star: 중요도 0~3, warned: 마감 알림 보낸 표시."""
    FIELDS = ("text", "done", "created", "done_at", "pomos", "secs", "due", "star", "warned", "memo_sid")

    def __init__(self):
        data = load_json(TODOS_FILE, [])
        self.items = []
        for d in data if isinstance(data, list) else []:
            if isinstance(d, dict) and isinstance(d.get("text"), str) and d["text"].strip():
                self.items.append({"id": len(self.items) + 1, "text": d["text"][:120],
                                   "done": bool(d.get("done")), "created": d.get("created", today_str()),
                                   "done_at": d.get("done_at"), "pomos": int(d.get("pomos", 0)),
                                   "secs": int(d.get("secs", 0)), "due": d.get("due"),
                                   "star": max(0, min(3, int(d.get("star", 0)))),
                                   "warned": str(d.get("warned", "")),
                                   "memo_sid": d.get("memo_sid") or None})
        self.rollover()

    @staticmethod
    def sort_key(it, today=None):
        """급하고 중요한 순서: 안 끝난 일 > 마감 지난 일 > 마감 가까운 일 > 중요도 > 먼저 적은 일."""
        today = today or today_str()
        due = it.get("due")
        return (it["done"], 0 if due and due < today else 1, due or "9999-99-99",
                -it.get("star", 0), it["id"])

    def sorted_items(self):
        today = today_str()
        return sorted(self.items, key=lambda i: self.sort_key(i, today))

    def pending_sorted(self):
        return [i for i in self.sorted_items() if not i["done"]]

    def rollover(self):
        today = today_str()
        before = len(self.items)
        self.items = [i for i in self.items
                      if not (i["done"] and i["done_at"] and today_str(i["done_at"]) < today)]
        if len(self.items) != before:
            self.save()

    def save(self):
        save_json(TODOS_FILE, [{k: i.get(k) for k in self.FIELDS} for i in self.items])

    def get(self, tid):
        return next((i for i in self.items if i["id"] == tid), None)

    def add(self, text):
        item = {"id": max((i["id"] for i in self.items), default=0) + 1, "text": text.strip()[:120],
                "done": False, "created": today_str(), "done_at": None, "pomos": 0, "secs": 0,
                "due": None, "star": 0, "warned": "", "memo_sid": None}
        self.items.append(item)
        self.save()
        return item

    def set_memo_sid(self, tid, sid):
        i = self.get(tid)
        if not i:
            return None
        i["memo_sid"] = sid or None
        self.save()
        return i

    def find_by_memo_sid(self, sid):
        if not sid:
            return []
        return [i for i in self.items if i.get("memo_sid") == sid]

    def update(self, tid, text, due=..., star=None):
        """할 일 내용(·마감일·중요도)을 수정. 성공하면 항목, 아니면 None."""
        i = self.get(tid)
        clean = " ".join((text or "").split())[:120]
        if not i or not clean:
            return None
        i["text"] = clean
        if due is not ...:
            i["due"] = due
            i["warned"] = ""
        if star is not None:
            i["star"] = max(0, min(3, int(star)))
        self.save()
        return i

    def delete(self, tid):
        self.items = [i for i in self.items if i["id"] != tid]
        self.save()

    def set_done(self, tid, done):
        i = self.get(tid)
        if i:
            i["done"], i["done_at"] = done, (time.time() if done else None)
            self.save()
        return i

    def pending(self):
        return [i for i in self.items if not i["done"]]

    @staticmethod
    def item_tags(it):
        return list(dict.fromkeys(TAG.findall(it.get("text", ""))))

    @classmethod
    def is_important(cls, it):
        return bool(int(it.get("star") or 0) > 0 or "중요" in cls.item_tags(it))

    def tags(self, limit=12):
        """[(태그, 개수)] 할 일에 쓰인 #태그 빈도순."""
        count = {}
        for it in self.items:
            for t in set(TAG.findall(it.get("text", ""))):
                count[t] = count.get(t, 0) + 1
        return sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]

    def toggle_tag(self, tid, tag):
        """할 일에 #tag 를 붙이거나 뗌. 반환: (항목, 현재 포함 여부) 또는 (None, False)."""
        it = self.get(tid)
        clean = re.sub(r"^#+", "", (tag or "").strip())
        if not it or not clean:
            return None, False
        pat = re.compile(r"(?:^|\s)#" + re.escape(clean) + r"(?=\s|$)", re.IGNORECASE)
        if pat.search(it["text"]):
            new_text = " ".join(pat.sub(" ", it["text"]).split())
            if new_text:
                it["text"] = new_text[:120]
            if clean == "중요" and it.get("star", 0) > 0:
                it["star"] = 0
            self.save()
            return it, False
        it["text"] = f"{it['text'].rstrip()} #{clean}"[:120]
        if clean == "중요" and it.get("star", 0) == 0:
            it["star"] = 1
        self.save()
        return it, True


# ---------------------------------------------------------------- 창 공통 ---
def center_on_primary(win, top_third=True):
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    x = (sw - win.winfo_width()) // 2
    y = (sh - win.winfo_height()) // (3 if top_third else 2)
    win.geometry(f"+{max(0, x)}+{max(0, y)}")


def center_on_cursor(win, top_third=True):
    """현재 마우스 커서가 있는 모니터 작업 영역의 가운데(위쪽 1/3)에 창을 놓음."""
    try:
        from winapi import cursor_pos, monitor_info
        win.update_idletasks()
        cx, cy = cursor_pos()
        _, (l, t, r, b) = monitor_info(cx, cy)
        w, h = win.winfo_width(), win.winfo_height()
        x = l + max(0, (r - l - w) // 2)
        y = t + max(0, (b - t - h) // (3 if top_third else 2))
        win.geometry(f"+{int(x)}+{int(y)}")
    except Exception:
        center_on_primary(win, top_third=top_third)


class Window:
    """앱당 하나만 뜨는 보조 창의 공통 처리.
    설정의 '창 크기'(win_w_pct, win_h_pct)만큼 키우거나 줄여서 엶 (auto_size=False 인 창은 스스로 정함)."""
    title = ""
    topmost = False
    auto_size = True
    centered = True                 # 커서가 있는 모니터 가운데 위쪽에 (스스로 자리를 정하는 창은 False)

    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title(self.title)
        if self.topmost:
            self.win.attributes("-topmost", True)
        self.win.protocol("WM_DELETE_WINDOW", self.close_if_safe)
        self.win.bind("<Escape>", lambda e: self.close_if_safe())
        self.build()
        self.apply_theme()
        if self.auto_size:
            self.apply_size()
        if self.centered:
            center_on_cursor(self.win)
        import winmove                                # 모니터가 여럿이면 제목 표시줄 더블클릭 = 다음 모니터로
        winmove.hook(self.win, self)
        self.win.focus_force()

    def theme_mode(self):
        import theme
        if hasattr(self.app, "theme_mode"):
            return self.app.theme_mode()
        s = getattr(self.app, "settings", None)
        if isinstance(s, dict) and "theme" in s:
            return theme.resolve_theme(s.get("theme"))
        if hasattr(self.app, "is_dark"):
            return "dark" if self.app.is_dark() else "light"
        return theme.resolve_theme("high_contrast_dark")

    def is_dark(self):
        import theme
        return theme.is_dark_mode(self.theme_mode())

    def font_scale(self):
        import theme
        if hasattr(self.app, "font_scale"):
            return self.app.font_scale()
        s = getattr(self.app, "settings", None) or {}
        return theme.normalize_font_scale(s.get("font_scale", "large"))

    def font_family(self):
        import theme
        if hasattr(self.app, "font_family"):
            return self.app.font_family()
        s = getattr(self.app, "settings", None) or {}
        return theme.normalize_font_family(s.get("font_family", "auto"))

    def apply_theme(self):
        import theme
        self.palette = theme.apply_window(self.win, self.theme_mode(), self.font_scale(), self.font_family())

    def has_unsaved(self):
        """편집 중인 미저장 내용이 있으면 True (Esc 실수 닫기 방지)."""
        return False

    def close_if_safe(self):
        if self.alive() and self.has_unsaved():
            from tkinter import messagebox
            if not messagebox.askyesno(self.title or "닫기", "작성 중인 내용을 저장하지 않고 닫을까요?",
                                       parent=self.win):
                return
        self.close()

    def apply_size(self):
        """설정한 비율로 창 크기를 바꿈 (100% 면 그대로). 화면보다 커지지 않게."""
        s = getattr(self.app, "settings", None) or {}
        pw, ph = s.get("win_w_pct", 100), s.get("win_h_pct", 100)
        if (pw, ph) == (100, 100):
            return
        self.win.update_idletasks()
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        w = min(sw - 40, max(200, int(self.win.winfo_reqwidth() * pw / 100)))
        h = min(sh - 80, max(150, int(self.win.winfo_reqheight() * ph / 100)))
        self.win.resizable(True, True)
        self.win.minsize(min(w, self.win.winfo_reqwidth()), min(h, self.win.winfo_reqheight()))
        self.win.geometry(f"{w}x{h}")

    def build(self):
        pass

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def show(self):
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class NoticeWindow(Window):
    """저작권·비상업적 이용 안내 (NOTICE.md)."""
    title = "저작권 안내"

    def build(self):
        w = self.win
        w.minsize(420, 300)
        bar = tk.Frame(w, padx=12, pady=10)
        bar.pack(side="bottom", fill="x")
        tk.Button(bar, text="닫기", font=FONT, width=7, command=self.close).pack(side="right")
        box = tk.Frame(w, padx=12)
        box.pack(fill="both", expand=True, pady=(12, 0))
        sb = tk.Scrollbar(box, orient="vertical")
        sb.pack(side="right", fill="y")
        t = self.text = tk.Text(box, font=FONT, width=62, height=22, wrap="word", padx=10, pady=8, spacing3=3,
                                yscrollcommand=sb.set)
        t.pack(side="left", fill="both", expand=True)
        sb.config(command=t.yview)
        t.tag_configure("head", font=BOLD, spacing1=8)
        for line in self.app.notice_text().splitlines():
            head = line.startswith("#")
            t.insert("end", re.sub(r"^#+\s*|\*\*", "", line) + "\n", "head" if head else "")
        t.config(state="disabled")


# ---------------------------------------------------------------- 할 일 창 --
class TodoWindow(Window):
    title = "할 일 목록"

    def build(self):
        w = self.win
        w.minsize(380, 300)
        top = tk.Frame(w, padx=12, pady=10)
        top.pack(fill="x")
        self.entry = tk.Entry(top, font=FONT)
        self.entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.entry.bind("<Return>", lambda e: self.add())
        self.entry.bind("<Escape>", self._on_entry_escape)
        tk.Button(top, text="추가", font=FONT, width=6, cursor="hand2", command=self.add).pack(side="left", padx=(6, 0))
        tk.Button(top, text="↩ 되돌리기", font=SMALL, cursor="hand2",
                  command=self.undo_last).pack(side="left", padx=(6, 0))
        tk.Button(top, text="🧹 완료 정리", font=SMALL, cursor="hand2",
                  command=self.clear_done).pack(side="left", padx=(4, 0))
        tk.Button(top, text="📋 전체 복사", font=SMALL, cursor="hand2",
                  command=self.copy_all).pack(side="left", padx=(4, 0))
        tk.Button(top, text="📌 바탕화면 포스트잇", font=SMALL, bg="#eef4ff", cursor="hand2",
                  command=lambda: hasattr(self.app, "sticky_open_todo") and self.app.sticky_open_todo()).pack(
            side="left", padx=(4, 0))
        find_row = tk.Frame(w, padx=12)
        find_row.pack(fill="x", pady=(0, 2))
        tk.Label(find_row, text="🔎 검색", font=SMALL, fg="#777777").pack(side="left")
        self.search_var = tk.StringVar(master=w)
        self.search_e = tk.Entry(find_row, textvariable=self.search_var, font=SMALL, width=22)
        self.search_e.pack(side="left", padx=(6, 4))
        self.search_e.bind("<Escape>", self._on_search_escape)
        tk.Button(find_row, text="✕", font=SMALL, width=2, relief="flat", fg="#999999", cursor="hand2",
                  command=lambda: (self.search_var.set(""), self.entry.focus_set())).pack(side="left")
        tk.Label(find_row, text="더블클릭=수정 · 우클릭=빠른 메뉴 · Ctrl+F=검색",
                 font=SMALL, fg="#777777").pack(side="right")
        self.search_var.trace_add("write", lambda *a: self.refresh())
        self.filter_mode = ""                    # ""=전체, "important"=중요만, "#태그"=특정 태그
        self.tagbar = tk.Frame(w, padx=12)
        self.tagbar.pack(fill="x", pady=(4, 0))
        box = tk.Frame(w, padx=12, pady=6)
        box.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(box, highlightthickness=0, height=260)
        sb = tk.Scrollbar(box, orient="vertical", command=self.canvas.yview)
        self.rows = tk.Frame(self.canvas)
        self.rows.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.row_win = self.canvas.create_window((0, 0), window=self.rows, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.row_win,
                                                                            width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", self.on_wheel, add="+")
        self.footer = tk.Label(w, font=SMALL, fg="#555555", padx=12, pady=8, anchor="w")
        self.footer.pack(fill="x")
        w.bind("<Control-f>", lambda e: (self.search_e.focus_set(), self.search_e.select_range(0, "end"), "break")[2])
        w.bind("<Control-F>", lambda e: (self.search_e.focus_set(), self.search_e.select_range(0, "end"), "break")[2])
        w.bind("<Control-n>", lambda e: (self.entry.focus_set(), "break")[1])
        w.bind("<Control-N>", lambda e: (self.entry.focus_set(), "break")[1])
        w.bind("<Control-Shift-C>", lambda e: (self.copy_all(), "break")[1])
        w.bind("<Control-Shift-c>", lambda e: (self.copy_all(), "break")[1])
        w.bind("<Control-z>", self._on_ctrl_z)
        w.bind("<Control-Z>", self._on_ctrl_z)
        self.refresh()
        self.entry.focus_set()

    def _on_ctrl_z(self, _e=None):
        fw = self.win.focus_get() if self.alive() else None
        if isinstance(fw, tk.Entry) and fw.get():
            return None
        return self.undo_last()

    def undo_last(self):
        if hasattr(self.app, "undo_delete"):
            msg = self.app.undo_delete()
            self.footer.config(text=f"↩ {msg}")
            self.win.after(2000, lambda: self.alive() and self.refresh())
        return "break"

    def _on_entry_escape(self, _e=None):
        if self.entry.get():
            self.entry.delete(0, "end")
            return "break"
        return None

    def _on_search_escape(self, _e=None):
        if self.search_var.get():
            self.search_var.set("")
            return "break"
        self.entry.focus_set()
        return "break"

    def clear_done(self):
        done_ids = [it["id"] for it in self.app.todos.items if it.get("done")]
        if not done_ids:
            self.footer.config(text="정리할 완료 항목이 없어요.")
            self.win.after(1800, lambda: self.alive() and self.refresh())
            return
        for tid in done_ids:
            self.app.todo_delete(tid)
        self.footer.config(text=f"✓ 완료한 할 일 {len(done_ids)}개를 정리했어요!")
        self.win.after(1800, lambda: self.alive() and self.refresh())

    def on_wheel(self, e):
        if self.alive() and str(e.widget).startswith(str(self.win)):
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def add(self):
        text = self.entry.get().strip()
        if text:
            self.app.todo_add(text)
            self.entry.delete(0, "end")

    def apply_theme(self):
        super().apply_theme()
        self.refresh()

    def refresh(self):
        if not self.alive():
            return
        for child in self.rows.winfo_children():
            child.destroy()
        all_items = self.app.todos.sorted_items()
        focus_id = self.app.pomo_task if self.app.pomo_phase == "focus" else None
        import theme
        mode = self.theme_mode()
        pal = theme.palette(mode)
        f_body = theme.font_spec("body", self.font_scale(), self.font_family(), self.win)
        f_small = theme.font_spec("small", self.font_scale(), self.font_family(), self.win)
        f_done = (f_body[0], f_body[1], "overstrike")
        # 중요 / #태그 필터 바
        for c in self.tagbar.winfo_children():
            c.destroy()
        imp_n = sum(1 for it in all_items if TodoList.is_important(it))
        chips = [("", f"전체 {len(all_items)}"), ("important", f"⭐ 중요 {imp_n}")]
        for tag, n in self.app.todos.tags(limit=8):
            if tag != "중요":
                chips.append((f"#{tag}", f"#{tag} {n}"))
        for key, lbl in chips:
            active = self.filter_mode == key
            tk.Button(
                self.tagbar, text=lbl, font=f_small, relief="sunken" if active else "groove",
                bg=pal["accent_bg"] if active else pal["btn_bg"],
                fg=pal["accent_fg"] if active else pal["fg"], cursor="hand2",
                command=lambda k=key: self.set_filter(k),
            ).pack(side="left", padx=(0, 4))
        if self.filter_mode == "important":
            items = [it for it in all_items if TodoList.is_important(it)]
        elif self.filter_mode.startswith("#"):
            want_tag = self.filter_mode[1:].casefold()
            items = [it for it in all_items if any(t.casefold() == want_tag for t in TodoList.item_tags(it))]
        else:
            items = all_items
        q = getattr(self, "search_var", None)
        q_str = q.get().strip().casefold() if q else ""
        if q_str:
            items = [it for it in items if q_str in it["text"].casefold()]
        if not items:
            empty_msg = "조건에 맞는 할 일이 없어요." if (self.filter_mode or q_str) else "아직 할 일이 없어요. 위에 적고 Enter!"
            tk.Label(self.rows, text=empty_msg, font=f_body,
                     bg=pal["bg"], fg=pal["muted"]).pack(anchor="w", pady=10)
        for it in items:
            row = tk.Frame(self.rows, pady=1, bg=pal["bg"])
            row.pack(fill="x")
            var = tk.BooleanVar(value=it["done"])
            extra = []
            if it["pomos"]:
                extra.append(f"뽀모 {it['pomos']}")
            if it.get("secs", 0) >= 60:
                extra.append(fmt_minutes(it["secs"] / 60))
            label = it["text"] + (f"   ({' · '.join(extra)})" if extra else "")
            if it["id"] == focus_id:
                label = "[집중 중] " + label
            fg = pal["muted"] if it["done"] else (pal["warn"] if it["id"] == focus_id else pal["fg"])
            cb = tk.Checkbutton(row, text=label, variable=var, font=f_done if it["done"] else f_body, anchor="w",
                                justify="left", wraplength=240, bg=pal["bg"], fg=fg,
                                activebackground=pal["bg"], activeforeground=fg, cursor="hand2",
                                selectcolor=pal["entry_bg"] if self.is_dark() else pal["surface"],
                                command=lambda i=it["id"], v=var: self.app.todo_set_done(i, v.get()))
            cb.pack(side="left", fill="x", expand=True)
            cb.bind("<Double-Button-1>", lambda e, i=it["id"]: (self.edit_todo(i), "break")[1])
            cb.bind("<Button-3>", lambda e, i=it["id"]: self.item_context_menu(e, i))
            tk.Button(row, text="✕", font=f_small, width=2, relief="flat", bg=pal["bg"], fg=pal["muted"],
                      cursor="hand2", command=lambda i=it["id"]: self.app.todo_delete(i)).pack(side="right")
            tk.Button(row, text="복사", font=f_small, relief="flat", bg=pal["bg"], fg=pal["fg"],
                      cursor="hand2", command=lambda t=it["text"]: self.copy_text(t)).pack(side="right")
            tk.Button(row, text="✎", font=f_small, width=2, relief="flat", bg=pal["bg"], fg=pal["accent"],
                      cursor="hand2", command=lambda i=it["id"]: self.edit_todo(i)).pack(side="right")
            has_memo = bool(hasattr(self.app, "todo_linked_memo") and self.app.todo_linked_memo(it["id"]))
            mbtn = tk.Button(row, text="📝", font=f_small, width=2, relief="flat",
                             bg=pal["accent_bg"] if has_memo else pal["bg"],
                             fg=pal["accent_fg"] if has_memo else pal["muted"],
                             cursor="hand2",
                             command=lambda i=it["id"]: hasattr(self.app, "todo_open_memo") and self.app.todo_open_memo(i))
            mbtn.pack(side="right", padx=(0, 2))
            mbtn.bind("<Button-3>", lambda e, tid=it["id"]: self.memo_link_menu(e, tid))
            if not it["done"]:
                tk.Button(row, text="▶", font=f_small, width=2, relief="flat", bg=pal["bg"], fg="#e0533f",
                          cursor="hand2", command=lambda i=it["id"]: self.app.todo_focus(i)).pack(side="right")
                label, color = due_label(it.get("due"))
                dbtn = tk.Button(row, text=f"📅 {label}" if label else "📅 기한", font=f_small, relief="flat", bg=pal["bg"],
                                 fg=color or pal["muted"], cursor="hand2")
                dbtn.configure(command=lambda i=it["id"], b=dbtn: self.due_menu(b, i))
                dbtn.pack(side="right")
                star = it.get("star", 0)
                sbtn = tk.Button(row, text="★" * star if star else "☆", font=f_small, relief="flat", bg=pal["bg"],
                                 fg="#f2a900" if star else pal["muted"], cursor="hand2",
                                 command=lambda i=it["id"]: self.app.todo_star(i))
                sbtn.pack(side="right")
                sbtn.bind("<Button-3>", lambda e, tid=it["id"]: self.tag_menu(e, tid))
        left = len(self.app.todos.pending())
        done = len(self.app.todos.items) - left
        self.footer.config(text=f"남은 일 {left}개 · 오늘 완료 {done}개 · 완료한 일은 내일 정리돼요")

    def copy_text(self, text):
        if not text:
            return
        self.win.clipboard_clear()
        self.win.clipboard_append(text)
        self.footer.config(text="✓ 클립보드에 복사했어요!")
        self.win.after(1800, lambda: self.alive() and self.refresh())

    def copy_all(self):
        items = self.app.todos.sorted_items()
        if not items:
            self.footer.config(text="복사할 할 일이 없어요.")
            return
        lines = [f"- [{'x' if it['done'] else ' '}] {it['text']}" for it in items]
        self.copy_text("\n".join(lines))

    def edit_todo(self, tid):
        it = self.app.todos.get(tid)
        if not it:
            return
        editors = getattr(self, "editors", None)
        if editors is None:
            editors = self.editors = {}
        w = editors.get(tid)
        if w and w.alive():
            w.show()
            w.text_e.focus_set()
        else:
            editors[tid] = TodoEditWindow(self.app, it)

    def item_context_menu(self, e, tid):
        it = self.app.todos.get(tid)
        if not it:
            return
        m = tk.Menu(self.win, tearoff=0)
        m.add_command(label="✎ 할 일 수정...", command=lambda: self.edit_todo(tid))
        if not it["done"]:
            m.add_command(label="▶ 이 일로 뽀모도로 집중", command=lambda: self.app.todo_focus(tid))
            m.add_command(label="⭐ 중요도 변경", command=lambda: self.app.todo_star(tid))
        if hasattr(self.app, "todo_open_memo"):
            m.add_command(label="📝 연결 메모 열기/만들기", command=lambda: self.app.todo_open_memo(tid))
        m.add_command(label="📋 내용 복사", command=lambda: self.copy_text(it["text"]))
        m.add_separator()
        m.add_command(label="✕ 삭제", command=lambda: self.app.todo_delete(tid))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def memo_link_menu(self, e, tid):
        """할 일의 📝 버튼 우클릭 메뉴: 연결된 메모 열기 / 새 메모 연결 / 기존 메모 연결 / 해제."""
        m = tk.Menu(self.win, tearoff=0)
        linked = self.app.todo_linked_memo(tid) if hasattr(self.app, "todo_linked_memo") else None
        if linked:
            m.add_command(label="📝 연결된 메모 열기", command=lambda: self.app.todo_open_memo(tid))
            m.add_command(label="✎ 연결된 메모 수정 창...", command=lambda: MemoEditWindow(self.app, linked))
            m.add_command(label="연결 해제", command=lambda: self.app.todo_unlink_memo(tid))
            m.add_separator()
        m.add_command(label="+ 새 메모 만들어 연결", command=lambda: self.app.todo_open_memo(tid, force_new=True))
        memos = getattr(self.app, "memos", None)
        if memos and memos.items:
            sub = tk.Menu(m, tearoff=0)
            for item in memos.items[:15]:
                preview = " ".join(item["text"].split())[:28] or "(빈 메모)"
                mark = "✓ " if linked is item else "   "
                sub.add_command(label=f"{mark}{preview}",
                                command=lambda it=item: self.app.todo_link_memo(tid, it))
            m.add_cascade(label="🔗 기존 메모에서 골라 연결", menu=sub)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def set_filter(self, key):
        self.filter_mode = "" if self.filter_mode == key and key != "" else key
        self.refresh()

    def due_menu(self, widget, tid):
        """기한 원클릭 메뉴 (오늘/내일/모레/이번 주 금요일/다음 주 월요일/직접 입력/해제)."""
        m = tk.Menu(self.win, tearoff=0)
        for lbl, val in (("오늘", "오늘"), ("내일", "내일"), ("모레", "모레"),
                         ("이번 주 금요일", "금요일"), ("다음 주 월요일", "다음주 월요일"), ("3일 후", "3일 후")):
            m.add_command(label=f"📅 {lbl}", command=lambda v=val: self.app.todo_set_due(tid, v))
        m.add_separator()
        m.add_command(label="✎ 날짜 직접 입력...", command=lambda: self.ask_due(tid))
        m.add_command(label="✕ 기한 해제", command=lambda: self.app.todo_set_due(tid, ""))
        try:
            m.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())
        finally:
            m.grab_release()

    def tag_menu(self, e, tid):
        """중요·#태그 원클릭 토글 메뉴."""
        it = self.app.todos.get(tid)
        cur = set(TodoList.item_tags(it)) if it else set()
        m = tk.Menu(self.win, tearoff=0)
        for t in ("중요", "긴급", "업무", "개인"):
            mark = "✓ " if t in cur else "   "
            m.add_command(label=f"{mark}#{t}",
                          command=lambda tag=t: hasattr(self.app, "todo_toggle_tag") and self.app.todo_toggle_tag(tid, tag))
        m.add_separator()
        m.add_command(label="+ #태그 직접 입력...", command=lambda: self.ask_tag(tid))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def ask_tag(self, tid):
        from tkinter import simpledialog
        raw = simpledialog.askstring("태그 추가/제거", "붙일 태그 이름을 적어 주세요 (예: 중요, 업무, 회의)", parent=self.win)
        if raw and raw.strip() and hasattr(self.app, "todo_toggle_tag"):
            self.app.todo_toggle_tag(tid, raw.strip())

    def ask_due(self, tid):
        from tkinter import simpledialog
        it = self.app.todos.get(tid)
        text = simpledialog.askstring(
            "마감일", "마감일을 적어 주세요 (비우면 마감 없음)\n예: 오늘, 내일, 금요일, 다음주 월요일, 3일 후, 12/5",
            initialvalue=it.get("due") or "", parent=self.win)
        if text is None:
            return
        if text.strip() and not parse_due(text) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text.strip()):
            from tkinter import messagebox
            messagebox.showinfo("마감일", f"'{text}'를 날짜로 알아볼 수 없어요.", parent=self.win)
            return
        self.app.todo_set_due(tid, text)


class TodoEditWindow(Window):
    """할 일 목록에서 ✎ 버튼을 누르면 열리는 수정 창 (내용·마감일·중요도)."""
    title = "할 일 수정"

    def __init__(self, app, item):
        self.item = item
        self.tid = item["id"]
        self.orig_text = item["text"]
        self.orig_due = item.get("due") or ""
        self.orig_star = int(item.get("star", 0))
        super().__init__(app)
        self.text_e.focus_set()
        self.text_e.icursor("end")

    def build(self):
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=16, pady=14)
        body.pack(fill="both", expand=True)
        tk.Label(body, text="할 일 내용", font=FONT).grid(row=0, column=0, sticky="w")
        self.text_var = tk.StringVar(value=self.orig_text)
        self.text_e = tk.Entry(body, textvariable=self.text_var, font=FONT, width=38)
        self.text_e.grid(row=0, column=1, sticky="we", padx=(8, 0), pady=2)
        tk.Label(body, text="마감일", font=FONT).grid(row=1, column=0, sticky="w", pady=(8, 0))
        due_row = tk.Frame(body)
        due_row.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(8, 2))
        self.due_var = tk.StringVar(value=self.orig_due)
        tk.Entry(due_row, textvariable=self.due_var, font=FONT, width=14).pack(side="left", padx=(0, 6))
        for lb, val in (("오늘", "오늘"), ("내일", "내일"), ("금요일", "금요일"), ("다음주 월", "다음주 월요일"), ("해제", "")):
            tk.Button(due_row, text=lb, font=SMALL, relief="groove", cursor="hand2", padx=4,
                      command=lambda v=val: self.due_var.set(v)).pack(side="left", padx=(0, 3))
        tk.Label(body, text="비우면 마감 없음 · 예: 오늘, 내일, 금요일, 3일 후, 2026-12-20",
                 font=SMALL, fg="#777777").grid(row=2, column=1, sticky="w", padx=(8, 0))
        tk.Label(body, text="중요도", font=FONT).grid(row=3, column=0, sticky="w", pady=(8, 0))
        self.star_var = tk.IntVar(value=self.orig_star)
        stars = tk.Frame(body)
        stars.grid(row=3, column=1, sticky="w", padx=(8, 0), pady=(8, 0))
        for val, lb in ((0, "없음"), (1, "★"), (2, "★★"), (3, "★★★")):
            tk.Radiobutton(stars, text=lb, value=val, variable=self.star_var, font=FONT).pack(side="left", padx=(0, 6))
        self.msg = tk.Label(body, text=" ", font=SMALL, fg="#c62828")
        self.msg.grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 0))
        bar = tk.Frame(body)
        bar.grid(row=5, column=0, columnspan=2, sticky="e", pady=(6, 0))
        tk.Button(bar, text="저장", font=FONT, width=7, cursor="hand2", command=self.save).pack(side="left", padx=4)
        tk.Button(bar, text="취소", font=FONT, width=7, cursor="hand2", command=self.close_if_safe).pack(side="left")
        w.bind("<Return>", lambda e: self.save())

    def has_unsaved(self):
        return (self.text_var.get().strip() != self.orig_text.strip()
                or self.due_var.get().strip() != self.orig_due.strip()
                or int(self.star_var.get()) != self.orig_star)

    def save(self):
        text = self.text_var.get().strip()
        if not text:
            self.msg.config(text="할 일 내용을 적어 주세요.")
            return
        if len(text) > 120:
            self.msg.config(text=f"할 일은 120자까지 적을 수 있어요. (지금 {len(text)}자)")
            return
        due_raw = self.due_var.get().strip()
        if not due_raw:
            due = None
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", due_raw):
            due = due_raw
        else:
            due = parse_due(due_raw)
            if not due:
                self.msg.config(text=f"'{due_raw}'를 날짜로 알아볼 수 없어요.")
                return
        self.app.todo_update(self.tid, text, due=due, star=int(self.star_var.get()))
        self.close()


# ---------------------------------------------------------------- 통계 창 --
class StatsWindow(Window):
    title = "집중 통계"

    def build(self):
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=16, pady=12)
        body.pack()
        self.today = tk.Label(body, font=BOLD, justify="left", anchor="w")
        self.today.pack(fill="x")
        tk.Label(body, text="최근 7일", font=SMALL, fg="#777777").pack(anchor="w", pady=(10, 0))
        self.chart = tk.Canvas(body, width=560, height=220, bg="white",
                               highlightthickness=1, highlightbackground="#dddddd")
        self.chart.pack()
        legend = tk.Frame(body)
        legend.pack(anchor="w", pady=(4, 0))
        for color, text in (("#e0533f", "집중 시간"), ("#d6dde8", "자리에 있던 시간")):
            tk.Canvas(legend, width=12, height=12, bg=color, highlightthickness=0).pack(side="left")
            tk.Label(legend, text=" " + text + "   ", font=SMALL).pack(side="left")
        tk.Label(body, text="오늘 많이 쓴 프로그램 (맨 앞 창 기준)", font=SMALL,
                 fg="#777777").pack(anchor="w", pady=(12, 0))
        self.apps = tk.Canvas(body, width=560, height=150, bg="white",
                              highlightthickness=1, highlightbackground="#dddddd")
        self.apps.pack()
        tk.Label(body, text="언제 집중이 잘 될까? (최근 4주, 요일 x 시간대별 평균 집중)", font=SMALL,
                 fg="#777777").pack(anchor="w", pady=(12, 0))
        self.heat = tk.Canvas(body, width=560, height=190, bg="white",
                              highlightthickness=1, highlightbackground="#dddddd")
        self.heat.pack()
        buttons = tk.Frame(body)
        buttons.pack(fill="x", pady=(10, 0))
        for text, cmd in (("이번 주 리포트", self.app.open_weekly_report),
                          ("CSV로 저장", self.app.export_csv),
                          ("일지 보기", lambda: self.app.open_window("journal")),
                          ("📋 요약 복사", self.copy_summary)):
            tk.Button(buttons, text=text, font=FONT, cursor="hand2", command=cmd).pack(side="left", padx=(0, 6))
        tk.Button(buttons, text="닫기", font=FONT, width=8, cursor="hand2", command=self.close).pack(side="right")
        self.refresh()

    def apply_theme(self):
        super().apply_theme()
        self.refresh()

    def copy_summary(self):
        txt = self.today.cget("text").strip()
        if txt:
            self.win.clipboard_clear()
            self.win.clipboard_append(txt)
            self.win.title("집중 통계 — ✓ 클립보드에 복사했어요")
            self.win.after(1600, lambda: self.alive() and self.win.title(self.title))

    def refresh(self):
        if not self.alive():
            return
        st = self.app.stats
        d = st.day()
        s = self.app.settings
        goal = s["goal_pomos"]
        goal_txt = (f"목표 {goal}개 중 {d['pomo']}개{' 달성!' if d['pomo'] >= goal else ''} · "
                    f"연속 {st.streak(goal, s['workday_weekdays'])}일\n") if goal else ""
        work = ""
        if d.get("start"):
            hm = lambda t: time.strftime("%H:%M", time.localtime(t))
            work = (f"출근 {hm(d['start'])}" + (f" · 마지막 {hm(d['end'])}" if d.get("end") else "")
                    + f" · 근무 {fmt_minutes(st.work_minutes(d))} · 이번 주 "
                    f"{fmt_minutes(st.week_work_minutes())}\n")
        self.today.config(text=(
            goal_txt + work +
            f"오늘: 뽀모도로 {d['pomo']}개 · 집중 {fmt_minutes(d['focus_min'])} · "
            f"자리에 있던 시간 {fmt_minutes(d['active_min'])}\n"
            f"회의 {fmt_minutes(d['meeting_min'])} · 할 일 완료 {d['todos_done']}개 · "
            f"딴짓 경고 {d['distract']}번"))
        import theme
        pal = theme.palette(self.theme_mode())
        dark = self.is_dark()
        bar_bg = "#334155" if dark else "#d6dde8"
        bar_fg = "#ff6b57" if dark else "#e0533f"
        self.draw_heat()
        c = self.chart
        c.configure(bg=pal["surface"], highlightbackground=pal["border"])
        c.delete("all")
        days = st.last_days(7)
        top = max([60] + [max(x["active_min"], x["focus_min"]) for _, x in days])
        base, height, colw = 190, 160, 80
        for i, (t, x) in enumerate(days):
            cx = 40 + i * colw
            ah = height * x["active_min"] / top
            fh = height * x["focus_min"] / top
            c.create_rectangle(cx, base - ah, cx + 44, base, fill=bar_bg, outline="")
            c.create_rectangle(cx + 10, base - fh, cx + 34, base, fill=bar_fg, outline="")
            goal = self.app.settings["goal_pomos"]
            if goal and x["pomo"] >= goal:                   # 목표 달성한 날은 금색 테두리
                c.create_rectangle(cx - 2, base - max(ah, fh) - 2, cx + 46, base, outline="#f2b632",
                                   width=2)
            if x["pomo"]:
                c.create_text(cx + 22, base - max(ah, fh) - 10, text=f"{x['pomo']}개",
                              font=SMALL, fill=pal["warn"] if dark else "#c0392b")
            lt = time.localtime(t)
            label = "오늘" if i == len(days) - 1 else f"{lt.tm_mon}/{lt.tm_mday}({DAY_NAMES[lt.tm_wday]})"
            c.create_text(cx + 22, base + 14, text=label, font=SMALL, fill=pal["fg"])
        c.create_line(30, base, 550, base, fill=pal["border"])
        c.create_text(8, base - height, text=fmt_minutes(top), font=SMALL, anchor="w", fill=pal["muted"])
        a = self.apps
        a.configure(bg=pal["surface"], highlightbackground=pal["border"])
        a.delete("all")
        apps = sorted(d["apps"].items(), key=lambda kv: -kv[1])[:6]
        if not apps:
            a.create_text(280, 75, text="아직 기록이 없어요", font=FONT, fill=pal["muted"])
        longest = max((s for _, s in apps), default=1)
        for i, (name, sec) in enumerate(apps):
            y = 14 + i * 22
            a.create_text(10, y, text=name[:18], font=SMALL, anchor="w", fill=pal["fg"])
            a.create_rectangle(150, y - 6, 150 + 300 * sec / longest, y + 6,
                               fill="#60a5fa" if dark else "#7aa7d8", outline="")
            a.create_text(550, y, text=fmt_minutes(sec / 60), font=SMALL, anchor="e", fill=pal["muted"])


def _draw_heat(self):
    """요일 x 시간(7~22시) 집중 히트맵 + 가장 잘 되는 시간."""
    import theme
    pal = theme.palette(self.theme_mode())
    dark = self.is_dark()
    c = self.heat
    c.configure(bg=pal["surface"], highlightbackground=pal["border"])
    c.delete("all")
    table, _ = self.app.stats.heat()
    hours = list(range(7, 23))
    top = max([1e-9] + [table[w][h] for w in range(7) for h in hours])
    x0, y0, cw, ch = 40, 22, 31, 20
    for i, h in enumerate(hours):
        c.create_text(x0 + i * cw + cw / 2, 12, text=str(h), font=SMALL, fill=pal["muted"])
    for w in range(7):
        c.create_text(20, y0 + w * ch + ch / 2, text=DAY_NAMES[w], font=SMALL, fill=pal["fg"])
        for i, h in enumerate(hours):
            k = table[w][h] / top
            if dark:
                r, g, b = int(30 + k * (255 - 30)), int(41 + k * (107 - 41)), int(59 + k * (87 - 59))
            else:
                r, g, b = int(255 - k * (255 - 224)), int(255 - k * (255 - 83)), int(255 - k * (255 - 63))
            c.create_rectangle(x0 + i * cw + 1, y0 + w * ch + 1, x0 + (i + 1) * cw - 1, y0 + (w + 1) * ch - 1,
                               fill=f"#{r:02x}{g:02x}{b:02x}", outline=pal["border"])
    best = self.app.stats.best_slots(3)
    text = ("가장 잘 되는 시간: " + ", ".join(f"{DAY_NAMES[w]} {h}~{h + 1}시" for w, h in best)) if best \
        else "뽀모도로 기록이 쌓이면 집중이 잘 되는 시간을 알려 드려요"
    c.create_text(x0, y0 + 7 * ch + 14, text=text, font=SMALL, anchor="w",
                  fill=(pal["warn"] if dark else "#c0392b") if best else pal["muted"])


StatsWindow.draw_heat = _draw_heat


# ---------------------------------------------------------------- 알림 창 --
class ReminderForm(Window):
    title = "할 일 알림 추가"
    topmost = True

    def build(self):
        w = self.win
        w.resizable(False, False)
        self.when, self.text = tk.StringVar(), tk.StringVar()
        self.repeat = tk.StringVar(value=REPEAT_CHOICES[0][1])
        self.day_vars = [tk.BooleanVar() for _ in range(7)]
        body = tk.Frame(w, padx=16, pady=14)
        body.pack()
        tk.Label(body, text="언제?", font=FONT).grid(row=0, column=0, sticky="w")
        self.when_e = tk.Entry(body, textvariable=self.when, font=FONT, width=30)
        self.when_e.grid(row=0, column=1, sticky="we", pady=2)
        presets = tk.Frame(body)
        presets.grid(row=1, column=1, sticky="w", pady=(2, 2))
        for lb, val in (("+10분", "10분 후"), ("+30분", "30분 후"), ("+1시간", "1시간 후"),
                        ("오늘 18시", "18:00"), ("내일 9시", "내일 9시")):
            tk.Button(presets, text=lb, font=SMALL, relief="groove", cursor="hand2", padx=5,
                      command=lambda v=val: self._pick_when(v)).pack(side="left", padx=(0, 4))
        tk.Label(body, text="예: 15:30 · 오후 3시 · 3시 반 · 30분 후 · 내일 9시", font=SMALL,
                 fg="#777777").grid(row=2, column=1, sticky="w")
        tk.Label(body, text="할 일", font=FONT).grid(row=3, column=0, sticky="w", pady=(8, 0))
        self.text_e = tk.Entry(body, textvariable=self.text, font=FONT, width=30)
        self.text_e.grid(row=3, column=1, sticky="we", pady=(8, 2))
        tk.Label(body, text="반복", font=FONT).grid(row=4, column=0, sticky="w", pady=(8, 0))
        opt = tk.OptionMenu(body, self.repeat, *[label for _, label in REPEAT_CHOICES],
                            command=lambda _: self.update())
        opt.config(font=FONT)
        opt.grid(row=4, column=1, sticky="w", pady=(8, 0))
        days = tk.Frame(body)
        days.grid(row=5, column=1, sticky="w")
        self.day_boxes = []
        for i, name in enumerate(DAY_NAMES):
            cb = tk.Checkbutton(days, text=name, variable=self.day_vars[i], font=SMALL,
                                command=self.update)
            cb.pack(side="left")
            self.day_boxes.append(cb)
        every = tk.Frame(body)                       # '몇 분마다' 반복
        every.grid(row=5, column=1, sticky="w")
        self.every = tk.StringVar(value="90")
        self.skip_meeting = tk.BooleanVar(value=True)
        tk.Spinbox(every, from_=5, to=600, increment=5, textvariable=self.every, width=5, font=SMALL,
                   command=self.update).pack(side="left")
        tk.Label(every, text="분마다", font=SMALL).pack(side="left", padx=(2, 10))
        tk.Checkbutton(every, text="회의 중엔 끝날 때까지 미루기", variable=self.skip_meeting,
                       font=SMALL).pack(side="left")
        self.every_frame, self.days_frame = every, days
        self.every.trace_add("write", lambda *_: self.update())
        self.preview = tk.Label(body, text=" ", font=SMALL, fg="#777777")
        self.preview.grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
        buttons = tk.Frame(body)
        buttons.grid(row=7, column=0, columnspan=2, sticky="e", pady=(10, 0))
        tk.Button(buttons, text="추가", font=FONT, width=8, cursor="hand2", command=self.submit).pack(side="left", padx=4)
        tk.Button(buttons, text="취소", font=FONT, width=8, cursor="hand2", command=self.close).pack(side="left")
        self.list_frame = tk.Frame(body)
        self.list_frame.grid(row=8, column=0, columnspan=2, sticky="we", pady=(10, 0))
        self.when_e.bind("<KeyRelease>", lambda e: self.update())
        w.bind("<Return>", lambda e: self.submit())
        self.update()
        self.refresh_upcoming()
        self.when_e.focus_set()

    def _pick_when(self, val):
        self.when.set(val)
        self.update()
        self.text_e.focus_set()

    def refresh_upcoming(self):
        if not self.alive() or not hasattr(self, "list_frame"):
            return
        for c in self.list_frame.winfo_children():
            c.destroy()
        rems = sorted(list(getattr(self.app, "reminders", ())), key=lambda r: r["at"])[:5]
        if not rems:
            return
        tk.Label(self.list_frame, text="예정된 알림", font=BOLD).pack(anchor="w")
        for r in rems:
            row = tk.Frame(self.list_frame)
            row.pack(fill="x", pady=1)
            rl = repeat_label(r["repeat"])
            txt = f"{fmt_when(r['at'])}  {r['text'][:24]}" + (f" ({rl})" if rl else "")
            tk.Label(row, text=txt, font=SMALL, anchor="w").pack(side="left")
            tk.Button(row, text="✕", font=SMALL, relief="flat", fg="#999999", cursor="hand2",
                      command=lambda rid=r["id"]: (self.app.delete_reminder(rid), self.refresh_upcoming())).pack(side="right")

    def rep(self):
        kind = next(k for k, label in REPEAT_CHOICES if label == self.repeat.get())
        rep = {"type": kind}
        if kind == "days":
            rep["days"] = [i for i, v in enumerate(self.day_vars) if v.get()]
        if kind == "interval":
            try:
                rep["minutes"] = max(5, min(600, int(self.every.get())))
            except ValueError:
                rep["minutes"] = 90
            rep["skip_meeting"] = bool(self.skip_meeting.get())
        return rep

    def resolve(self):
        """(시각, 반복 규칙) — 시각을 알아볼 수 없으면 시각은 None.
        '몇 분마다'는 시각을 비워 두면 지금부터 그 간격 뒤가 처음."""
        rep = self.rep()
        t = parse_when(self.when.get())
        if rep["type"] == "interval" and not self.when.get().strip():
            t = time.time() + rep["minutes"] * 60
        if t and rep["type"] == "weekly":
            rep["days"] = [time.localtime(t).tm_wday]
        if t and rep["type"] not in ("none", "interval"):
            t = align_to_repeat(t, rep)
        return t, rep

    def update(self):
        rep = self.rep()
        if rep["type"] == "interval":                # 요일 칸 대신 간격 칸
            self.days_frame.grid_remove()
            self.every_frame.grid()
        else:
            self.every_frame.grid_remove()
            self.days_frame.grid()
        for cb in self.day_boxes:
            cb.configure(state="normal" if rep["type"] == "days" else "disabled")
        s = self.when.get().strip()
        t, rep = self.resolve()
        if not s and rep["type"] == "interval":
            self.preview.config(text=f"→ 지금부터 {repeat_label(rep)} 알려 드려요 (처음: {fmt_when(t)})",
                                fg="#2e7d32")
        elif not s:
            self.preview.config(text=" ", fg="#777777")
        elif not t:
            self.preview.config(text="시간을 알아볼 수 없어요", fg="#c62828")
        elif rep["type"] == "days" and not rep.get("days"):
            self.preview.config(text="반복할 요일을 골라 주세요", fg="#c62828")
        else:
            extra = f" · {repeat_label(rep)} 반복" if repeat_label(rep) else ""
            self.preview.config(text=f"→ {fmt_when(t)}에 알려 드려요{extra}", fg="#2e7d32")

    def has_unsaved(self):
        return bool(self.when.get().strip() or self.text.get().strip())

    def submit(self):
        t, rep = self.resolve()
        self.update()
        if not t:
            self.when_e.focus_set()
            return
        if rep["type"] == "days" and not rep.get("days"):
            return
        if not self.text.get().strip():
            self.preview.config(text="할 일을 적어 주세요", fg="#c62828")
            self.text_e.focus_set()
            return
        self.app.add_reminder(t, self.text.get().strip(), rep)
        self.close()


# ---------------------------------------------------------------- 메모 창 --
class MemoInput(Window):
    """Ctrl+Alt+M: 떠오른 생각을 바로 적는 작은 창."""
    title = "빠른 메모"
    topmost = True

    def build(self):
        w = self.win
        w.minsize(620, 380)
        self._saved_memo = None
        self._saved_text = ""
        self._autosave_job = None
        body = tk.Frame(w, padx=14, pady=12)
        body.pack(fill="both", expand=True)
        bar = tk.Frame(body)
        bar.pack(side="bottom", fill="x", pady=(8, 0))
        self.pin_var = tk.BooleanVar(value=False)
        tk.Checkbutton(bar, text="개별 포스트잇 카드로도 붙이기", variable=self.pin_var, font=SMALL).pack(side="left")
        tk.Button(bar, text="저장 후 닫기", font=FONT, bg="#eef4ff", cursor="hand2", padx=12,
                  command=self.save_now).pack(side="right")
        tk.Button(bar, text="📋 복사", font=FONT, cursor="hand2", padx=8,
                  command=self.copy_now).pack(side="right", padx=(0, 6))
        self.char_lbl = tk.Label(bar, text=f"0 / {self.app.memos.MAX_LEN}자", font=SMALL, fg="#777777")
        self.char_lbl.pack(side="right", padx=(0, 10))
        self._default_hint = "다른 곳을 클릭하면 자동 저장 · Ctrl+S 즉시 저장 · Shift+Enter 저장 후 닫기 · Esc 닫기"
        self.hint_lbl = tk.Label(body, text=self._default_hint, font=SMALL, fg="#777777")
        self.hint_lbl.pack(side="bottom", anchor="w", pady=(6, 0))
        tbox = tk.Frame(body)
        tbox.pack(fill="both", expand=True)
        sb = tk.Scrollbar(tbox, orient="vertical")
        sb.pack(side="right", fill="y")
        self.text = tk.Text(tbox, font=FONT, width=66, height=12, wrap="word", undo=True,
                            padx=8, pady=6, spacing2=2, yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.config(command=self.text.yview)
        self.text.bind("<Return>", self.on_enter)
        self.text.bind("<Control-Return>", lambda e: (self.save_now(), "break")[1])
        self.text.bind("<Control-s>", lambda e: self.save_keep_open())
        self.text.bind("<Control-S>", lambda e: self.save_keep_open())
        self.text.bind("<KeyRelease>", self._update_char_count)
        self.text.bind("<FocusOut>", lambda e: self.autosave())   # 타이핑 중엔 저장 안 함: 포커스가 벗어날 때 저장
        self.text.focus_set()

    def _update_char_count(self, _e=None):
        if self.alive() and hasattr(self, "char_lbl"):
            n = len(self.text.get("1.0", "end").strip())
            self.char_lbl.config(text=f"{n} / {self.app.memos.MAX_LEN}자")

    def save_keep_open(self):
        if not self.autosave():
            if self.text.get("1.0", "end").strip():
                self.hint_lbl.config(text=f"✓ 저장됨 ({time.strftime('%H:%M:%S')})")
        return "break"

    def _schedule_autosave(self, _e=None):
        if self._autosave_job:
            try:
                self.win.after_cancel(self._autosave_job)
            except tk.TclError:
                pass
        self._autosave_job = self.win.after(800, self.autosave)

    def autosave(self):
        if self._autosave_job:
            try:
                self.win.after_cancel(self._autosave_job)
            except tk.TclError:
                pass
            self._autosave_job = None
        if not self.alive():
            return False
        text = self.text.get("1.0", "end").strip()
        if not text or text == self._saved_text:
            return False
        if self._saved_memo is None:
            if self.pin_var.get() and hasattr(self.app, "sticky_new_memo"):
                self.app.sticky_new_memo(text=text)
            else:
                self.app.memo_add(text)
            self._saved_memo = self.app.memos.items[0] if self.app.memos.items else None
        else:
            if hasattr(self.app, "memo_update"):
                self.app.memo_update(self._saved_memo, text)
            else:
                self.app.memos.update(self._saved_memo, text)
        self._saved_text = text
        self.hint_lbl.config(text=f"✓ 자동 저장됨 ({time.strftime('%H:%M:%S')}) · Shift+Enter 닫기")
        return True

    def copy_now(self):
        txt = self.text.get("1.0", "end").strip()
        if not txt:
            return
        self.win.clipboard_clear()
        self.win.clipboard_append(txt)
        self.hint_lbl.config(text="✓ 클립보드에 복사했어요!")
        self.win.after(1800, lambda: self.alive() and self.hint_lbl.config(text=self._default_hint))

    def has_unsaved(self):
        cur = self.text.get("1.0", "end").strip()
        return bool(cur and cur != self._saved_text)

    def close_if_safe(self):
        self.autosave()
        self.close()

    def save_now(self):
        self.autosave()
        if self._saved_memo is not None and self.pin_var.get() and getattr(self.app, "stickies", None):
            self.app.stickies.pin_memo(self._saved_memo)
        self.close()

    def on_enter(self, e):
        if not e.state & 0x1:                # Enter = 줄바꿈, Shift+Enter = 저장
            return None
        self.save_now()
        return "break"


class MemoEditWindow(Window):
    """메모 목록에서 메모를 클릭하면 열리는 수정 창 (메모마다 하나)."""
    title = "메모 수정"
    topmost = True                               # 바탕화면 포스트잇(항상 위 고정 포함) 뒤로 숨지 않게

    def __init__(self, app, memo):
        self.memo = memo
        self.original = memo["text"]
        super().__init__(app)
        editors = getattr(app, "_memo_editors", None)
        if editors is None:
            editors = app._memo_editors = []
        editors.append(self)
        self.text.focus_set()

    def build(self):
        w = self.win
        w.minsize(640, 420)
        self._autosave_job = None
        self._saved_text = self.original.strip()
        self._deleted = False
        body = tk.Frame(w, padx=14, pady=12)
        body.pack(fill="both", expand=True)
        bar = tk.Frame(body)                     # 창을 줄여도 버튼이 남게 먼저 배치
        bar.pack(side="bottom", fill="x", pady=(8, 0))
        self._default_hint = "다른 곳을 클릭하면 자동 저장 · Ctrl+S 저장 · Shift+Enter 저장 후 닫기 · Esc 닫기"
        self.hint_lbl = tk.Label(bar, text=self._default_hint, font=SMALL, fg="#777777")
        self.hint_lbl.pack(side="left")
        tk.Button(bar, text="닫기", font=FONT, width=6, cursor="hand2", command=self.close_if_safe).pack(side="right")
        tk.Button(bar, text="저장", font=FONT, width=6, bg="#eef4ff", cursor="hand2", command=self.save).pack(side="right", padx=6)
        tk.Button(bar, text="📋 복사", font=FONT, cursor="hand2", command=self.copy_now).pack(side="right")
        tk.Button(bar, text="✅ 할 일로 등록", font=FONT, bg="#fff4e0", cursor="hand2",
                  command=self.register_as_todo).pack(side="right", padx=(0, 6))
        tk.Button(bar, text="🗑 삭제", font=FONT, fg="#c62828", cursor="hand2",
                  command=self.delete_memo).pack(side="right", padx=(0, 6))
        self.char_lbl = tk.Label(bar, text=f"{len(self._saved_text)} / {self.app.memos.MAX_LEN}자",
                                 font=SMALL, fg="#777777")
        self.char_lbl.pack(side="right", padx=(0, 8))
        sb = tk.Scrollbar(body, orient="vertical")
        sb.pack(side="right", fill="y")
        self.text = tk.Text(body, font=FONT, width=68, height=15, wrap="word", undo=True,
                            padx=8, pady=6, spacing2=2, yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.config(command=self.text.yview)
        self.text.insert("1.0", self.original)
        self.text.edit_reset()                   # Ctrl+Z 로 처음 내용까지 지워지지 않게
        self.text.mark_set("insert", "end-1c")
        self.text.see("insert")
        self.text.bind("<Return>", self.on_enter)
        self.text.bind("<Control-Return>", lambda e: (self.save(), "break")[1])
        self.text.bind("<Control-s>", lambda e: self.save_keep_open())
        self.text.bind("<Control-S>", lambda e: self.save_keep_open())
        self.text.bind("<KeyRelease>", self._update_char_count)
        self.text.bind("<FocusOut>", lambda e: self.autosave())   # 타이핑 중엔 저장 안 함: 포커스가 벗어날 때 저장

    def _update_char_count(self, _e=None):
        if self.alive() and hasattr(self, "char_lbl"):
            self.char_lbl.config(text=f"{len(self.content())} / {self.app.memos.MAX_LEN}자")

    def save_keep_open(self):
        if not self.autosave() and self.content():
            self.hint_lbl.config(text=f"✓ 저장됨 ({time.strftime('%H:%M:%S')})")
        return "break"

    def _schedule_autosave(self, _e=None):
        if self._deleted:
            return
        if self._autosave_job:
            try:
                self.win.after_cancel(self._autosave_job)
            except tk.TclError:
                pass
        self._autosave_job = self.win.after(800, self.autosave)

    def autosave(self):
        if self._autosave_job:
            try:
                self.win.after_cancel(self._autosave_job)
            except tk.TclError:
                pass
            self._autosave_job = None
        if self._deleted or not self.alive():
            return False
        if self.app.memos.index(self.memo) < 0:
            self._deleted = True
            self.close()
            return False
        text = self.content()
        if not text or text == self._saved_text or len(text) > self.app.memos.MAX_LEN:
            return False
        if hasattr(self.app, "memo_update"):
            self.app.memo_update(self.memo, text)
        else:
            self.app.memos.update(self.memo, text)
        self._saved_text = text
        self.original = text
        self.hint_lbl.config(text=f"✓ 자동 저장됨 ({time.strftime('%H:%M:%S')})")
        return True

    def register_as_todo(self):
        """현재 메모를 할 일에 등록하고 이 메모와 자동 연결 (원본 메모 유지)."""
        self.autosave()
        if self._deleted or self.app.memos.index(self.memo) < 0:
            return None
        todo = None
        if hasattr(self.app, "memo_register_as_todo"):
            todo = self.app.memo_register_as_todo(self.memo)
        else:
            first = next((ln.strip() for ln in self.content().splitlines() if ln.strip()), "")
            if first:
                todo = self.app.todos.add(first[:120])
                sid = self.app.memos.ensure_sid(self.memo)
                self.app.todos.set_memo_sid(todo["id"], sid)
        if todo:
            self.hint_lbl.config(text=f"✓ 할 일로 등록하고 연결했어요: {todo['text'][:24]}")
        else:
            self.hint_lbl.config(text="할 일로 등록할 내용이 비어 있어요.")
        return todo

    def delete_memo(self, confirm=True):
        """메모를 삭제하고 메모 수정 창 + 바탕화면 포스트잇을 즉시 함께 정리."""
        if confirm:
            from tkinter import messagebox
            if not messagebox.askyesno("메모 삭제", "이 메모를 삭제할까요?\n바탕화면 포스트잇에서도 함께 사라져요.", parent=self.win):
                return False
        self._deleted = True
        if self._autosave_job:
            try:
                self.win.after_cancel(self._autosave_job)
            except tk.TclError:
                pass
            self._autosave_job = None
        i = self.app.memos.index(self.memo)
        if i >= 0:
            if hasattr(self.app, "memo_delete"):
                self.app.memo_delete(i)
            else:
                self.app.memos.delete(i)
                if getattr(self.app, "stickies", None):
                    self.app.stickies.sync_memos()
        self.close()
        return True

    def close(self):
        editors = getattr(self.app, "_memo_editors", None)
        if isinstance(editors, list) and self in editors:
            editors.remove(self)
        super().close()

    def close_if_safe(self):
        if not self._deleted:
            self.autosave()
        self.close()

    def copy_now(self):
        txt = self.content()
        if not txt:
            return
        self.win.clipboard_clear()
        self.win.clipboard_append(txt)
        self.hint_lbl.config(text="✓ 클립보드에 복사했어요!")
        self.win.after(1800, lambda: self.alive() and self.hint_lbl.config(text=self._default_hint))

    def content(self):
        return self.text.get("1.0", "end").strip()

    def on_enter(self, e):
        if not e.state & 0x1:                    # Enter = 줄바꿈, Shift+Enter = 저장
            return None
        self.save()
        return "break"

    def save(self):
        from tkinter import messagebox
        text, store = self.content(), self.app.memos
        if len(text) > store.MAX_LEN:
            messagebox.showinfo("메모 수정", f"메모는 {store.MAX_LEN}자까지 적을 수 있어요. "
                                f"(지금 {len(text)}자)", parent=self.win)
            return
        if not text:
            if messagebox.askyesno("메모 수정", "내용이 비었어요. 이 메모를 지울까요?", parent=self.win):
                self._deleted = True
                self.close()
                i = store.index(self.memo)
                if i >= 0:
                    self.app.memo_delete(i)
            return
        if store.index(self.memo) < 0:           # 수정하는 동안 지워진 메모
            again = messagebox.askyesno("메모 수정", "수정하는 동안 지워진 메모예요. 새 메모로 저장할까요?",
                                        parent=self.win)
            self._deleted = True
            self.close()
            if again:
                self.app.memo_add(text)
            return
        if text != self._saved_text:
            if hasattr(self.app, "memo_update"):
                self.app.memo_update(self.memo, text)
            else:
                store.update(self.memo, text)
            self._saved_text = text
            self.original = text
        self.close()

    def destroy(self):
        self.close()


class MemoListWindow(Window):
    title = "메모 목록"
    MAX_ROWS = 200                               # 한 번에 보여 주는 수 (나머지는 검색으로)

    def build(self):
        w = self.win
        w.minsize(460, 320)
        self.editors = {}                        # id(메모) -> 수정 창
        self.search_job = None
        self.labels = []
        top = tk.Frame(w, padx=12, pady=8)
        top.pack(fill="x")
        tk.Button(top, text="새 메모 (Ctrl+Alt+M)", font=FONT,
                  command=lambda: self.app.open_window("memo")).pack(side="left")
        tk.Button(top, text="📝 메모 포스트잇", font=FONT, bg="#eef4ff", cursor="hand2",
                  command=lambda: hasattr(self.app, "sticky_open_memos") and self.app.sticky_open_memos()).pack(
            side="left", padx=(6, 0))
        tk.Button(top, text="+ 새 포스트잇", font=FONT, cursor="hand2",
                  command=lambda: hasattr(self.app, "sticky_new_memo") and self.app.sticky_new_memo()).pack(
            side="left", padx=(4, 0))
        tk.Button(top, text="↩ 되돌리기", font=SMALL, cursor="hand2",
                  command=self.undo_last).pack(side="left", padx=(6, 0))
        tk.Button(top, text="모두 지우기", font=FONT, command=self.clear_all).pack(side="right")
        tk.Button(top, text="마크다운으로 내보내기...", font=FONT, command=self.export).pack(side="right", padx=6)
        tk.Button(top, text="📋 전체 복사", font=FONT, command=self.copy_all).pack(side="right")
        find = tk.Frame(w, padx=12)
        find.pack(fill="x")
        tk.Label(find, text="검색", font=FONT).pack(side="left")
        self.query = tk.StringVar(master=w)
        self.entry = tk.Entry(find, font=FONT, textvariable=self.query)
        self.entry.pack(side="left", fill="x", expand=True, padx=6, ipady=2)
        tk.Button(find, text="✕", font=SMALL, width=2, relief="flat", fg="#999999",
                  command=self.clear_search).pack(side="left")
        self.tagbar = tk.Frame(w, padx=12)              # 많이 쓴 #태그 (누르면 그 태그로 검색)
        self.tagbar.pack(fill="x", pady=(4, 0))
        self.info = tk.Label(w, font=SMALL, fg="#777777", anchor="w", padx=12)
        self.info.pack(fill="x", pady=(2, 0))
        box = tk.Frame(w, padx=12, pady=6)
        box.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(box, highlightthickness=0, width=480, height=320)
        sb = tk.Scrollbar(box, orient="vertical", command=self.canvas.yview)
        self.rows = tk.Frame(self.canvas)
        self.rows.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.row_win = self.canvas.create_window((0, 0), window=self.rows, anchor="nw")
        self.canvas.bind("<Configure>", self.on_resize)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        w.bind("<MouseWheel>", self.on_wheel)
        w.bind("<Control-f>", lambda e: self.focus_search())
        w.bind("<Control-F>", lambda e: self.focus_search())
        w.bind("<Control-n>", lambda e: (self.app.open_window("memo"), "break")[1])
        w.bind("<Control-N>", lambda e: (self.app.open_window("memo"), "break")[1])
        w.bind("<Control-Shift-C>", lambda e: (self.copy_all(), "break")[1])
        w.bind("<Control-Shift-c>", lambda e: (self.copy_all(), "break")[1])
        w.bind("<Control-z>", self._on_ctrl_z)
        w.bind("<Control-Z>", self._on_ctrl_z)
        self.entry.bind("<Escape>", self.on_search_escape)
        self.entry.bind("<Return>", self.open_first_match)
        self.query.trace_add("write", lambda *a: self.search_later())
        self.refresh()
        w.after_idle(self.focus_search)

    def _on_ctrl_z(self, _e=None):
        fw = self.win.focus_get() if self.alive() else None
        if isinstance(fw, tk.Entry) and fw.get():
            return None
        return self.undo_last()

    def undo_last(self):
        if hasattr(self.app, "undo_delete"):
            msg = self.app.undo_delete()
            self.info.config(text=f"↩ {msg}")
            self.win.after(2000, lambda: self.alive() and self.refresh())
        return "break"

    def open_first_match(self, _e=None):
        found = self.app.memos.search(self.query.get().strip())
        if found:
            self.edit(found[0][1])
        return "break"

    # ----- 검색
    def focus_search(self):
        if self.alive():
            self.entry.focus_set()
            self.entry.select_range(0, "end")
        return "break"

    def clear_search(self):
        self.query.set("")
        self.entry.focus_set()

    def on_search_escape(self, e):
        if not self.query.get():
            return None                          # 빈 칸이면 창 닫기 (창의 Esc 로 넘김)
        self.clear_search()
        return "break"

    def search_later(self):
        """글자를 칠 때마다 다시 그리지 않고 잠깐 멈추면 검색."""
        if self.search_job:
            self.win.after_cancel(self.search_job)
        self.search_job = self.win.after(120, self.run_search)

    def run_search(self):
        self.search_job = None
        if self.alive():
            self.refresh()
            self.canvas.yview_moveto(0)

    # ----- 목록
    def wrap_width(self):
        return max(160, self.canvas.winfo_width() - 250)

    def on_resize(self, e):
        self.canvas.itemconfigure(self.row_win, width=e.width)
        for lb in self.labels:
            lb.configure(wraplength=self.wrap_width())

    def on_wheel(self, e):
        if self.rows.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def clear_all(self):
        from tkinter import messagebox
        n = len(self.app.memos.items)
        if n and messagebox.askyesno("메모 목록", f"메모 {n}개를 모두 지울까요?\n(검색에 안 나온 메모도 지워져요)",
                                     parent=self.win):
            self.app.memos.clear()
            self.app.after_memo_change()

    def edit(self, memo):
        w = self.editors.get(id(memo))
        if w and w.alive():
            w.show()
            w.text.focus_set()
        else:
            self.editors[id(memo)] = MemoEditWindow(self.app, memo)

    def apply_theme(self):
        super().apply_theme()
        self.refresh()

    def refresh(self):
        if not self.alive():
            return
        for child in self.rows.winfo_children():
            child.destroy()
        self.labels = []
        import theme
        pal = theme.palette(self.theme_mode())
        f_body = theme.font_spec("body", self.font_scale(), self.font_family(), self.win)
        f_small = theme.font_spec("small", self.font_scale(), self.font_family(), self.win)
        total, query = len(self.app.memos.items), self.query.get().strip()
        found = self.app.memos.search(query)
        info = f"{total}개 중 {len(found)}개 찾음" if query else f"메모 {total}개"
        if len(found) > self.MAX_ROWS:
            info += f" (최근 {self.MAX_ROWS}개만 표시)"
        self.info.config(text=info + " · 클릭하면 수정 · 글에 #태그 를 넣으면 위에 단추가 생겨요")
        for c in self.tagbar.winfo_children():
            c.destroy()
        for tag, n in self.app.memos.tags():
            on = query.casefold() == "#" + tag.casefold()
            tk.Button(self.tagbar, text=f"#{tag} {n}", font=f_small, relief="sunken" if on else "groove",
                      bg=pal["accent_bg"] if on else pal["btn_bg"],
                      fg=pal["accent_fg"] if on else pal["fg"],
                      command=lambda t=tag, on=on: self.query.set("" if on else "#" + t)).pack(side="left", padx=(0, 4))
        if not found:
            tk.Label(self.rows, text=f"'{query}' 검색 결과가 없어요" if query else "메모가 없어요",
                     font=f_body, bg=pal["bg"], fg=pal["muted"]).pack(anchor="w", pady=10)
        for i, m in found[:self.MAX_ROWS]:
            row = tk.Frame(self.rows, pady=3, bg=pal["bg"])
            row.pack(fill="x")
            when = time.strftime("%m/%d %H:%M", time.localtime(m["created"]))
            date = tk.Label(row, text=when, font=f_small, bg=pal["bg"], fg=pal["muted"], width=11, anchor="nw")
            date.pack(side="left")
            tk.Button(row, text="✕", font=f_small, relief="flat", bg=pal["bg"], fg=pal["muted"], cursor="hand2",
                      command=lambda i=i: self.app.memo_delete(i)).pack(side="right")
            tk.Button(row, text="복사", font=f_small, relief="flat", bg=pal["bg"], fg=pal["fg"], cursor="hand2",
                      command=lambda t=m["text"]: self.copy(t)).pack(side="right")
            tk.Button(row, text="수정", font=f_small, relief="flat", bg=pal["bg"], fg=pal["accent"], cursor="hand2",
                      command=lambda m=m: self.edit(m)).pack(side="right")
            tk.Button(row, text="할 일로", font=f_small, relief="flat", bg=pal["bg"], fg=pal["chat_name"], cursor="hand2",
                      command=lambda i=i: self.app.memo_to_todo(i)).pack(side="right")
            pinned = bool(m.get("pinned"))
            tk.Button(row, text="📌" if pinned else "고정", font=f_small, relief="flat", bg=pal["bg"],
                      fg="#f59e0b" if pinned else pal["muted"], cursor="hand2",
                      command=lambda m=m: self.pin(m)).pack(side="right")
            stickies = getattr(self.app, "stickies", None)
            on_desk = bool(stickies and stickies.is_memo_pinned(m))
            tk.Button(row, text="✓ 포스트잇" if on_desk else "포스트잇", font=f_small, relief="flat",
                      bg=pal["accent_bg"] if on_desk else pal["bg"],
                      fg=pal["accent_fg"] if on_desk else pal["ok"], cursor="hand2",
                      command=lambda m=m: self.toggle_sticky(m)).pack(side="right", padx=(0, 2))
            pin_bg = pal["sugg_bg"] if pinned else pal["bg"]
            linked_todos = self.app.todos.find_by_memo_sid(m.get("sid")) if hasattr(self.app, "todos") else []
            badge = ""
            if linked_todos:
                t_txt = linked_todos[0]["text"]
                badge = f"[🔗 할 일: {t_txt[:18]}{'…' if len(t_txt) > 18 else ''}]\n"
            label = tk.Label(row, text=badge + m["text"], font=f_body, anchor="w", justify="left",
                             wraplength=self.wrap_width(), bg=pin_bg, fg=pal["fg"])
            label.pack(side="left", fill="x", expand=True)
            self.labels.append(label)
            for part in (row, date, label):      # 글·날짜·빈 곳 어디를 눌러도 수정
                part.configure(cursor="hand2")
                part.bind("<Button-1>", lambda e, m=m: self.edit(m))
                part.bind("<Button-3>", lambda e, idx=i, m=m: self.memo_context_menu(e, idx, m))
            label.bind("<Enter>", lambda e, lb=label, c=pal["accent"]: lb.configure(fg=c))
            label.bind("<Leave>", lambda e, lb=label, c=pal["fg"]: lb.configure(fg=c))

    def memo_context_menu(self, e, idx, memo):
        m = tk.Menu(self.win, tearoff=0)
        m.add_command(label="✎ 메모 수정...", command=lambda: self.edit(memo))
        stickies = getattr(self.app, "stickies", None)
        on_desk = bool(stickies and stickies.is_memo_pinned(memo))
        m.add_command(label="📌 바탕화면 포스트잇 떼기" if on_desk else "📌 바탕화면 포스트잇 붙이기",
                      command=lambda: self.toggle_sticky(memo))
        m.add_command(label="⭐ 목록 고정 해제" if memo.get("pinned") else "⭐ 목록 상단 고정",
                      command=lambda: self.pin(memo))
        m.add_command(label="✅ 할 일로 등록", command=lambda: self.app.memo_to_todo(idx))
        m.add_command(label="📋 클립보드 복사", command=lambda: self.copy(memo["text"]))
        m.add_separator()
        m.add_command(label="🗑 삭제", command=lambda: self.app.memo_delete(idx))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def copy(self, text):
        if not text:
            return
        self.win.clipboard_clear()
        self.win.clipboard_append(text)
        self.info.config(text="✓ 클립보드에 복사했어요!")
        self.win.after(1800, lambda: self.alive() and self.refresh())

    def copy_all(self):
        query = self.query.get().strip()
        memos = [m["text"].strip() for _, m in self.app.memos.search(query) if m["text"].strip()]
        if not memos:
            self.info.config(text="복사할 메모가 없어요.")
            return
        self.copy("\n\n---\n\n".join(memos))

    def pin(self, memo):
        if self.app.memos.toggle_pin(memo) is not None:
            self.app.after_memo_change()

    def toggle_sticky(self, memo):
        if hasattr(self.app, "sticky_pin_memo"):
            self.app.sticky_pin_memo(memo)
        self.refresh()

    def export(self):
        """지금 보이는 메모(검색 중이면 찾은 것만)를 .md 파일로."""
        from tkinter import filedialog, messagebox
        query = self.query.get().strip()
        memos = [m for _, m in self.app.memos.search(query)]
        if not memos:
            messagebox.showinfo(self.title, "내보낼 메모가 없어요.", parent=self.win)
            return
        path = filedialog.asksaveasfilename(parent=self.win, title="메모 내보내기", defaultextension=".md",
                                            initialfile=f"메모-{time.strftime('%Y%m%d')}.md",
                                            filetypes=[("마크다운", "*.md"), ("텍스트", "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.app.memos.to_markdown(memos))
        except OSError as e:
            messagebox.showerror(self.title, f"저장하지 못했어요: {e}", parent=self.win)
            return
        messagebox.showinfo(self.title, f"메모 {len(memos)}개를 저장했어요.\n{path}", parent=self.win)


# ---------------------------------------------------------------- 계획·회고 --
class PlanWindow(Window):
    """아침: 오늘 가장 중요한 일 3가지 -> 할 일 목록 맨 위에."""
    title = "오늘의 계획"
    topmost = True

    def build(self):
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=16, pady=14)
        body.pack()
        tk.Label(body, text="좋은 아침이에요! 오늘 가장 중요한 일 3가지는?", font=BOLD).pack(anchor="w")
        self.entries = []
        for i in range(3):
            row = tk.Frame(body)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=f"{i + 1}.", font=FONT, width=2).pack(side="left")
            e = tk.Entry(row, font=FONT, width=36)
            e.pack(side="left")
            self.entries.append(e)
        tk.Label(body, text="할 일 목록 맨 위에 넣어 드려요. 비워 둔 칸은 건너뛰어요.", font=SMALL,
                 fg="#777777").pack(anchor="w", pady=(6, 0))
        buttons = tk.Frame(body)
        buttons.pack(anchor="e", pady=(10, 0))
        tk.Button(buttons, text="할 일에 넣기", font=FONT, command=self.submit).pack(side="left", padx=4)
        tk.Button(buttons, text="나중에", font=FONT, command=self.close).pack(side="left")
        w.bind("<Return>", lambda e: self.submit())
        self.entries[0].focus_set()

    def has_unsaved(self):
        return any(e.get().strip() for e in self.entries)

    def submit(self):
        items = [e.get().strip() for e in self.entries if e.get().strip()]
        if items:
            self.app.plan_save(items)
        self.close()


class ReviewWindow(Window):
    """저녁(퇴근): 오늘 요약 + 한 줄 회고 + 기분 -> 일지."""
    title = "오늘의 회고"
    topmost = True
    MOODS = ("좋음", "보통", "아쉬움")

    def build(self):
        w = self.win
        w.resizable(False, False)
        body = tk.Frame(w, padx=16, pady=14)
        body.pack()
        tk.Label(body, text="오늘도 수고했어요!", font=BOLD).pack(anchor="w")
        tk.Label(body, text=self.app.stats.summary(), font=FONT, fg="#555555").pack(anchor="w", pady=(2, 8))
        plan = self.app.journal.day().get("plan")
        if plan:
            tk.Label(body, text="아침 계획: " + " · ".join(plan), font=SMALL, fg="#6d5ba8",
                     wraplength=380, justify="left").pack(anchor="w", pady=(0, 6))
        tk.Label(body, text="오늘 한 줄 회고", font=FONT).pack(anchor="w")
        self.entry = tk.Entry(body, font=FONT, width=44)
        self.entry.insert(0, self.app.journal.day().get("review", ""))
        self.entry.pack(anchor="w", pady=2)
        self.mood = tk.StringVar(value=self.app.journal.day().get("mood", "보통"))
        moods = tk.Frame(body)
        moods.pack(anchor="w", pady=(4, 0))
        tk.Label(moods, text="오늘 기분:", font=FONT).pack(side="left")
        for m, emo in zip(self.MOODS, ("😊 ", "🙂 ", "😕 ")):
            tk.Radiobutton(moods, text=emo + m, value=m, variable=self.mood, font=FONT, cursor="hand2").pack(side="left")
        for idx, m in enumerate(self.MOODS, 1):
            w.bind(f"<Alt-Key-{idx}>", lambda e, val=m: self.mood.set(val))
        buttons = tk.Frame(body)
        buttons.pack(anchor="e", pady=(10, 0))
        tk.Button(buttons, text="저장", font=FONT, width=8, command=self.submit).pack(side="left", padx=4)
        tk.Button(buttons, text="나중에", font=FONT, command=self.close).pack(side="left")
        w.bind("<Return>", lambda e: self.submit())
        self.entry.focus_set()

    def has_unsaved(self):
        return self.entry.get().strip() != self.app.journal.day().get("review", "").strip()

    def submit(self):
        self.app.review_save(self.entry.get().strip(), self.mood.get())
        self.close()


class JournalWindow(Window):
    title = "일지 (계획·회고)"

    def build(self):
        w = self.win
        w.minsize(520, 400)
        top = tk.Frame(w, padx=12, pady=8)
        top.pack(fill="x")
        tk.Button(top, text="☀ 오늘의 계획", font=SMALL, cursor="hand2",
                  command=lambda: self.app.open_window("plan")).pack(side="left", padx=(0, 6))
        tk.Button(top, text="🌙 오늘의 회고", font=SMALL, cursor="hand2",
                  command=lambda: self.app.open_window("review")).pack(side="left", padx=(0, 10))
        tk.Label(top, text="🔎 검색", font=SMALL).pack(side="left")
        self.q_var = tk.StringVar(master=w)
        self.q_entry = tk.Entry(top, textvariable=self.q_var, font=SMALL, width=18)
        self.q_entry.pack(side="left", padx=(4, 4))
        tk.Button(top, text="📋 복사", font=SMALL, cursor="hand2", command=self.copy_all).pack(side="right")
        box = tk.Frame(w, padx=12)
        box.pack(fill="both", expand=True, pady=(0, 10))
        sb = tk.Scrollbar(box, orient="vertical")
        sb.pack(side="right", fill="y")
        self.text = tk.Text(box, font=FONT, wrap="word", padx=12, pady=10, width=56, height=22,
                            yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.config(command=self.text.yview)
        self.q_var.trace_add("write", lambda *_: self.refresh())
        w.bind("<Control-f>", lambda e: (self.q_entry.focus_set(), self.q_entry.select_range(0, "end"), "break")[2])
        w.bind("<Control-F>", lambda e: (self.q_entry.focus_set(), self.q_entry.select_range(0, "end"), "break")[2])
        self.refresh()

    def refresh(self):
        if not self.alive():
            return
        q = self.q_var.get().strip().casefold()
        lines = []
        for date in sorted(self.app.journal.data, reverse=True)[:60]:
            j = self.app.journal.data[date]
            lt = time.strptime(date, "%Y-%m-%d")
            chunk = [f"■ {date} ({DAY_NAMES[lt.tm_wday]})"]
            if j.get("plan"):
                chunk.append("   계획: " + " · ".join(j["plan"]))
            if j.get("review") or j.get("mood"):
                chunk.append(f"   회고: [{j.get('mood', '')}] {j.get('review', '')}")
            block = "\n".join(chunk)
            if q and q not in block.casefold():
                continue
            lines.append(block)
            lines.append("")
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        empty = (f"'{self.q_var.get().strip()}' 검색 결과가 없어요." if q else
                 "아직 기록이 없어요.\n아침엔 '오늘의 계획', 퇴근 때는 '오늘의 회고'를 적으면 여기에 모여요.")
        self.text.insert("1.0", "\n".join(lines) if lines else empty)
        self.text.configure(state="disabled")

    def copy_all(self):
        txt = self.text.get("1.0", "end").strip()
        if txt:
            self.win.clipboard_clear()
            self.win.clipboard_append(txt)


# ---------------------------------------------------------------- 설정 창 --
class SettingsWindow(Window):
    """탭 기반 통합 설정 창 (집중·업무 / 건강·리듬 / 펫·표시 / 인터넷·AI / 화면·백업)."""
    title = "통합 설정"

    def build(self):
        from tkinter import ttk
        from autostart import autostart_enabled
        s = self.app.settings
        w = self.win
        w.minsize(560, 520)
        outer = tk.Frame(w, padx=14, pady=12)
        outer.pack(fill="both", expand=True)

        # 상단 설정 빠른 검색 바 (Ctrl+F)
        sbar = tk.Frame(outer)
        sbar.pack(fill="x", pady=(0, 8))
        tk.Label(sbar, text="🔎 설정 찾기", font=BOLD).pack(side="left")
        self.find_var = tk.StringVar(master=w)
        self.find_entry = tk.Entry(sbar, textvariable=self.find_var, font=FONT, width=26)
        self.find_entry.pack(side="left", padx=(6, 4))
        tk.Button(sbar, text="✕", font=SMALL, width=2, relief="flat", fg="#999999", cursor="hand2",
                  command=self._clear_find).pack(side="left")
        tk.Label(sbar, text="예: 투명도, 포스트잇, 단축키, 테마, AI · Ctrl+S 저장",
                 font=SMALL, fg="#777777").pack(side="right")

        nb = self.nb = ttk.Notebook(outer)
        nb.pack(fill="both", expand=True)
        self.vars = {}
        self._search_items = []                  # [(tab_idx, tab_name, text, widget)]
        self._cur_tab_idx = -1
        self._cur_tab_name = ""

        def make_tab(name):
            frame = tk.Frame(nb, padx=16, pady=12)
            nb.add(frame, text=f"  {name}  ")
            self._cur_tab_idx = len(nb.tabs()) - 1
            self._cur_tab_name = name
            return frame

        def _reg(text, widget=None):
            if text and self._cur_tab_idx >= 0:
                self._search_items.append((self._cur_tab_idx, self._cur_tab_name, text, widget))

        def section(parent, text):
            lb = tk.Label(parent, text=text, font=BOLD)
            lb.pack(anchor="w", pady=(10, 3))
            _reg(text, lb)

        def row(parent):
            f = tk.Frame(parent)
            f.pack(anchor="w", padx=(8, 0), pady=2)
            return f

        def note(parent, text):
            lb = tk.Label(parent, text=text, font=SMALL, fg="#777777", wraplength=500, justify="left")
            lb.pack(anchor="w", padx=(12, 0), pady=(0, 2))
            _reg(text, lb)

        def check(f, key, text):
            v = self.vars[key] = tk.BooleanVar(value=bool(s.get(key, False)))
            cb = tk.Checkbutton(f, text=text, variable=v, font=FONT, cursor="hand2")
            cb.pack(side="left")
            _reg(text, cb)

        def spin(f, key, lo, hi, suffix):
            v = self.vars[key] = tk.StringVar(value=str(s.get(key, lo)))
            tk.Spinbox(f, from_=lo, to=hi, textvariable=v, width=4, font=FONT).pack(side="left")
            lb = tk.Label(f, text=suffix, font=FONT)
            lb.pack(side="left", padx=(2, 10))
            _reg(suffix, lb)

        def radio(parent, key, choices):
            v = self.vars[key] = tk.StringVar(value=str(s.get(key, choices[0][0])))
            f = row(parent)
            for value, label in choices:
                rb = tk.Radiobutton(f, text=label, value=value, variable=v, font=FONT, cursor="hand2")
                rb.pack(side="left", padx=(0, 8))
                _reg(label, rb)

        # ===== 1. 집중 · 업무 =====
        t1 = make_tab("집중 · 업무")
        section(t1, "뽀모도로")
        f = row(t1)
        tk.Label(f, text="집중", font=FONT).pack(side="left")
        spin(f, "pomo_focus", 5, 120, "분")
        tk.Label(f, text="휴식", font=FONT).pack(side="left")
        spin(f, "pomo_break", 1, 60, "분")
        tk.Label(f, text="긴 휴식", font=FONT).pack(side="left")
        spin(f, "pomo_long", 1, 60, "분")
        f = row(t1)
        tk.Label(f, text="하루 목표", font=FONT).pack(side="left")
        spin(f, "goal_pomos", 0, 30, "개 (0 = 끄기)")
        check(row(t1), "pomo_quiet", "집중하는 동안 친구들 조용히")
        check(row(t1), "pomo_auto", "휴식이 끝나면 다음 집중 자동 시작")
        tk.Label(row(t1), text="집중 배경음:", font=FONT).pack(side="left")
        radio(t1, "focus_sound", [(k, label.split(" ")[0]) for k, label in SOUNDS])

        section(t1, "회의 · 딴짓 감지")
        check(row(t1), "meeting_on", "카메라·마이크 사용 시 회의 중으로 감지")
        radio(t1, "meeting_mode", [("hide", "친구들 숨기기"), ("quiet", "조용히만")])
        f = row(t1)
        tk.Label(f, text="회의 제외 앱", font=FONT).pack(side="left")
        self.ignore = tk.Entry(f, font=FONT, width=28)
        self.ignore.insert(0, ", ".join(s["meeting_ignore"]))
        self.ignore.pack(side="left", padx=(6, 0))
        check(row(t1), "distract_on", "집중 중 아래 단어가 맨 앞 창에 있으면 말리기")
        f = row(t1)
        self.words = tk.Entry(f, font=FONT, width=44)
        self.words.insert(0, ", ".join(s["distract_words"]))
        self.words.pack(side="left")

        section(t1, "업무 · 단축키")
        check(row(t1), "todo_sign", "다음 할 일 팻말 들고 다니기")
        check(row(t1), "track_apps", "앱 사용 시간 기록 (이름만)")
        f = row(t1)
        check(f, "hotkeys", "전역 단축키 사용")
        tk.Button(f, text="단축키 지정...", font=SMALL, cursor="hand2", bg="#eef4ff",
                  command=lambda: self.app.open_window("hotkeys")).pack(side="left", padx=(8, 4))
        tk.Button(f, text="단축키 보기", font=SMALL, cursor="hand2",
                  command=lambda: self.app.open_window("shortcuts")).pack(side="left")
        fails = self.app.hotkeys.failed if self.app.hotkeys else []
        if fails:
            binds = self.app.hotkey_bindings() if hasattr(self.app, "hotkey_bindings") else resolve_hotkeys()
            note(t1, "다른 프로그램이 이미 쓰는 중: " + ", ".join(binds.get(fid, fid) for fid in fails))

        # ===== 2. 건강 · 리듬 =====
        t2 = make_tab("건강 · 리듬")
        section(t2, "건강 · 휴식 알림 (자리에 있는 시간 기준)")
        for key, text in (("health_eye", "눈 쉬기"), ("health_water", "물 마시기"), ("health_posture", "자세 바르게")):
            f = row(t2)
            check(f, key + "_on", text)
            tk.Label(f, text="  매", font=FONT).pack(side="left")
            spin(f, key + "_min", 5, 240, "분마다")
        f = row(t2)
        check(f, "typing_on", "손목 휴식: 쉬지 않고")
        spin(f, "typing_min", 10, 180, "분 쓰면")
        f = row(t2)
        check(f, "break_reminder", "오래 일하면 휴식 알림 · 매")
        spin(f, "break_minutes", 10, 240, "분마다")
        f = row(t2)
        tk.Label(f, text="하루 목표 · 물", font=FONT).pack(side="left")
        spin(f, "water_goal", 1, 30, "잔   스트레칭")
        spin(f, "stretch_goal", 1, 30, "번")

        section(t2, "하루 리듬 · 알림")
        f = row(t2)
        check(f, "workday_on", "퇴근 시간")
        self.end = tk.Entry(f, font=FONT, width=6)
        self.end.insert(0, s["workday_end"])
        self.end.pack(side="left", padx=(4, 8))
        check(f, "workday_weekdays", "평일만")
        check(row(t2), "morning_plan", "아침에 '오늘 가장 중요한 일 3가지' 물어보기")
        check(row(t2), "evening_review", "퇴근 때 '오늘 한 줄 회고' 받기")
        check(row(t2), "weekly_report", "금요일 퇴근 때 주간 리포트 만들기")
        f = row(t2)
        check(f, "week_warn", "주 근무 시간 알림 · 한도")
        spin(f, "week_limit", 40, 68, "시간")
        f = row(t2)
        check(f, "habit_remind", "습관 안 했으면 알림 ·")
        self.habit_time = tk.Entry(f, font=FONT, width=6)
        self.habit_time.insert(0, s["habit_time"])
        self.habit_time.pack(side="left", padx=(4, 0))
        check(row(t2), "due_remind", "할 일 마감 하루 전·당일 알림")
        check(row(t2), "heat_suggest", "집중 잘 되는 시간에 뽀모도로 권하기")
        check(row(t2), "workset_suggest", "출근하면 출근 세트 권하기")
        check(row(t2), "moments_on", "시간 반응 (점심·오후 간식·금요일 한마디)")

        # ===== 3. 펫 · 표시 =====
        t3 = make_tab("펫 · 표시")
        section(t3, "펫 투명도 (작업 화면 방해 최소화)")
        f = row(t3)
        self.alpha_var = tk.IntVar(value=int(s.get("pet_alpha", 100)))
        self.alpha_lbl = tk.Label(f, text=f"{self.alpha_var.get()}%", font=BOLD, width=5)
        tk.Scale(f, from_=50, to=100, orient="horizontal", variable=self.alpha_var, showvalue=False,
                 length=220, command=self._preview_alpha).pack(side="left")
        self.alpha_lbl.pack(side="left", padx=(8, 0))
        note(t3, "움직이면 바로 미리 볼 수 있어요 (50% 반투명 ~ 100% 선명).")

        section(t3, "맡은 일 표시 · 행동")
        f = row(t3)
        check(f, "role_tag", "발밑 이름표")
        check(f, "role_ring", "색 고리")
        check(f, "role_hover", "마우스 올리면 설명")
        check(row(t3), "role_tips", "맡은 일 풍선 도움말 번갈아 보여 주기")
        check(row(t3), "desk_dblclick", "바탕화면 빈 곳 더블클릭으로 멈추기·움직이기")
        check(row(t3), "icon_visit", "가끔 바탕화면 아이콘 옆에 놀러 가기")
        check(row(t3), "battle_on", "친구끼리 부딪히면 가끔 한판 승부")

        section(t3, "시스템 · 계절")
        check(row(t3), "hide_fullscreen", "전체 화면(게임·발표)일 때 숨기기")
        check(row(t3), "dnd_sync", "Windows 방해 금지·집중 모드면 알림·혼잣말 쉬기")
        check(row(t3), "idle_slow", "모두 자거나 멈추면 천천히 그리기 (CPU 아끼기)")
        tk.Label(row(t3), text="계절 효과 (산타 모자):", font=FONT).pack(side="left")
        radio(t3, "season", [("auto", "자동 (12월)"), ("on", "항상 켜기"), ("off", "끄기")])
        self.autostart_var = tk.BooleanVar(value=autostart_enabled())
        tk.Checkbutton(row(t3), text="Windows 시작 시 자동 실행", variable=self.autostart_var,
                       font=FONT).pack(side="left")

        # ===== 4. 인터넷 · AI =====
        t4 = make_tab("인터넷 · AI")
        section(t4, "인터넷 · 날씨")
        check(row(t4), "net_on", "인터넷 기능 (구글 검색·웹 크롤링·뉴스)")
        check(row(t4), "weather_on", "날씨 반응 (비 오면 우산 등, 30분마다 Open-Meteo)")

        section(t4, "로컬 AI (Ollama · LM Studio)")
        check(row(t4), "llm_on", "로컬 AI 로 모르는 말 대답 (내 PC localhost 전용)")
        f = row(t4)
        tk.Label(f, text="주소", font=FONT).pack(side="left")
        self.llm_url = tk.Entry(f, font=FONT, width=26)
        self.llm_url.insert(0, s["llm_url"])
        self.llm_url.pack(side="left", padx=(4, 10))
        tk.Label(f, text="모델", font=FONT).pack(side="left")
        self.llm_model = tk.Entry(f, font=FONT, width=14)
        self.llm_model.insert(0, s["llm_model"])
        self.llm_model.pack(side="left", padx=(4, 0))
        note(t4, "모델을 비우면 서버의 첫 모델을 써요. LM Studio 는 http://localhost:1234/v1")

        section(t4, "도구 · 편의")
        check(row(t4), "run_rclick_default", "실행 담당 오른쪽 클릭 = 기본 프로그램 바로 실행")
        check(row(t4), "clip_on", "클립보드 기록 (메모리에만, 민감한 글 자동 제외)")
        check(row(t4), "meeting_notes", "회의 메모 도우미 (시작 때 메모, 끝나면 후속 할 일)")
        f = row(t4)
        check(f, "dl_on", "다운로드 폴더 정리 알림 ·")
        spin(f, "dl_max_gb", 1, 100, "GB /")
        spin(f, "dl_max_files", 50, 5000, "개 넘으면")

        # ===== 5. 화면 · 백업 =====
        t5 = make_tab("화면 · 백업")
        section(t5, "화면 테마 · 출력 가독성")
        radio(t5, "theme", [("high_contrast_dark", "고대비 다크 (눈에 띄게)"),
                            ("high_contrast_light", "고대비 라이트 (선명하게)")])
        v_theme = self.vars["theme"]
        f_th = row(t5)
        for val, text in (("dark", "다크 모드"), ("light", "라이트 모드"), ("auto", "Windows 설정 따름 (자동)")):
            tk.Radiobutton(f_th, text=text, value=val, variable=v_theme, font=FONT).pack(side="left", padx=(0, 10))
        radio(t5, "font_scale", [("normal", "글자 보통"), ("large", "글자 크게 (추천)"), ("xlarge", "글자 아주 크게")])
        radio(t5, "font_family", [("auto", "폰트 자동 (선명한 고딕)"), ("Malgun Gothic", "맑은 고딕"),
                                  ("Noto Sans KR", "Noto Sans KR")])
        note(t5, "저장하면 대화 창·보조 창·펫 말풍선·이름표·알림 팝업과 주간 리포트에 바로 적용돼요.")

        section(t5, "바탕화면 포스트잇 · 알림 · 캡처")
        check(row(t5), "sticky_on", "시작할 때 PC 바탕화면 포스트잇 보이기 (할 일 · 메모 실시간 연동)")
        check(row(t5), "alert_popup", "알림·타이머 팝업 띄우기 (미루기 단추)")
        check(row(t5), "ocr_copy", "캡처에서 글자를 뽑으면 바로 클립보드에 복사")

        section(t5, "창 크기")
        f = row(t5)
        tk.Label(f, text="대화 창  폭", font=FONT).pack(side="left")
        spin(f, "chat_w", 320, 2200, "px  높이")
        spin(f, "chat_h", 300, 1800, "px")
        f = row(t5)
        tk.Label(f, text="다른 창  폭", font=FONT).pack(side="left")
        spin(f, "win_w_pct", 70, 250, "%  높이")
        spin(f, "win_h_pct", 70, 250, "%")
        note(t5, "대화 창은 끌어서 크기를 바꾸면 그 크기를 기억해요. 다른 창은 다음에 열 때 적용돼요.")

        section(t5, "백업 · 안내")
        f = row(t5)
        tk.Button(f, text="기록 백업 · 복원...", font=FONT, cursor="hand2",
                  command=lambda: self.app.open_window("backup")).pack(side="left", padx=(0, 8))
        tk.Button(f, text="시작 가이드 다시 보기", font=FONT, cursor="hand2",
                  command=lambda: self.app.open_window("welcome")).pack(side="left")

        # ----- 하단 오류/저장 바
        self.msg = tk.Label(outer, text=" ", font=SMALL, fg="#c62828")
        self.msg.pack(anchor="w", pady=(6, 0))
        bottom = tk.Frame(outer)
        bottom.pack(fill="x", pady=(4, 0))
        tk.Button(bottom, text="기본값 복원", font=SMALL, cursor="hand2",
                  command=self.reset_defaults).pack(side="left")
        buttons = tk.Frame(bottom)
        buttons.pack(side="right")
        tk.Button(buttons, text="저장", font=FONT, width=9, bg="#eef4ff", cursor="hand2",
                  command=self.save).pack(side="left", padx=4)
        tk.Button(buttons, text="취소", font=FONT, width=9, cursor="hand2", command=self.cancel).pack(side="left")
        self._orig_alpha = int(s.get("pet_alpha", 100))
        self._initial = self._snapshot()
        self._find_cycle = 0
        self.find_var.trace_add("write", lambda *a: self._on_find_change())
        self.find_entry.bind("<Return>", lambda e: self._on_find_change(step=1))
        self.find_entry.bind("<Escape>", self._on_find_escape)
        w.bind("<Control-f>", lambda e: (self.find_entry.focus_set(), self.find_entry.select_range(0, "end"), "break")[2])
        w.bind("<Control-F>", lambda e: (self.find_entry.focus_set(), self.find_entry.select_range(0, "end"), "break")[2])
        w.bind("<Control-s>", lambda e: (self.save(), "break")[1])
        w.bind("<Control-S>", lambda e: (self.save(), "break")[1])
        w.bind("<Control-Return>", lambda e: (self.save(), "break")[1])
        w.bind("<Control-Tab>", lambda e: self._step_tab(1))
        w.bind("<Control-Shift-Tab>", lambda e: self._step_tab(-1))
        for idx in range(5):
            w.bind(f"<Alt-Key-{idx + 1}>", lambda e, i=idx: (self.nb.select(i), "break")[1])

    def _step_tab(self, delta):
        tabs = self.nb.tabs()
        if tabs:
            cur = self.nb.index(self.nb.select())
            self.nb.select((cur + delta) % len(tabs))
        return "break"

    def _clear_find(self):
        self.find_var.set("")
        self.msg.config(text=" ")

    def _on_find_escape(self, _e=None):
        if self.find_var.get():
            self._clear_find()
            return "break"
        return None

    def _on_find_change(self, step=0):
        import theme
        pal = theme.palette(self.theme_mode())
        q = self.find_var.get().strip().casefold()
        if not q:
            self._find_cycle = 0
            self.msg.config(text=" ", fg=pal["warn"])
            return
        hits = [(ti, tn, txt) for ti, tn, txt, _ in self._search_items if q in txt.casefold()]
        if not hits:
            self.msg.config(text=f"'{self.find_var.get().strip()}' 설정을 찾지 못했어요.", fg=pal["warn"])
            return
        tab_order = list(dict.fromkeys((ti, tn) for ti, tn, _ in hits))
        if step:
            self._find_cycle = (self._find_cycle + step) % len(tab_order)
        else:
            self._find_cycle = 0
        ti, tn = tab_order[self._find_cycle % len(tab_order)]
        self.nb.select(ti)
        sample = next(txt for t_i, _, txt in hits if t_i == ti)
        more = f" · Enter로 다른 탭({len(tab_order)}개 탭)" if len(tab_order) > 1 else ""
        self.msg.config(text=f"🔎 [{tn}] 탭 — '{sample[:34]}' 외 {len(hits)}개 일치{more}", fg=pal["ok"])
        return "break"

    def reset_defaults(self):
        from tkinter import messagebox
        import config
        if not messagebox.askyesno("통합 설정", "모든 설정을 처음 추천 기본값으로 되돌릴까요?\n('저장'을 누르면 적용돼요)",
                                   parent=self.win):
            return
        d = config.DEFAULT_SETTINGS
        for key, var in self.vars.items():
            if key in d:
                var.set(bool(d[key]) if isinstance(var, tk.BooleanVar) else str(d[key]))
        self.alpha_var.set(int(d.get("pet_alpha", 100)))
        self._preview_alpha(self.alpha_var.get())
        for ent, key in ((self.end, "workday_end"), (self.habit_time, "habit_time"),
                         (self.llm_url, "llm_url"), (self.llm_model, "llm_model")):
            ent.delete(0, "end")
            ent.insert(0, str(d.get(key, "")))
        self.words.delete(0, "end")
        self.words.insert(0, ", ".join(d.get("distract_words", ())))
        self.ignore.delete(0, "end")
        self.ignore.insert(0, ", ".join(d.get("meeting_ignore", ())))
        self.msg.config(text="기본값으로 되돌렸어요. '저장'을 누르면 적용돼요.")

    def _preview_alpha(self, val):
        pct = int(float(val))
        self.alpha_lbl.config(text=f"{pct}%")
        self.app.settings["pet_alpha"] = pct
        for p in self.app.pets:
            p.apply_alpha()

    def _snapshot(self):
        return (
            {k: v.get() for k, v in self.vars.items()},
            self.alpha_var.get(),
            self.autostart_var.get(),
            self.end.get(),
            self.habit_time.get(),
            self.llm_url.get(),
            self.llm_model.get(),
            self.words.get(),
            self.ignore.get(),
        )

    def has_unsaved(self):
        return hasattr(self, "_initial") and self._snapshot() != self._initial

    def cancel(self):
        self.close_if_safe()

    def close(self):
        if getattr(self, "_saved", False) is False and hasattr(self, "_orig_alpha"):
            self.app.settings["pet_alpha"] = self._orig_alpha
            for p in self.app.pets:
                p.apply_alpha()
        super().close()

    def save(self):
        from autostart import autostart_enabled, set_autostart
        new = {}
        str_keys = {"focus_sound", "meeting_mode", "season", "theme", "font_scale", "font_family"}
        for key, v in self.vars.items():
            if isinstance(v, tk.BooleanVar):
                new[key] = bool(v.get())
            elif key in str_keys:
                new[key] = v.get()
            else:
                try:
                    new[key] = int(v.get())
                except ValueError:
                    self.msg.config(text="숫자를 확인해 주세요")
                    return
        new["pet_alpha"] = max(50, min(100, int(self.alpha_var.get())))
        if time_today(self.end.get()) is None:
            self.msg.config(text="퇴근 시간은 18:00 처럼 적어 주세요")
            return
        new["workday_end"] = self.end.get().strip()
        if time_today(self.habit_time.get()) is None:
            self.msg.config(text="습관 알림 시간은 20:00 처럼 적어 주세요")
            return
        new["habit_time"] = self.habit_time.get().strip()
        import llm                                    # 대화 창 쪽 모듈 (설정 창을 열 때만 필요)
        try:
            new["llm_url"] = llm.check_url(self.llm_url.get())[0]
        except Exception as e:
            self.msg.config(text=str(e))
            return
        new["llm_model"] = self.llm_model.get().strip()
        split = lambda s: [x.strip() for x in s.replace("\n", ",").split(",") if x.strip()][:50]
        new["distract_words"] = split(self.words.get())
        new["meeting_ignore"] = split(self.ignore.get())
        for key, lo, hi in (("chat_w", 320, 2200), ("chat_h", 300, 1800), ("win_w_pct", 70, 250),
                            ("win_h_pct", 70, 250), ("break_minutes", 10, 240),
                            ("water_goal", 1, 30), ("stretch_goal", 1, 30)):
            new[key] = max(lo, min(hi, new[key]))
        if bool(self.autostart_var.get()) != autostart_enabled():
            set_autostart(bool(self.autostart_var.get()))
        self._saved = True
        self.app.apply_settings(new)
        self.close()
