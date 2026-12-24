#!/usr/bin/env python3
"""도는 영상에서 점을 따라가고, 점의 자리와 장마다의 카메라를 한꺼번에 푼다(묶음 조정).

쓰는 법: python3 pipeline/people/turn/track.py <설정> <작업 폴더> <시험대 폴더> [--from=<거리 mm>]

settle.py의 카메라는 모형의 윤곽과 특징점에 맞춘 것이라, 모형이 틀린 만큼 카메라도 틀린다.
여기서는 모형을 점의 처음 깊이로만 쓰고, 점들이 하나의 딱딱한 물체로 움직이게 하는 카메라를 찾는다.
풀이에 쓰지 않은 점을 따로 두었다가 옛 카메라와 새 카메라로 각각 세워서, 새 카메라가 더 맞을 때만 바꾼다.
--from은 옛 카메라를 풀 때 쓴 거리다. 거리를 바꾸면 얼굴의 크기가 그대로이도록 크기의 처음 값을 맞춘다.
결과: <시험대 폴더>/settled.npz (전의 것은 settled-before.npz), tracks.npz
"""
import os, sys, shutil
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import numpy as np, cv2, scipy.sparse as sp
from multiprocessing import Pool
from scipy import ndimage as nd
import conf
from common import *
from depth import Head, fill, unproj


def follow(a):
    """한 장에서 고른 점을 앞뒤로 따라간다. 처음 장의 조각으로 바로 다시 맞춰서 밀리지 않게 한다."""
    k0, fd, eyes, n = a; span, cnt = 36, 500; o = max(0, k0 - span); F = range(o, min(n, k0 + span + 1)); g = cv2.createCLAHE(3, (8, 8))
    G = [g.apply(cv2.cvtColor(cv2.imread(os.path.join(fd, "%03d.png" % (i + 1))), cv2.COLOR_BGR2GRAY)) for i in F]
    m = nd.binary_erosion(matte(frame(fd, k0))[2], iterations=5).astype("u1") * 255; m[655:, 1100:] = 0
    for e in eyes:                                           # 눈동자는 따로 움직인다
        cv2.ellipse(m, (int(e[0]), int(e[1])), (38, 17), 0, 0, 360, 0, -1)
    q = cv2.goodFeaturesToTrack(G[k0 - o], cnt, .004, 8, mask=m, blockSize=5).reshape(-1, 1, 2).astype("f4"); lk = dict(winSize=(15, 15), maxLevel=2, criteria=(3, 30, .01), minEigThreshold=1e-4); out = [(np.arange(len(q)), k0, q[:, 0])]
    for d in (1, -1):
        p, ok, i = q.copy(), np.ones(len(q), bool), k0 - o
        while 0 <= i + d < len(G) and ok.any():
            p2, s1, _ = cv2.calcOpticalFlowPyrLK(G[i], G[i + d], p, None, **lk); p0, s2, _ = cv2.calcOpticalFlowPyrLK(G[i + d], G[i], p2, None, **lk)
            ok &= (s1[:, 0] > 0) & (s2[:, 0] > 0) & (np.linalg.norm((p0 - p)[:, 0], axis=1) < .35)
            p3, s3, _ = cv2.calcOpticalFlowPyrLK(G[k0 - o], G[i + d], q, p2.copy(), flags=cv2.OPTFLOW_USE_INITIAL_FLOW, **dict(lk, maxLevel=0))
            near = (np.linalg.norm((p3 - p2)[:, 0], axis=1) < 1.5) & (s3[:, 0] > 0); p = np.where(near[:, None, None], p3, p2).astype("f4"); i += d; j = np.nonzero(ok)[0]; out.append((j, i + o, p[j, 0]))
    return out


def shoot(X, Q):
    """점마다 다른 카메라로 비춘다."""
    cy, sy, cx, sx, cr, sr = np.cos(Q[:, 0]), np.sin(Q[:, 0]), np.cos(Q[:, 1]), np.sin(Q[:, 1]), np.cos(Q[:, 2]), np.sin(Q[:, 2]); v = X - C0
    a, b, c = cy * v[:, 0] + sy * v[:, 1], -sy * v[:, 0] + cy * v[:, 1], v[:, 2]; b2, c2 = cx * b - sx * c, sx * b + cx * c; k = Q[:, 3] * conf.LENS / (conf.LENS + b2)
    return np.stack([Q[:, 4] + k * (cr * a - sr * c2), Q[:, 5] - k * (sr * a + cr * c2)], 1)


def solve(P0, X0, pid, fr, xy, turns=25):
    """점과 카메라를 함께 고친다. 카메라는 앞선 값에 약하게 묶고 이웃한 장이 매끄럽게 이어지게 한다."""
    nf, npt = len(P0), len(X0); P, X, ln = P0.copy(), X0.copy(), np.bincount(pid); h, hx = np.array([1e-5, 1e-5, 1e-5, 1e-4, 1e-2, 1e-2]), 1e-2; pw = 1 / np.array([np.radians(3), np.radians(1.5), np.radians(1.5), .05, 30, 30]) ** 2
    sc = np.array([2e-4, 2e-4, 2e-4, 2e-4, .15, .15]) * 4; T2 = sp.diags([1., -2., 1.], [0, 6, 12], shape=((nf - 2) * 6, nf * 6)).tocsr(); w2 = np.tile(1 / sc ** 2, nf - 2) * .3; H2 = (T2.T @ sp.diags(w2) @ T2).toarray()
    rows, cols = np.broadcast_to(fr[:, None, None] * 6 + np.arange(6)[None, :, None], (len(fr), 6, 3)).ravel(), np.broadcast_to(pid[:, None, None] * 3 + np.arange(3)[None, None], (len(fr), 6, 3)).ravel()
    for _ in range(turns):
        r = shoot(X[pid], P[fr]) - xy; w = 1 / (1 + (r ** 2).sum(1)) / np.sqrt(ln[pid])
        Jc = np.stack([(shoot(X[pid], P[fr] + h * (np.arange(6) == k)) - r - xy) / h[k] for k in range(6)], 2); Jx = np.stack([(shoot(X[pid] + hx * (np.arange(3) == k), P[fr]) - r - xy) / hx for k in range(3)], 2)
        U = np.zeros((nf, 6, 6)); gc = np.zeros((nf, 6)); Vv = np.zeros((npt, 3, 3)); gx = np.zeros((npt, 3))
        np.add.at(U, fr, np.einsum("n,nai,naj->nij", w, Jc, Jc)); np.add.at(gc, fr, np.einsum("n,nai,na->ni", w, Jc, r)); np.add.at(Vv, pid, np.einsum("n,nai,naj->nij", w, Jx, Jx)); np.add.at(gx, pid, np.einsum("n,nai,na->ni", w, Jx, r)); Wc = np.einsum("n,nai,naj->nij", w, Jc, Jx)
        U += np.diag(pw)[None]; gc += pw * (P - P0); Vv += np.eye(3) * .2 / 64; gx += (X - X0) * .2 / 64; U[:, np.arange(6), np.arange(6)] *= 1.001; Vi = np.linalg.inv(Vv)
        Ws = sp.coo_matrix((Wc.ravel(), (rows, cols)), (nf * 6, npt * 3)).tocsr(); Vb = sp.bsr_matrix((Vi, np.arange(npt), np.arange(npt + 1)), (npt * 3, npt * 3)); WV = Ws @ Vb
        S = sp.bsr_matrix((U, np.arange(nf), np.arange(nf + 1)), (nf * 6, nf * 6)).toarray() + H2 - (WV @ Ws.T).toarray(); dc = np.linalg.solve(S, -(gc.ravel() + T2.T @ (w2 * (T2 @ P.ravel()))) + WV @ gx.ravel()); dx = Vb @ (-gx.ravel() - Ws.T @ dc); P = P + dc.reshape(nf, 6); X = X + dx.reshape(npt, 3)
    return P, X


def held(P, pid, fr, xy):
    """카메라를 그대로 두고 점만 세워 본 어긋남(화소)."""
    n = pid.max() + 1; X = np.tile(np.array([[0, -20., 1540.]]), (n, 1))
    for it in range(30):
        r = shoot(X[pid], P[fr]) - xy; w = 1 / (1 + ((r ** 2).sum(1) / max(1., 20 * .7 ** it) ** 2)); J = np.stack([(shoot(X[pid] + .01 * (np.arange(3) == q), P[fr]) - r - xy) / .01 for q in range(3)], 2); A = np.zeros((n, 3, 3)); g = np.zeros((n, 3)); np.add.at(A, pid, np.einsum("n,nai,naj->nij", w, J, J)); np.add.at(g, pid, np.einsum("n,nai,na->ni", w, J, r)); X -= np.linalg.solve(A + np.eye(3) * 1e-3, g[..., None])[..., 0]
    e = np.linalg.norm(shoot(X[pid], P[fr]) - xy, axis=1); return np.bincount(pid, e) / np.bincount(pid)


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; old = float(([a[7:] for a in sys.argv if a.startswith("--from=")] or [conf.LENS])[0]); fd = os.path.join(out, "f"); s = os.path.join(out, "settled.npz"); keep = dict(np.load(s)); P0 = keep["P"].astype(float); n = len(P0); head = Head(cfg, work)
    eye = head.eye(); jobs = [(k, fd, proj(np.array([eye, eye * [-1, 1, 1]]), P0[k]), n) for k in range(0, n, 8)]; pid, fr, xy, c = [], [], [], 0
    with Pool(3) as pool:
        for o in pool.imap(follow, jobs):
            for j, i, p in o:
                pid.append(j + c); fr.append(np.full(len(j), i)); xy.append(p)
            c += len(o[0][0])
    pid, fr, xy = np.concatenate(pid), np.concatenate(fr), np.concatenate(xy).astype(float) + .5; k = np.bincount(pid, minlength=c)[pid] >= 10; pid, fr, xy = pid[k], fr[k], xy[k]; np.savez(os.path.join(out, "tracks.npz"), pid=pid, fr=fr, xy=xy); print("따라간 점 %d, 관측 %d" % (len(np.unique(pid)), len(pid)))
    a = (pid % 5 < 2) & ((fr + pid) % 4 == 0); b = (pid % 5 == 3) & ((fr + pid) % 3 == 0); part = lambda m: (np.unique(pid[m], return_inverse=True)[1], fr[m], xy[m])   # 푸는 점과 확인하는 점은 겹치지 않는다
    LENS = conf.LENS; conf.LENS = old; before = np.median(held(P0, *part(b))); conf.LENS = LENS; face = -60.; P1 = P0.copy(); P1[:, 3] *= old / (old + face) / (LENS / (LENS + face))
    i, f, x = part(a); mid = np.zeros(i.max() + 1, int); o = np.argsort(np.abs(f - (np.bincount(i, f) / np.bincount(i))[i]))[::-1]; mid[i[o]] = o; D = {g: fill(head.depth(P1[g])[0]) for g in np.unique(f[mid])}; X0 = np.stack([unproj(q[0], q[1], D[g][int(np.clip(q[1], 0, H - 1)), int(np.clip(q[0], 0, W - 1))], P1[g]) for q, g in zip(x[mid], f[mid])])
    P, _ = solve(P1, X0, i, f, x); after = np.median(held(P, *part(b))); print("풀이에 쓰지 않은 점의 어긋남(화소, 중앙): 전 %.2f 뒤 %.2f" % (before, after)); q = np.r_[0:n:40, n - 1]; print("돌림(도):", np.degrees(P[q, 0]).round(1).tolist(), "크기(px/mm):", P[q, 3].round(3).tolist())
    if after < before:
        shutil.copy(s, os.path.join(out, "settled-before.npz")); keep["P"] = P.astype(keep["P"].dtype); np.savez(s, **keep); print("카메라를 바꿨다")


if __name__ == "__main__":
    main()
