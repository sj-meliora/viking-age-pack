"""밟힌 길의 흙 그림을 만든다 (game/godot/assets/ground/dirt_*.png).

사람과 짐승이 밟은 길은 고른 흙이 아니다. 다져진 잿빛 흙에 잔돌이 박혀 있고, 밟히지 않은 가장자리와 가운데 등에는
돌이 더 드러나고, 마른 지푸라기가 흩어져 있다(참고 그림 farm-spring.jpg의 오른쪽 길, farm-summer.jpg의 왼쪽 길).
한 장이 2.4 m 사방을 덮고, 이어 붙여도 이음매가 없다.

- dirt_col.png  R: 흙의 밝기(0~1), G: 돌(0이면 흙, 0.25~1이면 돌의 밝기), B: 틈의 그늘(0이 틈, 1이 솟은 곳)
- dirt_nrm.png  노멀 맵(OpenGL 방식, 위가 +y)

(Claude가 정한 결정, game/README.md)

쓰는 법: python3 game/godot/tools/make_dirt.py [출력 폴더 (기본: game/godot/assets/ground)]
"""
import sys
from pathlib import Path

import numpy as np
from numpy.fft import fft2, fftfreq, ifft2
from PIL import Image

N = 1024
TILE_M = 2.4
PX = TILE_M / N
rng = np.random.default_rng(19)
k = np.hypot(*np.meshgrid(fftfreq(N), fftfreq(N))) * N


def band(lo, hi):
    """한 장에 lo~hi번 되풀이되는 크기의 노이즈 (평균 0, 표준편차 1, 이음매 없음)"""
    f = np.real(ifft2(fft2(rng.normal(size=(N, N))) * (np.exp(-(k / hi) ** 2) - np.exp(-(k / lo) ** 2))))
    return ((f - f.mean()) / f.std()).astype(np.float32)


big, mid, small, fine = band(1.0, 4.0), band(5.0, 16.0), band(20.0, 60.0), band(90.0, 300.0)
# 흙: 넓은 굴곡 위에 부스러진 알갱이. 밟혀 다져진 자리는 매끈하고 그 사이는 거칠다
rough = np.clip(0.55 + 0.35 * mid, 0.15, 1.2)
height = big * 0.0040 + mid * 0.0022 + (small * 0.0011 + fine * 0.0007) * rough
soil = 0.50 + 0.07 * big + 0.09 * mid + 0.07 * small + 0.075 * fine * rough
# 마른 흙의 가는 금: 두 노이즈가 같아지는 자리를 따라 난다
c1, c2 = band(6.0, 14.0), band(16.0, 40.0)
crack = np.exp(-((c1 + 0.35 * c2) / 0.045) ** 2) * np.clip(0.2 + 0.6 * big, 0, 1)
height -= crack * 0.0022
soil -= crack * 0.16

stone = np.zeros((N, N), np.float32)
top = np.full((N, N), -1.0, np.float32)


def draw(cx, cy, a, b, ang, sink, tone):
    r = int(np.ceil(a)) + 2
    X, Y = np.meshgrid(np.arange(-r, r + 1), np.arange(-r, r + 1), indexing="xy")
    c, s = np.cos(ang), np.sin(ang)
    # 깨진 돌이라 둥글지 않다: 각도마다 반지름을 조금씩 달리한다
    th = np.arctan2(Y, X)
    wob = 1.0 + 0.10 * np.sin(3 * th + ang * 5) + 0.07 * np.sin(5 * th + ang * 11)
    u, v = (X * c + Y * s) / (a * wob), (-X * s + Y * c) / (b * wob)
    d2 = u * u + v * v
    prof = np.power(np.clip(1.0 - d2, 0, 1), 0.55) * b * PX * 0.75 - sink
    ix, iy = (int(cx) + X) % N, (int(cy) + Y) % N
    win = (d2 < 1.0) & (prof > 0.0005) & (prof > top[iy, ix])
    top[iy[win], ix[win]] = prof[win]
    stone[iy[win], ix[win]] = tone


for (r0, r1), cover, dk in [((0.020, 0.046), 0.035, 2.2), ((0.008, 0.020), 0.085, 1.4), ((0.003, 0.008), 0.11, 0.7)]:
    area = 0.0
    while area < cover * TILE_M ** 2:
        cx, cy = rng.random(2) * N
        if rng.random() > 1.0 / (1.0 + np.exp(-dk * (mid[int(cy), int(cx)] * 0.6 - big[int(cy), int(cx)] * 0.6 - 0.2))) * 1.4:
            continue
        rad = r0 + (r1 - r0) * rng.random() ** 1.8
        el = 1.0 + 0.7 * rng.random()
        a, b = rad / PX * np.sqrt(el), rad / PX / np.sqrt(el)
        tone = np.clip(rng.normal(0.62, 0.15), 0.28, 1.0)
        draw(cx, cy, a, b, rng.random() * np.pi, b * PX * 0.75 * rng.uniform(0.1, 0.55), tone)
        area += np.pi * rad * rad * 0.8
has = top > 0
stone = np.where(has, np.clip(stone + fine * 0.035 + small * 0.03, 0.25, 1.0), 0.0)
height = np.where(has, height + np.maximum(top, 0), height)

# 지푸라기와 잔가지: 가늘고 옅은 줄
straw = np.zeros((N, N), np.float32)
for _ in range(150):
    cx, cy = rng.random(2) * N
    L, ang, bend = rng.uniform(0.02, 0.07) / PX, rng.random() * np.pi, rng.normal(0, 0.25)
    t = np.linspace(-0.5, 0.5, int(L * 2) + 2)
    x, y = cx + np.cos(ang + bend * t) * t * L, cy + np.sin(ang + bend * t) * t * L
    straw[y.round().astype(int) % N, x.round().astype(int) % N] = rng.uniform(0.5, 1.0)
soil += straw * 0.22 * (~has)
height += straw * 0.0008

blur = np.real(ifft2(fft2(height) * np.exp(-(k / 26.0) ** 2)))
cav = np.clip(0.62 + (height - blur) / 0.010, 0, 1)
gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * PX)
gy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / (2 * PX)
nz = 1.0 / np.sqrt(1 + gx * gx + gy * gy)

out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "assets" / "ground"
out.mkdir(parents=True, exist_ok=True)
save = lambda a, n: Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(out / n, optimize=True)
save(np.stack([soil, stone, cav], -1), "dirt_col.png")
save(np.stack([-gx * nz, gy * nz, nz], -1) * 0.5 + 0.5, "dirt_nrm.png")
print(f"돌이 덮은 넓이 {has.mean() * 100:.1f}%", out)
