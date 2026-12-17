"""
데스크톱 펫 - 화면 맨 위(항상 위)에서 돌아다니는 캐릭터 친구들 + 오프라인 챗봇 비서.

실행: pythonw pet.pyw  (또는 파일 더블클릭) / exe 빌드: python build.py

이 파일은 진입점과 App 의 뼈대(초기화, 매 틱 루프, 1초 일, 단축키, 종료)만 가짐.
나머지는 모듈로 나뉘어 있음:

  winapi.py     Win32 도우미 (창 목록, 모니터, 입력 없는 시간, 전체 화면)
  config.py     저장 파일 위치, 기본 설정, 상수, 계절·밤
  art.py        도트·캐릭터 그림, 그룹, 캐릭터별 애니메이션, 성장 단계, 효과 그림
  petbody.py    Pet: 펫 한 마리 (움직임, 말풍선, 곡예, 술래잡기, 오른쪽 클릭 메뉴)
  toys.py       Ball, Battle
  autostart.py  Windows 시작 시 실행, 한 번만 실행
  app_tray.py   TrayMixin   트레이 메뉴, 설정 저장/적용, 보조 창 열기
  app_focus.py  FocusMixin  뽀모도로, 조용히, 회의, 목표, 건강 알림, 퇴근, 타임박싱, 습관
  app_work.py   WorkMixin   메모, 할 일, 계획/회고, 리포트, 할 일 알림, 다운로드 정리
  app_tools.py  ToolsMixin  프로그램 실행, bash, 인터넷(검색·크롤링·뉴스), 캡처
  app_fun.py    FunMixin    빠른 타이머, 물·스트레칭, 시간·날씨 반응, 글귀, 맡은 일 풍선
  app_pets.py   PetsMixin   전투, 역할, 대화, 그룹, 저장/불러오기, 펫 추가·제거
  (그 밖에 chatbot / productivity / extras / programs / shell / net / capture / phrases / fun)
"""
import os
import sys

from config import APP_NAME

# 콘솔 없이(pythonw / exe) 실행되면 stderr가 없으므로 오류를 로그 파일로 남김 (다른 모듈을 불러오기 전에)
if sys.stderr is None or sys.stdout is None:
    _logdir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP_NAME)
    os.makedirs(_logdir, exist_ok=True)
    _log = open(os.path.join(_logdir, "error.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log

import queue  # noqa: E402  (아래는 모두 로그 설정 뒤에 불러옴)
import random  # noqa: E402
import time  # noqa: E402
import tkinter as tk  # noqa: E402
import tkinter.font as tkfont  # noqa: E402
import traceback  # noqa: E402
import winsound  # noqa: E402

import alerts  # noqa: E402
import backup  # noqa: E402
import desktop  # noqa: E402
import extras as ex  # noqa: E402
import fun  # noqa: E402
import licensing  # noqa: E402
import phrases as ph  # noqa: E402
import productivity as prod  # noqa: E402
import programs as pg  # noqa: E402
import sticky  # noqa: E402
import theme  # noqa: E402

from winapi import (HWND_TOPMOST, SWP_NOACTIVATE, SWP_NOMOVE, SWP_NOSIZE, all_monitors,  # noqa: E402
                    enum_windows, fullscreen_monitor, idle_seconds, monitor_info, user32)
from config import (AWAY_SECONDS, BREAK_COUNTS_SECONDS, DEFAULT_SETTINGS, HEALTH,  # noqa: E402
                    ROLE_TIP_SECONDS, SETTINGS_FILE, season_now)
from art import (CROWN, CROWN_PAL, HEART, HEART_PAL, NOTE, NOTE_PAL, SPR_H, STAR, STAR_PAL,  # noqa: E402
                 SLOW_STEP, TICK, build_fx_images, grid_image, trim_char_cache)
from toys import Ball  # noqa: E402
from autostart import RESTART_FLAG, already_running, is_main_running, relaunch, release_mutex  # noqa: E402
from app_tray import TrayMixin  # noqa: E402
from app_focus import FocusMixin  # noqa: E402
from app_work import WorkMixin  # noqa: E402
from app_tools import ToolsMixin  # noqa: E402
from app_fun import FunMixin  # noqa: E402
from app_pets import PetsMixin  # noqa: E402


# ---------------------------------------------------------------- 앱 -------
class App(TrayMixin, FocusMixin, WorkMixin, ToolsMixin, FunMixin, PetsMixin):
    def __init__(self, license_info=None):
        self.license_info = license_info or licensing.evaluate_license(consume_run=False)
        self._lic_win = None
        self.root = tk.Tk()
        self.root.withdraw()
        self.settings = self.load_settings()
        self.font = tkfont.Font(root=self.root, **theme.bubble_font_opts(self.font_scale(), self.font_family(), self.root))
        self.tag_font = tkfont.Font(root=self.root, **theme.tag_font_opts(self.font_scale(), self.font_family(), self.root))   # 발밑 이름표
        self.crown_img = grid_image(CROWN, CROWN_PAL, 3)
        self.umbrella_img = grid_image(fun.UMBRELLA, fun.UMBRELLA_PAL, 3)
        self.heart_img = grid_image(HEART, HEART_PAL, 3)
        self.star_imgs = (grid_image(STAR, STAR_PAL, 3), grid_image(STAR, STAR_PAL, 5))
        self.note_img = grid_image(NOTE, NOTE_PAL, 3)
        self.fx_imgs = build_fx_images()          # 캐릭터별 특기·걸음 효과
        sm = user32.GetSystemMetrics
        self.virtual = (sm(76), sm(77), sm(76) + sm(78), sm(77) + sm(79))
        self.windows, self.z_index = [], {}
        self.refresh_windows()
        self.pets = []
        self.balls = []
        self.battles = []
        self.visible = True
        self.closed = False
        self.sticky_only = False
        self.tasks = queue.Queue()        # 트레이 스레드 -> tk 스레드
        self.hat_on = season_now(self.settings["season"])
        self.fullscreen = None            # 전체 화면 창이 있는 모니터 영역
        self.alerts = alerts.Alerts(self)  # 알림 팝업 (미루기 단추)
        self.frozen = False               # 바탕화면 더블클릭으로 멈춤
        self.slow = False                 # 모두 쉬는 중: 틱을 느리게
        self.dnd = False                  # Windows 방해 금지 중
        self.llm_task = None              # 로컬 AI 에게 묻는 중
        self.desk = desktop.DesktopDoubleClick(lambda: self.tasks.put(self.toggle_freeze))
        if self.settings["desk_dblclick"]:
            self.desk.start()
        self.last_alert = None            # 마지막으로 울린 알림 {kind, text, time} — '5분 뒤에 다시 알려줘'
        # 자리 비움 / 휴식 알림
        self.away, self.away_since = False, 0.0
        self.active_start = time.time()
        self.next_break = self.active_start + self.settings["break_minutes"] * 60
        # 9. 뽀모도로: phase = None / "focus" / "break" / "long"
        self.pomo_phase, self.pomo_end, self.pomo_paused = None, 0.0, None
        self.pomo_holder = None           # 타이머 팻말을 든 친구
        # 10. 할 일 알림
        self.reminders = self.load_reminders()
        self.reminder_form = None
        self.last_second = 0.0
        # 생산성: 통계·할 일·단축키·건강 알림·퇴근
        self.stats = prod.Stats()
        self.todos = prod.TodoList()
        self.pomo_task = None              # 지금 집중 중인 할 일 id
        self.chats = {}                    # 펫 -> 대화 창
        self.ui_windows = {}               # 열린 보조 창 (종류별 하나)
        self.health = {k: 0 for k in HEALTH}   # 자리에 있던 초 (종류별)
        self.last_distract = {}            # 딴짓 단어별 마지막 경고 시각
        self.sec = 0                       # 1초 단위 카운터
        self.memos = prod.MemoStore()      # 3. 빠른 메모
        self.memo_holder = None            #    메모지를 든 친구
        self.stickies = sticky.StickyManager(self)  # 바탕화면 포스트잇 (할 일·메모 양방향 연동)
        self.journal = prod.Journal()      # 4. 아침 계획 / 저녁 회고
        self.meeting = False               # 1. 회의 중 (카메라·마이크 사용)
        self.meeting_apps = []
        self.meeting_seen = 0              #    켜짐/꺼짐이 몇 번 연속 보였는지 (깜빡임 무시)
        self.typing_secs = 0               # 8. 쉬지 않고 입력한 초
        self.sound = "off"                 # 7. 지금 틀고 있는 배경음
        # ---- 추가 생산성 (extras.py)
        self.habits = ex.HabitStore()
        self.launcher = ex.Launcher()
        self.phrases = ph.PhraseStore()    # 명언·영어 회화·책 제목
        self.timers, self.timer_seq = [], 0  # 빠른 타이머 [{id, label, end, secs, pet}]
        self.weather = None                # 마지막 날씨 {temp, name, kind, ...}
        self.weather_at = 0.0
        self.weather_mood = None
        self.weather_task = None
        self.phrase_at = time.time()       # 마지막으로 보여 준 시각
        self.picker = None                 # 캡처 영역을 고르는 중
        self.capturing = False
        self.ocr_task = None               # 뒤에서 하는 글자 추출
        self.net_task = None               # 뒤에서 하는 크롤링·뉴스 (한 번에 하나)
        self.bash_job = None               # 대화에서 시킨 bash 명령 (한 번에 하나)
        self.programs = pg.ProgramStore()  # 실행 담당이 실행할 프로그램
        self.clip = ex.Clipboard(self)
        self.meeting_rec, self.meeting_done = {}, {}
        self.best_slots, self.best_slots_at = [], 0.0
        self.block_task = None             # 지금 시간 블록의 할 일 (Ctrl+Alt+P 로 바로 집중)
        self.hotkeys = None
        if self.settings["hotkeys"]:
            self.start_hotkeys()
        # 저장된 친구들을 불러와 '캐릭터 수'(기본 3)만큼 내보냄.
        # 많으면 나머지는 쉬게 하고, 모자라면 쉬던 친구 -> 새 캐릭터 순으로 채움
        # 고른 그룹이 아닌 친구는 쉬게 함 (그룹을 다시 고르면 돌아옴)
        active, self.resting = self.load()
        n = self.settings["pet_count"]
        allowed = set(self.char_list())
        mine = [d for d in active if d["species"] in allowed]
        self.resting = mine[n:] + [d for d in active if d["species"] not in allowed] + self.resting
        spawn = [(None, d) for d in mine[:n]]
        while len(spawn) < n:
            d = self.take_resting()
            if d is None:
                break
            spawn.append((None, d))
        planned = {d["species"] for _, d in spawn}
        for name in self.char_list():
            if len(spawn) >= n:
                break
            if name not in planned:
                spawn.append((name, None))
        self.restoring = True                  # 다 불러오기 전엔 저장하지 않음
        for i, (name, d) in enumerate(spawn):
            self.root.after(i * 600, lambda n=name, d=d: self.add_pet(n, d, count=False))
        self.root.after(len(spawn) * 600 + 200, self.done_restoring)
        self.n = 0
        self.tray = self.make_tray()
        self.tray.run_detached()
        self.root.after(200, self.stickies.start)        # 바탕화면 포스트잇으로 바로 출발
        self.root.after(1500, self.welcome)
        self.root.after(20000, self.warm_llm)          # 로컬 AI 를 켜 두었으면 모델을 미리 올려 둠
        self.root.after(TICK, self.loop)

    def welcome(self):
        lic = getattr(self, "license_info", None) or {}
        trial_hint = ""
        if lic.get("status") == "trial" and (lic.get("remaining") or 0) <= 5:
            trial_hint = f"\n(무료 체험 {lic.get('remaining', 0)}회 남음 · 트레이 → 라이선스 등록)"
        if not self.settings.get("welcomed", False):
            self.open_window("welcome")
            if trial_hint:
                try:
                    self.tray.notify(f"무료 체험이 {lic.get('remaining', 0)}회 남았어요.\n"
                                     "트레이 메뉴 '라이선스'에서 정품 키를 등록할 수 있어요.", "데스크톱 펫")
                except Exception:
                    pass
            return
        try:
            self.tray.notify("펫을 클릭하면 대화(Ctrl+Alt+C), 오른쪽 클릭하면 메뉴예요.\n"
                             "단축키는 Ctrl+Alt+K, 명령 팔레트는 Ctrl+Alt+Space!" + trial_hint, "데스크톱 펫")
        except Exception:
            pass

    def toggle_visible(self):
        self.set_visible(not self.visible)

    def set_visible(self, on):
        self.visible = on
        for p in self.pets:
            p.set_visible(on and not p.auto_hidden)
        for b in self.balls:
            b.set_visible(on and not self.in_fullscreen(b.x, b.y))
        self.tray.update_menu()

    # ----- 1. 전체 화면이면 숨기기
    def in_fullscreen(self, x, y):
        f = self.fullscreen
        return bool(f) and f[0] <= x < f[2] and f[1] <= y < f[3]

    def check_fullscreen(self):
        self.fullscreen = fullscreen_monitor() if self.settings["hide_fullscreen"] else None
        for p in self.pets:
            hide = self.in_fullscreen(*p.center()) or self.meeting_hide()
            if hide != p.auto_hidden:
                p.auto_hidden = hide
                p.set_visible(self.visible and not hide)
        for b in self.balls:
            hide = self.in_fullscreen(b.x, b.y) or self.meeting_hide()
            if hide != b.hidden and self.visible:
                b.set_visible(not hide)

    # ----- 2. 자리 비움 / 휴식 알림
    def check_away(self):
        idle, now = idle_seconds(), time.time()
        if not self.away and idle >= AWAY_SECONDS:
            self.away, self.away_since = True, now - idle
            for bt in list(self.battles):
                bt.cancel()
            for p in self.pets:
                if p.chase:
                    p.chase.end_chase()
                    p.end_chase()
                if p.state == "ground" and p.act not in ("trick", "dizzy"):
                    p.ball = None
                    p.act, p.act_ticks, p.away_sleep = "sleep", 10**6, True
                    p.say("Zzz...", 10**6)
        elif self.away and idle < 2:
            self.away = False
            if now - self.away_since >= BREAK_COUNTS_SECONDS:      # 충분히 쉬었음
                self.active_start = now
                self.next_break = now + self.settings["break_minutes"] * 60
                self.reset_health()                               # 눈·물·자세 알림도 새로
            sleepers = [p for p in self.pets if p.away_sleep]
            for p in sleepers:
                p.away_sleep = False
                if p.act == "sleep":
                    p.clear_bubble()
                    p.act, p.act_ticks = "happy", 50
            greeters = [p for p in sleepers if not p.auto_hidden] or sleepers
            random.shuffle(greeters)
            for i, p in enumerate(greeters[:3]):
                p.say(["어서 와!", "보고 싶었어!", "왔다~!"][i] if i else
                      random.choice(["어서 와!", "다녀왔어?", "기다렸어!"]), 70)
        elif (not self.away and self.settings["break_reminder"]
                and self.pomo_phase is None and now >= self.next_break):
            self.break_reminder(int((now - self.active_start) / 60))
            self.next_break = now + 15 * 60                        # 안 쉬면 15분 뒤 다시

    def break_reminder(self, minutes):
        shown = [p for p in self.pets if not p.auto_hidden and p.state == "ground"
                 and p.act not in ("sleep",)]
        if not shown:
            shown = [p for p in self.pets if not p.auto_hidden]
        random.shuffle(shown)
        for i, p in enumerate(shown[:3]):
            if p.act == "sleep":
                p.act, p.act_ticks = "idle", 30
            p.start_trick(random.choice(["spin", "handstand", "flip"]))
            if i == 0:                       # 곡예 이름 말풍선 대신 휴식 메시지
                p.say(f"{minutes}분째 일했어요! 잠깐 쉬어요~", 200)
            else:
                p.say(random.choice(["스트레칭!", "물 한 잔 마셔요~", "기지개 쭉~"]), 120)
        try:
            self.tray.notify(f"{minutes}분 동안 쉬지 않았어요. 잠깐 일어나서 스트레칭해요!",
                             "데스크톱 펫 - 휴식 시간")
        except Exception:
            pass

    # ----- 6. 공
    def spawn_ball(self):
        if len(self.balls) >= 3:
            return
        if not self.visible:
            self.set_visible(True)
        _, (L, T, R, B) = monitor_info(0, 0)
        b = Ball(self, random.uniform(L + 200, R - 200), T + 60,
                 random.uniform(-7, 7), random.uniform(-2, 2))
        self.balls.append(b)
        for p in self.pets:
            p.keep_on_top()
        self.call_ball_friends(b)
        self.tray.update_menu()

    def remove_ball(self, b):
        if b in self.balls:
            self.balls.remove(b)
            b.win.destroy()
            for p in self.pets:
                if p.ball is b:
                    p.stop_ball()
        self.tray.update_menu()

    def clear_balls(self):
        for b in list(self.balls):
            self.remove_ball(b)

    def call_ball_friends(self, b, n=2):
        """공 근처의 한가한 친구들을 불러 공을 쫓게 함."""
        if self.away:
            return
        chasing = sum(1 for p in self.pets if p.ball is b)
        free = [p for p in self.pets if p.state == "ground" and not p.ball and not p.chase
                and not p.auto_hidden and p.act in ("idle", "walk", "happy")]
        free.sort(key=lambda p: abs(p.center()[0] - b.x) + abs(p.center()[1] - b.y))
        for p in free[:max(0, n - chasing)]:
            if abs(p.center()[0] - b.x) + abs(p.center()[1] - b.y) < 2500:
                p.start_ball(b)

    # ----- 10. 계절
    def set_season(self, mode):
        self.settings["season"] = mode
        self.save_settings()
        hat = self.hat_on = season_now(mode)
        for p in self.pets:
            p.set_hat(hat)
        self.tray.update_menu()

    # ----- 9. 뽀모도로
    POMO_LABEL = {"focus": "집중", "break": "휴식", "long": "긴 휴식"}

    # ----- 1초마다
    def second_tick(self):
        self.sec += 1
        if self.sec % 5 == 0:
            self.check_meeting()                        # 1. 회의 감지
            self.check_dnd()                            # Windows 방해 금지
        self.pomo_tick()
        self.check_reminders()
        self.alerts.tick()                              # 전체 화면이 끝나면 기다리던 팝업
        idle = idle_seconds()
        present = idle < AWAY_SECONDS
        if present:
            now = time.time()
            if self.stats.mark_present(now, idle):      # 출퇴근 기록 (오늘 첫 사용 = 출근)
                self.root.after(1500, self.on_first_presence)
            self.check_health()
            if self.sec % 5 == 0:
                self.check_foreground(5)
            if self.sec % 60 == 0:
                self.stats.add("active_min")
                self.check_week_hours()                 # 주 근무 시간 알림
                self.check_due()                        # 마감 알림
                self.check_habits()                     # 습관 저녁 알림
                self.check_heat_suggest()               # 집중 잘 되는 시간
            if self.sec % 7200 == 60:
                self.check_downloads()                  # 다운로드 폴더 (2시간마다)
            self.check_morning()                        # 4. 아침 계획
        if self.pomo_phase == "focus" and self.pomo_paused is None:
            self.stats.add_focus_second(time.time())    # 시간대별 집중 (히트맵)
        self.check_timebox()                            # 오늘 일정 블록
        if self.settings["clip_on"]:
            self.clip.poll()                            # 클립보드 기록
        self.check_typing(idle)                         # 8. 손목 휴식
        if self.meeting and self.sec % 60 == 0:
            self.stats.add("meeting_min")
        # 6. 할 일에 집중한 시간 쌓기
        if self.pomo_phase == "focus" and self.pomo_paused is None and self.pomo_task:
            it = self.todos.get(self.pomo_task)
            if it and not it["done"]:
                it["secs"] = it.get("secs", 0) + 1
                self.stats.add_task(it["text"], 1)
                if self.sec % 30 == 0:
                    self.todos.save()
        self.update_sound()                             # 7. 집중 배경음
        if self.memos.items and self.memo_holder not in self.pets:   # 3. 메모 맡을 친구
            self.memo_holder = self.pick_holder()
        self.check_workday()
        self.update_sign()
        if self.sec % ROLE_TIP_SECONDS == 0:
            self.role_tip()                             # 맡은 일 풍선 도움말
        self.phrase_tip()                               # 명언·영어 회화·책 제목
        self.timer_tick()                               # 빠른 타이머
        if self.sec % 60 == 30:
            self.check_moments()                        # 점심·간식·금요일 한마디
        if self.sec % 60 == 5:
            self.check_weather()                        # 30분마다 날씨
        if self.sec % 3600 == 20:
            self.daily_backup()                         # 하루 한 번 기록 백업
        if self.sec % 60 == 0:
            self.stats.save()
            self.todos.rollover()
        if self.sec % 30 == 0:
            self.refresh_windows_ui()
            for kind in ("habits", "timebox"):
                w = self.ui_windows.get(kind)
                if w and w.alive():
                    w.refresh()
        if self.pomo_phase and self.sec % 5 == 0:
            self.tray.update_menu()            # 트레이 메뉴의 남은 시간 갱신
        for w in list(self.chats.values()):    # 대화 창 실행 상태 바 갱신
            if w.alive() and hasattr(w, "update_status"):
                w.update_status()

    # ----- 2. 단축키
    def start_hotkeys(self):
        self.stop_hotkeys()
        self.hotkeys = prod.Hotkeys(lambda aid: self.tasks.put(lambda: self.on_hotkey(aid)),
                                    self.hotkey_bindings())
        self.hotkeys.start()
        self.hotkeys.ready.wait(2)

    def stop_hotkeys(self):
        if self.hotkeys:
            self.hotkeys.stop()
            self.hotkeys = None

    def on_hotkey(self, key):
        alias = {"C": "chat", "P": "pomo", "R": "reminder", "H": "visible", "F": "freeze",
                 "X": "capture", "L": "todo", "S": "stats", "M": "memo", "W": "workset",
                 "Space": "launcher", "V": "clip", "T": "timebox", "K": "shortcuts", "N": "sticky"}
        aid = alias.get(key, key)
        if aid == "chat":
            self.open_super_chat()
        elif aid == "pomo":
            if self.pomo_phase is None:
                self.pomo_start(task=self.block_task)    # 지금 시간 블록의 일이 있으면 그 일로
            else:
                self.pomo_toggle_pause()
                h = self.pomo_holder
                if h:
                    h.say("일시정지!" if self.pomo_paused is not None else "다시 시작!", 40)
        elif aid == "reminder":
            self.open_window("reminder")
        elif aid == "visible":
            self.toggle_visible()
        elif aid == "freeze":
            self.toggle_freeze()
        elif aid == "capture":
            self.start_capture()
        elif aid == "todo":
            self.open_window("todo")
        elif aid == "stats":
            self.open_window("stats")
        elif aid == "memo":
            self.open_window("memo")
        elif aid == "workset":
            self.open_workset()
        elif aid == "launcher":
            self.open_window("launcher")
        elif aid == "clip":
            self.open_window("clip")
        elif aid == "timebox":
            self.open_window("timebox")
        elif aid == "shortcuts":
            self.open_window("shortcuts")
        elif aid == "sticky":
            self.sticky_new_memo()

    def notify(self, text, title="데스크톱 펫"):
        try:
            self.tray.notify(text, title)
        except Exception:
            pass

    def work_area(self, x, y):
        return monitor_info(x, y)[1]

    def refresh_windows(self):
        self.windows = enum_windows()
        self.z_index = {h: i for i, (h, _) in enumerate(self.windows)}

    def occluded(self, idx, x, top):
        """idx번 창의 (x, top) 지점을 더 앞의 창이 가리고 있는가."""
        return self.occluded_pt(idx, x, top + 3)

    def occluded_pt(self, idx, x, y):
        for j in range(idx):
            l, t, r, b = self.windows[j][1]
            if l <= x <= r and t <= y <= b:
                return True
        return False

    def find_side(self, x, y, nx, d, exclude, pet):
        """(x, y)에서 d 방향으로 걷다가 nx까지 가는 사이에 부딪히는 창 옆면.
        반환: (hwnd, 옆면 x, rect, 붙을 y) 또는 None."""
        SPR_W, SPR_H, CORNER = pet.sw, pet.sh, pet.corner   # 펫 크기(성장 단계)별
        front, nfront = x + d * SPR_W / 2, nx + d * SPR_W / 2
        lo, hi = min(front, nfront), max(front, nfront)
        for i, (h, (l, t, r, b)) in enumerate(self.windows):
            if h == exclude:
                continue
            sx = l if d > 0 else r
            if not lo <= sx <= hi:
                continue
            if t > y - SPR_H - 40 or b < y - SPR_H:  # 낮은 창이거나 발보다 한참 위에 떠 있음
                continue
            sy = min(y, b) - CORNER                  # 창 아래가 살짝 떠 있으면 폴짝
            if self.occluded_pt(i, sx + (3 if d > 0 else -3), sy):
                continue
            return h, sx, (l, t, r, b), sy
        return None

    def find_landing(self, x, y0, y1):
        _, work = monitor_info(x, y0)
        best = ("floor", None, work[3], None) if y1 >= work[3] else None
        for i, (hwnd, rect) in enumerate(self.windows):
            l, t, r, b = rect
            if not (l + 6 <= x <= r - 6 and y0 <= t <= y1):
                continue
            if best and t >= best[2]:
                continue
            mon, _ = monitor_info(x, t + 1)
            if t < mon[1] + SPR_H:      # 최대화 창 위는 화면 밖이라 패스
                continue
            if not self.occluded(i, x, t):
                best = ("win", hwnd, t, rect)
        return best

    def loop(self):
        self.n += 1
        try:
            while True:
                try:
                    task = self.tasks.get_nowait()
                except queue.Empty:
                    break
                task()
            if self.closed:
                return
            now = time.time()
            if now - self.last_second >= 1:     # 1초마다: 타이머·알림·기록 (숨겨져 있어도)
                self.last_second = now
                self.second_tick()
            if not self.visible:
                self.root.after(TICK * 5, self.loop)
                return
            if self.n % 5 == 0:
                self.refresh_windows()
            if self.n % 30 == 0 or (self.slow and self.n % 8 == 0):   # 1초마다: 전체 화면·자리 비움 확인
                self.check_fullscreen()
                self.check_away()
            if self.n % 70 == 0:                # 겹치는 순서: 공 < 펫
                for w in [b.win for b in self.balls]:
                    h = user32.GetParent(w.winfo_id()) or w.winfo_id()
                    user32.SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0,
                                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
                for p in self.pets:
                    p.keep_on_top()
            if self.n % 1000 == 0:              # 30초마다 자동 저장
                self.save()
            if self.n % 2000 == 0:              # 1분쯤마다: 오래 안 쓴 변형 그림 비우기
                for p in self.pets:
                    p.trim_caches(300)
                trim_char_cache(600)
            if self.n % 18000 == 0 and self.settings["season"] == "auto":
                if season_now("auto") != self.hat_on:   # 달이 바뀌었으면 모자 반영
                    self.set_season("auto")
            if not self.away and not self.quiet() and random.random() < 1 / 1500:
                self.start_chase()                              # 가끔 저절로 술래잡기
            if (self.n % 300 == 150 and self.settings.get("icon_visit", True) and not self.away
                    and not self.quiet() and not self.meeting and random.random() < 0.04):
                self.icon_visit()                               # 가끔 바탕화면 아이콘 구경 (평균 4분쯤)
            if self.n % 20 == 0 and not self.quiet() and random.random() < 0.3:
                # 공 근처 친구 부르기
                for b in self.balls:
                    if not b.hidden:
                        self.call_ball_friends(b)
            skip = SLOW_STEP - 1 if self.slow else 0     # 느린 틱: 건너뛴 시간만큼 셈을 당김
            if self.frozen:                     # 멈춤: 말풍선 시간만 흐름
                for p in self.pets:
                    if not p.auto_hidden:
                        p.skip_ticks(skip, bubble_only=True)
                        p.tick_bubble()
                        p.update_tag()
                self.next_tick()
                return
            for b in list(self.balls):
                if not b.hidden:
                    b.update()
            for p in list(self.pets):
                if p.auto_hidden:
                    continue
                p.skip_ticks(skip, bubble_only=p.frozen)
                if p.frozen:                        # 이 친구만 얼음
                    p.tick_bubble()
                    p.update_tag()
                else:
                    p.update()
                if p.battle_cool > 0:
                    p.battle_cool -= 1
            for bt in list(self.battles):       # 전투는 펫들이 움직인 뒤에 진행
                if not bt.update() and bt in self.battles:
                    self.battles.remove(bt)
        except Exception:
            traceback.print_exc()
        self.next_tick()

    def next_tick(self):
        """다음 틱 예약. 모두 자거나 멈춰 있으면 느리게 (그림을 덜 그려 CPU 를 아낌)."""
        try:
            self.slow = self.settings.get("idle_slow", True) and self.all_resting()
        except Exception:
            self.slow = False
        self.root.after(TICK * SLOW_STEP if self.slow else TICK, self.loop)

    def all_resting(self):
        """움직이는 것이 하나도 없음 (펫은 자거나 얼음, 공은 멈춤, 싸움 없음)."""
        if self.battles:
            return False
        for b in self.balls:
            if not b.hidden and (b.state in ("air", "drag") or b.vx):
                return False
        for p in self.pets:
            if p.auto_hidden or p.frozen or self.frozen:
                continue
            if not p.resting():
                return False
        return True

    def quit(self, keep_stickies=True):
        if not getattr(self, "no_save", False):      # 백업을 되살린 뒤 다시 시작할 땐 덮어쓰지 않음
            if not getattr(self, "sticky_only", False):
                self.save()
            self.stats.save(force=True)
            if getattr(self, "stickies", None):
                for w in list(self.stickies.windows.values()):
                    if w and w.alive() and w.rec.get("kind") == "memo":
                        w._flush_memo_edit()
                self.stickies.save()
        if self.bash_job:
            self.bash_job.kill()
        self.stop_net()
        self.stop_hotkeys()
        self.desk.stop()
        self.alerts.close_all()
        try:
            winsound.PlaySound(None, 0)                 # 배경음 끄기
        except Exception:
            pass
        self.closed = True
        try:
            if getattr(self, "tray", None):
                self.tray.stop()
        except Exception:
            pass
        self.tray = None

        # 펫 종료 시 열려 있는 바탕화면 포스트잇은 그대로 유지 (포스트잇 전용 모드 전환)
        stickies = getattr(self, "stickies", None)
        has_open_stickies = bool(
            keep_stickies and stickies and stickies.visible
            and any(w and w.alive() for w in stickies.windows.values())
        )
        if has_open_stickies and not getattr(self, "sticky_only", False):
            self._enter_sticky_only()
            return

        if stickies:
            stickies.close_all()
        release_mutex()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _enter_sticky_only(self):
        """펫·트레이·보조 창만 정리하고 바탕화면 포스트잇은 깜빡임 없이 그대로 유지."""
        self.sticky_only = True
        for p in list(self.pets):
            try:
                p.destroy()
            except Exception:
                pass
        self.pets.clear()
        for b in list(self.balls):
            try:
                b.win.destroy()
            except Exception:
                pass
        self.balls.clear()
        self.battles.clear()
        for w in list(self.chats.values()) + list(self.ui_windows.values()):
            if w and w.alive():
                try:
                    w.close()
                except Exception:
                    pass
        self.chats.clear()
        self.ui_windows.clear()
        if getattr(self, "_lic_win", None):
            try:
                self._lic_win.destroy()
            except Exception:
                pass
            self._lic_win = None
        # 새 DesktopPets.exe 실행이 막히지 않도록 단일 실행 뮤텍스 해제
        release_mutex()
        self.root.after(500, self._sticky_only_watch)

    def _sticky_only_watch(self):
        """포스트잇 전용 모드 감시: 모두 닫히거나 새 펫 앱이 켜지면 깔끔히 종료."""
        if not self.sticky_only:
            return
        stickies = getattr(self, "stickies", None)
        alive_any = bool(stickies and any(w and w.alive() for w in stickies.windows.values()))
        if not alive_any or is_main_running():
            self.quit(keep_stickies=False)
            return
        self.root.after(500, self._sticky_only_watch)

    def relaunch_from_sticky(self):
        """포스트잇 우클릭 메뉴에서 데스크톱 펫 본체를 다시 실행."""
        if getattr(self, "stickies", None):
            for w in list(self.stickies.windows.values()):
                if w and w.alive() and w.rec.get("kind") == "memo":
                    w._flush_memo_edit()
            self.stickies.save()
        self.stats.save(force=True)
        if relaunch():
            self.quit(keep_stickies=False)

    def toggle_freeze(self, on=None):
        """펫·공·눈을 멈추거나 다시 움직임 (바탕화면 빈 곳 더블클릭, 트레이 메뉴)."""
        self.frozen = (not self.frozen) if on is None else bool(on)
        shown = [p for p in self.pets if not p.auto_hidden]
        if shown:
            p = random.choice(shown)
            p.say("얼음! (바탕화면을 더블클릭하면 다시 움직여요)" if self.frozen else "땡! 다시 움직인다~", 90)
        self.tray.update_menu()

    def set_desk_dblclick(self):
        self.toggle("desk_dblclick")
        if self.settings["desk_dblclick"]:
            self.desk.start()
        else:
            self.desk.stop()

    def daily_backup(self):
        try:
            backup.daily_backup()
        except Exception:
            traceback.print_exc()

    def restart(self):
        """기록을 지금 메모리 것으로 덮어쓰지 않고 앱을 다시 시작 (백업 복원 뒤)."""
        self.no_save = True
        for st in (self.todos, self.memos, self.journal, self.habits, self.launcher,
                   self.phrases, self.programs, self.stickies):
            st.save = lambda *a, **k: None                # 끝나는 동안 저장 막기
        self.save_settings = self.save_reminders = lambda *a, **k: None
        self.stats.save = lambda *a, **k: None
        if not relaunch():
            self.notify("다시 시작하지 못했어요. 앱을 직접 다시 켜 주세요.")
        self.quit(keep_stickies=False)

    def run(self):
        self.root.mainloop()


def _read_ui_prefs():
    s = dict(DEFAULT_SETTINGS)
    try:
        data = prod.load_json(SETTINGS_FILE, {})
        if isinstance(data, dict):
            for k in ("theme", "font_scale", "font_family"):
                if isinstance(data.get(k), str):
                    s[k] = data[k]
    except Exception:
        pass
    return (theme.resolve_theme(s["theme"]),
            theme.normalize_font_scale(s["font_scale"]),
            theme.normalize_font_family(s["font_family"]))


if __name__ == "__main__":
    is_restart = RESTART_FLAG in sys.argv
    if already_running(wait=15 if is_restart else 0):
        user32.MessageBoxW(None, "데스크톱 펫이 이미 실행 중이에요.\n트레이 아이콘을 확인해 주세요.",
                           "데스크톱 펫", 0x40)
    else:
        restart_tok = os.environ.pop(licensing.RESTART_TOKEN_ENV, "")
        skip_count = is_restart and licensing.verify_restart_token(restart_tok)
        lic = licensing.evaluate_license(consume_run=not skip_count)
        if not lic["allowed"]:
            tm, fs, ff = _read_ui_prefs()
            ok = licensing.show_license_dialog(
                status_info=lic, blocking=True,
                theme_mode=tm, font_scale=fs, font_family=ff,
            )
            if not ok:
                release_mutex()
                sys.exit(0)
            lic = licensing.evaluate_license(consume_run=False)
            if not lic["allowed"]:
                release_mutex()
                sys.exit(0)
        App(license_info=lic).run()
