#!/usr/bin/env python3
"""뒤를 향한 머리카락의 자리를 텍스처 위에 적는다. export.py가 그 자리의 채도만 뒷모습 사진에 맞춘다.

실행: python3 pipeline/people/turn/mane.py <설정.json> <모형 폴더> <mane.npz>

색은 정면과 44도, 80도에서만 사진과 영상에 맞췄다(ingame.py). 뒷머리는 어느 각도에서도 보이지 않아서 맞춘 적이 없고, 뒷모습 사진보다 채도가 15~20% 낮아 잿빛으로 보였다 (2026-12-26).
설정: turn.mane = around [바꾸기 시작하는 방향, 다 바꾸는 방향](정면 0도, 뒤 180도), braid [땋은 관의 면이 뒤를 보는 정도, 다 바꾸는 정도](면의 방향의 y), size, soft (번지게 하는 화소). 축은 turn.twin.axis를 쓴다.
"""
import os
import sys

import numpy as np
from scipy import ndimage as nd

from common import GL
import conf
from paint import texels
from twin import step


def main():
    cfg = conf.load(sys.argv[1]); work, dst = sys.argv[2:4]; o, ax = cfg["turn"]["mane"], cfg["turn"]["twin"]["axis"]; h, tx = (np.load(os.path.join(work, n)) for n in ("hair.npz", "tex.npz")); n = o["size"]; W = np.zeros((n, n), "f4"); on = np.zeros((n, n), bool); gl = GL(n, n, 1)
    t, v, uv = h["fall.t"], h["fall.v"], tx["fall.uv"]; m = int(np.prod(cfg["turn"]["front"]["grid"]))
    for k in ((t < m).all(1), (t >= m).all(1)):
        td, bc = texels(gl, uv[k], n); y, x = np.nonzero(td >= 0); X = (v[t[k][td[y, x]]] * bc[y, x][..., None]).sum(1); W[y, x] = step(np.abs(np.degrees(np.arctan2(X[:, 0] - ax[0], -(X[:, 1] - ax[1])))), *o["around"]); on[y, x] = True
    B = np.zeros((n, n), "f4"); seen = np.zeros((n, n), bool)
    for q in ("braid_l", "braid_r", "knot"):                 # 땋은 관은 뒤를 보는 면만 고른다. 앞과 옆에서 보이는 면은 이미 맞췄다
        t, v, uv = h[q + ".t"], h[q + ".v"], tx[q + ".uv"]; g = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]); N = np.zeros_like(v, dtype=float)
        for c in range(3): np.add.at(N, t[:, c], g)
        N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12; N *= np.sign((N[:, 2] * (v[:, 2] - v[:, 2].mean())).sum()); td, bc = texels(gl, uv, n); y, x = np.nonzero(td >= 0); w = step((N[t[td[y, x]], 1] * bc[y, x]).sum(1), *o["braid"]); B[y, x] = np.maximum(B[y, x], w); seen[y, x] = True
    def spread(W, on, soft): d, (iy, ix) = nd.distance_transform_edt(~on, return_indices=True); return nd.gaussian_filter(np.where(d > 6, 0, W[iy, ix]), soft)
    W = spread(W, on, o["soft"]); B = spread(B, seen, 1.5); np.savez_compressed(dst, w=(W * 255).round().astype("u1"), braid=(B * 255).round().astype("u1")); print("땋은 관의 뒤쪽 면: 화소의 %.1f%%" % (100 * (B > .5).sum() / max(seen.sum(), 1))); print("뒤를 향한 머리카락: 화소의 %.1f%%, 저장 %s %d KB" % (100 * (W > .5).mean(), dst, os.path.getsize(dst) // 1024))


if __name__ == "__main__":
    main()
