"""
광고 영상용 배경음악 + 효과음 (직접 작곡·합성, 외부 음원 없음).

- 곡: 120 BPM, C장조, 21초 (11마디), 벨 멜로디 + 플럭 아르페지오 + 베이스 + 드럼
- 효과음: make_ad.py 6개 장면 타이밍 [90, 120, 105, 105, 105, 105] (30fps = 21.0초)에 정밀 동기화

사용: python ad/music.py  -> ad/bgm.wav (44.1kHz 스테레오)
"""
import os
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 44100
FPS = 30
# make_ad.py 의 6개 장면 길이(프레임) — 총 630프레임 = 21.0초
SCENE_FRAMES = [90, 120, 105, 105, 105, 105]
LENGTH = sum(SCENE_FRAMES) / FPS                     # 21.0초
SCENE_START = np.cumsum([0] + SCENE_FRAMES[:-1]) / FPS  # [0.0, 3.0, 7.0, 10.5, 14.0, 17.5]
BPM = 120
BEAT = 60 / BPM                                      # 0.5초
BAR = BEAT * 4                                       # 2.0초

rng = np.random.default_rng(7)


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
        if i < 0 or i >= len(self.l):
            return
        sig = sig[: len(self.l) - i] * gain
        self.l[i:i + len(sig)] += sig * (1 - max(0, pan))
        self.r[i:i + len(sig)] += sig * (1 + min(0, pan))


# ---------------------------------------------------------------- 악기
def bell(f, dur=0.6, decay=0.35):
    t = t_axis(dur)
    env = np.minimum(1, t / 0.004) * np.exp(-t / decay)
    s = (np.sin(2 * np.pi * f * t)
         + 0.35 * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t / 0.12)
         + 0.12 * np.sin(2 * np.pi * 3.01 * f * t) * np.exp(-t / 0.06))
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
    noise = np.diff(np.concatenate([[0], noise]))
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


def sfx_shutter():
    t = t_axis(0.12)
    noise = rng.uniform(-1, 1, len(t))
    click1 = noise * np.exp(-t / 0.015)
    t2 = np.maximum(0, t - 0.045)
    click2 = noise * (t >= 0.045) * np.exp(-t2 / 0.018)
    return (click1 * 0.8 + click2 * 0.6) * 0.85


def sfx_whoosh():
    t = t_axis(0.32)
    noise = rng.uniform(-1, 1, len(t))
    band = np.convolve(noise, np.ones(6) / 6, mode="same") - np.convolve(noise, np.ones(40) / 40, mode="same")
    return band * np.sin(np.pi * t / 0.32) ** 2 * 0.85


def sfx_chime():
    out = np.zeros(int(0.65 * SR))
    for k, m in enumerate((79, 84, 88)):
        b = pluck(hz(m), 0.35) + 0.5 * bell(hz(m), 0.35, 0.15)
        i = int(k * 0.08 * SR)
        out[i:i + len(b)] += b[: len(out) - i]
    return out * 0.65


def sfx_tada():
    out = np.zeros(int(1.6 * SR))
    for m in (72, 76, 79, 84):
        out[: int(1.5 * SR)] += bell(hz(m), 1.5, 0.6) * 0.35
    for k in range(10):
        b = bell(hz(96 + (k * 5) % 12), 0.25, 0.06) * 0.25
        i = int((0.05 + k * 0.06) * SR)
        out[i:i + len(b)] += b[: len(out) - i]
    return out


# ---------------------------------------------------------------- 작곡 (11마디 = 22초 중 21초 사용)
CHORDS = {
    "C": (48, [60, 64, 67]),
    "G": (43, [59, 62, 67]),
    "Am": (45, [60, 64, 69]),
    "F": (41, [60, 65, 69]),
}
PROG = ["C", "G", "Am", "F", "C", "G", "Am", "F", "C", "G", "C"]
C5, D5, E5, F5, G5, A5, B5, C6, D6, E6, B4 = 72, 74, 76, 77, 79, 81, 83, 84, 86, 88, 71
MELODY = [
    [E5, G5, A5, G5, E5, None, C5, D5],
    [D5, "-", B4, D5, G5, "-", F5, E5],
    [C5, E5, A5, "-", G5, E5, C5, None],
    [F5, "-", A5, C6, B5, "-", G5, None],
    [E5, G5, C6, "-", B5, G5, E5, None],
    [D5, G5, B5, "-", A5, G5, F5, E5],
    [E5, "-", C6, B5, A5, "-", E5, G5],
    [F5, A5, C6, D6, C6, "-", B5, "-"],
    [E6, "-", D6, C6, G5, "-", C6, "-"],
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
        if last:
            tr.add(t0, bass(hz(root), 1.4), 0.35)
        else:
            for k in range(8):
                note = root + (12 if k % 4 == 3 else 0)
                tr.add(t0 + k * BEAT / 2, bass(hz(note), BEAT / 2 * 0.9), 0.28)
        arp = chord + [chord[1] + 12]
        for k in range(16 if not last else 4):
            tr.add(t0 + k * BEAT / 4, pluck(hz(arp[k % 4] + 12)), 0.13, pan=(-0.35 if k % 2 else 0.35))
        if not last:
            for b in range(4):
                tb = t0 + b * BEAT
                if b in (0, 2) or (bar >= 4 and b == 3 and bar % 2):
                    tr.add(tb, kick(), 0.72)
                if b in (1, 3) and bar >= 1:
                    tr.add(tb, snare(), 0.30)
                for h in range(2):
                    tr.add(tb + h * BEAT / 2, hat(), 0.11 if h else 0.17, pan=0.25)
        else:
            tr.add(t0, kick(), 0.8)
        mel = MELODY[bar]
        for k, m in enumerate(mel):
            if m is None or m == "-":
                continue
            hold = 1
            while k + hold < 8 and mel[k + hold] == "-":
                hold += 1
            dur = hold * BEAT / 2
            tr.add(t0 + k * BEAT / 2, bell(hz(m), dur + 0.4, 0.22 + 0.12 * hold), 0.28, pan=-0.1)
            tr.add(t0 + k * BEAT / 2 + 0.003, bell(hz(m + 12), dur + 0.2, 0.12), 0.06, pan=0.3)


def effects(tr):
    """make_ad.py 6개 장면 타이밍에 맞춘 효과음."""
    s1, s2, s3, s4, s5, s6 = SCENE_START
    f = lambda frames: frames / FPS
    for st in SCENE_START[1:]:
        tr.add(st - 0.10, sfx_whoosh(), 0.32)
    # 1: 오리지널 캐릭터 셋 착지 + 말풍선
    for i in range(3):
        land = s1 + f(6 + i * 10 + 16)
        tr.add(land, sfx_boing(), 0.42, pan=(-0.4, 0.0, 0.4)[i])
        tr.add(land + f(12), sfx_pop(), 0.32, pan=(-0.4, 0.0, 0.4)[i])
    # 2: 포스트잇 등장 + 체크 완료 + 할일↔메모 연결
    tr.add(s2 + f(10), sfx_pop(), 0.30, pan=-0.25)
    tr.add(s2 + f(26), sfx_pop(), 0.30, pan=0.25)
    tr.add(s2 + f(52), sfx_chime(), 0.42)
    tr.add(s2 + f(82), sfx_pop(), 0.28)
    # 3: 모니터 이동 + 3분할/4분할 스냅
    tr.add(s3 + f(24), sfx_whoosh(), 0.30, pan=0.2)
    tr.add(s3 + f(44), sfx_pop(), 0.32, pan=-0.3)
    tr.add(s3 + f(60), sfx_pop(), 0.32, pan=0.0)
    tr.add(s3 + f(76), sfx_chime(), 0.42, pan=0.3)
    # 4: 챗봇 대화 + 자동 저장 완료
    tr.add(s4 + f(16), sfx_pop(), 0.30, pan=-0.2)
    tr.add(s4 + f(48), sfx_chime(), 0.45, pan=0.2)
    tr.add(s4 + f(78), sfx_pop(), 0.25)
    # 5: 캡처 셔터 + OCR 완료 + 뽀모도로 알림
    tr.add(s5 + f(22), sfx_shutter(), 0.50)
    tr.add(s5 + f(52), sfx_chime(), 0.45)
    tr.add(s5 + f(80), bell(hz(88), 0.5, 0.2), 0.32)
    # 6: 엔딩 짜잔 + CTA 버튼
    tr.add(s6, sfx_tada(), 0.55)
    tr.add(s6 + f(28), sfx_pop(), 0.40)


def render(path):
    tr = Track()
    compose(tr)
    effects(tr)
    n = int(LENGTH * SR)
    l, r = tr.l[:n], tr.r[:n]
    fade = np.ones(n)
    fade[-int(0.6 * SR):] = np.linspace(1, 0, int(0.6 * SR))
    fade[:int(0.02 * SR)] = np.linspace(0, 1, int(0.02 * SR))
    st = np.stack([l, r], axis=1) * fade[:, None]
    peak = np.max(np.abs(st)) or 1
    st = np.tanh(st / peak * 1.2) / np.tanh(1.2) * 0.78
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
