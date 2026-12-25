#!/usr/bin/env python3
"""관처럼 두른 땋은 머리의 앞쪽을 정면 사진에서 다시 그린다.

실행: python3 pipeline/people/turn/plait.py <설정.json> <모형 폴더> <시험대 폴더>   (pore.py 뒤. 한 번만)

영상은 1 mm가 2화소라서 땋은 가닥의 결이 뭉개졌고, 여러 장을 섞느라 가닥의 경계가 흐려졌다. 정면 사진은 1 mm가 5.3화소로 텍스처와 같다.
정면에서 비스듬하지 않게 보이는 자리만 바꾸고, 옆으로 도는 자리는 영상에서 그린 것을 그대로 둔다. (Claude가 정한 결정)
loose를 적으면 얼굴 양옆으로 흘러내린 머리의 앞면도 같은 방법으로 바꾼다: face, from(이 높이(mm) 위), edge(모형의 가장자리에서 띄우는 폭, 영상의 화소), most(가장 많이 바꾸는 몫).
turn.plait: band(머리띠의 그림의 자리), face(그릴 자리의 기울기: 이 값에서 시작해 이 값에서 다 바꾼다), from(이 높이(mm) 위만), sharp(결을 또렷하게 하는 몫), pull(윤곽 밖의 배경을 읽지 않게 안쪽으로 당기는 폭, 화소)
"""
import sys

import numpy as np
from PIL import Image

from common import GL, ROOT, cams, nd, os, proj
import conf
import score
from paint import texels


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["plait"]; P, T, UV, K, _ = score.load(cfg, work); P = P * (1e3 if np.abs(P).max() < 10 else 1)
    cam = np.load(os.environ["CAM"] if "CAM" in os.environ else os.path.join(out, cams(out)))["P"][0]; M = np.array(cfg["ribbon"]["head"]["photo2frame"], float)
    f = os.path.join(work, "hair.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); n = img.shape[0]; x0, y0, w0, h0 = [q / cfg["atlas"]["hair"]["size"] for q in cfg["atlas"]["hair"]["braid"]]
    uc = UV.mean(1); braid = (uc[:, 0] > x0) & (uc[:, 0] < x0 + w0) & (uc[:, 1] > y0) & (uc[:, 1] < y0 + h0); bx0, by0, bx1, by1 = [q / n for q in o["band"]]; band = (uc[:, 0] > bx0) & (uc[:, 0] < bx1) & (uc[:, 1] > by0) & (uc[:, 1] < by1); on = np.flatnonzero((K == 1) & (braid if "loose" not in o else ~band))
    td, bc = texels(GL(n, n, 1), UV[on], n); y, x = np.nonzero(td >= 0); t = on[td[y, x]]; b = bc[y, x][..., None]; X = (P[T[t]] * b).sum(1)
    N = np.zeros_like(P); g = np.cross(P[T[on][:, 1]] - P[T[on][:, 0]], P[T[on][:, 2]] - P[T[on][:, 0]]); [np.add.at(N, T[on][:, i], g) for i in range(3)]; nn = (N[T[t]] * b).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-9; pl = braid[t]
    ph = np.asarray(Image.open(os.path.join(ROOT, cfg["ribbon"]["photo"])).convert("RGB")).astype("f4"); l = score.lab(np.stack([nd.gaussian_filter(ph[..., k], 2.5) for k in range(3)], -1)); hair = nd.binary_opening((l[..., 2] > 9) | (l[..., 0] < 22), iterations=3); hair = nd.binary_erosion(hair, iterations=2)
    to = lambda q: (q[:, :2] - M[:, 2]) @ np.linalg.inv(M[:, :2]).T
    Q = proj(P, cam); q = proj(X, cam); p = to(q); gl = GL(); gl.texture("hair", np.asarray(Image.open(f).convert("RGBA"))); tid, bw = gl.ids_of(Q, T, UV, K); dep = np.where(tid >= 0, (Q[T[np.maximum(tid, 0)]][..., 2] * bw).sum(-1), 1e6); d = nd.minimum_filter(dep, 3); d2 = nd.maximum_filter(np.where(tid >= 0, dep, -1e6), 3)
    ix, iy = np.clip(np.floor(q[:, 0]).astype(int), 0, gl.w - 1), np.clip(np.floor(q[:, 1]).astype(int), 0, gl.h - 1)
    near = np.abs(dep[iy, ix] - q[:, 2]) < o.get("deep", 6); face = -nn[:, 1]; face = np.maximum(face, 0)
    # 윤곽 밖(회색 배경)을 읽는 자리는 가장 가까운 머리카락 화소로 당긴다
    far, idx = nd.distance_transform_edt(~hair, return_indices=True); py, px = np.clip(np.round(p[:, 1]).astype(int), 0, ph.shape[0] - 1), np.clip(np.round(p[:, 0]).astype(int), 0, ph.shape[1] - 1); out_ = far[py, px]; k = out_ > 0; p[k] = np.c_[idx[1][py, px], idx[0][py, px]][k]
    s = np.stack([nd.map_coordinates(ph[..., c], [p[:, 1], p[:, 0]], order=1) for c in range(3)], 1)
    if o.get("sharp"): s = np.clip(s + o["sharp"] * (s - np.stack([nd.map_coordinates(nd.gaussian_filter(ph[..., c], 2.2), [p[:, 1], p[:, 0]], order=1) for c in range(3)], 1)), 0, 255)
    w = np.clip((face - o["face"][0]) / (o["face"][1] - o["face"][0]), 0, 1) * near * np.clip((X[:, 2] - o["from"]) / 12, 0, 1) * np.clip(1 - (out_ - o["pull"]) / 6, 0, 1)
    if "loose" in o:                                         # 흘러내린 머리: 살이나 배경과 맞닿은 가장자리는 자리가 조금만 어긋나도 살색이 찍히므로 안쪽만 바꾼다
        e = o["loose"]; hid = (tid >= 0) & (K[np.maximum(tid, 0)] == 1); inn = nd.distance_transform_edt(hid)[iy, ix]; flesh = nd.binary_dilation(nd.binary_opening((l[..., 0] > 44) & (l[..., 1] > 5) & (l[..., 1] < 24) & (l[..., 2] > 6) & (l[..., 2] < 1.1 * l[..., 1] + 13), iterations=8), iterations=16); pin = nd.distance_transform_edt(hair & ~flesh & ~((l[..., 1] > 30) & (l[..., 0] < 40)))[np.clip(np.round(p[:, 1]).astype(int), 0, ph.shape[0] - 1), np.clip(np.round(p[:, 0]).astype(int), 0, ph.shape[1] - 1)]
        w2 = np.clip((face - e["face"][0]) / (e["face"][1] - e["face"][0]), 0, 1) * near * np.clip((X[:, 2] - e["from"]) / 25, 0, 1) * np.clip((inn - e["edge"]) / 3, 0, 1) * np.clip((pin - 3) / 8, 0, 1) * np.clip((np.minimum(p[:, 1], ph.shape[0] - 1 - p[:, 1]) - 4) / 30, 0, 1); w = np.where(pl, w, w2 * e.get("most", 1))
    W = np.zeros((n, n), "f4"); W[y, x] = w; tile = np.zeros((n, n), "f4"); tile[y, x] = 1; W = np.minimum(W, nd.gaussian_filter(nd.minimum_filter(np.where(tile > 0, W, 1), 3), 2.0) + (W > .98) * 1.0).clip(0, 1); w = W[y, x]; w = w * w * (3 - 2 * w)
    old = img[y, x, :3].copy(); img[y, x, :3] = old * (1 - w[:, None]) + s * w[:, None]
    tile[:] = 0; tile[y[pl], x[pl]] = 1; box = np.s_[int(y0 * n):int((y0 + h0) * n), int(x0 * n):int((x0 + w0) * n)]; on_ = tile[box] > 0; far, idx = nd.distance_transform_edt(~on_, return_indices=True); z = img[box][idx[0], idx[1]]; img[box][(~on_) & (far < 9)] = z[(~on_) & (far < 9)]
    [print("%s: 그물의 화소 %d, 사진으로 바꾼 화소 %d (%.0f%%)" % (a, m.sum(), (w[m] > .5).sum(), 100 * (w[m] > .5).mean())) for a, m in (("땋은 머리", pl), ("흘러내린 머리", ~pl)) if m.any()]
    Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f)


if __name__ == "__main__":
    main()
