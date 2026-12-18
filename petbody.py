"""펫 한 마리 (Pet): 움직임, 말풍선, 곡예, 술래잡기, 메뉴"""
import math
import random
import time
import tkinter as tk

from PIL import Image, ImageTk

import chatbot as bot
import phrases as ph
import theme

from winapi import (GWL_EXSTYLE, HWND_TOPMOST, SWP_NOACTIVATE, SWP_NOMOVE, SWP_NOSIZE, WS_EX_NOACTIVATE,
    WS_EX_TOOLWINDOW, all_monitors, monitor_at, monitor_info, user32, window_rect)
from config import is_night
from art import (CHAR_GROUPS, CLIMB, COMMON_LINES, DEFAULT_ANIM, EXP, GRAVITY, H, IMAGE_CHARS, KEY,
    MAX_GROWTH, MAX_LEVEL, ORIENT_OF, ROT_STEPS, SPECIES, STAGES, VEC, W, WSIDE, body_height, build_images,
    LRU, char_label, clamp, exp_need, frame_pils, hard_alpha, is_outer, smooth_rotate, stage_of, wrap_text)
from toys import BALL_R

# 맡은 일별 아이콘·색 (발밑 이름표와 색 고리)
ROLE_LOOK = {"super": ("👑", "#e0a800"), "todo": ("✅", "#e53935"), "memo": ("📝", "#f9a825"),
             "reminder": ("⏰", "#fb8c00"), "pomo": ("🍅", "#d84315"), "health": ("💧", "#039be5"),
             "timebox": ("📅", "#3949ab"), "habit": ("🌱", "#43a047"), "stats": ("📊", "#8e24aa"),
             "run": ("🚀", "#546e7a"), "search": ("🔍", "#1e88e5"), "crawl": ("🕸", "#6d4c41"),
             "news": ("📰", "#00897b"), "capture": ("📷", "#5e35b1"), "phrase": ("💬", "#ec407a")}
TAG_FONT = ("Malgun Gothic", 9, "bold")
HOVER_MS = 700                 # 마우스를 이만큼 올려 두면 맡은 일 설명
_TEXT_W = {}                   # 이름표 글 폭 기억: Tk 는 이모지 글꼴을 찾느라 measure 한 번에 20ms 넘게 걸림


# ---------------------------------------------------------------- 펫 -------
class Pet:
    def __init__(self, app, species=None, saved=None):
        self.app = app
        saved = saved or {}
        self.species = saved.get("species") or species or random.choice(app.char_list())
        sp = SPECIES[self.species]
        self.coat = saved.get("coat") or random.choice(sp["coats"])
        self.hat = app.hat_on
        self.auto_hidden = False   # 전체 화면 모니터에 있어서 잠시 숨김
        self.ball = None           # 쫓고 있는 공
        self.ball_ticks = 0
        self.kick_cool = 0
        self.away_sleep = False    # 자리 비움으로 잠든 상태
        self.ceil_cross = (False, False)
        self.speed_k = saved.get("speed_k") or random.uniform(0.85, 1.15)
        self.level = clamp(int(saved.get("level", 1)), 1, MAX_LEVEL)
        self.exp = max(0, int(saved.get("exp", 0)))
        self.stage = stage_of(self.level)
        self.levelup_pending, self.pending_stage = False, None
        self.set_scale()
        self.trick_kind = None     # 지금 하는 곡예
        self.trick_air = None      # 공중 곡예 정보 {"spins", "T", "sign"}
        self.trick_t = 0
        self.lines = COMMON_LINES + sp["lines"] * 2
        self.hello = sp["hello"]
        self.greet_cool = 0
        self.nick = str(saved.get("nick") or "")[:12]       # 별명 (없으면 캐릭터 이름)
        self.stay = bool(saved.get("stay"))              # 이 자리에 머무르기 (돌아다니지 않음)
        self.born = saved.get("born") or time.time()   # 처음 만난 때
        self.frozen = False                               # 이 친구만 얼음 (저장하지 않음)
        self.hover_job = None
        role = saved.get("role")
        self.role = role if role == bot.SUPER or role in bot.ROLES else None   # 맡은 일
        self.auto_super = False                # 슈퍼 비서가 없어서 잠깐 맡은 것
        self.chat_log = []                     # [(말한 이름 / None=나, 글)] (저장하지 않음)
        self.brain = bot.Brain(app)
        self.chat_exp_at = 0.0                 # 대화로 경험치를 받은 시각
        self.called, self.call_ticks = None, 0     # 불려 가는 중: 누구에게
        self.visit = None                          # 바탕화면 아이콘 구경 중 {name, x0, y0, tx, ty, face, t}
        self.crown_item = None
        self.tip_at, self.tip_n = 0.0, 0       # 맡은 일 풍선: 마지막으로 말한 시각, 말한 횟수
        self.hearts = []                       # [(캔버스 아이템, 남은 틱)]
        self.gait, self.move, self.fx_kind = sp.get("anim", DEFAULT_ANIM)
        self.fx = []                           # 효과 조각 [아이템, x, y, vx, vy, 남은 틱, 중력, 흔들림, 깜빡임]
        self.sig_t = 0                         # 특기 동작 진행 틱
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", KEY)
        self.win.configure(bg=KEY)
        self.canvas = tk.Canvas(self.win, width=self.cw, height=self.ch, bg=KEY,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self.dir = random.choice((-1, 1))
        self.frame = "fall"
        self.shown = (self.frame, self.dir, "floor")
        self.sprite = self.canvas.create_image(self.cw // 2, self.ch, anchor="s",
                                               image=self.imgs[self.shown])
        self.bubble = []
        self.bubble_ticks = 0
        self.bubble_text = ""
        self.pages = []            # 긴 말의 다음 쪽들
        self.sign = None           # (글, 색) — 뽀모도로 팻말
        self.sign_items = []
        self.climber = False
        self.sticky = False
        self.note_item = None      # 들고 있는 메모지 그림
        self.battle = None         # 진행 중인 전투
        self.battle_cool = 0       # 전투 끝난 뒤 쉬는 틱
        self.y_off = 0             # 전투 중 폴짝 뜨는 높이 (그림만, 위치는 그대로)
        self.chase = None          # 술래잡기 상대
        self.chase_role = None     # "it"(술래) / "run"(도망)
        self.chase_wait = 0
        self.game = None           # 두 펫이 공유: {"tags": 남은 횟수, "ticks": 남은 시간}

        # 떨어지며 등장
        vl, vt, vr, vb = app.virtual
        _, work = monitor_info(0, 0)
        self.x = random.randint(work[0] + 100, work[2] - 100)
        self.y = work[1] + self.sh
        self.vx, self.vy = 0.0, 0.0
        self.state = "air"          # air / ground / drag
        self.ground = None          # ("floor", None) / ("win", hwnd)
        self.ground_left = 0
        self.act, self.act_ticks, self.brave = "idle", 0, False
        self.t = 0
        self.last_geo = None

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", self.on_menu)
        self.canvas.bind("<Enter>", self.hover_start)
        self.canvas.bind("<Leave>", self.hover_stop)
        self.tag_win = None                       # 발밑 이름표 창 (따로 띄움: 펫 그림 자리를 건드리지 않게)
        self.tag_key = self.tag_geo = self.tag_work = None

        self.place()
        self.apply_alpha()
        self.win.update_idletasks()
        self.hwnd = user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
        self.apply_style()

    # ----- 성장
    def set_scale(self):
        """레벨에 맞게 키(Lv.1 54px -> Lv.30 3배)·창 크기·속도·그림을 다시 만듦."""
        speed_x = STAGES[self.stage][4]
        height = body_height(self.level)
        self.s = max(2, round(height / 15))
        self.pils = frame_pils(self.species, self.coat, height, self.hat)
        self.sw, self.sh = self.pils[("idle", -1)].size
        self.corner = self.sh // 2 + 4
        # 캐릭터 창: 벽 타기(가로세로가 바뀜)·곡예 회전·말풍선이 들어갈 만큼
        big = max(self.sw, self.sh)
        self.cw = max(W, int(big * 1.5) + 10)
        self.ch = max(H, int(big * 1.25) + 70)
        self.speed = SPECIES[self.species]["speed"] * self.speed_k * speed_x
        self.imgs = build_images(self.pils)
        self.rot_cache = LRU(96)                        # 곡예 회전 그림
        self.xf_cache = LRU(160)                        # 특기 동작용 변형 그림
        # 떠 있는 친구(float/fly)는 기본 그림이 바닥에서 이만큼 떠 있음
        self.base_lift = self.pils[("idle", -1)].height - self.pils[("base", -1)].height
        if getattr(self, "canvas", None):               # 이미 화면에 있으면 바로 반영
            self.canvas.config(width=self.cw, height=self.ch)
            self.last_geo = None
            self.shown = ("", "", "")
            self.set_frame(self.frame)
            self.place()

    def anchor(self, o):
        """면별 스프라이트 위치(캔버스 안). x, y = 발이 닿는 점."""
        return {"floor": (self.cw / 2, self.ch, "s"), "ceil": (self.cw / 2, 0, "n"),
                "lwall": (0, self.ch / 2, "w"), "rwall": (self.cw, self.ch / 2, "e")}[o]

    def set_hat(self, on):
        if on == self.hat:
            return
        self.hat = on
        self.set_scale()

    def to_dict(self):
        d = {"species": self.species, "coat": self.coat, "level": self.level,
             "exp": self.exp, "role": self.role, "speed_k": round(self.speed_k, 3), "born": self.born}
        if self.nick:
            d["nick"] = self.nick
        if self.stay:
            d["stay"] = True
        return d

    @property
    def name(self):
        """화면에 보일 이름 (별명이 있으면 별명)."""
        return self.nick or self.species

    def gain_exp(self, n):
        if self.level >= MAX_LEVEL:
            return
        self.exp += n
        while self.level < MAX_LEVEL and self.exp >= exp_need(self.level):
            self.exp -= exp_need(self.level)
            self.level += 1
            self.levelup_pending = True
            st = stage_of(self.level)
            if st != self.stage:
                self.pending_stage = st
        if self.level >= MAX_LEVEL:
            self.exp = 0

    def show_levelup(self):
        """하던 일이 끝나면 레벨 업 / 성장 연출."""
        self.levelup_pending = False
        if self.pending_stage is not None:
            self.stage, self.pending_stage = self.pending_stage, None
        self.frame = "happy"
        self.set_scale()                              # 레벨마다 조금씩 커짐
        if self.level >= MAX_LEVEL:
            self.say(f"Lv.{self.level} 전설이 됐어! ({MAX_GROWTH:g}배!)", 100)
        elif self.stage == stage_of(self.level) and STAGES[self.stage][2] == self.level:
            self.say(f"쑥쑥! {STAGES[self.stage][1]} 됐어!", 90)
        else:
            self.say(f"Lv.{self.level} 레벨 업! 쑥 컸다", 70)
        self.add_hearts()
        if self.state == "ground":
            self.act, self.act_ticks = "happy", 60
        self.app.save()

    def status_text(self):
        name = STAGES[self.stage][0]
        mbti = SPECIES[self.species].get("mbti")
        who = f"{self.species} ({mbti})" if mbti else self.species
        if self.nick:
            who = f"{self.nick} · {who}"
        if self.level >= MAX_LEVEL:
            return f"{who}  Lv.{self.level} {name} (최고 레벨)"
        return f"{who}  Lv.{self.level} {name}  EXP {self.exp}/{exp_need(self.level)}"

    def apply_style(self):
        ex = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE,
                              ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)

    def set_visible(self, on):
        if on:
            self.win.deiconify()
            self.apply_style()
            self.keep_on_top()
            self.last_geo = None
            self.place()
        else:
            self.win.withdraw()
            if self.tag_win and self.tag_geo is not None:
                self.tag_win.withdraw()
                self.tag_geo = None

    # ----- 표시
    def orient(self):
        g = self.ground
        return ORIENT_OF.get(g[0], "floor") if g else "floor"

    def center(self):
        """스프라이트 중심의 화면 좌표."""
        o, h = self.orient(), self.sh / 2
        return {"floor": (self.x, self.y - h), "ceil": (self.x, self.y + h),
                "lwall": (self.x + h, self.y), "rwall": (self.x - h, self.y)}[o]

    def place(self):
        o = self.orient()
        if o == "floor":
            geo = (self.x - self.cw / 2, self.y - self.ch + self.y_off)   # y_off: 전투 중 폴짝
        elif o == "ceil":
            geo = (self.x - self.cw / 2, self.y)
        elif o == "lwall":
            geo = (self.x, self.y - self.ch / 2)
        else:
            geo = (self.x - self.cw, self.y - self.ch / 2)
        geo = (int(geo[0]), int(geo[1]))
        if geo != self.last_geo:
            self.win.geometry(f"{self.cw}x{self.ch}+{geo[0]}+{geo[1]}")
            self.last_geo = geo

    def keep_on_top(self):
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        if self.tag_win and self.tag_geo is not None:
            user32.SetWindowPos(self.tag_hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def set_frame(self, name):
        o = self.orient()
        key = (name, self.dir, o)
        if key != self.shown:
            turned = key[2] != self.shown[2]
            self.shown = key
            self.frame = name
            self.canvas.itemconfigure(self.sprite, image=self.imgs[key])
            if turned:
                ax, ay, anc = self.anchor(o)
                self.canvas.coords(self.sprite, ax, ay)
                self.canvas.itemconfigure(self.sprite, anchor=anc)
                if self.bubble:
                    self.say(self.bubble_text, self.bubble_ticks)
                elif self.sign:
                    self.draw_sign()

    def _theme_mode(self):
        return self.app.theme_mode() if hasattr(self.app, "theme_mode") else theme.resolve_theme("high_contrast_dark")

    def draw_box(self, text, fill, line, textcolor, outline_w=None):
        """말풍선/팻말 공용: 머리 쪽에 상자를 그리고 (아이템들, 상자 폭) 반환.
        긴 글은 여러 줄로 줄바꿈하고, 공간이 모자라면 마지막 줄을 '…'로 줄임."""
        font = self.app.font
        if outline_w is None:
            outline_w = 3 if theme.is_high_contrast(self._theme_mode()) else 2
        o = self.orient()
        below = o == "ceil"                       # 천장에선 말풍선이 아래로
        if o == "floor":
            cx, edge = self.cw / 2, self.ch - self.sh
        elif o == "ceil":
            cx, edge = self.cw / 2, self.sh
        elif o == "lwall":
            cx, edge = self.sh / 2, self.ch / 2 - self.sw / 2
        else:
            cx, edge = self.cw - self.sh / 2, self.ch / 2 - self.sw / 2
        room = (self.ch - edge if below else edge) - 8 - 12
        lh = font.metrics("linespace")
        most = max(1, int(room // lh))
        lines = [s for part in text.split("\n") for s in wrap_text(part, font, self.cw - 24, most)]
        if len(lines) > most:
            lines = wrap_text(" ".join(lines), font, self.cw - 24, most)
        bw = max(font.measure(s) for s in lines) + 22
        bh = lh * len(lines) + 12
        x0 = clamp(cx - bw / 2, 2, self.cw - 2 - bw)
        x1 = x0 + bw
        tx = clamp(cx, x0 + 10, x1 - 10)
        if below:
            y0 = edge + 8
            y1, ty, tip = y0 + bh, y0 + 1, y0 - 7
        else:
            y1 = edge - 8
            y0, ty, tip = y1 - bh, y1 - 1, y1 + 7
        c = self.canvas
        items = [
            c.create_rectangle(x0, y0, x1, y1, fill=fill, outline=line, width=outline_w),
            c.create_polygon(tx - 6, ty, tx + 6, ty, tx, tip, fill=fill, outline=line, width=outline_w),
            c.create_rectangle(tx - 5, min(ty, ty + (3 if below else -3)),
                               tx + 5, max(ty, ty + (3 if below else -3)),
                               fill=fill, outline=""),
            c.create_text((x0 + x1) / 2, (y0 + y1) / 2, text="\n".join(lines), font=font,
                          fill=textcolor, justify="center"),
        ]
        return items, bw

    def say_long(self, text):
        """풍선 하나에 안 들어가는 긴 말은 여러 풍선으로 나눠 이어서 말함."""
        font = self.app.font
        room = self.ch - self.sh - 8 - 8 - 12             # draw_box 와 같은 자리 (바닥에 섰을 때)
        per = max(1, int(room // font.metrics("linespace")))
        lines = wrap_text(" ".join(text.split()), font, self.cw - 24, 10**6)
        pages = [lines[i:i + per] for i in range(0, len(lines), per)]
        texts = ["\n".join(p) for p in pages]
        self.say(texts[0], self.read_ticks(texts[0]))
        self.pages = texts[1:]

    @staticmethod
    def read_ticks(text):
        return 110 + 3 * len(text)

    def say(self, text, ticks=80, hint=None):
        """hint: 이 풍선을 클릭하면 대화 창 입력 칸에 넣어 줄 말 (맡은 일 풍선 도움말)."""
        self.bubble_hint = hint
        self.pages = []
        self.clear_bubble()
        self.hide_sign()                          # 말하는 동안 팻말은 잠깐 내림
        p = theme.palette(self._theme_mode())
        self.bubble, self.bubble_w = self.draw_box(text, p["bubble_bg"], p["bubble_border"], p["bubble_fg"])
        self.bubble_text = text
        self.bubble_ticks = ticks

    def skip_ticks(self, n, bubble_only=False):
        """느린 틱에서 건너뛴 n 틱만큼 시간을 흘려보냄 (말풍선·잠·자라기가 벽시계대로)."""
        if n <= 0:
            return
        if self.bubble_ticks > 1:
            self.bubble_ticks = max(1, self.bubble_ticks - n)
        if bubble_only:
            return
        if 0 < self.act_ticks < 10**5:
            self.act_ticks = max(1, self.act_ticks - n)
        for _ in range(n):
            self.t += 1
            if self.t % 1800 == 0:
                self.gain_exp(EXP["time"])

    def trim_caches(self, secs=300):
        """곡예·특기 그림을 오래 안 썼으면 비움 (오래 켜 둬도 메모리가 늘지 않게)."""
        return self.rot_cache.trim_idle(secs) + self.xf_cache.trim_idle(secs)

    def resting(self):
        """가만히 자는 중 (움직이는 게 없어 느린 틱이어도 됨)."""
        return (self.act == "sleep" and self.state == "ground" and not self.fx and not self.hearts
                and not self.called and not self.ball and not self.chase and not self.battle)

    def tick_bubble(self):
        """말풍선 시간만 흐름 (멈춤 중에도 부름)."""
        if self.bubble_ticks > 0:
            self.bubble_ticks -= 1
            if self.bubble_ticks == 0:
                self.clear_bubble()
                if self.pages:                            # 긴 말 이어서
                    rest = self.pages[1:]
                    self.say(self.pages[0], self.read_ticks(self.pages[0]))
                    self.pages = rest

    def on_bubble(self, x, y):
        """(캔버스 좌표) 가 말풍선 위인가."""
        if not self.bubble:
            return False
        box = self.canvas.bbox(*self.bubble)
        return bool(box) and box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def clear_bubble(self):
        for i in self.bubble:
            self.canvas.delete(i)
        self.bubble = []
        self.bubble_ticks = 0
        if self.sign and not self.sign_items:     # 말이 끝나면 팻말 다시 들기
            self.draw_sign()

    # ----- 팻말 (뽀모도로 타이머)
    def set_sign(self, text, color):
        if self.sign == (text, color) and (self.sign_items or self.bubble):
            return
        self.sign = (text, color)
        if not self.bubble:
            self.draw_sign()

    def draw_sign(self):
        self.hide_sign()
        text, color = self.sign
        p = theme.palette(self._theme_mode())
        self.sign_items, _ = self.draw_box(text, color, p["sign_border"], p["sign_fg"])

    def hide_sign(self):
        for i in self.sign_items:
            self.canvas.delete(i)
        self.sign_items = []

    def clear_sign(self):
        self.sign = None
        self.hide_sign()

    # ----- 상태 전환
    def fall(self, vx=0.0, vy=0.0):
        o = self.orient()
        if o != "floor":                          # 벽/천장에서 떨어지면 똑바로 서게
            cx, cy = self.center()
            self.x, self.y = cx, cy + self.sh / 2
            if vx == 0:
                vx = {"lwall": 2.5, "rwall": -2.5}.get(o, 0)
        self.state, self.ground = "air", None
        self.vx, self.vy = vx, vy
        self.set_frame(self.frame)

    def attach(self, kind, x, y, hwnd=None, ref=0):
        """벽/천장/바닥/창에 달라붙기 (모서리 돌기, 던져서 붙기).
        ref: 창 윗면이면 창의 left, 창 옆면이면 창의 top (창 이동 추적용)."""
        self.state, self.ground = "ground", (kind, hwnd)
        self.ground_left = ref
        self.x, self.y = x, y
        self.vx = self.vy = 0
        self.set_frame(self.frame)

    def land(self, kind, hwnd, top, rect=None):
        self.state, self.ground = "ground", (kind, hwnd)
        self.sticky = False
        self.y = top
        self.ground_left = rect[0] if rect else 0
        hard = self.vy > 16
        self.vx = self.vy = 0
        if self.trick_air:                        # 공중제비 착지: 가끔 실패
            fail = 0.3 if self.trick_air["spins"] > 1 else 0.15
            self.finish_trick(random.random() >= fail)
            return
        if self.trick_kind:                       # 곡예 중에 떨어졌으면 취소
            self.trick_kind = None
        if self.chase:                            # 술래잡기 중이면 바로 다시 달리기
            self.act, self.act_ticks = "walk", 10**6
        else:
            self.choose()
        if hard and random.random() < 0.5 and not self.app.quiet():
            self.say(random.choice(["착지!", "아야...", "휴~"]), 50)

    def choose(self):
        if self.act == "sleep":
            self.clear_bubble()
        if is_night() and random.random() < 0.3:          # 밤엔 자주 졸음
            self.act, self.act_ticks = "sleep", random.randint(400, 900)
            self.say(random.choice(["Zzz...", "졸려... Zzz"]), self.act_ticks)
            return
        r = random.random()
        if self.stay:                                     # 머무르기: 제자리에서 쉬기만
            self.act, self.act_ticks = ("sleep", random.randint(200, 400)) if r < 0.15 else ("idle", random.randint(60, 160))
            return
        if r < 0.5:
            self.act, self.act_ticks = "walk", random.randint(60, 240)
            if random.random() < 0.35:
                self.dir *= -1
            self.brave = random.random() < 0.3
            self.climber = random.random() < 0.6
        elif r < 0.76:
            self.act, self.act_ticks = "idle", random.randint(30, 110)
        elif r < 0.86:
            self.act, self.act_ticks = "sleep", random.randint(200, 500)
            if not self.app.quiet():
                self.say("Zzz...", self.act_ticks)
        elif self.app.quiet():                            # 집중 중엔 점프·곡예·특기 대신 가만히
            self.act, self.act_ticks = "idle", random.randint(60, 150)
        elif r < 0.93:
            self.act, self.act_ticks = "siggo", 1         # 캐릭터마다 다른 특기
        elif r < 0.96:
            self.act, self.act_ticks = "jump", 1
        else:
            self.act, self.act_ticks = "trickgo", 1      # 가끔 곡예

    # ----- 바탕화면 아이콘 구경
    VISIT_HOP, VISIT_LOOK, VISIT_PUSH = 34, 150, 40          # 틱
    VISIT_LINES = ["'{n}' 구경 중~", "'{n}'(이)다! 뭐 하는 거지?", "여기 '{n}' 있네!", "'{n}' 냄새 킁킁…"]

    def can_visit(self):
        return (self.state == "ground" and self.orient() == "floor" and self.act in ("idle", "walk")
                and not (self.battle or self.chase or self.ball or self.called or self.frozen or self.stay
                         or self.auto_hidden or self.trick_kind or self.pages))

    def start_visit(self, name, rect):
        """rect(아이콘 화면 좌표) 옆으로 폴짝 뛰어가서 구경하고 살짝 밀어 본 뒤 내려옴."""
        l, t, r, b = rect
        _, (L, T, R, B) = monitor_info((l + r) / 2, (t + b) / 2)
        side = 1 if r + self.sw + 6 <= R else -1               # 오른쪽에 자리가 없으면 왼쪽
        if side < 0 and l - self.sw - 6 < L:
            return False
        tx = r + self.sw / 2 + 2 if side > 0 else l - self.sw / 2 - 2
        ty = min(b, B)                                          # 아이콘 아랫변에 발을 맞춤
        self.visit = {"name": name or "아이콘", "x0": self.x, "y0": self.y, "tx": tx, "ty": ty,
                      "face": -side, "t": 0}
        self.ground, self.state = None, "visit"
        self.act, self.act_ticks = "idle", 10**6
        self.dir = 1 if tx > self.x else -1
        self.clear_bubble()
        self.say(random.choice(["저기 뭐지?", "구경 가 볼까~", "폴짝!"]), 40)
        return True

    def visit_step(self):
        v = getattr(self, "visit", None)
        if not v:
            self.fall()
            return
        v["t"] += 1
        t, hop, look, push = v["t"], self.VISIT_HOP, self.VISIT_LOOK, self.VISIT_PUSH
        if t <= hop:                                            # 포물선으로 폴짝
            k = t / hop
            arc = 4 * k * (1 - k) * (120 + abs(v["ty"] - v["y0"]) * 0.25)
            self.x = v["x0"] + (v["tx"] - v["x0"]) * k
            self.y = v["y0"] + (v["ty"] - v["y0"]) * k - arc
            self.set_frame("fall" if k < 0.95 else "idle")
            if t == hop:
                self.dir = v["face"]
                self.say(random.choice(self.VISIT_LINES).format(n=v["name"] if len(v["name"]) <= 14 else v["name"][:13] + "…"), look)
        elif t <= hop + look:
            self.set_frame("blink" if t % 70 < 5 else ("happy" if (t // 40) % 3 == 1 else "idle"))
        elif t <= hop + look + push:                            # 아이콘 쪽으로 영차영차
            k = t - hop - look
            if k == 1:
                self.say("영차! 살짝 밀어 볼까~", push + 30)
            self.x = v["tx"] + v["face"] * (3 if (k // 4) % 2 else 0)
            self.set_frame("walk1" if (k // 4) % 2 else "walk2")
        else:
            self.x = v["tx"]
            self.visit = None
            self.say(random.choice(["재밌었다!", "꿈쩍도 안 하네~", "다음에 또 올게!"]), 50)
            self.fall(-v["face"] * 1.5, -4.0)                    # 내려옴
            self.act, self.act_ticks = "idle", 40

    def jump(self):
        if self.state != "ground":
            return
        if self.orient() != "floor":              # 벽/천장에선 손 놓기
            self.fall()
        else:
            self.fall(self.dir * 3.0, -11.0)

    # ----- 매 틱
    def update(self):
        self.t += 1
        if self.t % 1800 == 0:                         # 1분마다 조금씩 자람
            self.gain_exp(EXP["time"])
        if (self.levelup_pending and self.state == "ground"
                and self.act not in ("trick", "trickgo", "dizzy", "battle")):
            self.show_levelup()
        if self.hearts:
            self.update_hearts()
        if self.fx:
            self.update_fx()
        self.tick_bubble()
        if self.state == "air":
            self.update_air()
        elif self.state == "ground":
            self.update_ground()
        elif self.state == "visit":
            self.visit_step()
        else:
            self.set_frame("fall")
        self.place()
        self.update_note()
        self.update_crown()
        self.update_umbrella()
        self.update_tag()

    def apply_alpha(self):
        """설정된 펫 투명도(50~100%)를 펫 창과 이름표 창에 반영."""
        pct = self.app.settings.get("pet_alpha", 100)
        alpha = max(0.5, min(1.0, pct / 100.0))
        for w in (self.win, self.tag_win):
            if w is not None:
                try:
                    w.attributes("-alpha", alpha)
                except tk.TclError:
                    pass

    # ----- 발밑 이름표·색 고리
    def make_tag(self):
        w = self.tag_win = tk.Toplevel(self.app.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.attributes("-transparentcolor", KEY)
        w.configure(bg=KEY)
        self.apply_alpha()
        self.tag_cv = tk.Canvas(w, bg=KEY, highlightthickness=0, bd=0, width=10, height=10, cursor="hand2")
        self.tag_cv.pack()
        self.tag_cv.bind("<ButtonRelease-1>", lambda e: self.app.open_chat(self))
        self.tag_cv.bind("<Button-3>", lambda e: self.on_menu(e, force=True))   # 이름표는 언제나 메뉴
        self.tag_cv.bind("<Enter>", self.hover_start)
        self.tag_cv.bind("<Leave>", self.hover_stop)
        w.update_idletasks()
        h = user32.GetParent(w.winfo_id()) or w.winfo_id()
        user32.SetWindowLongW(h, GWL_EXSTYLE, user32.GetWindowLongW(h, GWL_EXSTYLE) | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        self.tag_hwnd = h

    def tag_wanted(self):
        s = self.app.settings
        return bool(self.role and (s.get("role_tag") or s.get("role_ring")) and self.app.visible
                    and not self.auto_hidden and self.state == "ground" and self.orient() == "floor"
                    and self.shown[0] != "rot")

    def update_tag(self):
        if not self.tag_wanted():
            if self.tag_win and self.tag_geo is not None:
                self.tag_win.withdraw()
                self.tag_geo = None
            return
        if not self.tag_win:
            self.make_tag()
        s = self.app.settings
        icon, color = ROLE_LOOK.get(self.role, ("•", "#777777"))
        label = ("슈퍼 비서" if self.role == bot.SUPER else bot.ROLES[self.role][0])
        text = f"{icon} {label}" + (f" · {self.nick}" if self.nick else "") + (" ❄" if self.frozen else "") \
            + (" 📌" if self.stay else "")
        mode = self._theme_mode()
        p = theme.palette(mode)
        hc = theme.is_high_contrast(mode)
        key = (text, color, s.get("role_tag"), s.get("role_ring"), self.sw,
               mode, s.get("font_scale"), s.get("font_family"))
        c = self.tag_cv
        if key != self.tag_key:
            self.tag_key = key
            c.delete("all")
            font = self.app.tag_font
            ring_w = int(self.sw * 0.85)
            if text not in _TEXT_W:
                _TEXT_W[text] = font.measure(text)
            tw = _TEXT_W[text] + 20 if s.get("role_tag") else 0
            pill_h = max(20, font.metrics("linespace") + 6)
            width = max(ring_w, tw) + 6
            y = 0
            if s.get("role_ring"):
                c.create_oval((width - ring_w) / 2, 1, (width + ring_w) / 2, 11, outline=color, width=3)
                y = 9
            if s.get("role_tag"):
                x0 = (width - tw) / 2
                c.create_rectangle(x0, y + 2, x0 + tw, y + 2 + pill_h, fill=color,
                                   outline=p["tag_outline"], width=2 if hc else 1)
                c.create_text(width / 2, y + 2 + pill_h / 2, text=text, font=font, fill="#ffffff")
                y += pill_h + 5
            c.config(width=width, height=max(y, 12))
            self.tag_size = (width, max(y, 12))
            self.tag_geo = None
        width, height = self.tag_size
        if self.tag_work is None or self.t % 50 == 0:       # 작업 표시줄을 가리지 않게 (가끔만 다시 잼)
            self.tag_work = monitor_info(self.x, self.y - 5)[1]
        geo = (int(self.x - width / 2), int(min(self.y + self.y_off - 5, self.tag_work[3] - height)))
        old = self.tag_geo
        if old is not None and geo != old and self.t % 2 and abs(geo[0] - old[0]) < 8 and geo[1] == old[1]:
            return                                    # 걸을 땐 두 틱에 한 번만 옮김 (창 옮기기가 무거워서)
        if geo != self.tag_geo:
            if self.tag_geo is None:
                self.tag_win.deiconify()
                user32.SetWindowPos(self.tag_hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            self.tag_win.geometry(f"{width}x{height}+{geo[0]}+{geo[1]}")
            self.tag_geo = geo

    def refresh_tag(self):
        self.tag_key = None
        self.update_tag()

    def refresh_visuals(self):
        """테마/글자 크기 변경 시 이름표·말풍선·팻말을 즉시 다시 그림."""
        self.refresh_tag()
        if self.bubble and self.bubble_text:
            ticks, hint, pages = self.bubble_ticks, self.bubble_hint, list(self.pages)
            self.say(self.bubble_text, ticks, hint=hint)
            self.pages = pages
        elif self.sign and self.sign_items:
            self.draw_sign()

    # ----- 마우스를 올리면 맡은 일 설명
    def hover_start(self, e=None):
        if not self.app.settings.get("role_hover", True):
            return
        self.hover_stop()
        self.hover_job = self.win.after(HOVER_MS, self.show_role_info)

    def hover_stop(self, e=None):
        if self.hover_job:
            try:
                self.win.after_cancel(self.hover_job)
            except tk.TclError:
                pass
            self.hover_job = None

    def role_info(self):
        """(풍선 글, 입력 칸에 넣을 말)"""
        if not self.role:
            return f"{self.name}: 아직 맡은 일이 없어요", None
        icon = ROLE_LOOK.get(self.role, ("", ""))[0]
        if self.role == bot.SUPER:
            return f"{icon} {self.name}는 슈퍼 비서! 무엇이든 말하면 담당을 불러 와요\n클릭해서 '도움말'", "도움말"
        label, what, hints = bot.ROLES[self.role]
        hint = hints[0].strip()
        return f"{icon} {self.name}는 {label} 담당\n{what}\n클릭해서 '{hint.rstrip(':')}'", hints[0]

    def show_role_info(self):
        self.hover_job = None
        if self.bubble or self.state == "drag" or self.auto_hidden:
            return
        text, hint = self.role_info()
        self.say(text, 140, hint=hint)

    def destroy(self):
        self.hover_stop()
        if self.tag_win:
            self.tag_win.destroy()
        self.win.destroy()

    def set_stay(self, on):
        self.stay = bool(on)
        if self.stay and self.act == "walk":
            self.act, self.act_ticks = "idle", 60
        self.say("여기 있을게!" if self.stay else "다시 돌아다녀야지~", 60)
        self.refresh_tag()
        self.app.save()

    def set_frozen(self, on):
        self.frozen = bool(on)
        if self.frozen:                               # 하던 놀이는 그만 (대결·술래잡기는 상대를 움직임)
            if self.battle:
                self.battle.cancel()
            if self.chase:
                self.end_chase()
            self.ball = self.called = None
        self.say("얼음!" if self.frozen else "땡!", 60)
        self.refresh_tag()

    def send_to_monitor(self, mon):
        """다른 모니터 가운데 위에서 떨어지게."""
        self.tag_work = None
        l, t, r, b = mon
        if self.battle:
            self.battle.cancel()
        self.ball = self.called = None
        self.x, self.y = (l + r) / 2 + random.randint(-80, 80), t + self.sh + 40
        self.ground = None
        self.fall(0, 0)
        self.last_geo = None
        self.place()
        self.say("슝~ 왔다!", 60)

    def update_note(self):
        """메모를 맡았으면 손 옆에 메모지를 들고 다님 (바닥에 서 있을 때만)."""
        want = (self.app.memo_holder is self and self.app.memos.items
                and self.orient() == "floor" and self.shown[0] != "rot")
        if not want:
            if self.note_item:
                self.canvas.delete(self.note_item)
                self.note_item = None
            return
        x, y = self.cw / 2 + self.dir * self.sw * 0.42, self.ch - self.sh * 0.3 + self.y_off
        if self.note_item:
            self.canvas.coords(self.note_item, x, y)
        else:
            self.note_item = self.canvas.create_image(x, y, image=self.app.note_img)

    def update_umbrella(self):
        """비·천둥이면 우산을 씀 (바닥에 서 있을 때)."""
        w = self.app.weather
        want = (w and w["kind"] in ("rain", "storm") and self.app.settings["weather_on"] and self.orient() == "floor"
                and self.state != "drag" and self.shown[0] in ("idle", "blink", "walk1", "walk2", "happy", "sleep"))
        item = getattr(self, "umbrella_item", None)
        if not want:
            if item:
                self.canvas.delete(item)
                self.umbrella_item = None
            return
        x, y = self.cw / 2 - self.dir * self.sw * 0.18, self.ch - self.sh * 0.72   # 머리 위에 (얼굴을 가리지 않게)
        if item:
            self.canvas.coords(item, x, y)
        else:
            self.umbrella_item = self.canvas.create_image(x, y, anchor="s", image=self.app.umbrella_img)

    def update_crown(self):
        """슈퍼 비서는 머리 위에 왕관 (바닥에 똑바로 서 있고 말풍선·팻말이 없을 때)."""
        want = (self.role == bot.SUPER and self.orient() == "floor" and self.state != "drag"
                and self.shown[0] in ("idle", "blink", "walk1", "walk2", "happy")
                and not self.bubble and not self.sign_items)
        if not want:
            if self.crown_item:
                self.canvas.delete(self.crown_item)
                self.crown_item = None
            return
        y = self.ch - self.sh + 5
        if self.crown_item:
            self.canvas.coords(self.crown_item, self.cw / 2, y)
        else:
            self.crown_item = self.canvas.create_image(self.cw / 2, y, anchor="s", image=self.app.crown_img)

    # ----- 불려 가기 (슈퍼 비서가 부름)
    def come_to(self, target, text=None):
        """target 옆으로 달려감. text 가 있으면 말풍선으로 대답."""
        if target is None or target is self:
            return
        if self.battle:
            self.battle.cancel()
        if self.chase:
            self.chase.end_chase()
            self.end_chase()
        self.ball = None
        if self.act == "sleep":
            self.away_sleep = False
            self.clear_bubble()
        self.say(text if text else "부르셨어요?", 120 if text else 60)
        if self.state == "drag":
            return
        self.called, self.call_ticks = target, 500
        if self.state == "ground":
            self.trick_kind = None
            self.shown = ("", "", "")
            self.act, self.act_ticks = "walk", 10**6
            if self.orient() != "floor":              # 벽·천장이면 내려와서
                self.fall()

    def call_update(self):
        t = self.called
        self.call_ticks -= 1
        if t not in self.app.pets or self.call_ticks <= 0:
            self.called = None
            self.act, self.act_ticks = "idle", 40
            return
        if self.orient() != "floor":
            return self.fall()
        dx = t.x - self.x
        if abs(dx) < (self.sw + t.sw) / 2 + 12:         # 도착
            self.called = None
            self.dir = 1 if dx > 0 else -1
            self.act, self.act_ticks = "idle", 60
            return
        self.dir = 1 if dx > 0 else -1
        self.act, self.act_ticks = "walk", 10**6
        self.climber, self.brave = False, True           # 벽을 타지 않고, 창 끝에선 뛰어내림

    def update_air(self):
        self.vy = min(self.vy + GRAVITY, 24)
        nx, ny = self.x + self.vx, self.y + self.vy
        cy = ny - self.sh / 2
        _, (L, T, R, B) = monitor_info(nx, cy)
        # 던져져서 벽/천장에 부딪히면 달라붙기
        if self.sticky:
            hit = None
            if self.vx < -1 and nx - self.sw / 2 <= L and is_outer(L - 5, cy):
                hit = ("lwall", L, clamp(cy, T + self.corner, B - self.corner))
            elif self.vx > 1 and nx + self.sw / 2 >= R and is_outer(R + 5, cy):
                hit = ("rwall", R, clamp(cy, T + self.corner, B - self.corner))
            elif self.vy < -1 and ny - self.sh <= T and is_outer(nx, T - 5):
                hit = ("ceil", clamp(nx, L + self.corner, R - self.corner), T)
            if hit:
                self.sticky = False
                self.attach(*hit)
                self.act, self.act_ticks = "walk", random.randint(80, 200)
                self.dir = random.choice((-1, 1))
                self.say(random.choice(["찰싹!", "붙었다!", "벽 타기~"]), 50)
                return
        if ny - self.sh < T and is_outer(nx, T - 5):     # 화면 위로 날아가지 않게
            ny, self.vy = T + self.sh, 0
        vl, vt, vr, vb = self.app.virtual
        if nx < vl + self.sw / 2 or nx > vr - self.sw / 2:
            self.vx = -self.vx * 0.5
            nx = max(vl + self.sw / 2, min(vr - self.sw / 2, nx))
            self.dir = 1 if self.vx > 0 else -1
        if self.vy > 0:
            hit = self.app.find_landing(nx, self.y, ny)
            if hit:
                self.x = nx
                self.land(*hit)
                return
        self.x, self.y = nx, ny
        if self.trick_air:
            self.air_trick()
        else:
            self.set_frame("fall")

    def update_ground(self):
        kind, hwnd = self.ground
        l_nb = l_y = r_nb = r_y = None
        if kind == "win":
            idx = self.app.z_index.get(hwnd)
            rect = window_rect(hwnd) if idx is not None and user32.IsWindow(hwnd) else None
            if rect is None or user32.IsIconic(hwnd) or not user32.IsWindowVisible(hwnd):
                return self.fall()
            l, t, r, b = rect
            self.x += l - self.ground_left       # 창이 움직이면 같이 이동
            self.ground_left = l
            self.y = t
            if not (l <= self.x <= r) or self.app.occluded(idx, self.x, t):
                return self.fall(self.dir * 1.5 if self.act == "walk" else 0)
            left_edge, right_edge = l + 8, r - 8
            _, work = monitor_info(self.x, self.y - 5)
        elif kind in WSIDE:                         # 창 옆면
            idx = self.app.z_index.get(hwnd)
            rect = window_rect(hwnd) if idx is not None and user32.IsWindow(hwnd) else None
            if rect is None or user32.IsIconic(hwnd) or not user32.IsWindowVisible(hwnd):
                return self.fall()
            l, t, r, b = rect
            self.y += t - self.ground_left           # 창이 움직이면 같이 이동
            self.ground_left = t
            self.x = l if kind == "wl" else r
            if self.app.occluded_pt(idx, self.x + (3 if kind == "wl" else -3), self.y):
                return self.fall()                   # 다른 창에 가려지면 떨어짐
            _, work = monitor_info(*self.center())
            if random.random() < 0.0008:
                if random.random() < 0.5:
                    self.say(random.choice(["으앗!", "미끄러워!"]), 40)
                return self.fall()
        elif kind == "floor":
            mon, work = monitor_info(self.x, self.y - 5)
            if work[3] - self.y > self.sh / 2:      # 옆 모니터 바닥이 더 낮으면 뛰어내림
                return self.fall(self.dir * self.spd(), 0)
            self.y = work[3]
            # 옆에 모니터가 이어져 있으면 경계에서 멈추지 않고 건너감
            l_nb, l_y = self.floor_neighbor(mon[0] - 5, mon)
            r_nb, r_y = self.floor_neighbor(mon[2] + 5, mon)
            left_edge = -1e9 if l_nb == "walk" else work[0] + self.corner
            right_edge = 1e9 if r_nb == "walk" else work[2] - self.corner
            self.x = clamp(self.x, left_edge, right_edge)
        else:                                       # 벽 / 천장
            _, work = monitor_info(*self.center())
            L, T, R, B = work
            if kind == "lwall":
                self.x, self.y = L, clamp(self.y, T + self.corner, B - self.corner)
            elif kind == "rwall":
                self.x, self.y = R, clamp(self.y, T + self.corner, B - self.corner)
            else:
                self.ceil_cross = (self.ceil_neighbor(L - 5, T), self.ceil_neighbor(R + 5, T))
                lo = -1e9 if self.ceil_cross[0] else L + self.corner
                hi = 1e9 if self.ceil_cross[1] else R - self.corner
                self.x, self.y = clamp(self.x, lo, hi), T
            if random.random() < (0.0012 if kind == "ceil" else 0.0008):
                if random.random() < 0.5:
                    self.say(random.choice(["으앗!", "손 미끄러졌다!", "에잇!"]), 40)
                return self.fall()

        if self.battle:                     # 전투 중엔 위치·그림을 전투가 맡음
            return
        if self.chase:
            self.chase_update()
            if self.state != "ground":
                return
        elif self.called:
            self.call_update()
            if self.state != "ground":
                return
        elif self.ball:
            self.ball_update()

        self.act_ticks -= 1
        if self.act_ticks <= 0:
            self.choose()

        if self.act == "walk":
            if kind in CLIMB:
                self.climb_step(kind, work)
            elif kind in WSIDE:
                self.side_step(kind, hwnd, rect, work)
            else:
                nx = self.x + self.dir * self.spd()
                side_hit = self.climber and self.app.find_side(
                    self.x, self.y, nx, self.dir, hwnd if kind == "win" else None, self)
                if side_hit:                         # 앞에 창 옆면 -> 올라타기
                    h, sx, (l, t, r, b), sy = side_hit
                    self.attach("wl" if self.dir > 0 else "wr", sx, sy, h, t)
                elif nx < left_edge or nx > right_edge:
                    side = "lwall" if nx < left_edge else "rwall"
                    nb, nb_y = (l_nb, l_y) if side == "lwall" else (r_nb, r_y)
                    if kind == "win" and self.climber and self.can_descend(hwnd, rect, side):
                        # 창 윗면 끝에서 옆면으로 내려가기 (dir 그대로 = 아래로)
                        l, t, r, b = rect
                        self.attach("wr" if side == "rwall" else "wl",
                                    r if side == "rwall" else l, t + self.corner, hwnd, t)
                    elif kind == "win" and self.brave:
                        self.x = nx                   # 가장자리에서 뛰어내림
                    elif kind == "floor" and nb == "jump" and nb_y is not None:
                        # 옆 모니터 바닥이 더 높으면 폴짝 점프해서 올라감
                        h = max(24.0, self.y - nb_y + 28.0)
                        vy = -min(18.0, (2 * GRAVITY * h) ** 0.5)
                        vx = self.dir * max(self.spd(), 4.5)
                        return self.fall(vx, vy)
                    elif (kind == "floor" and self.climber and is_outer(
                            work[0] - 5 if side == "lwall" else work[2] + 5, self.y - 30)):
                        # 화면 모서리에서 벽으로 올라타기 (dir 그대로 = 위로)
                        self.attach(side, work[0] if side == "lwall" else work[2],
                                    work[3] - self.corner)
                    elif self.called or self.chase or self.ball:
                        # 목표를 쫓다 경계에 막혔을 때 매 틱 제자리에서 방향 뒤집기 방지
                        if self.called:
                            self.called = None
                            self.act, self.act_ticks = "idle", 40
                    else:
                        self.dir *= -1
                else:
                    self.x = nx
            fast = self.chase or self.ball
            self.set_frame("walk1" if (self.t // (3 if fast else 6)) % 2 else "walk2")
            self.ambient_fx("walk")
        elif self.act == "sig" and kind in ("floor", "win"):
            self.sig_step(left_edge, right_edge)
        elif self.act == "sig":                           # 특기가 끊겼으면 정리
            self.end_sig()
        elif self.act == "siggo":
            if not self.start_sig():
                self.act, self.act_ticks = "idle", 30
        elif self.act == "sleep":
            self.set_frame("sleep",)
        elif self.act == "jump":
            self.act = "idle"
            self.set_frame("idle")
            self.jump()
        elif self.act == "happy":
            self.set_frame("happy")
        elif self.act == "trick" and kind in ("floor", "win") and self.trick_kind:
            self.ground_trick(left_edge, right_edge)
        elif self.act == "trick":                         # 곡예가 끊겼으면 정리
            self.trick_kind = None
            self.act, self.act_ticks = "idle", 30
        elif self.act == "trickgo":
            if not self.start_trick():
                self.act, self.act_ticks = "idle", 30
        elif self.act == "dizzy":                         # 실패: 거꾸로 처박혔다가 일어남
            if self.act_ticks > 30:
                self.show_rot("blink", ROT_STEPS // 2)
            else:
                self.set_frame("blink")
                if self.act_ticks == 30:
                    self.say(random.choice(["괜찮아!", "다시 해볼래!", "히잉..."]), 40)
        else:
            self.set_frame("blink" if self.t % 90 < 5 else "idle")
            self.ambient_fx("idle")
            if self.app.quiet():                          # 집중 중엔 혼잣말 안 함
                pass
            elif is_night() and random.random() < 0.002:
                self.say(random.choice(["늦었어요, 이제 자요~", "하암~ 졸려", "밤이 깊었네..."]))
            elif random.random() < 0.002:
                self.say(random.choice(self.lines))
        self.meet_friends()

    def floor_neighbor(self, x, cur_mon=None):
        """x 쪽에 이어진 모니터의 바닥 상태 ('walk', 'jump', 또는 None).
        옆 모니터 바닥이 살짝 높아도 점프해서 건너갈 수 있게 함."""
        for py in (self.y - 30, self.y - self.sh, self.y - self.sh * 2):
            m = monitor_at(x, py)
            if m is not None and (cur_mon is None or m[0] != cur_mon):
                ny = m[1][3]
                if ny >= self.y - self.sh / 2:
                    return "walk", ny
                if ny >= self.y - 220:
                    return "jump", ny
                return None, None
        return None, None

    def ceil_neighbor(self, x, top):
        """x 쪽 모니터의 천장 높이가 같으면 천장을 타고 건너갈 수 있음."""
        m = monitor_at(x, top + 40)
        return m is not None and abs(m[1][1] - top) <= 4

    def can_descend(self, hwnd, rect, side):
        l, t, r, b = rect
        if b - t < self.corner * 3:
            return False
        idx = self.app.z_index.get(hwnd)
        sx = r - 3 if side == "rwall" else l + 3
        return idx is not None and not self.app.occluded_pt(idx, sx, t + self.corner)

    def side_step(self, kind, hwnd, rect, work):
        """창 옆면 오르내리기. 위에 닿으면 제목 표시줄 위로, 아래 끝이면 바닥/낙하."""
        l, t, r, b = rect
        vy = VEC[ORIENT_OF[kind]][1]
        ny = self.y + vy * self.dir * self.spd() * 0.75
        if ny < t + self.corner:                          # 꼭대기 -> 창 윗면
            mon, _ = monitor_info(self.x, t + 1)
            idx = self.app.z_index.get(hwnd)
            tx = l + self.corner if kind == "wl" else r - self.corner
            if t >= mon[1] + self.sh and idx is not None and not self.app.occluded(idx, tx, t):
                self.attach("win", tx, t, hwnd, l)
            else:
                self.dir *= -1                       # 위가 막혀 있으면 다시 내려감
        elif ny > min(b, work[3]) - self.corner:          # 아래 끝
            if b >= work[3] - self.corner:
                self.attach("floor", l - self.corner if kind == "wl" else r + self.corner, work[3])
            else:
                self.fall()                          # 창 아래는 허공 -> 뛰어내림
        else:
            self.y = ny

    def climb_step(self, kind, work):
        """벽/천장 이동. 끝에 닿으면 모서리를 돌아 다음 면으로."""
        L, T, R, B = work
        vx, vy = VEC[kind]
        sp = self.spd() * 0.75
        nx, ny = self.x + vx * self.dir * sp, self.y + vy * self.dir * sp
        if kind == "lwall":
            if ny < T + self.corner:
                self.attach("ceil", L + self.corner, T)
            elif ny > B - self.corner:
                self.attach("floor", L + self.corner, B)
            else:
                self.y = ny
        elif kind == "rwall":
            if ny < T + self.corner:
                self.attach("ceil", R - self.corner, T)
            elif ny > B - self.corner:
                self.attach("floor", R - self.corner, B)
            else:
                self.y = ny
        else:  # ceil
            if nx < L + self.corner or nx > R - self.corner:
                side = "lwall" if nx < L + self.corner else "rwall"
                wx = L if side == "lwall" else R
                if self.ceil_cross[0 if side == "lwall" else 1]:
                    self.x = nx                     # 옆 모니터 천장으로 건너감
                elif is_outer(wx + (-5 if side == "lwall" else 5), T + 40):
                    self.attach(side, wx, T + self.corner)
                else:
                    self.dir *= -1                  # 옆에 모니터가 더 있으면 돌아섬
            else:
                self.x = nx

    # ----- 곡예
    TRICK_NAMES = {"flip": "공중제비!", "backflip": "뒤로 공중제비!", "double": "공중 2회전!",
                   "spin": "빙글빙글~", "handstand": "물구나무서기!", "cartwheel": "옆돌기!"}

    def show_rot(self, frame, step):
        """frame을 step*22.5도 시계 방향으로 돌린 그림을 스프라이트 중심에 표시."""
        key = (frame, self.dir, step % ROT_STEPS)
        img = self.rot_cache.get(key)
        if img is None:
            src = self.pils[(frame, self.dir)]
            angle = -key[2] * 360 / ROT_STEPS
            if "image" in SPECIES[self.species]:      # 그림 캐릭터는 부드럽게
                pil = smooth_rotate(src, angle)
            else:                                      # 도트는 도트답게
                pil = src.rotate(angle, resample=Image.NEAREST, expand=True)
            img = self.rot_cache[key] = ImageTk.PhotoImage(pil, master=self.canvas)
        if self.shown != ("rot",) + key:
            if self.shown[0] != "rot":
                self.canvas.coords(self.sprite, self.cw / 2, self.ch - self.sh / 2)
                self.canvas.itemconfigure(self.sprite, anchor="center")
            self.canvas.itemconfigure(self.sprite, image=img)
            self.shown = ("rot",) + key

    def start_trick(self, kind=None):
        if (self.state != "ground" or self.orient() != "floor" or self.chase
                or self.act in ("sleep", "trick", "dizzy", "battle") or self.battle):
            return False
        kind = kind or random.choice(["flip", "flip", "backflip", "double",
                                      "spin", "handstand", "cartwheel"])
        self.trick_kind, self.trick_t = kind, 0
        self.say(self.TRICK_NAMES[kind], 45)
        self.act, self.act_ticks = "trick", 10**6
        if kind in ("flip", "backflip", "double"):
            vy = -17.0 if kind == "double" else -13.0
            sign = -1 if kind == "backflip" else 1        # 앞으로 / 뒤로 돌기
            self.trick_air = {"spins": 2 if kind == "double" else 1,
                              "T": 2 * abs(vy) / GRAVITY, "sign": sign}
            self.fall(self.dir * 1.5 * sign, vy)
        return True

    def air_trick(self):
        """공중제비: 체공 시간 동안 정해진 바퀴 수만큼 회전."""
        ta = self.trick_air
        self.trick_t += 1
        prog = min(1.0, self.trick_t / ta["T"])
        step = round(ROT_STEPS * ta["spins"] * prog) * ta["sign"] * self.dir
        self.show_rot("happy", step)

    def ground_trick(self, left_edge, right_edge):
        self.trick_t += 1
        t, k = self.trick_t, self.trick_kind
        if k == "spin":                                   # 제자리 빙글빙글
            if t % 4 == 0:
                self.dir *= -1
            self.set_frame("happy")
            if t >= 48:
                self.finish_trick(True)
        elif k == "handstand":                            # 물구나무 -> 버티기 -> 복귀
            half = ROT_STEPS // 2
            if t <= 8:
                step = round(half * t / 8)
            elif t <= 80:
                step = half + {1: 1, 3: -1}.get((t // 10) % 4, 0)   # 휘청휘청
            else:
                step = half + round(half * min(1, (t - 80) / 8))
            self.show_rot("idle", step * self.dir)
            if t >= 88:
                self.finish_trick(True)
        elif k == "cartwheel":                            # 앞으로 구르며 옆돌기
            self.show_rot("happy", round(ROT_STEPS * t / 32) * self.dir)
            nx = self.x + self.dir * 3.5
            if left_edge <= nx <= right_edge:
                self.x = nx
            if t >= 32:
                self.finish_trick(True)
        else:
            self.finish_trick(True)

    def finish_trick(self, success):
        self.trick_kind, self.trick_air = None, None
        self.shown = ("", "", "")                         # 다음 set_frame에서 원래 그림으로
        self.gain_exp(EXP["trick"] if success else EXP["trick_fail"])
        if success:
            self.act, self.act_ticks = "happy", 45
            self.set_frame("happy")
            self.say(random.choice(["짠!", "어때?", "10점 만점!", "완벽해!", "박수~!"]), 55)
            self.cheer()
        else:
            self.act, self.act_ticks = "dizzy", 60
            self.say(random.choice(["아야... 실패!", "으앗 머리 박았다", "어지러워~"]), 45)

    def cheer(self):
        """근처에서 보던 친구들이 박수."""
        sc = self.center()
        for o in self.app.pets:
            if (o is self or o.state != "ground" or o.orient() != "floor" or o.chase
                    or o.act not in ("idle", "walk", "happy")):
                continue
            oc = o.center()
            if abs(oc[0] - sc[0]) < 450 and abs(oc[1] - sc[1]) < 150:
                o.dir = 1 if sc[0] > oc[0] else -1
                o.act, o.act_ticks = "happy", 45
                o.say(random.choice(["짝짝짝!", "멋지다!", "우와~", "브라보!"]), 45)

    # ----- 특기 (캐릭터마다 다른 동작 + 효과)
    SIG_TICKS = {"dash": 40, "hop": 45, "spin": 32, "roll": 36, "shake": 36, "wiggle": 40,
                 "pulse": 40, "boing": 36, "float": 70, "bow": 40, "stretch": 40}

    def start_sig(self):
        if (self.state != "ground" or self.orient() != "floor" or self.chase or self.battle
                or self.act in ("sleep", "trick", "dizzy", "battle", "sig")):
            return False
        self.act, self.act_ticks, self.sig_t = "sig", 10**6, 0
        if not self.bubble and random.random() < 0.6:
            self.say(self.hello, 40)
        return True

    def end_sig(self):
        self.shown = ("", "", "")                         # 다음 set_frame 에서 원래 그림·위치로
        self.act, self.act_ticks = "happy", 20
        self.set_frame("happy")
        self.gain_exp(EXP["greet"])

    def sig_step(self, left_edge, right_edge):
        """특기 한 틱: 그림을 늘이고·돌리고·띄우고, 효과를 뿌림."""
        self.sig_t += 1
        t, m, h = self.sig_t, self.move, self.sh
        total = self.SIG_TICKS.get(m, 40)
        fwd = -self.dir                                   # 앞으로 숙이는 회전 방향
        sx = sy = 1.0
        ang = lift = dx = 0.0
        every = 4                                         # 효과를 몇 틱마다 뿌릴지
        if m == "dash":                                   # 움찔 -> 돌진 -> 끼익
            if t < 7:
                sx, sy, ang = 1.05, 0.95, -4 * fwd
            elif t < 28:
                ang = 7 * fwd
                nx = self.x + self.dir * 7
                if left_edge <= nx <= right_edge:
                    self.x = nx
                every = 2
            else:
                ang = -5 * fwd * (total - t) / (total - 28)
        elif m == "hop":                                  # 제자리 콩콩콩
            p = t % 15
            lift = math.sin(math.pi * p / 15) * h * 0.35
            if p < 2:
                sx, sy = 1.1, 0.88
            every = 15
        elif m == "spin":
            self.show_rot("happy", round(ROT_STEPS * t / total) * self.dir)
        elif m == "roll":                                 # 앞으로 데굴데굴
            self.show_rot("happy", round(ROT_STEPS * t / 18) * self.dir)
            nx = self.x + self.dir * 3.5
            if left_edge <= nx <= right_edge:
                self.x = nx
        elif m == "shake":                                # 부르르
            dx = 2 if t % 4 < 2 else -2
            ang = 2 if t % 4 < 2 else -2
            every = 3
        elif m == "wiggle":                               # 좌우로 흔들흔들 춤
            ang = 12 * math.sin(t * math.pi / 5)
            lift = abs(math.sin(t * math.pi / 5)) * h * 0.06
            every = 5
        elif m == "pulse":                                # 두근두근 커졌다 작아짐 (2번)
            sx = sy = 1 + 0.15 * abs(math.sin(t * math.pi / 20))
            every = 6
        elif m == "boing":                                # 띠용~ 용수철
            k = 0.24 * math.sin(t * math.pi / 6) * math.exp(-t / 16)
            sy, sx = 1 + k, 1 - k * 0.5
            every = 6
        elif m == "float":                                # 둥실 떠올랐다 내려옴
            lift = math.sin(math.pi * t / total) * h * 0.5
            ang = 6 * math.sin(t * math.pi / 12)
            every = 6
        elif m == "bow":                                  # 꾸벅 꾸벅
            ang = 18 * math.sin(math.pi * t / 20) ** 2 * fwd
            every = 10
        elif m == "stretch":                              # 쭈욱 늘어났다 돌아옴
            k = math.sin(math.pi * t / total)
            sy, sx = 1 + 0.3 * k, 1 - 0.08 * k
            every = 6
        if m not in ("spin", "roll"):
            self.show_xform(sx, sy, ang, lift, dx)
        if t % every == 1 or every == 1:
            self.spawn_fx(self.fx_kind, lift=lift)
        if t >= total:
            self.end_sig()

    def show_xform(self, sx, sy, ang, lift=0.0, dx=0.0):
        """원래 그림을 늘이고(sx, sy) 돌려서(ang, 반시계 +) 바닥에서 lift 만큼 띄워 표시."""
        key = (self.dir, round(sx * 50), round(sy * 50), round(ang / 2))
        img = self.xf_cache.get(key)
        if img is None:
            src = self.pils[("base", self.dir)]
            pic = "image" in SPECIES[self.species]
            w, h = src.size
            if key[1] != 50 or key[2] != 50:
                size = (max(1, round(w * key[1] / 50)), max(1, round(h * key[2] / 50)))
                src = hard_alpha(src.resize(size, Image.LANCZOS)) if pic else src.resize(size)
            if key[3]:
                src = (smooth_rotate(src, key[3] * 2) if pic
                       else src.rotate(key[3] * 2, resample=Image.NEAREST, expand=True))
            img = self.xf_cache[key] = ImageTk.PhotoImage(src, master=self.canvas)
        self.canvas.coords(self.sprite, self.cw / 2 + dx, self.ch - self.base_lift - lift)
        self.canvas.itemconfigure(self.sprite, image=img, anchor="s")
        self.shown = ("x", self.dir, "xf", key)

    def ambient_fx(self, when):
        """걷거나 서 있을 때 가끔 나오는 효과 (자동차 매연, 커피 김 등)."""
        rate = self.AMBIENT.get(self.fx_kind)
        if (not rate or rate[0] != when or self.orient() != "floor" or self.t % rate[1]
                or random.random() > rate[2]):
            return
        self.spawn_fx(self.fx_kind, small=True)

    # 효과: (걸을 때 walk / 서 있을 때 idle, 몇 틱마다, 확률)
    AMBIENT = {"smoke": ("walk", 12, 0.6), "dust": ("walk", 10, 0.3), "fire": ("walk", 6, 0.3),
               "steam": ("idle", 30, 0.5), "bubbles": ("idle", 25, 0.4), "notes": ("idle", 40, 0.3),
               "stars": ("idle", 30, 0.35), "sparkle": ("idle", 30, 0.25), "rain": ("idle", 8, 0.5),
               "leaves": ("idle", 50, 0.3), "petals": ("idle", 50, 0.3), "flakes": ("idle", 45, 0.3)}

    def spawn_fx(self, kind, lift=0.0, small=False):
        """효과 조각 뿌리기 (캔버스 좌표, 바닥에 선 그림 기준)."""
        if len(self.fx) > 28 or self.orient() != "floor":
            return
        imgs = self.app.fx_imgs
        cw, ch, sw, sh, d = self.cw / 2, self.ch - self.base_lift - lift, self.sw, self.sh, self.dir
        top, n = ch - sh + self.base_lift, (1 if small else random.randint(1, 2))
        R = random.uniform
        parts = []        # (그림, x, y, vx, vy, 수명, 중력, 흔들림, 깜빡임)
        for _ in range(n):
            if kind == "smoke":
                parts.append((imgs["smoke"][0], cw - d * sw * 0.48, ch - sh * 0.18, -d * R(0.5, 1.2),
                              -R(0.3, 0.8), 26, 0, 0, False))
            elif kind == "dust":
                s = random.choice((-1, 1))
                parts.append((imgs["dust"][0], cw + s * sw * R(0.2, 0.4), ch - 4, s * R(0.4, 1.1),
                              -R(0.2, 0.6), 18, 0, 0, False))
            elif kind == "fire":
                parts.append((imgs["flame"][0], cw - d * sw * 0.5, ch - sh * R(0.15, 0.35),
                              -d * R(1.5, 2.6), R(-0.3, 0.3), 10, 0, 0, False))
            elif kind == "steam":
                parts.append((imgs["steam"][0], cw + R(-0.2, 0.2) * sw, top + 4, R(-0.3, 0.3),
                              -R(0.6, 1.0), 34, 0, 0.5, False))
            elif kind == "notes":
                parts.append((random.choice(imgs["note"]), cw + d * sw * R(0.2, 0.45), top + 10,
                              R(-0.4, 0.4), -1.0, 40, 0, 0.6, False))
            elif kind in ("sparkle", "stars", "zap"):
                img = {"sparkle": random.choice(imgs["spark"]), "stars": imgs["star"][0],
                       "zap": imgs["bolt"][0]}[kind]
                parts.append((img, cw + R(-0.6, 0.6) * sw, top + R(-0.1, 0.7) * sh, 0,
                              -0.3 if kind == "stars" else 0, 8 if kind == "zap" else 18, 0, 0, True))
            elif kind == "bubbles":
                parts.append((imgs["bubble"][0], cw + R(-0.4, 0.4) * sw, ch - sh * R(0.2, 0.6), 0,
                              -R(0.7, 1.1), 40, 0, 0.6, False))
            elif kind == "drops":
                parts.append((imgs["drop"][0], cw + R(-0.25, 0.25) * sw, ch - sh * 0.6, R(-0.4, 0.4),
                              0.4, 20, 0.15, 0, False))
            elif kind == "rain":
                parts.append((imgs["drop"][0], cw + R(-0.35, 0.35) * sw, ch - sh * 0.35, 0, 1.5,
                              12, 0.2, 0, False))
            elif kind in ("leaves", "petals", "flakes"):
                img = random.choice(imgs[{"leaves": "leaf", "petals": "petal", "flakes": "flake"}[kind]])
                parts.append((img, cw + R(-0.55, 0.55) * sw, top - 6, R(-0.5, 0.5), 0.6, 45, 0, 0.8,
                              False))
            elif kind == "confetti":
                parts.append((random.choice(imgs["confetti"]), cw + R(-0.2, 0.2) * sw, top + 6,
                              R(-2.2, 2.2), -R(2.0, 3.5), 40, 0.22, 0, False))
            elif kind == "hearts":
                parts.append((imgs["heart"][0], cw + R(-0.4, 0.4) * sw, top + 4, R(-0.3, 0.3), -1.2,
                              36, 0, 0.5, False))
            elif kind == "siren":                         # 빨강·파랑 경광등 번갈아
                red, blue = imgs["siren"]
                a, b = (red, blue) if (self.t // 6) % 2 else (blue, red)
                parts.append((a, cw - sw * 0.18, top - 4, 0, 0, 6, 0, 0, False))
                parts.append((b, cw + sw * 0.18, top - 4, 0, 0, 6, 0, 0, False))
                break
        for img, x, y, vx, vy, life, g, sway, blink in parts:
            item = self.canvas.create_image(x, y, image=img)
            self.fx.append([item, x, y, vx, vy, life, g, sway, blink, random.uniform(0, 6)])

    def update_fx(self):
        for p in self.fx[:]:
            item, x, y, vx, vy, life, g, sway, blink, ph = p
            life -= 1
            if life <= 0:
                self.canvas.delete(item)
                self.fx.remove(p)
                continue
            vy += g
            x += vx + (math.sin(life / 4 + ph) * sway if sway else 0)
            y += vy
            p[1], p[2], p[4], p[5] = x, y, vy, life
            self.canvas.coords(item, x, y)
            if blink:
                self.canvas.itemconfigure(item, state="hidden" if life % 4 < 2 else "normal")

    def clear_fx(self):
        for p in self.fx:
            self.canvas.delete(p[0])
        self.fx = []

    def add_hearts(self):
        half = min(self.cw / 2 - 10, self.bubble_w / 2 + 12) if self.bubble else 40
        for dx, delay in ((-half, 0), (half, 8), (-half + 8, 16)):   # 말풍선 양옆으로
            item = self.canvas.create_image(self.cw / 2 + dx, self.ch - self.sh + 6, anchor="s",
                                            image=self.app.heart_img,
                                            state="hidden" if delay else "normal")
            self.hearts.append([item, 36 + delay, delay])

    def update_hearts(self):
        for h in self.hearts[:]:
            item, ticks, delay = h
            if delay > 0:
                h[2] -= 1
                if h[2] == 0:
                    self.canvas.itemconfigure(item, state="normal")
                continue
            self.canvas.move(item, 0, -1.5)
            h[1] -= 1
            if h[1] <= delay:
                self.canvas.delete(item)
                self.hearts.remove(h)

    # ----- 공놀이
    def start_ball(self, ball):
        if self.act == "sleep":
            self.clear_bubble()
        self.ball, self.ball_ticks = ball, random.randint(300, 700)
        self.act, self.act_ticks = "walk", 10**6
        self.climber, self.brave = True, False
        if random.random() < 0.6:
            self.say(random.choice(["공이다!", "내 공이야!", "같이 놀자!"]), 40)

    def stop_ball(self):
        self.ball = None
        if self.act == "walk":
            self.act, self.act_ticks = "idle", random.randint(20, 50)

    def ball_update(self):
        b = self.ball
        self.ball_ticks -= 1
        if b not in self.app.balls or b.hidden or self.ball_ticks <= 0:
            return self.stop_ball()
        if self.act in ("idle", "jump"):        # 잠깐 멈췄으면 다시 공 쫓기
            self.act, self.act_ticks = "walk", 10**6
        elif self.act != "walk":                # 곡예·잠 등 다른 일을 시작했으면 그만
            if self.act != "happy":
                self.ball = None
            return
        if self.kick_cool > 0:
            self.kick_cool -= 1
        sc = self.center()
        vx, vy = VEC[self.orient()]
        proj = (b.x - sc[0]) * vx + (b.y - sc[1]) * vy
        if abs(proj) > 6:
            self.dir = 1 if proj > 0 else -1
        dx, dy = b.x - sc[0], b.y - sc[1]
        dist = (dx * dx + dy * dy) ** 0.5
        if dist < self.sw / 2 + BALL_R + 4 and self.kick_cool == 0 and b.state != "drag":
            n = dist or 1
            power = random.uniform(5, 9)
            b.kick(dx / n * power + self.dir * 2, min(-3.0, dy / n * power - random.uniform(3, 7)))
            self.kick_cool = 25
            self.gain_exp(3)
            if random.random() < 0.35:
                self.say(random.choice(["뻥!", "슛~!", "받아라!"]), 30)

    # ----- 술래잡기
    def spd(self):
        if self.chase_role == "it" and self.chase:     # 느린 동물도 결국 따라잡게
            return max(self.speed, self.chase.speed) * 1.8
        if self.chase_role == "run":
            return self.speed * 1.3
        if self.ball:
            return self.speed * 1.7
        return self.speed * (1.8 if self.called else 1.0)      # 불려 가는 중이면 서둘러

    def start_chase(self, other, role, game):
        self.chase, self.chase_role, self.game = other, role, game
        self.chase_wait = 30 if role == "it" else 0     # 술래는 잠깐 세고 출발
        if self.act == "sleep":
            self.clear_bubble()
        self.act, self.act_ticks = ("idle" if self.chase_wait else "walk"), 10**6
        self.climber, self.brave = True, False          # 벽/창도 타고 도망·추격
        self.say("잡아라~!" if role == "it" else random.choice(["으악 도망가!", "못 잡지롱~"]), 45)

    def end_chase(self, msg=None):
        self.chase = self.chase_role = self.game = None
        self.act, self.act_ticks = "happy", 50
        if msg:
            self.say(msg, 70)
            self.gain_exp(EXP["game"])

    def chase_update(self):
        o, game = self.chase, self.game
        if o not in self.app.pets or o.chase is not self:
            return self.end_chase()
        if self.chase_role == "it":
            game["ticks"] -= 1
            if game["ticks"] <= 0:
                o.end_chase(random.choice(["헥헥... 재밌었다!", "휴~ 살았다"]))
                return self.end_chase(random.choice(["헥헥... 힘들어", "다음에 잡을 거야!"]))
        if self.chase_wait > 0:                         # 제자리에서 열 세기
            self.chase_wait -= 1
            self.act = "idle"
            return
        self.act, self.act_ticks = "walk", 10**6
        # 상대 쪽(도망이면 반대쪽)으로 방향 잡기: 지금 면의 이동축에 투영
        sc, oc = self.center(), o.center()
        vx, vy = VEC[self.orient()]
        proj = (oc[0] - sc[0]) * vx + (oc[1] - sc[1]) * vy
        if abs(proj) > 8:
            toward = 1 if proj > 0 else -1
            self.dir = toward if self.chase_role == "it" else -toward
        dist = abs(oc[0] - sc[0]) + abs(oc[1] - sc[1])
        if self.chase_role == "it" and dist < self.sw * 0.8 and o.state != "drag":
            self.tag(o, game)

    def tag(self, o, game):
        self.gain_exp(EXP["tag"])
        game["tags"] -= 1
        if game["tags"] <= 0:
            o.end_chase(random.choice(["으앙 잡혔다!", "다음엔 안 질 거야!"]))
            return self.end_chase(random.choice(["잡았다! 내가 이겼다!", "에헴, 잡았다!"]))
        self.say("잡았다!", 40)
        self.chase_role, o.chase_role = "run", "it"
        o.chase_wait = 45                               # 새 술래는 잠깐 멈췄다 출발
        o.say(random.choice(["앗! 이번엔 내가 술래!", "으앙~ 거기 서!"]), 45)
        self.dir = -self.dir

    def meet_friends(self):
        """같은 면에서 친구와 마주치면 인사."""
        if self.greet_cool > 0:
            self.greet_cool -= 1
            return
        busy = ("sleep", "trick", "trickgo", "dizzy", "battle")
        if self.act in busy or self.chase or self.ball or self.called or self.app.quiet():
            return
        sc = self.center()
        for o in self.app.pets:
            if (o is self or o.state != "ground" or o.ground != self.ground
                    or o.act in busy or o.chase or o.ball or o.called):
                continue
            oc = o.center()
            if abs(oc[0] - sc[0]) + abs(oc[1] - sc[1]) < self.sw * 0.9:
                # 가끔은 인사 대신 한판 승부
                if random.random() < 0.45 and self.app.can_battle(self, o):
                    self.app.start_battle(self, o)
                    return
                self.greet_cool = o.greet_cool = random.randint(250, 500)
                for p, q in ((self, o), (o, self)):
                    pc, qc = p.center(), q.center()
                    vx, vy = VEC[p.orient()]
                    p.dir = 1 if (qc[0] - pc[0]) * vx + (qc[1] - pc[1]) * vy > 0 else -1
                    p.act, p.act_ticks = "happy", 45
                    p.gain_exp(EXP["greet"])
                    p.say(p.hello, 45)
                return

    # ----- 마우스
    def on_press(self, e):
        self.visit = None                                   # 구경 중에 집어 들면 그만
        self.press_bubble = self.on_bubble(e.x, e.y)      # 말풍선을 눌렀나 (뗄 때 대화 창)
        self.pressed = True
        self.prev_state = self.state
        self.press = (e.x_root, e.y_root)
        self.off = (self.x - e.x_root, self.y - e.y_root)
        self.moved = False
        self.drag_v = [0.0, 0.0]
        self.state = "drag"

    def on_drag(self, e):
        if not getattr(self, "pressed", False):     # 다른 곳에서 누른 채 들어온 경우
            return
        if not self.moved and abs(e.x_root - self.press[0]) + abs(e.y_root - self.press[1]) < 6:
            return
        if not self.moved:
            self.moved = True
            self.ball = self.called = None
            if self.battle:                               # 싸우다 들어 올리면 전투 중단
                self.battle.cancel("앗, 어디 가!")
            if self.trick_kind or self.trick_air or self.act in ("trick", "dizzy"):
                self.trick_kind = self.trick_air = None
                self.act = "idle"
            if self.orient() != "floor":          # 벽에서 떼어내면 똑바로
                cx, cy = self.center()
                self.x, self.y = cx, cy + self.sh / 2
                self.off = (self.x - self.press[0], self.y - self.press[1])
            self.ground = None
            self.say(random.choice(["으앗!", "놔줘~", "높다!"]), 40)
            if self.act == "sleep":
                self.act = "idle"
        nx, ny = e.x_root + self.off[0], e.y_root + self.off[1]
        self.drag_v = [0.6 * self.drag_v[0] + 0.4 * (nx - self.x),
                       0.6 * self.drag_v[1] + 0.4 * (ny - self.y)]
        if abs(nx - self.x) > 1:
            self.dir = 1 if nx > self.x else -1
        self.x, self.y = nx, ny
        self.place()

    def on_release(self, e):
        if not getattr(self, "pressed", False):     # 누른 기록 없이 뗀 경우는 무시
            return
        self.pressed = False
        if self.moved:
            vx = max(-18, min(18, self.drag_v[0]))
            vy = max(-20, min(20, self.drag_v[1]))
            self.fall(vx, vy)
            self.sticky = random.random() < 0.8     # 벽에 던지면 대부분 달라붙음
            return
        self.state = self.prev_state
        hint = getattr(self, "bubble_hint", None) if getattr(self, "press_bubble", False) else None
        if self.act == "sleep":
            self.away_sleep = False
            self.act, self.act_ticks = "idle", 60
            self.say("깜짝이야!", 50)
        self.app.open_chat(self, hint=hint)             # 클릭(펫·말풍선) = 대화 창

    def on_menu(self, e, force=False):
        """오른쪽 클릭 메뉴: 맨 위에 이 친구가 맡은 일 바로가기, 그다음 이 친구 설정, 나머지는 묶어서.
        실행 담당은 오른쪽 클릭하면 기본 프로그램을 바로 켬 (Shift+오른쪽 클릭·이름표 오른쪽 클릭은 메뉴)."""
        app = self.app
        self.hover_stop()
        shift = bool(getattr(e, "state", 0) & 0x1)
        if self.role == "run" and not force and not shift and app.settings.get("run_rclick_default", True):
            it = app.programs.default()
            if it:
                why = app.run_program(it, tell=True)
                if not why and not getattr(app, "run_tip_shown", False):
                    app.run_tip_shown = True
                    self.say(f"{it['name']} 실행! (메뉴는 Shift+오른쪽 클릭)", 120)
                return
        m = tk.Menu(self.win, tearoff=0)
        icon = ROLE_LOOK.get(self.role, ("", ""))[0]
        m.add_command(label=self.status_text(), state="disabled")
        m.add_command(label=f"{icon} {app.role_label(self)}".strip() + (f" — {bot.ROLES[self.role][1]}" if self.role in bot.ROLES
                      else " — 무엇이든 받아 담당을 불러요" if self.role == bot.SUPER else ""), state="disabled")
        m.add_separator()
        chat_hk = f"  ({app.hotkey_label('chat')})" if self.role == bot.SUPER and hasattr(app, "hotkey_label") and app.hotkey_label("chat") else ""
        m.add_command(label="💬 대화하기" + chat_hk, command=lambda: app.open_chat(self))
        lnch_hk = f"  ({app.hotkey_label('launcher')})" if hasattr(app, "hotkey_label") and app.hotkey_label("launcher") else ""
        m.add_command(label="⚡ 빠른 실행 · 명령 팔레트..." + lnch_hk, command=lambda: app.open_window("launcher"))
        self.role_menu(m)
        m.add_separator()
        # ----- 이 친구
        m.add_command(label="이름 붙이기...", command=self.ask_nick)
        m.add_command(label="정보 보기...", command=lambda: app.open_pet_info(self))
        frozen = tk.BooleanVar(m, value=self.frozen)
        stay = tk.BooleanVar(m, value=self.stay)
        m.add_checkbutton(label="이 친구만 멈추기 (얼음)", variable=frozen, command=lambda: self.set_frozen(frozen.get()))
        m.add_checkbutton(label="여기 머무르기 (돌아다니지 않기)", variable=stay, command=lambda: self.set_stay(stay.get()))
        mons = sorted(set(all_monitors()))
        if len(mons) > 1:
            here = monitor_at(*self.center())
            here = tuple(here[0]) if here else None
            mm = tk.Menu(m, tearoff=0)
            for i, mon in enumerate(mons, 1):
                mark = "✓ " if here == mon else "    "
                mm.add_command(label=f"{mark}{i}번 모니터 ({mon[2] - mon[0]}×{mon[3] - mon[1]})",
                               command=lambda mon=mon: self.send_to_monitor(mon))
            m.add_cascade(label="다른 모니터로 보내기", menu=mm)
        roles = tk.Menu(m, tearoff=0)
        for r in (bot.SUPER, *bot.ROLES):
            mark = "✓ " if self.role == r else "    "
            roles.add_command(label=mark + ROLE_LOOK.get(r, ("", ""))[0] + " " + app.role_name(r),
                              command=lambda r=r: app.give_role(self, r))
        m.add_cascade(label="맡은 일 바꾸기", menu=roles)
        m.add_separator()
        # ----- 놀기
        play = tk.Menu(m, tearoff=0)
        play.add_command(label="점프!", command=self.jump)
        play.add_command(label="곡예 보여줘!", command=self.show_off)
        play.add_command(label="특기 보여줘!", command=self.show_sig)
        play.add_command(label="잠자기", command=self.go_sleep)
        play.add_command(label="말 걸기", command=lambda: self.say(random.choice(self.lines)))
        play.add_command(label="술래잡기 하자!", command=lambda: app.start_chase(self))
        play.add_command(label="한판 붙자!", command=lambda: app.start_battle_any(self))
        m.add_cascade(label="놀기", menu=play)
        # ----- 더 보기 (다른 담당의 일도 바로)
        more = tk.Menu(m, tearoff=0)
        if app.pomo_phase is None:
            more.add_command(label=f"뽀모도로 시작 ({app.settings['pomo_focus']}분 집중)",
                             command=lambda: app.pomo_start(self))
        else:
            more.add_command(label=app.pomo_status(), state="disabled")
            more.add_command(label="계속" if app.pomo_paused is not None else "일시정지",
                             command=app.pomo_toggle_pause)
            more.add_command(label="뽀모도로 중지", command=app.pomo_stop)
        more.add_command(label=f"할 일 목록... ({len(app.todos.pending())}개 남음)",
                         command=lambda: app.open_window("todo"))
        more.add_command(label="할 일 알림 추가...", command=app.open_reminder_form)
        more.add_command(label="빠른 메모...", command=lambda: app.open_window("memo"))
        more.add_command(label=f"메모 목록... ({len(app.memos.items)}개)", command=lambda: app.open_window("memos"))
        more.add_command(label="오늘 일정...", command=lambda: app.open_window("timebox"))
        more.add_command(label="습관 체크...", command=lambda: app.open_window("habits"))
        progs = tk.Menu(more, tearoff=0)
        self.program_items(progs)
        more.add_cascade(label="프로그램 실행", menu=progs)
        caps = tk.Menu(more, tearoff=0)
        caps.add_command(label="영역 선택 캡처", command=app.start_capture)
        caps.add_command(label="전체 화면 캡처", command=lambda: app.start_capture(full=True))
        caps.add_command(label="캡처 목록 · PDF · 텍스트 추출...", command=lambda: app.open_window("captures"))
        more.add_cascade(label="화면 캡처", menu=caps)
        phr = tk.Menu(more, tearoff=0)
        for k, (name, _, _) in ph.KINDS.items():
            phr.add_command(label=f"{name} 보여줘", command=lambda k=k: app.phrase_now(k, pet=self))
        phr.add_command(label="등록·편집...", command=lambda: app.open_window("phrases"))
        more.add_cascade(label="명언 · 영어 회화 · 책 제목", menu=phr)
        care = tk.Menu(more, tearoff=0)
        care.add_command(label="물 마셨어 (+1잔)", command=lambda: app.record_health("water", 1, self))
        care.add_command(label="스트레칭 했어 (+1번)", command=lambda: app.record_health("stretch", 1, self))
        care.add_command(label=app.health_status(), state="disabled")
        care.add_separator()
        for secs, label in ((60, "1분"), (180, "3분 (라면)"), (300, "5분"), (600, "10분"), (1800, "30분")):
            care.add_command(label=f"타이머 {label}",
                             command=lambda s=secs, l=label: self.say(app.start_timer(s, "라면" if "라면" in l else "타이머", prefer=self), 70))
        if app.timers:
            care.add_command(label="타이머 모두 취소", command=lambda: self.say(app.cancel_timer("모두"), 60))
        more.add_cascade(label="물 · 스트레칭 · 타이머", menu=care)
        m.add_cascade(label="더 보기", menu=more)
        # ----- 친구
        fr = tk.Menu(m, tearoff=0)
        sub = tk.Menu(fr, tearoff=0)
        sub.add_command(label="아무나", command=app.add_pet)
        for name in app.char_list():
            sub.add_command(label=char_label(name), command=lambda n=name: app.add_pet(n))
        fr.add_cascade(label="친구 추가", menu=sub)
        if IMAGE_CHARS:
            sub2 = tk.Menu(fr, tearoff=0)
            for name in app.char_list():
                if name != self.species:
                    sub2.add_command(label=char_label(name), command=lambda n=name: app.change_char(self, n))
            fr.add_cascade(label="다른 캐릭터로 바꾸기", menu=sub2)
        if len(CHAR_GROUPS) > 1:
            sub3 = tk.Menu(fr, tearoff=0)
            for gid, label in app.group_choices():
                mark = "✓ " if app.settings["char_group"] == gid else "    "
                sub3.add_command(label=mark + label, command=lambda g=gid: app.set_group(g))
            fr.add_cascade(label="캐릭터 그룹", menu=sub3)
        m.add_cascade(label="친구", menu=fr)
        m.add_separator()
        m.add_command(label="통합 설정...", command=lambda: app.open_window("settings"))
        m.add_command(label="이 친구 쉬게 하기", command=lambda: app.remove_pet(self))
        m.add_command(label="모두 종료", command=app.quit)
        self.menu = m
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def program_items(self, menu):
        for it in self.app.programs.items:
            menu.add_command(label=("★ " if it.get("default") else "") + it["name"],
                             command=lambda it=it: self.app.run_program(it, tell=True))
        if self.app.programs.items:
            menu.add_separator()
        menu.add_command(label="프로그램 등록·편집...", command=lambda: self.app.open_window("programs"))

    def chat_with(self, text, send=False):
        """대화 창을 열고 입력 칸에 text (send 면 바로 보냄)."""
        self.app.open_chat(self, hint=None if send else text)
        if send:
            self.app.chat_send(self, text)

    def role_menu(self, m):
        """맡은 일 바로가기 (메뉴 맨 위)."""
        app, r = self.app, self.role
        if not r:
            return
        add = m.add_command
        if r == bot.SUPER:
            add(label="  ▸ 오늘 브리핑", command=lambda: self.chat_with("오늘 브리핑", send=True))
            add(label="  ▸ 📌 오늘 할 일 포스트잇", command=app.sticky_open_todo)
            add(label="  ▸ 📝 메모 모음 포스트잇", command=app.sticky_open_memos)
            add(label="  ▸ + 새 메모 포스트잇", command=lambda: app.sticky_new_memo())
            add(label="  ▸ 모두 모여!", command=lambda: self.chat_with("모두 모여!", send=True))
            add(label="  ▸ 📖 그림 도움말", command=lambda: app.open_window("help"))
            add(label="  ▸ 도움말 보기", command=lambda: self.chat_with("도움말", send=True))
        elif r == "todo":
            add(label="  ▸ 할 일 추가...", command=lambda: self.chat_with("할 일 추가: "))
            add(label=f"  ▸ 할 일 목록 ({len(app.todos.pending())}개 남음)", command=lambda: self.chat_with("할 일 목록", send=True))
            add(label="  ▸ 📌 바탕화면 할 일 포스트잇", command=app.sticky_open_todo)
            add(label="  ▸ 할 일 창 열기", command=lambda: app.open_window("todo"))
        elif r == "memo":
            add(label="  ▸ 빠른 메모...", command=lambda: app.open_window("memo"))
            add(label="  ▸ 📝 바탕화면 메모 모음 포스트잇", command=app.sticky_open_memos)
            add(label="  ▸ + 새 메모 포스트잇", command=lambda: app.sticky_new_memo())
            add(label=f"  ▸ 메모 목록 ({len(app.memos.items)}개)", command=lambda: app.open_window("memos"))
            add(label="  ▸ 메모 찾기...", command=lambda: self.chat_with("메모 찾기 "))
        elif r == "reminder":
            add(label="  ▸ 알림 추가...", command=app.open_reminder_form)
            add(label=f"  ▸ 알림 목록 ({len(app.reminders)}개)", command=lambda: self.chat_with("알림 목록", send=True))
        elif r == "pomo":
            if app.pomo_phase is None:
                add(label=f"  ▸ 집중 시작 ({app.settings['pomo_focus']}분)", command=lambda: app.pomo_start(self))
            else:
                add(label="  ▸ " + ("계속" if app.pomo_paused is not None else "일시정지"), command=app.pomo_toggle_pause)
                add(label="  ▸ 뽀모도로 중지", command=app.pomo_stop)
            add(label="  ▸ 라면 3분", command=lambda: self.say(app.start_timer(180, "라면", prefer=self), 70))
            add(label="  ▸ 10분 타이머", command=lambda: self.say(app.start_timer(600, "타이머", prefer=self), 70))
        elif r == "health":
            add(label="  ▸ 물 마셨어 (+1잔)", command=lambda: app.record_health("water", 1, self))
            add(label="  ▸ 스트레칭 했어 (+1번)", command=lambda: app.record_health("stretch", 1, self))
            add(label="  " + app.health_status(), state="disabled")
        elif r == "timebox":
            add(label="  ▸ 오늘 일정 창", command=lambda: app.open_window("timebox"))
            add(label="  ▸ 일정 추가...", command=lambda: self.chat_with("15시에 회의 1시간 일정 추가"))
        elif r == "habit":
            add(label="  ▸ 습관 체크 창", command=lambda: app.open_window("habits"))
            add(label="  ▸ 습관 추가...", command=lambda: self.chat_with("습관 추가: "))
        elif r == "stats":
            add(label="  ▸ 오늘 통계", command=lambda: self.chat_with("오늘 통계", send=True))
            add(label="  ▸ 통계 창", command=lambda: app.open_window("stats"))
            add(label="  ▸ 이번 주 리포트 열기", command=app.open_weekly_report)
        elif r == "run":
            d = app.programs.default()
            if d:
                add(label=f"  ▸ ★ {d['name']} 실행 (기본)", command=lambda: app.run_program(d, tell=True))
            progs = tk.Menu(m, tearoff=0)
            self.program_items(progs)
            m.add_cascade(label="  ▸ 프로그램 실행", menu=progs)
            pick = tk.Menu(m, tearoff=0)
            for it in app.programs.items:
                pick.add_command(label=("✓ " if it.get("default") else "    ") + it["name"],
                                 command=lambda it=it: (app.programs.set_default(it["id"]), app.after_program_change(),
                                                        self.say(f"기본 프로그램: {it['name']}", 70)))
            pick.add_separator()
            pick.add_command(label=("✓ " if not d else "    ") + "기본 없음",
                             command=lambda: (app.programs.set_default(None), app.after_program_change()))
            m.add_cascade(label="  ▸ 기본 프로그램 정하기", menu=pick, state="normal" if app.programs.items else "disabled")
            add(label="  ▸ bash 명령...", command=lambda: self.chat_with("bash: "))
        elif r == "search":
            add(label="  ▸ 구글 검색...", command=lambda: self.chat_with("구글: "))
        elif r == "crawl":
            add(label="  ▸ 크롤링...", command=lambda: self.chat_with("크롤링: "))
            add(label="  ▸ 크롤링 폴더 열기", command=app.open_crawl_folder)
        elif r == "news":
            add(label="  ▸ 오늘 뉴스", command=lambda: self.chat_with("오늘 뉴스", send=True))
            add(label="  ▸ 오늘 날씨", command=lambda: self.chat_with("오늘 날씨", send=True))
        elif r == "capture":
            add(label="  ▸ 영역 선택 캡처", command=app.start_capture)
            add(label="  ▸ 전체 화면 캡처", command=lambda: app.start_capture(full=True))
            add(label="  ▸ 캡처 목록 · PDF · 글자 추출", command=lambda: app.open_window("captures"))
        elif r == "phrase":
            for k, (name, _, _) in ph.KINDS.items():
                add(label=f"  ▸ {name} 보여줘", command=lambda k=k: app.phrase_now(k, pet=self))
            add(label="  ▸ 등록·편집...", command=lambda: app.open_window("phrases"))

    def ask_nick(self):
        from tkinter import simpledialog
        name = simpledialog.askstring("이름 붙이기", f"{self.species}에게 붙일 이름 (12자까지, 비우면 원래 이름)",
                                      initialvalue=self.nick, parent=self.app.root)
        if name is None:
            return
        self.nick = " ".join(name.split())[:12]
        self.say(f"앞으로 {self.name}(이)라고 불러 줘!" if self.nick else f"다시 {self.species}야!", 80)
        self.refresh_tag()
        w = self.app.chats.get(self)
        if w and w.alive():
            w.refresh()
        self.app.save()

    def show_sig(self):
        if not self.start_sig():
            if self.state == "ground" and self.orient() != "floor":
                self.say("여기선 못 해~", 40)
            elif self.act != "sig":
                self.say("지금은 바빠!", 40)

    def show_off(self):
        if not self.start_trick():
            if self.state == "ground" and self.orient() != "floor":
                self.say("여기선 못 해~", 40)
            elif self.act in ("trick", "dizzy"):
                pass
            else:
                self.say("지금은 바빠!", 40)

    def go_sleep(self):
        if self.chase:
            self.chase.end_chase()
            self.end_chase()
        if self.state == "ground":
            self.act, self.act_ticks = "sleep", 400
            self.say("Zzz...", 400)
