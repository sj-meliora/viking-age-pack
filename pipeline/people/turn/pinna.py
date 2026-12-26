#!/usr/bin/env python3
"""귀와 그 둘레의 살, 귀 바로 뒤의 머리카락을 영상의 여러 장에서 한꺼번에 다시 칠한다.

실행: python3 pipeline/people/turn/pinna.py <설정.json> <모형 폴더> <시험대 폴더>      (paint.py 다음, back.py 앞)

paint.py는 귀의 안쪽, 귓불, 귀 뒤를 저마다 다른 장에서 칠해서 만나는 곳에 이음매가 보였다. 귀의 형태가 1화소 안으로 맞은 뒤(relief.py)에는 그렇게
나눌 까닭이 없다. 겉면의 한 점을 보이는 장마다 읽어서, 밝기와 색조는 여러 장의 고른 값으로, 잔결은 가장 똑바로 보는 장에서 가져온다. 어느 장에서도
보이지 않는 귀의 뒤는 가까운 살의 색을 어둡게 해서 채운다. 왼쪽 귀만 찍혔으므로 오른쪽은 뒤집어 쓴다.
"""
import sys

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from common import GL, cams, frame, matte, nd, os, proj, rot, signed
import conf
import light
import score
from paint import blur, texels


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o0 = cfg["turn"]["pinna"]; P, T, UV, K, _ = score.load(cfg, work); cam = np.load(os.path.join(out, cams(out)))["P"]; lt = light.Light(os.path.join(out, "light.npz")); gl = GL()
    v0 = np.load(os.path.join(work, "body_t.npz"))["v0"]; bx = cfg["fit"]["face"]["ear"]; core = (np.abs(v0[:, 0]) > bx["inner"]) & (v0[:, 1:] > np.array(bx["lo"])).all(1) & (v0[:, 1:] < np.array(bx["hi"])).all(1); isear = lambda t: core[np.minimum(t, len(core) - 1)].all(1) & (t < len(core)).all(1); rim = None; Nv = score.normals(P, T); view = {}
    for i in range(*o0["frames"]):
        p = cam[i]; a = frame(os.path.join(out, "f"), i); mt = matte(a)[2]; Q = proj(P * 1e3, p); tid, b = gl.ids_of(Q, T); z = np.where(tid >= 0, (Q[T[np.maximum(tid, 0)], 2] * b).sum(-1), 1e9); view[i] = p, a, blur(a, mt, o0["blur"]), signed(mt), nd.maximum_filter(z * (z < 1e8), 3)
    for part in ("skin", "hair") if "--skin" not in sys.argv else ("skin",):      # --skin: 턱선을 고친 뒤에 귀의 살만 다시 칠할 때
        o = dict(o0, **(o0["hair"] if part == "hair" else {})); f = os.path.join(work, part + ".png"); k = K == (part == "hair"); st, su = T[k], UV[k]; img = np.asarray(Image.open(f).convert("RGBA")).copy(); n = img.shape[0]; td, bc = texels(GL(n, n, 1), su, n); y, x = np.nonzero(td >= 0); t = td[y, x]; w = bc[y, x][..., None]; X = (P[st[t]] * w).sum(1); ear = isear(st)[t]
        if part == "skin": rim = cKDTree(X[ear][::7])
        d = rim.query(X, distance_upper_bound=(o["reach"] + o["fade"]) / 1e3)[0] * 1e3; m = d < o["reach"] + o["fade"]; y, x, X, ear, d, t, w = (v[m] for v in (y, x, X, ear, d, t, w)); N = (Nv[k][t] * w).sum(1); G = (light.even(cfg, work, P, st)[t] * w).sum(1) if part == "skin" else N
        sg = np.where(X[:, 0] > 0, 1, -1)[:, None] * [1, 0, 0] + [0, 1, 1]; X, N, G = X * sg, N * sg, G * sg; F = N if part == "skin" else np.cross(P[st[:, 1]] - P[st[:, 0]], P[st[:, 2]] - P[st[:, 0]])[t] * sg; F = F / (np.linalg.norm(F, axis=1)[:, None] + 1e-12); hair = img[y, x, 3] > 200 if part == "skin" else np.ones(len(X), bool); lows, highs, ws = [], [], []
        for i in range(*o["frames"]):
            p, a, lo, sd, z = view[i]; q = proj(X * 1e3, p); s = lambda v, r=1: nd.map_coordinates(v, [q[:, 1] - .5, q[:, 0] - .5], order=r, mode="nearest"); cs = -(F @ rot(*p[:3]).T)[:, 1]; cs = np.abs(cs) if part == "hair" else cs; l_ = np.stack([s(lo[..., c]) for c in range(3)], 1); f_ = np.stack([s(a[..., c]) for c in range(3)], 1); sk = (l_[:, 0] - l_[:, 1]) / np.maximum(l_[:, 1] - l_[:, 2], 4)
            ok = (q[:, 2] < s(z, 0) + o["behind"]) & (s(sd) < -2) & (~ear | (sk > o["skin"]) if part == "skin" else (sk < o["skin"]) | (l_.sum(1) < o["shade"])); g = lt.gain(G, p, i, hair); ws.append(np.where(ok, np.clip((cs - .15) / .85, 0, 1) ** 2, 0)); lows.append(l_ / g); highs.append((f_ - l_) / g)
        W, A, B = np.array(ws), np.array(lows), np.array(highs); V = W.copy()
        for _ in range(4): c = (A * V[..., None]).sum(0) / (V.sum(0)[:, None] + 1e-9); V = W / (1 + (np.linalg.norm(A - c, axis=2) / o["trust"]) ** 2)
        sharp = V ** o["sharp"]; h = (B * sharp[..., None]).sum(0) / (sharp.sum(0)[:, None] + 1e-12); col = c + h
        sure = np.clip((V.max(0) - o["sure"][0]) / (o["sure"][1] - o["sure"][0]), 0, 1)
        good = sure > .6; dd, ii = cKDTree(X[good]).query(X[~good], k=40); r = np.exp(-(dd / (dd[:, :1] + .0025)) ** 2); r /= r.sum(1, keepdims=True)      # 비스듬히만 보이는 자리는 가까운 색으로 잇는다
        e_ = (c[good][ii] * r[..., None]).sum(1); e_ *= (1 - (1 - o["back"]) * np.clip((dd[:, 0] * 1e3 - 1.5) / 4, 0, 1))[:, None]; q = sure[~good][:, None]; col[~good] = col[~good] * q + e_ * (1 - q)
        e = np.clip((o["reach"] + o["fade"] - d) / o["fade"], 0, 1); e = (e * e * (3 - 2 * e) * (np.where(ear | ~hair | good, 1, 0) if part == "skin" else 1))[:, None]; img[y, x, :3] = (img[y, x, :3] * (1 - e) + col * e).clip(0, 255)
        dist, ij = nd.distance_transform_edt(td < 0, return_indices=True); near = (dist > 0) & (dist < 7); img[near, :3] = img[ij[0][near], ij[1][near], :3]; Image.fromarray(img).save(f); print("귀의 둘레(%s): 화소 %d, 영상에서 보인 몫 %.2f" % ("살" if part == "skin" else "머리카락", len(y), good.mean()))


if __name__ == "__main__":
    main()
