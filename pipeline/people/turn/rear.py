#!/usr/bin/env python3
"""뒤에서 보이는 머리카락을 마무리한다. 도는 영상은 정면에서 왼쪽 옆까지라서 뒤를 보지 못한다.

실행: python3 pipeline/people/turn/rear.py <설정.json> <모형 폴더>      (pinna.py와 back.py, wrap.py 다음에 한 번만)

1. 관처럼 두른 땋은 머리의 뒤쪽 면은 어느 장에도 없어서 어둡게 남는다. 같은 자리의 앞쪽 면을 앞뒤로 뒤집어 옮긴다.
2. 흘러내린 뒷머리의 색을 뒷모습의 그림 쪽으로 옮긴다. 옆으로 돌수록 영상의 색으로 돌아가서 이음매가 없다.
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import GL  # noqa: E402
import conf  # noqa: E402
import raster as R  # noqa: E402
from paint import texels  # noqa: E402

smooth = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a + 1e-9), 0, 1))


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o = cfg["turn"]["rear"]; hz, tx = np.load(os.path.join(work, "hair.npz")), np.load(os.path.join(work, "tex.npz")); f = os.path.join(work, "hair.png"); img = np.asarray(Image.open(f).convert("RGBA")).copy(); n = img.shape[0]

    def at(g, pick=None):
        v, t, uv = hz[g + ".v"].astype(float), hz[g + ".t"], tx[g + ".uv"]
        if pick is not None: t, uv = t[pick], uv[pick]
        N = R.vnormals(v, t); N = np.where(np.isfinite(N), N, 0); td, w = texels(GL(n, n, 1), uv, n); y, x = np.nonzero(td >= 0); t = t[td[y, x]]; w = w[y, x][..., None]; nn = (N[t] * w).sum(1); return y, x, (v[t] * w).sum(1), nn / (np.linalg.norm(nn, axis=1)[:, None] + 1e-9), td

    def edge(td):
        d, ij = nd.distance_transform_edt(td < 0, return_indices=True); k = (d > 0) & (d < 5); img[k, :3] = img[ij[0][k], ij[1][k], :3]

    for g in ("braid_l", "braid_r"):
        y, x, p, nn, td = at(g); s = np.sign(np.median(p[:, 0])); see = np.maximum(-nn[:, 1], nn[:, 0] * s)      # 영상이 똑바로 본 정도
        a = np.arctan2(p[:, 2] - o["center"], p[:, 0] * s); b = np.digitize(a, np.linspace(a.min(), a.max(), 60)); mid = nd.gaussian_filter1d(np.array([np.median(p[b == i, 1]) if (b == i).any() else np.nan for i in range(1, 61)]), 2, mode="nearest"); mid = np.where(np.isfinite(mid), mid, np.nanmedian(mid))[b - 1]
        good = see > o["seen"][1]; k = see < o["seen"][1]; q = p[k].copy(); q[:, 1] = 2 * mid[k] - q[:, 1]; i = cKDTree(p[good]).query(q)[1]; e = (1 - smooth(see[k], *o["seen"]))[:, None]; c = img[y[good], x[good], :3].astype("f4")[i] * o["dim"]; img[y[k], x[k], :3] = (img[y[k], x[k], :3] * (1 - e) + c * e).clip(0, 255); edge(td); print("%s: 뒤쪽 면 %.0f%%를 앞쪽 무늬로 채움" % (g, k.mean() * 100))
    if "tone" in o:
        y, x, p, nn, td = at("fall", hz["fall.inner"][hz["fall.t"]].min(1) < .5); a = np.degrees(np.arctan2(np.abs(p[:, 0]), p[:, 1] - o["axis"])); e = (1 - smooth(a, *o["turn"]))[:, None]; img[y, x, :3] = (img[y, x, :3] * (1 - e + e * np.array(o["tone"]))).clip(0, 255); edge(td); print("뒷머리의 색에 곱한 값", o["tone"], "화소", int((e > .5).sum()))
    Image.fromarray(img).save(f)


if __name__ == "__main__":
    main()
