#!/usr/bin/env python3
"""콧구멍의 안쪽을 깊이에 따라 어둡게 칠하고, 코 밑과 콧방울 옆에 남은 가는 자국을 지운다.

실행: python3 pipeline/people/turn/hollow.py <설정.json> <모형 폴더>      (throat.py 다음, 한 번만)
      --only=pit: 콧구멍의 안쪽만 다시 칠한다. 코를 옮기고 콧구멍 둘레를 사진에서 칠한 뒤(lids.py 다음)에 쓴다. 값은 turn.hollow.again

영상은 눈높이에서만 돌아서 콧구멍의 안쪽 벽이 거의 보이지 않는다. 그 벽에 바깥의 살색이 묻으면, 조금 아래에서 볼 때 어두운 구멍 대신 살색의 구멍과
잿빛 테두리가 보여서 고리를 단 것처럼 보였다. 화소마다 둘레의 살에 얼마나 가려졌는지 재서(가까운 거리의 반직선), 많이 가려진 곳일수록 어둡게 칠한다.
설정: turn.hollow = lower(콧방울의 가장자리를 더 내리는 양, turn.nostril.rim의 배율), lo, hi(고칠 자리, |x|, y, z mm), reach(가리는 것을 찾는 거리, mm), core(콧구멍의 천장으로 보는 가려진 몫), near(천장에서 이만큼까지만 칠한다, mm), dark([가려진 몫의 시작, 끝]), color(가장 깊은 곳의 색),
blur(가려진 몫을 고르게 하는 거리, mm), wing([콧방울 쪽으로 옅어지기 시작하는 |x|, 끝, 남는 몫]), rim(가장자리의 붉은 기를 섞는 양과 색), trace(자국: 둘레의 가운데값과 다른 정도의 [시작, 끝]), round(둘레의 거리, mm),
lips(입술: 건드리지 않는다), even(둘레의 살빛에서 벗어나도 되는 양: 어두운 쪽, 밝은 쪽, 색조, round는 둘레의 거리),
spots(얼굴의 다른 자리: lo, hi, soft와 even의 값. above와 red는 둘레의 살로 보는 가장 낮은 밝기와 붉은 정도, shade는 그늘지게 낮추는 밝기),
corner(눈머리에 흰자가 묻은 살: 자리, ball(눈알에서 이만큼 안쪽만, mm), round, pale(색조가 이만큼 옅으면 흰자), light(가장 밝은 밝기)),
lining(흘러내린 머리의 안쪽 면: rows(바깥 면에서 결을 가져올 높이의 몫 [위, 아래]), light(밝기), tint, gain(결의 세기). 한 가지 색이면 귀 뒤에서 밋밋한 세모로 보인다),
patch(목 옆의 머리 판에서 귀와 턱에 가려 영상에 보이지 않은 윗단: line(판의 [길이 쪽, 폭 쪽] 몫으로 적은 경계. 이보다 목 쪽을 다시 칠한다), from(결을 가져올 길이 쪽의 몫 [처음, 끝]), light([경계, 목 쪽 끝]의 밝기), tint, side([왼쪽, 오른쪽] 판의 밝기를 곱하는 몫), soft(경계를 섞는 화소))
"""
import sys
import warnings

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
from skimage.color import lab2rgb, rgb2lab

from common import GL, nd, os
import conf
import nose
import score
from mend import near, smooth
from paint import texels


def hidden(X, N, A, reach, rays=128):
    """점마다, 법선 쪽 반구에서 reach 안에 삼각형 A에 가려지는 몫(코사인 무게)."""
    i = np.arange(rays) + .5; r = np.sqrt(i / rays); a = np.pi * (1 + 5 ** .5) * i; d = np.stack([r * np.cos(a), r * np.sin(a), np.sqrt(1 - r * r)], 1); e = np.where(np.abs(N[:, 2:]) < .9, [0, 0, 1.], [1., 0, 0]); u = np.cross(e, N); u /= np.linalg.norm(u, axis=1)[:, None]; v = np.cross(N, u)
    p0, e1, e2 = A[:, 0], A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]; out = np.zeros(len(X), "f4")
    for s in range(0, len(X), 400):
        O = X[s:s + 400] + N[s:s + 400] * .06; D = d[:, 0, None, None] * u[s:s + 400] + d[:, 1, None, None] * v[s:s + 400] + d[:, 2, None, None] * N[s:s + 400]      # 반직선 × 점 × 3
        h = np.zeros(D.shape[:2], bool)
        for k in range(rays):
            P = np.cross(D[k][:, None], e2[None]); det = (P * e1).sum(-1); inv = 1 / np.where(np.abs(det) < 1e-9, 1e-9, det); q = O[:, None] - p0; a_ = (q * P).sum(-1) * inv; Q = np.cross(q, e1[None]); b_ = (D[k][:, None] * Q).sum(-1) * inv; t = (e2 * Q).sum(-1) * inv; h[k] = ((a_ >= 0) & (b_ >= 0) & (a_ + b_ <= 1) & (t > .02) & (t < reach)).any(1)
        out[s:s + 400] = h.mean(0)
    return out


def even(X, c, v, good, w):
    """둘레의 넓은 살빛에서 벗어난 밝기와 색조를 범위 안으로 맞춘다: 콧방울 옆의 밝은 줄, 코 밑의 잿빛 자국, 귀 앞의 흰 줄, 귀 뒤의 머리카락 자국."""
    q = rgb2lab(c[None] / 255)[0]; g = np.flatnonzero(good & (q[:, 0] > v.get("above", 0)) & (q[:, 1] > v.get("red", -99))); g = g[:: max(1, len(g) // 8000)]; dd, ii = cKDTree(X[g]).query(X, k=min(500, len(g)), distance_upper_bound=v["round"]); ok = np.isfinite(dd); C = np.where(ok[..., None], q[g][np.minimum(ii, len(g) - 1)], np.nan)
    with warnings.catch_warnings(): warnings.simplefilter("ignore"); M = np.nanmedian(C, 1)
    M = np.where(np.isfinite(M), M, q); M[:, 0] -= v.get("shade", 0); new = q.copy(); new[:, 0] = np.clip(q[:, 0], M[:, 0] - v["dark"], M[:, 0] + v["light"]); new[:, 1:] = M[:, 1:] + np.clip(q[:, 1:] - M[:, 1:], -v["tint"], v["tint"]); return (lab2rgb((q + (new - q) * w[:, None])[None])[0] * 255).astype("f4")


def lining(v, work):
    """흘러내린 머리의 안쪽 면에 바깥 면의 결을 그늘지게 넣는다."""
    hz, tz = np.load(os.path.join(work, "hair.npz")), np.load(os.path.join(work, "tex.npz")); fh = os.path.join(work, "hair.png"); im = np.asarray(Image.open(fh).convert("RGBA")).copy(); n = im.shape[0]; inn = hz["fall.inner"][hz["fall.t"]].min(1) > .5; uv = tz["fall.uv"] * n; box = lambda k: (*np.floor(uv[k].reshape(-1, 2).min(0)).astype(int), *np.ceil(uv[k].reshape(-1, 2).max(0)).astype(int)); x0, y0, x1, y1 = box(~inn); a, b = [int(y0 + (y1 - y0) * r) for r in v["rows"]]; X0, Y0, X1, Y1 = box(inn)
    q = np.asarray(Image.fromarray(im[a:b, x0:x1, :3]).resize((X1 - X0, Y1 - Y0), Image.LANCZOS)).astype("f4").mean(-1); g = (q + 6) / (nd.gaussian_filter(q, 10) + 6); g = np.clip(1 + (g - 1) * v["gain"], .45, 1.7); im[Y0:Y1, X0:X1, :3] = (g[..., None] * v["light"] * np.array(v["tint"])).clip(0, 255); Image.fromarray(im).save(fh); print("안쪽 면: 결의 세기 %.2f" % g.std())


def patch(v, work, X):
    """영상에 보이지 않은 자리를 같은 판의 아래쪽 머리카락 결로 잇는다. 결은 길이 쪽으로 뒤집어 이어서 끊기지 않게 하고, 밝기는 light를 따른다."""
    hz, tz = np.load(os.path.join(work, "hair.npz")), np.load(os.path.join(work, "tex.npz")); fh = os.path.join(work, "hair.png"); im = np.asarray(Image.open(fh).convert("RGBA")).copy(); n = im.shape[0]; uv = tz["front.uv"] * n; ln = np.array(v["line"], float); half = len(uv) // 2; ref = None
    for side in range(2):
        q = uv[side * half:(side + 1) * half].reshape(-1, 2); (x0, y0), (x1, y1) = np.floor(q.min(0)).astype(int), np.ceil(q.max(0)).astype(int); W, H = x1 - x0, y1 - y0; y, x = np.mgrid[y0:y1, x0:x1]; s, c = (x + .5 - x0) / W, (y + .5 - y0) / H; cur = np.interp(s, ln[:, 0], ln[:, 1]); A = im[y0:y1, x0:x1, :3].astype("f4")
        if ref is None: ref = A.copy()                                   # 두 판 모두 밝게 찍힌 왼쪽 판의 결을 쓴다
        a, b = v["from"]; t = np.abs(a - s) % (2 * (b - a)); t = a + np.where(t > b - a, 2 * (b - a) - t, t); t = np.where(s > a, np.clip(s, a, b), t); lo = np.interp(t, ln[:, 0], ln[:, 1]) + .06; cc = lo + (1 - .04 - lo) * c
        low = np.stack([nd.gaussian_filter(ref[..., k], 9) for k in range(3)], -1); hi = (ref.mean(-1) + 6) / (low.mean(-1) + 6); g = nd.map_coordinates(hi, [cc * H - .5, t * W - .5], order=1, mode="nearest"); d = np.clip(c / np.maximum(cur, 1e-3), 0, 1); m = (v["light"][1] + (v["light"][0] - v["light"][1]) * d) * g; C = m[..., None] * np.array(v["tint"]) * v["side"][side]
        w = 1 - smooth((c - cur) * H, -v["soft"], v["soft"]); im[y0:y1, x0:x1, :3] = (A + (C - A) * w[..., None]).clip(0, 255); print("이은 결: 판 %d의 %.0f%%" % (side, 100 * w.mean()))
    Image.fromarray(im).save(fh)


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o = cfg["turn"]["hollow"]; pit_only = "--only=pit" in sys.argv; o = {**{k_: v for k_, v in o.items() if k_ not in ("lower", "even", "spots", "corner", "patch", "lining")}, **o["again"]} if pit_only else o; nose.move(cfg, work, o.get("lower", 0)) if o.get("lower") else None; P, T, UV, K, _ = score.load(cfg, work); f = os.path.join(work, "skin.png"); img = np.asarray(Image.open(f).convert("RGBA")).copy(); n = img.shape[0]; k = K == 0; st, su = T[k], UV[k]
    td, bc = texels(GL(n, n, 1), su, n); y, x = np.nonzero(td >= 0); t = td[y, x]; w = bc[y, x][..., None]; X = (P[st[t]] * w).sum(1) * 1e3; d = near(X, o); m = 1 - smooth(d, -o["soft"], 0); q_ = m > 0; y, x, t, w, X, m = (v[q_] for v in (y, x, t, w, X, m)); N = (score.normals(P, T)[k][t] * w).sum(1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12
    A = P[st] * 1e3; A = A[(near(A.mean(1), o) < o["reach"])]; j = np.unique(np.c_[y // 2, x // 2], axis=0, return_index=True)[1]; occ = hidden(X[j], N[j], A, o["reach"]); dd, ii = cKDTree(np.c_[X[j], N[j] * 1.5]).query(np.c_[X, N * 1.5], k=6); r = np.exp(-(dd / (dd[:, :1] + .15)) ** 2); occ = (occ[ii] * r).sum(1) / r.sum(1)      # 두 화소마다 재고 사이를 잇는다
    pit = 1 - smooth(cKDTree(X[occ > o["core"]]).query(X)[0], o["near"] * .5, o["near"]); occ = np.maximum(occ, .3 * (occ > .2)) * pit      # 콧구멍의 천장 둘레에서만. 콧방울의 골도 조금은 가려진다
    dd, ii = cKDTree(X).query(X, k=80); r = np.exp(-(dd / o["blur"]) ** 2) * (np.einsum("ijk,ik->ij", N[ii], N) > -.2); occ = (occ[ii] * r).sum(1) / r.sum(1); wing = 1 - (1 - o["wing"][2]) * smooth(np.abs(X[:, 0]), *o["wing"][:2])
    c = img[y, x, :3].astype("f4"); open_ = occ < o["dark"][0] * .6; g = np.flatnonzero(open_); g = g[:: max(1, len(g) // 60000)]; tr = cKDTree(np.c_[X[g], N[g] * 2]); dd, ii = tr.query(np.c_[X, N * 2], k=64, distance_upper_bound=o["round"]); ok = np.isfinite(dd); C = np.where(ok[..., None], c[g][np.minimum(ii, len(g) - 1)], np.nan); few = ok.sum(1) < 8; med = c.copy(); med[~few] = np.nanmedian(C[~few], 1); off = np.linalg.norm(c - med, axis=1); keep = smooth(near(X, o["lips"]), 0, 2) if "lips" in o else 1
    e = (smooth(off, *o["trace"]) * m * keep)[:, None] * (0 if pit_only else 1); c = c * (1 - e) + med * e
    if "even" in o: c = even(X, c, o["even"], (occ < .05) & (near(X, o["lips"]) > 0), m * keep * (1 - smooth(occ, .02, .12)))
    if "front" in o:                                         # 정면에서 보이는 곳은 사진에서 칠했으므로 조금만 어둡게 한다
        h = 1000; q = lambda V: np.stack([h / 2 + 14 * V[:, 0], h / 2 - 14 * (V[:, 2] - 1505), V[:, 1]], 1); gl = GL(h, h, 1); Q = q(P * 1e3); a, b_ = gl.ids_of(Q, st); z = nd.maximum_filter(np.where(a >= 0, (Q[st[np.maximum(a, 0)]][..., 2] * b_).sum(-1), 1e9), 3); g = q(X); see = (g[:, 2] < z[g[:, 1].astype(int).clip(0, h - 1), g[:, 0].astype(int).clip(0, h - 1)] + .4) & (N[:, 1] < -.05)
        dd, ii = cKDTree(X).query(X, k=60); r = np.exp(-(dd / .5) ** 2) * (np.einsum("ijk,ik->ij", N[ii], N) > 0); m = m * (1 - (1 - o["front"]) * (see[ii] * r).sum(1) / r.sum(1))
    s = (smooth(occ, *o["dark"]) * m * wing)[:, None]; r = (smooth(occ, o["dark"][0] - .1, o["dark"][0] + .06) * m)[:, None] * (0 if pit_only else o["rim"][0]); c = c * (1 - r) + c * np.array(o["rim"][1]) * r; c = c * (1 - s) + np.array(o["color"]) * s
    img[y, x, :3] = c.clip(0, 255)
    y, x = np.nonzero(td >= 0); t = td[y, x]; w = bc[y, x][..., None]; X = (P[st[t]] * w).sum(1) * 1e3
    for v in o.get("spots", []):
        d = near(X, v); q_ = d < v["soft"]; r = np.flatnonzero(q_); new = even(X[r], img[y[r], x[r], :3].astype("f4"), v, img[y[r], x[r], 3] <= 200, 1 - smooth(d[r], 0, v["soft"])); print("%s: 화소 %d, 바뀐 양의 중앙 %.1f" % (v["name"], len(r), np.median(np.abs(new - img[y[r], x[r], :3]).max(1)))); img[y[r], x[r], :3] = new.clip(0, 255)
    if "corner" in o:                                        # 눈머리의 흰자가 묻은 살: 반짝임과 속눈썹 자국을 없애고 흰자의 색으로 고르게
        v = o["corner"]; ball = np.concatenate([P[T[K >= 2]].mean(1), P[T[K >= 2]].reshape(-1, 3)]); r = np.flatnonzero(near(X, v) < 0); r = r[cKDTree(ball * 1e3).query(X[r])[0] < v["ball"]]; c = img[y[r], x[r], :3].astype("f4"); q = rgb2lab(c[None] / 255)[0]; dd, ii = cKDTree(X[r]).query(X[r], k=60, distance_upper_bound=v["round"]); ok = np.isfinite(dd); C = np.where(ok[..., None], q[np.minimum(ii, len(r) - 1)], np.nan); M = np.nanmedian(C, 1); h = 1 - smooth(np.hypot(M[:, 1], M[:, 2]), *v["pale"]); M[:, 0] = np.minimum(M[:, 0], v["light"]); img[y[r], x[r], :3] = (c + ((lab2rgb(M[None])[0] * 255) - c) * h[:, None]).clip(0, 255); print("눈머리: 화소 %d, 흰자로 본 몫 %.2f" % (len(r), (h > .5).mean()))
    dist, ij = nd.distance_transform_edt(td < 0, return_indices=True); edge = (dist > 0) & (dist < 7); img[edge, :3] = img[ij[0][edge], ij[1][edge], :3]; Image.fromarray(img).save(f)
    if "patch" in o: patch(o["patch"], work, X)
    if "lining" in o: lining(o["lining"], work)
    print("고친 자리의 화소 %d, 어둡게 칠한 몫 %.1f%%, 자국 %.1f%%, 가려진 몫 %s" % (len(X), (s > .5).mean() * 100, (e > .5).mean() * 100, np.percentile(occ, [5, 25, 50, 75, 90, 97]).round(2).tolist()))


if __name__ == "__main__":
    main()
