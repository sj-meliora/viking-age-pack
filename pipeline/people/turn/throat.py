#!/usr/bin/env python3
"""턱 밑에서 목으로 꺾이는 모서리를 영상의 옆윤곽에 맞추고, 머리와 목의 텍스처가 만나는 띠의 얼룩을 둘레의 살색으로 잇는다.

실행: python3 pipeline/people/turn/throat.py <설정.json> <모형 폴더> <시험대 폴더>      (plait.py 다음, 한 번)

턱 밑은 정면 사진에 보이지 않고 앞의 단계(jaw.py)도 맞추지 않아서, 모서리가 영상보다 낮아 이중 턱처럼 보였다. 거기에 턱 밑의 그늘과 머리카락의 색이 띠로 남아 접힌 살로 보였다.
설정: turn.throat = frames [처음, 끝, 간격] 옆윤곽을 재는 장, box [[y 아래, 위], [z 아래, 위]] 옮기는 자리(mm), wide 좌우로 번지는 폭(mm), most 가장 크게 옮기는 거리(mm), band 이음매에서 새로 잇는 거리(mm), under 턱 밑에서 새로 잇는 자리 [[x 아래, 위], [y..], [z..]] (가운데에서 바깥으로), skin 표본으로 쓰는 살의 색 [[L, a, b 아래], [위]] (둘레의 가운데값에서)
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

from common import GL, frame, proj
import conf
import preview
import score
from paint import texels

MID = 4.4


def normals(P, T):
    N = np.zeros_like(P); g = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); [np.add.at(N, T[:, i], g) for i in range(3)]
    k = np.unique(P.round(3), axis=0, return_inverse=True)[1].ravel(); M = np.zeros((k.max() + 1, 3)); np.add.at(M, k, N); N = M[k]; return N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-9)


def backdrop(im):
    """영상의 회색 배경."""
    a = im.astype(int); m = (a.max(-1) - a.min(-1) < 22) & (a.mean(-1) > 70); return nd.binary_opening(m, iterations=3)


def main():
    cfg = conf.load(sys.argv[1]); work, bench = sys.argv[2:4]; o = cfg["turn"]["throat"]; C = np.load(os.environ["CAM"])["P"]; P, T, UV, K, _ = score.load(cfg, work); P = P * 1e3; P0 = P.copy(); sk = K == 0; use = np.zeros(len(P), bool); use[T[sk]] = True
    (y0, y1), (z0, z1) = o["box"]; near = use & (P[:, 1] > y0 - 12) & (P[:, 1] < y1 + 12) & (P[:, 2] > z0 - 12) & (P[:, 2] < z1 + 12) & (np.abs(P[:, 0] - MID) < 70); sdf = {}
    for f in range(*o["frames"]): m = backdrop(np.asarray(frame(os.path.join(bench, "f"), f)).astype("u1")); sdf[f] = nd.distance_transform_edt(~m) - nd.distance_transform_edt(m)      # 사람 안이 +
    for it in range(4):
        N = normals(P, T[sk]); pts, val = [], []
        for f, d in sdf.items():
            q = proj(P, C[f]); qn = proj(P + N, C[f]); dn = qn[:, :2] - q[:, :2]; ln = np.linalg.norm(dn, axis=1); s = np.median(ln[near & (np.abs(qn[:, 2] - q[:, 2]) < .2)]); e = near & (ln > .97 * s) & (np.abs(P[:, 0] - MID) < 26); v = nd.map_coordinates(d, [q[e, 1] - .5, q[e, 0] - .5], order=1) / s; k = np.abs(v) < 9; pts.append(P[e][k]); val.append(v[k])
        pts, val = np.concatenate(pts), np.concatenate(val); ink = (pts[:, 1] > y0) & (pts[:, 1] < y1) & (pts[:, 2] > z0) & (pts[:, 2] < z1); print("옆윤곽의 차이(mm) 가운데 %.2f, 90%% %.2f (%d점)" % (np.median(np.abs(val[ink])), np.percentile(np.abs(val[ink]), 90), ink.sum()))
        if it == 3: break
        i = np.flatnonzero(near); t = cKDTree(pts[:, 1:]); w = np.exp(-.5 * (np.linalg.norm(P[i][:, None, 1:] - pts[None, :, 1:], axis=-1) / 4) ** 2); d = (w * val).sum(1) / (w.sum(1) + .15)
        st = lambda a: (lambda u: u * u * (3 - 2 * u))(np.clip(a, 0, 1)); y, z = P0[i, 1], P0[i, 2]; g = st((y - y0) / 14) * st((y1 - y) / 14 + .4) * st((z - z0) / 16) * st((z1 - z) / 8 + .4) * np.exp(-.5 * ((P0[i, 0] - MID) / o["wide"]) ** 2); P[i] += N[i] * (np.clip(d, -o["most"], o["most"]) * g)[:, None]
        j = P[i] - P0[i]; l = np.linalg.norm(j, axis=1, keepdims=True); P[i] = P0[i] + j * np.minimum(1, o["most"] / np.maximum(l, 1e-6))
    d = np.linalg.norm(P - P0, axis=1); print("옮긴 거리(mm) 최대 %.1f, 1 mm 넘게 옮긴 점 %d" % (d.max(), (d > 1).sum()))
    preview_save(cfg, work, P0, P)
    # 이음매의 띠
    A = cfg["atlas"]["skin"]; f = os.path.join(work, "skin.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); n = img.shape[0]; s = np.flatnonzero(sk); td, bc = texels(GL(n, n, 1), UV[s], n); y, x = np.nonzero(td >= 0); t = s[td[y, x]]; b = bc[y, x][..., None]; X = (P[T[t]] * b).sum(1); nx, ny, nw, nh = A["neck"]; hx, hy, hw, hh = A["hand"]; neck = (x >= nx - 8) & (x < nx + nw + 8) & (y >= ny - 8) & (y < ny + nh + 8); head = x < 1120
    seam = cKDTree(X[neck][::3]).query(X[head & (X[:, 2] < 1500)])[0]; hi = np.flatnonzero(head & (X[:, 2] < 1500)); edge = X[hi[seam < 1.2]]; r = cKDTree(edge).query(X)[0]; r[~(neck | head)] = 1e3; a = np.abs(X[:, 0] - MID); u = o["under"]; inside = [np.minimum(np.clip((c - lo) / 6, 0, 1), np.clip((hi_ - c) / 6, 0, 1)) for c, (lo, hi_) in zip((a, X[:, 1], X[:, 2]), u)]; under = np.min(inside, 0) * (neck | head)
    bad = np.maximum(np.clip((o["band"] - r) / (o["band"] * .4), 0, 1), under); area = (neck | head) & (r < o["band"] + 30) | (under > 0); good = area & (bad <= 0); L = score.lab(img[y, x, :3].astype("f4")); m = np.median(L[good], 0); lo, hi_ = np.array(o["skin"], float); good &= ((L - m > lo) & (L - m < hi_)).all(1); tr = cKDTree(X[good]); v = np.flatnonzero(bad > 0); dd, j = tr.query(X[v], k=160); w = np.exp(-.5 * (dd / np.maximum(dd[:, :1] * .8, 3.5)) ** 2); soft = (img[y, x, :3][good][j] * w[..., None]).sum(1) / w.sum(1)[:, None]
    d2, j2 = cKDTree(X[v]).query(X[v], k=220); w2 = np.exp(-.5 * (d2 / o.get("soft", 3.0)) ** 2); soft = np.stack([(soft[:, k][j2] * w2).sum(1) for k in range(3)], 1) / w2.sum(1)[:, None]      # 표본이 바뀌는 자리의 각진 자국을 없앤다
    q = img[y[v], x[v], :3]; H = np.zeros((n, n, 3), "f4"); H[...] = img[..., :3]; low = np.stack([nd.gaussian_filter(H[..., k], 3) for k in range(3)], -1)[y[v], x[v]]; fine = np.clip(q - low, -2, 2); img[y[v], x[v], :3] = q * (1 - bad[v, None]) + (soft + fine) * bad[v, None]; print("새로 이은 화소", len(v), "이음매의 점", len(edge))
    for bx in ((nx, ny, nw, nh), (16, 16, 1080, 2016)):
        z = np.s_[max(bx[1] - 8, 0):bx[1] + bx[3] + 8, max(bx[0] - 8, 0):bx[0] + bx[2] + 8]; hole = td[z] < 0; far, idx = nd.distance_transform_edt(hole, return_indices=True); c = img[z]; c[hole & (far < 7)] = c[idx[0], idx[1]][hole & (far < 7)]
    Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f)


def preview_save(cfg, work, P0, P):
    """그리는 머리(hair.npz의 cap_v)와 몸의 메시(body_t.npz)에 옮긴 거리를 적는다."""
    f, h = os.path.join(work, "body_t.npz"), os.path.join(work, "hair.npz"); z = dict(np.load(f)); hz = dict(np.load(h, allow_pickle=True)); v = hz["cap_v"].astype("f8") * 1e3; d, i = cKDTree(P0).query(v); D = np.where((d < .05)[:, None], (P - P0)[i], 0); print("적은 점", (np.linalg.norm(D, axis=1) > .3).sum())
    hz["cap_v"] = (hz["cap_v"] + D / 1e3).astype(hz["cap_v"].dtype)
    for k in {"v", "aim"} & set(z): z[k] = (z[k] + D[:len(z[k])] / 1e3).astype(z[k].dtype)
    np.savez(f, **z); np.savez(h, **hz)


if __name__ == "__main__":
    main()
