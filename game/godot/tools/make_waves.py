"""물의 잔물결 그림을 만든다 (game/godot/assets/water/waves.png).

바람이 만드는 물결의 스펙트럼(필립스 스펙트럼에 방향의 퍼짐 cos^4)으로 높이를 만들고, 그 기울기를 그림에 담는다.
마루가 바람에 수직으로 길게 이어지고, 이어 붙여도 이음매가 없다(주기 경계). 물의 셰이더(shaders/water.gdshader)가
이 그림을 두 크기로 흘려 겹쳐서 잔물결을 만든다.

- R: 바람 방향(그림의 u, 세계의 x)의 기울기, G: 그에 수직(그림의 v, 세계의 z)의 기울기.
  0.5가 기울기 0이고, 0과 1이 기울기의 RMS(바람 방향과 수직 방향을 합한 값)의 ±4배다.
- B: 물거품의 그물. 거품이 덮는 몫이 d일 때 값이 1 - d보다 큰 자리에 거품이 있다(값이 0~1에 고르게 퍼져 있어서 덮는 몫이 d와 같다).
  옅으면 방울의 벽만 가는 그물로 남고, 짙어지면 구멍이 작아진다. 셰이더는 이 한 장을 2.4 m로 읽는다 (#32).
- 한 장이 덮는 넓이는 셰이더가 정한다. 그림 안의 물결은 한 장 폭의 1/64부터 1/3까지의 파장이다.

(Claude가 정한 결정, game/README.md)

쓰는 법: python3 game/godot/tools/make_waves.py [출력 경로]
"""
import sys

import numpy as np
from PIL import Image

N = 512
rng = np.random.default_rng(11)

k = np.fft.fftfreq(N) * N  # 한 장 폭에 들어가는 파의 수
kx, ky = np.meshgrid(k, k, indexing="xy")
kk = np.hypot(kx, ky)
kk[0, 0] = 1.0

# 필립스 스펙트럼: P(k) ~ exp(-1/(kL)^2) / k^4 * cos^4(바람과의 각). 가장 긴 파장은 한 장의 1/3, 가장 짧은 파장은 1/64.
L = 1.0 / 7.0  # 바람이 키우는 파장의 크기 (한 장 폭의 비율)
ph = np.exp(-1.0 / (kk * L) ** 2) / kk ** 4
cosw = kx / kk
ph *= np.abs(cosw) ** 4 + 0.08  # 바람에 수직인 물결도 조금 있다
ph *= np.exp(-(kk / 64.0) ** 2)  # 아주 짧은 물결은 지운다 (밉맵과 화소에서 떨지 않게)
ph[kk < 3.0] = 0.0
ph[0, 0] = 0.0

h_hat = np.sqrt(ph) * (rng.normal(size=(N, N)) + 1j * rng.normal(size=(N, N)))
sx = np.real(np.fft.ifft2(1j * kx * h_hat))
sy = np.real(np.fft.ifft2(1j * ky * h_hat))
rms = np.sqrt((sx ** 2 + sy ** 2).mean())
sx /= rms
sy /= rms
print("바람 방향 RMS %.2f, 수직 RMS %.2f (합의 RMS를 1로 맞춤)" % (sx.std(), sy.std()))

def foam_net():
    """방울이 서로 붙어 생기는 그물 (크기가 다른 보로노이의 벽을 겹친다). 이어 붙여도 이음매가 없다."""
    from scipy.spatial import cKDTree
    r = np.random.default_rng(12)
    y, x = np.meshgrid(np.arange(N) / N, np.arange(N) / N, indexing="ij")
    # 방울의 벽이 자로 그은 듯 곧지 않게 자리를 조금 민다
    def wobble(seed, f, a):
        q = np.random.default_rng(seed)
        h = np.where((kk > f * 0.5) & (kk < f * 2.0), 1.0 / kk, 0.0) * np.exp(2j * np.pi * q.random((N, N)))
        h[0, 0] = 0.0
        w = np.real(np.fft.ifft2(h))
        return w / w.std() * a
    x = x + wobble(13, 9, 0.008)
    y = y + wobble(14, 9, 0.008)
    net = np.zeros((N, N))
    for cells, width, gain in ((11, 0.20, 1.0), (27, 0.26, 0.80), (62, 0.40, 0.55)):  # 22 cm, 9 cm, 4 cm의 방울
        g = (np.stack(np.meshgrid(np.arange(cells), np.arange(cells)), -1).reshape(-1, 2) + r.random((cells * cells, 2)) * 0.95) / cells
        d, _ = cKDTree(np.mod(g, 1.0), boxsize=1.0).query(np.mod(np.stack([x, y], -1).reshape(-1, 2), 1.0), k=2)
        wall = np.clip(1.0 - (d[:, 1] - d[:, 0]) * cells / width, 0.0, 1.0).reshape(N, N)
        net = np.maximum(net, wall * gain) + wall * 0.15
    net = net + wobble(15, 5, 0.12) + wobble(16, 60, 0.05)
    net = np.real(np.fft.ifft2(np.fft.fft2(net) * np.exp(-(kk / 170.0) ** 2)))
    rank = np.empty(N * N)
    rank[np.argsort(net, axis=None)] = (np.arange(N * N) + 0.5) / (N * N)
    return rank.reshape(N, N)

enc = lambda s: np.clip(0.5 + s / 8.0, 0.0, 1.0)
img = np.zeros((N, N, 3), np.float64)
img[..., 0] = enc(sx)
img[..., 1] = enc(sy)
img[..., 2] = foam_net()
out = sys.argv[1] if len(sys.argv) > 1 else "game/godot/assets/water/waves.png"
Image.fromarray((img * 255 + 0.5).astype(np.uint8)).save(out)
print("saved", out, "잘린 화소 비율 %.5f" % ((np.abs(sx) > 4).mean() + (np.abs(sy) > 4).mean()))
