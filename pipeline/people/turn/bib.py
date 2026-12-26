#!/usr/bin/env python3
"""목의 앞쪽을 가까이서 찍은 사진에서 칠한다.

실행: python3 pipeline/people/turn/bib.py <설정.json> <모형 폴더> <시험대 폴더>      (ribbon.py 다음, 여러 번 해도 된다)

영상은 깃 바로 위의 살을 거의 담지 않아서, 그 자리의 텍스처가 가장 가까운 살을 늘인 하얀 줄로 메워져 있었다. 깃을 사진의 높이로 내리자 그 줄이 드러났다.
정면 사진에는 턱 밑에서 깃까지가 또렷하므로, 앞을 보는 살은 사진에서 읽고, 옆으로 갈수록 원래의 색과 섞는다. 사진에서도 가린 곳(깃 밑)은 칠한 색을 넓게 번지게 해서 잇는다.
설정: turn.bib = face [섞기 시작하는 정면의 정도, 다 쓰는 정도], jaw 턱의 밑면에서 칠하기 시작하는 아래쪽 기울기, reach 번지게 하는 거리(mm), margin 사진의 살 가장자리에서 버리는 폭(화소)
"""
import sys

import numpy as np
from PIL import Image

from common import GL, cams, frame, nd, os, proj
import conf
import score
from paint import texels

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def main():
    from scipy.spatial import cKDTree
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["bib"]; P, T, UV, K, _ = score.load(cfg, work); P = P * (1e3 if np.abs(P).max() < 10 else 1); cam = np.load(os.path.join(out, cams(out)) if "CAM" not in os.environ else os.environ["CAM"])["P"][0]
    f = os.path.join(work, "skin.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); n = img.shape[0]; A = cfg["atlas"]["skin"]; sk = np.flatnonzero(K == 0); td, bc = texels(GL(n, n, 1), UV[sk], n); y, x = np.nonzero(td >= 0); t = sk[td[y, x]]; b = bc[y, x][..., None]; X = (P[T[t]] * b).sum(1)
    N = np.zeros_like(P); g = np.cross(P[T[sk][:, 1]] - P[T[sk][:, 0]], P[T[sk][:, 2]] - P[T[sk][:, 0]]); [np.add.at(N, T[sk][:, i], g) for i in range(3)]; N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9; nn = (N[T[t]] * b).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-9
    nx, ny, nw, nh = A["neck"]; neck = (x >= nx - 8) & (x < nx + nw + 8) & (y >= ny - 8) & (y < ny + nh + 8); chin = P[T[sk]].reshape(-1, 3); low = X[neck][:, 2].max(); jaw = ~neck & (nn[:, 2] < o["jaw"]) & (X[:, 2] < low + 45) & (X[:, 1] < np.median(X[neck][:, 1]) + 40) & (np.abs(X[:, 0] - 4.4) < 75)
    use = neck | jaw; y, x, X, nn = y[use], x[use], X[use], nn[use]; neck = neck[use]
    ph = np.asarray(Image.open(os.path.join(ROOT, cfg["ribbon"]["photo"])).convert("RGB")).astype(np.float32); M = np.array(cfg["ribbon"]["head"]["photo2frame"], float); q = proj(X, cam); p = (q[:, :2] - M[:, 2]) @ np.linalg.inv(M[:, :2]).T
    l = score.lab(np.stack([nd.gaussian_filter(ph[..., k], 2) for k in range(3)], -1)); m = (l[..., 0] > 44) & (l[..., 1] > 5) & (l[..., 1] < 24) & (l[..., 2] > 6) & (l[..., 2] < 1.1 * l[..., 1] + 11); m = nd.binary_opening(m, iterations=6); i, k = nd.label(m); m = i == np.bincount(i[m]).argmax(); m = nd.binary_erosion(nd.binary_fill_holes(m), iterations=o["margin"])
    Q = proj(P, cam); gl = GL(); gl.texture("hair", np.asarray(Image.open(os.path.join(work, "hair.png")).convert("RGBA"))); tid, bw = gl.ids_of(Q, T, UV, K); dep = np.where(tid >= 0, (Q[T[np.maximum(tid, 0)]][..., 2] * bw).sum(-1), -1e6); d = nd.maximum_filter(dep, 3); ix, iy = np.clip(np.round(q[:, 0] - .5).astype(int), 0, gl.w - 1), np.clip(np.round(q[:, 1] - .5).astype(int), 0, gl.h - 1); seen = q[:, 2] < d[iy, ix] + 3
    n_eye = -nn[:, 1]; inside = nd.map_coordinates(m.astype(float), [p[:, 1], p[:, 0]], order=1) > .5; r0 = nd.map_coordinates(nd.gaussian_filter(m.astype(float), 14), [p[:, 1], p[:, 0]], order=1); w = np.clip((n_eye - o["face"][0]) / (o["face"][1] - o["face"][0]), 0, 1) * inside * seen * np.clip((r0 - .5) / .45, 0, 1); w = w * w * (3 - 2 * w)
    v0 = frame(os.path.join(out, "f"), 0).astype(float); s = nd.map_coordinates; F0 = np.stack([s(nd.gaussian_filter(v0[..., k], 2), [q[:, 1] - .5, q[:, 0] - .5], order=1) for k in range(3)], 1); C = np.stack([s(ph[..., k], [p[:, 1], p[:, 0]], order=1) for k in range(3)], 1); S_ = np.stack([s(nd.gaussian_filter(ph[..., k], 5), [p[:, 1], p[:, 0]], order=1) for k in range(3)], 1); ok = w > .8; tie = np.median(((F0[ok] + 2) / (S_[ok] + 2)), 0); C = np.clip(C * tie, 0, 255); print("목: 칠한 화소 %d, 사진과 영상의 색의 비 %s" % (ok.sum(), tie.round(3).tolist()))
    see = w > .3; tr = cKDTree(X[see]); dd, j = tr.query(X, k=48); r = o["reach"]; soft = np.maximum(dd[:, :1] * .6, 3); ww = np.exp(-.5 * (dd / soft) ** 2) * w[see][j]; Cs = np.stack([s(nd.gaussian_filter(ph[..., k], 9), [p[see][:, 1], p[see][:, 0]], order=1) for k in range(3)], 1) * tie; fill = (Cs[j] * ww[..., None]).sum(1) / np.maximum(ww.sum(1), 1e-6)[:, None]; near = np.clip(1 - dd[:, 0] / r, 0, 1); near = near * near * (3 - 2 * near); end = np.where(m.any(0), m.shape[0] - m[::-1].argmax(0), 0); end = np.maximum(nd.gaussian_filter1d(end.astype(float), 12), end.max() * .8); near = np.maximum(near, np.clip((p[:, 1] - end[np.clip(p[:, 0].round().astype(int), 0, m.shape[1] - 1)] + 60) / 60, 0, 1) * (nn[:, 1] < .2))      # 깃에 가린 가슴 위쪽은 모두 칠한 색을 이어서 쓴다
    old = img[y, x, :3]; base = old * (1 - near[:, None]) + fill * near[:, None]; new = base * (1 - w[:, None]) + C * w[:, None]; e = np.clip((nn[:, 2] - o["jaw"]) / -.25, 0, 1); new = np.where(neck[:, None], new, old * (1 - e[:, None]) + new * e[:, None])      # 턱의 밑면은 기울수록 목의 색으로
    # 옆면은 영상이 더 잘 보았다(화면 왼쪽은 영상이 보지 못했으므로 blind까지 넓게). 정면 사진이 실제로 본 앞쪽과, 영상이 담지 않은 깃 바로 위만 바꾼다
    sm = lambda t: (lambda u: u * u * (3 - 2 * u))(np.clip(t, 0, 1)); lo_z = X[neck][:, 2].min(); g = np.where(neck, np.maximum(sm((n_eye - .3) / .35), sm((lo_z + o.get("rise", 45) - X[:, 2]) / 20)), sm((np.where(X[:, 0] < 4.4, o.get("blind", 80), o.get("side", 44)) - np.abs(X[:, 0] - 4.4)) / 18)); new = old * (1 - g[:, None]) + new * g[:, None]
    I = np.zeros((n, n, 3), "f4"); H = np.zeros((n, n), "f4"); I[y, x] = new; H[y, x] = neck; z = nd.gaussian_filter(I * H[..., None], (2.5, 2.5, 0)) / np.maximum(nd.gaussian_filter(H, 2.5), 1e-4)[..., None]; hold = np.zeros((n, n), "f4"); hold[y, x] = np.where(neck, np.maximum(w, 1 - g), 1); I = I * hold[..., None] + z * (1 - hold[..., None])
    img[y, x, :3] = I[y, x]; tile = np.zeros((n, n), bool); tile[y[neck], x[neck]] = True; box = np.s_[ny - 8:ny + nh + 8, nx - 8:nx + nw + 8]; far, idx = nd.distance_transform_edt(~tile[box], return_indices=True); z = img[box][idx[0], idx[1]]; img[box][~tile[box]] = np.where((far < 9)[..., None], z, img[box])[~tile[box]]; Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f)


if __name__ == "__main__":
    main()
