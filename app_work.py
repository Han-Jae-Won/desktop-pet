"""App 의 메모·할 일·계획/회고·리포트·알림·다운로드"""
import os
import random
import re
import threading
import time
import traceback

import export
import extras as ex
import productivity as prod
import shell
from productivity import fmt_when

from config import REMINDERS_FILE


class WorkMixin:
    """App 의 일부: 메모·할 일·계획/회고·리포트·알림·다운로드"""

    # ----- 3. 빠른 메모
    def memo_add(self, text):
        self.memos.add(text)
        p = self.memo_holder if self.memo_holder in self.pets else self.pick_holder()
        self.memo_holder = p
        if p:
            short = text.replace("\n", " ")
            p.say("메모했어요: " + (short if len(short) <= 20 else short[:19] + "…"), 90)
        self.after_memo_change()

    def memo_update(self, memo, text):
        if self.memos.update(memo, text):
            self.after_memo_change()

    def _push_trash(self, kind, item, pos=0):
        stack = getattr(self, "trash_stack", None)
        if stack is None:
            stack = self.trash_stack = []
        entry = (kind, dict(item), pos)
        stack.append(entry)
        del stack[:-15]
        self.trash = entry

    def has_trash(self):
        return bool(getattr(self, "trash_stack", None) or getattr(self, "trash", None))

    def memo_delete(self, i):
        dead_memo = None
        dead_sid = None
        if 0 <= i < len(self.memos.items):
            dead_memo = self.memos.items[i]
            dead_sid = dead_memo.get("sid")
            self._push_trash("memo", dead_memo, i)      # '되돌려줘' · Ctrl+Z 다단계 복원
        self.memos.delete(i)
        if dead_memo is not None:
            for ed in list(getattr(self, "_memo_editors", ())):
                if getattr(ed, "memo", None) is dead_memo and ed.alive():
                    ed._deleted = True
                    ed.close()
        if dead_sid:
            cleaned = False
            for it in self.todos.find_by_memo_sid(dead_sid):
                it["memo_sid"] = None
                cleaned = True
            if cleaned:
                self.todos.save()
                self.after_todo_change()
        self.after_memo_change()

    def memo_register_as_todo(self, memo):
        """메모 내용을 할 일로 등록하고 원본 메모와 자동 연결 (메모 유지)."""
        if not memo or not isinstance(memo.get("text"), str):
            return None
        first = next((ln.strip() for ln in memo["text"].splitlines() if ln.strip()), "")
        if not first:
            return None
        it = self.todos.add(first[:120])
        sid = self.memos.ensure_sid(memo)
        self.todos.set_memo_sid(it["id"], sid)
        p = self.pick_holder() if hasattr(self, "pick_holder") else None
        if p:
            p.say(f"메모를 할 일로 등록: {it['text'][:18]}", 80)
        self.after_todo_change()
        self.after_memo_change()
        return it

    def undo_delete(self):
        """방금 지운 할 일·메모·알림을 되살림 (최대 15단계 스택). 반환: 대답."""
        stack = getattr(self, "trash_stack", None)
        if stack:
            t = stack.pop()
            self.trash = stack[-1] if stack else None
        else:
            t = getattr(self, "trash", None)
            self.trash = None
        if not t:
            return "되돌릴 게 없어요. (방금 지운 할 일·메모·알림을 되살릴 수 있어요)"
        kind, it, pos = t
        if kind == "todo":
            it = dict(it, id=max((x["id"] for x in self.todos.items), default=0) + 1)
            self.todos.items.insert(min(pos, len(self.todos.items)), it)
            self.todos.save()
            self.after_todo_change()
            return f"할 일 '{it['text']}'을(를) 되살렸어요."
        if kind == "memo":
            self.memos.items.insert(min(pos, len(self.memos.items)), it)
            self.memos.save()
            self.after_memo_change()
            return "메모를 되살렸어요: " + it["text"].replace("\n", " ")[:40]
        if it["at"] < time.time() and not prod.is_repeating(it["repeat"]):
            return "그 알림은 이미 시간이 지나서 되살리지 않았어요."
        it = dict(it, id=max((r["id"] for r in self.reminders), default=0) + 1)
        self.reminders.append(it)
        self.save_reminders()
        self.tray.update_menu()
        return f"알림 '{it['text']}'({fmt_when(it['at'])})을(를) 되살렸어요."

    def memo_to_todo(self, i):
        if 0 <= i < len(self.memos.items):
            text = self.memos.items[i]["text"].replace("\n", " ")
            self.memos.delete(i)
            self.todo_add(text)
            self.after_memo_change()

    def after_memo_change(self):
        if not self.memos.items:
            self.memo_holder = None
        if getattr(self, "stickies", None):
            self.stickies.sync_memos()
        if getattr(self, "tray", None) and not getattr(self, "sticky_only", False):
            self.tray.update_menu()
        w = self.ui_windows.get("memos")
        if w and w.alive():
            w.refresh()

    # ----- 바탕화면 포스트잇 (할 일 · 메모 연동)
    def sticky_toggle_all(self):
        if getattr(self, "stickies", None):
            self.stickies.toggle_visible()

    def sticky_open_todo(self):
        if getattr(self, "stickies", None):
            return self.stickies.open_todo_sticky()
        return None

    def sticky_open_memos(self):
        if getattr(self, "stickies", None):
            return self.stickies.open_memo_board_sticky()
        return None

    def sticky_new_memo(self, text="", color=None):
        if getattr(self, "stickies", None):
            return self.stickies.create_memo_sticky(text=text, color=color)
        return None

    def sticky_pin_memo(self, memo, color=None):
        if getattr(self, "stickies", None):
            return self.stickies.toggle_memo_pin(memo) if color is None else bool(self.stickies.pin_memo(memo, color=color))
        return False

    def sticky_arrange(self):
        if getattr(self, "stickies", None):
            self.stickies.arrange()

    # ----- 할 일 ↔ 메모 직접 연결
    def todo_linked_memo(self, tid):
        """할 일 tid에 연결된 메모 dict 반환 (없거나 삭제됐으면 None)."""
        it = self.todos.get(tid)
        if not it or not it.get("memo_sid"):
            return None
        return self.memos.find_by_sid(it["memo_sid"])

    def todo_link_memo(self, tid, memo):
        """할 일 tid를 기존 메모와 연결하고 양쪽 UI·포스트잇을 동기화."""
        it = self.todos.get(tid)
        if not it or memo is None:
            return None
        sid = self.memos.ensure_sid(memo)
        self.todos.set_memo_sid(tid, sid)
        self.after_todo_change()
        self.after_memo_change()
        return memo

    def todo_unlink_memo(self, tid):
        """할 일 tid와 메모의 연결 해제 (메모 자체는 삭제하지 않음)."""
        if self.todos.set_memo_sid(tid, None):
            self.after_todo_change()
            self.after_memo_change()

    def todo_open_memo(self, tid, force_new=False):
        """할 일의 메모 아이콘 클릭: 연결된 메모 포스트잇 열기 (없으면 새 메모 생성·연결 후 포스트잇 열기)."""
        it = self.todos.get(tid)
        if not it:
            return None
        memo = None if force_new else self.todo_linked_memo(tid)
        if memo is None:
            self.memos.add(f"[{it['text']}]\n")
            memo = self.memos.items[0]
            sid = self.memos.ensure_sid(memo)
            self.todos.set_memo_sid(tid, sid)
            self.after_todo_change()
            self.after_memo_change()
        if getattr(self, "stickies", None):
            w = self.stickies.pin_memo(memo)
            if w and w.alive() and hasattr(w, "text"):
                w.text.focus_set()
                w.text.mark_set("insert", "end")
            return memo
        prod.MemoEditWindow(self, memo)
        return memo

    def plan_save(self, items):
        self.journal.day()["plan"] = items
        self.journal.save()
        for text in reversed(items):                   # 할 일 목록 맨 위에
            it = self.todos.add(text)
            self.todos.items.remove(it)
            self.todos.items.insert(0, it)
        self.todos.save()
        p = self.pick_holder()
        if p:
            p.say(f"좋아요! 오늘은 '{items[0][:14]}'부터!", 110)
        self.after_todo_change()

    def review_save(self, text, mood):
        j = self.journal.day()
        j["review"], j["mood"] = text, mood
        self.journal.save()
        p = self.pick_holder()
        if p:
            p.say({"좋음": "좋은 하루였네요!", "보통": "무난한 하루, 수고했어요!",
                   "아쉬움": "내일은 더 좋을 거예요!"}.get(mood, "기록했어요!"), 100)

    # ----- 5. 주간 리포트 / CSV
    def open_weekly_report(self):
        self.stats.save(force=True)
        path = prod.weekly_report(self.stats, self.journal, self.settings["goal_pomos"],
                                  self.settings["workday_weekdays"], habits=self.habits,
                                  health_goals=(self.settings["water_goal"], self.settings["stretch_goal"]),
                                  theme_mode=self.theme_mode(), font_scale=self.font_scale())
        shell.startfile(path)
        return path

    def export_csv(self):
        self.stats.save(force=True)
        path = prod.export_csv(self.stats)
        shell.startfile(os.path.dirname(path))
        return path

    def export_calendar(self, open_folder=True):
        """일정·마감을 .ics 로. 돌려줌: (경로, 일정 수)."""
        path, n = export.export_ics(self.journal, self.todos)
        if open_folder:
            shell.startfile(os.path.dirname(path))
        return path, n

    def export_markdown(self, open_file=True):
        self.stats.save(force=True)
        path = export.export_markdown(self.journal, self.todos, self.stats, self.habits)
        if open_file:
            shell.startfile(path)
        return path

    # ----- 3. 할 일 목록
    def todo_add(self, text):
        it = self.todos.add(text)
        p = self.pick_holder()
        if p:
            p.say(f"할 일 추가: {it['text']}", 80)
        self.after_todo_change()

    def todo_update(self, tid, text, due=..., star=None):
        it = self.todos.update(tid, text, due=due, star=star)
        if it:
            self.after_todo_change()
        return it

    def todo_set_done(self, tid, done):
        it = self.todos.set_done(tid, done)
        if it and done:
            self.stats.add("todos_done")
            p = self.pick_holder(self.pomo_holder)
            if p:
                if p.act == "sleep":
                    p.clear_bubble()
                    p.act, p.act_ticks = "idle", 30
                p.start_trick(random.choice(["flip", "spin", "cartwheel"]))
                p.say(f"'{it['text'][:16]}' 완료! 최고!", 110)
                p.gain_exp(15)
            fans = [o for o in self.pets if o is not p and not o.auto_hidden
                    and o.state == "ground" and o.act not in ("sleep",)]
            for o in random.sample(fans, min(2, len(fans))):
                o.act, o.act_ticks = "happy", 50
                o.say(random.choice(["짝짝짝!", "잘했어요!", "멋져요!"]), 60)
            if self.pomo_task == tid:
                self.pomo_task = None
        elif it and not done:
            self.stats.add("todos_done", -1 if self.stats.day()["todos_done"] > 0 else 0)
        self.after_todo_change()

    def todo_delete(self, tid):
        it = self.todos.get(tid)
        if it:
            self._push_trash("todo", it, self.todos.items.index(it))
        self.todos.delete(tid)
        if self.pomo_task == tid:
            self.pomo_task = None
        self.after_todo_change()

    def todo_focus(self, tid):
        """할 일 목록의 ▶: 그 일로 뽀모도로 집중 (이미 집중 중이면 일만 바꿈)."""
        self.pomo_task = tid
        if self.pomo_phase == "focus":
            h = self.pomo_holder
            if h:
                h.say(f"'{self.task_text(20)}'에 집중!", 80)
        else:
            if self.pomo_phase is not None:
                self.pomo_phase = None
            self.pomo_start(task=tid)
        self.after_todo_change()

    def after_todo_change(self):
        self.update_sign()
        if getattr(self, "stickies", None):
            self.stickies.sync_todos()
        if getattr(self, "tray", None) and not getattr(self, "sticky_only", False):
            self.tray.update_menu()
        self.refresh_windows_ui()

    # ----- 4. 마감일·중요도
    def todo_star(self, tid):
        it = self.todos.get(tid)
        if it:
            it["star"] = (it.get("star", 0) + 1) % 4
            self.todos.save()
            self.after_todo_change()

    def todo_toggle_tag(self, tid, tag):
        it, _ = self.todos.toggle_tag(tid, tag)
        if it:
            self.after_todo_change()
        return it

    def todo_set_due(self, tid, text):
        it = self.todos.get(tid)
        if not it:
            return
        text = text.strip()
        it["due"] = (text if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else prod.parse_due(text)) if text else None
        it["warned"] = ""
        self.todos.save()
        if it["due"]:
            p = self.pick_holder()
            if p:
                label, _ = prod.due_label(it["due"])
                p.say(f"'{it['text'][:12]}' 마감: {label}", 70)
        self.after_todo_change()

    def check_due(self):
        """마감 하루 전·당일·지남: 하루에 한 번씩 알려 줌."""
        if not self.settings["due_remind"] or time.localtime().tm_hour < 8 or self.meeting:
            return
        today = time.strftime("%Y-%m-%d")
        tomorrow = prod.today_str(time.time() + 86400)
        msgs = []
        for it in self.todos.pending():
            due = it.get("due")
            kind = ("tomorrow" if due == tomorrow else "today" if due == today
                    else "late" if due and due < today else None)
            if kind and it.get("warned") != f"{today}:{kind}":
                it["warned"] = f"{today}:{kind}"
                msgs.append(({"tomorrow": "내일 마감", "today": "오늘 마감", "late": "마감 지남"}[kind], it["text"]))
        if not msgs:
            return
        self.todos.save()
        p = self.pick_holder()
        if p:
            if p.act == "sleep":
                p.clear_bubble()
                p.act, p.act_ticks = "idle", 30
            p.say(f"{msgs[0][0]}: {msgs[0][1]}" + (f" 외 {len(msgs) - 1}개" if len(msgs) > 1 else ""), 220)
        self.notify("\n".join(f"{k}: {t}" for k, t in msgs[:6]), "데스크톱 펫 - 마감 알림")
        self.refresh_windows_ui()

    # ----- 7. 출근 세트
    def open_workset(self):
        items = self.settings["workset"]
        if not items:
            self.open_window("workset")
            return
        ok = sum(ex.launch(it["target"]) for it in items)
        p = self.pick_holder()
        if p:
            p.say(f"출근 세트 {ok}개 열었어요! 오늘도 화이팅", 100)

    # ----- 10. 다운로드 폴더
    def check_downloads(self):
        if not self.settings["dl_on"] or self.settings["dl_last"] == time.strftime("%Y-%m-%d") \
                or self.meeting:
            return

        def work():                                   # 폴더 훑기는 오래 걸릴 수 있어 따로
            try:
                total, count, old = ex.scan_downloads()
            except Exception:
                traceback.print_exc()
                return
            self.tasks.put(lambda: self.downloads_result(total, count, old))
        threading.Thread(target=work, daemon=True).start()

    def downloads_result(self, total, count, old):
        s = self.settings
        if total < s["dl_max_gb"] * 1024 ** 3 and count < s["dl_max_files"]:
            return
        s["dl_last"] = time.strftime("%Y-%m-%d")
        self.save_settings()
        msg = f"다운로드 폴더가 {ex.fmt_size(total)}예요 (항목 {count}개). 정리할까요?"
        p = self.pick_holder()
        if p:
            p.say(msg, 200)
        self.notify(msg + "\n트레이 → 업무 도구 → 다운로드 폴더 정리", "데스크톱 펫 - 다운로드 폴더")

    def downloads_cleaned(self, n, size, ok):
        p = self.pick_holder()
        if p:
            p.say(f"{n}개 ({ex.fmt_size(size)}) 휴지통으로 보냈어요!" if ok else "일부 파일은 못 옮겼어요", 100)

    # ----- 10. 할 일 알림 (8. 반복: 매일/평일/주말/매주/요일)
    def load_reminders(self):
        data = prod.load_json(REMINDERS_FILE, [])
        out = []
        for i, d in enumerate(data if isinstance(data, list) else []):
            if isinstance(d, dict) and isinstance(d.get("at"), (int, float)) \
                    and isinstance(d.get("text"), str):
                rep = d.get("repeat")
                if not isinstance(rep, dict):            # 예전 형식: daily True/False
                    rep = {"type": "daily" if d.get("daily") else "none"}
                out.append({"id": i + 1, "at": float(d["at"]), "text": d["text"][:200],
                            "repeat": rep, "pre": bool(d.get("pre"))})
        return out

    def save_reminders(self):
        prod.save_json(REMINDERS_FILE, [{k: r[k] for k in ("at", "text", "repeat", "pre")}
                                        for r in self.reminders])

    def add_reminder(self, at, text, repeat=None):
        if isinstance(repeat, bool) or repeat is None:   # 예전 호출 호환
            repeat = {"type": "daily" if repeat else "none"}
        rid = max((r["id"] for r in self.reminders), default=0) + 1
        # 10분 안쪽으로 남은 알림·'몇 분마다' 알림은 '5분 전 미리 알림'을 건너뜀
        self.reminders.append({"id": rid, "at": at, "text": text, "repeat": repeat,
                               "pre": at - time.time() <= 10 * 60 or repeat.get("type") == "interval"})
        self.save_reminders()
        self.tray.update_menu()
        p = self.pick_holder()
        if p:
            rl = prod.repeat_label(repeat)
            p.say(f"알겠어요! {fmt_when(at)}에 알려 줄게요" + (f" ({rl})" if rl else ""), 110)

    def delete_reminder(self, rid):
        it = next((r for r in self.reminders if r["id"] == rid), None)
        if it:
            self._push_trash("reminder", it, 0)
        self.reminders = [r for r in self.reminders if r["id"] != rid]
        self.save_reminders()
        self.tray.update_menu()

    def check_reminders(self):
        now, changed = time.time(), False
        for r in list(self.reminders):
            if not r["pre"] and 0 < r["at"] - now <= 5 * 60:      # 5분 전 미리 알림
                r["pre"], changed = True, True
                self.announce_reminder(r, pre=True)
            if now >= r["at"]:
                interval = r["repeat"].get("type") == "interval"
                if interval and self.meeting and r["repeat"].get("skip_meeting"):
                    continue                                     # 회의가 끝나면 그때 알림
                self.announce_reminder(r, missed=now - r["at"] > 120 and not interval)
                changed = True
                if prod.is_repeating(r["repeat"]):               # 반복: 다음 시각으로
                    base = now if interval else r["at"]          # 간격 반복은 울린 때부터 다시 셈
                    r["at"] = prod.next_occurrence(base, r["repeat"], now)
                    r["pre"] = interval or r["at"] - now <= 10 * 60
                else:
                    self.reminders.remove(r)
        if changed:
            self.save_reminders()
            self.tray.update_menu()

    def announce_reminder(self, r, pre=False, missed=False):
        when = fmt_when(r["at"])
        if pre:
            bubble, title = f"5분 뒤 ({when}): {r['text']}", "할 일 알림 - 5분 전"
        elif missed:
            bubble, title = f"놓친 알림 ({when}): {r['text']}", "할 일 알림 - 놓친 알림"
        else:
            bubble, title = f"알림! {r['text']}", f"할 일 알림 - {when}"
        p = self.pick_holder()
        if p:
            if p.act == "sleep":
                p.clear_bubble()
                p.act, p.act_ticks, p.away_sleep = "idle", 40, False
            if not pre:
                p.start_trick("spin")
            p.say(bubble, 330)
            others = [o for o in self.pets if o is not p and not o.auto_hidden
                      and o.state == "ground" and o.act not in ("sleep",)]
            for o in random.sample(others, min(2, len(others))) if not pre else []:
                o.say(random.choice(["알림이에요!", "잊지 마요~", "시간 됐어요!"]), 90)
        self.notify(r["text"], title)
        if not pre:
            self.last_alert = {"kind": "reminder", "text": r["text"], "time": time.time()}
            if self.settings["alert_popup"]:
                text = r["text"]
                self.alerts.show(title.replace("할 일 알림 - ", "알림 · "), text,
                                 [("확인", None), ("5분 뒤", lambda: self.snooze(text, 5)),
                                  ("10분 뒤", lambda: self.snooze(text, 10))], kind="reminder")

    def snooze(self, text, minutes):
        """알림을 몇 분 뒤로 미룸 (한 번만 울리는 새 알림)."""
        minutes = max(1, min(240, int(minutes)))
        self.add_reminder(time.time() + minutes * 60, text)
        self.last_alert = None
        return f"'{text}' 알림을 {minutes}분 뒤({fmt_when(time.time() + minutes * 60)})로 미뤘어요."
