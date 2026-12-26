#!/usr/bin/env python3
"""얼굴의 형태를 도는 영상의 모든 각도에 맞춘다.

실행: python3 pipeline/people/turn/shape.py <설정.json> <모형 폴더> <시험대 폴더>

장마다 모형을 같은 카메라로 그려서 (1) 배경과 만나는 윤곽선과 (2) 이목구비의 특징점이 어긋난 만큼을 재고, 모든 각도의 어긋남을 한꺼번에
줄이는 매끄러운 옮김을 푼다. 카메라도 함께 다시 푼다. 정면에서 이미 맞은 자리, 목, 귀, 머리통은 붙잡아 두고, 눈은 눈꺼풀까지 통째로
옮긴다(하나하나 옮기면 눈꺼풀이 눈알에서 뜬다). 결과: <시험대 폴더>/shape.npz (V, 카메라 P, 장 K)
"""
import sys
import time

import numpy as np
from scipy.interpolate import UnivariateSpline
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

from common import C0, GL, ROOT, edge, frame, matte, nd, os, proj, rot, signed
import conf
import pose
import raster as R

sm = lambda t: (lambda c: c * c * (3 - 2 * c))(np.clip(t, 0, 1))
OVAL = [454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234]
RING = [263, 249, 390, 373, 374, 380, 381, 382, 362, 466, 388, 387, 386, 385, 384, 398]


def spread(X, d):
    c = [0]; D = np.linalg.norm(X - X[0], axis=1)
    while D.max() > d:
        j = D.argmax(); c.append(j); D = np.minimum(D, np.linalg.norm(X - X[j], axis=1))
    return X[c]


class Model:
    def __init__(self, cfg, V):
        self.tp = tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
        z = np.load(os.path.join(ROOT, "pipeline", "templates", "makehuman", "face478.npz")); self.tri = tp.of[z["tri"]][:468]; self.bc = z["bc"][:468].astype(float)
        self.ok = (self.tri >= 0).all(1); self.body = np.unique(tp.f[tp.group == 0]); self.eyes = [np.unique(tp.f[tp.group == g]) for g in (1, 2)]
        T = tp.tris[np.isin(tp.tri_group, (0, 1, 2))]; self.T = T[(V[T][:, :, 2].min(1) > 1.33) & (np.abs(V[T][:, :, 0]).max(1) < 0.2)]

    def marks(self, X):
        return np.where(self.ok[:, None], (X[self.tri] * self.bc[..., None]).sum(1), 0)

    def normals(self, V):
        return R.vnormals(V, self.tp.tris[self.tp.tri_group == 0])


def reference(d, K, cache):
    p = os.path.join(cache, "ref.npz")
    if os.path.exists(p) and np.array_equal(np.load(p)["K"], K):
        z = np.load(p); return z["sd"], z["rb"], z["br"]
    sd, rb, br = [], [], []
    for i in K:
        a = frame(d, i); _, r, m = matte(a); sd.append(nd.gaussian_filter(signed(m), 0.7)); rb.append(r); br.append(a.sum(-1))
    q = [np.stack(x).astype("f2") for x in (sd, rb, br)]; np.savez(p, K=K, sd=q[0], rb=q[1], br=q[2]); return q


def ear(V, v0, M, box, c, P):
    """귀를 영상의 옆모습에서 읽은 네모(왼, 위, 오른, 아래의 화소)와 정면에서 읽은 바깥 끝(x)에 맞춰 통째로 늘이고 옮긴다."""
    b = M.body; lo, hi = np.array(box["lo"]), np.array(box["hi"]); core = b[(v0[b, 0] > box["inner"]) & (v0[b, 1:] > lo).all(1) & (v0[b, 1:] < hi).all(1)]
    p = P[-1]; m = rot(*p[:3]); q = proj(V[core] * 1e3, p)[:, :2]; t = np.array(c["box"], float); a, z = q.min(0), q.max(0); s = (t[2:] - t[:2]) / (z - a); ce, tc = (a + z) / 2, (t[:2] + t[2:]) / 2; dx = c["out"] - V[core, 0].max()
    F = V.copy()
    for g in (1, -1):
        X = V * [g, 1, 1]; d, _ = cKDTree(V[core]).query(X); w = sm(1 - d / c["blend"]); k = w > 0; r = proj(X[k] * 1e3, p); D = np.zeros((k.sum(), 3))
        D[:, 0] = ((r[:, 0] - ce[0]) * s[0] + tc[0] - r[:, 0]) / p[3]; D[:, 2] = -((r[:, 1] - ce[1]) * s[1] + tc[1] - r[:, 1]) / p[3]; D = D @ m / 1e3; D[:, 0] = dx * sm((X[k, 0] - .066) / .02); X[k] += D * w[k][:, None]; F[k] = (X * [g, 1, 1])[k]
    print("귀: 크기 %.2f × %.2f배, 옮김 %.1f, %.1f mm, 바깥으로 %.1f mm" % (s[0], s[1], (tc - ce)[0] / p[3], (tc - ce)[1] / p[3], dx * 1e3)); return F


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; t0 = time.time(); c = cfg["turn"]
    V0 = np.load(os.path.join(work, "body_t.npz"))["aim"].astype(float); M = Model(cfg, V0); gl = GL(); nf = len(os.listdir(os.path.join(out, "f")))
    K = np.arange(0, nf, 5); sd, rb, br = reference(os.path.join(out, "f"), K, out); L = np.load(os.path.join(out, "lm.npz"))["L"][K][:, :468]; PX = c["px"]; hp = c.get("px_hold", 12)       # px_hold: 장마다의 배율을 px에 붙잡는 힘
    X0 = M.marks(V0); body = M.body; tp = M.tp
    w0 = np.full(468, 0.25); f = np.zeros(468, bool)
    for q, r in (((.032, -.09, 1.545), .03), ((0, -.11, 1.52), .035), ((0, -.1, 1.474), .036), ((.036, -.09, 1.57), .03)):
        f |= np.linalg.norm((np.abs(X0 * [1, 0, 0]) + X0 * [0, 1, 1] - q) * [1, .5, 1], axis=1) < r
    w0[f] = 1; w0[(np.abs(X0[:, 0]) > .052) | (X0[:, 1] > -.045) | ~M.ok] = 0
    we = np.where((np.abs(X0[:, 2] - 1.545) < .012) & (np.abs(np.abs(X0[:, 0]) - .032) < .02), .15, 1.0)     # 눈은 통째로 옮기므로 옮김에는 덜 쓴다
    # 카메라의 첫 값: 특징점만으로
    N0 = M.marks(M.normals(V0)); P = []; p = np.array([0, 0, 0, PX, 640, 360.0])
    for l in L:
        for _ in range(3):
            w = np.clip((-(N0 @ rot(*p[:3]).T)[:, 1] - .2) / .3, 0, 1) * w0
            p = least_squares(lambda q: np.r_[((proj(X0 * 1e3, q)[:, :2] - l) * w[:, None] / PX).ravel(), (q[3] - PX) * hp], p, loss="soft_l1", x_scale=[.05, .05, .05, .1, 10, 10]).x
        P.append(p)
    P = np.array(P); print("카메라의 첫 값: 돌림 %.0f~%.0f도, %.0f초" % (np.degrees(P[0, 0]), np.degrees(P[-1, 0]), time.time() - t0), flush=True)
    sel = body[(V0[body, 2] > 1.415) & (V0[body, 2] < 1.645) & (V0[body, 1] < 0) & (V0[body, 0] > -.002)]
    B = [(spread(V0[sel] * 1e3, 9.0), 8.5, 1.0), (spread(V0[sel] * 1e3, 22.0), 24.0, .25)]; nb = sum(len(b[0]) for b in B); lam = np.concatenate([np.full(len(a), l) for a, _, l in B])
    def basis(X):                                            # 왼쪽 반의 바탕을 거울로 두 쪽에 쓴다
        a = np.abs(X * [1, 0, 0]) + X * [0, 1, 1]
        return np.concatenate([np.exp(-((a[:, None] - q[None]) ** 2).sum(-1) / (2 * s * s)) for q, s, _ in B], 1).astype("f4"), np.where(X[:, 0] >= 0, 1.0, -1.0)
    # 붙잡아 두는 자리
    nv = M.normals(V0); rg = np.random.default_rng(0); S0 = np.zeros((3 * nb, 3 * nb)); h = c["hold"]
    fa = sel[(nv[sel, 1] < -.1) & (V0[sel, 2] > 1.43)]; fa = fa[rg.permutation(len(fa))[:500]]; a = body[(V0[body, 2] > 1.38) & (V0[body, 2] < 1.66) & (V0[body, 0] > -.002)]
    a = a[(V0[a, 2] < 1.427) | (V0[a, 1] > -.022) | (V0[a, 2] > 1.645) | (V0[a, 0] > .066)]; a = a[rg.permutation(len(a))[:500]]; bf, ba = basis(V0[fa] * 1e3)[0], basis(V0[a] * 1e3)[0]
    jw = np.where((V0[fa, 2] < 1.478) & (np.abs(V0[fa, 0]) > .012), h["jaw"], 1.0)[:, None]
    for ax, wf in ((0, h["front"]), (1, h["depth"]), (2, h["front"])):
        k = slice(ax * nb, (ax + 1) * nb); S0[k, k] += (bf * jw).T @ (bf * jw) * wf ** 2 + ba.T @ ba
    mid = V0[body[(np.abs(V0[body, 0]) < .0006) & (V0[body, 1] < -.05) & (V0[body, 2] > 1.42) & (V0[body, 2] < 1.62)]] * 1e3; b3 = basis(mid)[0]; S0[:nb, :nb] += b3.T @ b3 * 200
    hd = np.flatnonzero(V0[:, 2] > 1.36); b4, s4 = basis(V0[hd] * 1e3); fade = sm((.0 - V0[hd, 1]) / .03) * sm((V0[hd, 2] - 1.40) / .03); bl, sg = basis(X0 * 1e3)
    eo = [V0[e].mean(0) for e in M.eyes]; EW = np.zeros(len(V0))
    for o in eo: EW = np.maximum(EW, sm((.026 - np.linalg.norm((V0 - o)[:, [0, 2]] * [.85, 1.15], axis=1)) / .012) * (V0[:, 1] < o[1] + .012))
    rest = np.unique(tp.f[tp.group >= 3])
    hb = np.intersect1d(hd, body); dd, jj = cKDTree(V0[hb]).query(V0[rest], k=4); rw = 1 / (dd + 1e-4); rw /= rw.sum(1, keepdims=True)
    V = V0.copy(); co = np.zeros((3, nb)); ey = 0.0; g = lambda a, q: nd.map_coordinates(a.astype("f4"), q.T[::-1], order=1, mode="nearest")

    def contour(V, j, p):
        """모형의 윤곽 가운데 영상에서 살과 배경이 만나는 곳: 화소, 방향, 삼각형, 무게, 모자란 거리(mm), 3차원 자리(m)"""
        if p[0] < np.radians(18): return None
        tid, bc = gl.ids_of(proj(V * 1e3, p), M.T); x, y, n = edge(tid); t, b = M.T[tid[y, x]], bc[y, x]; X = (V[t] * b[..., None]).sum(1); q = np.stack([x, y], 1).astype(float)
        s = g(sd[j], q); e = q - n * s[:, None]; i1, i2 = e - n * 3, e - n * 7
        k = (g(rb[j], i1) > 26) & (g(rb[j], i2) > 30) & (g(br[j], i1) > 300) & (np.abs(g(br[j], i1) - g(br[j], i2)) < 95) & (np.abs(s) < 22) & (x < p[4] + 60)
        k &= (X[:, 1] < -.015) & (X[:, 2] > 1.437) & (X[:, 2] < 1.622) & (np.abs(X[:, 0]) < .058) & (n[:, 0] < .35) & ((n[:, 1] < .5) | ((np.abs(X[:, 0]) < .017) & (p[0] > np.radians(45))))
        return q[k], n[k], t[k], b[k], -s[k] / p[3], X[k] * 1e3 if k.sum() > 8 else None

    te = tp.tris[tp.tri_group == 0]; te = te[(V0[te][:, :, 2].min(1) > 1.40) & (V0[te][:, :, 2].max(1) < 1.512) & (V0[te][:, :, 1].max(1) < .02)]
    LQ = np.load(os.path.join(out, "lm.npz"))["L"][:, :468]
    def jaw(V, i, p):
        """앞에서 본 턱선의 [삼각형, 무게, 방향, 모자란 거리(mm)]. 턱선은 살의 법선이 카메라와 수직이 되는 자리다."""
        n = M.normals(V) @ rot(*p[:3]).T; f = n[te][:, :, 1]; k = (f.min(1) < 0) & (f.max(1) > 0); t, f = te[k], f[k]; a = np.argmin(f, 1); b = np.argmax(f, 1); r = np.arange(len(t)); u = f[r, a] / (f[r, a] - f[r, b]); w = np.zeros((len(t), 3)); w[r, a] = 1 - u; w[r, b] = u
        X = (V[t] * w[..., None]).sum(1); q = proj(X * 1e3, p); o = LQ[i][OVAL]; o = np.concatenate([o[m] + (o[m + 1] - o[m]) * np.linspace(0, 1, 12)[:, None] for m in range(len(o) - 1)]); d, j = cKDTree(o).query(q[:, :2]); e = o[j] - q[:, :2]
        tn = np.gradient(o, axis=0)[j]; nn = np.stack([tn[:, 1], -tn[:, 0]], 1); nn /= np.linalg.norm(nn, axis=1)[:, None] + 1e-9; k = (d < 9 * p[3]) & (j > 14) & (j < len(o) - 14) & (n[t][:, :, 2].mean(1) < .25)
        return t[k], w[k], nn[k], (e * nn).sum(1)[k] / p[3]

    for it in range(c["rounds"]):
        N = M.marks(M.normals(V)); X = M.marks(V) * 1e3; AA = np.zeros((3 * nb, 3 * nb)); bb = np.zeros(3 * nb); rs, rl, re = [], [], []; ct = co.reshape(-1)
        for j in range(len(K)):
            vis = lambda q: np.clip((-(N @ rot(*q[:3]).T)[:, 1] - .25) / .3, 0, 1) * w0
            for u in range(1 if it else 0):
                s = contour(V, j, P[j]); w = vis(P[j]); ha = s is not None and s[5] is not None
                if ha: xy, n, _, _, res, Xs = s; e0 = xy + n * (res * P[j, 3])[:, None]; kw = np.sqrt(40 / max(len(Xs), 40)) * 1.2
                fn = lambda q: np.r_[((proj(X, q)[:, :2] - L[j]) * w[:, None] / PX).ravel(), ((proj(Xs, q)[:, :2] - e0) * n).sum(1) / PX * kw if ha else [], (q[3] - PX) * hp, (q[1] - P[j, 1]) * 20]
                P[j] = least_squares(fn, P[j], loss="soft_l1", f_scale=.8, x_scale=[.05, .05, .05, .1, 10, 10], max_nfev=8).x
            s = contour(V, j, P[j]); m = rot(*P[j, :3]); w = vis(P[j]); r = (L[j] - proj(X, P[j])[:, :2]) / P[j, 3]; rl.append(np.median(np.linalg.norm(r[w > .3], axis=1)))
            ek = [i for i in RING if w[i] > .3]
            if P[j, 0] > np.radians(25) and ek: re.append(np.median(r[ek, 0]) / m[0, 1])
            w = w * we; u = w > .02; hu = np.sqrt(1 / np.maximum(1, np.linalg.norm(r, axis=1) / 2)) * w * .4
            for ax, sn in ((0, 1), (2, -1)):
                J = np.concatenate([bl[u] * (m[ax, 0] * sg[u])[:, None], bl[u] * m[ax, 1], bl[u] * m[ax, 2]], 1) * hu[u][:, None]; y = sn * r[u, 0 if ax == 0 else 1] * hu[u]; AA += J.T @ J; bb += J.T @ (y + J @ ct)
            if s is not None and s[5] is not None:
                xy, n, t, b, res, _ = s; b2, s2 = basis((V0[t] * b[..., None]).sum(1) * 1e3); d = n[:, :1] * m[0] - n[:, 1:] * m[2]; k = np.sqrt(1 / np.maximum(1, np.abs(res) / 2.5)) * .8
                J = np.concatenate([b2 * (d[:, 0] * s2)[:, None], b2 * d[:, 1:2], b2 * d[:, 2:3]], 1) * k[:, None]; AA += J.T @ J; bb += J.T @ (res * k + J @ ct); rs.append(res)
        jr = []
        for i in (0, 5, 10, 15):
            p = P[i // 5]; t, w_, n, res = jaw(V, i, p); jr.append(np.abs(res)); m = rot(*p[:3]); b2, s2 = basis((V0[t] * w_[..., None]).sum(1) * 1e3); d = n[:, :1] * m[0] - n[:, 1:] * m[2]; k = np.sqrt(1 / np.maximum(1, np.abs(res) / 3)) * c["jaw"]
            J = np.concatenate([b2 * (d[:, 0] * s2)[:, None], b2 * d[:, 1:2], b2 * d[:, 2:3]], 1) * k[:, None]; AA += J.T @ J; bb += J.T @ (res * k + J @ ct)
        if it: ey = float(np.clip(ey + .7 * np.median(re), -8, 8))
        co = np.linalg.solve(AA + S0 * (2 if it < 3 else 1) + np.diag(np.tile(lam, 3)) * 4, bb).reshape(3, nb); D = (b4 @ co.T) * np.stack([s4, np.ones(len(hd)), np.ones(len(hd))], 1) / 1e3 * fade[:, None]
        F = np.zeros_like(V); F[hd] = D; e = np.array([0, ey / 1e3, 0]); F = F * (1 - EW)[:, None] + e * EW[:, None]
        for i in M.eyes: F[i] = e
        F[rest] = (F[hb[jj]] * rw[..., None]).sum(1); V = V0 + F; a = np.abs(np.concatenate(rs))
        print("%d 윤곽 중앙 %.2f, 90%% %.2f | 정면의 턱선 %.2f | 특징점 중앙 %.2f mm | 눈의 깊이 %+.1f | 가장 큰 옮김 %.1f mm | %.0f초" % (it, np.median(a), np.percentile(a, 90), np.median(np.concatenate(jr)), np.median(rl), ey, np.linalg.norm(F[hd], axis=1).max() * 1e3, time.time() - t0), flush=True)
    V = ear(V, np.load(os.path.join(work, "body_t.npz"))["v0"], M, cfg["fit"]["face"]["ear"], c["ear"], P)
    # 모든 장의 카메라: 고르게 도는 움직임이므로 매끄럽게 잇는다
    A = np.stack([UnivariateSpline(K, P[:, i], k=3, s=len(K) * v ** 2)(np.arange(nf)) for i, v in enumerate((.0025, .002, .002, .003, .3, .3))], 1)
    print("매끄럽게 이은 카메라와의 차이: 돌림 %.2f도, 자리 %.1f 화소" % (np.degrees(np.abs(A[K] - P)[:, 0]).max(), np.abs(A[K] - P)[:, 4:].max()))
    np.savez(os.path.join(out, "shape.npz"), V=V, P=A, K=K, PK=P)


if __name__ == "__main__":
    main()
