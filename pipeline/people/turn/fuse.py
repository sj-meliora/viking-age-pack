#!/usr/bin/env python3
"""여러 장에서 잰 깊이와 바깥 윤곽에 맞춰 머리 전체를 매끄럽게 옮긴다. track.py로 카메라를 푼 다음에 한다.

쓰는 법: python3 pipeline/people/turn/fuse.py <설정> <작업 폴더> <시험대 폴더>

모형의 정점을 하나씩 옮기지 않고, 성긴 격자의 매끄러운 옮김(depth.Field)을 살과 머리카락에 함께 적용한다. 그래서 부품끼리
벌어지지 않고 재질의 좌표도 그대로다. 영상에 보이지 않는 오른쪽은 왼쪽을 비춘 값을 약하게 따른다. 목의 아래는 붙잡아 둔다.
설정 turn.fuse: span 깊이를 살피는 폭(mm), cell 격자의 칸(mm), smooth 매끄러움, rounds 되풀이, neck 붙잡는 높이(mm)
결과: 작업 폴더의 body_t.npz, hair.npz
"""
import os, sys, time
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from multiprocessing import Pool
from scipy.sparse.linalg import LinearOperator, cg
import depth as D
from depth import *


def job(a):
    cv2.setNumThreads(1); cfgp, work, fd, P, ref, span = a; h = D._head = getattr(D, "_head", None) or Head(conf.load(cfgp), work); n = len(P); c = proj(np.array([[0, -10, 1500.]]), P[ref])[0]; box = (max(2, int(c[0]) - 330), 20, min(W - 2, int(c[0]) + 330), 704)
    z = measure(h, fd, P, ref, box, [i for i in range(max(0, ref - 64), min(n, ref + 65), 8) if abs(i - ref) >= 8], span, step=max(.75, span / 16), win=4, scale=1); return ref, box, z["off"].astype("f4"), z["score"].astype("f4"), z["d"].astype("f4")


def main():
    t0 = time.time(); cfgp, work, out = sys.argv[1:4]; cfg = conf.load(cfgp); c = cfg["turn"]["fuse"]; span, neck = float(c["span"]), c["neck"]; fd = os.path.join(out, "f"); P = np.load(os.path.join(out, "settled.npz"))["P"]; nf = len(P); refs = list(range(0, nf - 8, 16)) + [nf - 1]
    with Pool(4) as pool: Z = pool.map(job, [(cfgp, work, fd, P, r, span) for r in refs], chunksize=1)
    h = Head(cfg, work); V0, T, g, gl = h.V, h.T, h.group, h.gl; V = V0.copy(); F = Field([-170., -190., 1180.], [170., 230., 1740.], c["cell"]); U = np.zeros((F.K, 3)); rng = np.random.default_rng(0); eye = h.eye(); OB = []; print("깊이 %.0f초" % (time.time() - t0), flush=True)
    for i in range(0, nf, 8):
        m = matte(frame(fd, i))[0] > .5; m = nd.binary_fill_holes(nd.binary_opening(m)); l, _ = nd.label(m); OB.append(signed(l == 1 + np.argmax(np.bincount(l.ravel())[1:])))
    atlid = lambda X: (np.abs(np.abs(X[:, 0]) - eye[0]) < 17) & (np.abs(X[:, 2] - eye[2]) < 9) & (X[:, 1] < -60)      # 눈꺼풀은 눈알에 맞춰 두었으니 재지 않는다
    for it in range(c["rounds"]):
        A, DIR, Y, Wt, stat, sil = [], [], [], [], [], []
        for ref, (x0, y0, x1, y1), off, sc, d in Z:
            p = P[ref]; q, tid, bc = h.ids(p, V); tid, bc = tid[y0:y1, x0:x1], bc[y0:y1, x0:x1]; o2 = cv2.medianBlur(off, 5); st = nd.generic_gradient_magnitude(o2, nd.sobel) / 8; yy, xx = np.nonzero((tid >= 0) & (sc > .6) & (np.abs(o2) < span * .92) & (st < 1.6)); k = rng.random(len(yy)) < min(1, 4500 / len(yy)); yy, xx = yy[k], xx[k]
            t = T[tid[yy, xx]]; w3 = bc[yy, xx][..., None]; X, X0, G = (V[t] * w3).sum(1), (V0[t] * w3).sum(1), g[tid[yy, xx]]; Xt = unproj(xx + x0 + 0., yy + y0 + 0., o2[yy, xx] + (d - off)[yy, xx], p); nn = np.cross(V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]]); nn /= np.linalg.norm(nn, axis=1)[:, None] + 1e-9
            r = Xt - X; e = (r * nn).sum(1); s = max(3., span * .6 * .7 ** it); R = rot(*p[:3]); w = np.clip((sc[yy, xx] - .55) / .3, 0, 1) / (1 + (e / s) ** 2) * np.clip(np.abs((nn @ R.T)[:, 1]) * 2, .1, 1); w[atlid(X0)] = 0; w[(G == 0) & (X0[:, 2] < neck + 15)] *= .2; stat.append(np.percentile(np.abs(e), (50, 90)))
            for v_, w_ in ((nn, 1.), (np.tile(R[0], (len(X), 1)), .12), (np.tile(R[2], (len(X), 1)), .12)): A.append(X0); DIR.append(v_); Y.append((r * v_).sum(1)); Wt.append(w * w_)
        for j, i in enumerate(range(0, nf, 8)):
            p = P[i]; q, tid, bc = h.ids(p, V); m = nd.binary_fill_holes(tid >= 0); e = m & ~nd.binary_erosion(m); e[640:] = 0; e[:3] = 0; e[:, :3] = 0; e[:, -3:] = 0; sd = nd.gaussian_filter(nd.distance_transform_edt(~m) - nd.distance_transform_edt(m), 2); gy, gx = np.gradient(sd); yy, xx = np.nonzero(e & (tid >= 0) & (rng.random(e.shape) < .6))
            l = np.hypot(gx, gy)[yy, xx] + 1e-9; s = OB[j][yy, xx]; t = T[tid[yy, xx]]; X0 = (V0[t] * bc[yy, xx][..., None]).sum(1); R = rot(*p[:3]); k = p[3] * conf.LENS / (conf.LENS + q[t, 2].mean(1)); y = -s / k; ok = (np.abs(s) < 18) & ~((g[tid[yy, xx]] == 0) & (X0[:, 2] < neck + 20))
            A.append(X0); DIR.append((gx[yy, xx] / l)[:, None] * R[0] - (gy[yy, xx] / l)[:, None] * R[2]); Y.append(y); Wt.append(3. / (1 + (s / 8) ** 2) * ok); sil.append(np.abs(y[ok]))
        A, DI, Y, Wt = (np.concatenate(a) for a in (A, DIR, Y, Wt)); f = A[:, 0] > 28; A = np.concatenate([A, A[f] * [-1, 1, 1]]); DI = np.concatenate([DI, DI[f] * [-1, 1, 1]]); Y = np.r_[Y, Y[f]]; Wt = np.r_[Wt, Wt[f] * .15]
        an = V0[h.skin]; an = an[(an[:, 2] < neck) & (an[:, 2] > 1200) & (np.abs(an[:, 0]) < 150)]; B, Ba = F(A), F(an[rng.random(len(an)) < .5]); K = F.K; lam = c["smooth"] * 40; tgt = Y + ((B @ U) * DI).sum(1)
        def mv(x):
            x = x.reshape(3, K).T; r = (B @ x * DI).sum(1) * Wt; return (B.T @ (r[:, None] * DI) + lam * (F.bend @ x) + 1e-3 * x + 3 * (Ba.T @ (Ba @ x))).T.ravel()
        Bq = B.copy(); Bq.data **= 2; dg = np.concatenate([Bq.T @ (Wt * DI[:, k] ** 2) for k in range(3)]) + np.tile(lam * F.bend.diagonal() + 1e-3, 3); rhs = (B.T @ ((Wt * tgt)[:, None] * DI)).T.ravel()
        x, _ = cg(LinearOperator((3 * K,) * 2, mv, dtype=float), rhs, x0=U.T.ravel(), rtol=5e-4, maxiter=160, M=LinearOperator((3 * K,) * 2, lambda x: x / dg, dtype=float)); U = x.reshape(3, K).T; V = V0 + F(V0) @ U; sil = np.concatenate(sil)
        print("%d번: 옮기기 전의 어긋남(mm, 중앙과 90%%) 깊이 %.2f %.2f, 윤곽 %.2f %.2f; %.0f초" % (it + 1, *np.mean(stat, 0), *np.percentile(sil, (50, 90)), time.time() - t0), flush=True)
    far = (np.abs(V0[:h.n, 0]) > 150) | (V0[:h.n, 2] < 1215); V[:h.n][far] = V0[:h.n][far]; scalp = (F(h.hz["cap_v"] * 1e3) @ U / 1e3) * (~far)[:, None]
    if "lash.v" in h.hz: h.hz["lash.v"] = (h.hz["lash.v"] + F(h.hz["lash.v"] * 1e3) @ U / 1e3).astype(h.hz["lash.v"].dtype)
    h.save(V, scalp)


if __name__ == "__main__":
    main()
