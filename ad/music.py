"""
광고 영상용 배경음악 + 효과음 (직접 작곡·합성, 외부 음원 없음).

- 곡: 120 BPM, C장조, C-G-Am-F 진행, 벨 멜로디 + 플럭 아르페지오 + 베이스 + 드럼 (21초)
- 효과음: 영상 장면 타이밍(make_ad.py 의 장면 길이)에 맞춘 착지·말풍선·클릭·냠냠·레벨업·
         펀치·승리·장면 전환·마무리 소리

사용: python ad/music.py  -> ad/bgm.wav (44.1kHz 스테레오)
"""
import os
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 44100
LENGTH = 21.0
BPM = 120
BEAT = 60 / BPM                      # 0.5초
BAR = BEAT * 4                       # 2초
FPS = 30
# make_ad.py 의 장면 길이(프레임) — 장면 시작 시각 계산용
SCENE_FRAMES = [90, 105, 105, 105, 135, 90]
SCENE_START = np.cumsum([0] + SCENE_FRAMES[:-1]) / FPS     # [0, 3, 6.5, 10, 13.5, 18]

rng = np.random.default_rng(3)


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def t_axis(dur):
    return np.arange(int(dur * SR)) / SR


class Track:
    def __init__(self):
        self.l = np.zeros(int(LENGTH * SR) + SR)
        self.r = np.zeros_like(self.l)

    def add(self, at, sig, gain=1.0, pan=0.0):
        i = int(at * SR)
        if i >= len(self.l):
            return
        sig = sig[: len(self.l) - i] * gain
        self.l[i:i + len(sig)] += sig * (1 - max(0, pan))
        self.r[i:i + len(sig)] += sig * (1 + min(0, pan))


# ---------------------------------------------------------------- 악기
def bell(f, dur=0.6, decay=0.35):
    t = t_axis(dur)
    env = np.minimum(1, t / 0.004) * np.exp(-t / decay)
    s = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t / 0.12) \
        + 0.12 * np.sin(2 * np.pi * 3.01 * f * t) * np.exp(-t / 0.06)
    return s * env


def pluck(f, dur=0.3):
    t = t_axis(dur)
    env = np.minimum(1, t / 0.003) * np.exp(-t / 0.09)
    tri = 2 * np.abs(2 * ((f * t) % 1) - 1) - 1
    return (0.6 * np.sin(2 * np.pi * f * t) + 0.4 * tri) * env


def bass(f, dur):
    t = t_axis(dur)
    env = np.minimum(1, t / 0.01) * (0.55 + 0.45 * np.exp(-t / 0.12)) * np.minimum(1, (dur - t) / 0.03)
    sq = np.sign(np.sin(2 * np.pi * f * t)) * 0.35 + np.sin(2 * np.pi * f * t) * 0.65
    return sq * env


def kick():
    t = t_axis(0.25)
    f = 50 + 110 * np.exp(-t / 0.03)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.09)


def snare():
    t = t_axis(0.2)
    noise = rng.uniform(-1, 1, len(t))
    noise = np.diff(np.concatenate([[0], noise]))          # 고음 쪽만
    return 0.7 * noise * np.exp(-t / 0.05) + 0.3 * np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.04)


def hat():
    t = t_axis(0.06)
    noise = np.diff(np.concatenate([[0], rng.uniform(-1, 1, len(t))]))
    return noise * np.exp(-t / 0.012)


# ---------------------------------------------------------------- 효과음
def sweep(f0, f1, dur, decay=None, wave="sine"):
    t = t_axis(dur)
    f = f0 * (f1 / f0) ** (t / dur)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) if wave == "sine" else np.sign(np.sin(ph)) * 0.6
    env = np.exp(-t / decay) if decay else np.minimum(1, (dur - t) / 0.02)
    return s * env * np.minimum(1, t / 0.003)


def sfx_pop():
    return sweep(420, 980, 0.09, 0.05)


def sfx_boing():
    t = t_axis(0.28)
    f = 160 + 140 * np.exp(-t / 0.05) + 25 * np.sin(2 * np.pi * 18 * t) * np.exp(-t / 0.1)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.1)


def sfx_click():
    t = t_axis(0.03)
    return rng.uniform(-1, 1, len(t)) * np.exp(-t / 0.004) * 0.8 + sweep(2200, 1800, 0.03, 0.008) * 0.5


def sfx_nyam():
    return sweep(760, 480, 0.08, 0.04) * 0.9


def sfx_chime():
    out = np.zeros(int(0.9 * SR))
    for k, m in enumerate((84, 88, 91, 96)):            # C6 E6 G6 C7
        b = bell(hz(m), 0.7, 0.25)
        i = int(k * 0.07 * SR)
        out[i:i + len(b)] += b[: len(out) - i]
    return out * 0.6


def sfx_punch():
    t = t_axis(0.18)
    noise = rng.uniform(-1, 1, len(t))
    low = np.convolve(noise, np.ones(18) / 18, mode="same")           # 둔탁하게
    thump = np.sin(2 * np.pi * np.cumsum(70 + 90 * np.exp(-t / 0.02)) / SR)
    return (1.6 * low * np.exp(-t / 0.04) + thump * np.exp(-t / 0.07)) * 0.9


def sfx_whoosh():
    t = t_axis(0.35)
    noise = rng.uniform(-1, 1, len(t))
    band = np.convolve(noise, np.ones(6) / 6, mode="same") - np.convolve(noise, np.ones(40) / 40, mode="same")
    return band * np.sin(np.pi * t / 0.35) ** 2 * 0.9


def sfx_win():
    out = np.zeros(int(0.8 * SR))
    for k, m in enumerate((79, 84, 88)):                # G5 C6 E6
        b = pluck(hz(m), 0.4) + 0.5 * bell(hz(m), 0.4, 0.15)
        i = int(k * 0.09 * SR)
        out[i:i + len(b)] += b[: len(out) - i]
    return out * 0.7


def sfx_tada():
    out = np.zeros(int(1.6 * SR))
    for m in (72, 76, 79, 84):                          # C5 E5 G5 C6 화음
        out[: int(1.5 * SR)] += bell(hz(m), 1.5, 0.6) * 0.35
    for k in range(10):                                 # 반짝반짝
        b = bell(hz(96 + (k * 5) % 12), 0.25, 0.06) * 0.25
        i = int((0.05 + k * 0.06) * SR)
        out[i:i + len(b)] += b[: len(out) - i]
    return out


# ---------------------------------------------------------------- 작곡
CHORDS = {"C": (48, [60, 64, 67]), "G": (43, [59, 62, 67]), "Am": (45, [60, 64, 69]),
          "F": (41, [60, 65, 69])}
PROG = ["C", "G", "Am", "F", "C", "G", "Am", "F", "C", "G", "C"]
# 마디별 8분음표 8칸 멜로디 (MIDI, None = 쉼, "-" = 앞 음 이어짐)
C5, D5, E5, F5, G5, A5, B5, C6, D6, E6, B4 = 72, 74, 76, 77, 79, 81, 83, 84, 86, 88, 71
MELODY = [
    [E5, G5, A5, G5, E5, None, C5, D5],
    [D5, "-", B4, D5, G5, "-", F5, E5],
    [C5, E5, A5, "-", G5, E5, C5, None],
    [F5, "-", A5, C6, B5, "-", G5, None],
    [E5, G5, C6, G5, A5, G5, E5, D5],
    [D5, G5, B5, "-", A5, G5, F5, D5],
    [E5, "-", C6, B5, A5, "-", E5, G5],
    [F5, A5, C6, D6, C6, "-", B5, "-"],
    [E6, "-", D6, C6, G5, "-", C6, "-"],               # 18초: 마무리 장면 (클라이맥스)
    [D6, "-", B5, G5, D6, C6, B5, "-"],
    [C6, "-", "-", "-", None, None, None, None],
]


def compose(tr):
    for bar, name in enumerate(PROG):
        t0 = bar * BAR
        if t0 >= LENGTH:
            break
        root, chord = CHORDS[name]
        last = bar == len(PROG) - 1
        # 베이스: 8분음표로 통통 (마지막 마디는 길게)
        if last:
            tr.add(t0, bass(hz(root), 1.4), 0.35)
        else:
            for k in range(8):
                note = root + (12 if k % 4 == 3 else 0)
                tr.add(t0 + k * BEAT / 2, bass(hz(note), BEAT / 2 * 0.9), 0.28)
        # 플럭 아르페지오: 16분음표
        arp = chord + [chord[1] + 12]
        for k in range(16 if not last else 4):
            tr.add(t0 + k * BEAT / 4, pluck(hz(arp[k % 4] + 12)), 0.13, pan=(-0.35 if k % 2 else 0.35))
        # 드럼 (첫 마디는 가볍게 시작)
        if not last:
            for b in range(4):
                tb = t0 + b * BEAT
                if b in (0, 2) or (bar >= 4 and b == 3 and bar % 2):
                    tr.add(tb, kick(), 0.75)
                if b in (1, 3) and bar >= 1:
                    tr.add(tb, snare(), 0.32)
                for h in range(2):
                    tr.add(tb + h * BEAT / 2, hat(), 0.12 if h else 0.18, pan=0.25)
        else:
            tr.add(t0, kick(), 0.8)
        # 멜로디 (벨)
        mel = MELODY[bar]
        for k, m in enumerate(mel):
            if m is None or m == "-":
                continue
            hold = 1
            while k + hold < 8 and mel[k + hold] == "-":
                hold += 1
            dur = hold * BEAT / 2
            tr.add(t0 + k * BEAT / 2, bell(hz(m), dur + 0.4, 0.22 + 0.12 * hold), 0.30, pan=-0.1)
            tr.add(t0 + k * BEAT / 2 + 0.003, bell(hz(m + 12), dur + 0.2, 0.12), 0.06, pan=0.3)  # 반짝임


def effects(tr):
    """make_ad.py 장면 타이밍에 맞춘 효과음."""
    s1, s2, s3, s4, s5, s6 = SCENE_START
    f = lambda frames: frames / FPS
    for st in SCENE_START[1:]:                           # 장면 전환 휙
        tr.add(st - 0.12, sfx_whoosh(), 0.35)
    for i in range(3):                                   # 1: 셋 착지 + 인사 말풍선
        land = s1 + f(8 + i * 10 + 16)
        tr.add(land, sfx_boing(), 0.45, pan=(-0.4, 0, 0.4)[i])
        tr.add(land + f(14), sfx_pop(), 0.35, pan=(-0.4, 0, 0.4)[i])
    tr.add(s2 + f(25), sfx_pop(), 0.25)                  # 2: 벽 타기 시작
    tr.add(s2 + f(76), sfx_pop(), 0.35)                  #    "여기 높다!"
    tr.add(s3 + f(24), sfx_click(), 0.6)                 # 3: 클릭
    tr.add(s3 + f(26), sweep(900, 300, 0.18, 0.08), 0.25)  #  먹이 톡 떨어짐
    for k in (34, 45, 56):
        tr.add(s3 + f(k), sfx_nyam(), 0.4)               #    냠냠
    tr.add(s3 + f(70), sfx_chime(), 0.6)                 #    레벨 업
    tr.add(s4 + f(2), sfx_whoosh(), 0.25, pan=-0.5)      # 4: 공중제비
    for k in (26, 52, 78):
        tr.add(s4 + f(k), sfx_punch(), 0.55, pan=0.3)    #    펀치
    tr.add(s4 + f(92), sfx_win(), 0.5)                   #    이겼다!
    for k in (10, 24) + tuple(40 + i * 6 for i in range(5)):
        tr.add(s5 + f(k), sfx_pop(), 0.22, pan=0.2)      # 5: 카드·칩 뿅
    tr.add(s5 + f(60), bell(hz(88), 0.5, 0.2), 0.35)     #    알림 딩
    tr.add(s5 + f(100), bell(hz(84), 0.5, 0.2), 0.3)     #    퇴근 알림
    tr.add(s6, sfx_tada(), 0.55)                         # 6: 짜잔
    tr.add(s6 + f(30), sfx_pop(), 0.4)                   #    버튼


def render(path):
    tr = Track()
    compose(tr)
    effects(tr)
    n = int(LENGTH * SR)
    l, r = tr.l[:n], tr.r[:n]
    fade = np.ones(n)
    fade[-int(0.6 * SR):] = np.linspace(1, 0, int(0.6 * SR))      # 끝 0.6초 서서히
    fade[:int(0.02 * SR)] = np.linspace(0, 1, int(0.02 * SR))
    st = np.stack([l, r], axis=1) * fade[:, None]
    peak = np.max(np.abs(st)) or 1
    st = np.tanh(st / peak * 1.2) / np.tanh(1.2) * 0.78           # 부드러운 리미터 (AAC 변환 뒤에도 안 찢어지게 여유)
    pcm = (st * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    rms = float(np.sqrt(np.mean(st ** 2)))
    return path, float(np.max(np.abs(st))), rms


if __name__ == "__main__":
    p, peak, rms = render(os.path.join(HERE, "bgm.wav"))
    print(f"{p}  peak {peak:.2f}  rms {rms:.3f}  ({20 * np.log10(rms):.1f} dBFS)")
