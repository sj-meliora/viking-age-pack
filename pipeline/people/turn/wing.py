#!/usr/bin/env python3
"""콧방울을 영상의 자리로 옮긴다: 콧구멍의 위쪽 선(rim)과, 콧방울의 밑을 돌아 볼과 만나는 주름(fold).

실행: python3 pipeline/people/turn/wing.py <설정.json> <모형 폴더> [--measure]      (profile.py 다음에 한 번)

특징점과 배경의 윤곽은 콧방울을 정하지 못해서, 모형의 콧방울이 영상보다 밑이 2~3 mm 높고 주름이 3~5 mm 얕았다. 45도에서 콧구멍이 거의 보이지 않고 코 밑이 납작해 보였다.
장마다 눈으로 읽은 두 선에 가장 가까운 3차원 곡선을 풀고(--measure는 여기까지만 하고 정점과의 거리를 적는다), 그 곡선을 보고 정한 자리(to)로 템플릿의 정점을 옮긴다. 둘레의 살은 매끈하게 따라오고, 오른쪽은 왼쪽을 뒤집어 옮긴다.
설정: turn.wing = rim, fold {lines {장: [[x, y]..] 영상의 화소}, chain 처음 자리로 쓰는 정점, knots, stiff}, to {정점: [x, y, z] mm}, hold 움직이지 않는 정점, reach 옮김이 사라지는 거리(mm), middle 코의 가운데 x(mm)
"""
import os
import sys

import numpy as np
from scipy.interpolate import CubicSpline, RBFInterpolator
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

from common import proj
import conf
from throat import preview_save
import score


def curve(o, C, V):
    """장마다의 선에 가장 가까운 3차원 곡선. 선을 따라 미끄러지는 차이는 세지 않는다."""
    X = V[np.array(o["chain"])]; n = o["knots"]; O = {int(f): np.array(v, float) for f, v in o["lines"].items()}; s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(X, axis=0), axis=1))]; s /= s[-1]; u = np.linspace(0, 1, n); K0 = np.stack([np.interp(u, s, X[:, i]) for i in range(3)], 1); t = np.linspace(-.12, 1.12, 220); ev = lambda k: CubicSpline(u, k.reshape(n, 3))(t)
    def err(k):
        c = ev(k); r = []
        for f, v in O.items(): q = proj(c, C[f])[:, :2]; j = np.clip(np.linalg.norm(v[:, None] - q[None], axis=2).argmin(1), 1, 218); g = q[j + 1] - q[j - 1]; g /= np.linalg.norm(g, axis=1)[:, None] + 1e-9; e = v - q[j]; e = e - (e * g).sum(1)[:, None] * g; r.append((e / C[f][3]).ravel())
        k = k.reshape(n, 3); a = np.linalg.norm(np.diff(k, axis=0), axis=1); return np.concatenate(r + [o["stiff"] * np.diff(k, 2, axis=0).ravel(), .05 * (k - K0).ravel(), .15 * (a - a.mean())])
    c = ev(least_squares(err, K0.ravel(), loss="soft_l1", f_scale=.5).x); d = np.concatenate([cKDTree(proj(c, C[f])[:, :2]).query(v)[0] / C[f][3] for f, v in O.items()]); return c[(t >= 0) & (t <= 1)], d


def measure(o, C, V, what):
    for n in ("rim", "fold"):
        c, d = curve(o[n], C, V); e = cKDTree(c).query(V[np.array(o[n]["see"])])[0]; print("%s %s: 읽은 선과 곡선의 차이 가운데 %.2f mm, 모형의 정점과 곡선의 거리 가운데 %.1f, 가장 큰 %.1f mm" % (what, {"rim": "콧구멍의 선", "fold": "콧방울의 주름"}[n], np.median(d), np.median(e), e.max()))


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o = cfg["turn"]["wing"]; C = np.load(os.environ["CAM"])["P"]; read = lambda: np.load(os.path.join(work, "body_t.npz"))["v"].astype(float) * 1e3; V = read(); measure(o, C, V, "전")
    if "--measure" in sys.argv: return
    ids = np.array([int(k) for k in o["to"]]); to = np.array(list(o["to"].values()), float); mv = to - V[ids]; hold = V[np.array(o["hold"])]; src = V[ids]; far = cKDTree(src); d = far.query(V)[0]; rim = V[(d > o["reach"]) & (d < o["reach"] + 6)]; A = np.concatenate([src, hold, rim]); D = np.concatenate([mv, np.zeros((len(hold) + len(rim), 3))]); _, k = np.unique(A.round(2), axis=0, return_index=True); f = RBFInterpolator(A[k], D[k], kernel="linear", smoothing=o["smooth"])
    P, T, UV, K, _ = score.load(cfg, work); P = P * 1e3; P0 = P.copy(); G = np.zeros_like(P); st = lambda q: (lambda z: z * z * (3 - 2 * z))(np.clip(q, 0, 1)); mid = o["middle"]
    for g in (1, -1):
        X = (P - [mid, 0, 0]) * [g, 1, 1] + [mid, 0, 0]; d = far.query(X)[0]; k = (d < o["reach"]) & (X[:, 0] > mid); G[k] += f(X[k]) * (st((o["reach"] - d[k]) / 4) * st((X[k, 0] - mid) / 3))[:, None] * [g, 1, 1]
    use = np.zeros(len(P), bool); use[T[K == 0]] = True; P[use] += G[use]; d = np.linalg.norm(P - P0, axis=1); print("옮긴 거리(mm) 최대 %.1f, 1 mm 넘게 옮긴 점 %d" % (d.max(), (d > 1).sum())); preview_save(cfg, work, P0, P); measure(o, C, read(), "뒤")


if __name__ == "__main__":
    main()
