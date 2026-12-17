"""App 의 뽀모도로·조용히·회의·목표·건강·퇴근·타임박싱·습관"""
import random
import time
import traceback
import winsound

import extras as ex
import productivity as prod
from productivity import fmt_minutes

from winapi import MY_PID, dnd_active, monitor_info
from config import HEALTH, POMO_COLORS


class FocusMixin:
    """App 의 일부: 뽀모도로·조용히·회의·목표·건강·퇴근·타임박싱·습관"""

    def pomo_minutes(self, phase):
        return self.settings[{"focus": "pomo_focus", "break": "pomo_break",
                              "long": "pomo_long"}[phase]]

    def pomo_today(self):
        return self.stats.day()["pomo"]

    def pomo_left(self):
        if self.pomo_paused is not None:
            return self.pomo_paused
        return max(0.0, self.pomo_end - time.time())

    def pomo_status(self):
        done = self.pomo_today()
        if self.pomo_phase is None:
            return f"대기 중 · 오늘 {done}개 완료"
        m, s = divmod(int(self.pomo_left() + 0.999), 60)
        paused = " (일시정지)" if self.pomo_paused is not None else ""
        return f"{self.POMO_LABEL[self.pomo_phase]} {m:02d}:{s:02d} 남음{paused} · 오늘 {done}개"

    def task_text(self, short=14):
        it = self.todos.get(self.pomo_task) if self.pomo_task else None
        if not it or it["done"]:
            return None
        t = it["text"]
        return t if len(t) <= short else t[:short - 1] + "…"

    def pick_holder(self, prefer=None):
        """팻말을 들 친구: 보이는 친구 중 깨어 있는 친구 우선 (타이머를 든 친구는 되도록 빼고)."""
        seen = [p for p in self.pets if not p.auto_hidden]
        busy = {t["pet"] for t in getattr(self, "timers", [])}
        seen = [p for p in seen if p not in busy] or seen
        if prefer in seen:
            return prefer
        awake = [p for p in seen if p.act != "sleep"]
        return random.choice(awake or seen) if seen else None

    def set_pomo_holder(self, p):
        if self.pomo_holder and self.pomo_holder is not p:
            self.pomo_holder.clear_sign()
        self.pomo_holder = p

    def pomo_start(self, holder=None, phase="focus", announce=True, task=None):
        if not self.pets:
            return
        if not self.visible:
            self.set_visible(True)
        if phase == "focus":
            if task is not None:
                self.pomo_task = task
            self.enter_quiet()
        self.pomo_phase, self.pomo_paused = phase, None
        self.pomo_end = time.time() + self.pomo_minutes(phase) * 60
        self.set_pomo_holder(self.pick_holder(holder or self.pomo_holder))
        h = self.pomo_holder
        if announce and h:
            if h.act == "sleep":
                h.act, h.act_ticks = "idle", 30
            task = self.task_text(20)
            if phase != "focus":
                h.say(f"{self.pomo_minutes(phase)}분 쉬어요~", 70)
            elif task:
                h.say(f"'{task}' 집중 시작! 화이팅!", 90)
            else:
                h.say(random.choice(["집중 시작! 화이팅!", "같이 집중해 봐요!", "시작~ 힘내요!"]), 70)
        self.update_sign()
        self.tray.update_menu()
        self.refresh_windows_ui()

    def pomo_tick(self):
        """1초마다: 단계가 끝났으면 다음 단계로."""
        if self.pomo_phase is not None and self.pomo_paused is None and self.pomo_left() <= 0:
            self.pomo_phase_done()

    def update_sign(self):
        """팻말 우선순위: 뽀모도로 > 퇴근 카운트다운 > 다음 할 일."""
        text = color = None
        if self.pomo_phase is not None:
            m, s = divmod(int(self.pomo_left() + 0.999), 60)
            if self.pomo_paused is not None:
                text, color = f"일시정지 {m:02d}:{s:02d}", POMO_COLORS["paused"]
            else:
                text = f"{self.POMO_LABEL[self.pomo_phase]} {m:02d}:{s:02d}"
                color = POMO_COLORS[self.pomo_phase]
            goal = self.settings["goal_pomos"]
            if goal:                                   # 2. 하루 목표 진행도
                text += f" · {self.pomo_today()}/{goal}"
        else:
            left = self.workday_left()
            if left is not None and 0 < left <= 3600:
                text, color = f"퇴근까지 {int(left // 60) + 1}분", POMO_COLORS["workday"]
            elif self.settings["todo_sign"] and self.todos.pending():
                first = self.todos.pending_sorted()[0]       # 가장 급하고 중요한 일
                t = first["text"]
                text = "할 일: " + (t if len(t) <= 12 else t[:11] + "…")
                label, _ = prod.due_label(first.get("due"))
                if label:
                    text += f" ({label})"
                color = POMO_COLORS["todo"]
        h = self.pomo_holder
        if text is None:
            if h:
                h.clear_sign()
            return
        if h not in self.pets or (h and h.auto_hidden):   # 든 친구가 사라지거나 숨으면 교대
            new = self.pick_holder()
            if new is not h:
                self.set_pomo_holder(new)
            h = self.pomo_holder
        if h:
            h.set_sign(text, color)

    def pomo_phase_done(self, counted=True):
        h = self.pomo_holder
        if self.pomo_phase == "focus":
            if counted:
                self.stats.add("pomo")
                self.stats.add("focus_min", self.pomo_minutes("focus"))
            done = self.pomo_today()
            nxt = "long" if counted and done and done % 4 == 0 else "break"
            mins = self.pomo_minutes(nxt)
            task = self.task_text(16)
            if counted:
                it = self.todos.get(self.pomo_task) if self.pomo_task else None
                if it:
                    it["pomos"] += 1
                    self.todos.save()
                if h:
                    h.start_trick(random.choice(["flip", "double", "cartwheel"]))
                    h.say((f"'{task}' 집중 끝! " if task else "집중 끝! ") + f"{mins}분 쉬어요~", 160)
                    h.gain_exp(10)
                others = [p for p in self.pets if p is not h and not p.auto_hidden
                          and p.state == "ground" and p.act not in ("sleep", "trick")]
                for p in random.sample(others, min(3, len(others))):
                    p.act, p.act_ticks = "happy", 60
                    p.say(random.choice(["수고했어요!", "잘했어요!", "최고야!", "짝짝짝!"]), 70)
                self.notify(f"{done}번째 뽀모도로 완료! {mins}분 동안 쉬어요."
                            + (f"\n({task})" if task else ""), "뽀모도로")
            # 뽀모도로 중엔 50분 휴식 알림 대신 타이머가 휴식을 챙김
            self.active_start = time.time()
            self.next_break = self.active_start + self.settings["break_minutes"] * 60
            self.pomo_start(h, nxt, announce=not counted)
            if counted:
                self.check_goal()
        else:
            if self.settings["pomo_auto"]:
                if h:
                    h.say("쉬는 시간 끝! 다시 집중!", 120)
                self.notify("쉬는 시간이 끝났어요. 다음 집중을 시작해요!", "뽀모도로")
                self.pomo_start(h, "focus", announce=False)
            else:
                self.pomo_phase, self.pomo_paused = None, None
                if h:
                    h.clear_sign()
                    h.say("쉬는 시간 끝! 다시 집중해요?", 160)
                self.notify("쉬는 시간이 끝났어요. 트레이 메뉴(또는 Ctrl+Alt+P)로 다음 집중을 "
                            "시작하세요.", "뽀모도로")
                self.update_sign()
                self.tray.update_menu()
        self.refresh_windows_ui()

    def pomo_toggle_pause(self):
        if self.pomo_phase is None:
            return
        if self.pomo_paused is None:
            self.pomo_paused = self.pomo_left()
        else:
            self.pomo_end = time.time() + self.pomo_paused
            self.pomo_paused = None
        self.update_sign()
        self.tray.update_menu()

    def pomo_skip(self):
        if self.pomo_phase is not None:
            self.pomo_paused = None
            self.pomo_phase_done(counted=False)

    def pomo_stop(self):
        if self.pomo_phase is None:
            return
        self.pomo_phase, self.pomo_paused = None, None
        if self.pomo_holder:
            self.pomo_holder.clear_sign()
            self.pomo_holder.say("타이머 끝!", 50)
        self.update_sign()
        self.tray.update_menu()
        self.refresh_windows_ui()

    # ----- 1. 집중 중 조용히
    def quiet(self):
        if self.dnd:                                    # Windows 방해 금지
            return True
        if self.meeting and self.settings["meeting_mode"] == "quiet":
            return True
        return self.settings["pomo_quiet"] and self.pomo_phase == "focus" \
            and self.pomo_paused is None

    # ----- Windows 방해 금지 따라가기
    def check_dnd(self):
        """5초마다: Windows 가 방해 금지·집중 모드면 알림 팝업과 혼잣말을 쉼 (끝나면 밀린 팝업을 띄움)."""
        now = bool(self.settings.get("dnd_sync", True)) and dnd_active()
        if now == self.dnd:
            return
        self.dnd = now
        self.tray.update_menu()

    # ----- 1. 회의 감지
    def meeting_hide(self):
        return self.meeting and self.settings["meeting_mode"] == "hide"

    def check_meeting(self):
        """5초마다: 카메라·마이크를 쓰는 앱이 있으면 회의 중. 두 번 연속 같아야 바뀜."""
        if not self.settings["meeting_on"]:
            apps = []
        else:
            try:
                apps = prod.devices_in_use(self.settings["meeting_ignore"])
            except Exception:
                traceback.print_exc()
                apps = []
        now_in = bool(apps)
        if now_in == self.meeting:
            self.meeting_seen = 0
            self.meeting_apps = apps or self.meeting_apps
            return
        self.meeting_seen += 1
        if self.meeting_seen < 2:
            return
        self.meeting_seen = 0
        self.meeting = now_in
        self.meeting_apps = apps
        if now_in:
            for bt in list(self.battles):
                bt.cancel()
            self.enter_quiet_force()
            self.meeting_started()                       # 회의 메모 도우미
        else:
            p = self.pick_holder()
            if p:
                p.say(random.choice(["회의 수고했어요!", "회의 끝! 고생했어요~", "휴~ 회의 끝났다!"]), 90)
            self.meeting_ended()
        self.check_fullscreen()
        self.tray.update_menu()

    def meeting_label(self):
        names = sorted({app for _, app in self.meeting_apps})
        return "회의 중" + (f" ({', '.join(names)})" if names else "")

    def enter_quiet_force(self):
        """회의를 시작하면 놀던 친구들 정리 (조용히 모드 설정과 상관없이)."""
        for p in self.pets:
            if p.chase:
                p.chase.end_chase()
                p.end_chase()
            if p.ball:
                p.stop_ball()

    # ----- 2. 하루 목표 / 연속 기록
    def goal_status(self):
        goal = self.settings["goal_pomos"]
        if not goal:
            return ""
        streak = self.stats.streak(goal, self.settings["workday_weekdays"])
        return f"목표 {self.pomo_today()}/{goal}" + (f" · 연속 {streak}일" if streak else "")

    def check_goal(self):
        goal, today = self.settings["goal_pomos"], time.strftime("%Y-%m-%d")
        if not goal or self.pomo_today() < goal or self.settings["goal_last"] == today:
            return
        self.settings["goal_last"] = today
        self.save_settings()
        streak = self.stats.streak(goal, self.settings["workday_weekdays"])
        for i, p in enumerate(p for p in self.pets if not p.auto_hidden):
            p.gain_exp(20)
            if p.state == "ground" and p.act not in ("sleep",):
                self.root.after(1500 + i * 300, lambda p=p: p.start_trick(random.choice(["double", "flip"])))
            p.say("오늘 목표 달성!" if i == 0 else random.choice(["대단해요!", "최고!", "짝짝짝!"]), 120)
        self.notify(f"오늘 뽀모도로 목표 {goal}개 달성! 연속 {streak}일째예요. (친구들 경험치 +20)",
                    "데스크톱 펫 - 목표 달성")

    # ----- 4. 아침 계획 / 저녁 회고
    def check_morning(self):
        today = time.strftime("%Y-%m-%d")
        if (not self.settings["morning_plan"] or self.settings["plan_date"] == today
                or not 5 <= time.localtime().tm_hour < 15 or self.sec < 20 or self.meeting):
            return
        self.settings["plan_date"] = today              # 하루에 한 번만 물어봄
        self.save_settings()
        p = self.pick_holder()
        if p:
            p.say("오늘 가장 중요한 일 3가지는?", 150)
        self.open_window("plan")

    # ----- 7. 집중 배경음
    def update_sound(self):
        want = self.settings["focus_sound"]
        if self.pomo_phase != "focus" or self.pomo_paused is not None or self.meeting:
            want = "off"                                # 집중 중에만, 회의 땐 끔
        if want == self.sound:
            return
        try:
            if want == "off":
                winsound.PlaySound(None, 0)
            else:
                winsound.PlaySound(prod.sound_file(want),
                                   winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
        except Exception:
            traceback.print_exc()
        self.sound = want

    def set_sound(self, kind):
        self.settings["focus_sound"] = kind
        self.save_settings()
        self.update_sound()
        self.tray.update_menu()

    # ----- 8. 손목·타이핑 휴식
    def check_typing(self, idle):
        if not self.settings["typing_on"] or self.meeting:
            self.typing_secs = 0
            return
        if idle >= 60:                                  # 1분 넘게 손을 쉬었으면 처음부터
            self.typing_secs = 0
            return
        if idle < 3:
            self.typing_secs += 1
        if self.typing_secs >= self.settings["typing_min"] * 60:
            self.typing_secs = 0
            p = self.pick_holder()
            if p and not p.auto_hidden:
                if p.act == "sleep":
                    p.clear_bubble()
                    p.act, p.act_ticks = "idle", 30
                p.start_trick("spin")
                p.say(random.choice(["손목 한 번 돌려요~", "손 털기! 털털", "손가락 쭉 펴요~"]), 160)
            else:
                self.notify("오래 쉬지 않고 키보드·마우스를 썼어요. 손목 한 번 돌려 주세요!",
                            "데스크톱 펫 - 손목 휴식")

    def enter_quiet(self):
        """집중을 시작하면 놀던 친구들을 차분하게."""
        if not self.settings["pomo_quiet"]:
            return
        for bt in list(self.battles):
            bt.cancel()
        for p in self.pets:
            if p.chase:
                p.chase.end_chase()
                p.end_chase()
            if p.ball:
                p.stop_ball()
            if p.act in ("trickgo", "jump"):
                p.act, p.act_ticks = "idle", 40

    # ----- 1. 출퇴근 기록 / 주 근무 시간
    def on_first_presence(self):
        """오늘 처음 PC를 쓴 순간: 출근 기록 + 출근 세트 권하기."""
        start = self.stats.day().get("start", time.time())
        p = self.pick_holder()
        if p:
            p.say(f"좋은 아침! {time.strftime('%H:%M', time.localtime(start))} 출근 기록했어요", 120)
        if self.settings["workset_suggest"] and self.settings["workset"]:
            self.root.after(5000, lambda: (self.pick_holder() or p) and
                            (self.pick_holder() or p).say("출근 세트 열까요? (Ctrl+Alt+W)", 150))
            self.notify("출근 세트를 열려면 Ctrl+Alt+W (또는 트레이 → 업무 도구)", "데스크톱 펫 - 출근")

    def check_week_hours(self):
        if not self.settings["week_warn"]:
            return
        mins, limit = self.stats.week_work_minutes(), self.settings["week_limit"]
        week = time.strftime("%G-W%V")
        warned = self.settings["week_warned"]
        if not warned.startswith(week + ":"):
            warned = week + ":"
        steps = [(40 * 60, "40", f"이번 주 근무가 40시간을 넘었어요 ({fmt_minutes(mins)})"),
                 ((limit - 4) * 60, "near", f"주 {limit}시간까지 4시간 남았어요. 무리하지 마세요!"),
                 (limit * 60, "over", f"이번 주 근무가 {limit}시간을 넘었어요! 꼭 쉬어 주세요")]
        for need, key, msg in steps:
            if mins >= need and f",{key}," not in "," + warned.split(":", 1)[1] + ",":
                warned += key + ","
                p = self.pick_holder()
                if p:
                    p.say(msg, 200)
                self.notify(msg, "데스크톱 펫 - 근무 시간")
        if warned != self.settings["week_warned"]:
            self.settings["week_warned"] = warned
            self.save_settings()

    # ----- 2. 집중 잘 되는 시간
    def check_heat_suggest(self):
        if not self.settings["heat_suggest"] or self.pomo_phase or self.meeting or self.away:
            return
        if time.time() - self.best_slots_at > 600:
            self.best_slots, self.best_slots_at = self.stats.best_slots(3), time.time()
        lt = time.localtime()
        key = f"{time.strftime('%Y-%m-%d')}-{lt.tm_hour}"
        if (lt.tm_wday, lt.tm_hour) in self.best_slots and self.settings["heat_last"] != key \
                and lt.tm_min < 30:
            self.settings["heat_last"] = key
            self.save_settings()
            p = self.pick_holder()
            if p:
                p.say("지금은 집중이 잘 되는 시간이에요! 뽀모도로 할까요? (Ctrl+Alt+P)", 200)

    # ----- 3. 타임박싱
    def check_timebox(self):
        blocks = self.journal.day().get("blocks", [])
        now, changed = time.time(), False
        self.block_task = None
        for b in blocks:
            start = prod.time_today(b["start"])
            if start is None:
                continue
            end = start + b["minutes"] * 60
            if start <= now < end:
                self.block_task = b.get("todo")
            if not b.get("fired") and start <= now < end:
                b["fired"], changed = True, True
                if not self.meeting:
                    p = self.pick_holder()
                    if p:
                        if p.act == "sleep":
                            p.clear_bubble()
                            p.act, p.act_ticks = "idle", 30
                        p.say(f"이제 '{b['text']}' 시간이에요 ({ex.min_to_hm(ex.hm_to_min(b['start']) + b['minutes'])}까지)"
                              + (" · Ctrl+Alt+P 로 바로 집중!" if self.pomo_phase is None else ""), 240)
                self.notify(f"{b['start']} '{b['text']}' 시간이에요. Ctrl+Alt+P 로 바로 뽀모도로를 시작할 수 있어요.",
                            "데스크톱 펫 - 오늘 일정")
            elif not b.get("ended") and now >= end:
                b["ended"], changed = True, True
                if b.get("fired") and not self.meeting:
                    p = self.pick_holder()
                    if p:
                        p.say(f"'{b['text']}' 시간 끝!", 80)
        if changed:
            self.journal.save()
            w = self.ui_windows.get("timebox")
            if w and w.alive():
                w.refresh()

    def start_block_pomo(self, b):
        if self.pomo_phase == "focus":
            self.todo_focus(b["todo"]) if b.get("todo") else None
        else:
            self.pomo_phase = None
            self.pomo_start(task=b.get("todo"))

    def after_timebox_change(self):
        self.check_timebox()

    # ----- 5. 습관
    def habit_toggle(self, hid):
        done = self.habits.toggle_today(hid)
        it = self.habits.get(hid)
        if done and it:
            p = self.pick_holder()
            if p:
                s = self.habits.streak(it)
                p.start_trick("spin")
                p.say(f"'{it['name']}' 완료!" + (f" 연속 {s}일" if s > 1 else ""), 100)
                p.gain_exp(5)
        w = self.ui_windows.get("habits")
        if w and w.alive():
            w.refresh()

    def check_habits(self):
        if not self.settings["habit_remind"] or self.meeting:
            return
        at = prod.time_today(self.settings["habit_time"])
        today = time.strftime("%Y-%m-%d")
        undone = self.habits.undone_today()
        if at is None or time.time() < at or self.settings["habit_last"] == today or not undone:
            return
        self.settings["habit_last"] = today
        self.save_settings()
        names = ", ".join(f"'{h['name']}'" for h in undone[:3])
        p = self.pick_holder()
        if p:
            p.say(f"오늘 {names} 아직이에요!", 200)
        self.notify(f"오늘 아직 안 한 습관: {names}", "데스크톱 펫 - 습관")

    # ----- 6. 회의 메모 도우미
    def meeting_started(self):
        self.meeting_rec = {"title": f"{self.meeting_label().replace('회의 중', '').strip(' ()') or '회의'} "
                                     f"{time.strftime('%H:%M')}", "start": time.time(), "notes": ""}
        if self.settings["meeting_notes"]:
            w = self.open_window("meeting_prompt")
            try:                                      # 화면 오른쪽 아래 구석에
                _, (L, T, R, B) = monitor_info(0, 0)
                w.win.update_idletasks()
                w.win.geometry(f"+{R - w.win.winfo_width() - 24}+{B - w.win.winfo_height() - 60}")
            except Exception:
                pass

    def meeting_ended(self):
        rec = self.meeting_rec
        if not rec:
            return
        notes = self.ui_windows.get("meeting_notes")
        if notes and notes.alive():
            notes.save()
        rec["end"] = time.time()
        rec["minutes"] = round((rec["end"] - rec["start"]) / 60)
        self.meeting_rec = {}
        if rec["minutes"] < 3:                        # 마이크 테스트 같은 짧은 건 기록 안 함
            return
        self.meeting_done = rec
        if self.settings["meeting_notes"]:
            self.open_window("followup")
        else:
            self.meeting_followups(rec.get("title", "회의"), [])

    def meeting_followups(self, title, items):
        rec = self.meeting_done
        rec["title"] = title or rec.get("title", "회의")
        rec["followups"] = items
        self.journal.day().setdefault("meetings", []).append(
            {k: rec.get(k) for k in ("title", "start", "end", "minutes", "notes", "followups")})
        self.journal.save()
        for text in items:
            self.todo_add(text)
        if items:
            p = self.pick_holder()
            if p:
                p.say(f"후속 할 일 {len(items)}개 넣었어요!", 90)
        self.meeting_done = {}

    # ----- 4·9. 하루 요약 / 퇴근
    def workday_left(self):
        """퇴근까지 남은 초 (오늘 퇴근 알림 대상이 아니면 None)."""
        s = self.settings
        if not s["workday_on"] or (s["workday_weekdays"] and time.localtime().tm_wday >= 5):
            return None
        end = prod.time_today(s["workday_end"])
        return None if end is None else end - time.time()

    def say_summary(self, closing=False):
        text = self.stats.summary()
        p = self.pick_holder(self.pomo_holder)
        if p:
            if p.act == "sleep":
                p.clear_bubble()
                p.act, p.act_ticks = "idle", 40
            p.say(("오늘도 수고했어요! " if closing else "") + text, 330)
        return text

    def check_workday(self):
        left = self.workday_left()
        today = time.strftime("%Y-%m-%d")
        if left is None or left > 0 or left < -3 * 3600 or self.settings["workday_last"] == today:
            return
        self.settings["workday_last"] = today
        self.save_settings()
        text = self.say_summary(closing=True)
        for p in self.pets:
            if p is not self.pomo_holder and not p.auto_hidden and p.state == "ground" \
                    and p.act not in ("sleep",):
                p.start_trick(random.choice(["spin", "flip"]))
        self.notify(f"퇴근 시간이에요. 오늘도 수고했어요!\n{text}", "데스크톱 펫 - 퇴근")
        if self.settings["evening_review"]:              # 4. 오늘 한 줄 회고
            self.root.after(4000, lambda: self.open_window("review"))
        lt = time.localtime()
        last_workday = 4 if self.settings["workday_weekdays"] else 6
        if self.settings["weekly_report"] and lt.tm_wday == last_workday:   # 5. 금요일 주간 리포트
            try:
                self.stats.save(force=True)
                prod.weekly_report(self.stats, self.journal, self.settings["goal_pomos"],
                                   self.settings["workday_weekdays"], habits=self.habits,
                                   health_goals=(self.settings["water_goal"], self.settings["stretch_goal"]),
                                   theme_mode=self.theme_mode(), font_scale=self.font_scale())
                self.notify("이번 주 리포트를 만들었어요. 트레이 → '이번 주 리포트 열기'로 볼 수 있어요.",
                            "데스크톱 펫 - 주간 리포트")
            except Exception:
                traceback.print_exc()
        self.update_sign()

    # ----- 5·6. 앱 사용 시간 / 딴짓 감지
    def check_foreground(self, seconds):
        app, title = prod.foreground_app(MY_PID)
        if not app:
            return
        if self.settings["track_apps"]:
            self.stats.add_app(app, seconds)
        if not (self.settings["distract_on"] and self.pomo_phase == "focus"
                and self.pomo_paused is None) or self.meeting:
            return
        hay = f"{app} {title}".lower()
        for word in self.settings["distract_words"]:
            if word and word.lower() in hay:
                now = time.time()
                if now - self.last_distract.get(word, 0) >= 120:   # 같은 딴짓은 2분에 한 번
                    self.last_distract[word] = now
                    self.stats.add("distract")
                    p = self.pick_holder(self.pomo_holder)
                    if p:
                        p.say(random.choice([f"집중 중이에요~! ({word})", f"앗, {word}는 쉬는 시간에!",
                                             "조금만 더 집중해요!"]), 150)
                    if not p or p.auto_hidden:
                        self.notify(f"집중 시간이에요. {word}는 쉬는 시간에 봐요!", "뽀모도로")
                break

    # ----- 7. 건강 알림
    def check_health(self):
        for kind, (msg, done_msg, done_after) in HEALTH.items():
            if not self.settings[f"health_{kind}_on"]:
                self.health[kind] = 0
                continue
            self.health[kind] += 1
            if self.health[kind] < self.settings[f"health_{kind}_min"] * 60 or self.meeting:
                continue                                     # 회의 중엔 끝날 때까지 미룸
            self.health[kind] = 0
            p = self.pick_holder()
            if p and not p.auto_hidden:
                if p.act == "sleep":
                    p.clear_bubble()
                    p.act, p.act_ticks = "idle", 30
                p.say(msg, 200)
                if done_msg:
                    self.root.after(done_after * 1000,       # (메시지는 지금 값으로 묶어 둠)
                                    lambda p=p, m=done_msg: p in self.pets and p.say(m, 90))
            else:
                self.notify(msg, "데스크톱 펫 - 건강")

    def reset_health(self):
        for k in self.health:
            self.health[k] = 0
