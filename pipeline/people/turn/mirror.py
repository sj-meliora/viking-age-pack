#!/usr/bin/env python3
"""영상에 찍히지 않은 오른쪽 옆면을, 잘 찍힌 왼쪽을 뒤집어 채운다. 귀의 모양과 살, 머리카락, 머리띠의 색을 옮긴다.

실행: python3 pipeline/people/turn/mirror.py <설정.json> <모형 폴더>   (level.py 뒤. 한 번만)

영상은 정면에서 왼쪽 옆면으로만 돈다. 오른쪽 옆면은 정면에서 스치듯 본 색이 길게 번져서, 볼에 갈색 얼룩이 생기고 귀의 주름과 머리띠의 무늬가 뭉개졌다.
머리의 축을 도는 각(정면 0도, 오른쪽 옆 90도, 뒤 180도)으로 옮기는 몫을 정한다. 정면에서 실제로 보인 오른쪽 얼굴과 목 옆의 머리, 뒷모습 그림에서 칠한 뒷머리는 그대로 둔다.
살은 틀의 좌우 짝(정점의 짝)으로, 머리카락은 뒤집은 자리에서 가장 가까운 겉면으로 짝짓는다. 흘러내린 머리는 격자를 뒤집어 짝지어서 가닥이 끊기지 않는다.
설정: turn.front.grid(흘러내린 머리의 격자), turn.mirror = axis(축의 y, m), skin/hair/fall(옮기기 시작하는 각, 다 옮긴 각, 줄이기 시작하는 각, 끝나는 각), low(목 옆의 머리에서 색과 가닥을 나누는 흐림, 화소), ear_fade(귀 둘레에서 모양을 섞는 폭, m)
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from common import GL, ROOT, nd
import conf
import pose
from paint import texels

M = np.array([-1.0, 1.0, 1.0])
step = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def ear(v, v0, pair, bx, fade):
    """왼쪽 귀를 뒤집어 오른쪽 귀의 자리와 기울기에 맞춘(어파인) 뒤의 옮길 양."""
    box = lambda q: (np.abs(q[:, 0]) > bx["inner"]) & (q[:, 1:] > np.array(bx["lo"])).all(1) & (q[:, 1:] < np.array(bx["hi"])).all(1); r = np.flatnonzero(box(v0) & (v0[:, 0] < 0)); A = np.c_[v[pair[r]] * M, np.ones(len(r))]; w = np.ones(len(r))
    for _ in range(8):
        B = np.linalg.lstsq(A * w[:, None], v[r] * w[:, None], rcond=None)[0]; e = np.linalg.norm(A @ B - v[r], axis=1); w = 1 / np.maximum(1, e / .003)
    d = cKDTree(v0[r]).query(v0)[0]; s = np.where(v0[:, 0] < -.03, 1 - step(d, 0, fade), 0)[:, None]; D = s * (np.c_[v[pair] * M, np.ones(len(v))] @ B - v); print("오른쪽 귀: 정점 %d, 옮긴 거리 중앙 %.1f mm, 가장 큰 곳 %.1f mm" % (len(r), 1e3 * np.median(np.linalg.norm(D[r], axis=1)), 1e3 * np.linalg.norm(D, axis=1).max())); return D


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o = cfg["turn"]["mirror"]; bp, hp = (os.path.join(work, n) for n in ("body_t.npz", "hair.npz")); bz, hz = dict(np.load(bp)), dict(np.load(hp, allow_pickle=True)); tx = np.load(os.path.join(work, "tex.npz")); v0 = bz["v0"]; pair = cKDTree(v0).query(v0 * M)[1]
    D = ear(bz["v"], v0, pair, cfg["fit"]["face"]["ear"], o["ear_fade"]); bz["v"] = (bz["v"] + D).astype(bz["v"].dtype); hz["cap_v"] = (hz["cap_v"] + D).astype(hz["cap_v"].dtype); np.savez(bp, **bz); np.savez(hp, **hz)
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); V = bz["v"].copy(); b = np.unique(tp.f[tp.group == 0]); V[b] = hz["cap_v"][b]
    turn = lambda X: np.degrees(np.arctan2(-X[:, 0], -(X[:, 1] - o["axis"])))
    def weight(X, a): p = turn(X); return step(p, a[0], a[1]) * (1 - step(p, a[2], a[3]))
    def look(img, uv, k): n = img.shape[0]; return np.stack([nd.map_coordinates(img[..., c], [uv[:, 1] * n - .5, uv[:, 0] * n - .5], order=k, mode="nearest") for c in range(4)], 1)
    def put(img, y, x, w, new, name):
        """둘이 섞이는 자리에서 색조를 맞춘 뒤 옮긴다."""
        k = (w > .1) & (w < .9); old = img[y, x]; g = np.ones(3)
        if k.sum() > 200: g = np.clip(np.median(old[k, :3], 0) / np.maximum(np.median(new[k, :3], 0), 1), .85, 1.18)
        img[y, x, :3] = old[:, :3] * (1 - w[:, None]) + (new[:, :3] * (1 + (g - 1) * (1 - w[:, None]))).clip(0, 255) * w[:, None]; img[y, x, 3] = np.where(w > .5, new[:, 3], old[:, 3]); print("%s: 옮긴 화소 %d, 맞춘 색 %s" % (name, (w > .5).sum(), g.round(2)))
    def pad(img, td): d, ij = nd.distance_transform_edt(td < 0, return_indices=True); q = (d > 0) & (d < 7); return q, ij[0][q], ij[1][q]
    # 살: 정점의 짝으로
    f = os.path.join(work, "skin.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); src = img.copy(); t, uv = tx["skin_t"], tx["skin_uv"]; key = {tuple(sorted(a)): i for i, a in enumerate(t.tolist())}; tw = np.full(len(t), -1); co = np.zeros((len(t), 3), int)
    for i, a in enumerate(pair[t].tolist()):
        j = key.get(tuple(sorted(a)), -1); tw[i] = j
        if j >= 0: q = t[j].tolist(); co[i] = [q.index(z) for z in a]
    n = img.shape[0]; td, bc = texels(GL(n, n, 1), uv, n); y, x = np.nonzero(td >= 0); s = td[y, x]; k = tw[s] >= 0; y, x, s = y[k], x[k], s[k]; w3 = bc[y, x]; X = (V[t[s]] * w3[..., None]).sum(1); w = weight(X, o["skin"]) * (X[:, 0] < 0); k = w > 0; y, x, s, w3, w = y[k], x[k], s[k], w3[k], w[k]
    q = (uv[tw[s][:, None], co[s]] * w3[..., None]).sum(1); new = look(src, q, 1); new[:, 3] = look(src, q, 0)[:, 3]; put(img, y, x, w, new, "살"); g = pad(img, td); img[g[0]] = img[g[1], g[2]]; Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f); print("좌우 짝이 없는 살의 삼각형 %d" % (tw < 0).sum())
    # 머리카락
    f = os.path.join(work, "hair.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); src = img.copy(); n = img.shape[0]; gl = GL(n, n, 1); nrm = lambda a, t: (lambda c: c / (np.linalg.norm(c, axis=1)[:, None] + 1e-12))(np.cross(a[t[:, 1]] - a[t[:, 0]], a[t[:, 2]] - a[t[:, 0]]))
    def cover(t, uv, v): td, bc = texels(gl, uv, n); y, x = np.nonzero(td >= 0); s = td[y, x]; return td, y, x, (v[t[s]] * bc[y, x][..., None]).sum(1), nrm(v, t)[s]
    for a, c in (("braid_l", "braid_r"), ("knot", "knot"), ("front", "front")):
        v, t, uv = hz[a + ".v"].astype(float), hz[a + ".t"], tx[a + ".uv"]; k = v[t].mean(1)[:, 0] > 0; _, y0, x0, X0, N0 = cover(t[k], uv[k], v); v, t, uv = hz[c + ".v"].astype(float), hz[c + ".t"], tx[c + ".uv"]; k = v[t].mean(1)[:, 0] < 0; td, y, x, X, N = cover(t[k], uv[k], v); w = weight(X, o["hair"]); k = w > 0; y, x, X, N, w = (z[k] for z in (y, x, X, N, w))
        off = np.median(X0[:, 0].max()) - np.median((-X[:, 0]).max()); d, i = cKDTree(np.c_[X0, np.abs((N0 * [1, 1, 1])) * .006]).query(np.c_[X * M + [off, 0, 0], np.abs(N) * .006], k=3); r = 1 / (d + 2e-4); r /= r.sum(1)[:, None]; new = (src[y0[i], x0[i]] * r[..., None]).sum(1)
        if a == "front":      # 목 옆의 머리는 정면에서 양쪽이 모두 보인다. 색은 제 것을 두고 가닥만 옮긴다
            z = np.zeros((n, n), "f4"); z[y, x] = 1; d = np.maximum(nd.gaussian_filter(z, o["low"]), 1e-3)
            g2 = np.zeros((n, n, 3), "f4"); g2[y, x] = new[:, :3]; h2 = np.where(z[..., None] > 0, src[..., :3], 0); f2 = lambda im: np.stack([nd.gaussian_filter(im[..., j], o["low"]) / d for j in range(3)], -1)[y, x]; new[:, :3] = (f2(h2) * (new[:, :3] / np.maximum(f2(g2), 4)).clip(.3, 2.2)).clip(0, 255)
        put(img, y, x, w, new, c); g = pad(img, td); q = img[g[0]]; q[:] = img[g[1], g[2]]; img[g[0]] = q
    v, t, uv = hz["fall.v"].astype(float), hz["fall.t"], tx["fall.uv"]; m = int(np.prod(cfg["turn"]["front"]["grid"])); k = (t < m).all(1); lo, hi = uv[k].reshape(-1, 2).min(0), uv[k].reshape(-1, 2).max(0); td, y, x, X, _ = cover(t[k], uv[k], v); w = weight(X, o["fall"]) * (X[:, 0] < 0); q = np.stack([lo[0] + hi[0] - (x + .5) / n, (y + .5) / n], 1); k = w > 0; put(img, y[k], x[k], w[k], look(src, q[k], 1), "흘러내린 머리")
    Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f)


if __name__ == "__main__":
    main()
