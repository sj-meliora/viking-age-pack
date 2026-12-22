"""먼 벽의 바위에 덧입히는 벼랑의 그림을 만든다 (game/godot/assets/ground/cliff.png).

먼 벽은 위에서 내려다본 2 m/화소의 상세 지도로 빛과 색을 받는다. 가파른 벽에서는 한 화소가 세로로 3~8배 늘어나서,
독립 평가자 여럿이 "붓으로 문지른 것 같다", "벼랑의 면과 턱과 틈이 없다"고 했다. 그래서 벽을 옆에서 본 그림을 따로 만들어
세 방향 투영으로 덧입힌다. 한 장이 128 m 사방이고(12.5 cm/화소), 이어 붙여도 이음매가 없다.

편마암의 벼랑은 세로로 긴 판으로 갈라지고, 판마다 조금씩 다른 쪽을 보고, 판 사이의 틈과 턱에 그늘과 풀이 있다.
  R, G: 겉면의 기울기 (오른쪽, 위쪽) 0.5가 0
  B: 밝기 (판마다의 색, 틈의 그늘, 물이 흐른 줄) 0.5가 1배
  A: 풀이 앉는 턱 (위를 보는 자리)

(Claude가 정한 결정, game/README.md)

쓰는 법: python3 game/godot/tools/make_cliff.py [출력 폴더 (기본: game/godot/assets/ground)]
"""
import sys
from pathlib import Path

import numpy as np
from numpy.fft import fft2, fftfreq, ifft2
from PIL import Image

N = 1024
TILE_M = 128.0
PX = TILE_M / N
rng = np.random.default_rng(23)
kx, ky = np.meshgrid(fftfreq(N) * N, fftfreq(N) * N)  # 한 장에 몇 번 되풀이되는지


def field(cx, cy, slope=0.0):
    """가로 cx번, 세로 cy번까지의 무늬만 남긴 노이즈 (평균 0, 표준편차 1)"""
    r2 = (kx / cx) ** 2 + (ky / cy) ** 2
    f = np.real(ifft2(fft2(rng.normal(size=(N, N))) * np.exp(-r2) * (1.0 + r2) ** slope))
    return (f - f.mean()) / f.std()


yy, xx = np.mgrid[0:N, 0:N] * PX  # 그림의 아래로 갈수록 y가 크다(벽에서는 아래쪽)


def blocks(nu, nv, warp_u, warp_v, tilt, amp):
    """세로 틈(한 장에 nu줄)과 줄마다 어긋난 가로 틈(nv줄)으로 갈라진 바위 판.
    돌려주는 값: 높이, 세로 틈까지의 거리(m), 가로 틈까지의 거리(m), 판마다의 난수"""
    w, h = TILE_M / nu, TILE_M / nv
    # 틈의 간격이 고르지 않게 좌표를 천천히 늘이고 줄인다
    u = (xx + warp_u * field(5, 2.5) + warp_u * 0.16 * field(16, 9)) / w
    i = np.floor(u).astype(int)
    fu = u - i
    r_col = rng.random((nu, 3))[i % nu]
    v = (yy + warp_v * field(3.5, 6) + warp_v * 0.14 * field(14, 18)) / h + r_col[..., 0]
    jj = np.floor(v).astype(int)
    fv = v - jj
    rnd = rng.random((nu, nv, 5))[i % nu, jj % nv]
    gx = (rnd[..., 0] - 0.5) * 2 * tilt
    gy = (rnd[..., 1] - 0.60) * 2 * tilt      # 앞으로 기운 판이 조금 많다
    z = gx * (fu - 0.5) * w + gy * (fv - 0.5) * h * 0.6 + (rnd[..., 2] - 0.5) * amp + (r_col[..., 1] - 0.5) * amp
    return z, np.minimum(fu, 1 - fu) * w, np.minimum(fv, 1 - fv) * h, rnd[..., 3]


z1, u1, v1, t1 = blocks(6, 3, 3.6, 5.0, 0.20, 3.2)
z2, u2, v2, t2 = blocks(16, 9, 1.7, 2.4, 0.24, 1.3)
z3, u3, v3, t3 = blocks(40, 30, 0.7, 1.0, 0.20, 0.35)
fresh = np.clip(0.5 + field(5, 4) * 0.6, 0, 1)    # 매끈하게 떨어져 나간 자리에는 잔 틈이 적다
z = z1 + z2 * (0.45 + 0.55 * fresh) + z3 * fresh
z += field(30, 22, 0.7) * 0.16
crack = (np.exp(-(u1 / 0.5) ** 2) * 0.9 + np.exp(-(v1 / 0.4) ** 2) * 0.6
         + (np.exp(-(u2 / 0.28) ** 2) * 0.6 + np.exp(-(v2 / 0.24) ** 2) * 0.35) * (0.35 + 0.65 * fresh)
         + np.exp(-(u3 / 0.16) ** 2) * 0.16 * fresh)
z -= crack * 0.5

zs = np.real(ifft2(fft2(z) * np.exp(-((kx ** 2 + ky ** 2) / 260.0 ** 2))))
gx = (np.roll(zs, -1, 1) - np.roll(zs, 1, 1)) / (2 * PX)
gy = -(np.roll(zs, -1, 0) - np.roll(zs, 1, 0)) / (2 * PX)  # 위쪽이 +
low = np.real(ifft2(fft2(z) * np.exp(-((kx ** 2 + ky ** 2) / 22.0 ** 2))))
cav = np.clip((z - low) / 2.2, -1, 1)

# 밝기: 판마다의 색, 오목한 곳의 그늘, 틈, 위에서 아래로 물이 흐른 어두운 줄
streak = np.clip(field(42, 2.2) - 0.7, 0, 2) * np.clip(0.5 + field(5, 4) * 0.5, 0, 1)
tone = 0.5 + (t1 - 0.5) * 0.16 + (t2 - 0.5) * 0.14 + (t3 - 0.5) * 0.10 + cav * 0.20 - np.clip(crack, 0, 1) * 0.20 - streak * 0.13 + field(120, 110) * 0.02
# 턱: 겉면이 위를 보는 자리와 판의 위쪽 모서리
ledge = np.clip((np.real(ifft2(fft2(-gy) * np.exp(-((kx ** 2 + ky ** 2) / 90.0 ** 2)))) - 0.10) / 0.35, 0, 1)
ledge *= np.clip(0.55 + field(8, 8) * 0.5, 0, 1)

lim = 1.2
out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "assets" / "ground"
im = np.stack([np.clip(gx / lim, -1, 1) * 0.5 + 0.5, np.clip(gy / lim, -1, 1) * 0.5 + 0.5, np.clip(tone, 0, 1), ledge], -1)
Image.fromarray((np.clip(im, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(out / "cliff.png", optimize=True)
print(f"기울기 표준편차 {gx.std():.3f} {gy.std():.3f}, 밝기 {tone.mean():.3f}±{tone.std():.3f}, 턱 {ledge.mean():.3f}", out)
