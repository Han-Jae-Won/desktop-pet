"""UI 및 사용성 개선 기능 단위·스모크 테스트 (theme, chat_ui, launcher, alerts, ui_guides, settings)."""
import os
import sys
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
import theme
import ui_guides


class ThemeAndConfigTests(unittest.TestCase):
    def test_theme_modes_and_palettes(self):
        self.assertTrue(theme.is_dark_mode("dark"))
        self.assertFalse(theme.is_dark_mode("light"))
        for dark in (False, True):
            p = theme.palette(dark)
            for key in ("bg", "surface", "fg", "muted", "accent", "btn_bg", "chat_me", "chat_pet", "sugg_bg"):
                self.assertIn(key, p)
                self.assertTrue(p[key].startswith("#"))

    def test_new_default_settings_and_hotkeys(self):
        self.assertIn("theme", config.DEFAULT_SETTINGS)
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

    def test_windows_build_and_theme_smoke(self):
        root = tk.Tk()
        root.withdraw()
        try:
            settings = dict(config.DEFAULT_SETTINGS)
            settings["theme"] = "dark"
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
                is_dark=lambda: True,
                work_area=lambda x, y: (0, 0, 1920, 1040),
                group_choices=lambda: [("", "기본 (16)"), ("dino", "공룡 (7)")],
                set_group=lambda g: None,
                set_theme=lambda m: None,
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
                todo_update=lambda tid, text, due=..., star=None: None,
            )
            dummy_app.launcher.built = 10**12  # 시작 메뉴 디스크 스캔 건너뜀
            dummy_app.launcher.index = []

            for cls in (ui_guides.ShortcutWindow, ui_guides.HotkeyConfigWindow,
                        ui_guides.WelcomeWindow, prod.SettingsWindow, ex.LauncherWindow):
                w = cls(dummy_app)
                self.assertTrue(w.alive())
                if cls in (prod.SettingsWindow, ui_guides.HotkeyConfigWindow):
                    self.assertFalse(w.has_unsaved())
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

            # 알림 팝업 다크모드 + 다중 팝업 '모두 닫기' 스모크 테스트
            mgr = alerts.Alerts(dummy_app)
            mgr.show("할 일", "테스트 알림 1", timeout=60, kind="reminder")
            mgr.show("타이머", "테스트 타이머 2", timeout=60, kind="timer")
            self.assertEqual(len(mgr.shown), 2)
            mgr.shown[0].pause_timer()
            mgr.shown[0].resume_timer()
            mgr.close_all()
            self.assertEqual(len(mgr.shown), 0)
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
