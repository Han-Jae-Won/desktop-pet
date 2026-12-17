"""PC 바탕화면 포스트잇 (sticky.py) 및 할 일·메모·챗봇 양방향 연동 테스트."""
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

import autostart
import chatbot as bot
import config
import productivity as prod
import sticky
import theme


def _make_dummy_app(root, tmpdir):
    settings = dict(config.DEFAULT_SETTINGS)
    todos = prod.TodoList.__new__(prod.TodoList)
    todos.items = []
    todos.save = lambda: None
    memos = prod.MemoStore.__new__(prod.MemoStore)
    memos.items = []
    memos.save = lambda: None

    app = SimpleNamespace(
        root=root,
        settings=settings,
        todos=todos,
        memos=memos,
        pets=[],
        chats={},
        ui_windows={},
        timers=[],
        last_alert=None,
        programs=SimpleNamespace(items=[], find_names=lambda t: []),
        theme_mode=lambda: theme.resolve_theme(settings["theme"]),
        is_dark=lambda: theme.is_dark_mode(settings["theme"]),
        font_scale=lambda: theme.normalize_font_scale(settings["font_scale"]),
        font_family=lambda: theme.normalize_font_family(settings["font_family"]),
        save_settings=lambda: None,
        open_window=lambda k: None,
        role_pet=lambda r: None,
        super_pet=lambda: None,
    )
    app.stickies = sticky.StickyManager(app, path=os.path.join(tmpdir, "stickies.json"))

    def todo_add(text):
        todos.add(text)
        app.stickies.sync_todos()

    def todo_set_done(tid, done):
        todos.set_done(tid, done)
        app.stickies.sync_todos()

    def memo_add(text):
        memos.add(text)
        app.stickies.sync_memos()

    def after_memo_change():
        app.stickies.sync_memos()

    app.todo_add = todo_add
    app.todo_set_done = todo_set_done
    app.memo_add = memo_add
    app.after_memo_change = after_memo_change
    app.sticky_open_todo = lambda: app.stickies.open_todo_sticky()
    app.sticky_open_memos = lambda: app.stickies.open_memo_board_sticky()
    app.sticky_new_memo = lambda text="", color=None: app.stickies.create_memo_sticky(text=text, color=color)
    app.sticky_pin_memo = lambda memo, color=None: app.stickies.toggle_memo_pin(memo)
    app.sticky_arrange = lambda: app.stickies.arrange()
    app.sticky_toggle_all = lambda: app.stickies.toggle_visible()
    return app


class StickyNotesTests(unittest.TestCase):
    def test_desktop_first_startup_and_todo_sync(self):
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                app = _make_dummy_app(root, tmp)
                # 첫 실행: 바탕화면에 '오늘 할 일' + '메모' 포스트잇이 넉넉한 크기로 기본 배치됨
                self.assertTrue(app.stickies.has_todo_sticky())
                self.assertTrue(app.stickies.has_memo_board_sticky())
                app.stickies.start()
                self.assertIn("todo", app.stickies.windows)
                self.assertIn("memo_board", app.stickies.windows)
                todo_win = app.stickies.windows["todo"]
                memo_board_win = app.stickies.windows["memo_board"]
                self.assertTrue(todo_win.alive())
                self.assertTrue(memo_board_win.alive())
                self.assertGreaterEqual(todo_win.rec["w"], 340)
                self.assertGreaterEqual(todo_win.rec["h"], 340)
                self.assertGreaterEqual(memo_board_win.rec["w"], 340)

                # 메모 모음 포스트잇 인라인 입력 -> app.memos + 포스트잇 제목 카운트 실시간 연동
                memo_board_win.todo_entry.insert(0, "장보기: 우유, 달걀")
                memo_board_win._add_memo_inline()
                self.assertEqual(len(app.memos.items), 1)
                self.assertIn("(1)", memo_board_win.title_lbl.cget("text"))

                # 외부(app.memo_add)에서 메모 추가 시에도 메모 모음 포스트잇 즉시 동기화
                app.memo_add("회의실 3층")
                self.assertIn("(2)", memo_board_win.title_lbl.cget("text"))

                # 포스트잇 입력 칸에서 할 일 추가 -> app.todos 에 반영
                todo_win.todo_entry.insert(0, "견적서 회신하기")
                todo_win._add_todo_inline()
                self.assertEqual(len(app.todos.items), 1)
                self.assertEqual(app.todos.items[0]["text"], "견적서 회신하기")
                self.assertIn("(1)", todo_win.title_lbl.cget("text"))

                # 완료 처리 -> 포스트잇 카운트 즉시 동기화
                app.todo_set_done(app.todos.items[0]["id"], True)
                self.assertIn("(0)", todo_win.title_lbl.cget("text"))

                # 색상 변경, 잠금/가리기, 접기, 항상 위, 테마 재적용
                todo_win.cycle_color("green")
                self.assertEqual(todo_win.rec["color"], "green")
                todo_win.toggle_lock()
                self.assertTrue(todo_win.rec["locked"])
                todo_win.toggle_lock()
                self.assertFalse(todo_win.rec["locked"])
                todo_win.toggle_collapse()
                self.assertTrue(todo_win.rec["collapsed"])
                todo_win.toggle_collapse()
                todo_win.toggle_topmost()
                self.assertTrue(todo_win.rec["topmost"])
                app.stickies.apply_theme()

                app.stickies.close_all()
        finally:
            root.destroy()

    def test_memo_sticky_two_way_sync_and_persistence(self):
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                app = _make_dummy_app(root, tmp)
                app.stickies.start()

                # 새 메모 포스트잇 생성 -> memos.items 에 자동 등록
                w = app.stickies.create_memo_sticky("장보기\n우유, 달걀", color="green")
                self.assertTrue(w.alive())
                self.assertEqual(len(app.memos.items), 1)
                memo = app.memos.items[0]
                self.assertTrue(app.stickies.is_memo_pinned(memo))
                self.assertEqual(w.rec["color"], "green")

                # 포스트잇에서 직접 수정 -> memos.items 에 자동 반영
                w.text.delete("1.0", "end")
                w.text.insert("1.0", "장보기\n우유, 달걀, 커피 원두")
                w._flush_memo_edit()
                self.assertIn("커피 원두", memo["text"])

                # 떼기(detach) 해도 메모 원본은 유지
                rid = w.rec["id"]
                app.stickies.detach(rid)
                self.assertFalse(app.stickies.is_memo_pinned(memo))
                self.assertEqual(len(app.memos.items), 1)

                # 다시 붙이기 후 메모 원본 삭제 -> 포스트잇 자동 정리
                w2 = app.stickies.pin_memo(memo, color="purple")
                self.assertTrue(w2.alive())
                app.memos.delete(0)
                app.stickies.sync_memos()
                self.assertFalse(w2.alive())
                self.assertEqual(len([r for r in app.stickies.records if r["kind"] == "memo"]), 0)

                app.stickies.close_all()
        finally:
            root.destroy()

    def test_chatbot_sticky_commands(self):
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                app = _make_dummy_app(root, tmp)
                app.stickies.start()
                brain = bot.Brain(app)
                pet = SimpleNamespace(role=bot.SUPER, species="슈퍼비서", name="비서", hello="안녕!")

                with mock.patch.object(brain, "aliases", return_value={}):
                    # 색상 지정 + 내용 붙여넣기
                    res = brain.answer("보라 포스트잇 붙여줘: 프로젝트 아이디어 정리", bot.SUPER, pet)
                    self.assertTrue(any("포스트잇" in msg for _, msg in res))
                    self.assertEqual(len(app.memos.items), 1)
                    self.assertEqual(app.memos.items[0]["text"], "프로젝트 아이디어 정리")
                    memo_recs = [r for r in app.stickies.records if r["kind"] == "memo"]
                    self.assertEqual(memo_recs[0]["color"], "purple")

                    # 할 일 포스트잇 / 메모 모음 포스트잇
                    res_todo = brain.answer("할 일 포스트잇 붙여줘", bot.SUPER, pet)
                    self.assertTrue(any("오늘 할 일 포스트잇" in msg for _, msg in res_todo))
                    res_mb = brain.answer("메모 포스트잇 붙여줘", bot.SUPER, pet)
                    self.assertTrue(any("메모 모음 포스트잇" in msg for _, msg in res_mb))

                    # 숨기기 / 다시 보이기 / 정리
                    brain.answer("포스트잇 숨겨줘", bot.SUPER, pet)
                    self.assertFalse(app.stickies.visible)
                    brain.answer("포스트잇 보여줘", bot.SUPER, pet)
                    self.assertTrue(app.stickies.visible)
                    res_arr = brain.answer("포스트잇 정리해줘", bot.SUPER, pet)
                    self.assertTrue(any("정렬" in msg for _, msg in res_arr))

                app.stickies.close_all()
        finally:
            root.destroy()

    def test_v1_tiny_stickies_auto_upgrade_to_v2(self):
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "stickies.json")
                # 구버전(v1) 작은 크기(264x270) 할 일 단독 저장 파일 시뮬레이션
                prod.save_json(path, [{
                    "id": "todo", "kind": "todo", "memo_sid": None, "color": "yellow",
                    "x": 900, "y": 40, "w": 264, "h": 270,
                    "topmost": False, "locked": False, "collapsed": False,
                }])
                app = _make_dummy_app(root, tmp)
                self.assertTrue(app.stickies.has_todo_sticky())
                self.assertTrue(app.stickies.has_memo_board_sticky())
                todo_rec = next(r for r in app.stickies.records if r["kind"] == "todo")
                self.assertGreaterEqual(todo_rec["w"], 340)
                self.assertGreaterEqual(todo_rec["h"], 340)
        finally:
            root.destroy()

    def test_sticky_only_mode_and_mutex_release(self):
        # 뮤텍스 해제 후 is_main_running() 이 False, 다시 잡으면 True
        self.assertFalse(autostart.already_running(wait=0))
        try:
            self.assertTrue(autostart.is_main_running())
            autostart.release_mutex()
            self.assertFalse(autostart.is_main_running())
        finally:
            autostart.release_mutex()

        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                app = _make_dummy_app(root, tmp)
                quit_calls = []
                app.sticky_only = True
                app.tray = None
                app.quit = lambda keep_stickies=True: quit_calls.append(keep_stickies)
                app.stickies.start()
                self.assertEqual(len(app.stickies.windows), 2)

                # 트레이 없이도 할 일·메모 계속 동작
                app.todo_add("트레이 종료 후 추가한 할 일")
                app.memo_add("트레이 종료 후 추가한 메모")
                self.assertEqual(len(app.todos.items), 1)
                self.assertEqual(len(app.memos.items), 1)
                self.assertEqual(quit_calls, [])

                # 하나 떼면 아직 남아 있으므로 종료되지 않음
                ids = list(app.stickies.windows)
                app.stickies.detach(ids[0])
                self.assertEqual(quit_calls, [])

                # 마지막 포스트잇까지 떼면 완전 종료 요청
                app.stickies.detach(ids[1])
                self.assertEqual(quit_calls, [False])
        finally:
            root.destroy()

    def test_monitor_move_and_split_layouts(self):
        mons = [
            ((0, 0, 1920, 1080), (0, 0, 1920, 1040)),
            ((1920, 0, 3840, 1080), (1920, 0, 3840, 1040)),
        ]
        # 모니터 1 -> 모니터 2 이동
        rec = {"x": 100, "y": 100, "w": 400, "h": 420}
        self.assertEqual(sticky.monitor_index_of(rec, mons), 0)
        nx, ny, nw, nh = sticky.compute_move_to_monitor(rec, 1, mons)
        self.assertGreaterEqual(nx, 1920)
        self.assertLessEqual(nx + nw, 3840)
        self.assertEqual(sticky.monitor_index_of({"x": nx, "y": ny, "w": nw, "h": nh}, mons), 1)

        work = (1920, 0, 3840, 1040)
        # 좌·우 2분할 (2개 창): 좌/우 겹치지 않고 나란히 배치
        h2 = sticky.compute_split_rects(work, "h2", 2, offset=0, gap=10)
        self.assertEqual(len(h2), 2)
        self.assertLess(h2[0][0] + h2[0][2], h2[1][0])
        self.assertEqual(h2[0][1], h2[1][1])
        self.assertEqual(h2[0][3], h2[1][3])

        # 상·하 2분할 (2개 창): 상/하 겹치지 않고 세로 배치
        v2 = sticky.compute_split_rects(work, "v2", 2, offset=0, gap=10)
        self.assertEqual(len(v2), 2)
        self.assertLess(v2[0][1] + v2[0][3], v2[1][1])
        self.assertEqual(v2[0][0], v2[1][0])
        self.assertEqual(v2[0][2], v2[1][2])

        # 좌·우 3분할 / 4분할 (겹침 없이 나란히)
        h3 = sticky.compute_split_rects(work, "h3", 3, offset=0, gap=10)
        self.assertEqual(len(h3), 3)
        self.assertLess(h3[0][0] + h3[0][2], h3[1][0])
        self.assertLess(h3[1][0] + h3[1][2], h3[2][0])
        h4 = sticky.compute_split_rects(work, "h4", 4, offset=0, gap=10)
        self.assertEqual(len(h4), 4)
        for i in range(3):
            self.assertLess(h4[i][0] + h4[i][2], h4[i + 1][0])

        # 상·하 3분할 / 4분할 (겹침 없이 세로 배치)
        v3 = sticky.compute_split_rects(work, "v3", 3, offset=0, gap=10)
        self.assertEqual(len(v3), 3)
        self.assertLess(v3[0][1] + v3[0][3], v3[1][1])
        self.assertLess(v3[1][1] + v3[1][3], v3[2][1])
        v4 = sticky.compute_split_rects(work, "v4", 4, offset=0, gap=10)
        self.assertEqual(len(v4), 4)
        for i in range(3):
            self.assertLess(v4[i][1] + v4[i][3], v4[i + 1][1])

        # 단일 창 N분할 특정 칸 스냅
        self.assertEqual(sticky.compute_snap_slot(work, "h", 3, 1, gap=10), h3[1])
        self.assertEqual(sticky.compute_snap_slot(work, "v", 4, 2, gap=10), v4[2])

        # 4분할 (4개 창): 2x2 사분면 모두 겹치지 않음
        q4 = sticky.compute_split_rects(work, "q4", 4, offset=0, gap=10)
        self.assertEqual(len(q4), 4)
        self.assertLess(q4[0][0] + q4[0][2], q4[1][0])  # 좌상 < 우상
        self.assertLess(q4[0][1] + q4[0][3], q4[2][1])  # 좌상 < 좌하
        self.assertEqual(q4[1][0], q4[3][0])            # 우상 x == 우하 x
        self.assertEqual(q4[2][1], q4[3][1])            # 좌하 y == 우하 y

        # 단일 창 스냅
        br = sticky.compute_snap_rect(work, "br", gap=10)
        self.assertEqual(br, q4[3])

        # 실제 StickyNoteWindow UI 이동·분할·원복 스모크 테스트
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with mock.patch.object(sticky, "get_monitors", return_value=mons):
                    app = _make_dummy_app(root, tmp)
                    app.stickies.start()
                    w_todo = app.stickies.windows["todo"]
                    w_memo = app.stickies.windows["memo_board"]
                    w_todo.move_to_monitor(1)
                    self.assertGreaterEqual(w_todo.rec["x"], 1920)
                    w_memo.move_to_monitor(1)
                    self.assertGreaterEqual(w_memo.rec["x"], 1920)
                    # 모니터 2에서 좌우 2분할 -> 두 창이 모니터 2 좌/우로 배치됨
                    w_todo.split_current_monitor("h2")
                    self.assertNotEqual(w_todo.rec["x"], w_memo.rec["x"])
                    self.assertGreaterEqual(w_todo.rec["x"], 1920)
                    self.assertGreaterEqual(w_memo.rec["x"], 1920)
                    # 4분할 및 기본 크기 복원
                    w_todo.split_current_monitor("q4")
                    w_todo.restore_default_size()
                    app.stickies.close_all()
        finally:
            root.destroy()

    def test_todo_memo_icon_link_and_unlink(self):
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                app = _make_dummy_app(root, tmp)
                app.stickies.start()
                w_todo = app.stickies.windows["todo"]

                # 할 일 추가 후 📝 아이콘 클릭 -> 새 메모 자동 생성·연결 + 개별 메모 포스트잇 열림
                app.todo_add("견적서 최종 검토")
                tid = app.todos.items[0]["id"]
                w_memo = w_todo._open_todo_memo(tid)
                self.assertTrue(w_memo.alive())
                self.assertEqual(len(app.memos.items), 1)
                memo = app.memos.items[0]
                self.assertIn("견적서 최종 검토", memo["text"])
                self.assertEqual(app.todos.items[0]["memo_sid"], memo["sid"])
                self.assertIn("견적서 최종 검토", w_memo.status_lbl.cget("text"))

                # 다시 📝 클릭 -> 중복 생성 없이 기존 연결 메모 재사용
                w_todo._open_todo_memo(tid)
                self.assertEqual(len(app.memos.items), 1)

                # 다른 기존 메모로 연결 변경
                app.memo_add("참고 단가표 메모")
                other = app.memos.items[0]
                w_todo._link_todo_to_memo(tid, other)
                self.assertEqual(app.todos.items[0]["memo_sid"], other["sid"])
                self.assertEqual(app.todos.find_by_memo_sid(other["sid"]), [app.todos.items[0]])

                # 연결 해제 -> 메모 원본은 그대로 남고 연결만 해제
                w_todo._unlink_todo_memo(tid)
                self.assertIsNone(app.todos.items[0]["memo_sid"])
                self.assertEqual(len(app.memos.items), 2)

                # 클립보드 복사 테스트 (할 일 포스트잇 전체 복사 / 메모 모음 전체 복사 / 개별 메모 복사)
                self.assertTrue(w_todo.copy_all_content())
                self.assertIn("견적서 최종 검토", root.clipboard_get())
                w_board = app.stickies.windows["memo_board"]
                self.assertTrue(w_board.copy_all_content())
                self.assertIn("참고 단가표 메모", root.clipboard_get())
                self.assertTrue(w_memo.copy_all_content())
                self.assertIn("견적서 최종 검토", root.clipboard_get())

                # 메모 등록 창 크기 확대 + 자동 저장 + 챗봇 창 기본 크기 확대 확인
                mi = prod.MemoInput(app)
                self.assertTrue(mi.alive())
                self.assertGreaterEqual(int(mi.text.cget("width")), 60)
                self.assertGreaterEqual(int(mi.text.cget("height")), 10)
                before_cnt = len(app.memos.items)
                mi.text.insert("1.0", "자동 저장 테스트 1차")
                self.assertTrue(mi.autosave())
                self.assertEqual(len(app.memos.items), before_cnt + 1)
                self.assertFalse(mi.has_unsaved())
                mi.text.insert("end", " -> 2차 수정")
                self.assertTrue(mi.autosave())
                # 같은 메모가 갱신되고 중복 생성되지 않음
                self.assertEqual(len(app.memos.items), before_cnt + 1)
                self.assertIn("2차 수정", app.memos.items[0]["text"])
                mi.close()
                self.assertGreaterEqual(config.DEFAULT_SETTINGS["chat_w"], 960)
                self.assertGreaterEqual(config.DEFAULT_SETTINGS["chat_h"], 880)

                # 포스트잇 할 일 인라인 수정 테스트
                w_todo.start_edit_todo(tid)
                self.assertEqual(w_todo._editing_todo_id, tid)
                entry = next(
                    w for row in w_todo.todo_rows.winfo_children()
                    for w in row.winfo_children() if isinstance(w, tk.Entry)
                )
                entry.delete(0, "end")
                entry.insert(0, "견적서 최종 검토 완료 예정")
                w_todo._commit_edit_todo(tid, entry)
                self.assertEqual(app.todos.get(tid)["text"], "견적서 최종 검토 완료 예정")

                # 포스트잇 할 일 직접 삭제 (✕ 버튼) 테스트
                w_todo._delete_todo_by_id(tid)
                self.assertIsNone(app.todos.get(tid))
                self.assertIn("(0)", w_todo.title_lbl.cget("text"))

                # 메모 담당 펫 챗봇 창에서 일반 문장 입력 시 확인 질문 없이 즉시 자동 저장
                brain = bot.Brain(app)
                memo_pet = SimpleNamespace(role="memo", species="메모펫", name="메모", hello="안녕!")
                with mock.patch.object(brain, "aliases", return_value={}):
                    cnt_before = len(app.memos.items)
                    ans = brain.answer("내일 오후 2시 거래처 미팅 자료 챙기기", "memo", memo_pet)
                    self.assertEqual(len(app.memos.items), cnt_before + 1)
                    self.assertIn("거래처 미팅", app.memos.items[0]["text"])
                    self.assertTrue(any("메모했어요" in msg for _, msg in ans))

                app.stickies.close_all()
        finally:
            root.destroy()

    def test_empty_stickies_file_auto_restores_on_start(self):
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "stickies.json")
                prod.save_json(path, {"v": 2, "items": []})
                app = _make_dummy_app(root, tmp)
                self.assertEqual(app.stickies.records, [])
                app.stickies.start()
                self.assertTrue(app.stickies.has_todo_sticky())
                self.assertTrue(app.stickies.has_memo_board_sticky())
                self.assertIn("todo", app.stickies.windows)
                self.assertIn("memo_board", app.stickies.windows)
                self.assertTrue(app.stickies.windows["todo"].alive())
                self.assertTrue(app.stickies.windows["memo_board"].alive())
                app.stickies.close_all()
        finally:
            root.destroy()

    def test_missing_todo_restored_without_overlap_on_start(self):
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "stickies.json")
                # 메모 모음 포스트잇만 남아 있고 todo가 빠진 저장 상태
                prod.save_json(path, {
                    "v": 2,
                    "items": [{
                        "id": "memo_board", "kind": "memo_board", "memo_sid": None, "color": "green",
                        "x": 800, "y": 40, "w": 400, "h": 440,
                        "topmost": False, "locked": False, "collapsed": False,
                    }],
                })
                app = _make_dummy_app(root, tmp)
                self.assertFalse(app.stickies.has_todo_sticky())
                app.stickies.start()
                self.assertTrue(app.stickies.has_todo_sticky())
                self.assertIn("todo", app.stickies.windows)
                self.assertIn("memo_board", app.stickies.windows)
                t_rec = app.stickies.windows["todo"].rec
                m_rec = app.stickies.windows["memo_board"].rec
                # 두 포스트잇이 정확히 겹쳐 가려지지 않아야 함
                self.assertTrue(abs(t_rec["x"] - m_rec["x"]) > 16 or abs(t_rec["y"] - m_rec["y"]) > 16)
                app.stickies.close_all()
        finally:
            root.destroy()

    def test_memo_edit_delete_register_todo_and_todo_due_tags(self):
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                app = _make_dummy_app(root, tmp)
                # app_work 연동 헬퍼 바인딩
                def memo_delete(i):
                    dead = app.memos.items[i] if 0 <= i < len(app.memos.items) else None
                    dead_sid = dead.get("sid") if dead else None
                    app.memos.delete(i)
                    if dead is not None:
                        for ed in list(getattr(app, "_memo_editors", ())):
                            if getattr(ed, "memo", None) is dead and ed.alive():
                                ed._deleted = True
                                ed.close()
                    if dead_sid:
                        for it in app.todos.find_by_memo_sid(dead_sid):
                            it["memo_sid"] = None
                        app.stickies.sync_todos()
                    app.stickies.sync_memos()

                app.memo_delete = memo_delete
                app.stickies.start()

                # 1) 메모 생성 -> 포스트잇 붙이기 -> 메모 수정 창에서 '할 일로 등록'
                w_m = app.stickies.create_memo_sticky("거래처 계약서 검토\n세부 조항 확인", color="blue")
                memo = app.memos.items[0]
                ed = prod.MemoEditWindow(app, memo)
                self.assertTrue(ed.alive())
                todo = ed.register_as_todo()
                self.assertIsNotNone(todo)
                self.assertEqual(todo["text"], "거래처 계약서 검토")
                self.assertEqual(todo["memo_sid"], memo["sid"])

                # 2) 메모 수정 창에서 '삭제' -> 수정 창 닫힘 + 포스트잇 함께 닫힘 + 할 일 연결 정리
                self.assertTrue(ed.delete_memo(confirm=False))
                self.assertFalse(ed.alive())
                self.assertFalse(w_m.alive())
                self.assertEqual(len(app.memos.items), 0)
                self.assertIsNone(app.todos.get(todo["id"])["memo_sid"])

                # 3) 포스트잇에서 삭제해도 열려 있던 메모 수정 창이 함께 닫힘
                w_m2 = app.stickies.create_memo_sticky("임시 메모", color="pink")
                ed2 = prod.MemoEditWindow(app, app.memos.items[0])
                w_m2._delete_this_memo()
                self.assertFalse(w_m2.alive())
                self.assertFalse(ed2.alive())

                # 4) 할 일 기한 지정 & 중요/태그 지정 및 필터
                w_todo = app.stickies.windows["todo"]
                tid = todo["id"]
                w_todo._set_todo_due(tid, "내일")
                self.assertIsNotNone(app.todos.get(tid)["due"])
                w_todo._toggle_todo_tag(tid, "중요")
                self.assertTrue(prod.TodoList.is_important(app.todos.get(tid)))
                self.assertIn("#중요", app.todos.get(tid)["text"])
                w_todo._toggle_todo_tag(tid, "업무")
                self.assertIn("업무", prod.TodoList.item_tags(app.todos.get(tid)))

                app.todo_add("일반 할 일")
                w_todo._set_todo_filter("important")
                self.assertEqual(w_todo._todo_filter, "important")
                w_todo._set_todo_filter("#업무")
                self.assertEqual(w_todo._todo_filter, "#업무")
                w_todo._set_todo_filter("")
                self.assertEqual(w_todo._todo_filter, "")

                app.stickies.close_all()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
