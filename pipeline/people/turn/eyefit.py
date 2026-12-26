#!/usr/bin/env python3
"""눈이 열린 자리를 영상에 맞춘다. 눈꺼풀과 눈알을 함께 옮기고, 열린 너비와 높이를 늘리거나 줄인다.

실행: python3 pipeline/people/turn/eyefit.py <설정.json> <모형 폴더> <시험대 폴더>      (settle.py 다음, lash.py 앞)

특징점으로만 맞춘 눈은 2 mm쯤 어긋나서, 눈의 흰자가 눈꺼풀에 묻고 눈꺼풀의 가장자리가 흰자에 묻었다. 살은 붉고 흰자와 눈동자는 잿빛이므로, 영상에서
붉지 않은 곳을 열린 자리로 보고 모형의 눈알이 보이는 자리와 겹치는 몫을 가장 크게 한다. 왼눈과 오른눈을 따로 푼다.
"""
import sys

import numpy as np
from scipy.optimize import minimize

from common import GL, ROOT, cams, frame, nd, os, proj
import carve
import conf


def main():
    import pose
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["eyefit"]; tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); f = os.path.join(work, "body_t.npz"); b = dict(np.load(f)); V = b["v"].copy(); cam = np.load(os.path.join(out, cams(out)))["P"]; gl = GL(); fd = os.path.join(out, "f")
    T = tp.tris[np.isin(tp.tri_group, (0, 1, 2))]; g = tp.tri_group[np.isin(tp.tri_group, (0, 1, 2))]; k = (V[T][:, :, 2].min(1) > 1.42) & (V[T][:, :, 1].mean(1) < .02); T, g = T[k], g[k]; ev = [np.unique(tp.tris[tp.tri_group == s]) for s in (1, 2)]; C = [carve.ball(V[e]) for e in ev]
    W = []
    for e, c in zip(ev, C): d = np.linalg.norm((V - c) * [1, .8, 1.25], axis=1); w = np.clip((o["reach"][1] - d) / (o["reach"][1] - o["reach"][0]), 0, 1); w = w * w * (3 - 2 * w); w[e] = 1; W.append(w)
    def move(qs):
        X = V.copy()
        for w, c, q in zip(W, C, qs): X += w[:, None] * (np.array(q[:3]) / 1e3 + (np.array([q[3], 1, q[4]]) - 1) * (V - c))
        return X
    x0 = np.array([0, 0, 0, 1, 1.0]); one = lambda e, q: [q, x0] if e == 0 else [x0, q]
    seen = []
    for i, eyes in [(i, (0, 1) if i <= o["both"] else (0,)) for i in o["frames"]]:
        a = frame(fd, i); red = nd.gaussian_filter((a[..., 0] - a[..., 2]) / (a.sum(-1) / 3 + 8), .7); tid, _ = gl.ids_of(proj(V * 1e3, cam[i]), T)
        for e in eyes:
            m = (tid >= 0) & (g[np.maximum(tid, 0)] == e + 1); y, x = np.nonzero(m)
            if len(y) < 80: continue
            box = np.s_[max(0, y.min() - 8):y.max() + 9, max(0, x.min() - 10):x.max() + 11]; r = red[box]; near = nd.binary_dilation(m[box], iterations=5); q = r < o["grey"]; l, n = nd.label(q & near)
            if not n: continue
            q = l == 1 + np.argmax(np.bincount(l.ravel())[1:]); seen.append((i, e, box, nd.binary_fill_holes(nd.binary_closing(np.pad(q, 6), iterations=4)[6:-6, 6:-6])))
    def miss(q, eye):
        Q = move(one(eye, q)) * 1e3; r = []; last = None
        for i, e, box, m in seen:
            if e != eye: continue
            if last != i: tid, _ = gl.ids_of(proj(Q, cam[i]), T); last = i
            v = (tid[box] >= 0) & (g[np.maximum(tid[box], 0)] == e + 1); s = lambda z: nd.gaussian_filter(z.astype("f4"), 1.2); A, B = s(v), s(m); r.append(1 - 2 * np.minimum(A, B).sum() / (A.sum() + B.sum()))
        return float(np.mean(r)) + .004 * np.sum((np.array(q[:3]) / 3) ** 2) + .1 * ((q[3] - 1) ** 2 + (q[4] - 1) ** 2)
    qs = []
    for e, m in ((0, 1), (1, -1)): r = minimize(miss, x0, args=(e,), method="Nelder-Mead", options=dict(maxfev=o["evals"], initial_simplex=np.array([x0, *[x0 + d for d in np.diag([-2.0 * m, 1.5, 1.0, .06, .08])]]))); qs.append(r.x); print("%s눈: 옆 %.1f, 뒤 %.1f, 위 %.1f mm, 너비 %.2f배, 높이 %.2f배, 겹치지 않는 몫 %.3f -> %.3f" % ("왼오른"[e:e + 1 + e], *r.x, miss(x0, e), r.fun))
    X = move(qs); hz = dict(np.load(os.path.join(work, "hair.npz"))); body = np.unique(tp.f[tp.group == 0]); d = X - V; hz["cap_v"] = hz["cap_v"].copy(); hz["cap_v"][body] += d[body]; b["v"] = X; np.savez(f, **b); np.savez(os.path.join(work, "hair.npz"), **hz)


if __name__ == "__main__":
    main()
