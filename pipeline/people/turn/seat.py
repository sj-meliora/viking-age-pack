#!/usr/bin/env python3
"""머리띠 앞의 머리카락을 띠에 닿게 올리고, 땋은 머리의 두 반쪽을 가운데에서 겹친다.

실행: python3 pipeline/people/turn/seat.py <설정> <머리의 작업 폴더>        under.py 다음에 한 번
crown.py의 reseat는 두피를 띠 밑으로 누르기만 해서, 띠의 앞 가장자리가 머리카락에서 5~8 mm 떠 있고 그 틈으로 띠의 안쪽 벽이 보였다.
설정은 turn.seat: gap 띠와 머리카락의 사이, near 띠에서 이만큼까지는 다 올린다, fade 그 앞에서 줄어드는 거리, at 재는 자리(띠의 앞으로 mm)와 slope 앞으로 갈수록 낮아져도 되는 정도, least 머리카락이 난 선 가까이의 가장 작은 몫, most 가장 많이 올리는 양(mm), strip 이 거리보다 띠에 가까운 살과 머리카락을 다시 칠한다 [다 바꾸는 곳, 섞기 시작하는 곳, 베껴 오는 폭], shade 띠에 닿는 곳의 그늘, floor 다시 칠하기 시작하는 높이와 다 칠하는 높이(귀의 위), braid [가운데에서 이만큼 안의 정점, 넘어가는 양](mm)
"""
import os
import sys

import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(HERE)]
import common                                                        # noqa: E402,F401
import conf                                                          # noqa: E402
import score                                                         # noqa: E402
from throat import normals, preview_save                             # noqa: E402


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o = cfg["turn"]["seat"]; hp = os.path.join(work, "hair.npz"); hz = dict(np.load(hp, allow_pickle=True)); P, T, UV, K, _ = score.load(cfg, work); P = P * 1e3; P0 = P.copy(); sk = T[K == 0]
    v = hz["cap_v"].astype(float) * 1e3; w = np.where(hz["hairy"].astype(bool), np.clip(hz["depth"] / .012, 0, 1), 0); d, i = cKDTree(v).query(P); w = np.where(d < .05, w[i], 0); w[~np.isin(np.arange(len(P)), sk)] = 0
    m = cfg["hair"]["crown"]["strips"]; nu = 91 // m + 1; G = hz["knot.v"].astype(float).reshape(2 * m, 8, nu, 3) * 1e3; front = G[:, 1].reshape(-1, 3); nb = np.cross(np.gradient(G[:, 1], axis=1), (G[:, 3] - G[:, 1])).reshape(-1, 3); nb /= np.linalg.norm(nb, axis=1, keepdims=True) + 1e-9; nb *= np.sign((nb * (front - [4.4, 0, 1560])).sum(1, keepdims=True))
    ahead = (G[:, 1] - G[:, 3]).reshape(-1, 3); ahead /= np.linalg.norm(ahead, axis=1, keepdims=True) + 1e-9; w = np.maximum(w, (w > 0) * o["least"]); ft = cKDTree(front); near = np.flatnonzero((w > 0) & (ft.query(P)[0] < o["near"] + 3 * o["fade"])); up = np.zeros(len(near)); local = sk[np.isin(sk, near).any(1)]; g = [(a, b) for a in np.arange(0, 1.01, .125) for b in np.arange(0, 1.01 - a, .125)]
    for it in range(14):
        N = normals(P, sk)[near]; A, B, C = (P[local[:, q]] for q in range(3)); X = np.concatenate([A + (B - A) * a + (C - A) * b for a, b in g]); gap = np.full((len(o["at"]), len(front)), np.nan)
        for r, q in enumerate(o["at"]):                                  # 띠의 앞 가장자리에서 q mm 앞의 머리카락이 띠의 높이보다 얼마나 낮은가
            c = front + ahead * q; idx = cKDTree(X).query_ball_point(c, 14)
            for n, L in enumerate(idx):
                if not L: continue
                d = X[L] - c[n]; h = d @ nb[n]; side = np.linalg.norm(d - h[:, None] * nb[n], axis=1); k = side < 1.8
                if k.any(): gap[r, n] = -h[k].max()
        low = np.nanmax(gap - (np.array(o["at"]) * o["slope"])[:, None], 0); ok = np.isfinite(low); low = np.where(ok, low, 0)
        if it in (0, 13): print("띠의 앞 가장자리에서 머리카락까지: 가운데 %.1f, 90%% %.1f, 가장 먼 곳 %.1f mm" % (*np.percentile(gap[0][np.isfinite(gap[0])], [50, 90]), np.nanmax(gap[0])))
        e, j = ft.query(P[near], 8); k = np.exp(-(e / 7) ** 2) + 1e-9; k /= k.sum(1, keepdims=True); h = (low[j] * k).sum(1) - o["gap"]
        s = np.clip(h, 0, None) * np.exp(-(np.clip(e[:, 0] - o["near"], 0, None) / o["fade"]) ** 2) * w[near] * .5; s = np.minimum(s, o["most"] - up); up += s; P[near] += N * s[:, None]
    print("올린 곳: 0.5 mm 넘는 점 %d, 가장 많이 %.1f mm" % ((up > .5).sum(), up.max())); preview_save(cfg, work, P0, P); hz = dict(np.load(hp, allow_pickle=True)); r, a = o["braid"]
    x0 = np.r_[hz["braid_l.v"][:, 0], hz["braid_r.v"][:, 0]] * 1e3; mid = (hz["braid_l.v"][:, 0].min() + hz["braid_r.v"][:, 0].max()) * 500
    for g, sg in (("braid_l", -1), ("braid_r", 1)):
        q = hz[g + ".v"].astype(float); x = np.abs(q[:, 0] * 1e3 - mid); q[:, 0] += sg * a * np.clip(1 - x / r, 0, 1) / 1e3; hz[g + ".v"] = q.astype(hz[g + ".v"].dtype); print(g, "가운데로 넘긴 점", int((x < r).sum()), "가장자리의 자리 %.1f mm" % (x.min()))
    np.savez(hp, **hz); strip(work, P, T, UV, K, front, ahead, nb, o)


def strip(work, P, T, UV, K, front, ahead, nb, o):
    """띠의 바로 앞과 밑에 칠해진 검은 줄과 살색 줄을, 조금 앞의 머리카락을 뒤집어 옮겨 지운다. 영상에서 옮길 때 띠의 그늘과 띠에 가린 자리가 함께 칠해졌다."""
    from PIL import Image
    from paint import texels
    f = os.path.join(work, "skin.png"); a = np.asarray(Image.open(f)).copy(); n = a.shape[0]; gl = common.GL(n, n, 1); s = np.flatnonzero(K == 0); t, w = texels(gl, UV[s], n); y, x = np.nonzero(t >= 0); X = (P[T[s][t[y, x]]] * w[y, x][..., None]).sum(1)
    k = (X[:, 2] > 1540) & (X[:, 1] < 40); y, x, X = y[k], x[k], X[k]; e, j = cKDTree(front).query(X); d = ((X - front[j]) * ahead[j]).sum(1); k = (e < 24) & (np.abs(((X - front[j]) * nb[j]).sum(1)) < 12); y, x, X, j, d = y[k], x[k], X[k], j[k], d[k]
    c0, c1, r = o["strip"]; src = np.flatnonzero((d > c0) & (d < c0 + r)); m = np.flatnonzero((d > -20) & (d < c1)); g = np.abs((d[m] - c0) % (2 * r) - r); g = r - g; want = X[m] + ahead[j[m]] * (c0 + g - d[m])[:, None]; i = cKDTree(X[src]).query(want)[1]; b = a[y[src][i], x[src][i], :3].astype("f4"); low = np.clip((X[m][:, 2] - o["floor"][0]) / (o["floor"][1] - o["floor"][0]), 0, 1)[:, None]      # 귓바퀴는 건드리지 않는다
    f_ = np.clip((c1 - d[m]) / (c1 - c0), 0, 1)[:, None] * low; sh = 1 - o["shade"] * np.exp(-(np.clip(d[m], 0, None) / 1.6) ** 2)[:, None]; a[y[m], x[m], :3] = np.clip(a[y[m], x[m], :3] * (1 - f_) + b * f_ * sh, 0, 255).astype("u1"); Image.fromarray(a).save(f); print("띠 앞을 다시 칠한 화소", len(m))


if __name__ == "__main__":
    main()
