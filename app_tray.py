"""App 의 트레이 메뉴·설정·보조 창"""
import time

import pystray

import capture as cap
import extras as ex
import phrases as ph
import productivity as prod
import programs as pg
from productivity import fmt_when

from config import APP_NAME, DEFAULT_SETTINGS, HEALTH, SETTINGS_FILE
from art import CHAR_GROUPS, GROUP_ALL, char_label, clamp, resource_path, tray_icon_image
from autostart import autostart_enabled, set_autostart


class TrayMixin:
    """App 의 일부: 트레이 메뉴·설정·보조 창"""

    # ----- 트레이
    def make_tray(self):
        def act(f):
            return lambda icon, item: self.tasks.put(f)

        def friends():                   # 고른 그룹의 캐릭터 (그룹을 바꾸면 메뉴도 바뀜)
            return [pystray.MenuItem("아무나", act(lambda: self.add_pet()))] + \
                   [pystray.MenuItem(char_label(n), act(lambda n=n: self.add_pet(n)))
                    for n in self.char_list()]

        groups = [pystray.MenuItem(label, act(lambda g=gid: self.set_group(g)), radio=True,
                                   checked=lambda i, g=gid: self.settings["char_group"] == g)
                  for gid, label in self.group_choices()]
        menu = pystray.Menu(
            pystray.MenuItem(lambda i: self.meeting_label() + (" — 친구들 숨김" if self.meeting_hide()
                                                               else " — 조용히"),
                             None, enabled=False, visible=lambda i: self.meeting),
            pystray.MenuItem("보이기", act(self.toggle_visible),
                             checked=lambda i: self.visible, default=True),
            pystray.MenuItem(lambda i: f"캐릭터 수: {len(self.pets)}명", pystray.Menu(
                *[pystray.MenuItem(f"{c}명" + ("  (기본)" if c == 3 else ""),
                                   act(lambda c=c: self.set_pet_count(c)), radio=True,
                                   checked=lambda i, c=c: self.settings["pet_count"] == c)
                  for c in self.COUNT_CHOICES],
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(lambda i: f"쉬는 친구 {len(self.resting)}명 (수를 늘리면 먼저 돌아와요)",
                                 None, enabled=False))),
            pystray.MenuItem(lambda i: f"캐릭터 그룹: {self.group_name()}", pystray.Menu(*groups),
                             visible=len(CHAR_GROUPS) > 1),
            pystray.MenuItem("친구 추가", pystray.Menu(friends)),
            pystray.MenuItem("슈퍼 비서와 대화...", act(self.open_super_chat)),
            pystray.MenuItem("술래잡기 시작", act(lambda: self.start_chase())),
            pystray.MenuItem("모두 곡예!", act(lambda: [p.start_trick() for p in self.pets])),
            pystray.MenuItem("모두 특기 자랑!", act(lambda: [p.start_sig() for p in self.pets])),
            pystray.MenuItem("한판 붙이기!", act(lambda: self.start_battle_any())),
            pystray.MenuItem("뽀모도로 타이머", pystray.Menu(
                pystray.MenuItem(lambda i: self.pomo_status(), None, enabled=False),
                pystray.MenuItem(lambda i: self.goal_status() or "하루 목표 없음 (생산성 설정에서 정해요)",
                                 None, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(lambda i: f"집중 시작 ({self.settings['pomo_focus']}분)",
                                 act(lambda: self.pomo_start()),
                                 enabled=lambda i: self.pomo_phase is None),
                pystray.MenuItem(lambda i: "계속" if self.pomo_paused is not None else "일시정지",
                                 act(self.pomo_toggle_pause),
                                 enabled=lambda i: self.pomo_phase is not None),
                pystray.MenuItem("이번 단계 건너뛰기", act(self.pomo_skip),
                                 enabled=lambda i: self.pomo_phase is not None),
                pystray.MenuItem("중지", act(self.pomo_stop),
                                 enabled=lambda i: self.pomo_phase is not None),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("휴식 후 다음 집중 자동 시작", act(lambda: self.toggle("pomo_auto")),
                                 checked=lambda i: self.settings["pomo_auto"]),
                pystray.MenuItem("집중 배경음", pystray.Menu(
                    *[pystray.MenuItem(label, act(lambda k=k: self.set_sound(k)), radio=True,
                                       checked=lambda i, k=k: self.settings["focus_sound"] == k)
                      for k, label in prod.SOUNDS])),
            )),
            pystray.MenuItem("화면 캡처", pystray.Menu(
                pystray.MenuItem("영역 선택 캡처", act(self.start_capture)),
                pystray.MenuItem("전체 화면 캡처", act(lambda: self.start_capture(full=True))),
                pystray.MenuItem("캡처 목록 · PDF · 텍스트 추출...", act(lambda: self.open_window("captures"))))),
            pystray.MenuItem("물 · 스트레칭 · 타이머", pystray.Menu(
                pystray.MenuItem(lambda i: self.health_status(), None, enabled=False),
                pystray.MenuItem("물 마셨어 (+1잔)", act(lambda: self.record_health("water", 1))),
                pystray.MenuItem("스트레칭 했어 (+1번)", act(lambda: self.record_health("stretch", 1))),
                pystray.Menu.SEPARATOR,
                *[pystray.MenuItem(f"타이머 {lb}", act(lambda s=s, n=n: self.start_timer(s, n, tell=True)))
                  for s, lb, n in ((60, "1분", "타이머"), (180, "3분 (라면)", "라면"), (300, "5분", "타이머"),
                                   (600, "10분", "타이머"), (1800, "30분", "타이머"))],
                pystray.MenuItem("타이머 모두 취소", act(lambda: self.cancel_timer("모두")),
                                 enabled=lambda i: bool(self.timers)),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(lambda i: "오늘 날씨" + (f": {self.weather['temp']:.0f}°C {self.weather['name']}" if self.weather else ""),
                                 act(lambda: self.weather_report(None, None, tell=True))))),
            pystray.MenuItem("명언 · 영어 회화 · 책 제목", pystray.Menu(
                pystray.MenuItem("지금 보여줘", act(self.phrase_now)),
                pystray.MenuItem("등록·편집...", act(lambda: self.open_window("phrases"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("번갈아 보여 주기", act(lambda: self.toggle("phrase_on")),
                                 checked=lambda i: self.settings["phrase_on"]),
                *[pystray.MenuItem(ph.KINDS[k][0], act(lambda k=k: self.toggle("phrase_" + k)),
                                   checked=lambda i, k=k: self.settings["phrase_" + k]) for k in ph.KINDS],
                pystray.Menu.SEPARATOR,
                *[pystray.MenuItem(label, act(lambda n=n: self.set_phrase_sec(n)), radio=True,
                                   checked=lambda i, n=n: self.settings["phrase_sec"] == n)
                  for n, label in ((15, "15초마다"), (30, "30초마다"), (60, "1분마다"), (300, "5분마다"), (600, "10분마다"))])),
            pystray.MenuItem("프로그램 실행", pystray.Menu(lambda: self.program_menu_items(act))),
            pystray.MenuItem("할 일 알림", pystray.Menu(lambda: self.reminder_menu_items(act))),
            pystray.MenuItem(lambda i: f"할 일 목록...  ({len(self.todos.pending())}개 남음)",
                             act(lambda: self.open_window("todo"))),
            pystray.MenuItem("집중 통계...", act(lambda: self.open_window("stats"))),
            pystray.MenuItem("업무 도구", pystray.Menu(
                pystray.MenuItem("오늘 일정 (타임박싱)...  Ctrl+Alt+T", act(lambda: self.open_window("timebox"))),
                pystray.MenuItem(lambda i: f"습관 체크...  ({len(self.habits.undone_today())}개 남음)",
                                 act(lambda: self.open_window("habits"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("출근 세트 열기  Ctrl+Alt+W", act(self.open_workset)),
                pystray.MenuItem("출근 세트 편집...", act(lambda: self.open_window("workset"))),
                pystray.MenuItem("빠른 실행...  Ctrl+Alt+Space", act(lambda: self.open_window("launcher"))),
                pystray.MenuItem("클립보드 기록...  Ctrl+Alt+V", act(lambda: self.open_window("clip"))),
                pystray.MenuItem(lambda i: "클립보드 기록 다시 시작" if self.clip.paused() else "클립보드 기록 10분 멈추기",
                                 act(lambda: self.clip.pause(0 if self.clip.paused() else 10))),
                pystray.MenuItem("다운로드 폴더 정리...", act(lambda: self.open_window("downloads"))),
            )),
            pystray.MenuItem("빠른 메모...  (Ctrl+Alt+M)", act(lambda: self.open_window("memo"))),
            pystray.MenuItem(lambda i: f"메모 목록...  ({len(self.memos.items)}개)",
                             act(lambda: self.open_window("memos"))),
            pystray.MenuItem("하루 기록", pystray.Menu(
                pystray.MenuItem("오늘 요약 듣기", act(self.say_summary)),
                pystray.MenuItem("오늘의 계획 세우기...", act(lambda: self.open_window("plan"))),
                pystray.MenuItem("오늘의 회고 쓰기...", act(lambda: self.open_window("review"))),
                pystray.MenuItem("일지 보기...", act(lambda: self.open_window("journal"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("이번 주 리포트 열기", act(self.open_weekly_report)),
                pystray.MenuItem("통계 CSV로 저장", act(self.export_csv)),
                pystray.MenuItem("일정을 캘린더 파일(.ics)로 내보내기", act(self.export_calendar)),
                pystray.MenuItem("기록을 Markdown(.md)으로 내보내기", act(self.export_markdown)),
            )),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("공 던지기", act(self.spawn_ball)),
            pystray.MenuItem("공 치우기", act(self.clear_balls),
                             enabled=lambda i: bool(self.balls)),
            pystray.MenuItem(lambda i: "다시 움직이기 (얼음 풀기)" if self.frozen else "멈추기 (얼음)",
                             act(self.toggle_freeze)),
            pystray.MenuItem("모두 재우기", act(lambda: [p.go_sleep() for p in self.pets])),
            pystray.MenuItem("모두 깨우기", act(self.wake_all)),
            pystray.MenuItem("모두 쉬게 하기", act(self.clear_pets)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("설정", pystray.Menu(
                pystray.MenuItem("생산성 설정...", act(lambda: self.open_window("settings"))),
                pystray.MenuItem("기록 백업 · 복원...", act(lambda: self.open_window("backup"))),
                pystray.MenuItem("인터넷 기능 (검색·크롤링·뉴스)", act(lambda: self.toggle("net_on")),
                                 checked=lambda i: self.settings["net_on"]),
                pystray.MenuItem("날씨 반응 (우산 등, 인터넷 사용)", act(lambda: self.toggle("weather_on")),
                                 checked=lambda i: self.settings["weather_on"]),
                pystray.MenuItem("시간 반응 (점심·간식·금요일)", act(lambda: self.toggle("moments_on")),
                                 checked=lambda i: self.settings["moments_on"]),
                pystray.MenuItem("바탕화면 더블클릭으로 멈추기·움직이기", act(self.set_desk_dblclick),
                                 checked=lambda i: self.settings["desk_dblclick"]),
                pystray.MenuItem("실행 담당 오른쪽 클릭 = 기본 프로그램 실행", act(lambda: self.toggle("run_rclick_default")),
                                 checked=lambda i: self.settings["run_rclick_default"]),
                pystray.MenuItem("알림 팝업 (5분 뒤·10분 뒤 미루기)", act(lambda: self.toggle("alert_popup")),
                                 checked=lambda i: self.settings["alert_popup"]),
                pystray.MenuItem("맡은 일 표시", pystray.Menu(
                    pystray.MenuItem("발밑 이름표", act(lambda: self.toggle_role_look("role_tag")),
                                     checked=lambda i: self.settings["role_tag"]),
                    pystray.MenuItem("색 고리", act(lambda: self.toggle_role_look("role_ring")),
                                     checked=lambda i: self.settings["role_ring"]),
                    pystray.MenuItem("마우스를 올리면 설명", act(lambda: self.toggle("role_hover")),
                                     checked=lambda i: self.settings["role_hover"]))),
                pystray.MenuItem("맡은 일 풍선 도움말", act(lambda: self.toggle("role_tips")),
                                 checked=lambda i: self.settings["role_tips"]),
                pystray.MenuItem("친구끼리 부딪히면 싸우기", act(lambda: self.toggle("battle_on")),
                                 checked=lambda i: self.settings["battle_on"]),
                pystray.MenuItem("클립보드 기록 (메모리에만)", act(lambda: self.toggle("clip_on")),
                                 checked=lambda i: self.settings["clip_on"]),
                pystray.MenuItem("회의 메모 도우미", act(lambda: self.toggle("meeting_notes")),
                                 checked=lambda i: self.settings["meeting_notes"]),
                pystray.MenuItem("집중하는 동안 조용히", act(lambda: self.toggle("pomo_quiet")),
                                 checked=lambda i: self.settings["pomo_quiet"]),
                pystray.MenuItem(lambda i: "Windows 방해 금지 따라 조용히" + (" (지금 방해 금지)" if self.dnd else ""),
                                 act(lambda: self.toggle("dnd_sync")),
                                 checked=lambda i: self.settings["dnd_sync"]),
                pystray.MenuItem("모두 잘 때 천천히 그리기 (CPU 아끼기)", act(lambda: self.toggle("idle_slow")),
                                 checked=lambda i: self.settings["idle_slow"]),
                pystray.MenuItem("가끔 바탕화면 아이콘 구경 가기", act(lambda: self.toggle("icon_visit")),
                                 checked=lambda i: self.settings["icon_visit"]),
                pystray.MenuItem("로컬 AI(Ollama·LM Studio)로 모르는 말 대답",
                                 act(lambda: self.set_llm(not self.settings["llm_on"])),
                                 checked=lambda i: self.settings["llm_on"]),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("전체 화면일 때 숨기기", act(lambda: self.toggle("hide_fullscreen")),
                                 checked=lambda i: self.settings["hide_fullscreen"]),
                pystray.MenuItem(lambda i: f"휴식 알림 ({self.settings['break_minutes']}분마다)",
                                 act(lambda: self.toggle("break_reminder")),
                                 checked=lambda i: self.settings["break_reminder"]),
                pystray.MenuItem("계절 효과 (산타 모자)", pystray.Menu(
                    *[pystray.MenuItem(label, act(lambda m=m: self.set_season(m)), radio=True,
                                       checked=lambda i, m=m: self.settings["season"] == m)
                      for m, label in (("auto", "자동 (12월)"),
                                       ("on", "항상 켜기"), ("off", "끄기"))])),
                pystray.MenuItem("Windows 시작 시 실행", act(self.toggle_autostart),
                                 checked=lambda i: autostart_enabled()),
            )),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("저작권 안내...", act(lambda: self.open_window("notice"))),
            pystray.MenuItem("종료", act(self.quit)),
        )
        return pystray.Icon(APP_NAME, tray_icon_image(names=self.char_list()), "데스크톱 펫", menu)

    # ----- 설정
    def load_settings(self):
        s = dict(DEFAULT_SETTINGS)
        try:
            data = prod.load_json(SETTINGS_FILE, {})
            for k, v in data.items():
                if k in s and type(v) is type(s[k]):
                    s[k] = v
        except (OSError, ValueError, AttributeError):
            pass
        if s["season"] not in ("auto", "on", "off"):
            s["season"] = "auto"
        s["break_minutes"] = clamp(s["break_minutes"], 10, 240)
        s["pet_count"] = clamp(s["pet_count"], 0, 20)
        s["phrase_sec"] = clamp(s["phrase_sec"], 10, 3600)
        s["water_goal"], s["stretch_goal"] = clamp(s["water_goal"], 1, 30), clamp(s["stretch_goal"], 1, 30)
        for k in ("weather_lat", "weather_lon"):
            if isinstance(s[k], int):
                s[k] = float(s[k])
        if s["char_group"] not in [g["id"] for g in CHAR_GROUPS] + [GROUP_ALL]:
            s["char_group"] = CHAR_GROUPS[0]["id"]
        if s["focus_sound"] not in dict(prod.SOUNDS):
            s["focus_sound"] = "off"
        if s["meeting_mode"] not in ("hide", "quiet"):
            s["meeting_mode"] = "hide"
        s["goal_pomos"] = clamp(s["goal_pomos"], 0, 30)
        s["typing_min"] = clamp(s["typing_min"], 10, 180)
        return s

    def save_settings(self):
        prod.save_json(SETTINGS_FILE, self.settings)

    def toggle_role_look(self, key):
        self.toggle(key)
        for p in self.pets:
            p.refresh_tag()

    def toggle(self, key):
        self.settings[key] = not self.settings[key]
        self.save_settings()
        if key == "hide_fullscreen":
            self.check_fullscreen()
        if key == "dnd_sync":
            self.check_dnd()
        if key == "break_reminder":
            self.next_break = time.time() + self.settings["break_minutes"] * 60
        if key == "pomo_quiet" and self.settings[key] and self.pomo_phase == "focus":
            self.enter_quiet()
        if key == "clip_on" and not self.settings[key]:
            self.clip.clear()
        if key == "net_on" and not self.settings[key]:
            self.stop_net()
        self.tray.update_menu()

    # ----- 보조 창 (할 일 목록 / 통계 / 알림 추가 / 설정)
    def open_window(self, kind):
        cls = {"todo": prod.TodoWindow, "stats": prod.StatsWindow,
               "reminder": prod.ReminderForm, "settings": prod.SettingsWindow,
               "memo": prod.MemoInput, "memos": prod.MemoListWindow, "plan": prod.PlanWindow,
               "review": prod.ReviewWindow, "journal": prod.JournalWindow,
               "timebox": ex.TimeboxWindow, "habits": ex.HabitWindow,
               "meeting_prompt": ex.MeetingPrompt, "meeting_notes": ex.MeetingNotesWindow,
               "followup": ex.FollowupWindow, "workset": ex.WorksetWindow,
               "launcher": ex.LauncherWindow, "clip": ex.ClipWindow,
               "downloads": ex.DownloadsWindow, "programs": pg.ProgramWindow,
               "captures": cap.CaptureWindow, "backup": ex.BackupWindow, "bash": pg.BashWindow, "notice": prod.NoticeWindow, "phrases": ph.PhraseWindow}[kind]
        w = self.ui_windows.get(kind)
        if w and w.alive():
            w.show()
            if hasattr(w, "refresh"):
                w.refresh()
            return w
        w = self.ui_windows[kind] = cls(self)
        return w

    def open_reminder_form(self):
        self.open_window("reminder")

    def refresh_windows_ui(self):
        for kind in ("todo", "stats", "memos"):
            w = self.ui_windows.get(kind)
            if w and w.alive():
                w.refresh()

    def apply_settings(self, new):
        old = dict(self.settings)
        self.settings.update(new)
        self.save_settings()
        self.update_sound()
        if new.get("meeting_on") is False and self.meeting:
            self.meeting, self.meeting_apps = False, []
            self.check_fullscreen()
        if new.get("meeting_mode") != old["meeting_mode"]:
            self.check_fullscreen()
        if new.get("clip_on") is False:
            self.clip.clear()                           # 끄면 기록도 바로 비움
        if new.get("hotkeys") != old["hotkeys"]:
            self.start_hotkeys() if new.get("hotkeys") else self.stop_hotkeys()
        for kind in HEALTH:                       # 간격을 바꾸면 새로 셈
            if new.get(f"health_{kind}_min") != old[f"health_{kind}_min"]:
                self.health[kind] = 0
        if self.pomo_phase == "focus" and new.get("pomo_quiet") and not old["pomo_quiet"]:
            self.enter_quiet()
        if (new.get("chat_w"), new.get("chat_h")) != (old["chat_w"], old["chat_h"]):
            for w in self.chats.values():               # 열린 대화 창도 바로
                if w.alive():
                    w.apply_chat_size()
        if new.get("dnd_sync") != old["dnd_sync"]:
            self.check_dnd()
        if new.get("llm_on") and (not old["llm_on"] or new.get("llm_url") != old["llm_url"]):
            self.set_llm(True)                          # 켜거나 주소를 바꾸면 연결 확인
        self.update_sign()
        self.tray.update_menu()

    # ----- 프로그램 실행 (programs.py)
    def program_menu_items(self, act):
        """트레이 '프로그램 실행' 메뉴 (열 때마다 새로 만듦)."""
        for it in list(self.programs.items):
            yield pystray.MenuItem(("★ " if it.get("default") else "") + it["name"].replace("&", "&&"),
                                   act(lambda it=it: self.run_program(it, tell=True)))
        if self.programs.items:
            yield pystray.Menu.SEPARATOR
        yield pystray.MenuItem("프로그램 등록·편집...", act(lambda: self.open_window("programs")))

    def notice_text(self):
        try:
            with open(resource_path("NOTICE.md"), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ("# 저작권 및 비상업적 이용 안내\n개인이 비상업적 목적으로 만든 비공식 프로그램이며 상업용으로 배포하지 않아요.\n"
                    "캐릭터와 상표의 권리는 각 권리자에게 있고, 권리자와 제휴하거나 허락받은 공식 제품이 아니에요.")

    def reminder_menu_items(self, act):
        """트레이 '할 일 알림' 메뉴 (열 때마다 새로 만듦)."""
        yield pystray.MenuItem("새 알림 추가...  (Ctrl+Alt+R)", act(self.open_reminder_form))
        yield pystray.Menu.SEPARATOR
        upcoming = sorted(list(self.reminders), key=lambda r: r["at"])
        if not upcoming:
            yield pystray.MenuItem("예정된 알림 없음", None, enabled=False)
        for r in upcoming:
            text = r["text"] if len(r["text"]) <= 24 else r["text"][:23] + "…"
            rl = prod.repeat_label(r["repeat"])
            label = f"{fmt_when(r['at'])}  {text}" + (f"  ({rl})" if rl else "")
            yield pystray.MenuItem(label, pystray.Menu(
                pystray.MenuItem("지우기", act(lambda rid=r["id"]: self.delete_reminder(rid)))))

    def toggle_autostart(self):
        set_autostart(not autostart_enabled())
        self.tray.update_menu()
