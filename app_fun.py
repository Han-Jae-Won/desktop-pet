"""App 의 빠른 타이머·물/스트레칭·시간/날씨 반응·글귀·맡은 일 풍선"""
import ctypes
import random
import re
import threading
import time
import winsound
from ctypes import wintypes as wt

import chatbot as bot
import desk_icons
import fun
from desktop import desktop_list_at
import net
import phrases as ph

from config import ROLE_TIP_TICKS
from winapi import MY_PID, user32
from art import TIMER_COLOR


class FunMixin:
    """App 의 일부: 빠른 타이머·물/스트레칭·시간/날씨 반응·글귀·맡은 일 풍선"""

    # ----- 빠른 타이머 (fun.py)
    def start_timer(self, secs, label="타이머", prefer=None, tell=False):
        """팻말을 든 친구가 남은 시간을 보여 주다 끝나면 알림. 반환: 대답."""
        if len(self.timers) >= fun.MAX_TIMERS:
            return f"타이머는 {fun.MAX_TIMERS}개까지예요. '타이머 목록'으로 확인해 주세요."
        if not self.pets:
            if tell:
                self.notify("타이머를 들 친구가 없어요.")
            return "타이머를 들 친구가 없어요."
        self.timer_seq += 1
        t = {"id": self.timer_seq, "label": label, "secs": secs, "end": time.time() + secs, "pet": None}
        t["pet"] = self.timer_holder(prefer)
        self.timers.append(t)
        self.timer_tick(show_only=True)
        if t["pet"]:
            if t["pet"].act == "sleep":
                t["pet"].away_sleep = False
                t["pet"].act, t["pet"].act_ticks = "idle", 40
            t["pet"].start_sig()
        self.tray.update_menu()
        return f"{label} {fun.fmt_dur(secs)} 타이머 시작! 끝나면 알려 줄게요."

    def timer_holder(self, prefer=None):
        busy = {t["pet"] for t in self.timers}
        free = [p for p in self.pets if p not in busy and not p.auto_hidden]
        if prefer in free:
            return prefer
        return next((p for p in free if p is not self.pomo_holder), None) or (free[0] if free else None) \
            or (self.pets[0] if self.pets else None)

    def timer_tick(self, show_only=False):
        now = time.time()
        for t in list(self.timers):
            p = t["pet"]
            if p not in self.pets or (p and p.auto_hidden):      # 든 친구가 쉬러 가거나 숨으면 교대
                if p in self.pets:
                    p.clear_sign()
                t["pet"] = p = self.timer_holder()
            left = t["end"] - now
            if left > 0 or show_only:
                if p:
                    p.set_sign(f"{t['label']} {fun.fmt_left(left)}", TIMER_COLOR)
                continue
            self.timers.remove(t)
            self.tray.update_menu()
            msg = f"{t['label']} 다 됐어요! ({fun.fmt_dur(t['secs'])})"
            try:
                winsound.MessageBeep(0x40)
            except Exception:
                pass
            if p and p in self.pets:
                p.clear_sign()
                if p.act == "sleep":
                    p.away_sleep = False
                    p.act, p.act_ticks = "idle", 60
                p.say(msg, 200)
                p.start_sig()
            if not (p and self.visible and not p.auto_hidden):
                self.notify(msg, "데스크톱 펫 - 타이머")
            self.last_alert = {"kind": "timer", "text": t["label"], "time": now}
            if self.settings["alert_popup"]:
                label = t["label"]
                self.alerts.show("타이머", msg, [("확인", None),
                                               ("5분 더", lambda: self.start_timer(300, label, tell=True))],
                                 timeout=180, kind="timer")
            self.update_sign()                            # 뽀모도로 팻말이 다시 보이게

    def timer_status(self):
        if not self.timers:
            return "돌고 있는 타이머가 없어요."
        now = time.time()
        return "타이머예요.\n" + "\n".join(f"{i}. {t['label']} {fun.fmt_left(t['end'] - now)} 남음"
                                           + (f" ({t['pet'].species})" if t["pet"] else "") for i, t in enumerate(self.timers, 1))

    def cancel_timer(self, text):
        """'타이머 취소'(하나면 그것, 여럿이면 번호·이름을 물음), '모두', '2번', '라면 타이머 취소'."""
        if not self.timers:
            return "돌고 있는 타이머가 없어요."
        n = bot.number(text)
        if re.search(r"모두|전부|다\s", text) or len(self.timers) == 1 and n is None:
            gone = self.timers[:]
        elif n is not None:
            gone = [self.timers[n - 1]] if 1 <= n <= len(self.timers) else []
            if not gone:
                return f"{n}번 타이머가 없어요.\n" + self.timer_status()
        else:
            gone = [t for t in self.timers if t["label"] != "타이머" and t["label"] in text]
            if not gone:
                return "어떤 타이머를 취소할까요? 번호로 말해 주세요.\n" + self.timer_status()
        for t in gone:
            self.timers.remove(t)
            if t["pet"] in self.pets:
                t["pet"].clear_sign()
        self.update_sign()
        self.tray.update_menu()
        return ", ".join(t["label"] for t in gone) + " 타이머를 취소했어요."

    # ----- 물·스트레칭 (fun.py)
    def health_status(self):
        d = self.stats.day()
        return (f"오늘 물 {d['water']}/{self.settings['water_goal']}잔 · "
                f"스트레칭 {d['stretch']}/{self.settings['stretch_goal']}번")

    def record_health(self, kind, n, pet=None):
        d = self.stats.day()
        goal = self.settings[kind + "_goal"]
        before = d[kind]
        d[kind] = max(0, before + n)
        self.stats.dirty = True
        self.stats.save(force=True)
        if n > 0:                                         # 했으면 그 알림은 처음부터 다시 셈
            self.health["water" if kind == "water" else "posture"] = 0
        name, unit = ("물", "잔") if kind == "water" else ("스트레칭", "번")
        msg = (f"{name} {d[kind]}/{goal}{unit}!" if n > 0 else f"{name} {before - d[kind]}{unit} 뺐어요. 지금 {d[kind]}/{goal}{unit}")
        p = pet if pet in self.pets else (self.role_pet("health") or self.pick_holder())
        if n > 0 and before < goal <= d[kind]:            # 목표 달성: 다 같이 축하
            msg = f"오늘 {name} 목표 {goal}{unit} 달성! 최고예요"
            for q in [q for q in self.pets if not q.auto_hidden and q.state == "ground"]:
                q.act, q.act_ticks = "happy", 60
                q.spawn_fx("confetti")
                q.spawn_fx("hearts")
            if p:
                p.start_trick("spin")
        elif n > 0 and p:
            p.act, p.act_ticks = "happy", 40
            p.spawn_fx("drops" if kind == "water" else "sparkle")
        if p:
            p.say(msg if n < 0 or d[kind] >= goal else msg + (" 잘했어요" if kind == "water" else " 몸이 가벼워졌죠?"), 90)
        self.tray.update_menu()
        return msg if n < 0 or before >= goal or d[kind] < goal else msg

    # ----- 시간 반응·날씨 (fun.py)
    def check_moments(self):
        if not self.settings["moments_on"]:
            return
        ready = self.talkers()
        due, today = fun.due_moments(time.localtime(), self.settings["moment_last"])
        if not due or not ready:
            return
        name, _, _, _, _, _, lines, sig = due[0]
        p = random.choice(ready)
        p.say(random.choice(lines), 160)
        if sig:
            p.start_sig()
        self.settings["moment_last"] = dict(self.settings["moment_last"], **{name: today})
        self.save_settings()

    def check_weather(self, force=False, done=None):
        """30분마다 날씨를 뒤에서 가져와 반응. done(문제) 는 끝났을 때."""
        if not (self.settings["weather_on"] and self.settings["net_on"]) or self.weather_task:
            if done and not self.weather_task:
                done("날씨 기능이나 인터넷 기능이 꺼져 있어요. 트레이 설정에서 켜 주세요.")
            return False
        if not force and time.time() - self.weather_at < 1800:
            return False
        lat, lon = self.settings["weather_lat"], self.settings["weather_lon"]

        def finish(task, result, why):
            self.weather_task = None
            self.weather_at = time.time()
            if result:
                self.weather = result
                self.react_weather()
            if done:
                done(why)
        self.weather_task = net.Task("날씨", lambda stop: fun.weather(lat, lon),
                                     lambda task, result, why: self.tasks.put(lambda: finish(task, result, why)))
        return True

    def react_weather(self):
        mood, line = fun.weather_mood(self.weather)
        if mood == self.weather_mood:
            return
        self.weather_mood = mood
        ready = self.talkers()
        if line and ready:
            p = random.choice(ready)
            p.say(line, 160)
            if mood in ("hot", "cold", "storm"):
                p.spawn_fx("drops" if mood == "hot" else "flakes" if mood == "cold" else "zap")

    def weather_report(self, pet, worker, tell=False):
        """대화·메뉴의 '오늘 날씨'. 10분 안에 가져온 게 있으면 바로, 아니면 가져와서 대화에 적음."""
        place = self.settings["weather_place"]
        if self.weather and time.time() - self.weather_at < 600:
            text = fun.describe(self.weather, place) + f"\n({fun.CREDIT})"
            if tell:
                self.notify(text, "데스크톱 펫 - 날씨")
            return text

        def done(why):
            text = why or fun.describe(self.weather, place) + f"\n({fun.CREDIT})"
            if pet:
                self.chat_post(pet, worker, text, "날씨 " + ("못 가져왔어" if why else "알려 줄게!"), "데스크톱 펫 - 날씨")
            elif tell:
                self.notify(text, "데스크톱 펫 - 날씨")
        if not self.check_weather(force=True, done=done):
            return "날씨 기능이나 인터넷 기능이 꺼져 있어요. 트레이 설정에서 켜 주세요." \
                if not (self.settings["weather_on"] and self.settings["net_on"]) else "날씨를 가져오는 중이에요…"
        return f"{place} 날씨를 가져오는 중이에요…"

    def set_weather_place(self, name, pet, worker):
        if not self.settings["net_on"]:
            return "인터넷 기능이 꺼져 있어요. 트레이 설정에서 켜 주세요."

        def finish(task, result, why):
            if result:
                label, lat, lon = result
                self.settings.update(weather_place=label, weather_lat=lat, weather_lon=lon)
                self.save_settings()
                self.weather, self.weather_at, self.weather_mood = None, 0.0, None
                text = f"날씨 지역을 '{label}'(으)로 바꿨어요."
                self.check_weather(force=True)
            else:
                text = why
            if pet:
                self.chat_post(pet, worker, text, "지역 " + ("바꿨어!" if result else "못 찾았어"), "데스크톱 펫 - 날씨")
        net.Task("지역 찾기", lambda stop: fun.find_place(name),
                 lambda task, result, why: self.tasks.put(lambda: finish(task, result, why)))
        return f"'{name}' 지역을 찾는 중이에요…"

    # ----- 명언·영어 회화·책 제목 (phrases.py)
    def phrase_tip(self):
        """정한 시간마다 아무 친구나 하나를 들려줌 (켜 둔 종류 중에서)."""
        if not self.settings["phrase_on"] or time.time() - self.phrase_at < self.settings["phrase_sec"]:
            return
        kinds = [k for k in ph.KINDS if self.settings["phrase_" + k]]
        ready = self.talkers()
        got = self.phrases.pick(kinds) if kinds and ready else None
        if got:
            self.phrase_at = time.time()
            random.choice(ready).say_long(ph.show(*got))

    def phrase_now(self, kind=None, it=None, pet=None):
        """바로 들려줌 (it 를 주면 그것). 들려줬으면 True."""
        pet = pet if pet in self.pets else None
        pet = pet or next(iter(random.sample(self.talkers(), 1) if self.talkers() else []), None) or self.pick_holder()
        got = (kind, it) if it else self.phrases.pick([kind] if kind else list(ph.KINDS))
        if not pet or not self.visible:
            return False
        if pet.act == "sleep":
            pet.away_sleep = False
            pet.act, pet.act_ticks = "idle", 60
        pet.say_long(ph.show(*got) if got else "아직 등록한 것이 없어. '등록·편집'에서 넣어 줘!")
        self.phrase_at = time.time()
        return bool(got)

    def set_phrase_sec(self, n):
        self.settings["phrase_sec"] = n
        self.save_settings()
        self.tray.update_menu()

    def refresh_phrases(self):
        w = self.ui_windows.get("phrases")
        if w and w.alive():
            w.refresh()

    def role_tip(self):
        """한 마리씩 돌아가며 맡은 일을 풍선으로. 같은 친구는 차례마다 '맡은 일' / '이렇게 말해 보세요'를 번갈아.
        집중·회의·자리 비움이거나, 자는 중·바쁜 중·다른 말을 하는 중인 친구는 건너뜀."""
        ready = [p for p in self.talkers() if p.role] if self.settings["role_tips"] else []
        if not ready:
            return
        p = min(ready, key=lambda q: q.tip_at)           # 가장 오래전에 말한 친구 차례
        p.tip_at = time.time()
        p.tip_n += 1
        if p.tip_n % 2:
            p.say(f"나는 {self.role_label(p)}!" if p.role == bot.SUPER
                  else f"나는 {self.role_label(p)}이야!", ROLE_TIP_TICKS)
        else:
            hints = bot.SUPER_HINTS if p.role == bot.SUPER else bot.ROLES[p.role][2]
            raw = hints[(p.tip_n // 2 - 1) % len(hints)]
            hint = raw.strip().rstrip(":")
            p.say(f"나를 클릭해서 '{hint}' 하고 말해 봐!", ROLE_TIP_TICKS, hint=raw)

    # ----- 바탕화면 아이콘 구경
    def icon_visit(self, pet=None, tell=False):
        """보이는 바탕화면 아이콘 하나를 골라 친구가 놀러 감 (아이콘 목록은 뒤에서 읽음).
        돌려줌: 바로 할 대답 (tell 일 때)."""
        if getattr(self, "icon_busy", False):
            return "지금 다른 친구가 구경 가는 중이에요."
        free = [p for p in ([pet] if pet else self.pets) if p in self.pets and p.can_visit()]
        if not free:
            return "지금은 구경 갈 수 있는 친구가 없어요. (자거나 바쁜 중이에요)"
        who = random.choice(free)
        self.icon_busy = True

        def work():
            try:
                found = desk_icons.icons()
            except Exception:
                found = []
            self.tasks.put(lambda: self.icon_go(who, found, tell))
        threading.Thread(target=work, daemon=True).start()
        return f"{who.species}이(가) 바탕화면 아이콘 구경을 가요!" if tell else None

    def icon_go(self, who, found, tell):
        self.icon_busy = False
        if who not in self.pets or not who.can_visit():
            return
        seen = []
        for name, (l, t, r, b) in found:              # 창에 가려지지 않은 아이콘만
            cx, cy = (l + r) // 2, (t + b) // 2
            if desktop_list_at(cx, cy)[1] or self.pet_at(cx, cy):
                seen.append((name, (l, t, r, b)))
        if not seen:
            if tell:
                who.say("보이는 아이콘이 없네… (창에 가려져 있어요)", 80)
            return
        seen.sort(key=lambda it: abs((it[1][0] + it[1][2]) / 2 - who.x) + abs(it[1][3] - who.y) * 0.5)
        name, rect = random.choice(seen[:5])          # 가까운 것 가운데 하나
        if not who.start_visit(name, rect) and tell:
            who.say("거긴 너무 끝이라 못 가겠어~", 60)

    def pet_at(self, x, y):
        """(x, y) 가 우리 펫 창 위인가 (그 밑은 바탕화면일 수도)."""
        h = user32.WindowFromPoint(wt.POINT(int(x), int(y)))
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        return pid.value == MY_PID

