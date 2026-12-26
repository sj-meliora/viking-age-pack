#!/usr/bin/env python3
"""배경과 만나는 옆얼굴의 윤곽을 높이마다 영상에 맞춘다: 이마, 콧등, 코 밑, 입술, 아랫입술 밑의 오목한 곳, 턱 끝.

실행: python3 pipeline/people/turn/profile.py <설정.json> <모형 폴더> <시험대 폴더> [--measure]      (lips.py --paint 다음)

score.py의 얼굴선은 장마다 가운데값이라, 아랫입술 밑처럼 좁은 자리가 4 mm 가까이 어긋나도 드러나지 않았다. 장마다 모형의 가장자리에서 바깥 방향으로 영상의 가장자리까지의
거리를 재고, 그만큼 가까운 살을 매끈하게 옮긴다. 얼굴의 가운데는 좌우를 같게 옮긴다. 눈 둘레는 속눈썹이 가장자리에 걸리므로 뺀다.
설정: turn.profile = frames 쓰는 장, high [아래, 위] 맞추는 높이(mm), skip 빼는 높이의 범위, reach 찾는 거리(mm), near 옮김이 번지는 폭(mm), fade 사라지는 거리(mm), most 가장 크게 옮기는 거리(mm), rounds 되풀이,
      middle 좌우를 같게 옮기는 폭(mm), slack 장마다 카메라가 어긋난 몫으로 보고 빼는 정도(0이면 빼지 않는다)
"""
import os
import sys

import numpy as np
from scipy import ndimage as nd
from scipy.spatial import cKDTree

from common import GL, edge, frame, matte, proj
import conf
import score
from throat import MID, preview_save


def gaps(gl, P, T, cam, al, o):
    """모형의 가장자리 화소마다: 겉면의 점, 영상의 가장자리까지의 거리(화소, 바깥이 +), 바깥 방향."""
    Q = proj(P, cam); tid, bc = gl.ids_of(Q, T); x, y, n = edge(tid); t = tid[y, x]; X = (P[T[t]] * bc[y, x][..., None]).sum(1); mm = cam[3]; k = (X[:, 2] > o["high"][0]) & (X[:, 2] < o["high"][1]) & (X[:, 1] < o.get("front", -70)) & (n[:, 0] < .35) & (x < np.interp(y, [0, 720], [cam[4], cam[4]]))
    for a, b in o["skip"]: k &= ~((X[:, 2] > a) & (X[:, 2] < b))
    x, y, n, X = x[k], y[k], n[k], X[k]; r = o["reach"] * mm; s = np.arange(-r, r + .25, .25); u = nd.map_coordinates(al, [y[:, None] + n[:, 1:] * s, x[:, None] + n[:, :1] * s], order=1, mode="nearest"); hit = (u[:, :-1] >= .5) & (u[:, 1:] < .5); d = np.where(hit, np.abs(s[None, :-1]), 1e3); j = d.argmin(1); ok = d.min(1) < 1e3
    a, b = u[np.arange(len(j)), j], u[np.arange(len(j)), j + 1]; e = s[j] + .25 * (a - .5) / np.maximum(a - b, 1e-3) - .5; return X[ok], e[ok], n[ok]


def main():
    cfg = conf.load(sys.argv[1]); work, bench = sys.argv[2:4]; o = cfg["turn"]["profile"]; C = np.load(os.environ["CAM"])["P"]; P, T, UV, K, _ = score.load(cfg, work); P = P * 1e3; P0 = P.copy(); T = T[K == 0]; gl = GL(); A = {}
    for f in o["frames"]: A[f] = nd.gaussian_filter(matte(frame(os.path.join(bench, "f"), f))[0], .6)
    use = np.zeros(len(P), bool); use[T] = True; at = np.unique(P0.round(3), axis=0, return_inverse=True)[1].ravel(); E = np.unique(np.sort(at[np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])], 1), axis=0); E = E[E[:, 0] != E[:, 1]]; nn = at.max() + 1; deg = np.bincount(E.ravel(), minlength=nn)[:, None]; last = 0 if "--measure" in sys.argv else o["rounds"]
    for it in range(last + 1):
        X, D, W, Z, R = [], [], [], [], []
        for f in o["frames"]:
            pt, e, n = gaps(gl, P, T, C[f], A[f], o); mm = C[f][3]
            if len(pt) < 40: continue
            g = n * e[:, None]; off = np.linalg.lstsq(np.concatenate([n, np.eye(2) * 40]), np.r_[np.clip(e, -3 * mm, 3 * mm), 0, 0], rcond=None)[0] * o["slack"]; e2 = e - n @ off; a = proj(pt, C[f])[:, :2]; J = np.stack([(proj(pt + d, C[f])[:, :2] - a) for d in np.eye(3)], -1); dl = np.einsum("nij,nj->ni", np.linalg.pinv(J), e2[:, None] * n); X.append(pt); D.append(dl); W.append(np.ones(len(pt))); Z.append(pt[:, 2]); R.append(e / mm)
            m = np.abs(pt[:, 0] - MID) < o["middle"]; X.append(pt[m] * [-1, 1, 1] + [2 * MID, 0, 0]); D.append(dl[m] * [-1, 1, 1]); W.append(np.full(m.sum(), .7))
        z, r = np.concatenate(Z), np.concatenate(R)
        if it in (0, last):
            print("%d번째: 어긋남 가운데 %.2f, 90%% %.2f, 최대 %.2f mm" % (it, *np.percentile(np.abs(r), [50, 90, 100])))
            print("   높이마다(가운데, +는 모형이 덜 나온 것) " + " ".join("%d:%+.1f" % (h, np.median(r[(z >= h) & (z < h + 6)])) for h in range(int(o["high"][0]), int(o["high"][1]), 6) if ((z >= h) & (z < h + 6)).sum() > 8))
        if it == last: break
        X, D, W = np.concatenate(X), np.concatenate(D), np.concatenate(W); i = np.flatnonzero(use & (P[:, 2] > X[:, 2].min() - 25) & (P[:, 2] < X[:, 2].max() + 25) & (P[:, 1] < -30)); d, j = cKDTree(X).query(P[i], k=80); w = np.exp(-.5 * (d / (o["near"] + d[:, :1] * .4)) ** 2) * W[j]; mv = (D[j] * w[..., None]).sum(1) / np.maximum(w.sum(1), 1e-9)[:, None]; G = np.zeros((nn, 3)); G[at[i]] = mv * (np.exp(-(d[:, 0] / o["fade"]) ** 2) * .8)[:, None]
        z = np.zeros_like(G); np.add.at(z, E[:, 0], G[E[:, 1]]); np.add.at(z, E[:, 1], G[E[:, 0]]); G = np.where(deg > 0, .6 * G + .4 * z / np.maximum(deg, 1), G); J = P + G[at] - P0; l = np.linalg.norm(J, axis=1, keepdims=True); P = P0 + J * np.minimum(1, o["most"] / np.maximum(l, 1e-6))
    if last: d = np.linalg.norm(P - P0, axis=1); print("옮긴 거리(mm) 최대 %.1f, 1 mm 넘게 옮긴 점 %d" % (d.max(), (d > 1).sum())); preview_save(cfg, work, P0, P)


if __name__ == "__main__":
    main()
