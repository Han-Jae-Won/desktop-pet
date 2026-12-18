"""UI 및 사용성 개선 기능 단위·스모크 테스트 (theme, chat_ui, launcher, alerts, ui_guides, settings)."""
import os
import sys
import tempfile
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import alerts
import chat_ui
import config
import extras as ex
import productivity as prod
import programs as pg
import theme
import ui_guides


class ThemeAndConfigTests(unittest.TestCase):
    def test_theme_modes_and_palettes(self):
        self.assertTrue(theme.is_dark_mode("dark"))
        self.assertTrue(theme.is_dark_mode("high_contrast_dark"))
        self.assertFalse(theme.is_dark_mode("light"))
        self.assertFalse(theme.is_dark_mode("high_contrast_light"))
        self.assertTrue(theme.is_high_contrast("high_contrast_dark"))
        self.assertTrue(theme.is_high_contrast("high_contrast_light"))
        self.assertFalse(theme.is_high_contrast("light"))
        self.assertFalse(theme.is_high_contrast("dark"))
        for mode in (False, True, "light", "dark", "high_contrast_dark", "high_contrast_light"):
            p = theme.palette(mode)
            for key in ("bg", "surface", "fg", "muted", "accent", "btn_bg", "chat_me", "chat_me_bg",
                        "chat_pet", "chat_head", "chat_code_bg", "sugg_bg",
                        "bubble_bg", "bubble_border", "bubble_fg", "term_bg", "term_fg"):
                self.assertIn(key, p)
                self.assertTrue(p[key].startswith("#"))

    def test_font_scale_and_family_presets(self):
        sz_n = theme.font_spec("body", "normal")[1]
        sz_l = theme.font_spec("body", "large")[1]
        sz_x = theme.font_spec("body", "xlarge")[1]
        self.assertTrue(sz_n < sz_l < sz_x)
        self.assertLess(theme.bubble_font_opts("xlarge")["size"], theme.bubble_font_opts("large")["size"])
        self.assertLess(theme.bubble_font_opts("large")["size"], theme.bubble_font_opts("normal")["size"])
        self.assertLess(theme.tag_font_opts("normal")["size"], theme.tag_font_opts("xlarge")["size"])
        self.assertEqual(theme.normalize_font_scale("invalid"), "large")
        self.assertEqual(theme.normalize_font_family("invalid"), "auto")

    def test_new_default_settings_and_hotkeys(self):
        self.assertEqual(config.DEFAULT_SETTINGS["theme"], "high_contrast_dark")
        self.assertEqual(config.DEFAULT_SETTINGS["font_scale"], "large")
        self.assertEqual(config.DEFAULT_SETTINGS["font_family"], "auto")
        self.assertIn("pet_alpha", config.DEFAULT_SETTINGS)
        self.assertIn("welcomed", config.DEFAULT_SETTINGS)
        self.assertIn("hotkey_map", config.DEFAULT_SETTINGS)
        keys = {k for k, _ in prod.HOTKEYS}
        self.assertIn("C", keys)
        self.assertIn("F", keys)
        self.assertIn("X", keys)
        self.assertIn("K", keys)
        self.assertIn("Space", keys)

    def test_custom_hotkey_parsing_and_resolve(self):
        mod, vk, norm = prod.parse_hotkey("shift+ctrl+x")
        self.assertEqual(norm, "Ctrl+Shift+X")
        self.assertEqual(vk, ord("X"))
        self.assertEqual(mod, prod.MOD_CONTROL | prod.MOD_SHIFT)
        self.assertEqual(prod.parse_hotkey("alt+f4")[2], "Alt+F4")
        self.assertIsNone(prod.parse_hotkey(""))
        with self.assertRaises(ValueError):
            prod.parse_hotkey("X")                       # 보조키 없음
        with self.assertRaises(ValueError):
            prod.parse_hotkey("Ctrl+UnknownKey")

        resolved = prod.resolve_hotkeys({"capture": "ctrl+shift+s", "freeze": "", "todo": "invalid"})
        self.assertEqual(resolved["capture"], "Ctrl+Shift+S")
        self.assertEqual(resolved["freeze"], "")
        self.assertEqual(resolved["todo"], prod.DEFAULT_HOTKEY_MAP["todo"])

        # Tk 이벤트 -> 단축키 변환 (한/영 상태 무관하게 keycode 기반 인식)
        ev = SimpleNamespace(keysym="Hangul", keycode=0x58, state=0x0004 | 0x0001)
        self.assertEqual(ui_guides.event_to_hotkey(ev), "Ctrl+Shift+X")
        self.assertIsNone(ui_guides.event_to_hotkey(SimpleNamespace(keysym="Control_L", keycode=0x11, state=0x0004)))

    def test_todo_list_update(self):
        tl = prod.TodoList.__new__(prod.TodoList)
        tl.items = [{"id": 1, "text": "원래 할 일", "done": False, "created": "2026-12-16",
                     "done_at": None, "pomos": 0, "secs": 0, "due": None, "star": 0, "warned": ""}]
        with mock.patch.object(tl, "save"):
            updated = tl.update(1, "  수정된 할 일  ", due="2026-12-20", star=2)
            self.assertIsNotNone(updated)
            self.assertEqual(updated["text"], "수정된 할 일")
            self.assertEqual(updated["due"], "2026-12-20")
            self.assertEqual(updated["star"], 2)
            self.assertIsNone(tl.update(1, "   "))


class ChatAutocompleteAndCommandPaletteTests(unittest.TestCase):
    def test_autocomplete_matches(self):
        self.assertEqual(chat_ui.autocomplete_matches("", "super"), [])
        self.assertEqual(chat_ui.autocomplete_matches("a" * 30, "super"), [])
        hits = chat_ui.autocomplete_matches("메모", "memo", limit=4)
        self.assertTrue(1 <= len(hits) <= 4)
        self.assertTrue(all("메모" in h for h in hits))
        super_hits = chat_ui.autocomplete_matches("오늘", "super", limit=4)
        self.assertTrue(len(super_hits) >= 1)

    def test_launcher_command_palette_search_and_run(self):
        ran = []
        commands = [
            {"name": "⚡ 슈퍼 비서와 대화", "target": "cmd:chat", "tags": "채팅 비서 ai", "pinned": True,
             "action": lambda: ran.append("chat")},
            {"name": "⚡ 영역 선택 캡처", "target": "cmd:capture", "tags": "스크린샷 ocr", "pinned": False,
             "action": lambda: ran.append("capture")},
        ]
        launcher = ex.Launcher()
        launcher.counts = {}
        launcher.index = []
        # 빈 검색어에는 pinned 항목 노출
        empty_res = launcher.search("", n=5, commands=commands)
        self.assertEqual([r["target"] for r in empty_res], ["cmd:chat"])
        # 태그 및 초성 검색
        ocr_res = launcher.search("ocr", n=5, commands=commands)
        self.assertEqual(ocr_res[0]["target"], "cmd:capture")
        cho_res = launcher.search("ㅅㅍ", n=5, commands=commands)
        self.assertEqual(cho_res[0]["target"], "cmd:chat")
        # action 콜백 실행 (디스크 저장 모킹)
        with mock.patch.object(ex, "save_json"):
            self.assertTrue(launcher.run(ocr_res[0]))
        self.assertEqual(ran, ["capture"])


class AlertsAndUiSmokeTests(unittest.TestCase):
    def test_alert_styles(self):
        for kind in ("reminder", "timer", "health", "info"):
            self.assertIn(kind, alerts.STYLES)
            icon, light_c, dark_c = alerts.STYLES[kind]
            self.assertTrue(icon)
            self.assertEqual(len(light_c), 4)
            self.assertEqual(len(dark_c), 4)
            for hc_mode in ("high_contrast_dark", "high_contrast_light"):
                self.assertIn(kind, alerts.HC_STYLES[hc_mode])
                self.assertEqual(len(alerts.HC_STYLES[hc_mode][kind]), 4)

    def test_weekly_report_high_contrast_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            stats = prod.Stats.__new__(prod.Stats)
            stats.data = {}
            journal = prod.Journal.__new__(prod.Journal)
            journal.data = {}
            with mock.patch.object(prod, "REPORTS_DIR", tmp):
                path = prod.weekly_report(stats, journal, 6, True,
                                          theme_mode="high_contrast_dark", font_scale="xlarge")
                with open(path, encoding="utf-8") as f:
                    html = f.read()
            self.assertIn("Noto Sans KR", html)
            self.assertIn("font-size:18px", html)
            self.assertIn("#0c1018", html)
            self.assertIn("@media print", html)

    def test_windows_build_and_theme_smoke(self):
        root = tk.Tk()
        root.withdraw()
        try:
            settings = dict(config.DEFAULT_SETTINGS)
            settings["theme"] = "high_contrast_dark"
            settings["font_scale"] = "large"
            dummy_app = SimpleNamespace(
                root=root,
                settings=settings,
                pets=[],
                chats={},
                ui_windows={},
                hotkeys=SimpleNamespace(failed=[]),
                launcher=ex.Launcher(),
                fullscreen=None,
                dnd=False,
                theme_mode=lambda: theme.resolve_theme(settings.get("theme", "high_contrast_dark")),
                is_dark=lambda: theme.is_dark_mode(settings.get("theme", "high_contrast_dark")),
                font_scale=lambda: theme.normalize_font_scale(settings.get("font_scale", "large")),
                font_family=lambda: theme.normalize_font_family(settings.get("font_family", "auto")),
                work_area=lambda x, y: (0, 0, 1920, 1040),
                group_choices=lambda: [("", "기본 (16)"), ("dino", "공룡 (7)")],
                set_group=lambda g: None,
                set_theme=lambda m: settings.update({"theme": m}),
                set_font_scale=lambda sc: settings.update({"font_scale": sc}),
                cycle_theme=lambda: None,
                open_window=lambda k: None,
                open_super_chat=lambda: None,
                on_hotkey=lambda k: None,
                start_capture=lambda full=False: None,
                open_reminder_form=lambda: None,
                open_workset=lambda: None,
                toggle_visible=lambda: None,
                toggle_freeze=lambda: None,
                save_settings=lambda: None,
                apply_settings=lambda new: settings.update(new),
                hotkey_bindings=lambda: prod.resolve_hotkeys(settings.get("hotkey_map")),
                set_hotkeys=lambda m: settings.update({"hotkey_map": dict(m)}),
                stop_hotkeys=lambda: None,
                start_hotkeys=lambda: None,
                stop_bash=lambda: None,
                todo_update=lambda tid, text, due=..., star=None: None,
            )
            dummy_app.launcher.built = 10**12  # 시작 메뉴 디스크 스캔 건너뜀
            dummy_app.launcher.index = []

            for cls in (ui_guides.ShortcutWindow, ui_guides.HotkeyConfigWindow,
                        ui_guides.WelcomeWindow, ui_guides.HelpGuideWindow,
                        prod.SettingsWindow, ex.LauncherWindow, pg.BashWindow):
                w = cls(dummy_app)
                self.assertTrue(w.alive())
                if cls is ui_guides.HelpGuideWindow:
                    self.assertEqual(len(w.canvases), 4)
                    for cv, _ in w.canvases:
                        self.assertGreater(len(cv.find_all()), 5)
                    settings["theme"] = "high_contrast_light"
                    w.apply_theme()
                    settings["theme"] = "high_contrast_dark"
                if cls in (prod.SettingsWindow, ui_guides.HotkeyConfigWindow):
                    self.assertFalse(w.has_unsaved())
                if cls is pg.BashWindow:
                    # 고대비 라이트로 전환해도 터미널 배경은 어두운 고대비 유지
                    settings["theme"] = "high_contrast_light"
                    settings["font_scale"] = "xlarge"
                    w.apply_theme()
                    self.assertEqual(str(w.text.cget("bg")).lower(),
                                     theme.palette("high_contrast_light")["term_bg"])
                    settings["theme"] = "high_contrast_dark"
                    settings["font_scale"] = "large"
                w.close()
                self.assertFalse(w.alive())

            # 할 일 수정 창 스모크 테스트
            sample_todo = {"id": 1, "text": "우유 사기", "due": "2026-12-20", "star": 1}
            te = prod.TodoEditWindow(dummy_app, sample_todo)
            self.assertTrue(te.alive())
            self.assertFalse(te.has_unsaved())
            te.text_var.set("우유 2팩 사기")
            self.assertTrue(te.has_unsaved())
            te.save()
            self.assertFalse(te.alive())

            # 알림 팝업 고대비 다크/라이트 + 다중 팝업 '모두 닫기' 스모크 테스트
            mgr = alerts.Alerts(dummy_app)
            mgr.show("할 일", "테스트 알림 1", timeout=60, kind="reminder")
            settings["theme"] = "high_contrast_light"
            mgr.show("타이머", "테스트 타이머 2", timeout=60, kind="timer")
            self.assertEqual(len(mgr.shown), 2)
            mgr.shown[0].pause_timer()
            mgr.shown[0].resume_timer()
            mgr.close_all()
            self.assertEqual(len(mgr.shown), 0)

            # 1) 그림 도움말 탭 전환 단축 동작 확인
            hg = ui_guides.HelpGuideWindow(dummy_app)
            hg.select_tab(2)
            self.assertEqual(hg.nb.index(hg.nb.select()), 2)
            hg.step_tab(1)
            self.assertEqual(hg.nb.index(hg.nb.select()), 3)
            hg.step_tab(1)
            self.assertEqual(hg.nb.index(hg.nb.select()), 0)
            hg.close()

            # 2) 통합 설정 실시간 검색 -> 일치하는 탭 자동 선택 확인
            sw = prod.SettingsWindow(dummy_app)
            sw.find_var.set("투명도")
            self.assertEqual(sw.nb.index(sw.nb.select()), 2)  # 펫 · 표시 탭
            sw.find_var.set("포스트잇")
            self.assertEqual(sw.nb.index(sw.nb.select()), 4)  # 화면 · 백업 탭
            sw._clear_find()
            sw.close()

            # 3) MemoEditWindow 닫기(Esc/닫기) 시 확인 팝업 없이 자동 저장 및 _memo_editors 정리 확인
            memos = prod.MemoStore.__new__(prod.MemoStore)
            memos.items = []
            memos.save = lambda: None
            memos.add("원래 메모")
            dummy_app.memos = memos
            dummy_app.memo_update = lambda m, t: memos.update(m, t)
            me = prod.MemoEditWindow(dummy_app, memos.items[0])
            me.text.insert("end", "\n추가 줄")
            with mock.patch("tkinter.messagebox.askyesno", side_effect=AssertionError("불필요한 확인창 호출")):
                me.close_if_safe()
            self.assertFalse(me.alive())
            self.assertIn("추가 줄", memos.items[0]["text"])
            self.assertNotIn(me, getattr(dummy_app, "_memo_editors", ()))

            # 4) ChatWindow Tab 자동완성 순환 및 마지막 답변 복사 확인
            dummy_pet = SimpleNamespace(
                role="super", species="치이카와", name="비서", hello="안녕!",
                chat_log=[("치이카와", "첫 인사예요!"), (None, "오늘"), ("치이카와", "마지막 답변 테스트")],
                center=lambda: (400, 400),
                brain=SimpleNamespace(suggestions=[], suggest_title=""),
            )
            dummy_app.role_label = lambda p: "슈퍼 비서"
            dummy_app.chat_send = lambda p, t: None
            cw = chat_ui.ChatWindow(dummy_app, dummy_pet)
            cw.entry.insert(0, "오늘")
            cw.update_autocomplete()
            self.assertTrue(len(cw.ac_shown) >= 2)
            first_ac, second_ac = cw.ac_shown[0], cw.ac_shown[1]
            cw.on_entry_tab()
            self.assertEqual(cw.entry.get().strip(), first_ac)
            cw.on_entry_tab()
            self.assertEqual(cw.entry.get().strip(), second_ac)
            cw.copy_last_reply()
            self.assertEqual(root.clipboard_get(), "마지막 답변 테스트")
            # 대화 내 검색 및 하이라이트 동작 확인
            cw.toggle_find_bar(show=True)
            cw.find_var.set("답변")
            self.assertEqual(len(cw._find_hits), 1)
            cw.hide_find_bar()
            self.assertEqual(len(cw._find_hits), 0)
            cw.close()

            # 5) 다단계 삭제 되돌리기(WorkMixin.trash_stack) 및 습관 이름 변경·캡처 표시하기 Redo 확인
            import app_work
            import capture as cap
            import phrases as ph
            from PIL import Image

            class _WorkDummy(app_work.WorkMixin):
                def __init__(self):
                    self.todos = prod.TodoList.__new__(prod.TodoList)
                    self.todos.items = []
                    self.todos.save = lambda: None
                    self.memos = prod.MemoStore.__new__(prod.MemoStore)
                    self.memos.items = []
                    self.memos.save = lambda: None
                    self.pomo_task = None
                    self.memo_holder = None
                    self.pets = []
                    self.stickies = None
                    self.tray = None
                    self.ui_windows = {}
                def update_sign(self): pass
                def refresh_windows_ui(self): pass
                def pick_holder(self, *a): return None

            wd = _WorkDummy()
            t1 = wd.todos.add("첫 할 일")
            t2 = wd.todos.add("둘째 할 일")
            wd.todo_delete(t1["id"])
            wd.todo_delete(t2["id"])
            self.assertEqual(len(wd.todos.items), 0)
            self.assertIn("둘째 할 일", wd.undo_delete())
            self.assertIn("첫 할 일", wd.undo_delete())
            self.assertEqual(len(wd.todos.items), 2)

            hs = ex.HabitStore.__new__(ex.HabitStore)
            hs.items = [{"id": 1, "name": "물 마시기", "days": ["2026-12-18"]}]
            hs.save = lambda: None
            self.assertTrue(hs.rename(1, "물 2L 마시기"))
            self.assertEqual(hs.items[0]["name"], "물 2L 마시기")
            self.assertEqual(hs.items[0]["days"], ["2026-12-18"])

            # 캡처 MarkupWindow 되돌리기(Undo) / 다시 실행(Redo) / 굵기 변경 스모크 테스트
            with tempfile.TemporaryDirectory() as tmp:
                img_path = os.path.join(tmp, "sample.png")
                Image.new("RGB", (320, 200), (240, 240, 240)).save(img_path)
                mw = cap.MarkupWindow(dummy_app, img_path)
                mw.set_thickness(1.8)
                mw.ops.append(("box", "#e53935", 1.8, [(10, 10), (120, 90)]))
                mw.undo()
                self.assertEqual(len(mw.ops), 0)
                self.assertEqual(len(mw.redo_ops), 1)
                mw.redo()
                self.assertEqual(len(mw.ops), 1)
                mw.close()

            # 추가 보조 창(일지, 알림 추가, 프로그램, 명언) 빌드 스모크 테스트
            dummy_app.journal = prod.Journal.__new__(prod.Journal)
            dummy_app.journal.data = {"2026-12-18": {"plan": ["기획서"], "review": "순조로움", "mood": "좋음"}}
            dummy_app.reminders = []
            dummy_app.programs = SimpleNamespace(items=[])
            dummy_app.role_pet = lambda r: None
            dummy_app.phrases = ph.PhraseStore.__new__(ph.PhraseStore)
            dummy_app.phrases.items = {k: [] for k in ph.KINDS}
            for extra_cls in (prod.JournalWindow, prod.ReminderForm, pg.ProgramWindow, ph.PhraseWindow):
                ew = extra_cls(dummy_app)
                self.assertTrue(ew.alive())
                ew.close()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
