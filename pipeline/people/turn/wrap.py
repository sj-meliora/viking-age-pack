#!/usr/bin/env python3
"""흘러내린 긴 머리의 겉을 도는 영상과 옷 입은 옆모습, 뒷모습의 그림에서 이어 칠한다. 묶지 않은 긴 머리의 인물에만 쓴다.

실행: python3 pipeline/people/turn/wrap.py <설정.json> <모형 폴더> <영상 폴더>      (back.py 다음)

영상은 어깨 위만, 그것도 정면에서 옆까지만 보여 준다. 그 밖은 back.py가 뒷모습 한 장을 옆으로 감아서 칠했는데, 비스듬한 곳의 가닥이 눌려
넓적한 얼룩이 되었다. 여기서는 겉면의 점마다 그곳을 가장 똑바로 본 그림을 고른다. 두 그림의 가닥을 반씩 섞으면 흐려지므로 고르는 폭은 좁게 둔다.
1. 줄마다 그림과 모형의 머리카락의 끝을 맞춘다(옆모습은 뒤쪽 끝, 뒷모습은 양 끝). 머리카락이 아닌 화소는 둘레의 가닥으로 메운다.
2. 그림의 색은 영상과 함께 보이는 곳의 가운데 값에 맞춘다. 뒷모습은 옆모습과 함께 보이는 곳에서 맞춘다.
3. 안쪽 면은 겉의 색을 어둡게 해서 쓴다.
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import GL, ROOT, cams  # noqa: E402
import back as BK  # noqa: E402
import conf  # noqa: E402
import raster as R  # noqa: E402
from paint import REG, fill, texels  # noqa: E402

W, H = BK.IM
smooth = BK.smooth


def picture(cfg, view, o):
    """그림에서 머리카락만 남기고 나머지는 둘레의 가닥으로 메운다: (색, 머리카락인 곳)."""
    a = np.asarray(Image.open(os.path.join(ROOT, cfg["cloth"]["images"][view])).convert("RGB"), "f4"); f = nd.gaussian_filter(a, (1.2, 1.2, 0)); d1, d2 = f[..., 0] - f[..., 1], f[..., 1] - f[..., 2]
    m = (d2 > o["yellow"]) & (d1 < d2 * 1.6 + 6) & (f.max(-1) < 250); s = R.SPAN * H / cfg["height"]; z = cfg["height"] - (np.arange(H) - R.TOP * H) / s; m[(z < o["z"][0]) | (z > o["z"][1])] = False
    if view == "left": fr = np.array(o["front"], float); m[np.arange(W)[None] < W / 2 + (np.interp(z, fr[::-1, 0], fr[::-1, 1]) * s)[:, None]] = False      # 땋은 머리와 귀의 뒤만
    m = nd.binary_opening(m, iterations=1); l, n = nd.label(nd.binary_dilation(m, iterations=2)); m = nd.binary_fill_holes(nd.binary_closing(m & (l == 1 + np.argmax(np.bincount(l.ravel())[1:])), iterations=4)); g = nd.binary_erosion(m, iterations=2); y, x = np.where(m); b = np.s_[y.min() - 8:y.max() + 40, x.min() - 40:x.max() + 40]; c = a.copy(); c[b] = fill(a[b], g[b], 6)
    return c, m


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["wrap"]; h = cfg["height"]; J = conf.joined(cfg); s = R.SPAN * H / h
    hz = np.load(os.path.join(work, "hair.npz")); tx = np.load(os.path.join(work, "tex.npz")); hair = np.asarray(Image.open(os.path.join(work, "hair.png")).convert("RGBA")).copy(); S = hair.shape[0]
    v, t = hz["fall.v"].astype(float), hz["fall.t"]; inn = hz["fall.inner"][t].min(1) > .5; N = R.vnormals(v, t[~inn]); N = np.where(np.isfinite(N), N, 0); uv = tx["fall.uv"]
    ti, w = texels(GL(S, S, 1), uv[~inn], S); y, x = np.nonzero(ti >= 0); k = t[~inn][ti[y, x]]; b = w[y, x][..., None]; p, n = (v[k] * b).sum(1), (N[k] * b).sum(1); n /= np.linalg.norm(n, axis=1)[:, None] + 1e-9; q = J(p); jv = J(v)
    P, TT = v, t[~inn]; cam = np.load(os.path.join(out, cams(out)))["P"][::15]; see = BK.watched(p, n, P, TT, cam); old = hair[y, x, :3].astype("f4")
    # 줄마다의 끝
    zz = np.arange(o["z"][0], o["z"][1], .004); edge = lambda f: nd.gaussian_filter1d(np.array([f(z) for z in zz]), 2, mode="nearest"); row = lambda z: int(R.TOP * H + (h - z) * s); near = lambda z: jv[np.abs(jv[:, 2] - z) < .008]
    C = {}
    def back_edge(m, z): r = np.flatnonzero(m[row(z)]); return (r[-1] - W / 2) / s if len(r) > 6 else np.nan
    def half(m, z): r = np.flatnonzero(m[row(z)]); return (r[-1] - r[0]) / 2 / s if len(r) > 6 else np.nan
    def solid(e): e = np.array(e, float); i = np.arange(len(e)); g = np.isfinite(e); return np.interp(i, i[g], e[g])
    a, m = picture(cfg, "left", o); eb = nd.gaussian_filter1d(solid([back_edge(m, z) for z in zz]), 3); mb = nd.gaussian_filter1d(solid([near(z)[:, 1].max() if len(near(z)) else np.nan for z in zz]), 3); jb = J(hz["braid_l.v"]); side = np.abs(n[:, 0]) > .6; qs = q[side][::11]
    def front(z):                                            # 모형에서 흘러내린 머리가 보이기 시작하는 자리: 땋은 머리의 뒤, 그 아래에서는 머리카락의 앞 끝
        r = jb[np.abs(jb[:, 2] - z) < .006]; e = qs[np.abs(qs[:, 2] - z) < .006]; return max(r[:, 1].max() if len(r) else -9, np.percentile(e[:, 1], 2) if len(e) > 9 else -9) if len(r) or len(e) > 9 else np.nan
    mf = nd.gaussian_filter1d(solid([front(z) for z in zz]), 3); fr = np.array(o["front"], float); pf = np.interp(zz, fr[::-1, 0], fr[::-1, 1]) + .003; ip = lambda e: np.interp(q[:, 2], zz, e)
    yy = ip(pf) + np.clip((q[:, 1] - ip(mf)) / np.maximum(ip(mb) - ip(mf), .02), 0, 1) * (ip(eb) - o["inset"] - ip(pf))
    take = lambda a, u: np.stack([nd.map_coordinates(a[..., i], [R.TOP * H + (h - q[:, 2]) * s, W / 2 + u * s], order=1, mode="nearest") for i in range(3)], 1); C["left"] = take(a, yy)
    a, m = picture(cfg, "back", o); eb = nd.gaussian_filter1d(solid([half(m, z) for z in zz]), 3); mb = nd.gaussian_filter1d(solid([np.abs(near(z)[:, 0]).max() if len(near(z)) else np.nan for z in zz]), 3); C["back"] = take(a, -q[:, 0] * np.interp(q[:, 2], zz, eb / mb) * o["squeeze"])
    f = {"left": np.abs(n[:, 0]), "back": np.maximum(n[:, 1], 0), "video": see * o["trust"]}
    # 색 맞추기
    med = lambda c, k: np.median(c[k], 0) + 1; g1 = (see > .55) & (f["left"] > .5); g = med(old, g1) / med(C["left"], g1); C["left"] *= g; zr = (q[:, 2] > o["level"][0]) & (q[:, 2] < o["level"][1]); g2 = (f["back"] > .75) & zr; gb = med(C["left"], (f["left"] > .75) & zr) / med(C["back"], g2); C["back"] *= gb; print("곱한 값: 옆모습", g.round(2).tolist(), "뒷모습", gb.round(2).tolist(), "화소", int(g1.sum()), int(g2.sum())); C["video"] = old
    K = np.stack([f[i] ** o["pick"] for i in ("left", "back", "video")], 1); K /= K.sum(1, keepdims=True) + 1e-12; K = np.stack([BK.soft(y, x, K[:, i], S, o["soft"]) for i in range(3)], 1); K /= K.sum(1, keepdims=True); c = sum(C[i] * K[:, j:j + 1] for j, i in enumerate(("left", "back", "video"))); print("고른 몫: 옆 %.2f 뒤 %.2f 영상 %.2f" % tuple(K.mean(0)))
    hair[y, x, :3] = c.clip(0, 255); done = np.zeros((S, S), bool); done[y, x] = True; a_, b_, w_, h_ = (i * S // 1024 for i in REG["fall"]); r = np.s_[b_:b_ + h_, a_:a_ + w_]; hair[r][..., :3] = fill(hair[r][..., :3], done[r], 8)
    if inn.any():                                            # 안쪽 면: 같은 자리의 겉의 색을 어둡게
        ti, w = texels(GL(S, S, 1), uv[inn], S); y2, x2 = np.nonzero(ti >= 0); k = t[inn][ti[y2, x2]]; p2 = (v[k] * w[y2, x2][..., None]).sum(1); from scipy.spatial import cKDTree
        i = cKDTree(p[::23]).query(p2, workers=4)[1]; hair[y2, x2, :3] = (c[::23][i] * o["deep"]).clip(0, 255)
    Image.fromarray(hair).save(os.path.join(work, "hair.png"))


if __name__ == "__main__":
    main()
