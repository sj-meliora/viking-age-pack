"""물의 잔물결 그림을 만든다 (game/godot/assets/water/waves.png).

바람이 만드는 물결의 스펙트럼(필립스 스펙트럼에 방향의 퍼짐 cos^4)으로 높이를 만들고, 그 기울기를 그림에 담는다.
마루가 바람에 수직으로 길게 이어지고, 이어 붙여도 이음매가 없다(주기 경계). 물의 셰이더(shaders/water.gdshader)가
이 그림을 두 크기로 흘려 겹쳐서 잔물결을 만든다.

- R: 바람 방향(그림의 u, 세계의 x)의 기울기, G: 그에 수직(그림의 v, 세계의 z)의 기울기.
  0.5가 기울기 0이고, 0과 1이 기울기의 RMS(바람 방향과 수직 방향을 합한 값)의 ±4배다.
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

enc = lambda s: np.clip(0.5 + s / 8.0, 0.0, 1.0)
img = np.zeros((N, N, 3), np.float64)
img[..., 0] = enc(sx)
img[..., 1] = enc(sy)
img[..., 2] = 0.5
out = sys.argv[1] if len(sys.argv) > 1 else "game/godot/assets/water/waves.png"
Image.fromarray((img * 255 + 0.5).astype(np.uint8)).save(out)
print("saved", out, "잘린 화소 비율 %.5f" % ((np.abs(sx) > 4).mean() + (np.abs(sy) > 4).mean()))
