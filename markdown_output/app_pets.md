# app_pets.py

## 파일 정보
- 파일명: app_pets.py
- 언어: Python
- 원본 파일: app_pets.py

## 소스 코드

````python
"""App 의 전투·역할·대화·그룹·저장·펫 추가/제거"""
import random
import time
import traceback

import chatbot as bot
import productivity as prod

from config import MAX_RESTING, SAVE_FILE
from art import (CHAR_GROUPS, CHAR_LIST, EXP, GROUP_ALL, IMAGE_CHARS, OLD_TO_NEW, SPECIES, char_label,
    group_chars, is_outer, tray_icon_image)
from petbody import Pet
from toys import Battle


class PetsMixin:
    """App 의 일부: 전투·역할·대화·그룹·저장·펫 추가/제거"""

    # ----- 전투
    def can_battle(self, a, b, forced=False):
        """둘 다 바닥(또는 같은 창 윗면)에서 한가하고, 최근에 안 싸웠으면 가능."""
        if not forced and (not self.settings["battle_on"] or self.quiet() or self.away):
            return False
        for p in (a, b):
            if (p.battle or p.chase or p.ball or p.frozen or p.stay or p.state != "ground" or p.orient() != "floor"
                    or p.auto_hidden or p.act in ("sleep", "trick", "trickgo", "dizzy")
                    or p.trick_air or (p.battle_cool > 0 and not forced)):
                return False
        return a.ground == b.ground

    def start_battle(self, a, b):
        bt = Battle(self, a, b)
        self.battles.append(bt)
        return bt

    def start_battle_any(self, a=None):
        """메뉴에서: a(없으면 아무나)와 같은 곳에 있는 가장 가까운 친구가 한판."""
        cands = [a] if a else list(self.pets)
        best = None
        for p in cands:
            for o in self.pets:
                if o is not p and self.can_battle(p, o, forced=True):
                    d = abs(o.x - p.x)
                    if best is None or d < best[0]:
                        best = (d, p, o)
        if best:
            self.start_battle(best[1], best[2])
        elif a:
            a.say("같은 곳에 싸울 친구가 없어…", 50)
        else:
            p = self.pick_holder()
            if p:
                p.say("같은 바닥에 있는 친구가 없어요", 50)

    def start_chase(self, it=None):
        """술래잡기 시작. it을 안 주면 아무나 골라 가장 가까운 친구를 쫓게 함."""
        free = [p for p in self.pets if p.state == "ground" and not p.chase and not p.ball
                and not p.auto_hidden and p.act not in ("trick", "dizzy", "sleep")
                and not p.trick_air and not p.frozen and not p.stay]
        if it is None:
            if len(free) < 2:
                return False
            it = random.choice(free)
        elif it.chase or it.state != "ground":
            return False
        others = [p for p in free if p is not it]
        if not others:
            it.say("같이 놀 친구가 없어...", 60)
            return False
        ic = it.center()
        runner = min(others, key=lambda p: abs(p.center()[0] - ic[0]) + abs(p.center()[1] - ic[1]))
        game = {"tags": random.randint(3, 6), "ticks": random.randint(700, 1200)}
        it.start_chase(runner, "it", game)
        runner.start_chase(it, "run", game)
        return True

    def wake_all(self):
        for p in self.pets:
            if p.act == "sleep":
                p.clear_bubble()
                p.act, p.act_ticks = "idle", 30

    def clear_pets(self):
        """모두 보내기: 지우지 않고 '쉬는 친구'로 (캐릭터 수를 늘리면 다시 나옴)."""
        for p in list(self.pets):
            self.retire(p)
        self.settings["pet_count"] = 0
        self.save_settings()
        self.save()
        self.tray.update_menu()

    # ----- 캐릭터 수 (기본 3) / 쉬는 친구
    COUNT_CHOICES = (1, 2, 3, 4, 5, 6, 8, 10)

    def retire(self, pet):
        """화면에서 내리고 쉬는 친구 목록 맨 앞에 보관 (레벨·경험치 그대로)."""
        if pet.battle:
            pet.battle.cancel()
        if self.pomo_holder is pet:
            pet.clear_sign()
            self.pomo_holder = None
        w = self.chats.pop(pet, None)
        if w:
            w.close()
        pet.destroy()
        if pet in self.pets:
            self.pets.remove(pet)
        self.resting.insert(0, pet.to_dict())
        del self.resting[MAX_RESTING:]

    # ----- 대화 (chatbot.py) / 맡은 일
    def role_name(self, role):
        return "슈퍼 비서" if role == bot.SUPER else bot.ROLES[role][0] + " 담당"

    def role_label(self, pet):
        return self.role_name(pet.role) if pet.role else "아직 없음"

    def super_pet(self):
        return next((p for p in self.pets if p.role == bot.SUPER), None)

    def role_pet(self, role):
        return next((p for p in self.pets if p.role == role), None)

    def assign_roles(self, force=False):
        """화면의 펫에게 맡길 일을 나눔: 슈퍼 비서는 꼭 하나, 나머지는 겹치지 않게 하나씩 (다 찼으면 겹침)."""
        if not self.pets or (getattr(self, "restoring", False) and not force):
            return
        supers = [p for p in self.pets if p.role == bot.SUPER]
        if supers:                                # 여럿이면 원래 슈퍼 비서였던 쪽
            boss = next((p for p in supers if not p.auto_super), supers[0])
        else:
            boss = self.pets[0]
            boss.role, boss.auto_super = bot.SUPER, True
        used = {}
        waiting = []
        for p in self.pets:
            if p is boss:
                continue
            if p.role in bot.ROLES and p.role not in used:
                used[p.role] = 1
            else:
                waiting.append(p)
        for p in waiting:
            role = min(bot.ROLES, key=lambda r: used.get(r, 0))
            p.role, p.auto_super = role, False
            used[role] = used.get(role, 0) + 1
        for w in self.chats.values():
            w.refresh()
        w = self.ui_windows.get("programs")          # '실행 담당 부르기' 단추
        if w and w.alive():
            w.refresh()

    def talkers(self):
        """지금 풍선으로 말을 걸어도 되는 친구들."""
        if (not self.visible or self.away or self.quiet() or self.meeting
                or getattr(self, "restoring", False)):
            return []
        return [p for p in self.pets if not p.auto_hidden and not p.bubble and not p.pages and not p.battle
                and not p.chase and not p.called and p.state == "ground"
                and p.act in ("idle", "walk", "happy") and p.orient() == "floor"
                and not is_outer(p.x - p.cw / 2, p.y - 20)      # 화면 끝이면 풍선이 잘리니 다음에
                and not is_outer(p.x + p.cw / 2, p.y - 20)]

    def give_role(self, pet, role):
        """맡은 일 바꾸기: 그 일을 하던 친구와 서로 바꿈."""
        if pet not in self.pets or pet.role == role:
            return
        other = self.role_pet(role)
        if other:
            other.role = pet.role
            other.auto_super = False
        pet.role, pet.auto_super = role, False
        self.assign_roles()
        pet.say(f"이제 {self.role_label(pet)}이에요!", 70)
        self.save()

    def summon(self, species=None, role=None):
        """화면에 없는 친구를 데려옴 (캐릭터 수가 하나 늘어남). 못 데려오면 None."""
        if len(self.pets) >= 20:
            return None
        ok = set(self.char_list())
        i = next((i for i, d in enumerate(self.resting) if d["species"] in ok
                  and (d["species"] == species if species else d.get("role") == role)), None)
        saved = self.resting.pop(i) if i is not None else None
        if not saved and not species:
            species = self.new_species()
        self.add_pet(species, saved)
        p = self.pets[-1]
        if role and p.role != role:
            p.role, p.auto_super = role, False
            self.assign_roles()
        self.save()
        return p

    def summon_resting(self, nick):
        """별명으로 쉬는 친구 데려오기."""
        i = next((i for i, d in enumerate(self.resting) if d.get("nick") == nick), None)
        if i is None or len(self.pets) >= 20 or self.resting[i]["species"] not in set(self.char_list()):
            return None
        saved = self.resting.pop(i)
        self.add_pet(saved["species"], saved)
        self.assign_roles()
        self.save()
        return self.pets[-1]

    def open_pet_info(self, pet):
        import petinfo
        w = self.ui_windows.get("petinfo")
        if w and w.alive():
            w.close()
        self.ui_windows["petinfo"] = petinfo.PetInfoWindow(self, pet)

    def open_chat(self, pet, hint=None):
        """hint: 입력 칸에 미리 넣어 둘 말 (맡은 일 풍선을 클릭했을 때)."""
        if pet not in self.pets:
            return
        if pet.role is None:
            self.assign_roles(force=True)
        w = self.chats.get(pet)
        if w and w.alive():
            w.show()
            w.refresh()                                 # 별명·맡은 일이 바뀌었을 수 있음
            w.entry.focus_set()
        else:
            for p, old in list(self.chats.items()):     # 닫힌 창 정리
                if not old.alive():
                    del self.chats[p]
            w = self.chats[pet] = bot.ChatWindow(self, pet)
        if hint:
            w.entry.delete(0, "end")
            w.entry.insert(0, hint)
            w.entry.icursor("end")                      # Enter 로 바로 보내거나 이어서 적기

    def open_super_chat(self):
        if not self.pets:
            self.notify("화면에 친구가 없어요. '친구 추가'로 먼저 불러 주세요.")
            return
        if not self.visible:
            self.set_visible(True)
        self.assign_roles(force=True)
        self.open_chat(self.super_pet())

    def chat_send(self, pet, text):
        if pet not in self.pets:
            return
        pet.chat_log.append((None, text))
        try:
            answers = pet.brain.handle(text, pet.role, pet)
        except Exception:
            traceback.print_exc()
            answers = [(None, "앗, 처리하다가 문제가 생겼어요. 다르게 말해 주세요.")]
        for who, answer in answers:
            pet.chat_log.append(((who or pet).species, answer))
        del pet.chat_log[:-200]
        if pet in self.pets:
            if answers:
                first = answers[0][1].split("\n")[0]
                pet.say(first if len(first) <= 40 else first[:39] + "…", 90)
            if time.time() - pet.chat_exp_at >= 60:      # 대화하면 조금 자람 (1분에 한 번)
                pet.chat_exp_at = time.time()
                pet.gain_exp(EXP["chat"])
            w = self.chats.get(pet)
            if w:
                w.refresh()

    # ----- 캐릭터 그룹
    def char_list(self):
        """지금 고른 그룹의 캐릭터들."""
        return group_chars(self.settings["char_group"])

    def group_choices(self):
        """[(설정값, 메뉴 글)] 그룹들 + 모두 섞기."""
        out = [(g["id"], f"{g['name']} ({len(g['chars'])})") for g in CHAR_GROUPS]
        return out + [(GROUP_ALL, f"모두 섞기 ({len(CHAR_LIST)})")]

    def group_name(self):
        gid = self.settings["char_group"]
        return next((g["name"] for g in CHAR_GROUPS if g["id"] == gid), "모두 섞기")

    def take_resting(self):
        """쉬는 친구 중 지금 그룹에 속한 첫 친구를 꺼냄 (없으면 None)."""
        allowed = set(self.char_list())
        for i, d in enumerate(self.resting):
            if d["species"] in allowed:
                return self.resting.pop(i)
        return None

    def set_group(self, gid):
        """그룹을 바꿈: 다른 그룹 친구들은 쉬러 가고(레벨 그대로), 이 그룹 친구들이 같은 수만큼 나옴."""
        if gid == self.settings["char_group"]:
            return
        self.settings["char_group"] = gid
        self.save_settings()
        allowed = set(self.char_list())
        for p in list(self.pets):
            if p.species not in allowed:
                self.retire(p)
        if not self.visible:
            self.set_visible(True)
        self.assign_roles()
        self.adjust_pet_count()
        try:
            self.tray.icon = tray_icon_image(names=self.char_list())
        except Exception:
            traceback.print_exc()
        self.tray.update_menu()

    def new_species(self):
        """아직 화면에 없는 캐릭터 중에서 하나 (지금 그룹에서)."""
        shown = {p.species for p in self.pets}
        names = self.char_list()
        return random.choice([c for c in names if c not in shown] or names)

    def set_pet_count(self, n):
        self.settings["pet_count"] = n
        self.save_settings()
        self.adjust_pet_count()
        self.tray.update_menu()

    def adjust_pet_count(self):
        """설정한 수에 맞게: 많으면 나중에 온 친구부터 쉬게, 적으면 쉬던 친구부터 데려옴."""
        n = self.settings["pet_count"]
        while len(self.pets) > n:
            p = self.pets[-1]
            p.say("잠깐 쉬러 갈게~", 30)
            self.retire(p)
        self.assign_roles()
        for i in range(n - len(self.pets)):     # 하나씩 시간차로 등장 (나올 때 다시 확인)
            self.root.after(i * 400, self.fill_one)
        self.save()

    def fill_one(self):
        """캐릭터 수가 모자라면 한 명 데려옴: 지금 그룹의 쉬던 친구 -> 없으면 새 캐릭터.
        (그 사이 그룹이나 수가 바뀌었어도 지금 설정 기준으로)"""
        if len(self.pets) >= self.settings["pet_count"]:
            return
        d = self.take_resting()
        if d is not None:
            self.add_pet(saved=d, count=False)
        else:
            self.add_pet(self.new_species(), count=False)

    # ----- 저장 / 불러오기
    def clean_pet(self, d):
        """저장된 친구 하나 검사. 예전 도트 동물은 새 그림 캐릭터로 (레벨·경험치는 그대로)."""
        if isinstance(d, dict) and IMAGE_CHARS and d.get("species") in OLD_TO_NEW \
                and OLD_TO_NEW[d["species"]] in SPECIES:
            d = dict(d, species=OLD_TO_NEW[d["species"]], coat={})
        if (isinstance(d, dict) and d.get("species") in SPECIES
                and isinstance(d.get("coat"), dict)
                and all(isinstance(v, str) for v in d["coat"].values())):
            return d
        return None

    def load(self):
        """(화면에 나올 친구들, 쉬는 친구들). 예전 형식(목록 하나)도 읽음."""
        data = prod.load_json(SAVE_FILE, None)
        if data is None:
            return [], []
        if isinstance(data, dict):
            active, resting = data.get("active", []), data.get("resting", [])
        else:
            active, resting = data, []
        clean = lambda lst: [d for d in map(self.clean_pet, lst if isinstance(lst, list) else []) if d]
        return clean(active)[:20], clean(resting)[:MAX_RESTING]

    def done_restoring(self):
        self.restoring = False
        self.assign_roles()
        self.save()

    def save(self):
        if getattr(self, "restoring", False):
            return
        prod.save_json(SAVE_FILE, {"active": [p.to_dict() for p in self.pets], "resting": self.resting})

    def change_char(self, pet, name):
        """친구의 캐릭터만 바꿈 (레벨·경험치·위치는 그대로)."""
        if pet not in self.pets or name not in SPECIES:
            return
        if pet.battle:
            pet.battle.cancel()
        d = dict(pet.to_dict(), species=name, coat={})
        x, y, ground, state, grnd_left = pet.x, pet.y, pet.ground, pet.state, pet.ground_left
        holder = self.pomo_holder is pet
        i = self.pets.index(pet)
        pet.destroy()
        new = Pet(self, None, d)
        new.x, new.y, new.ground, new.state, new.ground_left = x, y, ground, state, grnd_left
        new.act, new.act_ticks = "happy", 50
        self.pets[i] = new
        new.auto_super, new.chat_log, new.brain = pet.auto_super, pet.chat_log, pet.brain
        chat = self.chats.pop(pet, None)               # 열린 대화는 그대로 이어감
        if chat:
            chat.pet, self.chats[new] = new, chat
            chat.refresh()
        for p in self.pets:
            if p.called is pet:
                p.called = new
        if holder:
            self.pomo_holder = new
        new.place()
        new.say(f"{new.hello} 나는 {char_label(name)}!", 80)
        self.update_sign()
        self.save()

    def add_pet(self, species=None, saved=None, count=True):
        """count=True: 직접 친구를 추가한 것이니 캐릭터 수 설정도 하나 늘림."""
        if not self.visible:
            self.set_visible(True)
        if len(self.pets) < 20:
            self.pets.append(Pet(self, species, saved))
            self.assign_roles()
            if count:
                self.settings["pet_count"] = len(self.pets)
                self.save_settings()
                self.tray.update_menu()
            self.save()

    def remove_pet(self, pet):          # 쉬는 친구로 보관, 캐릭터 수도 하나 줄임
        self.retire(pet)
        self.assign_roles()
        self.settings["pet_count"] = len(self.pets)
        self.save_settings()
        self.save()
        self.tray.update_menu()
````
