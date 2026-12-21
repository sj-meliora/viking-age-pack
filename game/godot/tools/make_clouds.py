"""하늘의 구름 텍스처를 만든다 (game/godot/assets/sky/clouds.png).

이어 붙여도 이음매가 없는(타일) 512 x 512 그림이다. 채널마다 쓰임이 다르다.
- R: 구름의 덩어리. 큰 얼룩(덮는 정도)에 뭉게구름의 둥근 덩이(워리 노이즈를 뒤집은 것)를 여러 크기로 겹쳤다.
- G: 가장자리를 갉아 내는 잔 노이즈.
- B: 큰 얼룩만 (구름 그림자와 먼 하늘에 쓴다).
하늘 셰이더(shaders/sky.gdshader)가 R에서 문턱값을 잘라 구름을 만들고, 문턱값을 바꿔 덮는 정도를 정한다.
(Claude가 정한 결정, game/README.md)

쓰는 법: python3 game/godot/tools/make_clouds.py [출력 경로]
"""
import sys
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

N = 512
rng = np.random.default_rng(31)


def spectral(beta, fmin=1.0, fmax=None):
    """주기 경계(타일)를 가진 무작위 장. 진폭이 주파수^-beta로 줄어든다."""
    fx = np.fft.fftfreq(N) * N
    f = np.sqrt(fx[None, :] ** 2 + fx[:, None] ** 2)
    amp = np.where(f >= fmin, (f + 1e-9) ** -beta, 0.0)
    if fmax is not None:
        amp *= np.exp(-(f / fmax) ** 2)
    ph = rng.normal(size=(N, N)) + 1j * rng.normal(size=(N, N))
    n = np.real(np.fft.ifft2(amp * ph))
    return (n - n.mean()) / n.std()


def worley(cells):
    """주기 경계의 워리 노이즈: 가장 가까운 점까지의 거리(0~1로 맞춤)."""
    pts = rng.random((cells * cells, 2)) * N
    tree = cKDTree(pts, boxsize=N)
    yy, xx = np.mgrid[0:N, 0:N] + 0.5
    d, _ = tree.query(np.stack([xx.ravel(), yy.ravel()], 1))
    d = d.reshape(N, N)
    return np.clip(d / np.percentile(d, 99.5), 0, 1)


def norm01(a):
    lo, hi = np.percentile(a, 0.5), np.percentile(a, 99.5)
    return np.clip((a - lo) / (hi - lo), 0, 1)


big = spectral(2.2, fmin=1.0, fmax=6.0)            # 구름이 모이는 큰 얼룩
puff = (1 - worley(14)) ** 1.5 * 0.50 + (1 - worley(30)) ** 1.5 * 0.32 + (1 - worley(60)) * 0.18
warp = spectral(1.6, fmin=2.0, fmax=40.0) * 0.05
base = norm01(big * 0.22 + puff * 1.6 + warp)
detail = norm01(spectral(1.7, fmin=6.0) * 0.7 + (1 - worley(90)) * 0.5)
broad = norm01(big)

img = np.stack([base, detail, broad], -1)
out = sys.argv[1] if len(sys.argv) > 1 else "game/godot/assets/sky/clouds.png"
Image.fromarray((img * 255 + 0.5).astype(np.uint8), "RGB").save(out, optimize=True)
print(out, img.shape, [round(float(np.mean(img[..., i])), 3) for i in range(3)])
