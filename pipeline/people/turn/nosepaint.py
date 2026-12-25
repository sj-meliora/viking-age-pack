#!/usr/bin/env python3
"""코와 인중을 영상의 화소로 다시 칠한다.

실행: python3 pipeline/people/turn/nosepaint.py <설정.json> <모형 폴더> <시험대 폴더>      (wing.py 다음)

콧방울을 옮기면 앞서 칠한 그늘이 살과 함께 옮겨져서 콧구멍과 어긋난다. 새 형태에 영상을 다시 비춘다. 자리마다 면이 가장 잘 마주 보는 몇 장만 쓰고, 그 가운데 가장 밝은 장은 번들거림으로 보고 뺀다.
깊이가 가려진 자리(콧구멍의 안)는 어두운 색으로 잇는다. 돌아서 보이지 않은 쪽은 반대쪽의 색을 뒤집어 쓴다.
설정: turn.nosepaint = area [[가운데 x, y, z, 반지름 x, y, z](mm)..] 다시 칠하는 타원체들, frames 쓰는 장, best 자리마다 섞는 장 수, drop 빼는 밝은 장 수, inner 콧구멍 안의 색, middle 코의 가운데 x, side 가운데에서 이만큼 넘으면 반대쪽을 뒤집어 쓴다(mm), wide 둘레의 색에 맞추는 굵기(mm), shade 걷어 내는 그늘의 한계(1이면 그늘을 모두 남긴다. 콧구멍과 코 밑은 게임의 빛이 충분히 어둡게 하지 못해서 남겨 둔다)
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

Z = 4   # 깊이를 그리는 배율


def main():
    cfg = conf.load(sys.argv[1]); work, bench = sys.argv[2:4]; o = cfg["turn"]["nosepaint"]; C = np.load(os.environ["CAM"])["P"]; P, T, UV, K, _ = score.load(cfg, work); P = P * 1e3; sk = np.flatnonzero(K == 0); LIT = light.Light(os.path.join(bench, "light.npz")); N = light.even(cfg, work, P / 1e3, T[sk]); st = lambda q: (lambda v: v * v * (3 - 2 * v))(np.clip(q, 0, 1)); mid = o["middle"]
    f = os.path.join(work, "skin.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); n = img.shape[0]; td, bc = texels(GL(n, n, 1), UV[sk], n); hx, hy, hw, hh = cfg["atlas"]["skin"]["head"]; y, x = np.nonzero(td >= 0); t = td[y, x]; b = bc[y, x][..., None]; X = (P[T[sk[t]]] * b).sum(1); r = np.min([np.linalg.norm((X - np.array(a[:3])) / np.array(a[3:]), axis=1) for a in o["area"]], axis=0); amt = st((1 - r) / .3); k = np.flatnonzero(amt > 0); y, x, X, amt, t, b = y[k], x[k], X[k], amt[k], t[k], b[k]; Nx = (N[t] * b).sum(1); Nx /= np.linalg.norm(Nx, axis=1, keepdims=True) + 1e-9
    gl = GL(1280 * Z, 720 * Z); F = o["frames"]; W, H = np.zeros((len(F), len(k)), "f4"), np.zeros(len(k)); S = np.zeros((len(F), len(k), 3), "f4"); W0 = np.zeros(len(k))
    for j, i in enumerate(F):
        a = np.asarray(frame(os.path.join(bench, "f"), i)).astype("f4"); Q = proj(P, C[i]); Q[:, :2] *= Z; tid, bw = gl.ids_of(Q, T); dep = np.where(tid >= 0, (Q[T[np.maximum(tid, 0)]][..., 2] * bw).sum(-1), 1e4); hid = K[np.maximum(tid, 0)] > 0; dep[hid] = -1e4; q = proj(X, C[i]); s = lambda v, m=1, z=1: nd.map_coordinates(v, [q[:, 1] * z, q[:, 0] * z], order=m, mode="nearest"); face = np.clip(-(Nx @ rot(*C[i][:3]).T)[:, 1], 0, 1); see = st((s(nd.maximum_filter(np.where(dep > 9e3, -1e4, dep), 5), 0, Z) + 1.0 - q[:, 2]) / .5)
        g = LIT.gain(Nx, C[i], i, np.zeros(len(X), bool)); g = np.maximum(g if g.ndim == 2 else g[:, None], o["shade"]); W[j] = face ** 2 * see; S[j] = np.stack([s(a[..., c]) for c in range(3)], 1) / g; H = np.maximum(H, face * (1 - see))
    m = min(o["best"], len(F)); top = np.argsort(-W, 0)[:m]; w = np.take_along_axis(W, top, 0); c = np.take_along_axis(S, top[..., None], 0); w = np.where(w > w[:1] * .6, w, 0) ** 4; lum = np.where(w > 0, c.sum(-1), -1); br = np.argsort(-lum, 0)[:o["drop"]]; many = (w > 0).sum(0) > o["drop"] + 1; q = np.take_along_axis(w, br, 0); np.put_along_axis(w, br, np.where(many, 0, q), 0); den = w.sum(0); col = (c * w[..., None]).sum(0) / np.maximum(den, 1e-6)[:, None]; seen = W.max(0); ok = seen > .06; inside = st((H - .25) / .3) * st((.16 - seen) / .1)
    print("칠하는 화소 %d, 영상에서 읽은 몫 %.2f, 콧구멍의 안 %.2f" % (len(k), ok.mean(), (inside > .5).mean()))
    src = np.flatnonzero(ok & (inside < .3)); v = np.flatnonzero(~ok | (inside >= .3)); d, jj = cKDTree(X[src]).query(X[v], k=12); ww = np.exp(-.5 * (d / (d[:, :1] + .5)) ** 2); near = (col[src][jj] * ww[..., None]).sum(1) / ww.sum(1)[:, None]; fall = (inside[v] * st(d[:, 0] / 2.5 + .35))[:, None]; col[v] = near * (1 - fall) + np.array(o["inner"], float) * fall
    side = st((mid - o["side"] - X[:, 0]) / 3); R = np.flatnonzero(side > 0); src = np.flatnonzero(X[:, 0] > mid - 1); d, jj = cKDTree(X[src]).query(X[R] * [-1, 1, 1] + [2 * mid, 0, 0], k=3); ww = 1 / (d + .05); flip = (col[src][jj] * ww[..., None]).sum(1) / ww.sum(1)[:, None]; col[R] = col[R] * (1 - side[R, None]) + flip * side[R, None]
    old = img[y, x, :3]; ring = np.flatnonzero((amt > .03) & (amt < .6) & (inside < .1)); lr = np.log(np.maximum(old[ring], 8) / np.maximum(col[ring], 8)); s = np.random.default_rng(1).choice(len(ring), min(len(ring), 6000), replace=False); d, jj = cKDTree(X[ring[s]]).query(X, k=200); ww = np.exp(-.5 * (d / (o["wide"] + d[:, :1])) ** 2); fix = (lr[s][jj] * ww[..., None]).sum(1) / ww.sum(1)[:, None]; col *= np.exp(np.clip(fix, -.35, .35)); print("둘레의 색에 맞춘 배율(가운데)", np.exp(np.median(fix, 0)).round(3))
    a = amt[:, None]; img[y, x, :3] = old * (1 - a) + col * a; hole = td < 0; far, idx = nd.distance_transform_edt(hole, return_indices=True); touch = np.zeros((n, n), bool); touch[y, x] = True; z = hole & (far < 7) & touch[idx[0], idx[1]]; img[z] = img[idx[0], idx[1]][z]; Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f)


if __name__ == "__main__":
    main()
