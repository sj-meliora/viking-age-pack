#!/usr/bin/env python3
"""귀에서 접히거나 뒤집힌 삼각형을 펴고 귓불을 매끄럽게 한다. 색은 건드리지 않는다.

실행: python3 pipeline/people/turn/lobe.py <설정.json> <모형 폴더>      (hollow.py 앞이나 뒤, 한 번만)

귀의 윤곽을 옆에서 본 장에 맞추는 동안 귓불 끝의 정점이 서로를 지나쳐, 앞에서 보면 귓불의 아랫단이 찢어져 보였다. 옆에서 본 채점에는 나타나지 않았다.
템플릿의 귀는 접힌 곳이 없으므로, 멀쩡한 정점의 옮김(템플릿 → 지금)을 부드럽게 이어서 접힌 정점의 자리를 다시 정한다. 그 뒤에 둘레와 함께 고르게 편다.
설정: turn.lobe = flip(템플릿의 이웃한 면과 꺾인 각도가 이만큼 더 벌어지면 접힌 것으로 본다, 도), ring(접힌 정점에서 넓히는 고리의 수), low(귀의 아래 끝에서 이 높이까지 고르게 편다, mm),
hold([멀쩡한 정점, 접힌 정점]을 제자리에 붙드는 무게), reach(옮김을 잇는 데 쓰는 정점의 거리, mm)
"""
import sys

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.sparse import coo_matrix, diags, identity
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree

from common import ROOT, os
import conf
import pose


def normals(V, F):
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); return n / (np.linalg.norm(n, axis=1)[:, None] + 1e-12)


def pairs(F):
    """맞붙은 삼각형의 짝."""
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); f = np.tile(np.arange(len(F)), 3); o = np.lexsort(e.T[::-1]); e, f = e[o], f[o]; s = (e[1:] == e[:-1]).all(1); return np.c_[f[:-1][s], f[1:][s]]


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o = cfg["turn"]["lobe"]; bz = dict(np.load(os.path.join(work, "body_t.npz"))); hz = dict(np.load(os.path.join(work, "hair.npz"))); V, V0 = bz["v"].astype(float) * 1e3, bz["v0"].astype(float) * 1e3
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); F = tp.f[tp.group == 0]; F = np.concatenate([F[:, [0, 1, 2]], F[:, [0, 2, 3]]]) if F.shape[1] == 4 else F; bx = cfg["fit"]["face"]["ear"]; D = np.zeros_like(V)
    for g in (1, -1):
        Q = V0 / 1e3 * [g, 1, 1]; E = (Q[:, 0] > bx["inner"]) & (Q[:, 1:] > np.array(bx["lo"])).all(1) & (Q[:, 1:] < np.array(bx["hi"])).all(1); near_ = np.linalg.norm(V0 - V0[E].mean(0), axis=1) < 60; f = F[near_[F].all(1)]; n0, n1 = normals(V0, f), normals(V, f); pr = pairs(f); ang = lambda n: np.degrees(np.arccos(np.clip((n[pr[:, 0]] * n[pr[:, 1]]).sum(1), -1, 1))); bend = ang(n1) - ang(n0); bad = np.zeros(len(V), bool); low = V[E, 2].min() + o["low"]; hit = pr[(bend > o["flip"]) & (E & (V[:, 2] < low))[f[pr]].any((1, 2))]; both = [np.intersect1d(f[a], f[b]) for a, b in hit]; [bad.__setitem__(q, True) for q in both]
        for a, b in hit: bad[f[a]] = bad[f[b]] = True        # 접힌 모서리의 두 삼각형
        for _ in range(o["ring"]): k = bad[f].any(1); bad[f[k]] = True
        bad &= E & (V[:, 2] < low); zone = E & (V[:, 2] < low) | bad; use = np.unique(f); r = use[(cKDTree(V0[zone]).query(V0[use])[0] < o["reach"]) & ~bad[use]]; b = np.flatnonzero(bad); print("%s 귀: 접힌 모서리 %d개, 다시 놓는 정점 %d개, 고르게 펴는 정점 %d개" % ("왼쪽" if g > 0 else "오른쪽", len(hit), len(b), zone.sum()))
        if not len(b): continue
        T_ = V.copy(); T_[b] += (RBFInterpolator(V0[r], V[r] - V0[r], kernel="thin_plate_spline", smoothing=o.get("loose", 2.0), neighbors=min(80, len(r)))(V0[b]) + V0[b]) - V[b]
        idx = np.full(len(V), -1); idx[use] = np.arange(len(use)); e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); e = np.unique(np.sort(idx[e], 1), axis=0); m = len(use); A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (m, m)); A = (A + A.T).tocsr(); L = identity(m) - diags(1 / np.asarray(A.sum(1)).ravel()) @ A
        z = zone[use]; w = np.where(bad[use], o["hold"][1], np.where(z, o["hold"][0], 1e4)); base = L @ V0[use] * .5; M = L.T @ L + diags(w); X = np.stack([spsolve(M.tocsc(), w * T_[use, k] + L.T @ base[:, k]) for k in range(3)], 1); X = np.where(z[:, None], X, V[use]); D[use] += X - V[use]; n2 = normals(V + D, f); print("  꺾임이 큰 모서리 %d → %d, 가장 많이 옮긴 거리 %.1f mm" % (len(hit), ((ang(n2) - ang(n0) > o["flip"]) & (E & (V[:, 2] < low))[f[pr]].any((1, 2))).sum(), np.linalg.norm(X - V[use], axis=1).max()))
    for n in {"v", "aim"} & set(bz): bz[n] = bz[n] + D[: len(bz[n])] / 1e3
    if "cap_v" in hz and len(hz["cap_v"]) == len(D): hz["cap_v"] = hz["cap_v"] + D / 1e3
    np.savez(os.path.join(work, "body_t.npz"), **bz); np.savez(os.path.join(work, "hair.npz"), **hz)


if __name__ == "__main__":
    main()
