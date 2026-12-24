"""정수리를 넘어 두른 굵은 땋은 머리, 그 앞의 비단 머리띠, 땋은 머리 뒤로 흘러내리는 머리(영주의 아내).

hair.py가 설정에 hair.crown이 있으면 부른다. 묶음의 이름은 다른 인물과 같다: braid_l과 braid_r은 땋은 머리의 두 반쪽, knot은 머리띠,
fall은 흘러내리는 머리다. 설정의 곡선 넷(front, back: 머리띠의 앞뒤 가장자리, rear: 땋은 머리의 뒤 가장자리, top: 마루)은 정수리의
가운데에서 왼쪽 귀까지의 점이고(m), 도는 영상의 여러 장에서 읽어 함께 푼 것이다.
"""
import numpy as np
from scipy import ndimage as nd
from scipy.interpolate import CubicSpline
from scipy.spatial import cKDTree

import hair as H
import raster as R

norm = lambda v: v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)
smooth = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def curve(c, name):
    """0(정수리)..1(끝)을 받아 점을 주는 매끄러운 곡선. 정수리에서 좌우가 거울이라 기울기가 이어진다."""
    p = np.array(c[name], float); t = np.array(c["at"], float); q = CubicSpline(np.r_[-t[1], t], np.concatenate([p[1:2] * [-1, 1, 1], p])); return lambda s: q(np.asarray(s) * t[-1])


def seater(V, T, idx):
    """머리의 겉면에서 off만큼 떨어진 곳에 점을 놓는 함수. 점과 법선을 준다."""
    N = R.vnormals(V, T); N = np.where(np.isfinite(N), N, 0); tree = cKDTree(V[idx])

    def seat(p, off):
        d, i = tree.query(p, k=8); k = 1 / (d + 2e-3); k /= k.sum(1, keepdims=True); n = norm((N[idx[i]] * k[..., None]).sum(1)); c = (V[idx[i]] * k[..., None]).sum(1)
        return p + n * (off - ((p - c) * n).sum(1))[:, None], n
    return seat


def meet(V, T, idx, P, off, w, r):
    """겉면을 법선을 따라 밀어서, 점 P가 겉면에서 off만큼 떠 있게 한다."""
    N = R.vnormals(V, T); N = np.where(np.isfinite(N), N, 0); V = V.copy(); A = np.exp(-((P[:, None] - P[None]) ** 2).sum(-1) / (2 * r * r)) + .15 * np.eye(len(P)); hi = idx[w[idx] > 0]; K = np.exp(-((V[hi][:, None] - P[None]) ** 2).sum(-1) / (2 * r * r))
    for _ in range(3):
        d, i = cKDTree(V[idx]).query(P, k=6); k = 1 / (d + 2e-3); k /= k.sum(1, keepdims=True); n = norm((N[idx[i]] * k[..., None]).sum(1)); h = ((P - (V[idx[i]] * k[..., None]).sum(1)) * n).sum(1) - off; V[hi] += N[hi] * (K @ np.linalg.solve(A, h) * w[hi])[:, None]
    return V


def band(c, seat):
    """머리띠: 한 무늬의 길이마다 잘라서, 조각마다 같은 그림 한 칸을 쓴다. 두께가 있어 보이게 가장자리를 안으로 접는다."""
    f, b = curve(c, "front"), curve(c, "back"); s = np.linspace(-1, 1, 201) * c["band_end"]; m = np.array([1, 1, 1]); at = lambda q, s: q(np.abs(s)) * np.stack([np.where(s < 0, -1, 1), np.ones(len(s)), np.ones(len(s))], 1)
    mid = (at(f, s) + at(b, s)) / 2; L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(mid, axis=0), axis=1))]; n = max(1, int(round(L[-1] / 2 / c["repeat"]))) * 2; E = np.linspace(0, L[-1], n + 1); V, T, U = [], [], []; k = 0; w = np.array([0, 0, .08, .36, .64, .92, 1, 1]); lift = np.array([-.0035, .0004, .0014, .0018, .0018, .0014, .0004, -.0035]) + c["band_lift"]; nu, nw = 9, len(w)
    for a, e in zip(E[:-1], E[1:]):
        t = np.interp(np.linspace(a, e, nu), L, s); F, B = at(f, t), at(b, t); fade = smooth(1 - np.abs(t) / c["band_end"], 0, .05)
        P = np.stack([seat(F + (B - F) * q, h * fade - .002 * (1 - fade))[0] for q, h in zip(w, lift)], 0); V.append(P.reshape(-1, 3)); T.append(H.grid_tris(nu, nw)[:, ::-1] + k); k += nu * nw; U.append(np.stack(np.meshgrid(np.linspace(0, 1, nu), w), -1).reshape(-1, 2))
    return outward(dict(v=np.concatenate(V), t=np.concatenate(T), uv=np.concatenate(U)))


def loose(uv):
    """윤곽에 맞춘 옮김을 얼마나 따를지: 땋은 머리 밑의 뿌리는 그대로 두고, 아래로 갈수록 다 따른다."""
    return smooth(uv[:, 1], .03, .22)


def outward(g, c=np.array([0, .01, 1.57])):
    """겉면이 머리의 가운데에서 바깥을 보게 한다."""
    v, t = g["v"], g["t"]; q = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]); g["t"] = t[:, ::-1] if ((v[t].mean(1) - c) * q).sum() < 0 else t; return g


def plait(p, n, width, height, lobes, sides, amp, slant, tip):
    """세 가닥으로 땋은 머리의 왼쪽 반. 가닥이 좌우에서 번갈아 넘어와 가운데에서 만나는 모양을 높이로 만든다. uv는 (둘레, 길이)."""
    seg = len(p); s = np.linspace(0, 1, seg); _, n, b = H.frames(p, n); a = np.linspace(-.35, np.pi + .35, sides); u = np.cos(a); end = smooth(1 - s, 0, tip) * .8 + .2; w, h = width * (.55 + .45 * end), height * end
    ph = lobes * s[:, None] + np.where(u >= 0, 0, .5) + slant * np.abs(u); x = 2 * np.abs(ph - np.floor(ph) - .5); lob = np.sqrt(np.clip(1 - .92 * x * x, 0, 1)); lob = lob - lob.mean(); edge = 1 + amp * lob * np.abs(u) ** 1.5; top = 1 + 1.5 * amp * lob - .10 * np.exp(-(u / .14) ** 2)
    P = p[:, None] + b[:, None] * (np.sign(u) * np.abs(u) ** .9 * (w / 2)[:, None] * edge)[..., None] + n[:, None] * (np.sign(np.sin(a)) * np.abs(np.sin(a)) ** .75 * h[:, None] * top)[..., None]
    return outward(dict(v=P.reshape(-1, 3), t=H.grid_tris(sides, seg), uv=np.stack([np.tile(np.linspace(0, 1, sides), seg), np.repeat(s, sides)], 1)))


def fall(cfg, V, T, seat):
    """땋은 머리 밑에서 나와 정수리와 뒤통수를 덮고 등으로 흘러내리는 머리. 아래쪽의 단면은 다른 인물과 같은 방법으로 만든다."""
    c = cfg["hair"]["crown"]; up = c["over"]; lo, li, u = H.fall(cfg, V, T, None, nv=H.NV - up["rows"], raw=True); f, b = curve(c, "back"), curve(c, "rear"); s = np.abs(u); e = 1 - np.clip(s, 0, 1)
    q = np.clip(s / up["side"], 0, 1) * c["braid_end"]; root = (f(q) * .35 + b(q) * .65) * np.stack([np.where(u < 0, 1, -1), np.ones(len(u)), np.ones(len(u))], 1); k = np.clip((s - up["side"]) / (1 - up["side"] + 1e-9), 0, 1)[:, None]; root = root * (1 - k) + (np.array([up["front"]]) * np.stack([np.where(u < 0, 1, -1), np.ones(len(u)), np.ones(len(u))], 1)) * k
    O = np.array(up["center"], float); A, B = norm(root - O), norm(lo[0] - O); w = np.arccos(np.clip((A * B).sum(1), -1, 1)); ra, rb = np.linalg.norm(root - O, axis=1), np.linalg.norm(lo[0] - O, axis=1); n = up["rows"]; out, inn = [], []
    for j in range(n):
        t = j / n; d = norm(A * np.sin((1 - t) * w)[:, None] / np.sin(w)[:, None] + B * np.sin(t * w)[:, None] / np.sin(w)[:, None]); p = O + d * (ra + (rb - ra) * t)[:, None]; th = np.interp(t, up["t"], up["thick"]); a, _ = seat(p, th * (up["edge"] + (1 - up["edge"]) * smooth(e, 0, .25))); g = smooth(t, up["join"], 1); a = a * (1 - g) + p * g; out.append(a); i, _ = seat(p, -.003 + th * .2 * t); inn.append(i * (1 - g) + (li[0] * t + root * (1 - t)) * g if g > 0 else i)
    out, inn = np.concatenate([np.array(out), lo]), np.concatenate([np.array(inn), li]); m = n + 3
    for _ in range(up["calm"]):                                 # 위와 아래가 만나는 줄을 고른다
        for g in (out, inn): g[n - 5:m + 2] += .5 * smooth(1 - np.abs(np.arange(n - 5, m + 2) - n + .5) / 6, 0, 1)[:, None, None] * ((g[n - 6:m + 1] + g[n - 4:m + 3]) / 2 - g[n - 5:m + 2])
    v = np.r_[0, np.cumsum(np.linalg.norm(np.diff(out[:, len(u) // 2], axis=0), axis=1))]; return H.sheet(out, inn, u, v / v[-1])


def build(cfg, V, T, body, hairy, depth):
    c = cfg["hair"]["crown"]; head = body[V[body, 2] > 1.5]; f, b = curve(c, "front"), curve(c, "back"); s = np.linspace(0, c["band_end"], 26); P = np.concatenate([f(s), b(s), (f(s) + b(s)) / 2]); P = np.concatenate([P, P[P[:, 0] > .004] * [-1, 1, 1]])
    V = meet(V, T, head, P, c["under"], np.where(hairy, np.clip(depth / .012, 0, 1), 0), c["spread"]); seat = seater(V, T, head[hairy[head]])
    # 위의 seat는 귓바퀴를 뺀 머리의 겉면이다. 귓바퀴까지 넣으면 귀 뒤의 머리카락이 구겨진다
    G = {"fall": fall(cfg, V, T, seat)}
    if "warp" in cfg["hair"]: G["fall"]["v"] = G["fall"]["v"] + H.warp(G["fall"]["v"], cfg["hair"]["warp"]) * loose(G["fall"]["uv"])[:, None]
    s = np.linspace(0, 1, c["seg"]) * c["braid_end"]; b_, r_, t_ = b(s), curve(c, "rear")(s), curve(c, "top")(s); gap = c["gap"]; mid = b_ + (r_ - b_) * (.5 + gap / 2); p, n = seat(mid, -.001); p[0, 0] = 0; n = norm(nd.gaussian_filter1d(n * [1, 1, 1], 4, axis=0, mode="nearest")); n[0, 0] = 0; h = np.maximum(((t_ - p) * n).sum(1), .008); w = np.linalg.norm(r_ - b_, axis=1) * (1 - gap); g = nd.gaussian_filter1d(np.stack([w, h]), 3, axis=1, mode="nearest"); print("땋은 머리의 폭(mm)", (g[0][::c["seg"] // 6] * 1e3).round(1).tolist(), "높이", (g[1][::c["seg"] // 6] * 1e3).round(1).tolist())
    G["braid_l"] = plait(p, n, g[0], g[1], c["lobes"], c["sides"], c["amp"], c["slant"], c["tip"]); G["braid_r"] = dict(v=G["braid_l"]["v"] * [-1, 1, 1], t=G["braid_l"]["t"][:, ::-1], uv=G["braid_l"]["uv"]); G["knot"] = band(c, seat); return V, G
