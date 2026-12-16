"""핵심 모듈 단위 테스트 (shell, net, llm, backup, winmove, capture, fun, desk_icons)."""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import backup
import capture
import desk_icons
import fun
import llm
import net
import shell
import winmove


class ShellTests(unittest.TestCase):
    def test_risky_command_detection(self):
        self.assertTrue(shell.RISKY.search("rm -rf /tmp/foo"))
        self.assertTrue(shell.RISKY.search("git push origin main"))
        self.assertTrue(shell.RISKY.search("echo hi > out.txt"))
        self.assertFalse(shell.RISKY.search("ls -la"))
        self.assertFalse(shell.RISKY.search("git status"))
        self.assertFalse(shell.RISKY.search("echo ok >/dev/null"))

    def test_clean_and_split_args(self):
        self.assertEqual(shell.clean("\x1b[32mhello\x1b[0m\r\n"), "hello")
        self.assertEqual(shell.split_args('--flag "hello world" plain'), ["--flag", "hello world", "plain"])
        self.assertEqual(shell.decode("한글".encode("cp949")), "한글")

    def test_startfile_restores_env_under_meipass(self):
        self.assertTrue(hasattr(shell, "_env_lock"))
        fake_base = r"C:\Temp\_MEI12345"
        orig_path = f"{fake_base};C:\\Windows\\System32"
        seen = {}

        def fake_startfile(*args):
            seen["args"] = args
            seen["pyi"] = "_PYI_TEST" in os.environ
            seen["path"] = os.environ.get("PATH", "")

        with mock.patch.object(sys, "_MEIPASS", fake_base, create=True), \
                mock.patch.dict(os.environ, {"_PYI_TEST": "1", "PATH": orig_path}, clear=False), \
                mock.patch.object(os, "startfile", side_effect=fake_startfile), \
                mock.patch("ctypes.windll.kernel32.SetDllDirectoryW") as mock_dll:
            shell.startfile("https://example.com")
            self.assertEqual(seen["args"], ("https://example.com",))
            self.assertFalse(seen["pyi"])
            self.assertNotIn(fake_base, seen["path"])
            self.assertEqual(os.environ.get("_PYI_TEST"), "1")
            self.assertEqual(os.environ.get("PATH"), orig_path)
            self.assertEqual(mock_dll.call_count, 2)


class NetTests(unittest.TestCase):
    def test_safe_url_validation(self):
        self.assertEqual(net.safe_url("https://example.com/경로"), "https://example.com/%EA%B2%BD%EB%A1%9C")
        for bad in ("file:///etc/passwd", "javascript:alert(1)", "http://user:pass@example.com", "not-a-url"):
            with self.assertRaises(net.NetError):
                net.safe_url(bad)

    def test_search_url_and_page_parser(self):
        self.assertIn("https://www.google.com/search?q=", net.search_url("파이썬"))
        parser = net.PageParser()
        parser.feed("<html><head><title>제목</title><style>body{}</style></head>"
                    "<body><script>evil()</script><p>본문입니다</p></body></html>")
        self.assertEqual(parser.title.strip(), "제목")
        text = "".join(parser.parts)
        self.assertIn("본문입니다", text)
        self.assertNotIn("evil()", text)


class LlmTests(unittest.TestCase):
    def test_check_url_allows_only_localhost(self):
        self.assertEqual(llm.check_url("http://localhost:11434"), ("http://localhost:11434", False))
        self.assertEqual(llm.check_url("127.0.0.1:1234/v1/"), ("http://127.0.0.1:1234/v1", True))
        self.assertEqual(llm.check_url("http://[::1]:11434"), ("http://[::1]:11434", False))
        for bad in ("", "https://api.openai.com/v1", "http://192.168.0.10:11434", "ftp://localhost:11434"):
            with self.assertRaises(net.NetError):
                llm.check_url(bad)

    def test_strip_think_and_history(self):
        self.assertEqual(llm.strip_think("<think>내부 생각</think>답변입니다").strip(), "답변입니다")
        msgs = llm.history([(None, "안녕"), ("pet", "🤖 물어보는 중"), ("pet", "반가워!")], "pet")
        self.assertEqual(msgs, [{"role": "user", "content": "안녕"}, {"role": "assistant", "content": "반가워!"}])


class BackupTests(unittest.TestCase):
    def test_backup_restore_and_recover(self):
        with tempfile.TemporaryDirectory() as tmp:
            bdir = os.path.join(tmp, "backups")
            todos_path = os.path.join(tmp, "todos.json")
            with open(todos_path, "w", encoding="utf-8") as f:
                json.dump([{"text": "테스트"}], f, ensure_ascii=False)

            with mock.patch.object(backup, "DATA_DIR", tmp), mock.patch.object(backup, "BACKUP_DIR", bdir):
                zpath = backup.make_backup("manual")
                self.assertIsNotNone(zpath)
                self.assertEqual(len(backup.list_backups()), 1)

                # 손상된 파일 자동 복구 검증
                with open(todos_path, "w", encoding="utf-8") as f:
                    f.write("{broken json")
                recovered = backup.recover(todos_path)
                self.assertEqual(recovered, [{"text": "테스트"}])
                self.assertTrue(os.path.exists(todos_path + ".broken"))

                # Zip Slip 경로 무시 및 정상 복원 검증
                slip_zip = os.path.join(bdir, "backup-20261216-000001-manual.zip")
                with zipfile.ZipFile(slip_zip, "w") as z:
                    z.writestr("../evil.json", '{"bad": true}')
                    z.writestr("todos.json", json.dumps([{"text": "복원됨"}]))
                restored = backup.restore(slip_zip)
                self.assertEqual(restored, ["todos.json"])
                self.assertFalse(os.path.exists(os.path.join(os.path.dirname(tmp), "evil.json")))


class WinMoveCaptureFunTests(unittest.TestCase):
    def test_winmove_next_place(self):
        mons = [((0, 0, 1920, 1080), (0, 0, 1920, 1040)),
                ((1920, 0, 3200, 720), (1920, 0, 3200, 680))]
        self.assertIsNone(winmove.next_place((100, 100, 900, 900), [mons[0]]))
        # 큰 창(800x800)을 작은 모니터(높이 680)로 옮기면 여백 맞춰 축소
        x, y, w, h, nxt = winmove.next_place((100, 100, 900, 900), mons)
        self.assertEqual(nxt, 1)
        self.assertGreaterEqual(x, 1920)
        self.assertEqual(w, 800)
        self.assertEqual(h, 680 - 2 * winmove.MARGIN)
        # 원래 크기(want)를 전달해 큰 모니터로 돌아오면 복원
        _, _, w2, h2, nxt2 = winmove.next_place((x, y, x + w, y + h), mons, want=(800, 800))
        self.assertEqual(nxt2, 0)
        self.assertEqual((w2, h2), (800, 800))

    def test_capture_join_lines(self):
        boxes = [
            [[100, 10], [160, 10], [160, 30], [100, 30]],
            [[10, 12], [80, 12], [80, 32], [10, 32]],
            [[10, 60], [90, 60], [90, 80], [10, 80]],
        ]
        texts = ["월드", "헬로", "다음줄"]
        self.assertEqual(capture.join_lines(boxes, texts), "헬로 월드\n다음줄")

    def test_fun_helpers(self):
        self.assertEqual(fun.parse_timer("라면 3분"), (180, "라면"))
        self.assertIsNone(fun.parse_timer("30분 뒤에 회의 알려줘"))
        self.assertEqual(fun.fmt_left(65), "01:05")
        self.assertEqual(fun.parse_health("물 2잔 마셨어"), ("water", 2))
        self.assertEqual(fun.parse_health("물 한 잔 취소"), ("water", -1))
        self.assertEqual(fun.clip_transform("  a   b\n\n\nc ", "space")[0], "a b\n\nc")


class DeskIconsComTests(unittest.TestCase):
    def test_com_uninitialize_called_only_when_initialized(self):
        with mock.patch.object(desk_icons, "desktop_listview", return_value=1234), \
                mock.patch.object(desk_icons.oleacc, "AccessibleObjectFromWindow", side_effect=OSError), \
                mock.patch.object(desk_icons.ole32, "CoInitialize", return_value=0), \
                mock.patch.object(desk_icons.ole32, "CoUninitialize") as mock_uninit:
            self.assertEqual(desk_icons.icons(), [])
            mock_uninit.assert_called_once()

        # RPC_E_CHANGED_MODE (-2147417850) 인 경우에는 CoUninitialize 를 호출하지 않음
        with mock.patch.object(desk_icons, "desktop_listview", return_value=1234), \
                mock.patch.object(desk_icons.oleacc, "AccessibleObjectFromWindow", side_effect=OSError), \
                mock.patch.object(desk_icons.ole32, "CoInitialize", return_value=-2147417850), \
                mock.patch.object(desk_icons.ole32, "CoUninitialize") as mock_uninit:
            self.assertEqual(desk_icons.icons(), [])
            mock_uninit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
