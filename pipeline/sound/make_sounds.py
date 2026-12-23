#!/usr/bin/env python3
"""게임의 바람, 물, 불의 소리를 코드로 합성한다 (#38).

녹음을 쓰지 않는다. 출처와 사용 조건이 깨끗하고, 되풀이되는 이음매가 생기지 않게 만들 수 있기 때문이다 (Claude가 정한 결정).

  python3 pipeline/sound/make_sounds.py [나갈 폴더]     # 기본: game/godot/assets/sound

- 되풀이하는 소리는 모두 둥근 버퍼 위에서 만든다. 잡음은 주파수 영역에서 만들고, 낱소리(물방울, 불티)는 끝을 넘으면
  처음으로 이어 붙인다. 그래서 끝과 처음이 저절로 이어진다.
- 물방울: 물속의 공기 방울이 내는 소리의 식을 쓴다. 반지름 r(m)의 방울은 3/r Hz로 울리고, 0.13/r + 0.0072 r^-1.5로 잦아든다
  (K. van den Doel, "Physically based models for liquid sounds", 2005).
"""
import os, subprocess, sys
import numpy as np
import scipy.signal as ss

SR = 44100
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "../../game/godot/assets/sound")


def noise(n, rng, shape):
    """둥근 잡음: shape(f)는 주파수마다의 크기"""
    f = np.fft.rfftfreq(n, 1 / SR)
    z = (rng.standard_normal(len(f)) + 1j * rng.standard_normal(len(f))) * shape(np.maximum(f, 1.0))
    z[0] = 0
    x = np.fft.irfft(z, n)
    return x / np.sqrt(np.mean(x ** 2))


def band(lo, hi, slope=0.0, k=2.0):
    """lo~hi Hz의 띠. slope는 옥타브마다의 dB, k는 가장자리의 가파름"""
    def g(f):
        return (f / np.sqrt(lo * hi)) ** (slope / 6.02) / np.sqrt(1 + (lo / f) ** (2 * k)) / np.sqrt(1 + (f / hi) ** (2 * k))
    return g


def slow(n, rng, period, lo=0.0, hi=1.0):
    """둥글고 느린 흔들림(0~1을 lo~hi로). period는 대표 주기(초)"""
    f = np.fft.rfftfreq(n, 1 / SR)
    fc = 1.0 / period
    a = np.where(f > 0, 1 / (1 + (f / fc) ** 4), 0)
    x = np.fft.irfft((rng.standard_normal(len(f)) + 1j * rng.standard_normal(len(f))) * a, n)
    x = (x - x.mean()) / x.std()
    return lo + (hi - lo) * (0.5 + 0.5 * np.tanh(x * 0.8))


def add(buf, i, g, wrap=True):
    """낱소리 g를 i에서부터 더한다. 끝을 넘으면 처음으로 돌아간다"""
    n = len(buf)
    if i + len(g) <= n:
        buf[i:i + len(g)] += g
    else:
        k = n - i
        buf[i:] += g[:k]
        if wrap: buf[:len(g) - k] += g[k:]


def bubble(r, amp, rise, rng):
    f0 = 3.0 / r
    d = 0.13 / r + 0.0072 * r ** -1.5
    m = int(min(0.25, 6.5 / d) * SR)
    t = np.arange(m) / SR
    g = np.sin(2 * np.pi * f0 * (t + 0.5 * rise * d * t * t) + rng.uniform(0, 0.4)) * np.exp(-d * t)
    a = min(m, int(0.0006 * SR) + 1)
    g[:a] *= np.linspace(0, 1, a)
    return amp * g


def bubbles(n, rng, rate, r0, r1, gamma=1.6, alpha=1.0, density=None, wrap=True, pw=2.2, rise=None):
    """r0~r1(m)의 방울을 초마다 rate개. gamma가 크면 작은 방울이 많고, pw가 크면 큰 소리가 드물다.
    density는 자리마다의 잦기(0~1), rise는 울리는 동안 높아지는 정도의 한계"""
    buf = np.zeros(n)
    m = rng.poisson(rate * n / SR)
    at = rng.integers(0, n, m)
    if density is not None: at = at[rng.random(m) < density[at]]
    u = rng.random(len(at))
    e = 1 - gamma
    r = (r0 ** e + u * (r1 ** e - r0 ** e)) ** (1 / e)
    for i, q in zip(at, r):
        up = rng.uniform(0, rise) if rise else (rng.uniform(0.02, 0.12) if rng.random() < 0.3 else 0.0)
        add(buf, int(i), bubble(q, (q / r1) ** alpha * rng.random() ** pw, up, rng), wrap)
    return buf


def clicks(n, rng, at, amp, lo, hi, t0, t1):
    """짧게 울리는 소리들: 저마다 다른 높이와 길이 (자갈이 부딪고, 장작이 갈라지며 울린다)"""
    buf = np.zeros(n)
    for i, a in zip(at, amp):
        tau = np.exp(rng.uniform(np.log(t0), np.log(t1)))
        m = int(tau * 7 * SR) + 8
        t = np.arange(m) / SR
        f = np.exp(rng.uniform(np.log(lo), np.log(hi)))
        g = rng.standard_normal(m) * 0.8 + 1.4 * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28))
        b, c = ss.butter(1, [f * 0.55 / (SR / 2), min(0.98, f * 1.8 / (SR / 2))], "bandpass")
        g = ss.lfilter(b, c, g * np.exp(-t / tau))
        add(buf, int(i), a * g / (np.abs(g).max() + 1e-9))
    return buf


def sparks(n, rng, at, amp, t0, t1, lo, hi):
    """불티: 아주 짧고 넓은 띠의 딱 소리"""
    buf = np.zeros(n)
    for i, a in zip(at, amp):
        tau = np.exp(rng.uniform(np.log(t0), np.log(t1)))
        m = int(tau * 7 * SR) + 12
        g = rng.standard_normal(m) * np.exp(-np.arange(m) / SR / tau)
        b, c = ss.butter(1, min(0.95, np.exp(rng.uniform(np.log(lo), np.log(hi))) / (SR / 2)), "highpass")
        g = ss.lfilter(b, c, g)
        add(buf, int(i) % n, a * g / (np.abs(g).max() + 1e-9))
    return buf


def room(x, rng, rt, wet, lo=250, hi=5200):
    """작은 방의 울림 (둥근 겹침)"""
    n = len(x)
    m = int(rt * 1.3 * SR)
    t = np.arange(m) / SR
    h = rng.standard_normal(m) * 10 ** (-3 * t / rt)
    h[:int(0.004 * SR)] = 0
    h = ss.sosfilt(ss.butter(2, [lo, hi], "bandpass", fs=SR, output="sos"), h)
    h /= np.sqrt((h ** 2).sum())
    return x + wet * np.fft.irfft(np.fft.rfft(x) * np.fft.rfft(h, n), n)


def rms(x): return np.sqrt(np.mean(x ** 2))
def unit(x): return x / rms(x)


# 아래의 값들은 손으로 고른 것이 아니라 찾은 것이다: 공개된 소리 분류기(YAMNet)가 바라는 이름으로 듣는 정도와, 실제 녹음에서 잰
# 소리 결의 통계(McDermott와 Simoncelli, 2011)까지의 거리를 함께 재며 값을 바꿔 가며 찾았다 (listen.py, Claude가 정한 결정).
# 녹음은 재는 데에만 썼고 소리에는 들어 있지 않다.

# ---------------------------------------------------------------- 바람
def wind_ear(rng, secs=23):
    """잔잔할 때 귓가를 스치는 바람과 그 바람에 살랑이는 풀 (양쪽 귀)"""
    n = secs * SR
    common = 0.65 * slow(n, rng, 2.93) + 0.35 * slow(n, rng, 0.3)
    out = []
    for c in range(2):
        e = 0.7 * common + 0.3 * (0.65 * slow(n, rng, 2.93) + 0.35 * slow(n, rng, 0.3))
        x = noise(n, rng, band(180, 500, -3.6, 1.8)) * (0.545 + e ** 2.43)
        x += 0.20 * noise(n, rng, band(500, 1750, -5, 1.4)) * (0.33 + e ** 3.2)
        x += 0.40 * rustle(n, rng, 90, 700, 5000, -5, 0.05, 0.2, 2, 0.25 + 0.75 * slow(n, rng, 0.5) * (0.4 + 0.6 * slow(n, rng, 3.0))) * (0.3 + 0.9 * e)
        # 옅은 휘파람: 세질수록 높아지는 좁은 띠
        ph = 2 * np.pi * np.cumsum(469 * (0.75 + 0.6 * e)) / SR
        ph = ph * np.round(ph[-1] / (2 * np.pi)) * 2 * np.pi / ph[-1]  # 끝과 처음의 위상을 맞춘다
        w = lambda f: 1 / np.sqrt(1 + (f / 43.0) ** 4)
        x += 0.172 * (noise(n, rng, w) * np.cos(ph) + noise(n, rng, w) * np.sin(ph)) * 0.7 * e ** 2.8
        out.append(x)
    return np.stack(out, 1)


def rustle(n, rng, rate, lo, hi, slope, w0, w1, pw, dens):
    """풀과 잎이 서로 스치는 소리: 짧은 스침이 초마다 rate개. dens는 자리마다의 잦기(0~1)"""
    buf = np.zeros(n)
    at = rng.integers(0, n, rate * n // SR)
    at = at[rng.random(len(at)) < dens[at]]
    base = noise(n, rng, band(lo, hi, slope, 1.5))
    for i in at:
        w = int(np.exp(rng.uniform(np.log(w0), np.log(w1))) * SR)
        j = int(rng.integers(0, n - w))
        k = int(w * rng.uniform(0.25, 0.5)) + 1
        add(buf, int(i), base[j:j + w] * np.concatenate([np.linspace(0, 1, k), np.linspace(1, 0, w - k) ** 1.5]) * rng.random() ** pw)
    return unit(buf)


def gust(rng, secs=17):
    """지나가는 센 바람: 풀과 잎이 스치는 소리와 그 밑의 우 하는 소리"""
    n = secs * SR
    dens = 0.223 + 0.777 * slow(n, rng, 0.324) * (0.5 + 0.5 * slow(n, rng, 2.4))
    x = rustle(n, rng, 76, 700, 4000, -6, 0.0685, 0.222, 3, dens) + 0.218 * noise(n, rng, band(350, 4000, -6)) * dens
    return x + 0.85 * noise(n, rng, band(120, 700, -4)) * (0.4 + 0.8 * slow(n, rng, 2.0))


# ---------------------------------------------------------------- 물
def brook(rng, secs=19):
    """얕은 개울: 돌 사이를 흐르며 방울이 졸졸거린다"""
    n = secs * SR
    x = unit(bubbles(n, rng, 266, 0.0004, 0.00408, 2.21, 0.334, 0.406 + 0.594 * slow(n, rng, 0.148), pw=1.5, rise=0.131))
    x += 0.248 * unit(bubbles(n, rng, 12, 0.0029, 0.0095, 1.2, 0.8, 0.15 + 0.85 * slow(n, rng, 0.7), pw=1.5, rise=0.12))
    return x + 0.953 * noise(n, rng, band(1200, 2590, -2.64, 1.2)) * (0.5 + 0.8 * slow(n, rng, 0.18)) * (0.7 + 0.5 * slow(n, rng, 1.3))


def falls(rng, secs=29):
    """멀리 있는 폭포: 고르게 쏟아지는 소리. 먼 공기가 삼키는 높은 소리는 게임에서 줄인다"""
    n = secs * SR
    x = noise(n, rng, band(289, 3000, -1.0, 1.3)) * (0.95 + 0.10 * slow(n, rng, 2.19))
    return x + 0.366 * unit(bubbles(n, rng, 900, 0.0006, 0.006, 1.6, 0.9, pw=1.8))


def swash(rng, power):
    """물결 하나 (5.6초에 맞춘 5.2초): 자갈 위로 올라올 때 쏴 하고, 물러나며 자갈 사이로 보글보글 빠진다.
    오르는 때(0~1.9초)와 물러나는 때는 terrain.gdshader의 swash와 같다"""
    n = int(5.2 * SR)
    t = np.arange(n) / SR
    pk = rng.uniform(0.75, 1.15)
    up = np.clip(t / pk, 0, 1) ** 1.8 * np.exp(-np.clip(t - pk, 0, None) / 0.55)
    back = np.clip((t - 1.3) / 1.0, 0, 1) * np.exp(-np.clip(t - 2.3, 0, None) / 0.95)
    lap = 0.55 + 0.45 * np.interp(t, np.arange(0, 5.6, 0.09), rng.random(63))
    x = 1.00 * noise(n, rng, band(420, 2600, -2.5, 1.5)) * up * lap
    x += 0.42 * noise(n, rng, band(2200, 7500, -3, 1.6)) * up ** 1.4 * lap
    x += 0.26 * noise(n, rng, band(1400, 6500, -2, 1.6)) * back * (0.5 + 0.5 * np.interp(t, np.arange(0, 5.6, 0.05), rng.random(112)))
    x += 0.55 * noise(n, rng, band(150, 520, -3, 2)) * up ** 2
    dens = np.clip(0.30 * up + 0.9 * back, 0, 1)
    b = bubbles(n, rng, 330, 0.0007, 0.0050, 1.7, 1.0, dens, False)
    x += 0.85 * b / (np.abs(b).max() + 1e-9)
    b = bubbles(n, rng, 9, 0.0045, 0.0110, 1.2, 0.7, np.clip(up + 0.5 * back, 0, 1), False)
    x += 1.0 * b / (np.abs(b).max() + 1e-9) * rng.uniform(0.4, 1.0)
    # 잔 자갈이 구르며 부딪는다
    m = rng.poisson(46 * power)
    at = np.clip(rng.normal(2.0, 0.75, m), 0.3, 4.3) * SR
    x += 0.40 * clicks(n, rng, at, rng.random(m) ** 2.5, 1800, 6500, 0.0012, 0.005)
    f = int(0.05 * SR)
    x[:f] *= np.linspace(0, 1, f)
    g = int(0.9 * SR)
    x[-g:] *= np.linspace(1, 0, g) ** 1.5
    return x * power


def shore(rng, secs=28):
    """먼 데까지 이어지는 물가의 잔물결 (바닥 소리)"""
    n = secs * SR
    x = np.zeros(n)
    for i in range(int(secs / 5.6 * 5)):
        g = swash(rng, rng.uniform(0.35, 0.9))
        g = ss.sosfilt(ss.butter(1, 2600, "lp", fs=SR, output="sos"), g)
        add(x, int(rng.integers(0, n)), g)
    return unit(x) + 0.35 * noise(n, rng, band(250, 1400, -4)) * (0.6 + 0.6 * slow(n, rng, 2.5))


# ---------------------------------------------------------------- 불
def fire(rng, secs=31):
    """화덕의 장작불: 낮게 타오르고, 타닥타닥 튀고, 가끔 크게 갈라진다. 나무 집의 짧은 울림을 입힌다"""
    n = secs * SR
    fl = slow(n, rng, 0.13) * (0.45 + 0.75 * slow(n, rng, 0.9))
    x = 0.012 * noise(n, rng, band(60, 330, -2, 1.6)) * (0.5 + fl)
    x += 0.0050 * noise(n, rng, band(300, 1600, -4, 1.3)) * (0.5 + fl)
    x += 0.0084 * noise(n, rng, band(1500, 11000, 0, 1.2)) * (0.5 + 0.9 * slow(n, rng, 0.5))
    # 타닥 소리는 무리 지어 튄다: 한 번 튀면 곧 몇 번 더 튄다
    at, amp = [], []
    t = 0.0
    while t < secs:
        t += rng.exponential(0.103)
        a = np.exp(rng.normal(-1.6, 0.95))
        for _ in range(rng.geometric(1 / 6.0)):
            at.append((t + rng.exponential(0.088)) % secs)
            amp.append(a * rng.uniform(0.3, 1.0))
    x += sparks(n, rng, np.array(at) * SR, np.minimum(amp, 2.0), 0.00124, 0.0099, 700, 5000)
    p = rng.uniform(0, secs, max(2, rng.poisson(secs * 0.2)))
    x += 0.0905 * clicks(n, rng, p * SR, rng.uniform(0.4, 1.0, len(p)), 350, 1500, 0.004, 0.014)
    x = room(x, rng, 0.30, 0.068, 300, 6500)
    # 따가운 높은 소리를 눌러 따뜻하게: 4 kHz 위를 완만히 깎고 낮은 쪽을 4 dB 올린다 (분류기는 여전히 불로 듣는다)
    f = np.fft.rfftfreq(n, 1 / SR)
    return np.fft.irfft(np.fft.rfft(x) / np.sqrt(1 + (f / 4000) ** 2) * (1 + 0.585 / np.sqrt(1 + (f / 350) ** 4)), n)


# 이름, 만드는 함수, 난수, 크기(LUFS)
LOOPS = [("wind", wind_ear, 11, -26), ("gust", gust, 12, -24), ("brook", brook, 13, -26), ("falls", falls, 14, -26),
         ("shore", shore, 15, -28), ("fire", fire, 16, -28)]
SWASHES = 7


def kweight(x):
    """ITU-R BS.1770의 K 가중과 크기(LUFS, 문턱 없이)"""
    x = x if x.ndim == 2 else x[:, None]
    a = ss.lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585], x, axis=0)
    a = ss.lfilter([1, -2, 1], [1, -1.99004745483398, 0.99007225036621], a, axis=0)
    return -0.691 + 10 * np.log10((a ** 2).mean(0).sum() + 1e-12)


def limit(x, top=0.90):
    """드물게 튀는 봉우리만 둥글게 누른다"""
    k = 0.6 * top
    a = np.abs(x)
    return np.where(a > k, np.sign(x) * (k + (top - k) * np.tanh((a - k) / (top - k))), x)


def save(path, x, loop):
    x = x.astype(np.float32)
    ch = x.shape[1] if x.ndim == 2 else 1
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", str(ch), "-i", "-", "-map_metadata", "-1", "-fflags", "+bitexact",
                    "-flags:a", "+bitexact", "-c:a", "libvorbis", "-q:a", "4", path], input=x.tobytes(), check=True)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else OUT
    os.makedirs(out, exist_ok=True)
    for name, fn, seed, lufs in LOOPS:
        x = fn(np.random.default_rng(seed))
        x = limit(x * 10 ** ((lufs - kweight(x)) / 20))
        save(os.path.join(out, name + ".ogg"), x, True)
        d = np.abs(np.diff(np.concatenate([x[-1:], x[:1]]), axis=0)).max(); m = np.percentile(np.abs(np.diff(x, axis=0)), 99)
        print(f"{name:8s} {len(x) / SR:5.1f}초 {kweight(x):6.1f} LUFS 최댓값 {np.abs(x).max():.2f} 이음매의 턱 {d:.4f} (보통의 99% {m:.4f})")
    for i in range(SWASHES):
        rng = np.random.default_rng(100 + i)
        x = swash(rng, 1.0)
        x = limit(x * 10 ** ((-24 - kweight(x)) / 20))
        save(os.path.join(out, f"swash{i}.ogg"), x, False)
    print("swash 0~%d" % (SWASHES - 1))


if __name__ == "__main__":
    main()
