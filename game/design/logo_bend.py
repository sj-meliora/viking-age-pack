"""로고의 두 용머리를 글자 쪽으로 휜다. 가운데의 글자와 도끼는 그대로 둔다 (#100).

쓰는 법: python3 game/design/logo_bend.py <초록 바탕의 그림> <나갈 PNG> [위쪽의 이동] [아래쪽의 이동]
자리는 그림의 폭을 2000으로 본 단위다. 줄마다 가로로만 옮긴다: 머리는 통째로 옮기고, 선체는 글자에 가까울수록 덜 옮긴다.
"""
import sys

import numpy as np
from PIL import Image

src, out = sys.argv[1:3]
top = float(sys.argv[3]) if len(sys.argv) > 3 else 175.0
low = float(sys.argv[4]) if len(sys.argv) > 4 else 100.0
raw = Image.open(src).convert("RGB")
a = np.asarray(raw).astype(float) / 255
r, g, b = a[..., 0], a[..., 1], a[..., 2]
al = np.clip(1 - (np.clip(g - np.maximum(r, b), 0, 1) - .06) / .62, 0, 1)
H, W = al.shape
yy, xx = np.mgrid[0:H, 0:W]
al[(xx > W * .94) & (yy > H * .85)] = 0  # 귀퉁이의 표시
im = np.dstack([r, np.minimum(g, np.maximum(r, b)), b, al])
im[..., :3] *= im[..., 3:]  # 가장자리에 바탕색이 번지지 않게 투명도를 곱해 두고 옮긴다
k = W / 2000
half = W // 2


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def bend(h):
    o = np.empty_like(h)
    x = np.arange(h.shape[1]) / k
    for i in range(H):
        y = i / k
        up = 1 - smooth((y - 230) / 230)                      # 1이면 머리, 0이면 선체
        head = np.interp(x, [0, 312, 508], [1, 1, 0])          # 목의 오른쪽부터 도끼날 앞까지 풀어 준다
        hull = np.interp(x, [0, 130, 384], [1, 1, 0])
        s = low + (top - low) * (1 - smooth((y - 90) / 420))
        to = x + s * (up * head + (1 - up) * hull)
        to = np.maximum.accumulate(to)
        for c in range(4):
            o[i, :, c] = np.interp(x, to, h[i, :, c], left=0)
    return o


im[:, :half] = bend(im[:, :half])
im[:, W - half:] = bend(im[:, W - half:][:, ::-1])[:, ::-1]
im[..., :3] /= np.maximum(im[..., 3:], 1e-4)
# 자루에 남은 갈색을 식힌다. 붉은 칠은 남긴다
c = im[..., :3] * 255
light = c.mean(2, keepdims=True)
warm = np.clip((c[..., :1] - c[..., 2:3]) / 22, 0, 1) * (1 - np.clip((c[..., :1] - c[..., 1:2] - 22) / 20, 0, 1))
im[..., :3] = (c + (light * np.array([.97, 1, 1.05]) - c) * warm * .6) / 255
o = Image.fromarray((np.clip(im, 0, 1) * 255).round().astype("uint8"), "RGBA")
o = o.crop(o.getchannel("A").point(lambda v: 255 if v > 12 else 0).getbbox())
o.save(out)
print(o.size)
