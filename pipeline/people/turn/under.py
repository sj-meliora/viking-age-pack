#!/usr/bin/env python3
"""턱선 둘레의 살을 영상의 화소로 다시 칠한다.

실행: python3 pipeline/people/turn/under.py <설정.json> <모형 폴더> <시험대 폴더>      (edge.py 다음, 한 번)

edge.py가 턱선을 영상의 자리로 옮기면, 앞서 칠한 그늘과 점은 살과 함께 옮겨져서 턱선과 어긋난다. 턱선에서 볼 쪽으로 up, 목 쪽으로 down(mm)까지를 새 형태에 다시 비춘다.
넓은 색은 여러 장을 면이 마주 보는 만큼 섞고, 점과 결은 가장 잘 보이는 한 장에서만 가져와서 겹쳐 보이지 않게 한다. 돌아서 보이지 않은 쪽은 반대쪽의 색을 뒤집어 쓴다.
설정: turn.under = frames 쓰는 장, up/down 다시 칠하는 폭(mm), fade 둘레와 섞는 폭(mm), skin 살로 보는 색 [[L, a, b 아래], [위]], blur 넓은 색으로 보는 굵기(화소)
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

from common import GL, frame, proj, rot
import conf
import light
import score
from paint import texels
from throat import MID


def main():
    cfg = conf.load(sys.argv[1]); work, bench = sys.argv[2:4]; o = cfg["turn"]["under"]; C = np.load(os.environ["CAM"])["P"]; P, T, UV, K, _ = score.load(cfg, work); P = P * 1e3; sk = np.flatnonzero(K == 0); LIT = light.Light(os.path.join(bench, "light.npz")); N = light.even(cfg, work, P / 1e3, T[sk])
    f = os.path.join(work, "skin.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); n = img.shape[0]; td, bc = texels(GL(n, n, 1), UV[sk], n); A = cfg["atlas"]["skin"]; hx, hy, hw, hh = A["hand"]; on = td >= 0; on[hy:hy + hh, hx:] = False; y, x = np.nonzero(on); t = td[y, x]; b = bc[y, x][..., None]; X = (P[T[sk[t]]] * b).sum(1); Nx = (N[t] * b).sum(1); Nx /= np.linalg.norm(Nx, axis=1, keepdims=True) + 1e-9
    e = np.load(os.path.join(work, "edge.npz")); d, j = cKDTree(e["x"]).query(X); h = ((X - e["x"][j]) * e["down"][j]).sum(1); side = np.sqrt(np.maximum(d ** 2 - h ** 2, 0)); st = lambda u: (lambda q: q * q * (3 - 2 * q))(np.clip(u, 0, 1)); amt = st((o["down"] - h) / o["fade"]) * st((h + o["up"]) / o["fade"]) * st((o["down"] + 8 - side) / 10) * (d < 60); k = np.flatnonzero(amt > 0); y, x, X, Nx, amt = y[k], x[k], X[k], Nx[k], amt[k]; left = X[:, 0] > MID - 3
    lo, hi = np.array(o["skin"], float); num, den = np.zeros((len(k), 3)), np.zeros(len(k)); best, det = np.zeros(len(k)), np.zeros((len(k), 3)); gl = GL(); T_ = T
    for i in o["frames"]:
        a = np.asarray(frame(os.path.join(bench, "f"), i)).astype("f4"); Q = proj(P, C[i]); tid, bw = gl.ids_of(Q, T_); dep = np.where(tid >= 0, (Q[T_[np.maximum(tid, 0)]][..., 2] * bw).sum(-1), 1e4); skin = (tid >= 0) & (K[np.maximum(tid, 0)] == 0); lab = score.lab(a.reshape(-1, 3)).reshape(a.shape); skin &= ((lab > lo) & (lab < hi)).all(-1); rim = nd.maximum_filter(dep, 3) - nd.minimum_filter(dep, 3) > 6; far = nd.distance_transform_edt(skin & ~rim); w = skin.astype("f4"); bl = np.stack([nd.gaussian_filter(a[..., c] * w, o["blur"]) for c in range(3)], -1) / (nd.gaussian_filter(w, o["blur"])[..., None] + 1e-4)
        q = proj(X, C[i]); s = lambda v, r=1: nd.map_coordinates(v, [q[:, 1], q[:, 0]], order=r, mode="nearest"); face = -(Nx @ rot(*C[i][:3]).T)[:, 1]; see = (q[:, 2] < s(nd.maximum_filter(np.where(tid >= 0, dep, -1e4), 3), 0) + 1.2); g = LIT.gain(Nx, C[i], i, np.zeros(len(X), bool)); g = g if g.ndim == 2 else g[:, None]; W = np.clip((face - .12) / .8, 0, 1) ** 2.5 * see * np.clip(s(far) / 5, 0, 1); lowc = np.stack([s(bl[..., c]) for c in range(3)], 1) / g; full = np.stack([s(a[..., c], 1) for c in range(3)], 1) / g
        num += lowc * W[:, None]; den += W; m = W > best; det[m] = (full - lowc)[m]; best[m] = W[m]
    ok = den > .02; col = np.zeros((len(k), 3)); col[ok] = num[ok] / den[ok, None]; full = col + det; sure = st((den - .02) / o["sure"])
    print("다시 칠하는 화소 %d, 영상에서 읽은 몫(왼쪽) %.2f, (오른쪽) %.2f" % (len(k), ok[left].mean(), ok[~left].mean()))
    # 오른쪽은 정면에 가까운 장에만 보인다. 덜 보이는 만큼 왼쪽의 색을 뒤집어 섞는다
    R = np.flatnonzero(~left); src = np.flatnonzero(left & (sure > .5)); dd, jj = cKDTree(X[src]).query(X[R] * [-1, 1, 1] + [2 * MID, 0, 0]); w = (sure[R] * np.clip((den[R] - .05) / .3, 0, 1))[:, None]; near = dd < 4; mix = full[R] * w + full[src[jj]] * (1 - w); full[R] = np.where(near[:, None], mix, full[R]); sure[R] = np.where(near, 1, sure[R])
    # 어느 장에도 잘 보이지 않는 턱 밑은 둘레의 넓은 색으로 부드럽게 잇는다
    v = np.flatnonzero(sure < 1); src = np.flatnonzero(sure > .9); src = src[::max(len(src) // 60000, 1)]; dd, jj = cKDTree(X[src]).query(X[v], k=90); ww = np.exp(-.5 * (dd / (o["spread"] + dd[:, :1] * .6)) ** 2); c = (full[src][jj] * ww[..., None]).sum(1) / ww.sum(1)[:, None]; full[v] = full[v] * sure[v, None] + c * (1 - sure[v, None]); ok = np.ones(len(k), bool); ok[v] = dd[:, 0] < 14
    # 둘레와 이어지게: 가장자리에서 읽은 넓은 색의 차이를 안쪽으로 조금 나누어 준다
    old = img[y, x, :3]; ring = (amt > .05) & (amt < .5) & ok; df = np.median((old - full)[ring], 0) if ring.any() else 0; print("둘레와의 색 차이", np.round(df, 1)); a = (amt * ok)[:, None]; img[y, x, :3] = old * (1 - a) + full * a
    hole = td < 0; far, idx = nd.distance_transform_edt(hole, return_indices=True); z = hole & (far < 7); touch = np.zeros((n, n), bool); touch[y, x] = True; z &= touch[idx[0], idx[1]]; img[z] = img[idx[0], idx[1]][z]; Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f)


if __name__ == "__main__":
    main()
