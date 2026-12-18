"""App 의 트레이 메뉴·설정·테마·투명도·보조 창"""
import time

import pystray

import capture as cap
import extras as ex
import licensing
import phrases as ph
import productivity as prod
import programs as pg
import theme
import ui_guides
from productivity import fmt_when

from config import APP_NAME, DEFAULT_SETTINGS, HEALTH, SETTINGS_FILE
from art import CHAR_GROUPS, GROUP_ALL, char_label, clamp, resource_path, tray_icon_image
from autostart import autostart_enabled, set_autostart


class TrayMixin:
    """App 의 일부: 슬림 트레이 메뉴·통합 설정·테마·투명도·보조 창"""

    # ----- 트레이 (1차 메뉴를 핵심 액션·논리적 그룹으로 슬림화)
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

        def hk(aid):
            c = self.hotkey_label(aid)
            return f"  ({c})" if c else ""

        menu = pystray.Menu(
            pystray.MenuItem(lambda i: self.meeting_label() + (" — 친구들 숨김" if self.meeting_hide()
                                                               else " — 조용히"),
                             None, enabled=False, visible=lambda i: self.meeting),
            pystray.MenuItem(lambda i: ("친구들 다시 보이기 · 대화..." if not self.visible else "슈퍼 비서와 대화...") + hk("chat"),
                             act(self.on_tray_default), default=True),
            pystray.MenuItem(lambda i: "빠른 실행 · 명령 팔레트..." + hk("launcher"),
                             act(lambda: self.open_window("launcher"))),
            pystray.MenuItem(lambda i: "새 메모 포스트잇 붙이기" + hk("sticky"),
                             act(lambda: self.sticky_new_memo())),
            pystray.MenuItem(lambda i: "영역 선택 캡처 · OCR" + hk("capture"), act(self.start_capture)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("할 일 · 메모 · 알림", pystray.Menu(
                pystray.MenuItem(lambda i: f"할 일 목록...  ({len(self.todos.pending())}개 남음)" + hk("todo"),
                                 act(lambda: self.open_window("todo"))),
                pystray.MenuItem(lambda i: "빠른 메모..." + hk("memo"), act(lambda: self.open_window("memo"))),
                pystray.MenuItem(lambda i: f"메모 목록...  ({len(self.memos.items)}개)",
                                 act(lambda: self.open_window("memos"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("바탕화면 포스트잇", pystray.Menu(
                    pystray.MenuItem("바탕화면 포스트잇 보이기", act(self.sticky_toggle_all),
                                     checked=lambda i: bool(getattr(self, "stickies", None) and self.stickies.visible)),
                    pystray.MenuItem("오늘 할 일 포스트잇 붙이기", act(self.sticky_open_todo)),
                    pystray.MenuItem("메모 모음 포스트잇 붙이기", act(self.sticky_open_memos)),
                    pystray.MenuItem(lambda i: "새 메모 포스트잇 붙이기" + hk("sticky"),
                                     act(lambda: self.sticky_new_memo())),
                    pystray.MenuItem("포스트잇 가지런히 정렬", act(self.sticky_arrange)),
                )),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("할 일 알림", pystray.Menu(lambda: self.reminder_menu_items(act))),
            )),
            pystray.MenuItem("뽀모도로 · 건강 · 타이머", pystray.Menu(
                pystray.MenuItem(lambda i: self.pomo_status(), None, enabled=False),
                pystray.MenuItem(lambda i: self.goal_status() or "하루 목표 없음 (통합 설정에서 정해요)",
                                 None, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(lambda i: f"집중 시작 ({self.settings['pomo_focus']}분)" + hk("pomo"),
                                 act(lambda: self.pomo_start()),
                                 enabled=lambda i: self.pomo_phase is None),
                pystray.MenuItem(lambda i: ("계속" if self.pomo_paused is not None else "일시정지") + hk("pomo"),
                                 act(self.pomo_toggle_pause),
                                 enabled=lambda i: self.pomo_phase is not None),
                pystray.MenuItem("이번 단계 건너뛰기", act(self.pomo_skip),
                                 enabled=lambda i: self.pomo_phase is not None),
                pystray.MenuItem("중지", act(self.pomo_stop),
                                 enabled=lambda i: self.pomo_phase is not None),
                pystray.MenuItem("집중 배경음", pystray.Menu(
                    *[pystray.MenuItem(label, act(lambda k=k: self.set_sound(k)), radio=True,
                                       checked=lambda i, k=k: self.settings["focus_sound"] == k)
                      for k, label in prod.SOUNDS])),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(lambda i: self.health_status(), None, enabled=False),
                pystray.MenuItem("물 마셨어 (+1잔)", act(lambda: self.record_health("water", 1))),
                pystray.MenuItem("스트레칭 했어 (+1번)", act(lambda: self.record_health("stretch", 1))),
                pystray.MenuItem("빠른 타이머", pystray.Menu(
                    *[pystray.MenuItem(f"{lb}", act(lambda s=s, n=n: self.start_timer(s, n, tell=True)))
                      for s, lb, n in ((60, "1분", "타이머"), (180, "3분 (라면)", "라면"), (300, "5분", "타이머"),
                                       (600, "10분", "타이머"), (1800, "30분", "타이머"))],
                    pystray.Menu.SEPARATOR,
                    pystray.MenuItem("타이머 모두 취소", act(lambda: self.cancel_timer("모두")),
                                     enabled=lambda i: bool(self.timers)))),
                pystray.MenuItem(lambda i: "오늘 날씨" + (f": {self.weather['temp']:.0f}°C {self.weather['name']}" if self.weather else ""),
                                 act(lambda: self.weather_report(None, None, tell=True))),
            )),
            pystray.MenuItem("업무 · 하루 기록", pystray.Menu(
                pystray.MenuItem(lambda i: "오늘 일정 (타임박싱)..." + hk("timebox"), act(lambda: self.open_window("timebox"))),
                pystray.MenuItem(lambda i: f"습관 체크...  ({len(self.habits.undone_today())}개 남음)",
                                 act(lambda: self.open_window("habits"))),
                pystray.MenuItem(lambda i: "집중 통계..." + hk("stats"), act(lambda: self.open_window("stats"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(lambda i: "출근 세트 열기" + hk("workset"), act(self.open_workset)),
                pystray.MenuItem("출근 세트 편집...", act(lambda: self.open_window("workset"))),
                pystray.MenuItem(lambda i: "클립보드 기록..." + hk("clip"), act(lambda: self.open_window("clip"))),
                pystray.MenuItem(lambda i: "클립보드 기록 다시 시작" if self.clip.paused() else "클립보드 기록 10분 멈추기",
                                 act(lambda: self.clip.pause(0 if self.clip.paused() else 10))),
                pystray.MenuItem("다운로드 폴더 정리...", act(lambda: self.open_window("downloads"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("하루 기록 · 내보내기", pystray.Menu(
                    pystray.MenuItem("오늘 요약 듣기", act(self.say_summary)),
                    pystray.MenuItem("오늘의 계획 세우기...", act(lambda: self.open_window("plan"))),
                    pystray.MenuItem("오늘의 회고 쓰기...", act(lambda: self.open_window("review"))),
                    pystray.MenuItem("일지 보기...", act(lambda: self.open_window("journal"))),
                    pystray.Menu.SEPARATOR,
                    pystray.MenuItem("이번 주 리포트 열기", act(self.open_weekly_report)),
                    pystray.MenuItem("통계 CSV로 저장", act(self.export_csv)),
                    pystray.MenuItem("일정을 캘린더(.ics)로 내보내기", act(self.export_calendar)),
                    pystray.MenuItem("기록을 Markdown(.md)으로 내보내기", act(self.export_markdown)),
                )),
            )),
            pystray.MenuItem("도구 (캡처 · 실행 · 문장)", pystray.Menu(
                pystray.MenuItem(lambda i: "영역 선택 캡처" + hk("capture"), act(self.start_capture)),
                pystray.MenuItem("전체 화면 캡처", act(lambda: self.start_capture(full=True))),
                pystray.MenuItem("캡처 목록 · PDF · 텍스트 추출...", act(lambda: self.open_window("captures"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("프로그램 실행", pystray.Menu(lambda: self.program_menu_items(act))),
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
            )),
            pystray.MenuItem("캐릭터 · 놀기", pystray.Menu(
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
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("술래잡기 시작", act(lambda: self.start_chase())),
                pystray.MenuItem("모두 곡예!", act(lambda: [p.start_trick() for p in self.pets])),
                pystray.MenuItem("모두 특기 자랑!", act(lambda: [p.start_sig() for p in self.pets])),
                pystray.MenuItem("한판 붙이기!", act(lambda: self.start_battle_any())),
                pystray.MenuItem("공 던지기", act(self.spawn_ball)),
                pystray.MenuItem("공 치우기", act(self.clear_balls), enabled=lambda i: bool(self.balls)),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("모두 재우기", act(lambda: [p.go_sleep() for p in self.pets])),
                pystray.MenuItem("모두 깨우기", act(self.wake_all)),
                pystray.MenuItem("모두 쉬게 하기", act(self.clear_pets)),
            )),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda i: "친구들 보이기" + hk("visible"), act(self.toggle_visible),
                             checked=lambda i: self.visible),
            pystray.MenuItem(lambda i: ("다시 움직이기 (얼음 풀기)" if self.frozen else "멈추기 (얼음)") + hk("freeze"),
                             act(self.toggle_freeze)),
            pystray.MenuItem("설정", pystray.Menu(
                pystray.MenuItem("통합 설정...", act(lambda: self.open_window("settings"))),
                pystray.MenuItem("단축키 지정...", act(lambda: self.open_window("hotkeys"))),
                pystray.MenuItem("기록 백업 · 복원...", act(lambda: self.open_window("backup"))),
                pystray.MenuItem("그림 도움말...", act(lambda: self.open_window("help"))),
                pystray.MenuItem(lambda i: "단축키 · 조작 안내..." + hk("shortcuts"), act(lambda: self.open_window("shortcuts"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("화면 테마", pystray.Menu(
                    *[pystray.MenuItem(theme.THEME_LABELS[m], act(lambda m=m: self.set_theme(m)), radio=True,
                                       checked=lambda i, m=m: self.settings.get("theme", "high_contrast_dark") == m)
                      for m in theme.THEME_MODES])),
                pystray.MenuItem("글자 크기", pystray.Menu(
                    *[pystray.MenuItem(theme.FONT_SCALE_LABELS[sc], act(lambda sc=sc: self.set_font_scale(sc)), radio=True,
                                       checked=lambda i, sc=sc: self.settings.get("font_scale", "large") == sc)
                      for sc in theme.FONT_SCALES])),
                pystray.MenuItem(lambda i: f"펫 투명도: {self.settings.get('pet_alpha', 100)}%", pystray.Menu(
                    *[pystray.MenuItem(label, act(lambda a=a: self.set_pet_alpha(a)), radio=True,
                                       checked=lambda i, a=a: self.settings.get("pet_alpha", 100) == a)
                      for a, label in ((100, "100% (선명)"), (85, "85%"), (70, "70% (은은하게)"), (55, "55% (반투명)"))])),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("로컬 AI (Ollama·LM Studio)",
                                 act(lambda: self.set_llm(not self.settings["llm_on"])),
                                 checked=lambda i: self.settings["llm_on"]),
                pystray.MenuItem("인터넷 기능 (검색·크롤링·뉴스)", act(lambda: self.toggle("net_on")),
                                 checked=lambda i: self.settings["net_on"]),
                pystray.MenuItem("Windows 시작 시 실행", act(self.toggle_autostart),
                                 checked=lambda i: autostart_enabled()),
            )),
            pystray.MenuItem("도움말 (그림 가이드)...", act(lambda: self.open_window("help"))),
            pystray.MenuItem(lambda i: self.license_menu_label(), act(self.open_license_window)),
            pystray.MenuItem("저작권 안내...", act(lambda: self.open_window("notice"))),
            pystray.MenuItem("종료 (포스트잇 유지)", act(lambda: self.quit(keep_stickies=True))),
            pystray.MenuItem("모두 종료 (포스트잇 포함)", act(lambda: self.quit(keep_stickies=False))),
        )
        return pystray.Icon(APP_NAME, tray_icon_image(names=self.char_list()), "데스크톱 펫", menu)

    def on_tray_default(self):
        """트레이 아이콘 왼쪽 클릭: 숨김 상태면 먼저 다시 보여 주고 슈퍼 비서 대화 창을 엶."""
        if not getattr(self, "visible", True):
            self.toggle_visible()
        self.open_super_chat()

    # ----- 테마 · 폰트 · 투명도
    def theme_mode(self):
        return theme.resolve_theme(self.settings.get("theme", "high_contrast_dark"))

    def is_dark(self):
        return theme.is_dark_mode(self.settings.get("theme", "high_contrast_dark"))

    def font_scale(self):
        return theme.normalize_font_scale(self.settings.get("font_scale", "large"))

    def font_family(self):
        return theme.normalize_font_family(self.settings.get("font_family", "auto"))

    def apply_pet_fonts(self):
        if hasattr(self, "font") and self.font is not None:
            self.font.configure(**theme.bubble_font_opts(self.font_scale(), self.font_family(), getattr(self, "root", None)))
        if hasattr(self, "tag_font") and self.tag_font is not None:
            self.tag_font.configure(**theme.tag_font_opts(self.font_scale(), self.font_family(), getattr(self, "root", None)))
        try:
            import petbody
            petbody._TEXT_W.clear()
        except Exception:
            pass

    def apply_theme_all(self):
        self.apply_pet_fonts()
        for p in getattr(self, "pets", ()):
            if hasattr(p, "refresh_visuals"):
                p.refresh_visuals()
            elif hasattr(p, "refresh_tag"):
                p.refresh_tag()
        for w in list(self.ui_windows.values()) + list(self.chats.values()):
            if w and w.alive() and hasattr(w, "apply_theme"):
                w.apply_theme()
        if getattr(self, "stickies", None):
            self.stickies.apply_theme()
        lic_w = getattr(self, "_lic_win", None)
        if lic_w is not None:
            try:
                if lic_w.winfo_exists():
                    theme.apply_window(lic_w, self.theme_mode(), self.font_scale(), self.font_family())
            except Exception:
                pass

    def set_theme(self, mode):
        if mode not in theme.THEME_MODES:
            return
        self.settings["theme"] = mode
        self.save_settings()
        self.apply_theme_all()
        if hasattr(self, "tray"):
            self.tray.update_menu()

    def set_font_scale(self, scale):
        if scale not in theme.FONT_SCALES:
            return
        self.settings["font_scale"] = scale
        self.save_settings()
        self.apply_theme_all()
        if hasattr(self, "tray"):
            self.tray.update_menu()

    def set_font_family(self, family):
        if family not in theme.FONT_FAMILIES:
            return
        self.settings["font_family"] = family
        self.save_settings()
        self.apply_theme_all()
        if hasattr(self, "tray"):
            self.tray.update_menu()

    def cycle_theme(self):
        order = theme.THEME_MODES
        cur = self.settings.get("theme", "high_contrast_dark")
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else order[0]
        self.set_theme(nxt)
        self.notify(f"화면 테마를 '{theme.THEME_LABELS[nxt]}'로 바꿨어요.")

    def set_pet_alpha(self, pct):
        self.settings["pet_alpha"] = clamp(int(pct), 50, 100)
        self.save_settings()
        for p in self.pets:
            p.apply_alpha()
        self.tray.update_menu()

    # ----- 단축키
    def hotkey_bindings(self):
        return prod.resolve_hotkeys(self.settings.get("hotkey_map"))

    def hotkey_label(self, aid):
        return self.hotkey_bindings().get(aid, "")

    def set_hotkeys(self, mapping):
        resolved = prod.resolve_hotkeys(mapping)
        # 기본값과 다른 항목만 저장 (빈 문자열 비활성화도 유지)
        self.settings["hotkey_map"] = {k: v for k, v in resolved.items()
                                       if v != prod.DEFAULT_HOTKEY_MAP.get(k)}
        self.save_settings()
        if self.settings.get("hotkeys", True):
            self.start_hotkeys()
        w = self.ui_windows.get("shortcuts")
        if w and w.alive():
            w.refresh()
        self.tray.update_menu()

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
        if s["theme"] not in theme.THEME_MODES:
            s["theme"] = DEFAULT_SETTINGS["theme"]
        if s["font_scale"] not in theme.FONT_SCALES:
            s["font_scale"] = DEFAULT_SETTINGS["font_scale"]
        if s["font_family"] not in theme.FONT_FAMILIES:
            s["font_family"] = DEFAULT_SETTINGS["font_family"]
        s["pet_alpha"] = clamp(s["pet_alpha"], 50, 100)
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
        if (s.get("chat_w"), s.get("chat_h")) == (800, 800):
            s["chat_w"], s["chat_h"] = DEFAULT_SETTINGS["chat_w"], DEFAULT_SETTINGS["chat_h"]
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

    # ----- 보조 창 (할 일 목록 / 통계 / 알림 추가 / 통합 설정 / 가이드 등)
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
               "captures": cap.CaptureWindow, "backup": ex.BackupWindow, "bash": pg.BashWindow,
               "notice": prod.NoticeWindow, "phrases": ph.PhraseWindow,
               "shortcuts": ui_guides.ShortcutWindow, "hotkeys": ui_guides.HotkeyConfigWindow,
               "welcome": ui_guides.WelcomeWindow, "help": ui_guides.HelpGuideWindow}[kind]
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
        if new.get("hide_fullscreen") != old["hide_fullscreen"]:
            self.check_fullscreen()
        if new.get("meeting_on") is False and self.meeting:
            self.meeting, self.meeting_apps = False, []
            self.check_fullscreen()
        if new.get("meeting_mode") != old["meeting_mode"]:
            self.check_fullscreen()
        if new.get("clip_on") is False:
            self.clip.clear()                           # 끄면 기록도 바로 비움
        if new.get("net_on") is False:
            self.stop_net()
        if new.get("hotkeys") != old["hotkeys"]:
            self.start_hotkeys() if new.get("hotkeys") else self.stop_hotkeys()
        if new.get("desk_dblclick") != old["desk_dblclick"]:
            self.desk.start() if new.get("desk_dblclick") else self.desk.stop()
        if new.get("season") != old["season"]:
            self.set_season(new["season"])
        if (new.get("role_tag"), new.get("role_ring")) != (old["role_tag"], old["role_ring"]):
            for p in self.pets:
                p.refresh_tag()
        if new.get("pet_alpha") != old["pet_alpha"]:
            for p in self.pets:
                p.apply_alpha()
        if (new.get("theme"), new.get("font_scale"), new.get("font_family")) != (
                old["theme"], old.get("font_scale"), old.get("font_family")):
            self.apply_theme_all()
        if new.get("sticky_on") != old.get("sticky_on") and getattr(self, "stickies", None):
            self.stickies.set_visible(new.get("sticky_on", True))
        if (new.get("break_reminder"), new.get("break_minutes")) != (old["break_reminder"], old["break_minutes"]):
            self.next_break = time.time() + self.settings["break_minutes"] * 60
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
        elif new.get("llm_on") != old["llm_on"]:
            for w in self.chats.values():
                if w.alive() and hasattr(w, "update_ai_badge"):
                    w.update_ai_badge()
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
        rem_hk = self.hotkey_label("reminder")
        yield pystray.MenuItem("새 알림 추가..." + (f"  ({rem_hk})" if rem_hk else ""), act(self.open_reminder_form))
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

    # ----- 라이선스 · 정품 등록
    def license_menu_label(self):
        info = getattr(self, "license_info", None) or {}
        st = info.get("status")
        if st == "licensed":
            rem = info.get("remaining")
            if rem is not None:
                return f"라이선스: 정품 ({rem}회 남음)..."
            return "라이선스: 정품 등록됨..."
        if st == "trial":
            rem = info.get("remaining", 0)
            mx = info.get("max_runs", licensing.TRIAL_MAX_RUNS)
            return f"라이선스: 무료 체험 ({rem}/{mx}회 남음) · 정품 등록..."
        return "라이선스 정보 · 정품 등록..."

    def open_license_window(self):
        w = getattr(self, "_lic_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.deiconify()
                    w.lift()
                    w.focus_force()
                    return w
            except Exception:
                pass
        info = licensing.evaluate_license(consume_run=False)
        self.license_info = info
        self._lic_win = licensing.show_license_dialog(
            parent=self.root,
            status_info=info,
            blocking=False,
            theme_mode=self.theme_mode(),
            font_scale=self.font_scale(),
            font_family=self.font_family(),
            on_activated=self._on_license_activated,
        )
        return self._lic_win

    def _on_license_activated(self, info):
        self.license_info = info
        self._lic_win = None
        if getattr(self, "tray", None):
            try:
                self.tray.update_menu()
            except Exception:
                pass
        if hasattr(self, "notify"):
            self.notify("정품 라이선스가 등록되었어요! 감사합니다.")
