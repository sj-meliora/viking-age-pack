"""풀 다발 사이의 땅에 까는 짧은 풀(잔디)의 그림을 만든다 (game/godot/assets/ground/turf_*.png).

풀 다발(world.gd의 MultiMesh) 사이로 보이는 땅이 매끈한 한 가지 색이라, 독립 평가자 둘이 "카펫"과 "천을 깐 것" 같다고 했다.
다발을 늘리면 그리는 삼각형이 늘어서, 짧은 잎을 위에서 내려다본 그림으로 그 사이를 메운다.
한 장이 2 m 사방을 덮고(2 mm/화소), 이어 붙여도 이음매가 없다.

- turf_col.png  R: 잎마다의 밝기, G: 틈의 깊이(0이 틈, 1이 잎의 끝), B: 마른 정도(0 푸른 잎, 1 누런 잎과 바닥의 묵은 풀)
- turf_nrm.png  노멀 맵(OpenGL 방식, 위가 +y)

(Claude가 정한 결정, game/README.md)

쓰는 법: python3 game/godot/tools/make_turf.py [출력 폴더 (기본: game/godot/assets/ground)]
"""
import sys
from pathlib import Path

import numpy as np
from numpy.fft import fft2, fftfreq, ifft2
from PIL import Image

N = 1024
TILE_M = 2.0
PX = TILE_M / N
rng = np.random.default_rng(11)
k = np.hypot(*np.meshgrid(fftfreq(N), fftfreq(N)))


def field(cut):
    f = np.real(ifft2(fft2(rng.normal(size=(N, N))) * np.exp(-(k * N / cut) ** 2))).astype(np.float32)
    return (f - f.mean()) / f.std()


# 바닥: 묵은 풀과 흙. 잎 사이의 틈으로만 보인다.
grit = field(220.0)
height = -0.004 + grit * 0.0008
tone = np.clip(0.30 + 0.07 * grit, 0, 1)
dry = np.clip(0.75 + 0.1 * field(60.0), 0, 1).astype(np.float32)

vig = field(9.0)    # 잘 자란 자리와 성긴 자리 (한 장에 여덟 덩어리쯤)
dryf = field(6.0)   # 누렇게 마른 자리
ang0 = field(5.0)   # 바람과 발길에 눕는 방향이 자리마다 조금 다르다

count = 0
for i in range(62000):
    cx, cy = rng.random() * N, rng.random() * N
    ix, iy = int(cx), int(cy)
    v = vig[iy, ix]
    if rng.random() > 1.0 / (1.0 + np.exp(-(1.3 * v + 1.1))):
        continue
    L = np.clip(rng.normal(0.045 + 0.010 * v, 0.015), 0.018, 0.09) / PX  # 길이(화소)
    w = rng.uniform(0.9, 1.9) * (0.8 + 0.25 * min(L / 25.0, 1.4))         # 밑동의 반폭(화소)
    a = ang0[iy, ix] * 0.9 + rng.normal(0.0, 1.15)
    bow = rng.normal(0.0, 0.25)
    up = rng.uniform(0.25, 0.8)
    z0 = rng.normal(0.0, 0.003)
    n = max(int(L * 1.6), 6)
    t = np.linspace(0.0, 1.0, n)
    aa = a + bow * t
    px = cx + np.cumsum(np.cos(aa)) * L / n
    py = cy + np.cumsum(np.sin(aa)) * L / n
    hw = w * (1.0 - 0.75 * t ** 1.5)
    z = z0 + (t - 0.35 * t * t) * L * PX * up
    r = int(np.ceil(w)) + 1
    o = np.arange(-r, r + 1)
    # 잎의 가운데 줄에서 직각으로 벗어난 거리로 폭을 정한다
    X = np.round(px[:, None] - np.sin(aa)[:, None] * o * 0.8).astype(int) % N
    Y = np.round(py[:, None] + np.cos(aa)[:, None] * o * 0.8).astype(int) % N
    d = np.abs(o * 0.8)[None, :] / np.maximum(hw[:, None], 0.35)
    m = d < 1.0
    zz = (z[:, None] - 0.0012 * d ** 2)
    win = m & (zz > height[Y, X])
    if not win.any():
        continue
    base = np.clip(rng.normal(0.58, 0.13), 0.15, 0.98)
    b = base * (0.72 + 0.38 * t)[:, None] * np.where(d < 0.3, 1.06, 1.0)
    dd = np.clip(0.22 + 0.16 * dryf[iy, ix] + rng.normal(0, 0.14) + (0.4 if rng.random() < 0.09 else 0.0), 0, 1)
    yw, xw = Y[win], X[win]
    height[yw, xw] = zz[win]
    tone[yw, xw] = np.clip(b, 0, 1)[win]
    dry[yw, xw] = np.clip(dd + 0.25 * t[:, None] * dd + 0 * d, 0, 1)[win]
    count += 1

# 넓은 잎(토끼풀, 질경이): 둥근 잎 셋이 모인 것
for i in range(520):
    cx, cy = rng.random() * N, rng.random() * N
    if dryf[int(cy), int(cx)] > 0.4:
        continue
    a = rng.random() * np.pi * 2
    rad = rng.uniform(0.0045, 0.0085) / PX
    for j in range(3):
        qx, qy = cx + np.cos(a + j * 2.094) * rad * 0.95, cy + np.sin(a + j * 2.094) * rad * 0.95
        R = int(np.ceil(rad)) + 1
        X, Y = np.meshgrid(np.arange(-R, R + 1), np.arange(-R, R + 1))
        d2 = (X * X + Y * Y) / (rad * rad)
        zz = 0.020 + 0.002 * (1 - d2)
        ix, iy = (int(qx) + X) % N, (int(qy) + Y) % N
        win = (d2 < 1.0) & (zz > height[iy, ix])
        height[iy[win], ix[win]] = zz[win]
        tone[iy[win], ix[win]] = np.clip(0.5 + 0.12 * (1 - d2[win]) + rng.normal(0, 0.05), 0, 1)
        dry[iy[win], ix[win]] = 0.05

blur = np.real(ifft2(fft2(height) * np.exp(-(k * N / 34.0) ** 2))).astype(np.float32)
cav = np.clip(0.5 + (height - blur) / 0.022, 0, 1)
hs = np.real(ifft2(fft2(height) * np.exp(-(k * N / 330.0) ** 2))).astype(np.float32)  # 노멀은 화소보다 큰 굴곡만
gx = (np.roll(hs, -1, 1) - np.roll(hs, 1, 1)) / (2 * PX) * 0.6
gy = (np.roll(hs, -1, 0) - np.roll(hs, 1, 0)) / (2 * PX) * 0.6
nz = 1.0 / np.sqrt(1 + gx * gx + gy * gy)

out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "assets" / "ground"
out.mkdir(parents=True, exist_ok=True)
col = np.stack([tone, cav, dry], -1)
Image.fromarray((np.clip(col, 0, 1) * 255 + 0.5).astype(np.uint8)).save(out / "turf_col.png", optimize=True)
nrm = np.stack([-gx * nz * 0.5 + 0.5, gy * nz * 0.5 + 0.5, nz * 0.5 + 0.5], -1)
Image.fromarray((np.clip(nrm, 0, 1) * 255 + 0.5).astype(np.uint8)).save(out / "turf_nrm.png", optimize=True)
print(f"잎 {count}개, 평균 밝기 {tone.mean():.3f}, 틈 {cav.mean():.3f}, 마른 정도 {dry.mean():.3f}", out)
