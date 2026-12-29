#!/usr/bin/env python3
"""배의 소리를 만든다 (#63, #79): 노가 물을 젓는 소리, 노걸이의 삐걱임, 노에서 떨어지는 물, 뱃전에 닿는 잔물결, 물고기가 튀는 소리, 돛이 펄럭이는 소리.

모두 실제 녹음을 한 번씩 잘라 짧은 파일로 둔다. 배의 녹음에는 바탕의 잡음이 고르게 깔려 있어서, 통째로 되풀이하지 않는다.
바탕의 잡음은 사용자가 "지지직거리는 노이즈가 엄청 크고 거슬려"라고 판정한 것이다. (Claude가 정한 결정)

  python3 pipeline/sound/make_boat.py [나갈 폴더]     # 기본: game/godot/assets/sound

녹음을 만든 사람과 사용 조건은 README.md의 표에 있다.
"""
import glob, os, sys
import numpy as np
import scipy.signal as ss
import make_sounds as M
import make_life as L

SR = M.SR
PACKS = [
    (M.PACKS[0][0], M.PACKS[0][1], {"sounds/boat.ogg": "boat", "sounds/waves.ogg": "waves", "sounds/wind.ogg": "wind"}),
    (M.PACKS[1][0], M.PACKS[1][1], {"sounds/default_water_footstep.%d.ogg" % i: "slosh%d" % i for i in (1, 2, 3)}
     | {"sounds/env_sounds_water.%d.ogg" % i: "water%d" % i for i in (1, 2)}),
    ("f/flare-game/flare-game_1.14-1_all.deb", "31c6336528fccc60c7eefc7cf07392ef15449c60fec94faca793bbb5e10a26a5", {"soundfx/inventory/inventory_cloth.ogg": "cloth"}),
]
# 배의 녹음에서 나무가 삐걱이는 자리(초)와 빠르기. 녹음에는 열네 군데가 있지만, 대부분은 짧게 자르면 분류기가 돼지나 트림으로 듣는다.
# 자리마다 빠르기와 걸러 내는 높이를 바꿔 가며, 나무 소리로 듣는 것만 골랐다
PULL = [(4.72, 5.48, 1.0), (39.18, 39.72, 0.80), (4.72, 5.48, 0.88)] # 당길 때
BACK = [(5.80, 6.20, 1.50)] # 노를 되돌릴 때
# 뱃전에 닿는 잔물결: (물 튀는 녹음의 번호, 빠르기, 남기는 높이 Hz, 그 녹음에서 가장 큰 때(초)). 144가지 가운데 분류기가 물로 가장 뚜렷이 듣는 것
LAPS = [(3, 0.90, 4500, 1.16), (2, 0.75, 4500, 1.60), (1, 0.90, 5500, 1.62), (2, 1.05, 5500, 1.49), (1, 1.05, 5500, 1.62), (3, 1.05, 5500, 1.17)]


def ease(y, a, b):
    """앞 a초를 키우고 뒤 b초를 줄인다"""
    y = y.copy()
    p, q = int(a * SR), int(b * SR)
    y[:p] *= np.sin(np.linspace(0, np.pi / 2, p)) ** 2
    y[-q:] *= np.cos(np.linspace(0, np.pi / 2, q)) ** 2
    return y


def rate(y, k): return np.interp(np.arange(0, len(y) - 1, k), np.arange(len(y)), y) # k배 빠르게


def hump(y, secs=0.10):
    """크기의 완만한 모양"""
    k = int(secs * SR)
    return np.sqrt(np.convolve(y ** 2, np.hanning(k) / np.hanning(k).sum(), "same"))


def stroke(y, k, hi):
    """한 번 젓는 소리: 날이 드는 때에 바로 일어나고, 당기는 동안 이어지다 잦아든다"""
    y = M.lp(M.hp(rate(y, k), 120), hi)
    e = hump(y)
    on = int(np.argmax(e > 0.45 * e.max())) # 녹음은 0.3~0.5초에 걸쳐 커진다. 날이 드는 때와 맞게 앞을 자른다
    return L.level(ease(y[max(on - int(0.03 * SR), 0):][:int(1.45 * SR)], 0.045, 0.75), -20)


# 돛의 펄럭임(#79): 천이 접혔다 펴지는 때(초)와 그 크기. 천의 녹음 하나를 느리게 돌리기만 하면 분류기가 문 두드리는 소리로 듣는다.
# 바람의 녹음을 이 모양으로 잘라 밑에 깔면 바람과 천으로 듣는다 (바람 0.34, 나뭇잎 0.17, 배 0.07)
FLAPS = [[(0.12, 0.6), (0.33, 1.0), (0.52, 0.7), (0.74, 0.45)], [(0.10, 1.0), (0.30, 0.55), (0.47, 0.75)],
         [(0.11, 0.5), (0.26, 0.8), (0.45, 1.0), (0.61, 0.6), (0.83, 0.4)], [(0.14, 0.9), (0.41, 0.7), (0.60, 0.35)]]


def flap(cloth, wind, beats, seed):
    r = np.random.default_rng(seed)
    n = int((beats[-1][0] + 0.75) * SR)
    y, t = np.zeros(n), np.arange(n) / SR
    i = int(r.integers(SR, len(wind) - n - SR))
    x = M.lp(M.hp(wind[i:i + n], 90), 900) * sum(g * np.where(t < a, np.exp((t - a) / 0.028), np.exp((a - t) / 0.075)) for a, g in beats)
    for a, g in beats:
        h = ease(rate(cloth, 0.8 * r.uniform(0.92, 1.08)), 0.01, 0.12)
        j = int(max(a - 0.06, 0) * SR)
        m = min(len(h), n - j)
        y[j:j + m] += g * h[:m]
    y = M.hp(y, 200)
    return L.level(ease(0.45 * x / np.abs(x).max() + 0.55 * y / np.abs(y).max(), 0.02, 0.35), -20)


def build(r):
    r = {k: v.mean(1) for k, v in r.items()}
    out = {}
    for i in range(6): out["oar_stroke_%d" % i] = stroke(r["slosh%d" % (i % 3 + 1)], (0.86, 0.92, 0.88, 1.0, 1.05, 1.0)[i], 7000)
    x = L.bp(r["boat"], 160, 9000)
    quiet = np.concatenate([x[int(8.0 * SR):int(11.0 * SR)], x[int(32.0 * SR):int(34.0 * SR)]])
    for n, l in (("oar_creak", PULL), ("oar_back", BACK)):
        for i, (a, b, k) in enumerate(l): out["%s_%d" % (n, i)] = L.level(rate(L.denoise(L.cut(x, a, b, 0.03, 0.10), quiet, 1.2, 0.08), k), -20)
    for i in range(4): # 날에서 떨어지는 물: 개울의 녹음에서 졸졸거리는 높은 소리만 쓴다
        y = L.bp(r["water%d" % (i % 2 + 1)], 900, 9000)[int((0.6 + 1.3 * i) * SR):][:int(0.95 * SR)]
        out["oar_drip_%d" % i] = L.level(ease(y, 0.02, 0.80), -20)
    for i, (n, k, hi, at) in enumerate(LAPS): # 뱃전에 닿는 잔물결
        y = M.lp(M.hp(rate(r["slosh%d" % n], k), 130), hi)
        c = int(at / k * SR)
        out["hull_lap_%d" % i] = L.level(ease(y[max(c - int(0.42 * SR), 0):c + int(0.95 * SR)], 0.34, 0.75), -20)
    for i in range(3): # 물고기나 추가 물을 가르는 소리: 앞이 뚜렷해야 하므로 가장 큰 때부터 쓴다
        y = M.hp(rate(r["slosh%d" % (i + 1)], (1.15, 1.25, 1.10)[i]), 160)
        c = int(np.argmax(hump(y, 0.03)))
        out["splash_%d" % i] = L.level(ease(y[max(c - int(0.02 * SR), 0):][:int(0.80 * SR)], 0.006, 0.62), -20)
    for i, b in enumerate(FLAPS): out["sail_flap_%d" % i] = flap(r["cloth"], r["wind"], b, 5 + i)
    return out


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else M.OUT
    os.makedirs(out, exist_ok=True)
    made = build(M.fetch(PACKS))
    for g in ("oar_*", "hull_*", "splash_*", "sail_*"):
        for f in glob.glob(os.path.join(out, g + ".ogg")): os.remove(f)
    size = 0
    for n, y in made.items():
        M.save(os.path.join(out, n + ".ogg"), y)
        size += os.path.getsize(os.path.join(out, n + ".ogg"))
        e = np.sqrt(np.convolve(y ** 2, np.ones(2205) / 2205, "same"))
        print(f"{n:14s} {len(y) / SR:5.2f}초  꼭대기까지 {np.argmax(e) / SR:4.2f}초")
    print("파일", len(made), "개, 모두", size // 1024, "KB")


if __name__ == "__main__":
    main()
