"""hairhug.py: 옆머리에 덧댄 얇은 머리카락 조각을 큰 머리카락 면에 붙인다. glb.py가 부른다

덧댄 조각(삼각형 50개쯤의 가는 띠)은 큰 면에서 많게는 17 mm 떠 있었다. 뒤에서 보면 조각이 모로 서서 폭이 화소 하나보다 좁아지므로, 어깨 옆에 점선으로 보였다(12-30).
점마다 큰 면에서 가장 가까운 자리를 찾고, 떠 있는 쪽은 그대로 둔 채 거리만 near로 줄인다.
설정 hair.hug: near 남길 거리(m), top [이 높이부터 아래로 서서히 붙인다, 다 붙이는 높이](m, 몸을 만드는 자리), small 덧댄 조각으로 보는 삼각형의 수
"""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree


def closest(P, A, B, C):
    """점 P마다 삼각형 A, B, C에서 가장 가까운 자리"""
    ab, ac, ap, bp, cp = B - A, C - A, P - A, P - B, P - C; dot = lambda a, b: (a * b).sum(-1); d1, d2, d3, d4, d5, d6 = dot(ab, ap), dot(ac, ap), dot(ab, bp), dot(ac, bp), dot(ab, cp), dot(ac, cp)
    div = lambda a, b: a / np.where(np.abs(b) < 1e-12, 1e-12, b); va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2; s = va + vb + vc; out = A + ab * div(vb, s)[..., None] + ac * div(vc, s)[..., None]
    for m, q in (((vc <= 0) & (d1 >= 0) & (d3 <= 0), A + ab * np.clip(div(d1, d1 - d3), 0, 1)[..., None]), ((vb <= 0) & (d2 >= 0) & (d6 <= 0), A + ac * np.clip(div(d2, d2 - d6), 0, 1)[..., None]),
                 ((va <= 0) & (d4 >= d3) & (d5 >= d6), B + (C - B) * np.clip(div(d4 - d3, d4 - d3 + d5 - d6), 0, 1)[..., None]), ((d1 <= 0) & (d2 <= 0), A), ((d3 >= 0) & (d4 <= d3), B), ((d6 >= 0) & (d5 <= d6), C)): out[m] = q[m]
    return out


def hug(p, o):
    P, T = p["pos"].astype(float), p["tri"]; w = np.unique(np.round(P, 5), axis=0, return_inverse=True)[1].ravel(); t = w[T]; m = w.max() + 1
    lab = connected_components(coo_matrix((np.ones(len(t) * 2), (np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]])), shape=(m, m)), False)[1]; lt, lv = lab[t[:, 0]], lab[w]; size = np.bincount(lt, minlength=lab.max() + 1); big = size.argmax()
    V = np.nonzero((size[lv] > 0) & (size[lv] < o["small"]) & (P[:, 2] < o["top"][0]))[0]; M = T[lt == big]; i = cKDTree(P[M].mean(1)).query(P[V], k=40)[1]; Q = closest(np.repeat(P[V][:, None], 40, 1), *(P[M[i]][:, :, k] for k in range(3)))
    d = np.linalg.norm(Q - P[V][:, None], axis=-1); j = d.argmin(1); n = np.arange(len(V)); q, r = Q[n, j], d[n, j]; f = np.clip((o["top"][0] - P[V][:, 2]) / (o["top"][0] - o["top"][1]), 0, 1); new = q + (P[V] - q) * (1 + (np.minimum(o["near"] / np.maximum(r, 1e-6), 1) - 1) * f)[:, None]
    out = P.copy(); out[V] = new; print("덧댄 옆머리 조각 %d개를 큰 면에 붙임: 떠 있던 거리(mm) 95%% %.1f, 최대 %.1f" % (len(np.unique(lv[V])), *(np.percentile(r, [95, 100]) * 1000))); return {**p, "pos": out.astype(p["pos"].dtype)}
