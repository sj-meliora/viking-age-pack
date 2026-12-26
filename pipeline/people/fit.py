#!/usr/bin/env python3
"""T 자세의 바탕 메시를 그림의 윤곽과 얼굴의 기준점에 맞게 휜다.

실행: python3 pipeline/people/fit.py <설정.json> <출력 폴더>

되풀이할 때마다 메시의 윤곽에 놓인 정점을 그림의 윤곽에서 가장 가까운 점으로 (윤곽에 수직인 방향으로만) 당기고,
옮긴 양이 이웃과 매끄럽게 이어지도록(이중 라플라시안) 풀어서 나머지 정점을 따라오게 한다. 좌우는 늘 같게 한다.
머리카락, 손, 발의 윤곽은 몸의 윤곽이 아니라서 뺀다(설정의 fit.skip).
"""
import json
import os
import sys

import numpy as np
import scipy.sparse as sp
from PIL import Image
from scipy import ndimage as nd
from scipy.sparse.linalg import splu
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import carve  # noqa: E402
import conf  # noqa: E402
import pose  # noqa: E402
import raster as R  # noqa: E402


def contour(mask, H, height):
    """윤곽의 점들(m)과 바깥을 향하는 2차원 법선. 화면의 x와 높이 z."""
    s = R.SPAN * H / height
    sd = nd.gaussian_filter(nd.distance_transform_edt(mask) - nd.distance_transform_edt(~mask), 2.0)
    e = mask & ~nd.binary_erosion(mask)
    y, x = np.nonzero(e)
    gy, gx = np.gradient(-sd)
    n = np.stack([gx[y, x], -gy[y, x]], 1)
    n /= np.linalg.norm(n, axis=1)[:, None] + 1e-9
    off = sd[y, x] / s                      # 화소의 안쪽으로 들어온 만큼 되돌린다
    p = np.stack([(x + 0.5 - mask.shape[1] / 2) / s, height - (y + 0.5 - R.TOP * H) / s], 1) + n * off[:, None]
    return p, n


def boxes(p, bs):
    m = np.zeros(len(p), bool)
    for x0, z0, x1, z1 in bs:
        m |= (p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > z0) & (p[:, 1] < z1)
    return m


class Fitter:
    def __init__(self, tp, V, height):
        self.tp, self.V0, self.V, self.height = tp, V.copy(), V.copy(), height
        n = len(V)
        self.n = n
        E = np.concatenate([tp.f[:, [0, 1]], tp.f[:, [1, 2]], tp.f[:, [2, 3]], tp.f[:, [3, 0]]])
        E = E[E[:, 0] != E[:, 1]]
        A = sp.coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), (n, n)).tocsr()
        A = ((A + A.T) > 0).astype(float)
        d = np.asarray(A.sum(1)).ravel()
        self.A = A
        L = sp.eye(n) - sp.diags(1 / np.maximum(d, 1)) @ A
        self.LL = (L.T @ L).tocsr()
        self.body = tp.body
        # 좌우의 짝
        t = cKDTree(tp.v)
        dist, self.mir = t.query(tp.v * [-1, 1, 1])
        self.mir_ok = dist < 2e-4
        print("좌우의 짝이 맞는 정점 %.3f" % self.mir_ok.mean())
        self.T = tp.tris[tp.tri_group == 0]
        # 눈알과 속눈썹은 따로 푼다(머리를 따라 옮긴다)
        self.extra = np.setdiff1d(np.arange(n), self.body)

    def symm(self, d):
        m = d[self.mir] * [-1, 1, 1]
        d = np.where(self.mir_ok[:, None], (d + m) / 2, d)
        return d

    def solve(self, rows, lam, eps=1e-4):
        """rows: (정점들, 섞는 비율, 방향(3), 목표 거리, 무게)의 묶음들. 처음 모양(V0)에서 옮긴 양을 푼다."""
        n = self.n
        K = sp.block_diag([self.LL * lam + sp.eye(n) * eps] * 3).tocsr()
        I, Jx, vals, b = [], [], [], []
        k = 0
        for idx, bc, dirs, tgt, w in rows:
            m = len(idx)
            r = np.arange(k, k + m)
            sw = np.sqrt(w)
            for c in range(3):
                for q in range(idx.shape[1]):
                    I.append(r); Jx.append(idx[:, q] + c * n); vals.append(dirs[:, c] * bc[:, q] * sw)
            b.append(tgt * sw)
            k += m
        C = sp.coo_matrix((np.concatenate(vals), (np.concatenate(I), np.concatenate(Jx))), (k, 3 * n)).tocsr()
        # 지난 되풀이의 자리 가까이에 두지 않고 V0에서 다시 푼다. 매끄러움은 V0의 모양을 기준으로 잰다
        M = (K + C.T @ C).tocsc()
        d = splu(M, permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True)).solve(C.T @ np.concatenate(b))
        d = d.reshape(3, n).T
        return self.symm(d)


def silhouette_rows(F, view, pts, nrm, skip_v, W=1152, H=864, maxd=0.05, w=1.0, face=0.35, near=0.0025):
    """메시의 윤곽에 놓인 정점마다, 그림의 윤곽까지 가야 할 거리."""
    Q = R.project(F.V, view, W, H, F.height)
    tid, _, _ = R.raster(Q, F.T, W, H)
    M = tid >= 0
    s = R.SPAN * H / F.height
    b = M & ~nd.binary_erosion(M)
    y, x = np.nonzero(b)
    N = R.vnormals(F.V, F.T)
    ax = {"front": (0, 1), "left": (1, 0)}[view]
    p2 = np.stack([F.V[:, ax[0]], F.V[:, 2]], 1)
    n2 = np.stack([N[:, ax[0]], N[:, 2]], 1)
    facing = np.abs(N[:, ax[1]])
    d, _ = cKDTree(np.stack([(x + 0.5 - W / 2) / s, F.height - (y + 0.5 - R.TOP * H) / s], 1)).query(p2)
    c = np.zeros(F.n, bool)
    c[F.body] = True
    c &= (d < near) & (facing < face) & ~skip_v
    i = np.flatnonzero(c)
    nn = n2[i] / (np.linalg.norm(n2[i], axis=1)[:, None] + 1e-9)
    # 법선도 비슷한 점 가운데 가장 가까운 것
    k = 0.03
    t = cKDTree(np.concatenate([pts, nrm * k], 1))
    dd, j = t.query(np.concatenate([p2[i], nn * k], 1))
    ok = (dd < maxd) & ((nrm[j] * nn).sum(1) > 0.6)
    i, j = i[ok], j[ok]
    m = nrm[j]
    dirs = np.zeros((len(i), 3))
    dirs[:, ax[0]], dirs[:, 2] = m[:, 0], m[:, 1]
    base = np.stack([F.V0[i, ax[0]], F.V0[i, 2]], 1)
    tgt = ((pts[j] - base) * m).sum(1)
    res = np.abs(((pts[j] - p2[i]) * m).sum(1))
    return (i[:, None], np.ones((len(i), 1)), dirs, tgt, np.full(len(i), w)), res


def point_rows(F, idx, bc, axis, target, w):
    """점(정점 하나나 삼각형 위의 자리)을 한 축에서 목표의 자리로 당긴다."""
    idx, bc, target = np.atleast_2d(idx), np.atleast_2d(bc), np.atleast_1d(np.asarray(target, float))
    dirs = np.zeros((len(idx), 3))
    dirs[:, axis] = 1
    return idx, bc, dirs, target - (F.V0[idx, axis] * bc).sum(1), np.broadcast_to(np.asarray(w, float), (len(idx),)).copy()


def face_rows(F, cfg):
    """얼굴의 특징점 478개와 손으로 잰 점(정수리, 귀)."""
    fc = cfg["fit"]["face"]
    z = np.load(os.path.join(ROOT, "pipeline", "templates", "makehuman", "face478.npz"))
    tri, bc = F.tp.of[z["tri"]], z["bc"].astype(float)
    ok = (tri >= 0).all(1)
    bc[~ok] = 0
    X = np.array(json.load(open(os.path.join(ROOT, fc["landmarks"])))["front"])
    on = ok & np.isin(tri[:, 0], F.body)                     # 눈알 위의 점은 눈알을 놓을 때 쓴다
    P = (F.V0[tri] * bc[..., None]).sum(1)
    x0 = np.median(X[:, 0] - P[:, 0])                  # 그림에서 얼굴이 한쪽으로 치우친 만큼
    X = X - [x0, 0, 0]
    # 검출기의 깊이를 옆모습에서 읽은 깊이에 맞춘다(기울기, 고개의 숙임, 자리)
    sd = np.array(fc["side"], float)
    k = sd[:, 0].astype(int)
    B = lambda i: np.stack([X[i, 2], X[i, 1] - 1.52, np.ones(len(i))], 1)
    co = np.linalg.lstsq(B(k), sd[:, 1] / 100, rcond=None)[0]
    left = sd[:, 1] / 100 - B(k) @ co
    print({int(a): round(float(b) * 1e3, 1) for a, b in zip(k, left)})
    print("옆모습과 검출기의 깊이 차이: 중앙 %.1f mm, 최대 %.1f mm (%d번)" % (np.median(np.abs(left)) * 1e3, np.abs(left).max() * 1e3, k[np.abs(left).argmax()]))
    # 남는 차이는 얼굴 위에서 부드럽게 나눠 더한다
    key = np.stack([np.abs(X[:, 0]), X[:, 1]], 1)
    corr = RBFInterpolator(key[k], left, kernel="linear", smoothing=1e-3)(key)
    near = np.exp(-(cKDTree(key[k]).query(key)[0] / 0.02) ** 2)
    Yd = B(np.arange(len(X))) @ co + corr * near
    rows = [point_rows(F, tri[on], bc[on], 0, X[on, 0], 1.0), point_rows(F, tri[on], bc[on], 2, X[on, 1], 1.0),
            point_rows(F, tri[on], bc[on], 1, Yd[on], 0.35 * np.clip((0.056 - np.abs(X[on, 0])) / 0.018, 0.0, 1) + 0.003)]
    for q in fc["points"]:
        i = F.body[np.argmax(F.V0[F.body, 2])] if q.get("v") == "top" else F.tp.of[q["i"]]
        for a, k in enumerate("xyz"):
            if k in q:
                rows.append(point_rows(F, [[i]], [[1.0]], a, [q[k]], 3.0))
    # 귀: 옆모습에서 읽은 여섯 점으로 통째로 옮긴다(크기, 기울기, 자리)
    e = fc["ear"]
    q = np.array(e["pairs"], float)
    p0 = F.V0[F.tp.of[q[:, 0].astype(int)]][:, 1:]
    A = np.linalg.lstsq(np.c_[p0, np.ones(len(p0))], q[:, 1:], rcond=None)[0]
    v0 = F.V0[F.body]
    ear = F.body[(v0[:, 0] > e["inner"]) & (v0[:, 1:] > e["lo"]).all(1) & (v0[:, 1:] < e["hi"]).all(1)]
    to = np.c_[F.V0[ear, 1:], np.ones(len(ear))] @ A
    print("귀 %d점, 여섯 점의 차이 %.1f mm" % (len(ear), np.linalg.norm(np.c_[p0, np.ones(len(p0))] @ A - q[:, 1:], axis=1).mean() * 1e3))
    rows += [point_rows(F, ear[:, None], np.ones((len(ear), 1)), a, t, 0.6)
             for a, t in ((0, F.V0[ear, 0] - F.V0[ear, 0].max() + e["outer"] + 0.001), (1, to[:, 0]), (2, to[:, 1]))]
    return rows, (tri, bc, X, on, x0)


def plain(F, V, cfg):
    """옷에 늘 가려지는 곳의 잔 굴곡을 편다. 이 몸은 옷의 바탕일 뿐이라서 그런 곳의 세부는 만들지 않는다."""
    w = np.zeros(F.n)
    for c, r, k in cfg:
        d = np.linalg.norm((F.V0 - c) * [1, 1, 1], axis=1)
        dm = np.linalg.norm((F.V0 - np.array(c) * [-1, 1, 1]), axis=1)
        w = np.maximum(w, np.clip(1.5 - np.minimum(d, dm) / r, 0, 1) * k)
    D = sp.diags(1 / np.maximum(np.asarray(F.A.sum(1)).ravel(), 1))
    P = V.copy()
    for _ in range(60):
        P += w[:, None] * 0.6 * (D @ (F.A @ P) - P)
    return P


def main():
    cfg = conf.load(sys.argv[1])
    out = sys.argv[2]
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
    V, J = pose.to_t(tp, cfg)
    F = Fitter(tp, V, cfg["height"])
    fc = cfg["fit"]
    F.V0 = plain(F, F.V0, fc["plain"])
    F.V = F.V0.copy()
    con = {}
    for v in ("front", "left"):
        m = np.asarray(Image.open(os.path.join(out, "mask-%s.png" % v))) > 127
        p, n = contour(m, m.shape[0], cfg["height"])
        keep = ~boxes(p, fc["skip"][v])
        p, n = p[keep], n[keep]
        for line in fc.get("extra", {}).get(v, []):      # 머리카락에 가린 곳을 손으로 찍은 선
            q = np.array(line["pts"], float)
            for a, b in zip(q[:-1], q[1:]):
                k = np.linspace(0, 1, 40)[:, None]
                g = a * (1 - k) + b * k
                t = (b - a) / np.linalg.norm(b - a)
                nn = np.array([t[1], -t[0]]) * line["side"]
                for m_ in ((1, -1) if v == "front" else (1,)):
                    p = np.concatenate([p, g * [m_, 1]]); n = np.concatenate([n, np.repeat([nn * [m_, 1]], 40, 0)])
        con[v] = (p, n)
    skip_v = {}
    head = np.asarray(sum(tp.w[:, i] for i, b in enumerate(tp.bones) if pose.is_face(b)))
    for v, ax in (("front", 0), ("left", 1)):
        skip_v[v] = np.zeros(F.n, bool)
        names = fc["skip_bones"][v]
        w = sum(tp.w[:, i] for i, b in enumerate(tp.bones) if any(b.startswith(q) for q in names))
        skip_v[v] = (np.asarray(w) > 0.3) | ((head > 0.3) & (np.abs(F.V0[:, 0]) > 0.006))
    for it in range(fc["iterations"]):
        k = it / max(fc["iterations"] - 1, 1)
        lam = fc["smooth"][0] * (fc["smooth"][1] / fc["smooth"][0]) ** k
        rows, msg = [], []
        for v in ("front", "left"):
            r, res = silhouette_rows(F, v, *con[v], skip_v[v], maxd=0.06 - 0.035 * k)
            rows.append(r); msg.append("%s %d점 중앙 %.1f mm 95%% %.1f mm" % (v, len(res), np.median(res) * 1e3, np.percentile(res, 95) * 1e3))
        d = F.solve(rows, lam)
        F.V = F.V0 + d
        print(it, "%.2g" % lam, " | ".join(msg), flush=True)
    # 얼굴: 몸의 윤곽을 그대로 두고 특징점과 옆얼굴의 선을 더한다. 옆얼굴의 선은 가운데의 정점에만 맞춘다
    fr, (tri, bc, X, on, x0) = face_rows(F, cfg)
    for it in range(fc["face"]["iterations"]):
        k = it / max(fc["face"]["iterations"] - 1, 1)
        lam = fc["face"]["smooth"][0] * (fc["face"]["smooth"][1] / fc["face"]["smooth"][0]) ** k
        rows, msg = list(fr), []
        for v in ("front", "left"):
            r, res = silhouette_rows(F, v, *con[v], skip_v[v] | (head > 0.3), maxd=0.025)
            rows.append(r); msg.append("%s %d점 중앙 %.1f mm" % (v, len(res), np.median(res) * 1e3))
        F.V = F.V0 + F.solve(rows, lam)
        P = (F.V[tri] * bc[..., None]).sum(1)[on]
        e = np.hypot(P[:, 0] - X[on, 0], P[:, 2] - X[on, 1])
        print("얼굴", it, "%.2g" % lam, " | ".join(msg), "| 특징점 중앙 %.2f mm 95%% %.2f mm" % (np.median(e) * 1e3, np.percentile(e, 95) * 1e3), flush=True)
    # 특징점에 하나하나 맞춘 얼굴은 이목구비가 뭉개진다. 비례만 가져와서 다시 깎는다 (carve.py)
    v, aim = carve.carve(tp, F.V, F.V0, cfg)
    np.savez(os.path.join(out, "body_t.npz"), v=v, aim=aim, v0=F.V0, raw=F.V, **{"j_" + k: v for k, v in J.items()})


if __name__ == "__main__":
    main()
