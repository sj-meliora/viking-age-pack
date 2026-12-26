#!/usr/bin/env python3
"""흘러내린 머리카락의 가는 결을 영상에서 되살린다.

실행: python3 pipeline/people/turn/grain.py <설정.json> <모형 폴더> <시험대 폴더>      (rear.py와 mend.py 다음에 한 번만)

여러 장의 색을 고르게 섞으면 색은 맞지만, 장마다 1~2화소씩 어긋난 머리카락 가닥이 서로 지워져서 흐릿해진다. 그래서 색과 밝기는 이미 칠한
텍스처를 그대로 두고, 가는 결만 한 장에서 가져온다. 겉면의 자리마다 가장 똑바로 본 장을 고르되, 이웃한 자리는 같은 장을 고르게 해서 결이 끊기지
않게 한다. 장이 바뀌는 곳은 좁게 섞는다. 영상에 없는 뒤쪽은 건드리지 않는다.
"""
import sys

import numpy as np
from PIL import Image

from common import GL, cams, frame, matte, nd, os, proj, rot, signed
import conf
import light
import raster as R
import score
from paint import blur, texels

smooth = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a + 1e-9), 0, 1))


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["grain"]; P, T, UV, K, _ = score.load(cfg, work); cam = np.load(os.path.join(out, cams(out)))["P"]; lt = light.Light(os.path.join(out, "light.npz")); gl = GL()
    hz, tx = np.load(os.path.join(work, "hair.npz")), np.load(os.path.join(work, "tex.npz")); f = os.path.join(work, "hair.png"); img = np.asarray(Image.open(f).convert("RGBA")).copy(); n = img.shape[0]; isl = []
    for g in o["parts"]:
        v, t, uv = hz[g + ".v"].astype(float), hz[g + ".t"], tx[g + ".uv"]
        if g + ".inner" in hz.files: k = hz[g + ".inner"][t].min(1) < .5; t, uv = t[k], uv[k]
        N = R.vnormals(v, t); N = np.where(np.isfinite(N), N, 0); td, w = texels(GL(n, n, 1), uv, n); y, x = np.nonzero(td >= 0); t_ = t[td[y, x]]; w = w[y, x][..., None]; nn = (N[t_] * w).sum(1); X = (v[t_] * w).sum(1); k = X[:, 2] > o["above"][0]
        e1, e2 = v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]; a, b = (uv[:, 1] - uv[:, 0]) * n, (uv[:, 2] - uv[:, 0]) * n; det = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]; ok = np.abs(det) > 1e-6; du = (e1 * b[:, 1:] - e2 * a[:, 1:])[ok] / det[ok][:, None]; dv = (e2 * a[:, :1] - e1 * b[:, :1])[ok] / det[ok][:, None]
        dens = [1 / (np.median(np.linalg.norm(q, axis=1)) * 1e3) for q in (dv, du)]      # 텍스처의 화소/mm (세로, 가로)
        isl.append((g, y[k], x[k], X[k], nn[k] / (np.linalg.norm(nn[k], axis=1)[:, None] + 1e-9), td >= 0, dens)); print("%s: 화소 %d, 촘촘함 %.1f x %.1f 화소/mm" % (g, k.sum(), *dens))
    F = list(range(*o["frames"])); best = [np.zeros((len(F) * 2, len(i[1])), "f4") for i in isl]

    def view(i, low=False):
        p = cam[i]; a = np.asarray(frame(os.path.join(out, "f"), i)).astype("f4"); mt = matte(a)[2]; Q = proj(P * 1e3, p); tid, b = gl.ids_of(Q, T); z = np.where(tid >= 0, (Q[T[np.maximum(tid, 0)], 2] * b).sum(-1), 1e9)
        return p, a, a - blur(a, mt, o["blur"]) if low else None, signed(mt), nd.maximum_filter(z * (z < 1e8), 3)

    def read(v, q, r=1): return nd.map_coordinates(v, [q[:, 1] - .5, q[:, 0] - .5], order=r, mode="nearest")
    side = lambda m: np.array([-1.0, 1, 1]) if m else np.ones(3)          # 그대로 본 것(0)과, 왼쪽을 뒤집어 오른쪽에 쓴 것(1)
    for c, i in enumerate(F):                                             # 1. 자리마다 장마다 얼마나 똑바로 보이는지
        p, a, _, sd, z = view(i)
        for (_, y, x, X, N, _, _), B in zip(isl, best):
            for m in (0, 1):
                q = proj(X * side(m) * 1e3, p); cs = -((N * side(m)) @ rot(*p[:3]).T)[:, 1]; ok = (q[:, 2] < read(z, q, 0) + o["behind"]) & (read(sd, q) < -o["edge"]) & (q[:, 1] < a.shape[0] - 4); B[c + len(F) * m] = np.where(ok, np.clip(cs, 0, 1), 0) * (np.where(X[:, 0] < .01, o["mirror"], 0) if m else 1)
    acc = []
    for (g, y, x, X, N, on, dens), B in zip(isl, best):                   # 2. 넓은 자리마다 한 장을 고른다
        def spread(v, s, y=y, x=x, dens=dens):
            im = np.zeros((n, n), "f4"); im[y, x] = v; ms = np.zeros((n, n), "f4"); ms[y, x] = 1; sg = [s * d for d in dens]; return (nd.gaussian_filter(im, sg) / (nd.gaussian_filter(ms, sg) + 1e-6))[y, x]
        top, pick = np.zeros(len(y), "f4"), np.zeros(len(y), int)
        for k in range(len(B)):
            if B[k].any(): v = spread(B[k], o["region"]); u = v > top; top[u], pick[u] = v[u], k
        acc.append([spread, pick, np.zeros((len(y), 3), "f4"), np.zeros(len(y), "f4"), np.zeros(len(y), "f4")])
    for c, i in enumerate(F):                                             # 3. 고른 장의 잔결만 읽어 온다
        if not any((a[1] % len(F) == c).any() for a in acc): continue
        p, _, hi, _, _ = view(i, True)
        for (_, y, x, X, N, _, _), B, a in zip(isl, best, acc):
            for m in (0, 1):
                k = c + len(F) * m
                if not (a[1] == k).any(): continue
                w = a[0]((a[1] == k).astype("f4"), o["seam"]) * (B[k] > .05); u = np.flatnonzero(w > 1e-3); q = proj(X[u] * side(m) * 1e3, p); h = np.stack([read(hi[..., e], q) for e in range(3)], 1) / lt.gain(N[u] * side(m), p, i, np.ones(len(u), bool)); a[2][u] += h * w[u][:, None]; a[3][u] += w[u]; a[4][u] += B[k][u] * w[u]
    for (g, y, x, X, N, on, dens), (spread, pick, h, tot, face) in zip(isl, acc):
        h /= np.maximum(tot, 1e-6)[:, None]; e = smooth(spread(np.where(tot > .3, face / np.maximum(tot, 1e-6), 0), 2.0), *o["seen"]) * smooth(X[:, 2], *o["above"]) * (tot > .3)
        col = img[y, x, :3].astype("f4"); px = float(np.median(cam[F, 3])); lowc = np.stack([spread(col[:, c], o["blur"] / px) for c in range(3)], 1); e = e[:, None]; h = np.clip(h * o["gain"], -.85 * lowc, o["lift"] * lowc)      # 어두운 자리에 목의 밝은 살이 섞여 들어오지 않게
        img[y, x, :3] = (col * (1 - e) + (lowc + h) * e).clip(0, 255)
        d, ij = nd.distance_transform_edt(~on, return_indices=True); k = (d > 0) & (d < 5); img[k, :3] = img[ij[0][k], ij[1][k], :3]; u = e[:, 0] > .9; print("%s: 결을 옮긴 몫 %.2f, 쓴 장 %d, 잔결의 크기 %.1f -> %.1f" % (g, e.mean(), len(np.unique(pick)), (col - lowc)[u].std(), h[u].std()))
    Image.fromarray(img).save(f)


if __name__ == "__main__":
    main()
