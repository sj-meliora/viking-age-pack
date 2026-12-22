"""물가의 자갈 그림을 만든다 (game/godot/assets/ground/pebbles_*.png).

피요르드의 물가는 모래가 아니라 물에 닳아 둥글어진 돌이다. 잔자갈(지름 1~3 cm)이 바닥을 덮고, 그 사이에 중간 돌(3~7 cm)과
굵은 돌(7~17 cm)이 섞인다. 굵은 돌은 모여 있는 자리와 드문 자리가 있다(참고 그림 farm-summer.jpg, work-fishing.jpg).
한 장이 2 m 사방을 덮고(2 mm/화소), 이어 붙여도 이음매가 없다(돌을 가장자리 너머로도 그린다).

- pebbles_col.png  R: 돌마다의 밝기(0~1), G: 틈의 깊이(0이 틈, 1이 돌의 꼭대기), B: 돌마다의 빛깔(0 푸른 잿빛, 1 갈색)
- pebbles_nrm.png  노멀 맵(OpenGL 방식, 위가 +y)

(Claude가 정한 결정, game/README.md)

쓰는 법: python3 game/godot/tools/make_pebbles.py [출력 폴더 (기본: game/godot/assets/ground)]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

N = 1024
TILE_M = 2.0
PX = TILE_M / N  # 화소 하나의 크기(m)
rng = np.random.default_rng(7)

height = np.full((N, N), -1.0, np.float32)  # 돌의 높이(m), 없는 곳은 -1
tone = np.zeros((N, N), np.float32)
hue = np.zeros((N, N), np.float32)

def draw(cx, cy, a, b, ang, h0, t, hh):
    """중심(cx, cy, 화소)에 긴반지름 a, 짧은반지름 b(화소)의 둥근 돌을 그린다. 가장자리 너머는 감아서 그린다."""
    r = int(np.ceil(a)) + 2
    xs = np.arange(-r, r + 1)
    X, Y = np.meshgrid(xs, xs, indexing="xy")
    c, s = np.cos(ang), np.sin(ang)
    u = (X * c + Y * s) / a
    v = (-X * s + Y * c) / b
    d2 = u * u + v * v
    inside = d2 < 1.0
    # 닳은 돌: 가운데는 평평하고 가장자리에서 둥글게 떨어진다
    prof = np.where(inside, np.power(np.clip(1.0 - d2, 0, 1), 0.45), -1.0)
    z = np.where(inside, h0 + prof * b * PX * 0.9, -1.0)
    ix = (int(round(cx)) + X) % N
    iy = (int(round(cy)) + Y) % N
    cur = height[iy, ix]
    win = inside & (z > cur)
    height[iy[win], ix[win]] = z[win]
    tone[iy[win], ix[win]] = t
    hue[iy[win], ix[win]] = hh

# 돌을 크기의 무리(굵은 돌, 중간 돌, 잔돌)로 나눠 큰 것부터 놓는다. 작은 돌은 큰 돌 사이의 틈을 메운다.
# 굵은 돌은 한 장 안에서도 모여 있는 자리와 드문 자리가 있다(낮은 주파수의 밀도 지도).
from numpy.fft import fft2, ifft2, fftfreq
k = np.hypot(*np.meshgrid(fftfreq(N), fftfreq(N)))
def field(cut, seed_rng):
    f = np.real(ifft2(fft2(seed_rng.normal(size=(N, N))) * np.exp(-(k * N / cut) ** 2))).astype(np.float32)
    return (f - f.mean()) / f.std()
dens = field(3.0, rng)  # 한 장(2 m)에 두세 덩어리
CLASSES = [  # (반지름의 범위 m, 덮을 넓이의 비율, 밀도 지도를 따르는 세기)
    ((0.035, 0.085), 0.32, 1.6),
    ((0.016, 0.035), 0.55, -0.6),
    ((0.005, 0.016), 0.75, 0.0),
]
count = 0
for (r0, r1), cover, dk in CLASSES:
    area = 0.0
    target = cover * TILE_M * TILE_M
    while area < target:
        cx, cy = rng.random() * N, rng.random() * N
        pd = 1.0 / (1.0 + np.exp(-dk * dens[int(cy) % N, int(cx) % N]))
        if rng.random() > pd * 1.6:
            continue
        if r0 > 0.01 and height[int(cy) % N, int(cx) % N] > -0.5 and rng.random() < 0.85:
            continue  # 굵은 돌과 중간 돌은 대개 다른 돌 위에 겹쳐 놓지 않는다 (둘로 잘린 돌처럼 보인다)
        rad = r0 + (r1 - r0) * rng.random() ** 1.7
        elong = 1.0 + 0.8 * rng.random()
        a = rad / PX * np.sqrt(elong)
        b = rad / PX / np.sqrt(elong)
        ang = rng.random() * np.pi
        h0 = rng.normal(0.0, 0.004) - 0.45 * b * PX
        t = np.clip(rng.normal(0.5, 0.19), 0.04, 0.98)
        if rng.random() < 0.09:
            t = np.clip(t + 0.3, 0, 1)  # 밝은 화강암
        elif rng.random() < 0.07:
            t = t * 0.45  # 검은 현무암
        hh = np.clip(rng.normal(0.35, 0.22), 0.0, 1.0)
        draw(cx, cy, a, b, ang, h0, t, hh)
        area += np.pi * rad * rad
        count += 1

# 틈: 돌이 없는 곳은 잔자갈과 굵은 모래
empty = height < -0.5
fine = rng.random((N, N)).astype(np.float32)
grit = np.real(ifft2(fft2(rng.normal(size=(N, N))) * np.exp(-(k * N / 180.0) ** 2))).astype(np.float32)
grit = (grit - grit.mean()) / grit.std()
base = -0.012 + grit * 0.0015
height = np.where(empty, base, np.maximum(height, base))
tone = np.where(empty, 0.32 + 0.12 * fine, tone)
hue = np.where(empty, 0.45, hue)

# 돌 표면의 잔결(얼룩과 작은 구멍)
spot = np.real(ifft2(fft2(rng.normal(size=(N, N))) * np.exp(-(k * N / 260.0) ** 2))).astype(np.float32)
spot = (spot - spot.mean()) / spot.std()
tone = np.clip(tone + spot * 0.035 * (~empty), 0, 1)
height = height + spot * 0.0002 * (~empty)

# 틈의 깊이: 주변(약 4 cm)보다 얼마나 낮은가
blur = np.real(ifft2(fft2(height) * np.exp(-(k * N / 30.0) ** 2))).astype(np.float32)
cav = np.clip(0.5 + (height - blur) / 0.02, 0, 1)

# 노멀: 주기 경계로 기울기를 잰다
gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * PX)
gy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / (2 * PX)
nz = 1.0 / np.sqrt(1 + gx * gx + gy * gy)
nx, ny = -gx * nz, gy * nz  # 그림의 아래가 +v라서 y를 뒤집는다 (OpenGL 방식)

out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "assets" / "ground"
out.mkdir(parents=True, exist_ok=True)
col = np.stack([tone, cav, hue], -1)
Image.fromarray((col * 255 + 0.5).astype(np.uint8)).save(out / "pebbles_col.png", optimize=True)
nrm = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], -1)
Image.fromarray((np.clip(nrm, 0, 1) * 255 + 0.5).astype(np.uint8)).save(out / "pebbles_nrm.png", optimize=True)
print(f"돌 {count}개, 틈 {empty.mean() * 100:.1f}%", out)
