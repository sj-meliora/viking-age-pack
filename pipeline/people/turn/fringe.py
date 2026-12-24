#!/usr/bin/env python3
"""정면에서 본 옆머리의 바깥 윤곽에, 영상에서 뜬 물결과 잔머리의 판을 덧댄다.

실행: python3 pipeline/people/turn/fringe.py <설정.json> <옷 입힌 폴더> <시험대 폴더>   (stand.py 뒤, cloth.py 앞. stand.py를 돌릴 때마다 한 번)

흘러내린 머리의 겉면은 매끈한 판이고, 그 위의 가는 다발(strands.py)은 옆에서 찍힌 색을 쓴다. 정면에서 보면 바깥 윤곽이 곧고 색이 다른 띠가 둘러졌다.
영상의 정면 한 장에서 윤곽 둘레의 색과 투명도를 떼어, 윤곽을 따라 세운 얇은 판에 붙인다. 배경의 색을 알고 있으므로 가는 머리카락 하나까지 투명도로 나뉜다.
판이 윤곽을 정하도록, 영상의 윤곽보다 바깥으로 나온 모형의 머리카락은 그 안쪽으로 들인다.
텍스처의 자리는 흘러내린 머리의 안쪽 면(한 가지 색)이 쓰던 곳을 줄여서 낸다.
설정: turn.fringe = frame(장), z(윗끝과 아랫끝, m, 영상의 크기), rows/cols(격자), inside/outside(윤곽에서 안쪽과 바깥쪽의 폭, m), lift(앞으로 띄우는 거리, m), sink(윗단을 뒤로 넣는 거리, m), braid(이 높이부터 모형의 윤곽을 넘지 않는다, m), slope(바깥으로 갈수록 뒤로 눕는 각, 도), gain(투명도를 키우는 배수), behind(모형의 머리카락을 영상의 윤곽보다 안에 두는 거리, m), reach(안으로 들일 때 함께 옮기는 폭, m), ear(귀의 높이에서 판의 안쪽을 좁힌다: 좁은 곳의 아래끝, 다 넓어지는 높이, 좁힌 폭, m)
"""
import os
import sys

import numpy as np
from PIL import Image

from common import GL, cams, frame, nd, proj
import conf
import light
from paint import texels

INNER = (0.754, 0.103)      # 흘러내린 머리의 안쪽 면이 쓰는 자리(u는 이보다 크고 v는 이보다 작다). export.py의 shade와 같다


def cutout(a, dress=26, reach=36):
    """머리카락의 몫(투명도)과, 배경을 걷어 낸 색. 배경은 자리에 따라 천천히 달라지므로, 배경인 화소에 이차식을 맞춰 빼낸다."""
    from score import lab
    h, w = a.shape[:2]; c = lab(a); y, x = np.mgrid[:h, :w]; X = np.stack([np.ones(h * w), *(lambda p, q: (p, q, p * p, p * q, q * q))(x.ravel() / w - .5, y.ravel() / h - .5)], 1); flat = np.abs(a - nd.uniform_filter(a, (9, 9, 0))).max(-1); ok = (np.abs(a[..., 0] - a[..., 2]) < 26) & (flat < 5); ok[int(h * .75):, int(w * .8):] = False; bg = None
    for tol in (30, 14, 9):
        k = ok if bg is None else ok & (np.abs(a - bg).max(-1) < tol); l, n = nd.label(k); big = np.bincount(l.ravel()); big[0] = 0; k = big[l] > 4000; j = np.flatnonzero(k.ravel())[::7]; bg = (X @ np.linalg.lstsq(X[j], a.reshape(-1, 3)[j], rcond=None)[0]).reshape(h, w, 3)
    cloth = nd.binary_dilation(nd.binary_opening((c[..., 0] < dress) & (c[..., 1] > 14), iterations=2), iterations=3); dif = np.abs(a - bg).max(-1); core = nd.binary_erosion((dif > 40) & (a[..., 0] - a[..., 2] > 28) & ~cloth, iterations=1); dist, ix = nd.distance_transform_edt(~core, return_indices=True)
    F, sw = 0, 0; pure = nd.binary_erosion(core, iterations=3)      # 가장자리의 화소에는 배경의 잿빛이 섞여 있다
    for q, k in ((1.5, 1), (4, .1), (10, .01), (24, .001)):      # 머리카락의 색을 바깥으로 부드럽게 번지게 한다. 가장 가까운 화소의 색을 쓰면 직선으로 끊긴다
        w_ = nd.gaussian_filter(pure.astype("f4"), q); F = F + k * np.stack([nd.gaussian_filter(np.where(pure, a[..., j], 0), q) for j in range(3)], -1); sw = sw + k * w_
    F = F / (sw + 1e-7)[..., None]; al = np.where(core, 1, ((a - bg) * (F - bg)).sum(-1) / np.maximum(((F - bg) ** 2).sum(-1), 900)).clip(0, 1); warm = (a[..., 0] - a[..., 2]) - (bg[..., 0] - bg[..., 2]); al = np.maximum(np.minimum(al, np.clip(np.maximum(warm / 22, dif / 32), 0, 1)), np.clip((nd.gaussian_filter(dif, .7) - 9) / 20, 0, 1)) * np.clip((reach - dist) / 8, 0, 1); al = np.where(dif < 5, 0, al)      # 밝은 머리카락의 색은 배경의 색과 가까우므로, 배경보다 붉은 정도로 한 번 더 가른다
    l, n = nd.label(al < .5); small = np.bincount(l.ravel()) < 40; small[0] = False; al = np.where(small[l] & ~cloth, 1, al); k = np.clip(np.minimum((al - .45) / .5, warm / np.maximum((F[..., 0] - F[..., 2]) - (bg[..., 0] - bg[..., 2]), 20) * 1.6 - .4), 0, 1)[..., None]; g = a - F; g = g - np.stack([nd.gaussian_filter(g[..., j], 4) for j in range(3)], -1); col = (F + g.mean(-1, keepdims=True) * (1 - k) + (a - F) * k).clip(0, 255);      # 배경과 섞인 자리는 번진 색에 가닥의 밝기만 얹는다
    al[cloth] = 0; return al, col


def edge(al, y, s, x0):
    """그 줄에서 머리카락이 끝나는 자리(x). s: 바깥쪽의 방향."""
    r = al[int(round(y))]; k = np.arange(len(r)); q = nd.uniform_filter1d((r > .5).astype("f4"), 5) > .5; q &= (k - x0) * s > 0; lab_, n = nd.label(q); i = lab_[int(np.clip(x0 + 12 * s, 0, len(r) - 1))]; j = k[(lab_ == i) if i else q]; return (j.max() if s > 0 else j.min()) if len(j) else np.nan


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["fringe"]; J = cfg["join"]; hz = dict(np.load(os.path.join(work, "hair.npz"), allow_pickle=True)); tx = dict(np.load(os.path.join(work, "tex.npz"))); f = os.path.join(work, "hair.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); n = img.shape[0]
    if "fringe.v" in hz: sys.exit("이미 판을 붙였다. stand.py부터 다시 돌린다")
    f0, t0 = np.array([0] + J["from"]), np.array([0] + J["to"]); up = lambda P: (P - t0) / J["scale"] + f0; down = lambda P: (P - f0) * J["scale"] + t0; i = o["frame"]; p = np.load(os.path.join(out, cams(out)))["P"][i]; a = frame(os.path.join(out, "f"), i).astype(float); al, col = cutout(a)
    # 텍스처: 안쪽 면의 자리를 줄여 판의 자리를 낸다
    u0, v1 = INNER; q = tx["fall.uv"]; inner = ((q[..., 0] > u0) & (q[..., 1] < v1)).all(1); lo, hi = q[inner].reshape(-1, 2).min(0), q[inner].reshape(-1, 2).max(0); keep = 0.05; q[inner, :, 1] = lo[1] + (q[inner][..., 1] - lo[1]) * keep; x0, x1 = int(lo[0] * n) - 4, int(hi[0] * n) + 4; y0, y1 = int((lo[1] + (hi[1] - lo[1]) * keep) * n) + 6, int(hi[1] * n) + 4
    b = img[int(lo[1] * n):int(hi[1] * n), x0:x1].copy(); img[:y0, x0:x1] = np.median(b.reshape(-1, 4), 0); img[y0:y1, x0:x1] = 0; h = (y1 - y0) // 2
    # 윤곽: 모형(흘러내린 머리와 다발)과 영상. 판은 영상의 그 자리를 그대로 읽고, 영상보다 바깥으로 나온 모형의 머리카락은 안으로 들인다
    H = up(hz["fall.v"].astype(float)); FR = up(hz["front.v"].astype(float)); nc0 = cfg["turn"]["front"]["cols"]; lt = light.Light(os.path.join(out, "light.npz")); V, T, Q = [], [], []; nr, nc = o["rows"], o["cols"]; zs = np.linspace(*o["z"], nr); zz = np.linspace(o["z"][0], o["z"][1], 160); dz = abs(zz[1] - zz[0]); wide = lambda q, m: nd.gaussian_filter1d(q, m / dz, mode="nearest"); st = lambda z, y: np.interp(-z, -zz, y); sm = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
    for s in (1, -1):
        e = max(FR.reshape(2, -1, nc0, 3), key=lambda g: (g[..., 0] * s).mean()); e = e[:, np.argmax((e[..., 0] * s).mean(0))]; e = e[np.argsort(e[:, 2])]; k = H[:, 0] * s > 0; X = H[k]; sil = wide(np.array([np.percentile(X[np.abs(X[:, 2] - z) < .006, 0] * s, 98) for z in zz]), .004); ey = wide(np.interp(zz, e[:, 2], e[:, 1]), .008)
        c = proj(np.stack([sil * s, ey, zz], 1) * 1e3, p); got = np.array([edge(al, y, s, x - 40 * s) if 0 < y < len(al) - 1 else np.nan for x, y in c[:, :2]]); d = (got - c[:, 0]) * s / p[3] / 1e3; ok = np.isfinite(d) & (np.abs(d) < .03); d = np.interp(zz[::-1], zz[ok][::-1], d[ok][::-1])[::-1]; d = nd.median_filter(d, 5, mode="nearest"); print("%s: 영상의 윤곽이 모형보다 바깥인 폭(mm) 가장 안 %.1f 중앙 %.1f 가장 밖 %.1f" % ("왼쪽" if s > 0 else "오른쪽", *(np.percentile(d, [3, 50, 97]) * 1e3)))
        pull = wide(nd.minimum_filter1d(np.minimum(d - o["behind"], 0), int(.006 / dz), mode="nearest"), .005)
        for P in (H, FR):
            k = (P[:, 0] * s > 0) & (P[:, 2] < zz[0]) & (P[:, 2] > zz[-1] - .03); P[k, 0] += s * st(P[k, 2], pull) * sm((np.abs(P[k, 0]) - st(P[k, 2], sil) + o["reach"]) / o["reach"]) * sm((zz[0] - P[k, 2]) / .015)
        base = wide(sil, .02); X = np.concatenate([H[H[:, 0] * s > 0], FR[FR[:, 0] * s > 0]]); fy = np.array([(lambda q: np.percentile(q, 2) if len(q) else np.nan)(X[(np.abs(X[:, 2] - z) < .007) & (X[:, 0] * s > b_ - o["inside"] * .8), 1]) for z, b_ in zip(zz, base)]); fy = np.interp(np.arange(len(zz)), np.flatnonzero(np.isfinite(fy)), fy[np.isfinite(fy)]); ey = -wide(nd.maximum_filter1d(-fy, int(.012 / dz), mode="nearest"), .008)      # 다발이 판 앞으로 뚫고 나오지 않게, 둘레의 가장 앞선 자리보다 조금 앞에 놓는다
        w = np.linspace(-o["inside"], o["outside"], nc); G = np.zeros((nr, nc, 3)); sl = np.tan(np.radians(o["slope"]))
        G[..., 0] = s * (st(zs, base)[:, None] + w); G[..., 1] = st(zs, ey)[:, None] - o["lift"] + np.maximum(w, 0) * sl; G[..., 2] = zs[:, None]; G[..., 1] += o["sink"] * sm((zs - zs[0] + .03) / .03)[:, None]      # 판의 윗단은 땋은 머리 뒤로 넣는다
        r0 = y0 + (0 if s > 0 else h) + 3; uu = np.linspace(x0 + 3, x1 - 3, nr) / n; vv = np.linspace(r0, r0 + h - 7, nc) / n; U = np.stack(np.broadcast_arrays(uu[:, None], vv[None]), -1); m = sum(len(g) for g in V); I = np.arange(nr * nc).reshape(nr, nc); A = np.stack([I[:-1, :-1], I[1:, :-1], I[1:, 1:]], -1).reshape(-1, 3); B = np.stack([I[:-1, :-1], I[1:, 1:], I[:-1, 1:]], -1).reshape(-1, 3); t = np.concatenate([A, B]); g = G.reshape(-1, 3); fn = np.cross(g[t[:, 1]] - g[t[:, 0]], g[t[:, 2]] - g[t[:, 0]])
        if fn[:, 1].mean() > 0: t, fn = t[:, ::-1], -fn
        N = np.zeros_like(g); [np.add.at(N, t[:, q], fn) for q in range(3)]; N /= np.linalg.norm(N, axis=1)[:, None]
        # 색: 판의 화소마다 정면의 영상에서 읽는다
        td, bc = texels(GL(n, n, 1), U.reshape(-1, 2)[t], n); y, x = np.nonzero(td >= 0); q = t[td[y, x]]; Y = (g[q] * bc[y, x][..., None]).sum(1); nn = (N[q] * bc[y, x][..., None]).sum(1); nn /= np.linalg.norm(nn, axis=1)[:, None]; c = proj(Y * 1e3, p); look = lambda im: nd.map_coordinates(im, [c[:, 1], c[:, 0]], order=1, mode="nearest"); rgb = np.stack([look(col[..., k]) for k in range(3)], 1); wd = Y[:, 0] * s - st(Y[:, 2], base)
        l = look(nd.gaussian_filter(col.mean(-1), 1) - nd.gaussian_filter(col.mean(-1), 9)); alp = (look(al) * o["gain"]).clip(0, 1); alp = np.maximum(alp, np.clip((st(Y[:, 2], wide(sil + d, .004)) - .009 - Y[:, 0] * s) / .003, 0, 1)); alp *= wd > -np.interp(-Y[:, 2], [-o["ear"][0], -o["ear"][1]], [o["ear"][2], o["inside"]]) + .009 - (l / 30).clip(-1, 1) * .008; alp *= np.clip((o["outside"] - wd) / .004, 0, 1) * np.clip((zs[0] - Y[:, 2] - .010 + (l / 30).clip(-1, 1) * .010) / .004, 0, 1); img[y, x, :3] = (rgb / lt.gain(nn, p, i, np.ones(len(Y), bool))).clip(0, 255); img[y, x, 3] = alp * 255
        k = np.clip((Y[:, 2] - o["braid"]) / .02, 0, 1); img[y, x, 3] *= np.clip(((st(Y[:, 2], sil) + .026 * (1 - k)) - Y[:, 0] * s) / .002, 0, 1)      # 땋은 머리 가까이에서는 모형의 윤곽을 넘지 않는다
        V.append(down(g)); T.append(t + m); Q.append(U.reshape(-1, 2)[t])
    hz["fall.v"], hz["front.v"] = down(H).astype(hz["fall.v"].dtype), down(FR).astype(hz["front.v"].dtype)
    V, T, Q = np.concatenate(V), np.concatenate(T), np.concatenate(Q); R = img[y0:y1, x0:x1]; on = R[..., 3] > 0; ix = nd.distance_transform_edt(~on, return_distances=False, return_indices=True); R[~on, :3] = R[ix[0][~on], ix[1][~on], :3]; img[y0:y1, x0:x1] = R
    hz["fringe.v"], hz["fringe.t"] = V.astype("f4"), T.astype(hz["front.t"].dtype); tx["fringe.uv"] = Q.astype(tx["front.uv"].dtype); np.savez(os.path.join(work, "hair.npz"), **hz); np.savez(os.path.join(work, "tex.npz"), **tx); Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f); print("가장자리의 판: 정점 %d, 삼각형 %d, 텍스처 %d×%d 두 장" % (len(V), len(T), x1 - x0, h))


if __name__ == "__main__":
    main()
