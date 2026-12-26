#!/usr/bin/env python3
"""얼굴 살의 작은 굴곡과 귀의 윤곽을 영상에서 잰 깊이에 맞춘다. fuse.py 다음에 한다.

쓰는 법: python3 pipeline/people/turn/relief.py <설정> <작업 폴더> <시험대 폴더> [--only=face|ear|band]

face: 이마, 눈썹, 관자, 볼, 턱의 정점을 법선을 따라 옮긴다. 굽은 정도가 고르게 이어지게 해서, 바탕 모형에서 온 찌푸린 눈썹뼈와
  턱의 주름이 펴진다. 눈꺼풀, 입술, 콧구멍, 귀는 그대로 두고 둘레만 매끄럽게 잇는다.
ear: 몇 장에서 읽은 귀의 뒤 윤곽(turn.ear.rims, 화소)과 귀의 깊이에 맞춰, 귀를 작은 격자의 매끄러운 옮김으로 움직인다.
  오른쪽 귀는 왼쪽을 비춘다.
"""
import os, sys
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import scipy.sparse as sp
from multiprocessing import Pool
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from depth import *
from ear import mirror

near = lambda ref, reach, step, n: [i for i in range(max(0, ref - reach), min(n, ref + reach + 1), step) if abs(i - ref) >= step]


def job(a):
    cv2.setNumThreads(1); cfgp, work, fd, P, ref, span = a; h = Head(conf.load(cfgp), work); c = proj(np.array([[0, -90, 1530.]]), P[ref])[0].astype(int); return measure(h, fd, P, ref, (c[0] - 150, c[1] - 190, c[0] + 170, c[1] + 170), near(ref, 56, 7, len(P)), span, step=.5, win=5, scale=1, keep=.6, p1=.02, p2=.2)


def face(cfgp, cfg, work, fd, P):
    c = cfg["turn"]["relief"]
    with Pool(3) as pool: Z = pool.map(job, [(cfgp, work, fd, P, r, float(c["span"])) for r in c["frames"]])
    h = Head(cfg, work); V, T = h.V, h.T; b = h.skin; Ts = h.tp.tris[h.tp.tri_group == 0]; nT = len(h.tp.tris); iv = np.unique(np.round(V[:h.n] * 50).astype(int), axis=0, return_inverse=True)[1].ravel(); m = iv.max() + 1; X = np.zeros((m, 3)); X[iv[b]] = V[b]; Tw = iv[Ts]; Tw = Tw[(Tw[:, 0] != Tw[:, 1]) & (Tw[:, 1] != Tw[:, 2]) & (Tw[:, 0] != Tw[:, 2])]
    def normals(X):
        f = np.cross(X[Tw[:, 1]] - X[Tw[:, 0]], X[Tw[:, 2]] - X[Tw[:, 0]]); N = np.zeros((m, 3))
        for k in range(3): np.add.at(N, Tw[:, k], f)
        return N / (np.linalg.norm(N, axis=1)[:, None] + 1e-9)
    N = normals(X); num, den, rim = np.zeros(m), np.full(m, 1e-9), np.zeros(m)
    for z in Z:
        p = P[z["ref"]]; x0, y0, x1, y1 = z["box"]; q, tid, bc = h.ids(p); tid, bc = tid[y0:y1, x0:x1], bc[y0:y1, x0:x1]; wt = np.clip((z["score"] - .6) / .25, 0, 1) * (np.abs(z["off"]) < .9 * c["span"]); o = nd.gaussian_filter(z["off"] * wt, 1.5) / (nd.gaussian_filter(wt, 1.5) + 1e-3); wt = wt * (nd.gaussian_filter((np.abs(z["off"] - o) > 1.2).astype(float), 2) < .3)
        yy, xx = np.nonzero((tid >= 0) & (tid < nT) & (wt > .05) & (h.group[np.maximum(tid, 0)] == 0) & np.isin(T[np.maximum(tid, 0)][..., 0], b)); t = T[tid[yy, xx]]; B = bc[yy, xx]; Xs = (V[t] * B[..., None]).sum(1); Xt = unproj(z["x"][yy, xx], z["y"][yy, xx], z["d0"][yy, xx] + o[yy, xx], p); nn = (N[iv[t]] * B[..., None]).sum(1); nn /= np.linalg.norm(nn, axis=1)[:, None] + 1e-9
        s = ((Xt - Xs) * nn).sum(1); w = wt[yy, xx] * np.clip((np.abs((nn @ rot(*p[:3]).T)[:, 1]) - .2) / .5, 0, 1)
        for k in range(3): np.add.at(num, iv[t[:, k]], s * w * B[:, k]); np.add.at(den, iv[t[:, k]], w * B[:, k])
    for i in range(*c["edges"]):                             # 옆얼굴의 바깥 윤곽도 지킨다. 깊이만 보면 가운데 선이 물결친다
        p = P[i]; q, tid, bc = h.ids(p); mm = nd.binary_fill_holes(tid >= 0); e = mm & ~nd.binary_erosion(mm) & (tid >= 0) & (tid < nT); e[:3] = 0; e[640:] = 0; yy, xx = np.nonzero(e); t = T[tid[yy, xx]]; k = np.isin(t[:, 0], b); yy, xx, t = yy[k], xx[k], t[k]; B = bc[yy, xx]; nn = (N[iv[t]] * B[..., None]).sum(1); nn /= np.linalg.norm(nn, axis=1)[:, None] + 1e-9
        s = signed(matte(frame(fd, i))[2])[yy, xx]; side = np.hypot(*(nn @ rot(*p[:3]).T)[:, [0, 2]].T); w = c["edge"] * (np.abs(s) < 12) * (side > .8); s = -s * (conf.LENS + q[t, 2].mean(1)) / (p[3] * conf.LENS) / np.maximum(side, .5)
        for k in range(3): np.add.at(num, iv[t[:, k]], s * w * B[:, k]); np.add.at(den, iv[t[:, k]], w * B[:, k]); np.add.at(rim, iv[t[:, k]], w * B[:, k])
    tar = num / den; sure = np.clip(den / 6, 0, 1) + c["rim"] * np.clip(rim / 6, 0, 1); ez = c.get("eye_z") or np.median(V[np.unique(h.tp.f[h.tp.group == 1])][:, 2]); S = X.copy(); S[:, 0] = np.abs(S[:, 0]); e = lambda x, z, a, r: np.hypot((S[:, 0] - x) / a, (S[:, 2] - z) / r); f = smoothstep
    free = f((e(31, ez, 21, 11.5) - 1) / .35) * f((e(0, ez - 68, 30, 16) - 1) / .35) * f((e(0, ez - 40, 20, 15) - 1) / .4) * f((-20 - X[:, 1]) / 25) * f((X[:, 2] - ez + 105) / 12) * f((ez + c["top"] - X[:, 2]) / 12) * f((74 - S[:, 0]) / 10)
    E = np.unique(np.sort(np.concatenate([Tw[:, [0, 1]], Tw[:, [1, 2]], Tw[:, [2, 0]]]), 1), axis=0); l = 1 / np.maximum(np.linalg.norm(X[E[:, 0]] - X[E[:, 1]], axis=1), .5); A = sp.coo_matrix((np.r_[l, l], (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), (m, m)).tocsr(); L = sp.identity(m) - sp.diags(1 / (np.asarray(A.sum(1)).ravel() + 1e-12)) @ A; M = L @ L; act = np.nonzero(free > 0)[0]; X1 = X.copy()
    for _ in range(3):                                       # 굽은 정도의 굽은 정도를 줄인다: 크게 굽은 모양은 남고 주름만 펴진다
        N = normals(X1); cur = ((X1 - X) * N).sum(1); g = L @ (((L @ X1) * N).sum(1)); w = c["data"] * sure / (1 + ((tar - cur) / 2.) ** 2); Hm = (c["smooth"] * (M.T @ M) + sp.diags(w + c["stay"])).tocsr()[act][:, act]; s = np.zeros(m); s[act] = spsolve(Hm.tocsc(), (-c["smooth"] * (M.T @ g) + w * (tar - cur) - c["stay"] * cur)[act]); X1 = X1 + N * (np.clip(s, -4, 4) * free)[:, None]
    k = (sure > .3) & (free > .5); cur = ((X1 - X) * normals(X1)).sum(1); print("얼굴의 굴곡: 깊이의 어긋남 %.2f -> %.2f mm (정점 %d)" % (np.median(np.abs(tar[k])), np.median(np.abs((tar - cur)[k])), k.sum())); d = (X1 - X)[iv]; d[~np.isin(np.arange(h.n), b)] = 0; V1 = V.copy(); V1[:h.n] += d; h.save(V1)


def ear(cfg, work, fd, P):
    c, r_ = cfg["turn"]["ear"], cfg["turn"]["ear"]["rim_fit"]; rims = {int(k): np.array(v, float) for k, v in c["rims"].items()}; h = Head(cfg, work); V0 = h.V[:h.n].copy(); V = V0.copy(); v0 = h.bz["v0"]; T = h.tp.tris[h.tp.tri_group == 0]; bx = cfg["fit"]["face"]["ear"]; on = np.isin(np.arange(h.n), h.skin)
    core = (v0[:, 0] > bx["inner"]) & (v0[:, 1:] > np.array(bx["lo"])).all(1) & (v0[:, 1:] < np.array(bx["hi"])).all(1) & on; et = core[T].all(1); z = measure(h, fd, P, r_["frame"], r_["box"], list(range(*r_["frames"])), float(r_["span"])); cell = r_["cell"]; F = Field(V0[core].min(0) - 3 * cell, V0[core].max(0) + 3 * cell, cell)
    d, _ = cKDTree(V0[core]).query(V0); hold = on & (d > 7) & (d < 16) & (V0[:, 0] > 25); U = np.zeros((F.K, 3)); Ba = F(V0[hold]); move = on & (d < 7) & (V0[:, 0] > 25); Bm = F(V0[move]); fade = smoothstep(1 - (d[move] - 1) / 6)[:, None]
    for _ in range(6):
        A, DI, Y, Wt, rep = [], [], [], [], []
        for i, a in rims.items():
            p = P[i]; q = proj(V, p); tid, bc = h.gl.ids_of(q, T[et]); m = nd.binary_fill_holes(tid >= 0); sd = nd.gaussian_filter(nd.distance_transform_edt(~m) - nd.distance_transform_edt(m), 1.5); gy, gx = np.gradient(sd); yy, xx = np.nonzero(m & ~nd.binary_erosion(m) & (tid >= 0)); n = np.stack([gx[yy, xx], gy[yy, xx]], 1); n /= np.linalg.norm(n, axis=1)[:, None] + 1e-9; e = np.stack([xx + .5, yy + .5], 1) + .5 * n
            s0, dv = a[:-1], a[1:] - a[:-1]; t = np.clip(((e[:, None] - s0) * dv).sum(2) / (dv * dv).sum(1), 0, 1); r = s0 + t[..., None] * dv - e[:, None]; j = np.linalg.norm(r, axis=2).argmin(1); r = r[np.arange(len(e)), j]; nn = np.stack([dv[j, 1], -dv[j, 0]], 1); nn /= np.linalg.norm(nn, axis=1)[:, None]; s = (r * nn).sum(1); side = np.abs((r * np.stack([-nn[:, 1], nn[:, 0]], 1)).sum(1)); ok = ((n * nn).sum(1) > .6) & (side < 1.5) & (np.abs(s) < 22); rep.append("%d장 %.1f" % (i, np.abs(s[ok]).mean()))
            t3 = T[et][tid[yy, xx]][ok]; R = rot(*p[:3]); k = p[3] * conf.LENS / (conf.LENS + q[t3, 2].mean(1)); A.append((V0[t3] * bc[yy, xx][ok][..., None]).sum(1)); DI.append(nn[ok][:, :1] * R[0] - nn[ok][:, 1:] * R[2]); Y.append(s[ok] / k); Wt.append(np.ones(ok.sum()))
        p = P[z["ref"]]; q = proj(V, p); tid, bc = h.gl.ids_of(q, T); ix, iy = z["x"].astype(int), z["y"].astype(int); t_ = tid[iy, ix]; ok = (np.arange(t_.size) % 7 == 0).reshape(t_.shape) & (t_ >= 0) & (z["score"] > .75) & (np.abs(z["off"]) < 6) & et[np.maximum(t_, 0)]; t3 = T[t_[ok]]; w3 = bc[iy[ok], ix[ok]][..., None]
        nv = np.cross(V[t3[:, 1]] - V[t3[:, 0]], V[t3[:, 2]] - V[t3[:, 0]]); nv /= np.linalg.norm(nv, axis=1)[:, None] + 1e-9; r = ((unproj(ix[ok] + .5, iy[ok] + .5, z["d"][ok], p) - (V[t3] * w3).sum(1)) * nv).sum(1); A.append((V0[t3] * w3).sum(1)); DI.append(nv); Y.append(r); Wt.append(.08 / (1 + (r / 2) ** 2)); rep.append("깊이 %.2f mm" % np.median(np.abs(r)))
        A, DI, Y, Wt = (np.concatenate(a) for a in (A, DI, Y, Wt)); B = F(A); J = sp.hstack([sp.diags(DI[:, k]) @ B for k in range(3)]).tocsr(); Hm = J.T @ sp.diags(Wt) @ J + sp.block_diag([r_["smooth"] * F.bend + 2 * (Ba.T @ Ba) + 1e-4 * sp.identity(F.K)] * 3); U = spsolve(Hm.tocsc(), J.T @ (Wt * (Y + ((B @ U) * DI).sum(1)))).reshape(3, F.K).T; V = V0.copy(); V[move] += (Bm @ U) * fade
    for v_, *see in c.get("lobe", {}).get("points", []):       # 바탕 모형의 귓불은 앞쪽이 짧다. 두 장에서 읽은 자리로 세운다
        x = V[v_].copy()
        for _ in range(8):
            r = np.concatenate([proj(x[None], P[i])[0, :2] - [px - .5, py - .5] for i, px, py in see]); J = np.stack([np.concatenate([(proj(x[None] + .01 * (np.arange(3) == k), P[i]) - proj(x[None], P[i]))[0, :2] / .01 for i, _, _ in see]) for k in range(3)], 1); x = x - np.linalg.solve(J.T @ J + 1e-4 * np.eye(3), J.T @ r)
        rep.append("귓불 %d %.1f mm" % (v_, np.linalg.norm(x - V[v_]))); V[np.linalg.norm(V0 - V0[v_], axis=1) < 1e-3] = x
    print("귀의 윤곽: 어긋남(화소)", ", ".join(rep), "| 옮김 최대 %.1f mm" % np.linalg.norm(V - V0, axis=1).max()); dv = V - V0; dv = dv + np.stack([mirror(dv[:, k], v0) * (-1 if k == 0 else 1) for k in range(3)], 1); V1 = h.V.copy(); V1[:h.n] += dv; h.save(V1)


def band(cfg, work):
    """머리띠의 두 끝을 귀의 뒤까지 늘이고, 형태를 옮기는 동안 머리띠를 덮은 두피를 다시 그 밑으로 민다."""
    import crown
    c = cfg["turn"]["band"]; h = Head(cfg, work); hz = h.hz; m = cfg["hair"]["crown"]["strips"]; nu = 91 // m + 1; K = hz["knot.v"].astype(float).reshape(2 * m, 8, nu, 3); w = np.clip((np.arange(nu) - (nu - 1 - c["cols"])) / c["cols"], 0, 1)[:, None] ** 1.3
    for k in K:
        for e in (k, k[:, ::-1]):
            if e[:, -1, 2].mean() < c["below"] / 1e3: e += w * np.array(c["shift"]) / 1e3 * [np.sign(e[:, -1, 0].mean()), 1, 1]
    hz["knot.v"] = K.reshape(-1, 3).astype(hz["knot.v"].dtype); T = h.tp.tris[h.tp.tri_group == 0]; hz["cap_v"] = crown.reseat(cfg, hz["cap_v"].astype(float), T, np.unique(T), hz["hairy"].astype(bool), hz["depth"], K.reshape(-1, 3)).astype(hz["cap_v"].dtype); np.savez(os.path.join(work, "hair.npz"), **hz)


if __name__ == "__main__":
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; only = ([a[7:] for a in sys.argv if a.startswith("--only=")] or ["face", "ear", "band"]); fd = os.path.join(out, "f"); P = np.load(os.path.join(out, "settled.npz"))["P"]
    if "face" in only: face(sys.argv[1], cfg, work, fd, P)
    if "ear" in only and cfg["turn"]["ear"].get("rims"): ear(cfg, work, fd, P)
    if "band" in only and "band" in cfg["turn"]: band(cfg, work)
