#!/usr/bin/env python3
"""뒤통수의 오른쪽을, 오른쪽으로 도는 영상의 윤곽에 맞춘다.

풀기: python3 pipeline/people/turn/rearfit.py <설정.json> <모형 폴더> <왼쪽 영상의 폴더>:<카메라.npz> <오른쪽 영상의 폴더>:<카메라.npz>      (braidback.py 뒤. 한 번만)

hairfit.py는 왼쪽 영상만 보고 두 쪽을 똑같이 옮겼다. 오른쪽 영상에 비추면 오른쪽 뒤가 5~10 mm 컸다. 여기서는 좌우를 따로 옮기고, 이미 맞은 왼쪽 영상의 윤곽을 함께 넣어서 지킨다.
옮긴 값은 pipeline/characters/<이름>-rear-warp.npz에 남기고, 두피와 뒷머리와 흘러내린 머리에 쓴다. 땋은 머리와 머리띠는 두고, 어깨에 닿는 머리는 fade 아래에서 옮기지 않는다.
설정: turn.rearfit = radius, step(m), keep(클수록 덜 옮긴다), fade [옮기지 않는 높이, 다 옮기는 높이](m), face [옮기기 시작하는 앞뒤의 자리, 다 옮기는 자리](m. 얼굴 쪽 머리뿌리는 두고 귀 뒤부터 옮긴다)
"""
import json
import os
import sys

import numpy as np

from common import GL, ROOT, edge, frame, matte, nd, proj, rot, signed
import conf
import pose
from shape import spread

step = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def field(X, z):
    """점마다 옮길 만큼(m). X는 머리 폴더의 좌표."""
    c, m, s, f, g = z["at"].astype(float), z["move"].astype(float), float(z["radius"]), z["fade"], z["face"]; out = np.zeros_like(X, dtype=float)
    for i in range(0, len(X), 4000): q = X[i:i + 4000]; out[i:i + 4000] = np.exp(-((q[:, None] - c[None]) ** 2).sum(-1) / (2 * s * s)) @ m
    return out * (step(X[:, 2], *f) * step(X[:, 1], *g))[:, None]


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o = cfg["turn"]["rearfit"]; name = cfg["name"]; tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % name)); hp, bp = os.path.join(work, "hair.npz"), os.path.join(work, "body_t.npz"); hz, bz = dict(np.load(hp, allow_pickle=True)), dict(np.load(bp, allow_pickle=True)); views = []; gl = GL()
    for a, every in zip(sys.argv[3:5], (16, 8)):
        fd, cam = a.split(":"); C = np.load(cam)["P"]; views += [(C[i], signed(matte(frame(fd, i))[2])) for i in range(0, len(C), every)]
    T = tp.tris[tp.tri_group == 0]; V = hz["cap_v"]; T = T[(V[T][:, :, 2].min(1) > 1.36) & (np.abs(V[T][:, :, 0]).max(1) < .2)]; hw = np.where(hz["hairy"], np.clip(hz["depth"] / .02, 0, 1), 0); P, TT, W, n = [V], [T], [hw], len(V)
    for g in ("braid_l", "braid_r", "knot", "fall"): P.append(hz[g + ".v"]); TT.append(hz[g + ".t"] + n); W.append(np.full(len(P[-1]), float(g == "fall"))); n += len(P[-1])
    P0, T, W = np.concatenate(P).astype(float), np.concatenate(TT), np.concatenate(W); s = o["radius"]; z = {"radius": s, "fade": np.array(o["fade"], float), "face": np.array(o["face"], float)}; W = W * step(P0[:, 2], *o["fade"]) * step(P0[:, 1], *o["face"]); h = P0[W > .3]; C = spread(h, o["step"]); nb = len(C); ct = np.zeros(3 * nb); basis = lambda X: np.exp(-((X[:, None] - C[None]) ** 2).sum(-1) / (2 * s * s))
    for it in range(8):
        X = P0 + basis(P0) @ ct.reshape(3, nb).T * W[:, None]; A = np.zeros((3 * nb, 3 * nb)); b_ = np.zeros(3 * nb); rs = [[], []]
        for p, sd in views:
            tid, bc = gl.ids_of(proj(X * 1e3, p), T); x, y, n_ = edge(tid); t, b = T[tid[y, x]], bc[y, x]; w = (W[t] * b).sum(1); k = w > .15; x, y, n_, t, b, w = x[k], y[k], n_[k], t[k], b[k], w[k]; r = -nd.map_coordinates(sd, [y, x], order=1) / p[3]; k = (np.abs(r) < 24) & (x > 3) & (x < 1276) & (y > 3) & (y < 700); x, y, n_, t, b, w, r = x[k], y[k], n_[k], t[k], b[k], w[k], r[k]; rs[int(p[0] < -.02)].append(r)
            f = basis((P0[t] * b[..., None]).sum(1)); m = rot(*p[:3]); d = n_[:, :1] * m[0] - n_[:, 1:] * m[2]; c = np.sqrt(1 / np.maximum(1, np.abs(r) / 4)) * .5; J = np.concatenate([f * (d[:, a] * w * c)[:, None] for a in range(3)], 1); A += J.T @ J; b_ += J.T @ (r * c + J @ (ct * 1e3))
        D2 = np.exp(-((C[:, None] - C[None]) ** 2).sum(-1) / (2 * s * s)); R = np.kron(np.eye(3), D2 * o["keep"] + np.eye(nb) * o["keep"] * .2); ct = np.linalg.solve(A + R, b_) / 1e3; q = [np.abs(np.concatenate(v)) for v in rs]; print("%d 윤곽의 어긋남(mm) 왼쪽 영상 중앙 %.2f 90%% %.2f, 오른쪽 영상 중앙 %.2f 90%% %.2f, 가장 크게 옮긴 곳 %.1f" % (it, *(np.percentile(v, u) for v in q for u in (50, 90)), 1e3 * np.linalg.norm(X - P0, axis=1).max()), flush=True)
    z.update(at=C.astype("f4"), move=ct.reshape(3, nb).T.astype("f4")); np.savez_compressed(os.path.join(ROOT, "pipeline", "characters", "%s-rear-warp.npz" % name), **z)
    d = field(hz["cap_v"].astype(float), z) * hw[:, None]; hz["cap_v"] = (hz["cap_v"] + d).astype(hz["cap_v"].dtype); hz["fall.v"] = (hz["fall.v"] + field(hz["fall.v"].astype(float), z)).astype(hz["fall.v"].dtype)
    for k in ("v", "aim"): bz[k] = (bz[k] + d).astype(bz[k].dtype)
    np.savez(hp, **hz); np.savez(bp, **bz)


if __name__ == "__main__":
    main()
