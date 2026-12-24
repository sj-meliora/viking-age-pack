#!/usr/bin/env python3
"""목과 어깨의 살을 영상에서 다시 칠하고, 목 옆의 머리카락 판을 영상에서 살이 보이는 자리까지 잘라 낸다.

실행: python3 pipeline/people/turn/throat.py <설정.json> <모형 폴더> <시험대 폴더>      (mirror.py 다음, front.py --tuck 앞이나 뒤)

목 옆의 판(front.py)은 어깨까지 내려와서, 영상에서는 살이 보이는 자리에 살색이 칠해졌다. 그래서 목 옆에 주황빛 조각이 붙어 보였다. 또 목의 옆은
머리카락의 그늘이 살로 번져 갈색 띠가 졌다. 장마다 살만 고른 마스크를 만들어, 살인 화소만으로 목을 다시 칠한다.
설정: turn.throat = z(칠하는 높이의 아래와 위, m), fade(위에서 원래의 색과 섞는 폭, m), chin(턱 밑의 경계를 앞으로 갈수록 올리는 정도), step(장의 간격), keep(이 높이보다 위의 판은 건드리지 않는다, m), dark(머리카락 밑 그늘의 가장 밝은 값), skirt(그늘을 남기는 폭, m)
"""
import sys

import numpy as np
from PIL import Image

from common import GL, cams, frame, nd, os, proj, rot
import conf
import light
import score
from paint import texels


def flesh(a):
    """살인 화소. 살은 결이 고르고, 머리카락보다 덜 노랗다."""
    c = score.lab(np.stack([nd.gaussian_filter(a[..., k], 1.2) for k in range(3)], -1)); l = c[..., 0]; g = score.lab(a)[..., 0]; rough = nd.gaussian_filter(np.abs(g - nd.gaussian_filter(g, 2.5)), 3)
    m = (l > 33) & (c[..., 1] > 5) & (c[..., 1] < 26) & (c[..., 2] > 7) & (c[..., 2] < 1.15 * c[..., 1] + 13) & (rough < 1.5); m = nd.binary_opening(m, iterations=4); b, n = nd.label(m); k = np.bincount(b.ravel()); k[0] = 0; return nd.binary_fill_holes(b == k.argmax()) if n else m


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["throat"]; P, T, UV, K, _ = score.load(cfg, work); cam = np.load(os.path.join(out, cams(out)))["P"]; gl = GL(); lt = light.Light(os.path.join(out, "light.npz")); gl.texture("hair", np.asarray(Image.open(os.path.join(work, "hair.png")).convert("RGBA"))); Nv = score.normals(P, T); Nv[K < 1] = light.even(cfg, work, P, T[K < 1])
    f = os.path.join(work, "skin.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); n = img.shape[0]; sk = np.flatnonzero(K == 0); td, bc = texels(GL(n, n, 1), UV[sk], n); y, x = np.nonzero(td >= 0); t = sk[td[y, x]]; b = bc[y, x][..., None]; X = (P[T[t]] * b).sum(1)
    k = (X[:, 2] < o["z"][1]) & (X[:, 2] > o["z"][0] - .02) & (img[y, x, 3] <= 200); y, x, t, b, X = y[k], x[k], t[k], b[k], X[k]; N = (Nv[t] * b).sum(1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-9; raw = np.cross(P[T[t, 1]] - P[T[t, 0]], P[T[t, 2]] - P[T[t, 0]]); raw /= np.linalg.norm(raw, axis=1)[:, None] + 1e-12
    F = list(range(0, len(cam), o["step"])); C = np.zeros((len(X), 3)); W = np.zeros(len(X)); masks, shown = {}, {}
    for i in F:
        p = cam[i]; a = frame(os.path.join(out, "f"), i).astype(float); m = flesh(a); masks[i] = m; d = nd.distance_transform_edt(m); Q = proj(P * 1e3, p); tid, q = gl.ids_of(Q, T, UV, K); at = np.where((tid >= 0)[..., None], (P[T[np.maximum(tid, 0)]] * q[..., None]).sum(2), 9.0); c = proj(X * 1e3, p); u, v = c[:, 0], c[:, 1]; ok = (u > 2) & (u < a.shape[1] - 3) & (v > 2) & (v < a.shape[0] - 3); iu, iv = np.clip(u.round().astype(int), 0, a.shape[1] - 1), np.clip(v.round().astype(int), 0, a.shape[0] - 1)
        ok &= np.linalg.norm(at[iv, iu] - X, axis=1) < .005; nz = (proj((X - N * .001) * 1e3, p) - proj((X + N * .001) * 1e3, p))[:, 2] / 2; nz = nz / max(np.percentile(np.abs(nz), 99.5), 1e-6); w = ok * np.clip((nz - .3) / .7, 0, 1) ** 3 * np.clip((d[iv, iu] - 3) / 6, 0, 1); g = lt.gain(N, p, i, np.zeros(len(X), bool))
        c3 = np.stack([nd.map_coordinates(a[..., j], [v, u], order=1, mode="nearest") for j in range(3)], 1) / g; C += c3 * w[:, None]; W += w; shown[i] = at
    good = W > .25; col = C / np.maximum(W, 1e-6)[:, None]; from scipy.spatial import cKDTree
    side = X * [1, 1, 1]; r, j = cKDTree(side[good][::5]).query(side[~good], k=24); w = np.exp(-(r / .012) ** 2) + 1e-6; far = np.stack([(col[good][::5][j][..., q] * w).sum(1) / w.sum(1) for q in range(3)], 1); s = np.clip(W[~good] / .25, 0, 1)[:, None]; col[~good] = far * (1 - s) + col[~good] * s
    under = np.clip((-raw[:, 2] * np.sign((raw * N).sum(1)) - .55) / .25, 0, 1); hi = o["z"][1] - o["chin"] * np.clip(1 - np.abs(X[:, 0]) / .05, 0, 1); mix = np.clip((hi - X[:, 2]) / o["fade"], 0, 1); mix = (mix * mix * (3 - 2 * mix) * (1 - under))[:, None]; old = img[y, x, :3].copy(); img[y, x, :3] = (old * (1 - mix) + col * mix).clip(0, 255)
    on = np.zeros((n, n), bool); on[y, x] = True; ix = nd.distance_transform_edt(~on, return_distances=False, return_indices=True); al = np.zeros((n, n), bool); td0, _ = texels(GL(n, n, 1), UV[sk], n); q = (td0 < 0) & nd.binary_dilation(on, iterations=6); img[q, :3] = img[ix[0][q], ix[1][q], :3]
    Image.fromarray(img.round().astype("u1")).save(f); print("목의 화소 %d, 영상에서 바로 읽은 몫 %.0f%%, 바꾼 색의 중앙 %s → %s" % (len(X), 100 * good.mean(), np.median(old[mix[:, 0] > .9], 0).round().tolist(), np.median(col[mix[:, 0] > .9], 0).round().tolist()))
    # 목 옆의 판: 영상에서 살이나 옷인 자리를 투명하게
    hz = np.load(os.path.join(work, "hair.npz"), allow_pickle=True); tx = np.load(os.path.join(work, "tex.npz")); f = os.path.join(work, "hair.png"); img = np.asarray(Image.open(f).convert("RGBA")).copy(); n = img.shape[0]; td, bc = texels(GL(n, n, 1), tx["front.uv"], n); y, x = np.nonzero(td >= 0); X = (hz["front.v"][hz["front.t"][td[y, x]]] * bc[y, x][..., None]).sum(1); vote = np.zeros(len(X)); cnt = np.zeros(len(X))
    for i in F:
        yaw = abs(np.degrees(cam[i][0] - cam[0][0])); use = np.where(X[:, 0] > 0, yaw < 50, yaw < 25)
        if not use.any(): continue
        a = frame(os.path.join(out, "f"), i).astype(float); c = score.lab(np.stack([nd.gaussian_filter(a[..., q], 1.0) for q in range(3)], -1)); cloth = nd.binary_opening((c[..., 0] < 32) & (c[..., 1] > 15) & (c[..., 1] > c[..., 2] * .9), iterations=2); m = nd.gaussian_filter((nd.binary_dilation(masks[i], iterations=3) | nd.binary_dilation(cloth, iterations=2)).astype("f4"), 1); c = proj(X * 1e3, cam[i]); q = nd.map_coordinates(m, [c[:, 1], c[:, 0]], order=1, mode="nearest"); iu, iv = np.clip(c[:, 0].round().astype(int), 0, a.shape[1] - 1), np.clip(c[:, 1].round().astype(int), 0, a.shape[0] - 1); inside = (c[:, 1] < a.shape[0] - 2) & (np.linalg.norm(shown[i][iv, iu] - X, axis=1) < .006); vote += q * use * inside; cnt += use * inside
    s = np.where(cnt > 1, vote / np.maximum(cnt, 1), np.nan); k = np.isfinite(s); r, j = cKDTree(X[k][::3]).query(X[~k], k=6); s[~k] = s[k][::3][j].mean(1); s[(X[:, 2] > o["keep"])] = 0; r, j = cKDTree(X[s < .15]).query(X, k=12); c0 = img[y, x, :3][s < .15][j].astype(float); q = c0.mean(1); q *= np.minimum(1, o["dark"] / np.maximum(q.mean(1), 1))[:, None]; k = np.clip((s - .2) / .3, 0, 1)[:, None]; img[y, x, :3] = (img[y, x, :3] * (1 - k) + q * k).clip(0, 255)      # 살이 묻은 자리는 머리카락 밑의 그늘로 바꾸고, 머리카락에서 멀면 잘라 낸다
    A = np.full((n, n), 255.0); A[y, x] = np.where((s > .5) & (r[:, 0] > o["skirt"]), 0, 255); R = np.zeros((n, n), bool); R[y, x] = True; img[R, 3] = A[R]
    Image.fromarray(img).save(f); print("목 옆의 판에서 잘라 낸 몫 %.0f%%" % (100 * (s > .5).mean()))


if __name__ == "__main__":
    main()
