#!/usr/bin/env python3
"""얼굴과 머리카락의 깊이를 영상의 장과 장 사이의 어긋남으로 다듬는다.

실행: python3 pipeline/people/turn/settle.py <설정.json> <모형 폴더> <시험대 폴더> [--rounds=5]      (shape.py, hair.py, hairfit.py 다음)

한 장의 색을 모형에 비추고, 그 모형을 다른 장의 카메라로 본 그림을 만들어 실제 장과 견준다. 모형의 깊이와 카메라가 맞으면 두 그림이
겹친다. 어긋난 만큼(광학 흐름)을 겉면의 법선 방향의 옮김과 카메라의 고침으로 나눠, 모든 짝과 윤곽을 한꺼번에 푼다. 살과 머리카락이
같은 옮김을 쓴다. 눈은 통째로 옮긴다. 결과: 모형 폴더의 body_t.npz와 hair.npz를 고쳐 쓰고, 카메라는 시험대의 settled.npz에 쓴다.
aim.py로 장마다 카메라를 푼 뒤에 --again으로 한 번 더 돌리면, 앞의 카메라에서 이어서 다듬는다
"""
import sys
import time

import cv2
import numpy as np
from scipy.spatial import cKDTree

from common import GL, H, ROOT, W, edge, frame, matte, nd, os, proj, rot, signed
import conf
import pose
import raster as R
from shape import sm, spread

HAIR = ("braid_l", "braid_r", "knot", "fall")


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; opt = dict(x[2:].split("=") if "=" in x else (x[2:], "1") for x in sys.argv[4:]); t0 = time.time(); fd = os.path.join(out, "f")
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); bz = dict(np.load(os.path.join(work, "body_t.npz"))); hz = dict(np.load(os.path.join(work, "hair.npz"))); cz = dict(np.load(os.path.join(out, "settled.npz" if "again" in opt else "shape.npz"))); cam = cz["P"].copy()
    body = np.unique(tp.f[tp.group == 0]); V = bz["v"].copy(); V[body] = hz["cap_v"][body]; T0 = tp.tris[tp.tri_group == 0]; T0 = T0[(V[T0][:, :, 2].min(1) > 1.33) & (np.abs(V[T0][:, :, 0]).max(1) < .2)]; Te = tp.tris[np.isin(tp.tri_group, (1, 2))]
    P, T, G, n = [V], [T0, Te], [np.zeros(len(T0), int), np.ones(len(Te), int)], len(V); at = {}
    for g in HAIR: at[g] = slice(n, n + len(hz[g + ".v"])); P.append(hz[g + ".v"]); T.append(hz[g + ".t"] + n); G.append(np.full(len(hz[g + ".t"]), 2)); n += len(P[-1])
    P, T, G = np.concatenate(P), np.concatenate(T), np.concatenate(G); P0 = P.copy(); gl = GL(); nf = len(cam)
    # 바탕: 왼쪽 반의 겉면에 고르게 놓은 점들
    used = np.unique(T); q = P[used]; q = q[(q[:, 0] > -.002) & (q[:, 2] > 1.39)] * 1e3; B = [(spread(q, 11.0), 10.0, 1.0), (spread(q, 30.0), 30.0, .3)]; nb = sum(len(b[0]) for b in B); lam = np.concatenate([np.full(len(a), l) for a, _, l in B])
    def basis(X):
        a = np.abs(X * [1, 0, 0]) + X * [0, 1, 1]; return np.concatenate([np.exp(-((a[:, None] - c[None]) ** 2).sum(-1) / (2 * s * s)) for c, s, _ in B], 1).astype("f4"), np.clip(X[:, 0] / 6, -1, 1)
    kn = np.arange(0, nf + 39, 40); nk = len(kn)
    def cam_row(i):                                          # 장 i의 카메라의 고침 = 매듭의 고침을 이은 값
        w = np.zeros(nk); a = min(i // 40, nk - 2); u = (i - kn[a]) / 40; w[a], w[a + 1] = 1 - u, u; return w
    US = np.array([.01, .01, .01, .01, 1, 1])                # 카메라의 여섯 값의 자릿수
    def cam_jac(X, p):
        b = proj(X, p)[:, :2]; J = np.zeros((len(X), 2, 6))
        for c in range(6): e = p.copy(); e[c] += US[c]; J[:, :, c] = proj(X, e)[:, :2] - b
        return J
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); dis.setFinestScale(0); Fr = {}
    def fr(i):
        if i not in Fr: a = frame(fd, i); _, rb, m = matte(a); Fr[i] = (a, signed(m), rb)
        return Fr[i]
    pairs = [(i, j) for i in range(0, nf, 12) for j in ((i + 24, i + 48) if i % 24 else (i - 24, i + 48, i + 72)) if 0 <= j < nf]; rg = np.random.default_rng(0); eo = [V[np.unique(tp.f[tp.group == g])].mean(0) for g in (1, 2)]
    if "check" in opt: pairs = pairs[::3]
    bx = cfg["fit"]["face"]["ear"]; v0 = bz["v0"]; core = body[(v0[body, 0] > bx["inner"]) & (v0[body, 1:] > np.array(bx["lo"])).all(1) & (v0[body, 1:] < np.array(bx["hi"])).all(1)]
    in_ear = lambda X: (np.abs(X[..., 0]) > P[core, 0].min() - .002) & (np.abs(X[..., 1:] - (P[core, 1:].min(0) + P[core, 1:].max(0)) / 2) < np.ptp(P[core, 1:], axis=0) / 2 + .002).all(-1)
    for it in range(int(opt.get("rounds", 5))):
        Nv = R.vnormals(P, T); Nv /= np.linalg.norm(Nv, axis=1)[:, None] + 1e-12; nu = 3 * nb + 6 * nk; big = []; AA = np.zeros((nu, nu)); bb = np.zeros(nu); st, so = [], []; view = {}
        def look(i):
            if i in view: return view[i]
            p = cam[i]; Q = proj(P * 1e3, p); tid, bc = gl.ids_of(Q, T); m = tid >= 0; t = T[np.maximum(tid, 0)]; X = np.einsum("hwk,hwkc->hwc", bc, P[t]) * 1e3; N = np.einsum("hwk,hwkc->hwc", bc, Nv[t]); N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-9
            z = np.where(m, np.einsum("hwk,hwk->hw", bc, Q[t][..., 2]), 1e6); view[i] = (tid, m, X.astype("f4"), N.astype("f4"), z.astype("f4")); return view[i]
        def add(F, sg, C, i, j, Ji, Jj, r, w):
            """행: C·(F의 옮김) + Jj·δj - Ji·δi = r. C: (점, 3)."""
            C = C * np.stack([sg, np.ones(len(sg)), np.ones(len(sg))], 1); sw = w
            big.append((F, C.astype("f4"), sw.astype("f4")))
            for a in range(3): bb[a * nb:(a + 1) * nb] += F.T @ (sw * C[:, a] * r)
            K = np.einsum("k,nc->nkc", cam_row(j), Jj).reshape(len(r), -1); K = K - np.einsum("k,nc->nkc", cam_row(i), Ji).reshape(len(r), -1) if Ji is not None else K
            o = 3 * nb; AA[o:, o:] += (K * sw[:, None]).T @ K; bb[o:] += K.T @ (sw * r)
            for a in range(3): q = (F * (sw * C[:, a])[:, None]).T @ K; AA[a * nb:(a + 1) * nb, o:] += q; AA[o:, a * nb:(a + 1) * nb] += q.T
        for i, j in pairs:
            A, (tid, m, X, N, z) = fr(i), look(j); zi = look(i)[4]; pi, pj = cam[i], cam[j]; mi, mj = rot(*pi[:3]), rot(*pj[:3]); qi = proj(X.reshape(-1, 3), pi).reshape(H, W, 3).astype("f4"); im = cv2.remap(A[0], qi[..., 0], qi[..., 1], cv2.INTER_LINEAR); d = cv2.remap(zi, qi[..., 0], qi[..., 1], cv2.INTER_NEAREST); ci, cj = -(N @ mi[1]), -(N @ mj[1]); sdi = cv2.remap(A[1], qi[..., 0], qi[..., 1], cv2.INTER_LINEAR)
            ok = m & (np.abs(d - qi[..., 2]) < 3) & (ci > .30) & (cj > .30) & (sdi < -3) & (X[..., 2] > 1405); A2 = fr(j); ok &= A2[1] < -3; im = np.where(ok[..., None], im, A2[0]); g0, g1 = (cv2.cvtColor(v.clip(0, 255).astype("u1"), cv2.COLOR_RGB2GRAY) for v in (im, A2[0]))
            bx = np.s_[40:H, max(0, int(pj[4]) - 330):int(pj[4]) + 330]; f, b = np.zeros((2, H, W, 2), "f4"); f[bx] = dis.calc(g0[bx].copy(), g1[bx].copy(), None); b[bx] = dis.calc(g1[bx].copy(), g0[bx].copy(), None); yy, xx = np.mgrid[0:H, 0:W].astype("f4"); fb = np.linalg.norm(f + cv2.remap(b, xx + f[..., 0], yy + f[..., 1], cv2.INTER_LINEAR), axis=-1)
            gx = nd.uniform_filter(cv2.Sobel(g1.astype("f4"), cv2.CV_32F, 1, 0) ** 2, 9); e = nd.binary_erosion(ok, iterations=5) & (fb < 1.2) & (np.linalg.norm(f, axis=-1) < 25) & (gx > 60) & (tid >= 0); e &= G[np.maximum(tid, 0)] != 1; e &= ~((G[np.maximum(tid, 0)] == 0) & in_ear(X / 1e3))
            y, x = np.nonzero(e); k = rg.permutation(len(y))[:1100]; y, x = y[k], x[k]
            if len(y) < 50: continue
            Xs, Ns, r = X[y, x].astype(float), N[y, x].astype(float), f[y, x].astype(float); st.append(np.linalg.norm(r, axis=1)); a = np.stack([mj[0] @ mi[1], -(mj[2] @ mi[1])]) * pj[3]; nvi = Ns @ mi[1]; F, sg = basis(Xs); Ji, Jj = cam_jac(Xs, pi), cam_jac(Xs, pj)
            w = 1 / np.maximum(1, np.linalg.norm(r, axis=1) / 2) * np.clip(gx[y, x] / 400, .1, 1) * np.minimum(ci[y, x], cj[y, x])
            for c in range(2): add(F, sg, Ns * (a[c] / nvi)[:, None], i, j, Ji[:, c], Jj[:, c], r[:, c], w)
            big[-2:] = [(F, big[-2][1] * np.hypot(a[0], a[1]).astype("f4") / (a[0] if abs(a[0]) > 1e-9 else 1e-9), big[-2][2])]      # 두 행의 방향이 같으므로 하나로 묶는다
        for j in range(0, nf, 12):                              # 윤곽
            A, (tid, m, X, N, z) = fr(j), look(j); p = cam[j]; mj = rot(*p[:3]); x, y, n_ = edge(tid); Xs = X[y, x].astype(float); r = -A[1][y, x].astype(float); k = (Xs[:, 2] > 1420) & (np.abs(r) < 20) & (y < H - 4); hairy = G[tid[y, x]] == 2
            k &= hairy | (Xs[:, 2] > 1437); k = np.flatnonzero(k); k = k[rg.permutation(len(k))[:900]]; x, y, n_, Xs, r = x[k], y[k], n_[k], Xs[k], r[k]; so.append(np.abs(r)); F, sg = basis(Xs); J = cam_jac(Xs, p); C = (n_[:, :1] * mj[0] - n_[:, 1:] * mj[2]) * p[3]
            add(F, sg, C, j, j, None, (J * n_[..., None]).sum(1), r, 1.5 / np.maximum(1, np.abs(r) / 5))
        F, C, w = (np.concatenate([q[k] for q in big]) for k in range(3))
        for a in range(3):
            for b in range(a, 3):
                q = (F * (w * C[:, a] * C[:, b])[:, None]).T @ F; AA[a * nb:(a + 1) * nb, b * nb:(b + 1) * nb] += q
                if a != b: AA[b * nb:(b + 1) * nb, a * nb:(a + 1) * nb] += q.T
        S = np.concatenate([np.tile(lam, 3) * float(opt.get("lam", 120)), np.tile([200, 200, 200, 400, 20, 20], nk)]); mid = np.array([[0, y, z] for y, z in np.unique((P[used][np.abs(P[used][:, 0]) < .001][:, 1:] * 1e3).round(-1), axis=0)]); Fm = basis(mid)[0]; AA[:nb, :nb] += Fm.T @ Fm * 3e3
        u = np.linalg.solve(AA + np.diag(S), bb); co = u[:3 * nb].reshape(3, nb); dc = u[3 * nb:].reshape(nk, 6) * US; cam += np.stack([cam_row(i) @ dc for i in range(nf)])
        def field(X):
            r = np.zeros_like(X)
            for a in range(0, len(X), 3000): F, sg = basis(X[a:a + 3000]); r[a:a + 3000] = F @ co.T * np.stack([sg, np.ones(len(sg)), np.ones(len(sg))], 1)
            return r
        hd = np.unique(np.r_[np.flatnonzero(P[:len(V), 2] > 1.36), np.arange(len(V), len(P))]); D = np.zeros_like(P); D[hd] = field(P[hd] * 1e3) * sm((P[hd, 2:] - 1.39) / .04)
        for s, g in enumerate((1, 2)):                         # 눈과 눈꺼풀은 통째로
            o = P[np.unique(tp.f[tp.group == g])].mean(0); d2 = np.linalg.norm((P - o)[:, [0, 2]] * [.85, 1.15], axis=1); w = sm((.026 - d2) / .010) * (P[:, 1] < o[1] + .012) * (np.sign(P[:, 0]) == np.sign(o[0])); w[len(V):] = 0; ring = np.intersect1d(body, np.flatnonzero((d2 > .015) & (d2 < .024) & (P[:, 1] < o[1]))); e = D[ring].mean(0); D = D * (1 - w)[:, None] + e * w[:, None]; D[np.unique(tp.f[tp.group == g])] = e
        for s_ in (1, -1):                                     # 귀도 통째로: 붙은 곳의 옮김의 평균
            d, _ = cKDTree(P[core]).query(P[:len(V)] * [s_, 1, 1]); w = sm((.012 - d) / .010); w[~np.isin(np.arange(len(V)), body)] = 0; ring = body[(d[body] > .004) & (d[body] < .012)]; e = D[ring].mean(0); w = np.r_[w, np.zeros(len(P) - len(V))]; D = D * (1 - w)[:, None] + e * w[:, None]
        rest = np.unique(tp.f[tp.group >= 3]); hb = np.intersect1d(hd, body); dd, jj = cKDTree(P[hb]).query(P[rest], k=4); rw = 1 / (dd + 1e-4); rw /= rw.sum(1, keepdims=True); D[rest] = (D[hb[jj]] * rw[..., None]).sum(1)
        P = P + D / 1e3; s_ = np.concatenate(st); o_ = np.concatenate(so); print("%d 장 사이의 어긋남 중앙 %.2f, 90%% %.2f 화소 | 윤곽 %.2f, %.2f 화소 | 옮김 중앙 %.2f, 가장 큰 %.1f mm | 카메라의 고침 %.2f도 | %.0f초" % (it, np.median(s_), np.percentile(s_, 90), np.median(o_), np.percentile(o_, 90), np.median(np.linalg.norm(D[hd], axis=1)), np.linalg.norm(D[hd], axis=1).max(), np.degrees(np.abs(dc[:, :3]).max()), time.time() - t0), "바탕", nb, flush=True)
    if "check" in opt: return
    # 겉면(cap_v)의 옮김을 머리의 살에도 준다. 머리카락 밑의 살은 두께를 지킨 채 따라간다
    D = P - P0; bz["v"] = bz["v"] + D[:len(V)]; bz["aim"] = bz["v"]; hz["cap_v"] = hz["cap_v"] + D[:len(V)]
    for g in HAIR: hz[g + ".v"] = P[at[g]]
    cz["P"] = cam; cz["V"] = bz["v"]; np.savez(os.path.join(work, "body_t.npz"), **bz); np.savez(os.path.join(work, "hair.npz"), **hz); np.savez(os.path.join(out, "settled.npz"), **cz)


if __name__ == "__main__":
    main()
