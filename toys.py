"""공, 대결, 눈 내리기"""
import math
import random
import tkinter as tk

from winapi import GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, monitor_info, user32
from art import GRAVITY, KEY, ROT_STEPS, clamp, grid_image, is_outer, orient_grid


# ---------------------------------------------------------------- 공 -------
BALL_S = 3
BALL_GRID = ["..KKKK..",
             ".KRRwwK.",
             "KRRRwwwK",
             "KRRRwwwK",
             "KYYYBBBK",
             "KYYYBBBK",
             ".KYYBBK.",
             "..KKKK.."]
BALL_PAL = {"K": "#3a2a20", "R": "#e53935", "w": "#ffffff", "Y": "#ffd54f", "B": "#1e88e5"}
BALL_R = len(BALL_GRID) * BALL_S // 2


class Ball:
    """던지면 튕기고 굴러가는 공. 펫들이 쫓아가서 참."""

    def __init__(self, app, x, y, vx=0.0, vy=0.0):
        self.app = app
        self.x, self.y, self.vx, self.vy = x, y, vx, vy      # x, y = 공 중심
        self.state = "air"
        self.roll = 0.0
        self.hidden = False
        size = BALL_R * 2
        # 굴러가는 느낌: 90도씩 돌린 그림 4장 (시계 방향 순서)
        self.imgs = [grid_image(orient_grid(BALL_GRID, o), BALL_PAL, BALL_S)
                     for o in ("floor", "lwall", "ceil", "rwall")]
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", KEY)
        self.win.configure(bg=KEY)
        self.canvas = tk.Canvas(self.win, width=size, height=size, bg=KEY,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self.item = self.canvas.create_image(0, 0, anchor="nw", image=self.imgs[0])
        self.frame = 0
        self.last_geo = None
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", lambda e: app.remove_ball(self))
        self.place()
        self.win.update_idletasks()
        self.hwnd = user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
        ex = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)

    def place(self):
        geo = (int(self.x - BALL_R), int(self.y - BALL_R))
        if geo != self.last_geo:
            self.win.geometry(f"{BALL_R * 2}x{BALL_R * 2}+{geo[0]}+{geo[1]}")
            self.last_geo = geo

    def set_visible(self, on):
        self.hidden = not on
        if on:
            self.win.deiconify()
            self.last_geo = None
            self.place()
        else:
            self.win.withdraw()

    def kick(self, vx, vy):
        self.vx, self.vy, self.state = vx, vy, "air"

    def update(self):
        if self.state == "drag":
            return
        self.vy = min(self.vy + GRAVITY, 24)
        nx, ny = self.x + self.vx, self.y + self.vy
        _, (L, T, R, B) = monitor_info(nx, ny)
        # 화면 바깥 벽·천장에 튕김 (모니터끼리 이어진 쪽은 통과)
        if nx - BALL_R < L and is_outer(L - 5, ny):
            nx, self.vx = L + BALL_R, abs(self.vx) * 0.7
        elif nx + BALL_R > R and is_outer(R + 5, ny):
            nx, self.vx = R - BALL_R, -abs(self.vx) * 0.7
        if ny - BALL_R < T and is_outer(nx, T - 5):
            ny, self.vy = T + BALL_R, abs(self.vy) * 0.5
        if self.vy > 0:                                       # 바닥·창 윗면에 튕김
            hit = self.app.find_landing(nx, self.y + BALL_R, ny + BALL_R)
            if hit:
                ny = hit[2] - BALL_R
                if self.vy > 3:
                    self.vy = -self.vy * 0.55
                    self.vx *= 0.85
                else:
                    self.vy = 0.0
                    self.vx *= 0.96                           # 굴러가며 서서히 멈춤
                    if abs(self.vx) < 0.05:
                        self.vx = 0.0
        self.x, self.y = nx, ny
        self.roll += self.vx / BALL_R
        frame = int(self.roll / 1.5708) % 4
        if frame != self.frame:
            self.frame = frame
            self.canvas.itemconfigure(self.item, image=self.imgs[frame])
        self.place()

    # ----- 마우스: 끌어서 던지기 / 클릭하면 통통
    def on_press(self, e):
        self.pressed = True
        self.state = "drag"
        self.press = (e.x_root, e.y_root)
        self.off = (self.x - e.x_root, self.y - e.y_root)
        self.drag_v = [0.0, 0.0]
        self.moved = False

    def on_drag(self, e):
        if not getattr(self, "pressed", False):
            return
        if abs(e.x_root - self.press[0]) + abs(e.y_root - self.press[1]) >= 4:
            self.moved = True
        nx, ny = e.x_root + self.off[0], e.y_root + self.off[1]
        self.drag_v = [0.6 * self.drag_v[0] + 0.4 * (nx - self.x),
                       0.6 * self.drag_v[1] + 0.4 * (ny - self.y)]
        self.x, self.y = nx, ny
        self.place()

    def on_release(self, e):
        if not getattr(self, "pressed", False):
            return
        self.pressed = False
        if self.moved:
            self.kick(clamp(self.drag_v[0], -22, 22), clamp(self.drag_v[1], -24, 24))
        else:
            self.kick(random.uniform(-4, 4), -11)
        self.app.call_ball_friends(self)


# ---------------------------------------------------------------- 전투 -----
BATTLE_CRY = ["한판 붙자!", "덤벼!", "승부다!", "각오해!"]
BATTLE_REPLY = ["좋아, 덤벼!", "질 수 없지!", "받아 주지!", "후회할걸?"]
ATTACK_NAMES = {"headbutt": "박치기!", "jump": "점프 공격!", "spin": "회전 공격!"}


class Battle:
    """두 친구의 한판 승부. 다가가기 -> 준비 -> 번갈아 공격(물러섰다 돌진 -> 타격 ->
    맞은 쪽이 튕겨 나감) -> HP 0이면 끝. 창 위에서 밀려 떨어지면 장외패."""

    def __init__(self, app, a, b):
        self.app, self.a, self.b = app, a, b
        self.ground = a.ground
        self.phase, self.t = "approach", 0
        self.hp = {a: 100, b: 100}
        self.turn = random.choice((a, b))
        self.kind = None
        self.fx = []                       # [펫, 아이템, 남은 틱]
        self.bars = {}                     # 펫: (배경, 채움)
        self.shown_bars = False
        for p in (a, b):
            p.battle, p.ball, p.y_off = self, None, 0
            if p.act == "sleep":
                p.clear_bubble()
            p.act, p.act_ticks = "battle", 10**6
        a.say(random.choice(BATTLE_CRY), 50)
        b.say(random.choice(BATTLE_REPLY), 50)

    def other(self, p):
        return self.b if p is self.a else self.a

    def gap(self):
        return (self.a.sw + self.b.sw) / 2 - 6

    def valid(self):
        return all(p in self.app.pets and p.state == "ground" and p.ground == self.ground
                   and not p.auto_hidden and p.orient() == "floor" for p in (self.a, self.b))

    # ----- 화면 효과
    def draw_bars(self):
        for p in (self.a, self.b):
            c = p.canvas
            x0, y = p.cw / 2 - 24, p.ch - p.sh - 8
            if p not in self.bars:
                self.bars[p] = (c.create_rectangle(x0, y, x0 + 48, y + 7, fill="#3a2a20", outline=""),
                                c.create_rectangle(x0 + 1, y + 1, x0 + 47, y + 6, fill="#4caf50",
                                                   outline=""))
            hp = max(0, self.hp[p])
            color = "#4caf50" if hp > 50 else "#ffb300" if hp > 25 else "#e53935"
            c.coords(self.bars[p][1], x0 + 1, y + 1, x0 + 1 + 46 * hp / 100, y + 6)
            c.itemconfigure(self.bars[p][1], fill=color)

    def hit_fx(self, df, toward, big):
        c = df.canvas
        x = df.cw / 2 - toward * df.sw / 2           # 맞은 쪽 몸의 공격받은 옆구리
        y = df.ch - df.sh * 0.55
        img = self.app.star_imgs[1 if big else 0]
        self.fx.append([df, c.create_image(x, y, image=img), 10])

    def clear_fx(self):
        for p, item, _ in self.fx:
            try:
                p.canvas.delete(item)
            except tk.TclError:
                pass
        self.fx = []
        for p, items in self.bars.items():
            for item in items:
                try:
                    p.canvas.delete(item)
                except tk.TclError:
                    pass
        self.bars = {}

    # ----- 매 틱
    def update(self):
        """False를 돌려주면 끝."""
        self.t += 1
        for f in list(self.fx):
            f[2] -= 1
            if f[2] == 5:
                f[0].canvas.itemconfigure(f[1], image=self.app.star_imgs[0])
            if f[2] <= 0:
                f[0].canvas.delete(f[1])
                self.fx.remove(f)
        if not self.valid():
            fell = [p for p in (self.a, self.b) if p in self.app.pets and p.state != "ground"]
            stay = [p for p in (self.a, self.b) if p in self.app.pets and p.state == "ground"]
            if len(fell) == 1 and len(stay) == 1 and self.phase == "attack":
                self.finish(stay[0], fell[0], ringout=True)
            else:
                self.cancel()
            return False
        a, b = self.a, self.b
        a.dir = 1 if b.x > a.x else -1
        b.dir = -a.dir
        if self.phase == "approach":
            d = abs(b.x - a.x)
            if d > self.gap() + 2:
                step = min(3.0, (d - self.gap()) / 2)
                a.x += a.dir * step
                b.x += b.dir * step
                for p in (a, b):
                    p.set_frame("walk1" if (p.t // 4) % 2 else "walk2")
            else:
                self.phase, self.t = "ready", 0
            if self.t > 400:
                self.cancel()
                return False
        elif self.phase == "ready":
            for p in (a, b):
                p.set_frame("idle")
            if not self.shown_bars:
                self.draw_bars()
                self.shown_bars = True
            if self.t >= (24 if self.kind is None else 8):
                self.phase, self.t = "attack", 0
                self.kind = random.choice(list(ATTACK_NAMES))
        elif self.phase == "attack":
            return self.attack_step()
        return True

    def attack_step(self):
        atk, df = self.turn, self.other(self.turn)
        d, t = atk.dir, self.t
        if t == 1:
            self.ax0, self.dx0 = atk.x, df.x
            if random.random() < 0.4:
                atk.say(ATTACK_NAMES[self.kind], 30)
        if t <= 6:                                   # 살짝 물러서며 힘 모으기
            atk.x = self.ax0 - d * t
            atk.set_frame("happy")
        elif t <= 12:                                # 돌진
            p = (t - 6) / 6
            atk.x = self.ax0 - 6 * d + d * 18 * p
            if self.kind == "spin":
                atk.show_rot("happy", round(ROT_STEPS * p) * d)
            else:
                atk.set_frame("fall")
            if self.kind == "jump":
                atk.y_off = -round(math.sin(math.pi * p) * 26)
            if t == 12:
                self.impact(atk, df)
        elif t <= 24:                                # 맞은 쪽은 튕겨 나가고, 때린 쪽은 제자리로
            q = (t - 12) / 12
            df.x = self.dx0 + d * 16 * (1 - (1 - q) ** 2)
            df.y_off = -round(math.sin(math.pi * q) * 10)
            df.set_frame("fall")
            atk.x = self.ax0 + d * 12 * (1 - q)
            atk.y_off = 0
            atk.set_frame("idle")
        elif t == 25:
            df.y_off = 0
            df.set_frame("idle")
            if self.hp[df] <= 0:
                self.finish(atk, df)
                return False
        elif t >= 34:                                # 차례 바꾸고 다시 붙기
            self.turn = df
            self.kind = random.choice(list(ATTACK_NAMES))
            self.phase, self.t = "approach", 0
        return True

    def impact(self, atk, df):
        level_k = clamp(1 + 0.04 * (atk.level - df.level), 0.6, 1.6)
        dmg = random.randint(18, 34) * level_k + (4 if self.kind == "spin" else 0)
        crit = random.random() < 0.12
        if crit:
            dmg *= 1.5
        self.hp[df] -= round(dmg)
        self.hit_fx(df, atk.dir, big=True)
        self.draw_bars()
        if crit:
            atk.say("크리티컬!", 30)
        elif random.random() < 0.35:
            df.say(random.choice(["아야!", "윽!", "꺅!", "아얏!"]), 25)

    def cleanup(self):
        self.clear_fx()
        for p in (self.a, self.b):
            p.battle, p.y_off = None, 0
            p.battle_cool = random.randint(900, 1600)       # 30~50초는 다시 안 싸움
            p.greet_cool = max(p.greet_cool, 300)
            if p.act == "battle":
                p.act, p.act_ticks = "idle", 30
            p.shown = ("", "", "")
            if p in self.app.pets:
                p.set_frame("idle")
        if self in self.app.battles:
            self.app.battles.remove(self)

    def finish(self, winner, loser, ringout=False):
        self.cleanup()
        winner.gain_exp(10)
        loser.gain_exp(4)
        if winner.state == "ground":
            winner.start_trick(random.choice(["flip", "spin", "double"]))
            winner.say("장외 승리!" if ringout else random.choice(["이겼다!", "내가 최고야!", "브이~"]), 70)
        if ringout:
            loser.say("으악, 떨어졌다!", 50)
        elif loser.state == "ground":
            loser.act, loser.act_ticks = "dizzy", 60
            loser.say(random.choice(["졌다…", "다음엔 이길 거야!", "어지러워~"]), 60)
        self.app.stats.add("battles")

    def cancel(self, msg=None):
        self.cleanup()
        if msg:
            other = self.a if self.a.state == "ground" and self.a.battle is None else self.b
            other.say(msg, 40)


# ---------------------------------------------------------------- 눈 -------
WS_EX_TRANSPARENT, WS_EX_LAYERED = 0x20, 0x80000


class SnowLayer:
    """모니터 하나를 덮는 투명 창(클릭 통과)에 내리는 눈.
    성능 메모: Tk 캔버스는 움직인 아이템들을 '한 사각형으로 묶어' 다시 그려서, 눈송이가
    화면 곳곳에 있으면 매번 모니터 전체를 다시 그림(4K에서 프레임당 ~40ms).
    눈송이 하나 옮길 때마다 바로 그리게 하면 그 작은 영역만 다시 그려서 훨씬 가벼움."""

    def __init__(self, app, rect):
        self.rect = rect
        L, T, R, B = rect
        self.w, self.h = R - L, B - T
        self.hidden = False
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", KEY)
        self.win.configure(bg=KEY)
        self.win.geometry(f"{self.w}x{self.h}+{L}+{T}")
        self.wins = [self.win]
        self.canvas = tk.Canvas(self.win, width=self.w, height=self.h, bg=KEY,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self.flakes = []        # [아이템, x, y, 낙하 속도, 흔들림 위상, 크기]
        scale = max(1, round(self.h / 1080))
        for _ in range(max(8, self.w * self.h // 350000)):
            s = random.choice((4, 5, 5, 6, 7)) * scale
            x, y = random.uniform(0, self.w), random.uniform(0, self.h)
            item = self.canvas.create_rectangle(x, y, x + s, y + s, fill="#ffffff",
                                                outline="#a9c1d9")
            self.flakes.append([item, x, y, random.uniform(0.5, 1.2) * scale * s / 5,
                                random.uniform(0, 6.28), s])
        self.win.update_idletasks()
        hwnd = user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
                              | WS_EX_TRANSPARENT | WS_EX_LAYERED)

    def update(self, steps):
        """steps 틱만큼 한 번에 진행 (모니터들을 번갈아 갱신하므로)."""
        if self.hidden:
            return
        c = self.canvas
        for f in self.flakes:
            f[2] += f[3] * steps
            f[4] += 0.05 * steps
            if f[2] > self.h:
                f[2], f[1] = -f[5], random.uniform(0, self.w)
            x = f[1] + 14 * math.sin(f[4])
            c.coords(f[0], x, f[2], x + f[5], f[2] + f[5])
            c.update_idletasks()            # 이 눈송이 자리만 바로 다시 그리기

    def set_visible(self, on):
        self.hidden = not on
        self.win.deiconify() if on else self.win.withdraw()

    def destroy(self):
        self.win.destroy()
