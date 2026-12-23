#!/usr/bin/env python3
"""게임의 발소리와 새, 양, 돼지의 소리를 만든다 (#42).

바람과 물의 소리(make_sounds.py)와 같이 모두 실제 녹음을 다듬어 쓴다. 긴 녹음에서 울음 하나하나를 잘라 짧은 파일로 두고,
언제 어디서 들릴지는 게임(soundscape.gd)이 정한다. 그래서 바탕의 잡음이 늘 깔리지 않는다. (Claude가 정한 결정)

  python3 pipeline/sound/make_life.py [나갈 폴더]     # 기본: game/godot/assets/sound

녹음을 만든 사람과 사용 조건은 README.md의 표에 있다. 양과 돼지, 대부분의 발소리는 CC BY-SA 3.0이라, 고친 파일도 같은 조건으로 둔다.
"""
import glob, os, sys
import numpy as np
import scipy.signal as ss
import make_sounds as M

SR = M.SR
OUT = M.OUT
CDOGS = {"footsteps/%s/%d.ogg" % (k, i): "%s%d" % (k, i) for k, n in (("wood", 9), ("water", 5), ("gravel", 10)) for i in range(n)}
PACKS = [
    # 주소, 지문(SHA-256), {꾸러미 속의 길 끝: 부르는 이름}
    (M.PACKS[0][0], M.PACKS[0][1], {"sounds/birds.ogg": "birds"}),
    (M.PACKS[1][0], M.PACKS[1][1], {"sounds/default_snow_footstep.%d.ogg" % i: "snow%d" % i for i in range(1, 6)}
     | {"sounds/default_dirt_footstep.%d.ogg" % i: "dirt%d" % i for i in (1, 2)} | {"sounds/default_grass_footstep.%d.ogg" % i: "blade%d" % i for i in (1, 2, 3)}
     | {"sounds/default_hard_footstep.%d.ogg" % i: "hard%d" % i for i in (1, 2, 3)}),
    ("c/cdogs-sdl/cdogs-sdl-data_2.0.0+dfsg-1_all.deb", "b1ebd61ac04696f0de15fa56c4894652a2d969d4ccd28e2014b4c98c316f4bbb", CDOGS),
    ("u/unknown-horizons/unknown-horizons_2019.1-7_all.deb", "ed85d883bfcbda700cb97a5bc03080836cd1930e6330f6ca2025a5290f12c046", {"audio/sounds/sheepfield.ogg": "sheepfield"}),
    ("m/megaglest-data/megaglest-data_3.13.0-3_all.deb", "5ed55c15f6dfa1930a1fa02658eaac2229d9039669db91fa7a000cc5694dac41", {"commondata/sounds/pig_%s.wav" % n: "pig_" + n for n in ("ack1", "ack2", "ack3", "select1", "select2", "select3")}),
]
# 긴 녹음에서 새의 울음이 있는 자리 (초). 소리의 크기로 나눈 뒤, 분류기가 새로 들은 것만 골랐다
BIRDS = [(2.80, 4.91), (6.03, 7.07), (11.15, 12.32), (15.01, 16.62), (20.25, 23.15), (26.59, 28.56), (34.13, 34.99), (39.78, 41.01),
         (45.01, 46.05), (63.62, 64.84), (82.47, 84.35), (94.60, 95.75), (103.90, 105.19), (114.59, 115.94)]
SHEEP = [(0.10, 1.31), (4.94, 5.98), (10.05, 11.34), (15.11, 15.99), (19.03, 20.08), (24.10, 25.51)]


def bp(x, lo, hi, k=3): return ss.sosfiltfilt(ss.butter(k, [lo, hi], "bp", fs=SR, output="sos"), x)


def cut(x, a, b, pre=0.06, post=0.22):
    i, j = max(int((a - pre) * SR), 0), min(int((b + post) * SR), len(x))
    y = x[i:j].copy()
    p, q = int(pre * SR), int(post * SR)
    y[:p] *= np.sin(np.linspace(0, np.pi / 2, p)) ** 2
    y[-q:] *= np.cos(np.linspace(0, np.pi / 2, q)) ** 2
    return y


def denoise(y, noise, over=1.6, floor=0.03):
    """조용한 자리의 스펙트럼을 바닥으로 보고, 그보다 크지 않은 칸을 낮춘다"""
    n = 1024
    f, t, Y = ss.stft(y, SR, nperseg=n)
    N = np.sqrt((np.abs(ss.stft(noise, SR, nperseg=n)[2]) ** 2).mean(1))[:, None]
    g = np.clip(1.0 - (over * N / (np.abs(Y) + 1e-12)) ** 2, 0, 1)
    g = ss.convolve2d(g, np.ones((3, 5)) / 15.0, mode="same")
    z = ss.istft(Y * np.maximum(g, floor), SR, nperseg=n)[1]
    return z[:len(y)] if len(z) >= len(y) else np.pad(z, (0, len(y) - len(z)))


def level(y, db):
    """가장 큰 50 ms의 크기를 db에 맞춘다"""
    k = int(0.05 * SR)
    e = np.sqrt(np.convolve(y ** 2, np.ones(k) / k, "same")).max()
    y = y * 10 ** (db / 20) / (e + 1e-12)
    pk = np.abs(y).max()
    return y * min(1.0, 0.89 / pk)


def step(y, db, hi=16000, lo=90, shelf=None, tail=0.09):
    """발소리 하나: 소리가 나기 시작하는 때를 파일의 맨 앞에 맞춘다. 발이 땅에 닿는 때와 어긋나지 않게 하려는 것이다"""
    y = ss.sosfiltfilt(ss.butter(2, lo, "hp", fs=SR, output="sos"), np.pad(y, 2000))[2000:-2000]
    if hi < 16000: y = M.lp(y, hi)
    if shelf: y = y + M.hp(y, shelf[0], 1) * (10 ** (shelf[1] / 20) - 1)
    e = np.abs(ss.sosfiltfilt(ss.butter(2, 60, fs=SR, output="sos"), y ** 2))
    on = max(int(np.argmax(e > 0.04 * e.max())) - int(0.003 * SR), 0)
    y = y[on:].copy()
    p, q = int(0.002 * SR), min(int(tail * SR), len(y) // 2)
    y[:p] *= np.linspace(0, 1, p)
    y[-q:] *= np.cos(np.linspace(0, np.pi / 2, q)) ** 2
    return level(y, db)


def add(a, b, at=0.0):
    k = int(at * SR)
    y = np.zeros(max(len(a), k + len(b)))
    y[:len(a)] += a
    y[k:k + len(b)] += b
    return y


def build(r):
    r = {k: v.mean(1) for k, v in r.items()}
    out = {}
    unit = lambda y: level(y, -20)
    var = lambda y, k: np.interp(np.arange(0, len(y) - 1, k), np.arange(len(y)), y) # 녹음이 두셋뿐이라 빠르기를 조금씩 바꿔 여섯으로 나눈다
    dirt = [unit(step(r["dirt%d" % i], -20)) for i in (1, 2)]
    blade = []
    for i in (1, 2, 3): # 풀잎 소리는 꼭대기가 늦게 온다. 꼭대기가 발이 닿은 때에서 12 ms 안에 오게 앞을 자른다
        y = unit(step(r["blade%d" % i], -20))
        e = np.convolve(y ** 2, np.ones(int(0.004 * SR)), "same")
        y = y[max(int(np.argmax(e)) - int(0.012 * SR), 0):].copy()
        k = int(0.006 * SR); y[:k] *= np.linspace(0, 1, k)
        blade.append(unit(y))
    for i in range(6):
        out["step_path_%d" % i] = level(var(dirt[i % 2], 0.90 + 0.04 * i), -20) # 흙길: 흙을 밟는 소리
        out["step_grass_%d" % i] = level(add(var(dirt[i % 2], 0.92 + 0.03 * i), 0.5 * blade[i % 3]), -20) # 풀: 흙을 밟는 소리에 풀잎이 눌리는 소리를 얹는다
    for i, k in enumerate((0, 2, 4, 5, 6, 7, 8)): # 자갈: 돌이 구르는 소리에 발이 눌리는 소리를 얹는다
        out["step_gravel_%d" % i] = level(add(unit(step(r["gravel%d" % k], -20, hi=11000)), 0.7 * var(dirt[i % 2], 0.90 + 0.03 * i)), -20)
    for i in range(6): # 널빤지: 폰 스피커에서도 들리게, 낮은 울림만 있는 녹음의 가운데 소리를 올리고 단단한 바닥의 소리를 얹는다
        a = unit(step(r["wood%d" % i], -20, shelf=(260, 8)))
        b = add(0.5 * var(unit(step(r["hard%d" % (i % 3 + 1)], -20)), 0.85 + 0.03 * i), 0.4 * dirt[i % 2])
        out["step_wood_%d" % i] = level(add(a, b), -20)
    for i in range(5): out["step_water_%d" % i] = step(r["water%d" % i], -20, tail=0.12)
    for i in range(5): out["step_snow_%d" % i] = step(r["snow%d" % (i + 1)], -20, lo=120, tail=0.12)
    x = bp(r["birds"], 1300, 11000)
    quiet = x[int(24.2 * SR):int(25.4 * SR)]
    for i, (a, b) in enumerate(BIRDS): out["bird_%d" % i] = level(denoise(cut(x, a, b), quiet), -20)
    x = bp(r["sheepfield"], 260, 7000)
    quiet = x[int(8.2 * SR):int(9.6 * SR)]
    for i, (a, b) in enumerate(SHEEP): out["sheep_%d" % i] = level(denoise(cut(x, a, b), quiet), -20)
    for i, n in enumerate(("ack1", "ack2", "ack3", "select1", "select2", "select3")):
        y = bp(r["pig_" + n], 110, 6000)
        out["pig_%d" % i] = level(cut(y, 0.0, len(y) / SR, 0.004, 0.08), -20)
    return out


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else OUT
    os.makedirs(out, exist_ok=True)
    made = build(M.fetch(PACKS))
    for g in ("step_*", "bird_*", "sheep_*", "pig_*"):
        for f in glob.glob(os.path.join(out, g + ".ogg")): os.remove(f)
    size = 0
    for n, y in made.items():
        M.save(os.path.join(out, n + ".ogg"), y)
        size += os.path.getsize(os.path.join(out, n + ".ogg"))
        print(f"{n:16s} {len(y) / SR:5.2f}초  50 ms의 꼭대기 {20 * np.log10(np.sqrt(np.convolve(y ** 2, np.ones(2205) / 2205, 'same')).max()):6.1f} dB")
    print("파일", len(made), "개, 모두", size // 1024, "KB")


if __name__ == "__main__":
    main()
