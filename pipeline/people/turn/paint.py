#!/usr/bin/env python3
"""도는 영상의 색을 얼굴과 머리카락에 입힌다. 텍스처의 화소마다, 그 자리를 가장 정면으로 본 장의 색을 가져온다.

실행: python3 pipeline/people/turn/paint.py <설정.json> <모형 폴더> <시험대 폴더> [--only=skin|hair]      (둘을 나눠 함께 돌리면 빠르다)

영상은 왼쪽 옆까지만 돌므로 오른쪽은 왼쪽을 거울로 쓴다. 첫 장은 정면의 큰 그림(6.2 화소/mm)과 같은 그림이라 그것을 읽는다. 영상에서
보이지 않는 곳(뒤통수, 정수리 뒤)은 전의 텍스처를 두고, 이어지는 곳의 색에 맞춘다. 결과: skin.png, hair.png, tex.npz를 고쳐 쓴다
"""
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

from common import GL, H, ROOT, W, cams, frame, matte, nd, os, proj, rot, signed
import conf
import light
import raster as R

LIT = light.Light("-")       # 영상의 빛(light.py). 풀어 둔 것이 있으면 읽은 색을 빛으로 나눈다
CLOSE = [2.5, -576, 90]      # 정면의 큰 그림 = 첫 장 * 배율 + 옮김(x, y). 설정의 close.map이 바꾼다
REG = {"fall": (4, 4, 760, 1016), "inner": (772, 4, 248, 100), "front": (772, 108, 248, 130), "knot": (772, 248, 248, 236), "braid": (772, 492, 248, 528)}


def texels(gl, uv, size):
    """텍스처의 화소마다 (삼각형, 무게중심). uv: (삼각형, 3, 2)."""
    q = np.concatenate([uv.reshape(-1, 2) * size, np.zeros((uv.size // 2, 1))], 1); return gl.ids_of(q, np.arange(len(q)).reshape(-1, 3))

SCALE = 1             # 텍스처 한 변이 1024의 몇 배인지. 땋은 머리를 두른 인물은 왼쪽과 오른쪽을 따로 칠하고 두 배로 크게 칠한다


def two_sides():
    """땋은 머리, 머리띠, 목 옆의 머리의 자리를 왼쪽과 오른쪽으로 나눈다."""
    global SCALE
    SCALE = 2; a, b, w, h = REG["front"]; REG["front"], REG["front.r"] = (a, b, w, h // 2 - 1), (a, b + h // 2 + 1, w, h // 2 - 1)
    for n in ("knot", "braid"): a, b, w, h = REG[n]; REG[n], REG[n + ".r"] = (a, b, w // 2 - 1, h), (a + w // 2 + 1, b, w // 2 - 1, h)


def reg(n):
    return tuple(v * SCALE for v in REG[n])


LASH = (780, 241, 230, 5)                                    # 속눈썹의 한 가지 색


def fill(a, ok, n=6):
    """칠한 곳의 둘레로 색을 번지게 해서 이음매를 막는다."""
    i = nd.distance_transform_edt(~ok, return_distances=True, return_indices=True); d, i = i; k = (d > 0) & (d < n); a = a.copy(); a[k] = a[tuple(i[:, k])]; return a


def blur(a, m, s):
    """배경을 섞지 않고 흐린 색."""
    w = nd.gaussian_filter(m.astype("f4"), s) + 1e-4; return np.stack([nd.gaussian_filter(np.where(m, a[..., q], 0), s) / w for q in range(3)], -1).astype("f4")


def fold(img, seen, need):
    """텍스처의 가로줄마다, 보이지 않는 화소를 가장 가까운 보이는 구간에서 거울처럼 접어 가져온다. 가닥이 끊기거나 번지지 않는다."""
    out = img.copy(); s = nd.binary_opening(seen, np.ones((3, 9)))
    for y in np.flatnonzero(need.any(1)):
        yy = y if s[y].sum() > 24 else None
        if yy is None:
            r = np.flatnonzero(s.sum(1) > 24)
            if not len(r): continue
            yy = r[np.abs(r - y).argmin()]
        l, n = nd.label(s[yy]); x = np.flatnonzero(need[y]); on = np.flatnonzero(s[yy]); j = np.clip(np.searchsorted(on, x), 0, len(on) - 1); j2 = np.maximum(j - 1, 0); b = np.where(np.abs(on[j] - x) < np.abs(on[j2] - x), on[j], on[j2]); lab_ = l[b]
        first = np.array([0] + [np.flatnonzero(l == k)[0] for k in range(1, n + 1)]); last = np.array([0] + [np.flatnonzero(l == k)[-1] for k in range(1, n + 1)]); a, z = first[lab_], last[lab_]; w = np.maximum(z - a, 1); d = np.abs(x - b) % (2 * w); d = np.where(d > w, 2 * w - d, d); out[y, x] = img[yy, np.where(x < b, a + d, z - d)]
    return out


def clean(skin, cfg, bald):
    """앞선 텍스처에 밴 배경의 회색을 둘레의 살빛으로 메운다."""
    n = skin.shape[0]; e = np.array(cfg["atlas"]["skin"]["eye"], float) / cfg["atlas"]["skin"]["size"] * n; c = skin[..., :3].astype("f4"); bad = (c[..., 0] - c[..., 2] < 24) & (c.sum(-1) > 210) & ((skin[..., 3] < 200) | bald); bad |= bald & (c[..., 0] - c[..., 1] < .19 * c[..., 0]) & (c.sum(-1) > 210); skin[bald, 3] = np.minimum(skin[bald, 3], 128); bad[int(e[1]) - 4:int(e[1] + e[2]) + 4, int(e[0]) - 4:int(e[0] + e[2]) + 4] = False
    bad = nd.binary_dilation(nd.binary_opening(bad, iterations=1), iterations=4); bad |= nd.binary_dilation(bad & bald, iterations=8) & bald; g = ~bad & (c.sum(-1) > 60) & ((c[..., 0] - c[..., 1] > .2 * c[..., 0]) | ~bald); w = nd.gaussian_filter(g.astype("f4"), 26) + 1e-5
    for q in range(3): f = nd.gaussian_filter(np.where(g, c[..., q], 0), 26) / w; skin[..., q] = np.where(bad, np.clip(f, 0, 255), c[..., q]).astype("u1")


def inside(line, shape, inset=2):
    """귀의 바깥선 안쪽(화소). 가장자리의 그늘이 묻지 않게 조금 좁힌다."""
    m = Image.new("L", (shape[1], shape[0])); ImageDraw.Draw(m).polygon([tuple(q) for q in line], fill=255); return nd.binary_erosion(np.asarray(m) > 0, iterations=inset)


def strands(img, seen, f):
    """영상에 보이지 않는 머리카락(뒤쪽과 어깨 아래)의 결을 만든다. 영상에 보인 네모에서 밝기의 분포와 밝기마다의 색을 재고, 완만하게 물결치는 긴 가닥의 무늬에 그 색을 입힌다."""
    a, b, w, h = reg("fall"); g = np.random.default_rng(8); u0, u1 = f["u"]; v0, v1 = f["v"]; box = np.s_[b + int(v0 * h):b + int(v1 * h), a + int(u0 * w):a + int(u1 * w)]; c = img[box][seen[box]]; l = c @ [.3, .59, .11]; pad = 80; H_, W_ = h, w + 2 * pad; n = np.zeros((H_, W_))
    for su, sv, k in ((.7, 60, .8), (1.8, 90, .9), (6, 130, .7), (22, 170, .4)): q = nd.gaussian_filter(g.standard_normal((H_, W_)), (sv * SCALE, su * SCALE), mode="reflect"); n += k * q / q.std()
    v, u = np.mgrid[0:h, 0:w].astype(float); ph = nd.gaussian_filter1d(np.cumsum(g.standard_normal(w)) * .22, 26 * SCALE); d = f["wave"] * SCALE * np.sin(v / h * 2 * np.pi * f["turns"] + ph[None]) * np.clip(v / h * 3, .3, 1); n = nd.map_coordinates(n, [v, u + pad + d], order=1); r = n.argsort(axis=None).argsort().reshape(n.shape) / n.size
    lo = np.quantile(l, .5 + (np.linspace(0, 1, 256) - .5) * .8); L = np.interp(r, np.linspace(0, 1, 256), lo); e = np.quantile(l, np.linspace(0, 1, 25)); m = np.array([c[(l >= e[i]) & (l <= e[i + 1])].mean(0) for i in range(24)]); x = (e[1:] + e[:-1]) / 2; return np.stack([np.interp(L, x, m[:, i]) for i in range(3)], -1)


SURE = None      # 귀의 색을 한 장에서 그대로 가져온 몫. finish가 그 자리를 다시 흐리지 않는다


def ear_decal(cfg, b, V, tp, tx, skin, f, f0, Nv, NL=None):
    """귀는 굴곡이 깊어서 여러 장을 섞으면 겹쳐 보인다. 옆에서 본 한 장을 그대로 비추고, 뒤쪽과 머리카락이 비친 곳은 살빛으로 잇는다."""
    global SURE; bx = cfg["fit"]["face"]["ear"]; v0 = b["v0"]; body = np.unique(tp.f[tp.group == 0]); core = np.zeros(len(V), bool); i, p, a, sd, z, low, sk = f; n = skin.shape[0]; g = GL(n, n, 1); st, su = tx["skin_t"], tx["skin_uv"]; SURE = np.zeros((n, n), "f4")
    for sg in (1, -1):
        X0 = v0 * [sg, 1, 1]; core[:] = False; core[body] = (X0[body, 0] > bx["inner"] - .004) & (X0[body, 1:] > np.array(bx["lo"]) - .003).all(1) & (X0[body, 1:] < np.array(bx["hi"]) + .004).all(1); k = core[st].all(1); tid, bc = texels(g, su[k], n); y, x = np.nonzero(tid >= 0); t = st[k][tid[y, x]]; w = bc[y, x][..., None]; X = (V[t] * w).sum(1) * [sg, 1, 1]; N = (Nv[t] * w).sum(1) * [sg, 1, 1]; Ng = N if NL is None else (NL[k][tid[y, x]] * w).sum(1) * [sg, 1, 1]; m = rot(*p[:3]); q = proj(X * 1e3, p); cs = -(N @ m.T)[:, 1] / (np.linalg.norm(N, axis=1) + 1e-9)
        s = lambda v, o=1: nd.map_coordinates(v, [q[:, 1], q[:, 0]], order=o, mode="nearest"); inp = inside(cfg["turn"]["ear"]["outline"], a.shape[:2]); far, at = nd.distance_transform_edt(~inp, return_indices=True); r_ = s(far.astype("f4")); up = X[:, 2] > V[core, 2].max() - .020; face = (q[:, 0] < 690) & (sum(s(a[..., c]) for c in range(3)) > 230) & (s(sk) > 1.35)
        pull = (r_ > 0) & ~face & (r_ < np.where(up & (cs > .45), 4, 14)); ix = np.clip(q[:, :2].round().astype(int), 0, [a.shape[1] - 1, a.shape[0] - 1]); q[pull, 0], q[pull, 1] = at[1][ix[pull, 1], ix[pull, 0]], at[0][ix[pull, 1], ix[pull, 0]]      # 귀의 가장자리는 영상의 귀 안쪽에서 색을 가져와, 배경의 머리카락이 묻지 않게 한다
        col = np.stack([s(a[..., c]) for c in range(3)], 1) / LIT.gain(Ng / (np.linalg.norm(Ng, axis=1)[:, None] + 1e-9), p, i, np.zeros(len(N), bool)); top_ = up & (r_ > 0) & ~pull & ~face; good = (cs > .05) & ((r_ <= 0) | pull | face | top_); gs = good & ~top_; M = np.zeros((n, n)); M[y[gs], x[gs]] = 1; w_ = nd.gaussian_filter(M, 10); f_ = np.stack([nd.gaussian_filter(np.where(M > 0, 1, 0) * np.bincount(y[gs] * n + x[gs], col[gs, c], n * n).reshape(n, n), 10) for c in range(3)], -1) / (w_[..., None] + 1e-4); base = np.median(col[gs], 0) * .93; h = np.clip(w_ / .02, 0, 1)[..., None]; f_ = f_ * h + base * (1 - h)
        p0, a0, sd0, z0, sk0 = f0[1], f0[2], f0[3], f0[4], f0[6]; q0 = proj(X * 1e3, p0); s0 = lambda v, o=1: nd.map_coordinates(v, [q0[:, 1], q0[:, 0]], order=o, mode="nearest"); c1 = -(N @ rot(*p0[:3]).T)[:, 1] / (np.linalg.norm(N, axis=1) + 1e-9); g0 = (sum(s0(a0[..., c]) for c in range(3)) > 230) & (q0[:, 2] < s0(z0, 0) + 1.5) & (s0(sk0) > 1.35) & (s0(sd0) < -2.5); w0 = np.clip((c1 - cs - .25) / .3, 0, 1) * g0 * cfg["turn"]["ear"].get("frontal", 1); col = col * (1 - w0[:, None]) + np.stack([s0(a0[..., c]) for c in range(3)], 1) / LIT.gain(Ng / (np.linalg.norm(Ng, axis=1)[:, None] + 1e-9), p0, 0, np.zeros(len(N), bool)) * w0[:, None]; good = good | (w0 > .5)
        if "wide" in cfg["turn"]["ear"]:                      # 귓불과 귀의 앞쪽은 가로 자리가 안쪽이라 빠진다. 그 장에서 귀로 보이는 곳은 모두 그 장의 색으로 칠한다
            o = cfg["turn"]["ear"]["wide"]; XX = (V[st] * [sg, 1, 1]); near = (X0[st][:, :, 0].min(1) > o["x"]) & (X0[st][:, :, 1:].min(1) > np.array(o["lo"])).all(1) & (X0[st][:, :, 1:].max(1) < np.array(o["hi"])).all(1); ti, b_ = texels(g, su[near], n); yy, xx = np.nonzero(ti >= 0); t_ = st[near][ti[yy, xx]]; w_2 = b_[yy, xx][..., None]; X2 = (V[t_] * w_2).sum(1) * [sg, 1, 1]; N2 = (Nv[t_] * w_2).sum(1) * [sg, 1, 1]; N2 /= np.linalg.norm(N2, axis=1)[:, None] + 1e-9; G2 = N2 if NL is None else (NL[near][ti[yy, xx]] * w_2).sum(1) * [sg, 1, 1]; q2 = proj(X2 * 1e3, p); s2 = lambda v, o_=1: nd.map_coordinates(v, [q2[:, 1], q2[:, 0]], order=o_, mode="nearest"); c2 = -(N2 @ m.T)[:, 1]; r2 = s2(far.astype("f4")); wide = np.clip(1 - r2 / o["edge"], 0, 1) * np.clip((c2 - o["face"][0]) / (o["face"][1] - o["face"][0]), 0, 1) * (q2[:, 2] < s2(z, 0) + 1.5) * (s2(sk) > 1.2); col2 = np.stack([s2(a[..., c]) for c in range(3)], 1) / LIT.gain(G2 / (np.linalg.norm(G2, axis=1)[:, None] + 1e-9), p, i, np.zeros(len(N2), bool))
        u = np.maximum(np.clip((cs - .05) / .2, 0, 1) * good, w0); d = np.min([(X[:, 0] - (bx["inner"] - .004)) / .004, np.full(len(X), 1.0)], 0).clip(0, 1) * (skin[y, x, 3] < 200) * np.maximum(u, (X[:, 0] > bx["inner"] + .003) * 1.0); r = col * u[:, None] + f_[y, x] * (1 - u[:, None]); skin[y, x, :3] = (r * d[:, None] + skin[y, x, :3] * (1 - d[:, None])).clip(0, 255)
        if "wide" in cfg["turn"]["ear"]: skin[yy, xx, :3] = (skin[yy, xx, :3] * (1 - wide[:, None]) + col2 * wide[:, None]).clip(0, 255); SURE[yy, xx] = np.maximum(SURE[yy, xx], wide) if SURE is not None else 0


def behind_ear(cfg, V, v0, skin, st, su, td, bc, f):
    """귀의 뒤와 귓불 뒤의 살은 영상에서 늘 머리카락에 덮여 있다. 옆에서 본 장의 머리카락을 그대로 비추고, 귀가 비치는 자리는 가장 가까운 머리카락의 색을 쓴다."""
    o = cfg["turn"]["ear"].get("behind")
    if not o: return
    bx = cfg["fit"]["face"]["ear"]; i, p, a, sd, z, low, sk = f; y, x = np.nonzero(td >= 0); t = st[td[y, x]]; w = bc[y, x][..., None]; X = (V[t] * w).sum(1); X0 = (v0[t] * w).sum(1); S_ = np.abs(X0[:, 0]); ear = (S_ > bx["inner"] - .001) & (X0[:, 1:] > np.array(bx["lo"])).all(1) & (X0[:, 1:] < np.array(bx["hi"])).all(1); yb = np.interp(X[:, 2], [q[0] for q in o["from"]], [q[1] for q in o["from"]])
    k = ~ear & (X[:, 2] > o["from"][0][0]) & (X[:, 2] < o["from"][-1][0]) & (X[:, 1] > yb - .002) & (S_ > .03); y, x, X, yb = y[k], x[k], X[k], yb[k]; q = proj(X * [np.where(X[:, 0] > 0, 1, -1)[:, None] * [1, 0, 0] + [0, 1, 1]][0] * 1e3, p); hairy = nd.binary_erosion((sk < o["skin"]) & ~inside(cfg["turn"]["ear"]["outline"], a.shape[:2], 0), iterations=3); at = nd.distance_transform_edt(~hairy, return_distances=False, return_indices=True); ix = np.clip(q[:, :2].round().astype(int), 0, [a.shape[1] - 1, a.shape[0] - 1]); u, v = at[1][ix[:, 1], ix[:, 0]], at[0][ix[:, 1], ix[:, 0]]
    c = a[v, u].astype(float) * o["dark"]; w = np.clip((X[:, 1] - yb + .002) / .004, 0, 1)[:, None]; skin[y, x, :3] = (skin[y, x, :3] * (1 - w) + c * w).clip(0, 255); print("귀 뒤를 머리카락으로 칠한 화소 %d" % len(y))


def finish(cfg, V, v0, skin, st, td, bc):
    """콧구멍의 안쪽을 어둡게 칠하고, 볼과 귀 사이의 좁은 앞면에서 늘어난 화소를 둘레의 살빛으로 고르게 한다."""
    y, x = np.nonzero(td >= 0); t = st[td[y, x]]; w = bc[y, x][..., None]; X0 = (v0[t] * w).sum(1); o = cfg["turn"]["nostril"].get("deep"); n = skin.shape[0]
    if o:
        X = (V[t] * w).sum(1); k = np.linalg.norm(X - V[o["line"][1]] * 1, axis=1) < .02; k |= np.linalg.norm(X * [-1, 1, 1] - V[o["line"][1]], axis=1) < .02; X = X[k] * np.stack([np.sign(X[k, 0]), np.ones(k.sum()), np.ones(k.sum())], 1); L = V[o["line"]]; d = np.full(len(X), 9.)
        for a, b in zip(L[:-1], L[1:]): u = np.clip(((X - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1)[:, None]; d = np.minimum(d, np.linalg.norm(X - a - u * (b - a), axis=1))
        i = np.clip((o["radius"] - d * 1e3) / o["soft"] + .5, 0, 1)[:, None]; skin[y[k], x[k], :3] = (skin[y[k], x[k], :3] * (1 - i) + np.array(o["color"], float) * i).clip(0, 255)
    o = cfg["turn"]["ear"].get("strip")
    if o:
        S_ = np.abs(X0[:, 0]); e = lambda v, a, b, s: np.clip(np.minimum(v - a, b - v) / s, 0, 1); i = e(S_, *o["x"], .003) * e(X0[:, 1], *o["y"], .003) * e(X0[:, 2], *o["z"], .004) * (1 - (SURE[y, x] if SURE is not None else 0))
        for g in (1, -1):
            k = (i > 0) & (X0[:, 0] * g > 0); M = np.zeros((n, n), "f4"); M[y[k], x[k]] = 1; A = np.where(M[..., None] > 0, skin[..., :3], 0).astype("f4"); s = o["blur"]; h = nd.gaussian_filter(M, s) + 1e-4; c = np.stack([nd.gaussian_filter(A[..., q], s) / h for q in range(3)], -1)[y[k], x[k]]; j = i[k][:, None]; skin[y[k], x[k], :3] = (skin[y[k], x[k], :3] * (1 - j) + c * j).clip(0, 255)


def nostril(skin, st, su, td, bc, V, Nv, box, big, p0, NL=None):
    """콧구멍은 여러 장을 섞으면 안쪽의 살이 밝게 떠 보인다. 정면의 큰 그림을 그대로 비춘다."""
    y, x = np.nonzero(td >= 0); t = st[td[y, x]]; w = bc[y, x][..., None]; X = (V[t] * w).sum(1); k = (np.abs(X[:, 0]) > box[0]) & (np.abs(X[:, 0]) < box[1]) & (X[:, 1] < box[2]) & (X[:, 2] > box[3]) & (X[:, 2] < box[4]); Ng = None if NL is None else (NL[td[y, x][k]] * w[k]).sum(1); y, x, X, t, w = y[k], x[k], X[k], t[k], w[k]; N = (Nv[t] * w).sum(1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-9; Ng = N if NL is None else Ng / (np.linalg.norm(Ng, axis=1)[:, None] + 1e-9)
    q = proj(X * 1e3, p0); xy = near_xy(q); col = np.stack([nd.map_coordinates(big[..., c], xy, order=1, mode="nearest") for c in range(3)], 1) / LIT.gain(Ng, p0, 0, np.zeros(len(N), bool)); e = lambda v, a, b_, s_: np.clip(np.minimum(v - a, b_ - v) / s_, 0, 1)
    i = e(np.abs(X[:, 0]), box[0], box[1], .0012) * e(X[:, 2], box[3], box[4], .0015) * np.clip((-(N @ rot(*p0[:3]).T)[:, 1] + 1.4), 0, 1); skin[y, x, :3] = (skin[y, x, :3] * (1 - i[:, None]) + col * i[:, None]).clip(0, 255).astype("u1")


def mouth(skin, st, su, td, bc, V, T, o, line, big, p0, Nv, NL=None):
    """입술은 정면의 큰 그림을 그대로 비춘다. 두 입술이 만나는 선 너머로 들어가 보이지 않는 안쪽 면은 입술 사이의 그늘색으로 채운다. 비워 두면
    배경의 잿빛이 남아서, 입술 사이가 톱니처럼 끊겨 보인다."""
    y, x = np.nonzero(td >= 0); t = st[td[y, x]]; w = bc[y, x][..., None]; X = (V[t] * w).sum(1); k = (np.abs(X[:, 0]) < o["x"]) & (X[:, 1] < o["y"]) & (X[:, 2] > o["z"][0]) & (X[:, 2] < o["z"][1]); y, x, X = y[k], x[k], X[k]
    p = np.array([*p0[:3], p0[3] * CLOSE[0], p0[4] * CLOSE[0] + CLOSE[1] + .75, p0[5] * CLOSE[0] + CLOSE[2] + .75]); g = GL(big.shape[1], big.shape[0], 1); Q = proj(V * 1e3, p); tid, b = g.ids_of(Q, T); z = np.where(tid >= 0, (Q[T[np.maximum(tid, 0)], 2] * b).sum(-1), 1e3); q = proj(X * 1e3, p); xy = [q[:, 1], q[:, 0]]
    L = (np.array(line, float) * CLOSE[0]) + [CLOSE[1] + .75, CLOSE[2] + .75]; near = np.abs(q[:, 1] - np.interp(q[:, 0], L[:, 0], L[:, 1])); back = q[:, 2] - nd.map_coordinates(nd.minimum_filter(z, 3), xy, order=1, mode="nearest"); hid = np.clip((back - .35) / .5, 0, 1) * (near < 45) * np.clip((L[-1, 0] + 4 - q[:, 0]) / 8, 0, 1) * np.clip((q[:, 0] - L[0, 0] + 4) / 8, 0, 1)
    N = (Nv[t[k]] * w[k]).sum(1) if NL is None else (NL[td[td >= 0][k]] * w[k]).sum(1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-9; col = np.stack([nd.map_coordinates(big[..., c], xy, order=1, mode="nearest") for c in range(3)], 1) / LIT.gain(N, p0, 0, np.zeros(len(N), bool)); col = col * (1 - hid[:, None]) + np.array(o["dark"], float) * hid[:, None]; e = lambda v, a, b_, s_: np.clip(np.minimum(v - a, b_ - v) / s_, 0, 1)
    i = e(X[:, 0], -o["x"], o["x"], .004) * e(X[:, 2], *o["z"], .003) * np.where(near < 45, 1, np.clip((1.2 - back) / .6, 0, 1)); skin[y, x, :3] = (skin[y, x, :3] * (1 - i[:, None]) + col * i[:, None]).clip(0, 255).astype("u1"); print("입술: 정면의 그림을 비춘 화소 %d, 안쪽의 그늘 %d" % ((i > .5).sum(), (hid > .5).sum()))


def eye_tone(cfg, work, out, skin):
    """눈알의 텍스처를, 가운데에서의 거리마다 영상의 색에 맞춘다(눈꺼풀의 그늘은 셰이더가 따로 그린다)."""
    import score
    import eyes
    P, T, UV, K, e = score.load(cfg, work); gz = eyes.gaze(out); cam = np.load(os.path.join(out, cams(out)))["P"]; gl = GL(); a_ = skin.copy(); a_[..., 3] = 255; gl.texture("skin", a_); B = 28; num = np.zeros((2, 3, B, B)); cnt = np.zeros((B, B))
    for i in range(0, len(cam), 8):
        a = frame(os.path.join(out, "f"), i); Q = proj(P * 1e3, cam[i]); im, _ = gl.shade(Q, T, UV, K, eye=e, **({} if gz is None else {"gaze": tuple(gz[i])})); tid, bc = gl.ids_of(Q, T); m = nd.binary_erosion((tid >= 0) & (K[np.maximum(tid, 0)] > 2), iterations=1); y, x = np.nonzero(m)
        if not len(y): continue
        q = ((UV[tid[y, x]] * bc[y, x][..., None]).sum(1) - e[:2]) / e[2] * 2 - 1; q = q if gz is None else q - np.where(K[tid[y, x]][:, None] > 3.5, gz[i, 2:], gz[i, :2]); j = (np.clip((q[:, 1] + 1) / 2, 0, .999) * B).astype(int), (np.clip(np.abs(q[:, 0]), 0, .999) * B).astype(int)
        for z, v in enumerate((a, im.astype("f4"))):
            for c in range(3): np.add.at(num[z, c], j, (v[y, x, c] / 255) ** 2.2)
        np.add.at(cnt, j, 1)
    f = lambda v: nd.gaussian_filter(v, (1.3, 1.6), mode=("nearest", "reflect")); g = np.stack([f(num[0, c]) / (f(num[1, c]) + 1e-4) for c in range(3)]); ok = f(cnt) > 1.5; ij = nd.distance_transform_edt(~ok, return_distances=False, return_indices=True); g = np.clip(g[:, ij[0], ij[1]], .3, 2.6); print("눈의 색: 홍채 %.2f, 흰자 %.2f, 눈초리 %.2f배" % (g[:, 14, 2].mean(), g[:, 15, 16].mean(), g[:, 15, 23].mean()))
    o = cfg["turn"].get("eye", {}); g = g * (1 + (o.get("white", 1.0) - 1) * np.clip((np.hypot((np.arange(B) + .5) / B * 2 - 1, 0)[:, None] ** 2 + ((np.arange(B) + .5) / B)[None] ** 2 - .19) / .08, 0, 1))   # 흰자만 밝게
    n = skin.shape[0]; x0, y0, w = (int(round(v * n)) for v in e); s = np.s_[y0:y0 + w, x0:x0 + w]; yy, xx = np.mgrid[0:w, 0:w]; G = np.stack([nd.map_coordinates(g[c], [(yy + .5) / w * B - .5, np.abs((xx + .5) / w * 2 - 1) * B - .5], order=1, mode="nearest") for c in range(3)], -1); skin[s][..., :3] = (((skin[s][..., :3] / 255.0) ** 2.2 * G).clip(0, 1) ** (1 / 2.2) * 255).astype("u1")
    if "from" in o:                                              # 눈동자와 동공의 반지름(눈알의 반지름에 대한 비)을 from에서 to로 줄인다
        t = skin[s].astype("f4"); qx, qy = (xx + .5) / w * 2 - 1, (yy + .5) / w * 2 - 1; r = np.hypot(qx, qy); k = np.interp(r, [0, *o["to"], .85, 2], [0, *o["from"], .85, 2]) / np.maximum(r, 1e-6)
        skin[s] = np.stack([nd.map_coordinates(t[..., c], [(qy * k + 1) / 2 * w - .5, (qx * k + 1) / 2 * w - .5], order=1, mode="nearest") for c in range(t.shape[-1])], -1).clip(0, 255).astype("u1")
    return skin


WARP = (np.array([0, .3, .7, 1]), np.array([0, .45, .55, 1]), np.array([0, .5, 1]), np.array([0, .8, 1]))


def warp(q, back=False):
    """안쪽 면에서 앞에서 보이는 곳(양쪽 가장자리의 위쪽 절반)에 텍스처의 자리를 더 준다. 고르게 나누면 목 옆의 가닥이 점으로 뭉개졌다."""
    a, b, c, d = WARP; return np.stack([np.interp(q[..., 0], *((b, a) if back else (a, b))), np.interp(q[..., 1], *((d, c) if back else (c, d)))], -1)


def lining(hair, a_, b_, w_, h_, o):
    """흘러내린 머리의 안쪽 면: 겉면의 가닥 전체를 같은 굵기로 줄여 넣고, 영상의 목 옆에서 잰 그늘진 색과 명암의 폭에 맞춘다."""
    a, b, w, h = reg("fall"); f = np.asarray(Image.fromarray(hair[b + int(h * .30):b + int(h * .78), a:a + w, :3]).resize((w_, h_), Image.BOX), float)[:, ::-1]; L = f.mean(-1); m = nd.gaussian_filter(L, (40, 25)); d = (L - m) / (L.std() + 1e-6)
    # 영상에서 목에 붙은 곳은 새까맣고, 앞 가장자리로 갈수록 겉면만큼 밝아진다. 한 가지 색으로 두면 가장자리에 줄이 생기고 납작한 판처럼 보였다
    u = (np.arange(w_) + .5) / w_; k = np.clip((o["fade"][1] - np.minimum(u, 1 - u)) / (o["fade"][1] - o["fade"][0]), 0, 1); k = (k * k * (3 - 2 * k))[None, :, None]; base = np.array(o["color"], float) * (1 - k) + np.array(o["near"], float) * k
    r = (base * (1 + o["spread"] * np.clip(d, -1.7, 1.9))[..., None]) * np.linspace(o["top"], 1.0, h_)[:, None, None]
    g = warp(np.stack(np.meshgrid((np.arange(w_) + .5) / w_, (np.arange(h_) + .5) / h_), -1), True); return np.stack([nd.map_coordinates(r[..., k], [g[..., 1] * h_ - .5, g[..., 0] * w_ - .5], order=1, mode="nearest") for k in range(3)], -1).clip(0, 255)


def inner_seen(uv, X, N, P, TT, cam, out, big, size, o, back, fold_=True, near=None):
    """앞에서 보이는 안쪽 면은 그림의 머리카락을 그대로 비춘다. 지어낸 가닥으로 칠하면 목 옆이 사진과 다른 판처럼 보인다. 정면은 큰 그림에서, 옆으로
    돈 장은 영상에서 읽고, 오른쪽은 왼쪽을 뒤집어 쓴다. 어느 장에서도 보이지 않는 안쪽은 back(지어낸 가닥)으로 남긴다.
    uv, X, N: 안쪽 면의 삼각형마다 텍스처의 자리와 자리(m), 법선. P, TT: 가리는 것까지 모두 넣은 모형. 돌려주는 것: size 크기의 그림에 칠한 색과 칠한 곳."""
    g = GL(size, size, 1); tid, bc = texels(g, uv, size); y, x = np.nonzero(tid >= 0); t = tid[y, x]; q0 = (X[t] * bc[y, x][..., None]).sum(1); n0 = (N[t] * bc[y, x][..., None]).sum(1); n0 /= np.linalg.norm(n0, axis=1)[:, None] + 1e-9; flip = np.sign(q0[:, 0] + 1e-9) if fold_ else 1; n0[:, 0] *= flip; q0[:, 0] *= flip
    C, S_, done = [], [], np.zeros(len(y)); gl = GL()
    for i in o["frames"]:
        p = cam[i]; f = frame(os.path.join(out, "f"), i); _, _, m = matte(f); Q = proj(P * 1e3, p); ti, b = gl.ids_of(Q, TT); z = np.where(ti >= 0, (Q[TT[np.maximum(ti, 0)], 2] * b).sum(-1), 1e9); q = proj(q0 * 1e3, p); xy = [q[:, 1], q[:, 0]]
        c = np.stack([nd.map_coordinates(f[..., k].astype("f4"), xy, order=1, mode="nearest") for k in range(3)], 1)
        if i == 0: xb = near_xy(q); c = np.stack([nd.map_coordinates(big[..., k], xb, order=1, mode="nearest") for k in range(3)], 1)
        lg = LIT.gain(n0, p, i, np.ones(len(n0), bool))
        r = [nd.map_coordinates(nd.gaussian_filter(f[..., k].astype("f4"), 2.0), xy, order=1, mode="nearest") for k in range(3)]; skinny = np.where(np.sum(r, 0) < o.get("shade", 0), 0, (r[0] - r[1]) / np.maximum(r[1] - r[2], 4)); z = z if near is None else guard(z, ti, *near)
        ok = (q[:, 2] < nd.map_coordinates(nd.maximum_filter(z, 3), xy, order=0, mode="nearest") + 1.5) & (nd.map_coordinates(signed(m), xy, order=1, mode="nearest") < -o["inset"]) & (skinny < o["skin"]) & (c[:, 0] - c[:, 2] > 8) & (q[:, 1] > 2) & (q[:, 1] < H - 3)
        M = np.zeros((size, size), bool); M[y[ok], x[ok]] = True; M = nd.binary_opening(nd.binary_closing(M, iterations=3), iterations=2); w = np.clip(nd.distance_transform_edt(M) / o["soft"], 0, 1); w = (w * w * (3 - 2 * w))[y, x]; cs = np.abs(n0 @ rot(*p[:3]).T)[:, 1]; w = w * np.clip((cs - .10) / .15, 0, 1); C.append(c / lg); S_.append(w * np.exp(cs * o["face"])); done = np.maximum(done, w)
    S_ = np.stack(S_); col = (np.stack(C) * S_[..., None]).sum(0) / (S_.sum(0)[:, None] + 1e-9)
    # 보이지 않는 안쪽과 영상의 아래 끝 너머는, 옮긴 색을 멀리 번지게 해서 바탕으로 삼고 지어낸 가닥의 명암만 얹는다
    A = np.zeros((4, size, size), "f4"); A[3, y, x] = done; A[:3, y, x] = (col * done[:, None]).T; bk = back.astype("f4"); I = np.zeros((size, size), "f4"); I[y, x] = 1; base = None
    for s_ in (110, 45, 18): z = np.stack([nd.gaussian_filter(v, s_) for v in A]); k = np.clip(z[3] / .12, 0, 1)[..., None]; v = np.moveaxis(z[:3], 0, -1) / (z[3][..., None] + 1e-6); base = v if base is None else base * (1 - k) + v * k
    L = bk.mean(-1); d = L / (nd.gaussian_filter(L * I, 22) / (nd.gaussian_filter(I, 22) + 1e-3) + 1e-3); u = np.minimum((x - x.min()) / np.ptp(x), 1 - (x - x.min()) / np.ptp(x)); deep = 1 - o["deep"] * np.clip((u - .22) / .2, 0, 1); own = base[y, x] * (1 + o["strand"] * (np.clip(d[y, x], .4, 1.7) - 1))[:, None] * deep[:, None]
    r = bk.copy(); r[y, x] = col * done[:, None] + own * (1 - done[:, None]); print("안쪽 머리: 그림에서 옮긴 몫 %.2f" % (done > .5).mean()); return r.clip(0, 255)


def edge_shade(hair, o):
    """겉면의 양옆 가장자리는 안쪽으로 접혀 들어가므로 안쪽의 밝기로 이어지게 어둡게 한다. 목 옆의 앞면이 이어지는 높이(from 위)는 그대로 둔다."""
    a, b, w, h = reg("fall"); u = (np.arange(w) + .5) / w; m = np.minimum(u, 1 - u); k = np.clip(m / o["to"], 0, 1); k = o["dark"] + (1 - o["dark"]) * k * k * (3 - 2 * k); e = np.clip(((np.arange(h) + .5) / h - o["from"][0]) / (o["from"][1] - o["from"][0]), 0, 1)[:, None]; hair[b:b + h, a:a + w, :3] = (hair[b:b + h, a:a + w, :3] * (1 - (1 - k[None]) * e)[..., None]).clip(0, 255)


def near_xy(q):
    """첫 장의 화소에서 정면의 큰 그림의 [줄, 칸]으로."""
    return [q[:, 1] * CLOSE[0] + CLOSE[2] + .75, q[:, 0] * CLOSE[0] + CLOSE[1] + .75]


def mend(img, ok, o):
    """목 옆의 앞면에서 귓불이나 목의 살이 묻은 화소를 골라내고, 같은 가닥의 옆 화소로 다시 메운다. 목에 닿는 가장자리는 그늘로 어둡게 한다."""
    h, w = img.shape[:2]; c = img[..., :3].astype("f4"); l = c.sum(-1) / 3; d = l - nd.median_filter(l, (3, o["span"])); bad = nd.binary_dilation((np.abs(d) > o["off"]) | ~ok, iterations=2); bad[:int(o["root"] * h)] = True; bad[:, :int(o["top"] * w)] = True
    c = fold(c, ~bad, bad); k = np.clip((np.arange(h) + .5) / h / o["to"], 0, 1); k = o["dark"] + (1 - o["dark"]) * k * k * (3 - 2 * k); return (c * k[:, None, None]).clip(0, 255).astype("u1")


def guard(z, tid, ear, n):
    """영상의 귀가 모형의 귀보다 조금만 커도 그 뒤의 목과 머리카락에 귀가 한 번 더 그려진다. 귀의 둘레 n화소까지 귀에 가린 것으로 본다."""
    m = (tid >= 0) & ear[np.maximum(tid, 0)]; near = np.where(m, z, 1e9); return np.where(m, z, np.minimum(z, nd.minimum_filter(near, 2 * n + 1)))


def calm(N, T, hairy, V):
    """머리띠 앞의 빗어 넘긴 머리: 겉면의 잔굴곡 때문에 화소마다 다른 장을 골라 얼룩이 졌다. 법선을 고르게 한다."""
    N = np.where(np.isfinite(N), N, 0); k = hairy & (V[:, 2] > 1.5); M = N.copy()
    for _ in range(8):
        m = np.zeros_like(M)
        for a, b in ((0, 1), (1, 2), (2, 0)): np.add.at(m, T[:, a], M[T[:, b]]); np.add.at(m, T[:, b], M[T[:, a]])
        m = M * 2 + m; m /= np.linalg.norm(m, axis=1)[:, None] + 1e-9; M = np.where(k[:, None], m, N)
    return M


def main():
    cfg = conf.load(sys.argv[1]); CLOSE[:] = cfg["close"].get("map", CLOSE); crown = "crown" in cfg["hair"]; work, out = sys.argv[2:4]; b = np.load(os.path.join(work, "body_t.npz")); hz = np.load(os.path.join(work, "hair.npz")); tx = dict(np.load(os.path.join(work, "tex.npz")))
    import pose
    LIT.__init__(os.path.join(out, "light.npz") if "light" in cfg["turn"] else "-")
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); V = b["v"].copy(); u = np.unique(tp.f[tp.group == 0]); V[u] = hz["cap_v"][u]
    # 머리카락 텍스처의 자리: 흘러내린 머리의 겉과 안, 매듭(뒤에서 본 평면), 땋은 머리(둘레, 길이)
    if crown: two_sides()
    hs = 1024 * SCALE; at = lambda n, q: (np.array(reg(n)[:2]) + np.clip(q, 0, 1) * (np.array(reg(n)[2:]) - 1) + .5) / hs
    t = hz["fall.t"]; q = hz["fall.uv"][t]; inn = hz["fall.inner"][t].min(1) > .5; tx["fall.uv"] = np.where(inn[:, None, None], at("inner", warp(q)), at("fall", q))
    kv = hz["knot.v"]; q = hz["knot.uv"] if crown else np.stack([.5 - kv[:, 0] / .07, .5 - (kv[:, 2] - kv[:, 2].mean()) / .07], 1); tx["knot.uv"] = at("knot", q[hz["knot.t"]]); right = lambda g: hz[g + ".v"][hz[g + ".t"]][:, :, 0].mean(1) < 0
    if crown: tx["knot.uv"] = np.where(right("knot")[:, None, None], at("knot.r", q[hz["knot.t"]]), tx["knot.uv"])
    for s in ("braid_l", "braid_r"):
        q = hz[s + ".uv"][hz[s + ".t"]].copy(); m = np.ptp(q[..., 0], axis=1) > .25; lo = q[..., 0] < q[..., 0].max(1, keepdims=True) - .25; q[..., 0] = np.where(m[:, None] & lo, q[..., 0] + 1 / len(cfg["hair"].get("braids", [0])), q[..., 0]); tx[s + ".uv"] = at("braid.r" if crown and s == "braid_r" else "braid", q)
    if "front.v" in hz.files: q = hz["front.uv"][hz["front.t"]]; tx["front.uv"] = np.where(right("front")[:, None, None], at("front.r", q[..., ::-1]), at("front", q[..., ::-1])) if crown else at("front", q[..., ::-1])      # 가닥의 길이가 텍스처의 가로가 되게 눕힌다
    if "lash.v" in hz.files: tx["lash.uv"] = np.broadcast_to((np.array(LASH[:2]) + np.array(LASH[2:]) / 2) / 1024, (len(hz["lash.t"]), 3, 2)).astype(float)
    only = ([v[7:] for v in sys.argv if v.startswith("--only=")] or [""])[0]; f_ = os.path.join(work, "tex-%s.npz" % (only or "all")); np.savez(f_, **tx); os.replace(f_, os.path.join(work, "tex.npz"))
    # 가리는 것까지 모두 넣은 모형
    eyes = tp.tris[np.isin(tp.tri_group, (1, 2))]; T0 = tp.tris[tp.tri_group == 0]; T0 = T0[(V[T0][:, :, 2].min(1) > 1.30) & (np.abs(V[T0][:, :, 0]).max(1) < .2)]; P, TT, n = [V], [T0, eyes], len(V)
    for g in ("braid_l", "braid_r", "knot", "fall", "front"):
        if g + ".v" not in hz.files: continue
        P.append(hz[g + ".v"]); TT.append(hz[g + ".t"] + n); n += len(P[-1])
    P, TT = np.concatenate(P), np.concatenate(TT); cam = np.load(os.path.join(out, cams(out)))["P"]; gl = GL(); F = sorted({*range(0, len(cam), 6), len(cam) - 1, cfg["turn"]["ear"]["frame"]})
    big = np.asarray(Image.open(os.path.join(ROOT, cfg["close"]["front"])).convert("RGB"), np.float32); on = big[..., 0] - big[..., 2] > 12; on = on | nd.binary_closing(big[..., 2] - big[..., 0] > 8, iterations=14) if crown else on; bigl = blur(big, on, 15.0); fr = []
    base = None; reach = int(cfg["turn"]["ear"].get("guard", 0)); bx = cfg["fit"]["face"]["ear"]; v0 = np.load(os.path.join(work, "body_t.npz"))["v0"]; e_ = (np.abs(v0[:, 0]) > bx["inner"]) & (v0[:, 1:] > np.array(bx["lo"])).all(1) & (v0[:, 1:] < np.array(bx["hi"])).all(1); ear_t = np.r_[e_[T0].all(1), np.zeros(len(TT) - len(T0), bool)]
    for i in F:
        p = cam[i]; a = frame(os.path.join(out, "f"), i); _, _, m = matte(a); Q = proj(P * 1e3, p); tid, bc = gl.ids_of(Q, TT); z = np.where(tid >= 0, (Q[TT[np.maximum(tid, 0)], 2] * bc).sum(-1), 1e9); z = guard(z, tid, ear_t, reach) if reach else z; b_ = [nd.gaussian_filter(a[..., q], 2.0) for q in range(3)]; low = blur(a, m, 6.0); fr.append((i, p, a, signed(m), nd.maximum_filter(z, 3), low, ((b_[0] - b_[1]) / np.maximum(b_[1] - b_[2], 4)).astype("f4")))
    def paint(X, N, kind, use=None, NL=None):
        """자리와 법선마다 [넓게 섞은 색, 가장 정면인 장의 색]과 믿음."""
        num = np.zeros((2, len(X), 3)); den = np.full((2, len(X)), 1e-300); top = np.zeros(len(X)); sure = np.zeros(len(X)); see = []; solid = len(kind) > 0 and (kind == 3).all()      # 머리띠의 무늬는 여러 장을 섞으면 옅어진다
        for mir in (False, True) if use is None else (False,):
            f = np.array([-1, 1, 1]) if mir else 1; X_, N_ = X * f, N * f; L_ = N_ if NL is None else NL * f; ok0 = np.ones(len(X), bool) if not mir else X[:, 0] < .004
            for i, p, a, sd, z, low, sk in (fr if use is None else fr[use]):
                m = rot(*p[:3]); cs = -(N_ @ m.T)[:, 1]; k = np.flatnonzero((cs > np.where(kind == 3, .06, .22)) & ok0); q = proj(X_[k] * 1e3, p); s = lambda v, o=1: nd.map_coordinates(v, [q[:, 1], q[:, 0]], order=o, mode="nearest")
                g = (q[:, 2] < s(z, 0) + 2.0) & (s(sd) < -np.where(cs[k] < .6, 6.0, 2.6)) & (q[:, 1] < H - 2); k, q = k[g], q[g]; c0 = cs[k] - (float(cfg["turn"].get("mirror", .25)) if mir else 0) + (.006 if i == 0 and not mir else 0)
                if i == 0 and not mir and not solid: xy = near_xy(q); col = np.stack([nd.map_coordinates(big[..., c] - bigl[..., c], xy, order=1, mode="nearest") for c in range(3)], 1)
                else: col = np.stack([nd.map_coordinates(a[..., c] - low[..., c], [q[:, 1], q[:, 0]], order=1, mode="nearest") for c in range(3)], 1)
                lw = np.stack([nd.map_coordinates(low[..., c], [q[:, 1], q[:, 0]], order=1, mode="nearest") for c in range(3)], 1); full = col + lw
                t_ = nd.map_coordinates(sk, [q[:, 1], q[:, 0]], order=1, mode="nearest"); g = (kind[k] == 3) | (full[:, 0] - full[:, 2] > 14) & ((kind[k] != 1) | (t_ < 1.5)); k, col, lw, c0 = k[g], col[g], lw[g], c0[g]; lg = LIT.gain(L_[k], p, i, kind[k] != 0); col, lw = col / lg, lw / lg; see.append((k, lw, col, c0)); top[k] = np.maximum(top[k], c0); sure[k] = np.maximum(sure[k], c0 + (float(cfg["turn"].get("mirror", .25)) - .25 if mir else 0))      # 배경이 비친 화소는 버린다
        for k, lw, col, c0 in see:
            for e, (v, sh) in enumerate(((lw, 60.0 if solid else 9.0), (col, 400.0))): w = np.exp((c0 - top[k]) * sh) * np.clip((c0 + .05) / .3, .01, 1); num[e, k] += v * w[:, None]; den[e, k] += w
        return num[0] / den[0][:, None], num[1] / den[1][:, None], sure
    unit = lambda v: v / (np.linalg.norm(v, axis=1)[:, None] + 1e-9)
    def apply(img, size, uv, X, N, tone, near=False, mark=False, use=None, flow=None, cloth=False, NL=None):
        g = GL(size, size, 1); tid, bc = texels(g, uv, size); y, x = np.nonzero(tid >= 0); t, w = tid[y, x], bc[y, x][..., None]; Xt, Nt = (X[t] * w).sum(1), (N[t] * w).sum(1); Nt /= np.linalg.norm(Nt, axis=1)[:, None] + 1e-9
        k = Xt[:, 2] > 1.33; y, x, Xt, Nt = y[k], x[k], Xt[k], Nt[k]; kd = (img[y, x, 3] > 235).astype(int) if mark else np.full(len(y), 3 if cloth else 1); lo, hi, top = paint(Xt, Nt, kd, use, None if NL is None else unit((NL[t] * w).sum(1)[k])); c = np.clip((top - (.06 if cloth else .20)) / (.06 if cloth else .20), 0, 1) * np.clip((Xt[:, 2] - 1.33) / (.005 if mark else .06), 0, 1); c = c * c * (3 - 2 * c)
        col = np.where((top > .1)[:, None], lo + hi, 0)      # 낮은 결은 여러 장을 넓게 섞고, 잔결은 가장 정면인 장에서 가져온다
        old = img[y, x, :3].astype(float); seen = c > .95
        if near and seen.any():
            m_ = np.zeros((size, size), bool); m_[y[seen], x[seen]] = True; f = np.zeros((size, size, 3)); f[y[seen], x[seen]] = col[seen]; nd_ = np.zeros((size, size), bool); nd_[y[c < 1], x[c < 1]] = True; old = fold(f, m_, nd_)[y, x]
        elif flow:
            full = np.zeros((size, size, 3)); full[y[seen], x[seen]] = col[seen]; ij = np.zeros((size, size), bool); ij[y[seen], x[seen]] = True; a, b, w_, h_ = reg("fall"); f = strands(full, ij, flow); img[b:b + h_, a:a + w_, :3] = f; old = img[y, x, :3].astype(float); u_, v_ = (x - a) / w_, (y - b) / h_; m_ = np.minimum(u_, 1 - u_); s_ = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1)); c = c * s_((flow["u"][1] + .06 - m_) / .08) * s_((flow["v"][1] + .02 - v_) / .05) * s_((v_ - flow["v"][0] + .03) / .03) * s_((m_ - flow["u"][0] + .025) / .03)
        elif seen.sum() > 100 and tone:                       # 보이지 않는 곳은 전의 색의 평균과 폭을 보이는 곳에 맞춘다
            m0, s0, m1, s1 = old[seen].mean(0), old[seen].std(0), col[seen].mean(0), col[seen].std(0); old = np.clip((old - m0) / s0 * s1 + m1, 0, 255)
            A = np.zeros((4, size, size)); A[3, y[seen], x[seen]] = 1; B = np.zeros((4, size, size)); B[3] = A[3]
            for q in range(3): A[q, y[seen], x[seen]] = col[seen, q]; B[q, y[seen], x[seen]] = old[seen, q]
            f, h = (np.stack([nd.gaussian_filter(v, 40) for v in Z]) for Z in (A, B)); w = f[3][y, x]; g = np.stack([(f[q] - h[q])[y, x] / (w + 1e-3) for q in range(3)], 1); old = np.clip(old + g * np.clip(w / .05, 0, 1)[:, None], 0, 255)
        if cloth: m_ = np.median(col[seen], 0); k_ = float(cfg["hair"]["crown"].get("contrast", 1)); col = (col - m_) * k_ + m_ + float(cfg["hair"]["crown"].get("dark", 0))      # 무늬의 흰 실이 번져 바탕이 옅어진 만큼
        img[y, x, :3] = (col * c[:, None] + old * (1 - c[:, None])).clip(0, 255); print("칠한 화소 %d, 영상에서 보인 몫 %.2f" % (len(y), seen.mean()), flush=True); return tid >= 0
    if only == "tex": return
    if only != "hair":
        skin = np.asarray(Image.open(os.path.join(work, "skin.png")).convert("RGBA")).copy(); st, su = tx["skin_t"], tx["skin_uv"]; NL = light.even(cfg, work, V, st) if LIT.on else None; Nv = R.vnormals(V, tp.tris[tp.tri_group == 0]); Nv = calm(Nv, tp.tris[tp.tri_group == 0], hz["hairy"].astype(bool), V) if crown else Nv; k = V[st][:, :, 2].min(1) > 1.33; g_ = GL(skin.shape[0], skin.shape[0], 1); td, bc_ = texels(g_, su, skin.shape[0]); bald = (td >= 0) & ~(hz["hairy"][st].any(1))[np.maximum(td, 0)] & ((V[st][:, :, 2].max(1) < 1.50) & (np.abs(V[st][:, :, 0]).max(1) < .066))[np.maximum(td, 0)]; clean(skin, cfg, bald); ok = apply(skin, skin.shape[0], su[k], V[st[k]], Nv[st[k]], True, mark=True, NL=None if NL is None else NL[k])
        ear_decal(cfg, b, V, tp, tx, skin, next(q for q in fr if q[0] == cfg["turn"]["ear"]["frame"]), fr[0], Nv, NL); behind_ear(cfg, V, b["v0"], skin, st, su, td, bc_, next(q for q in fr if q[0] == cfg["turn"]["ear"]["frame"])); nostril(skin, st, su, td, bc_, V, Nv, cfg["turn"]["nostril"]["box"], big, fr[0][1], NL); mouth(skin, st, su, td, bc_, V, tp.tris[tp.tri_group == 0], cfg["turn"]["lips"]["paint"], cfg["turn"]["lips"]["line"], big, fr[0][1], Nv, NL); finish(cfg, V, b["v0"], skin, st, td, bc_)
        skin[..., :3] = np.where((td >= 0)[..., None], skin[..., :3], fill(skin[..., :3], td >= 0, 7))
        skin = eye_tone(cfg, work, out, skin); Image.fromarray(skin).save(os.path.join(work, "skin.png"))
        if only == "skin": return
    hair = np.asarray(Image.open(os.path.join(work, "hair.png")).convert("RGBA").resize((hs, hs))).copy(); ha = hair[..., 3].copy(); hair[reg("inner")[1]:, reg("inner")[0]:, 3] = 255; done = np.zeros((hs, hs), bool); hair[:, :, 3] = np.where(hair[:, :, 3] > 127, 255, 0) if crown else hair[:, :, 3]
    def soft(n, t):
        for _ in range(24):
            m = np.zeros_like(n)
            for a, b_ in ((0, 1), (1, 2), (2, 0)): np.add.at(m, t[:, a], n[t[:, b_]]); np.add.at(m, t[:, b_], n[t[:, a]])
            n = n * 2 + m; n /= np.linalg.norm(n, axis=1)[:, None] + 1e-9
        return n
    def tr(g):
        v, t = hz[g + ".v"], hz[g + ".t"]; n = R.vnormals(v, t)
        if "front.v" in hz.files and g in ("fall", "front"):     # 흘러내린 머리의 겉과 목 옆의 앞면은 한 겉면이므로, 만나는 가장자리의 법선도 함께 셈한다
            a, c_ = hz["fall.v"], hz["front.v"]; va = np.concatenate([a, c_]); ta = np.concatenate([hz["fall.t"][~inn], hz["front.t"] + len(a)]); _, w = np.unique(np.round(va * 1e5).astype(int), axis=0, return_inverse=True); w = w.ravel(); vw = np.zeros((w.max() + 1, 3)); vw[w] = va; tw = w[ta]; nw = R.vnormals(vw, tw)
            for _ in range(6):
                m = np.zeros_like(nw)
                for i, j in ((0, 1), (1, 2), (2, 0)): np.add.at(m, tw[:, i], nw[tw[:, j]]); np.add.at(m, tw[:, j], nw[tw[:, i]])
                nw = nw * 2 + m; nw /= np.linalg.norm(nw, axis=1)[:, None] + 1e-9
            N = nw[w]; N = N[len(a):] if g == "front" else N[:len(a)]; return v[t], (N[t] if g == "front" else np.where(inn[:, None, None], soft(n, t)[t], N[t]))
        if g == "fall": n = soft(n, t)
        return v[t], n[t]
    x, n_ = tr("fall"); done |= apply(hair, hs, tx["fall.uv"][~inn], x[~inn], n_[~inn], True, flow=cfg["turn"]["flow"]); a_, b_, w_, h_ = reg("inner"); xi, ni = x[inn], n_[inn]
    g_ = GL(hs, hs, 1); done |= texels(g_, tx["fall.uv"][inn], hs)[0] >= 0; x, n_ = tr("braid_l"); done |= apply(hair, hs, tx["braid_l.uv"], x, n_, True, True)
    if crown: x, n_ = tr("braid_r"); done |= apply(hair, hs, tx["braid_r.uv"], x, n_, True, True)
    if crown:
        x, n_ = tr("knot")
        for k in (~right("knot"), right("knot")): done |= apply(hair, hs, tx["knot.uv"][k], x[k], n_[k], True, True, cloth=True)      # 머리띠
    hair[..., :3] = fill(hair[..., :3], done); raw = hair.copy(); edge_shade(hair, cfg["turn"]["lining"]["edge"])
    # 안쪽 면은 자리가 좁아서 한 화소가 1.2 mm였다. 그림을 두 배로 키우고, 안쪽에는 겉면의 가닥을 그만큼 더 촘촘히 넣는다
    m2 = 2 // SCALE; HS = hs * m2; a_, b_, w_, h_ = (v * m2 for v in (a_, b_, w_, h_)); big_ = np.asarray(Image.fromarray(hair).resize((HS, HS), Image.LANCZOS)).copy(); big_[b_:b_ + h_, a_:a_ + w_, :3] = lining(raw, a_, b_, w_, h_, cfg["turn"]["lining"]); hair = big_
    q = inner_seen(tx["fall.uv"][inn], xi, ni, P, TT, cam, out, big, HS, cfg["turn"]["lining"]["seen"], hair[..., :3]); hair[b_:b_ + h_, a_:a_ + w_, :3] = q[b_:b_ + h_, a_:a_ + w_]
    if "front.v" in hz.files:                                    # 목 옆의 앞면: 왼쪽을 칠하면 오른쪽이 거울로 함께 쓴다
        x, n_ = tr("front")
        for k, nm in ((~right("front"), "front"), (right("front"), "front.r"))[:1 + crown]:
            a_, b_, w_, h_ = (2 * v for v in REG[nm]); r = np.s_[b_:b_ + h_, a_:a_ + w_]
            if crown:      # 영상의 몇 장을 그대로 비춘다. 보이지 않는 곳의 바탕은 겉면의 가닥을 눕혀 쓴다
                q, f_, e_, g_ = reg("fall"); hair[r][..., :3] = np.asarray(Image.fromarray(np.rot90(hair[f_ + g_ // 4:f_ + 3 * g_ // 4, q + e_ // 3:q + 2 * e_ // 3, :3]).copy()).resize((w_, h_), Image.BOX)); o_ = dict(cfg["turn"]["lining"]["seen"], **cfg["turn"]["front"]["seen"]); o_["frames"] = o_["frames"][:1 if nm.endswith("r") else None]; q = inner_seen(tx["front.uv"][k], x[k], n_[k], P, TT, cam, out, big, HS, o_, hair[..., :3], False, (ear_t, reach)); m_ = texels(GL(HS, HS, 1), tx["front.uv"][k], HS)[0] >= 0; hair[r][..., :3] = fill(q[r], m_[r], 8); hair[r][..., 3] = 255; continue
            on = apply(hair, HS, tx["front.uv"][k], x[k], n_[k], True, True); hair[r][..., :3] = fill(mend(hair[r][..., :3], on[r], cfg["turn"]["front"]["mend"]), on[r], 8); hair[r][..., 3] = 255
    x, y, w_, h_ = (2 * v for v in LASH); hair[y:y + h_, x:x + w_] = (*cfg["lash"]["color"], 255)
    Image.fromarray(hair).save(os.path.join(work, "hair.png"))


if __name__ == "__main__":
    main()
