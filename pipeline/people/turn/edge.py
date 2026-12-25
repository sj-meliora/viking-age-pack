#!/usr/bin/env python3
"""턱 끝에서 귀 밑까지의 선을 영상의 여러 장과 정면 사진에서 함께 맞춘다.

실행: python3 pipeline/people/turn/edge.py <설정.json> <모형 폴더> <시험대 폴더>      (throat.py 다음)

시험대의 얼굴선은 배경과 만나는 옆얼굴만 재고, jaw.py는 정면의 턱선만, throat.py는 옆에서 본 턱 밑만 맞춘다. 그 사이의 각도(10~50도)에서 살 앞에 살이 겹치는 턱선은
아무 단계도 맞추지 않아서, 40도에서 최대 6 mm 처지고 토막토막 끊겨 있었다. 사용자가 "45도에서 차이가 크고, 턱 끝에서 귀 밑까지의 선이 깔끔하지 않다"고 해서 찾았다.
장마다 눈으로 읽은 선(설정)을 따라가며, 모형에서 면이 가장 비스듬하거나 깊이가 끊기는 자리를 찾고, 그 자리가 선에 닿을 때까지 가까운 살을 매끈하게 옮긴다.
돌아서 보이지 않은 쪽(인물의 오른쪽)은 모형을 뒤집어 같은 선에 맞추되, 정면 사진의 선보다 가볍게 셈한다.
설정: turn.edge = lines {장: [[x, y]..]}, reach 찾는 거리(mm), near 옮김이 번지는 폭(mm), fade 옮김이 사라지는 거리(mm), most 가장 크게 옮기는 거리(mm), rounds 되풀이, mirror 뒤집어 맞추는 몫,
      behind [선 바로 아래의 목을 뒤로 물리는 깊이(mm), 그 폭(mm)]
"""
import os
import sys

import numpy as np
from scipy import ndimage as nd
from scipy.spatial import cKDTree

from common import GL, proj      # 둘레의 폴더를 찾는 길을 먼저 연다
import conf
import score
from throat import MID, normals, preview_save

k = 3      # 영상의 화소를 이만큼 잘게 나누어 그린다


def line(p, step):
    p = np.asarray(p, float); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; t = np.arange(0, s[-1], step); q = np.stack([np.interp(t, s, p[:, i]) for i in (0, 1)], 1); q = np.stack([nd.gaussian_filter1d(q[:, i], 6, mode="nearest") for i in (0, 1)], 1); n = np.gradient(q, axis=0); n = np.stack([-n[:, 1], n[:, 0]], 1); n /= np.linalg.norm(n, axis=1, keepdims=True); return q, n * np.where(n[:, 1:] < 0, -1, 1)      # 아래(목)를 보는 쪽


def find(gl, P, N, T, cam, q, n, mm, reach):
    """선의 자리마다 모형의 선이 얼마나 어긋났는지(mm, 아래가 +)와 그 자리의 점."""
    Q = proj(P, cam); face = Q[:, 2] - proj(P + N, cam)[:, 2]; S = Q.copy(); S[:, :2] *= k; tid, bw = gl.ids_of(S, T); on = tid >= 0; a = T[np.maximum(tid, 0)]; dep = np.where(on, (Q[a][..., 2] * bw).sum(-1), 1e4); fac = np.where(on, (face[a] * bw).sum(-1), 1)
    t = np.arange(-reach * mm * k, reach * mm * k + 1); X = q[:, None] * k + t[None, :, None] * n[:, None]; xi = np.clip(np.round(X).astype(int), 0, [1280 * k - 1, 720 * k - 1]); D = dep[xi[..., 1], xi[..., 0]]; F = fac[xi[..., 1], xi[..., 0]]; jump = np.c_[D[:, 2:] - D[:, :-2], np.zeros((len(q), 2))]
    C = np.where(jump > 2.0, 0, np.clip(F, 0, 1) * 9 + 1.0) + np.abs(t)[None] * .012 + np.where(D > 5e3, 6, 0); B = C[0].copy(); back = []; r = 4; w = .35 * np.abs(np.arange(-r, r + 1))
    for i in range(1, len(q)):
        pad = np.pad(B, r, constant_values=1e6); c = np.stack([pad[j:j + len(B)] + w[j] for j in range(2 * r + 1)]); j = c.argmin(0); back.append(np.clip(np.arange(len(B)) + j - r, 0, len(B) - 1)); B = c.min(0) + C[i]
    i = [int(B.argmin())]
    for b in back[::-1]: i.append(int(b[i[-1]]))
    i = np.array(i[::-1]); u = np.arange(len(q)); y, x = xi[u, i, 1], xi[u, i, 0]; ok = tid[y, x] >= 0; e = nd.gaussian_filter1d(t[i] / (mm * k), 2, mode="nearest"); pt = (P[T[np.maximum(tid[y, x], 0)]] * bw[y, x][..., None]).sum(1)
    return e[ok], pt[ok], ok, (jump[u, i] > 2)[ok]


def main():
    cfg = conf.load(sys.argv[1]); work, bench = sys.argv[2:4]; o = cfg["turn"]["edge"]; C = np.load(os.environ["CAM"])["P"]; P, T, UV, K, _ = score.load(cfg, work); P = P * 1e3; P0 = P.copy(); T = T[K == 0]; gl = GL(1280 * k, 720 * k)
    M = np.array(cfg["ribbon"]["head"]["photo2frame"], float); front = np.asarray(cfg["turn"]["jaw"]["line"], float) @ M[:, :2].T + M[:, 2]; views = [(int(f), np.asarray(v, float), m) for f, v in o["lines"].items() for m in ((False, True) if o["mirror"] else (False,))]; low = len(front) // 2
    views += [(0, front[:low + 1][::-1], False), (0, front[low:], False)]; use = np.zeros(len(P), bool); use[T] = True; flip = np.array([-1.0, 1, 1]); at = np.unique(P0.round(3), axis=0, return_inverse=True)[1].ravel(); E = np.unique(np.sort(at[np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])], 1), axis=0); E = E[E[:, 0] != E[:, 1]]; nn = at.max() + 1; deg = np.bincount(E.ravel(), minlength=nn)[:, None]
    for it in range(o["rounds"] + 1):
        N = normals(P, T); X, D, W, neck, rep = [], [], [], [], {}
        for f, v, m in views:
            cam = C[f]; mm = cam[3]; q, n = line(v, .5 * mm); A, B, U = (P * flip + [2 * MID, 0, 0], N * flip, T[:, ::-1]) if m else (P, N, T); e, pt, ok, cut = find(gl, A, B, U, cam, q, n, mm, o["reach"]); a = proj(pt, cam)[:, :2]; J = np.stack([(proj(pt + d, cam)[:, :2] - a) for d in np.eye(3)], -1); dl = np.einsum("nij,nj->ni", np.linalg.pinv(J), -e[:, None] * mm * n[ok]); ray = np.cross(J[:, 0], J[:, 1]); ray /= np.linalg.norm(ray, axis=1, keepdims=True); ray *= np.sign(proj(pt + ray, cam)[:, 2:] - proj(pt, cam)[:, 2:])      # 카메라에서 멀어지는 쪽
            down = np.linalg.pinv(J) @ n[ok][..., None]; down = down[..., 0] / np.linalg.norm(down[..., 0], axis=1, keepdims=True)
            if m: pt, dl, ray, down = pt * flip + [2 * MID, 0, 0], dl * flip, ray * flip, down * flip
            X.append(pt); D.append(dl); W.append(np.full(len(pt), o["mirror"] if m else 2.0 if f == 0 else 1.0)); neck.append((pt, down, ray, W[-1])); rep.setdefault(("뒤집어 " if m else "") + "%d" % f, []).append((np.median(np.abs(e)), np.abs(e).max(), cut.mean()))
        if it in (0, o["rounds"]): print("%d번째" % it, " | ".join("%s: %.1f/%.1f mm 끊김 %.0f%%" % (a, np.mean([r[0] for r in b]), max(r[1] for r in b), 100 * np.mean([r[2] for r in b])) for a, b in rep.items()))
        if it == o["rounds"]: np.savez(os.path.join(work, "edge.npz"), x=np.concatenate([q[0] for q in neck]), down=np.concatenate([q[1] for q in neck])); break
        X, D, W = np.concatenate(X), np.concatenate(D), np.concatenate(W); i = np.flatnonzero(use & (P[:, 2] > X[:, 2].min() - 40) & (P[:, 2] < X[:, 2].max() + 25)); tr = cKDTree(X); d, j = tr.query(P[i], k=60); w = np.exp(-.5 * (d / (o["near"] + d[:, :1] * .5)) ** 2) * W[j]; mv = (D[j] * w[..., None]).sum(1) / w.sum(1)[:, None]; fall = np.exp(-(d[:, 0] / o["fade"]) ** 2)
        G = np.zeros((nn, 3)); G[at[i]] = mv * (fall * .7)[:, None]
        # 선 바로 아래의 목은 뒤로 물려서 턱이 목 앞에 또렷하게 겹치게 한다
        if it >= 2 and o["behind"][0]:
            H, HW = np.zeros((nn, 3)), np.zeros(nn); dp, wd = o["behind"]
            for pt, down, ray, ww in neck:
                dd, jj = cKDTree(pt).query(P[i]); r = P[i] - pt[jj]; h = (r * down[jj]).sum(1); g = np.clip((h - 1) / 3, 0, 1) * np.clip((wd + 4 - h) / 6, 0, 1) * (np.linalg.norm(r - h[:, None] * down[jj], axis=1) < 14); dz = (r * ray[jj]).sum(1); need = np.clip(dp - dz, 0, dp) * g; np.add.at(H, at[i], ray[jj] * (need * ww[jj])[:, None]); np.add.at(HW, at[i], ww[jj] * (g > 0)); 
            G += .35 * H / np.maximum(HW, 1e-6)[:, None]
        for _ in range(2): z = np.zeros_like(G); np.add.at(z, E[:, 0], G[E[:, 1]]); np.add.at(z, E[:, 1], G[E[:, 0]]); G = np.where(deg > 0, .5 * G + .5 * z / np.maximum(deg, 1), G)
        J = P + G[at] - P0; l = np.linalg.norm(J, axis=1, keepdims=True); P = P0 + J * np.minimum(1, o["most"] / np.maximum(l, 1e-6))
    d = np.linalg.norm(P - P0, axis=1); print("옮긴 거리(mm) 최대 %.1f, 1 mm 넘게 옮긴 점 %d" % (d.max(), (d > 1).sum())); preview_save(cfg, work, P0, P)


if __name__ == "__main__":
    main()
