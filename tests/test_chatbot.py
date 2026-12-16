"""chatbot / chat_data / chat_ui 단위 테스트."""
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import chat_data
import chat_ui
import chatbot


class ChatbotModuleSplitTests(unittest.TestCase):
    def test_reexports_preserve_backwards_compatibility(self):
        self.assertIs(chatbot.ChatWindow, chat_ui.ChatWindow)
        self.assertIs(chatbot.ROLES, chat_data.ROLES)
        self.assertIs(chatbot.HELP, chat_data.HELP)
        self.assertIs(chatbot.NOUNS, chat_data.NOUNS)
        self.assertEqual(chatbot.SUPER, chat_data.SUPER)
        self.assertEqual(set(chat_data.ROLES), set(chat_data.HELP))
        self.assertEqual(set(chat_data.ROLES), set(chat_data.NOUNS))


class KoreanParsingTests(unittest.TestCase):
    def test_jamo_and_typo_correction(self):
        self.assertTrue(chatbot.close_word("메묘", "메모"))
        self.assertEqual(chatbot.fix_typos("메묘 목록"), "메모 목록")
        self.assertEqual(chatbot.fix_typos("할인 목록"), "할 일 목록")
        self.assertIsNone(chatbot.fix_typos("할 일 목록"))

    def test_josa_selection(self):
        self.assertEqual(chatbot.josa("보고서을(를)"), "보고서를")
        self.assertEqual(chatbot.josa("파일을(를)"), "파일을")
        self.assertEqual(chatbot.josa("회의이(가)"), "회의가")
        self.assertEqual(chatbot.josa("책이(가)"), "책이")

    def test_number_extraction(self):
        self.assertEqual(chatbot.number("2번 완료"), 2)
        self.assertIsNone(chatbot.number("2번째"))
        self.assertIsNone(chatbot.number("목록 보여줘"))

    def test_safe_calculator(self):
        self.assertEqual(chatbot.calc("12 + 34 * 2"), "80")
        self.assertEqual(chatbot.calc("(10 - 2) / 4"), "2")
        self.assertEqual(chatbot.calc("10 / 0"), "0으로는 나눌 수 없어요.")
        self.assertIsNone(chatbot.calc("__import__('os').system('echo hi')"))
        self.assertIsNone(chatbot.calc("안녕"))

    def test_role_detection(self):
        self.assertEqual(chatbot.detect("할 일 추가: 우유 사기"), "todo")
        self.assertEqual(chatbot.detect("메모 찾기 회의"), "memo")
        self.assertEqual(chatbot.detect("30분 뒤에 빨래 알려줘"), "reminder")
        self.assertEqual(chatbot.detect("집중 시작"), "pomo")
        self.assertEqual(chatbot.detect("스트레칭 했어"), "health")
        self.assertEqual(chatbot.detect("영역 캡처"), "capture")
        self.assertEqual(chatbot.detect("오늘 뉴스"), "news")
        self.assertEqual(chatbot.detect("구글: 파이썬"), "search")
        self.assertEqual(chatbot.detect("크롤링: https://example.com"), "crawl")
        self.assertEqual(chatbot.detect("명언 보여줘"), "phrase")

    def test_bash_command_parsing(self):
        self.assertEqual(chatbot.bash_command("bash: ls -la"), "ls -la")
        self.assertEqual(chatbot.bash_command("$ git status"), "git status")
        self.assertEqual(chatbot.bash_command("bash 실행해줘"), "")
        self.assertIsNone(chatbot.bash_command("안녕"))

    def test_parse_edit_command(self):
        self.assertEqual(chatbot.parse_edit("1번 할 일 수정: 우유 2팩 사기"), ("1번 할 일", "우유 2팩 사기"))
        self.assertEqual(chatbot.parse_edit("2번 메모를 회의실 5층으로 바꿔줘"), ("2번 메모", "회의실 5층"))
        self.assertEqual(chatbot.parse_edit("1번 수정해줘"), ("1번", None))
        self.assertIsNone(chatbot.parse_edit("할 일 추가: 우유 사기"))

    def test_find_time_parsing(self):
        now = 1_700_000_000.0
        when, rep, rest, err = chatbot.find_time("30분 뒤에 스트레칭 알려줘", now=now)
        self.assertIsNone(err)
        self.assertEqual(rep["type"], "none")
        self.assertAlmostEqual(when, now + 1800, delta=2)
        self.assertIn("스트레칭", rest)

        when2, rep2, _, err2 = chatbot.find_time("50분마다 물 마시기 알려줘", now=now)
        self.assertIsNone(err2)
        self.assertEqual(rep2, {"type": "interval", "minutes": 50})
        self.assertAlmostEqual(when2, now + 3000, delta=2)

        _, _, _, err3 = chatbot.find_time("9999분마다 알림", now=now)
        self.assertIsNotNone(err3)


if __name__ == "__main__":
    unittest.main()
