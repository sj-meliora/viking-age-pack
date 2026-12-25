#!/usr/bin/env python3
"""영상에 찍히지 않은 오른쪽 얼굴의 형태를, 영상으로 다 맞춘 왼쪽에서 옮긴다.

실행: python3 pipeline/people/turn/symm.py <설정.json> <모형 폴더>      (lash.py까지 끝난 머리에. 한 번만. 뒤에 lash.py와 stand.py부터 다시 한다)

콧방울, 귓불, 입꼬리, 눈가의 굴곡은 도는 영상에서 맞췄고, 영상은 왼쪽만 보여 준다. 오른쪽은 정면 사진의 윤곽만 맞아서, 옆에서 보면 콧방울이 좁고 깊게
접히고 귓불이 납작한 판이었다. 사용자가 색을 옮긴 뒤에도 "오른쪽이 아직도 많이 차이나"라고 했다 (2026-12-26).
틀의 좌우 짝(정점의 짝)으로 왼쪽을 뒤집고, 두 쪽이 넓게 다른 만큼(정면 사진에서 보이는 실제의 좌우 차이)은 흐리게 해서 남긴다. 좁은 굴곡만 왼쪽의 것이 된다.
정면에서 보이는 자리는 겉면의 법선을 따라서만 옮긴다. 정면 사진에서 온 색과 이목구비의 자리가 밀리지 않는다. 옆을 보는 자리는 정점의 자리째 옮긴다. 그 자리의 색은
twin.py가 같은 짝으로 옮기므로 형태와 색이 함께 맞는다.
눈꺼풀과 눈알, 속눈썹은 앞뒤의 깊이만 옮긴다. 정면에서 본 눈의 모양은 사진에 맞춰 두었으므로 바꾸지 않는다(오른쪽의 눈머리가 2.6 mm 앞으로, 윗눈꺼풀이 2 mm 뒤로 어긋나 있었다).
설정: turn.symm = soft [얼굴, 귀](두 쪽의 넓은 차이를 남기는 흐림, m), low [시작, 끝](목에서 옮기지 않는 높이), side [시작, 끝](정점째 옮기는 자리의 각, 도),
turned [시작, 끝](정점째 옮기는 면의 방향, 도), lids [그대로 두는 거리, 다 옮기는 거리](눈꺼풀에서, m), hairy(머리카락이 난 두피에서 줄이는 거리, m)
"""
import os
import sys

import numpy as np
from scipy.spatial import cKDTree

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import conf  # noqa: E402
import pose  # noqa: E402

ROOT = conf.ROOT if hasattr(conf, "ROOT") else os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
M = np.array([-1.0, 1.0, 1.0])
step = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def normals(P, T):
    g = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); n = np.zeros_like(P)
    for c in range(3): np.add.at(n, T[:, c], g)
    return n / (np.linalg.norm(n, axis=1)[:, None] + 1e-12)


def closest(p, a, b, c):
    """점마다 짝지은 삼각형의 가장 가까운 자리 (Ericson)."""
    ab, ac, ap = b - a, c - a, p - a; dot = lambda u, v: (u * v).sum(-1); d1, d2 = dot(ab, ap), dot(ac, ap); bp = p - b; d3, d4 = dot(ab, bp), dot(ac, bp); cp = p - c; d5, d6 = dot(ab, cp), dot(ac, cp)
    vc, vb, va = d1 * d4 - d3 * d2, d5 * d2 - d1 * d6, d3 * d6 - d5 * d4; den = va + vb + vc + 1e-30; v, w = vb / den, vc / den
    out = a + ab * v[..., None] + ac * w[..., None]
    for cond, q in ((va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0), b + (c - b) * ((d4 - d3) / (d4 - d3 + d5 - d6 + 1e-30))[..., None]), ((vb <= 0) & (d2 >= 0) & (d6 <= 0), a + ac * (d2 / (d2 - d6 + 1e-30))[..., None]), ((vc <= 0) & (d1 >= 0) & (d3 <= 0), a + ab * (d1 / (d1 - d3 + 1e-30))[..., None]), \
            ((d6 >= 0) & (d5 <= d6), c), ((d3 >= 0) & (d4 <= d3), b), ((d1 <= 0) & (d2 <= 0), a): out = np.where(cond[..., None], q, out)
    return out


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o = cfg["turn"]["symm"]; bp, hp = (os.path.join(work, n) for n in ("body_t.npz", "hair.npz")); bz, hz = dict(np.load(bp, allow_pickle=True)), dict(np.load(hp, allow_pickle=True))
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); v0, V = bz["v0"].astype(float), bz["v"].astype(float); pair = cKDTree(v0).query(v0 * M)[1]; T = tp.tris[tp.tri_group == 0]; other = np.unique(tp.tris[tp.tri_group > 0]); sk = np.unique(T)
    r = sk[(v0[sk, 0] <= 1e-6) & (V[sk, 2] > o["low"][0] - .03)]; eye = other[v0[other, 0] < 0]; at = np.full(len(V), -1); at[r] = np.arange(len(r)); B = V[r]; A = V[pair[r]] * M; ax = cfg["turn"]["twin"]["axis"]
    w = ((B[:, 1] < -.03) & (B[:, 2] > o["low"][1])).astype(float); ca, cb = np.average(A, 0, w), np.average(B, 0, w); U, _, Vt = np.linalg.svd(((A - ca) * w[:, None]).T @ (B - cb)); rigid = lambda X: (X - ca) @ (U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt) + cb; Q = rigid(A); D = B - Q
    e = cfg["fit"]["face"]["ear"]; ear = (np.abs(v0[r, 0]) > e["inner"]) & (v0[r, 1:] > np.array(e["lo"])).all(1) & (v0[r, 1:] < np.array(e["hi"])).all(1); near = 1 - step(cKDTree(v0[r][ear]).query(v0[r])[0], 0, .012)
    def soft(X, F, s, at=None): d, i = cKDTree(X).query(X if at is None else at, k=min(400, len(X))); g = np.exp(-(d / s) ** 2 / 2); return (F[i] * g[..., None]).sum(1) / g.sum(1)[:, None]
    N = Q + soft(B, D, o["soft"][0]) * (1 - near[:, None]) + soft(B, D, o["soft"][1]) * near[:, None]
    # 정면에서 보이는 자리: 옮긴 겉면까지 법선 쪽으로만
    t = at[T]; t = t[(t >= 0).all(1)]; n = normals(V, T)[r]; tri = N[t]; k = cKDTree(tri.mean(1)).query(B, k=24)[1]; C = closest(B[:, None].repeat(24, 1), *(tri[k][:, :, c] for c in range(3))); C = C[np.arange(len(B)), np.linalg.norm(C - B[:, None], axis=2).argmin(1)]; F = B + n * ((C - B) * n).sum(1)[:, None]
    ang = np.degrees(np.arctan2(-(B[:, 0] - ax[0]), -(B[:, 1] - ax[1]))); f = np.degrees(np.arctan2(-n[:, 0], -n[:, 1])); full = np.maximum(step(ang, *o["side"]), step(f, *o["turned"]) * (f < 150)); full = np.maximum(full, near)
    P = F + (N - F) * full[:, None]; keep = step(-v0[r, 0], 0, .006) * step(B[:, 2], *o["low"]); lid = 1 - step(cKDTree(V[other]).query(B)[0], *o["lids"]); deep = lambda q, X: np.stack([0 * X[:, 0], rigid(V[pair[q]] * M)[:, 1] + soft(B[lid < .5], D[lid < .5], o["soft"][1], X)[:, 1] - X[:, 1], 0 * X[:, 0]], 1)
    hy = hz["hairy"][r]; keep *= np.where(near > .5, 1, step(cKDTree(B[hy]).query(B)[0], 0, o["hairy"])); d = (P - B) * (keep * (1 - lid))[:, None]; d = d + (soft(B, d, .0025) - d) * (1 - near[:, None]) * .6; d = d + deep(r, B) * (keep * lid)[:, None]; de = deep(eye, V[eye])
    for z, a in ((bz, "v"), (bz, "aim"), (hz, "cap_v")): q = z[a].astype(float); q[r] += d; q[eye] += de; z[a] = q.astype(z[a].dtype)
    l = hz["lash.v"].astype(float); k = l[:, 0] < 0; e, i = cKDTree(B[lid > .9]).query(l[k], k=6); g = 1 / (e + 5e-4); l[k] += (d[lid > .9][i] * g[..., None]).sum(1) / g.sum(1)[:, None]; hz["lash.v"] = l.astype(hz["lash.v"].dtype)      # 속눈썹은 난 자리의 눈꺼풀을 따라간다
    np.savez(bp, **bz); np.savez(hp, **hz); m = 1e3 * np.linalg.norm(d, axis=1); fr = (np.abs(ang) < 40) & (near < .1); print("오른쪽 정점 %d, 옮긴 거리(mm) 가운데 %.2f, 90%% %.2f, 가장 큰 곳 %.2f; 정면에서 밀린 거리 90%% %.2f; 귀 가운데 %.2f, 눈꺼풀의 깊이 %.2f~%.2f, 눈알 %.2f" % ((m > .01).sum(), *np.percentile(m[m > .01], [50, 90, 100]), 1e3 * np.percentile(np.linalg.norm(d[fr][:, [0, 2]], axis=1), 90), np.median(m[near > .5]), *(1e3 * f(d[lid > .9][:, 1]) for f in (np.min, np.max)), 1e3 * de[:, 1].mean()))


if __name__ == "__main__":
    main()
