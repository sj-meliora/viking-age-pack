#!/usr/bin/env python3
"""영상이 비스듬히만 본 살(콧방울의 옆, 턱 밑, 목의 옆)에 남은 자국을 지운다.

실행: python3 pipeline/people/turn/mend.py <설정.json> <모형 폴더> <시험대 폴더>      (pinna.py 다음)

paint.py는 거의 옆으로 누운 면에도 장의 색을 비춘다. 그런 자리는 한 화소만 어긋나도 옆에 있는 것(머리카락, 배경, 콧방울의 그늘)의 색이 묻어서,
정면에서는 가는 흰 선으로, 아래에서는 얼룩으로 보인다. 어느 장에서도 똑바로 보이지 않은 자리와, 둘레의 살과 색이 동떨어진 자리를 찾아
가까이에 있는 잘 보인 살의 색으로 메운다. 잘 보인 자리의 살결은 건드리지 않는다. 영상을 다시 읽어서 칠하면 왼쪽과 오른쪽이 만나는
가운데에 경계가 생기므로, 이미 칠한 색에서만 가져온다.
"""
import sys

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from common import GL, cams, frame, matte, nd, os, proj, rot, signed
import conf
import score
from paint import texels

smooth = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a + 1e-9), 0, 1))


def near(X, b):
    q = np.c_[np.abs(X[:, 0]), X[:, 1:]]; return np.maximum(np.array(b["lo"]) - q, q - np.array(b["hi"])).max(1)


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["mend"]; P, T, UV, K, _ = score.load(cfg, work); cam = np.load(os.path.join(out, cams(out)))["P"]; gl = GL(); v0 = np.load(os.path.join(work, "body_t.npz"))["v0"] * 1e3
    f = os.path.join(work, "skin.png"); k = K == 0; st, su = T[k], UV[k]; img = np.asarray(Image.open(f).convert("RGBA")).copy(); n = img.shape[0]; td, bc = texels(GL(n, n, 1), su, n); y, x = np.nonzero(td >= 0); t = td[y, x]; w = bc[y, x][..., None]; X = (P[st[t]] * w).sum(1) * 1e3
    m, lo_, hi_, bare = np.zeros(len(X), "f4"), np.full(len(X), 99., "f4"), np.full(len(X), 100., "f4"), np.zeros(len(X), bool)
    for b in o["areas"]:
        e = 1 - smooth(near(X, b), 0, b["soft"]); q_ = e > m; m[q_], lo_[q_], hi_[q_] = e[q_], *b["off"]
        if "bare" in b: bare |= (near(X, b) < b["soft"]) & (X[:, 1] < b["bare"])      # 여기에는 머리카락이 나지 않는다
    for b in o.get("keep", []): m = np.minimum(m, smooth(near(X, b), 0, b["soft"]))
    q_ = m > 0; y, x, X, t, w, m, lo_, hi_, bare = (v[q_] for v in (y, x, X, t, w, m, lo_, hi_, bare)); N = (score.normals(P, T)[k][t] * w).sum(1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12; hair = (img[y, x, 3] > 200) & ~bare; u = np.where(X[:, 0] > 0, 1, -1)[:, None] * [1, 0, 0] + [0, 1, 1]; Y, M = X * u, N * u; best = np.zeros(len(X), "f4")
    for i in range(*o["frames"]):                            # 어느 장에서든 가장자리에서 떨어져 똑바로 보인 정도
        p = cam[i]; sd = signed(matte(frame(os.path.join(out, "f"), i))[2]); Q = proj(P * 1e3, p); tid, b = gl.ids_of(Q, T); z = np.where(tid >= 0, (Q[T[np.maximum(tid, 0)], 2] * b).sum(-1), 1e9); far = nd.distance_transform_edt(np.where(tid >= 0, K[np.maximum(tid, 0)] == 0, False)); z = nd.maximum_filter(z * (z < 1e8), 3)
        for A, B, back in ((X, N, o["behind"]), (Y, M, o["behind"] * 4)):      # 있는 그대로와, 왼쪽으로 뒤집은 자리. 얼굴은 좌우가 몇 mm 달라서 뒤집은 쪽은 깊이를 넉넉히 봐준다
            q = proj(A, p); s = lambda v, r=1: nd.map_coordinates(v, [q[:, 1] - .5, q[:, 0] - .5], order=r, mode="nearest"); ok = (q[:, 2] < s(z, 0) + back) & (s(sd) < -2) & (s(far.astype("f4")) > o["inside"]); best = np.maximum(best, np.where(ok, -(B @ rot(*p[:3]).T)[:, 1], 0))
    c = img[y, x, :3].astype("f4"); sure = smooth(best, *o["sure"]); inn = np.zeros(len(X), "f4")
    if "hole" in o:                                          # 콧구멍의 안쪽
        h = o["hole"]; X0 = (v0[np.minimum(st[t], len(v0) - 1)] * w).sum(1); line = v0[cfg["turn"]["nostril"]["deep"]["line"]]; pts = np.concatenate([np.linspace(a, b, 20) for a, b in zip(line[:-1], line[1:])]); d = cKDTree(np.concatenate([pts, pts * [-1, 1, 1]])).query(X0)[0]; inn = 1 - smooth(d, h["radius"] - h["soft"], h["radius"] + h["soft"])
    L_ = c.mean(1); tone = (c[:, 0] - c[:, 1]) / np.maximum(c[:, 1] - c[:, 2], 4); wrong = bare & ((tone < o["tone"][0]) | (L_ < o["tone"][1] * np.median(L_[bare]))) if bare.any() else np.zeros(len(X), bool)      # 살의 색조가 아닌 것(머리카락, 배경)
    good = (sure > .8) & ~hair & (inn < .02) & ~wrong
    for _ in range(2):                                       # 둘레의 살의 가운데값에서 먼 색은 잘못 묻은 색이다
        g = np.flatnonzero(good); g = g[:: max(1, len(g) // 60000)]; dd, ii = cKDTree(X[g]).query(X, k=48, distance_upper_bound=o["round"]); ok = np.isfinite(dd); C = np.where(ok[..., None], c[g][np.minimum(ii, len(g) - 1)], np.nan); few = ok.sum(1) < 6; med = np.zeros_like(c); med[~few] = np.nanmedian(C[~few], 1); off = np.where(few, 0, np.linalg.norm(c - med, axis=1)); good &= off < hi_
    g = np.flatnonzero(good); g = g[:: max(1, len(g) // 120000)]; e = np.maximum(np.maximum(1 - sure, smooth(off, lo_, hi_)), wrong) * m; e = np.where(hair, 0, e); r_ = np.flatnonzero(e > .01); dd, ii = cKDTree(X[g]).query(X[r_], k=80); r = np.exp(-(dd / (dd[:, :1] + o["spread"])) ** 2); r /= r.sum(1, keepdims=True); new = c.copy(); new[r_] = (c[g][ii] * r[..., None]).sum(1); down = np.clip(-N[:, 2], 0, 1) * np.clip(1 - sure, 0, 1); new *= (1 - o["shade"] * down)[:, None]
    grain = np.random.default_rng(3).normal(0, 1, (n, n)).astype("f4"); grain = nd.gaussian_filter(grain, 1.2); grain /= grain.std(); new += grain[y, x][:, None] * o["grain"]; c = c * (1 - e[:, None]) + new * e[:, None]
    if "hole" in o: c = c * (1 - inn[:, None]) + np.array(o["hole"]["color"]) * inn[:, None]
    img[y, x, :3] = c.clip(0, 255); dist, ij = nd.distance_transform_edt(td < 0, return_indices=True); edge = (dist > 0) & (dist < 7); img[edge, :3] = img[ij[0][edge], ij[1][edge], :3]; Image.fromarray(img).save(f); print("자국을 지운 화소 %d (%.1f%%), 똑바로 보인 몫 %.2f" % ((e > .5).sum(), (e > .5).mean() * 100, good.mean()))


if __name__ == "__main__":
    main()
