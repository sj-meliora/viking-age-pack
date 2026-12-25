#!/usr/bin/env python3
"""귀를 지금의 카메라와 볼에 맞춰 영상의 자리로 다시 옮긴다.

실행: python3 pipeline/people/turn/reseat.py <설정.json> <모형 폴더> [--measure]      (wing.py 다음, 한 번. 그다음에 pinna.py --skin으로 귀의 살을 다시 칠한다)

ear.py가 맞춘 뒤에 카메라를 다시 풀고 볼과 턱을 좁히면서, 귀는 영상에서 가운데 1.7 mm, 가장 먼 곳은 6.7 mm 벗어나 있었다. 귓불은 5 mm 짧고 안으로 들어가 있었다.
turn.ear의 짝(옆모습의 화소)과 귓불의 점(두 장의 화소)을 한꺼번에 3차원의 옮김으로 풀고, 귀의 둘레는 그대로 두어 매끄럽게 잇는다.
설정: turn.reseat = smooth 옮김을 고르게 하는 정도, ring [그대로 두는 둘레의 안쪽, 바깥쪽(mm)], depth 장이 하나뿐인 점이 깊이로 움직이지 않게 잡는 무게, skip 쓰지 않는 짝의 번호, more [[정점, [장, x, y]..]] 더하는 점, most 가장 크게 옮기는 거리(mm),
      seam 귀 앞의 이음매: z와 y(mm)로 적은 선, wide 폭(mm), flip 템플릿보다 이만큼(도) 더 꺾이면 접힌 것으로 본다, smooth 다시 놓을 때 고르게 하는 정도, calm 다시 놓은 뒤 둘레와 고르는 횟수
"""
import os
import sys

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

from common import ROOT, proj, rot      # 둘레의 폴더를 찾는 길을 먼저 연다
import conf
import pose
from lobe import normals, pairs
from throat import preview_save


def target(x, see, C, depth):
    """점 하나가 장마다의 화소에 가장 가까워지는 자리."""
    y = x.copy()
    for _ in range(8):
        ax = rot(*C[int(see[0][0])][:3])[1:2] * depth if len(see) == 1 else np.eye(3) * .05; A, b = [ax], [ax @ (x - y)]
        for f, u, v in see:
            c = C[int(f)]; e = np.array([u, v]) - proj(y[None], c)[0, :2]; J = np.stack([(proj((y + d)[None], c)[0, :2] - proj(y[None], c)[0, :2]) / .1 for d in np.eye(3) * .1], 1); A.append(J); b.append(e)
        y = y + np.linalg.lstsq(np.concatenate(A), np.concatenate(b), rcond=None)[0]
    return y


def near_(X, P):
    return cKDTree(P).query(X)[0]


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o, c = cfg["turn"]["reseat"], cfg["turn"]["ear"]; C = np.load(os.environ["CAM"])["P"]; tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); body = np.unique(tp.f[tp.group == 0])
    bz = np.load(os.path.join(work, "body_t.npz")); V, v0 = bz["v"] * 1e3, bz["v0"]; bx = cfg["fit"]["face"]["ear"]; core = body[(v0[body, 0] > bx["inner"]) & (v0[body, 1:] > np.array(bx["lo"])).all(1) & (v0[body, 1:] < np.array(bx["hi"])).all(1)]
    a = np.array(c["pairs"], float); T = tp.tris[tp.tri_group == 0]; E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); E = np.concatenate([E, E[:, ::-1]]); isb = np.isin(np.arange(len(V)), body); nb = np.maximum(np.bincount(E[:, 0], minlength=len(V)), 1)[:, None]

    def warp(V):
        src, see = [], []
        for i, p in enumerate(a):
            if i not in o.get("skip", []): src.append(p[3:6] @ V[p[:3].astype(int)]); see.append([[c["frame"], *p[6:]]])
        for n, *q in c["lobe"]["points"] + o.get("more", []): src.append(V[n]); see.append(q)
        src = np.array(src); dst = np.array([target(x, s, C, o["depth"]) for x, s in zip(src, see)]); d = dst - src; r = np.linalg.norm(d, axis=1); d *= np.minimum(1, o["most"] / np.maximum(r, 1e-6))[:, None]; print("귀의 짝 %d개: 벗어난 거리 가운데 %.1f, 가장 먼 곳 %.1f mm" % (len(r), np.median(r), r.max()))
        if "--measure" in sys.argv: return V
        near = near_(V, V[core]); near[~isb] = 1e9; ring = np.flatnonzero((near > o["ring"][0]) & (near < o["ring"][1])); f = RBFInterpolator(np.concatenate([src, V[ring]]), np.concatenate([d, np.zeros((len(ring), 3))]), kernel="thin_plate_spline", smoothing=np.r_[np.full(len(src), o["smooth"]), np.full(len(ring), .1)]); D = np.zeros_like(V)
        for g in (1, -1): X = V * [g, 1, 1]; k = np.flatnonzero((near_(X, V[core]) < o["ring"][0]) & isb); D[k] += f(X[k]) * [g, 1, 1]
        return V + D

    def unfold(Z):      # 귀 앞쪽이 볼에 붙는 자리는 볼이 귀 쪽으로 밀려와 면이 말려 있다. 그래서 볼의 가장자리가 귀 위로 솟은 밝은 세로줄로 보였다. 말린 정점만 템플릿의 자리에서 둘레가 옮겨진 만큼 다시 놓는다
        q = o["seam"]; R0 = v0 * 1e3; F = T[(near_(V, V[core])[T] < 25).all(1)]
        for g in (1, -1):
            X, X0 = Z * [g, 1, 1], R0 * [g, 1, 1]; f_ = F if g > 0 else T[(near_(X, V[core])[T] < 25).all(1)]; pr = pairs(f_); ang = lambda n: np.degrees(np.arccos(np.clip((n[pr[:, 0]] * n[pr[:, 1]]).sum(1), -1, 1))); bend = ang(normals(X, f_)) - ang(normals(X0, f_)); row = np.interp(X[:, 2], q["z"], q["y"]); zone = (np.abs(X[:, 1] - row) < q["wide"]) & (X[:, 2] > q["z"][0]) & (X[:, 2] < q["z"][-1]) & (X[:, 0] > 40)
            bad = np.zeros(len(V), bool); h = pr[bend > q["flip"]]; bad[f_[h].ravel()] = True; bad &= zone; use = np.unique(f_); r = use[~bad[use]]; b = use[bad[use]]
            if not len(b): continue
            X[b] = X0[b] + RBFInterpolator(X0[r], X[r] - X0[r], kernel="thin_plate_spline", smoothing=q["smooth"], neighbors=60)(X0[b]); Y = X * [g, 1, 1]; n1 = ang(normals(X, f_)) - ang(normals(X0, f_)); print("귀 앞의 이음매(%s): 접힌 모서리 %d → %d, 다시 놓은 정점 %d개, 가장 많이 옮긴 거리 %.1f mm" % ("왼쪽" if g > 0 else "오른쪽", (bend > q["flip"]).sum(), (n1 > q["flip"]).sum(), len(b), np.linalg.norm(Y - Z, axis=1).max())); Z = Y
        return Z

    def calm(Z):
        q = o["seam"]; W = np.zeros(len(V))
        for g in (1, -1): X = Z * [g, 1, 1]; W = np.maximum(W, np.clip(2 - 2 * np.abs(X[:, 1] - np.interp(X[:, 2], q["z"], q["y"])) / q["wide"], 0, 1) * (X[:, 2] > q["z"][0]) * (X[:, 2] < q["z"][-1]) * (X[:, 0] > 40) * isb)
        for _ in range(q["calm"]): Z = Z + (np.stack([np.bincount(E[:, 0], Z[E[:, 1], k], len(V)) for k in range(3)], 1) / nb - Z) * W[:, None] * .5
        return Z

    Z = warp(V)
    if "--measure" in sys.argv: return
    if "seam" in o: Z = warp(calm(unfold(Z)))
    print("옮긴 정점 %d개, 가장 많이 옮긴 거리 %.1f mm" % ((np.linalg.norm(Z - V, axis=1) > 0).sum(), np.linalg.norm(Z - V, axis=1).max())); preview_save(cfg, work, V, Z)


if __name__ == "__main__":
    main()
