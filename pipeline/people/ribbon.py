"""가까이서 찍은 사진에서 무늬를 짠 띠를 오려 곧게 펴고, 머리띠와 깃에 제 해상도로 입힌다(영주의 아내).

영상과 전신 그림에서 옮긴 띠는 무늬가 뭉개지고 테두리에 머리카락의 색이 섞여서, 게임에서 검은 테와 뭉툭한 노란 띠로 보였다.

- 머리띠: 사진에서 띠의 안쪽과 바깥쪽 가장자리를 각도마다 찾고, 머리띠의 그물을 사진에 비춰 같은 각도의 무늬를 옮긴다.
- 깃의 금띠: 사진의 한 도막을 펴서 옷의 텍스처에 크게 두고, 깃을 따라 두른 얇은 띠의 그물(export.py가 만든다)에 앞뒤로 뒤집어 잇는다.

쓰는 법: python3 pipeline/people/ribbon.py <설정> <머리의 작업 폴더>      머리띠를 hair.png에 칠한다. 다시 불러도 결과가 같다
설정은 ribbon이다.
"""
import os
import sys

import numpy as np
from scipy import ndimage as nd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..", ".."); sys.path[:0] = [HERE, os.path.join(HERE, "turn")]


def lab(a):
    from skimage import color
    return color.rgb2lab(a)


def photo(cfg):
    from PIL import Image
    return np.asarray(Image.open(os.path.join(ROOT, cfg["ribbon"]["photo"])).convert("RGB")).astype(np.float32) / 255


def sample(im, x, y):
    return np.stack([nd.map_coordinates(im[..., i], [y, x], order=3, mode="nearest", prefilter=True) for i in range(3)], -1).clip(0, 1)


def run(on, at):
    """켜진 화소의 이어진 도막 가운데 at에 가장 가까운 것의 양 끝."""
    e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); a, b = e[::2], e[1::2]
    if not len(a): return None
    i = np.argmin(np.maximum(np.maximum(a - at, at - b), 0) - 1e-3 * (b - a)); return a[i], b[i]


def steady(x, y, deg):
    """튀는 값을 버리며 다항식에 맞춘다."""
    k = np.isfinite(y); u = lambda q: (q - x.mean()) / np.ptp(x) * 2
    for _ in range(6): p = np.polyfit(u(x[k]), y[k], deg); r = np.abs(np.polyval(p, u(x)) - y); k = np.isfinite(y) & (r < max(3 * np.nanmedian(r[k]), 1.0))
    return lambda q: np.polyval(p, u(q)), float(np.median(r[k])), float(k.mean())


def mirror_ends(t, span, w):
    """앞뒤로 뒤집어 이어도 무늬가 어긋나지 않는 두 자리: 그 자리의 양옆이 거울처럼 같은 곳."""
    g = t @ [0.3, 0.59, 0.11]; g = nd.gaussian_filter(g - nd.uniform_filter(g, (1, 61)), 1.0); c = np.full(g.shape[1], -1.0)
    for i in range(w, g.shape[1] - w): a, b = g[:, i - w:i][:, ::-1], g[:, i:i + w]; c[i] = (a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1e-9)
    best = (-9, 0, 0)
    for i in range(w, g.shape[1] - w):
        for j in range(i + span[0], min(i + span[1], g.shape[1] - w)):
            if c[i] + c[j] > best[0]: best = (c[i] + c[j], i, j)
    return best[1], best[2], c


def collar(cfg):
    """사진의 깃에서 금띠를 펴서 [폭, 길이]로 돌려준다. 앞뒤로 뒤집어 이을 수 있게 거울이 되는 두 자리에서 자른다. (무늬, 화소/mm)"""
    c = cfg["ribbon"]["collar"]; im = photo(cfg); q = lab(im); gold = nd.binary_closing(nd.gaussian_filter(((q[..., 2] > c["gold"][0]) & (q[..., 0] < c["gold"][1]) & (q[..., 2] > 1.15 * q[..., 1])).astype(float), 1.5) > .5, iterations=4)
    x0, x1 = c["x"]; xs = np.arange(x0, x1, 2.0); up, lo = [], []; mid = int(c["mid"][0]); at = {mid: c["mid"][1]}; got = {}
    for d in (1, -1):
        y = c["mid"][1]
        for x in range(mid, x1 if d > 0 else x0, 2 * d):
            r = run(gold[:, x], y)
            if r and abs((r[0] + r[1]) / 2 - y) < 14 and c["width"][0] < r[1] - r[0] < c["width"][1]: got[x] = r; y = (r[0] + r[1]) / 2
    x = np.array(sorted(got), float); y0, y1 = np.array([got[int(i)] for i in x], float).T; U, e0, k0 = steady(x, y0, 6); D, e1, k1 = steady(x, y1, 6)
    fine = np.linspace(x[0], x[-1], 4000); m = (U(fine) + D(fine)) / 2; s = np.r_[0, np.cumsum(np.hypot(np.diff(fine), np.diff(m)))]; n = int(s[-1]); X = np.interp(np.arange(n), s, fine); Y = (U(X) + D(X)) / 2
    tx, ty = np.gradient(X), np.gradient(Y); l = np.hypot(tx, ty); nx, ny = -ty / l, tx / l; half = np.median((D(X) - U(X)) * (tx / l)) / 2 + c.get("grow", 0); v = np.linspace(-half, half, c["rows"])[:, None]
    t = sample(im, X + nx * v, Y + ny * v); i, j, cc = mirror_ends(t, [int(a * n) for a in c["span"]], c["half"]); print("깃의 금띠: 사진에서 읽은 길이 %d화소, 폭 %.1f, 가장자리의 흔들림 %.1f %.1f, 읽은 몫 %.2f %.2f, 자른 자리 %d~%d(거울의 닮음 %.2f %.2f)" % (n, 2 * half, e0, e1, k0, k1, i, j, cc[i], cc[j]))
    t = t[:, i:j]; g = nd.gaussian_filter1d(t.mean((0, 2)), 40, mode="reflect"); return t * (g.mean() / g)[None, :, None], 2 * half


def head(cfg, work):
    """머리띠를 사진의 무늬로 칠한다."""
    import common
    from PIL import Image
    c = cfg["ribbon"]["head"]; im = photo(cfg); q = lab(im); h = np.load(os.path.join(work, "hair.npz"), allow_pickle=True); tx = np.load(os.path.join(work, "tex.npz")); V = h["knot.v"] * 1e3; uv = np.zeros((len(V), 2)); uv[h["knot.t"].ravel()] = tx["knot.uv"].reshape(-1, 2)
    cam = np.load(os.environ.get("CAM") or os.path.join(ROOT, c["cam"]))["P"][0]; M = np.array(c["photo2frame"]); p = common.proj(V, cam)[:, :2]; p = (p - M[:, 2]) @ np.linalg.inv(M[:, :2]).T; m = cfg["hair"]["crown"]["strips"]; P = p.reshape(2 * m, 8, -1, 2); UV = uv.reshape(2 * m, 8, -1, 2); nu = P.shape[2]
    ox, oy = c["center"]; ang = lambda a: np.degrees(np.arctan2(a[..., 0] - ox, oy - a[..., 1])); rad = lambda a: np.hypot(a[..., 0] - ox, a[..., 1] - oy)
    # 사진의 두 가장자리: 가운데에서 각도마다 바깥으로 나가며 푸른 천이 시작하고 끝나는 곳
    navy = nd.gaussian_filter(((q[..., 2] < c["navy"]) & (q[..., 0] < 62)).astype(float), 2.0) > .3; navy = nd.binary_closing(navy, iterations=9); A = np.arange(-c["reach"], c["reach"] + .1, .5); R = np.arange(c["radius"][0], c["radius"][1], .5); a = np.radians(A)[:, None]; at = [oy - np.cos(a) * R, ox + np.sin(a) * R]
    on = nd.map_coordinates(navy.astype(float), at, order=1) > .5; r0 = np.full(len(A), np.nan); r1 = r0.copy(); mesh = np.interp(A, *(lambda o: (ang(P[:, 3:5].mean(1)).ravel()[o], rad(P[:, 3:5].mean(1)).ravel()[o]))(np.argsort(ang(P[:, 3:5].mean(1)).ravel())))
    for i in range(len(A)):
        r = run(on[i], (mesh[i] - R[0]) / .5)
        if r and c["width"][0] < (r[1] - r[0]) / 2 < c["width"][1]: r0[i], r1[i] = R[0] + r[0] / 2, R[0] + r[1] / 2
    lo, e0, k0 = steady(A, r0, 8); hi, e1, k1 = steady(A, r1, 8); print("머리띠: 가장자리의 흔들림 %.1f %.1f화소, 읽은 몫 %.2f %.2f, 폭의 가운데 %.1f화소 (그물 %.1f)" % (e0, e1, k0, k1, np.nanmedian(r1 - r0), np.median(rad(P[:, 6]) - rad(P[:, 1]))))
    # 앞가장자리를 사진의 안쪽 선까지 넓힌다. 띠의 면을 따라 뻗고, 두피에 묻히지 않게 띄운다
    from scipy.spatial import cKDTree
    import raster as RS
    base = h["knot.v0"].astype(float) if "knot.v0" in h.files else h["knot.v"].astype(float); G = base.reshape(2 * m, 8, -1, 3).copy(); shot = lambda x: (common.proj(x * 1e3, cam)[..., :2] - M[:, 2]) @ np.linalg.inv(M[:, :2]).T; P = shot(G)
    def along(a, z):                                         # 한쪽 끝에서 끝까지 이어진 줄로 펴서 고르게 한다. a: [조각, 칸, ...]
        o = np.empty_like(a)
        for e in (0, 1): l = np.concatenate([a[e + 2 * r][(1 if r else 0):] for r in range(m)]); l = nd.gaussian_filter1d(l, z, axis=0, mode="nearest"); [o.__setitem__(e + 2 * r, l[r * (nu - 1):r * (nu - 1) + nu]) for r in range(m)]
        return o
    f = G[:, 1] - G[:, 3]; f = along(f / (np.linalg.norm(f, axis=-1, keepdims=True) + 1e-9), 3); f /= np.linalg.norm(f, axis=-1, keepdims=True); mm = np.zeros(f.shape[:2])
    for _ in range(6):
        y = shot(G[:, 1] + f * mm[..., None] * 1e-3); d = ang(y); q_ = np.clip(d, -c["reach"] + 6, c["reach"] - 6); per = np.minimum(rad(shot(G[:, 1] + f * (mm[..., None] + 1) * 1e-3)) - rad(y), -1.5); r1 = rad(y); o = np.argsort(d.ravel()); mm = mm + (lo(q_) - np.interp(q_, d.ravel()[o], nd.gaussian_filter1d(r1.ravel()[o], 2))) / per; mm = np.clip(along(mm, 1.2), -2.5, c["widen"])
    G += (1 - np.array([0, 0, .08, .36, .64, .92, 1, 1]))[None, :, None, None] * mm[:, None, :, None] * 1e-3 * f[:, None]
    b = np.load(os.path.join(work, "body_t.npz")); bv = b["v"].astype(float); bn = RS.vnormals(bv, tx["skin_t"]); bn = np.where(np.isfinite(bn), bn, 0); near = np.flatnonzero(bv[:, 2] > 1.5); t_ = cKDTree(bv[near]); up = np.array([.0004, .0010, .0014, .0014, .0010, .0004])
    for _ in range(3):
        x = G[:, 1:7]; e, i = t_.query(x, 6); w = 1 / (e + 2e-3); w /= w.sum(-1, keepdims=True); n_ = (bn[near[i]] * w[..., None]).sum(-2); n_ /= np.linalg.norm(n_, axis=-1, keepdims=True); hgt = ((x - (bv[near[i]] * w[..., None]).sum(-2)) * n_).sum(-1); lift = np.clip(up[None, :, None] - hgt, 0, .004) ; G[:, 1:7] += along((n_ * lift[..., None]).transpose(0, 2, 1, 3), 2).transpose(0, 2, 1, 3)
    e, i = t_.query(G[:, 1], 6); n_ = bn[near[i]].mean(-2); n_ /= np.linalg.norm(n_, axis=-1, keepdims=True); G[:, 0] = G[:, 1] - (.003 * n_ + .0008 * f)      # 접힌 단은 앞가장자리의 바로 밑, 머리 속으로 넣는다; print("머리띠: 앞가장자리를 넓힌 폭(mm) 가운데 %.1f 가장 큰 %.1f" % (np.median(mm), mm.max())); P = shot(G); hz = {a: h[a] for a in h.files}; hz["knot.v0"] = base.astype("f4"); hz["knot.v"] = G.reshape(-1, 3).astype(h["knot.v"].dtype); np.savez(os.path.join(work, "hair.npz"), **hz)
    o = np.argsort(ang(P[:, 1]).ravel()); wide = nd.gaussian_filter1d((rad(P[:, 6]) - rad(P[:, 1])).ravel()[o], 6); seen = ang(P[:, 1]).ravel()[o]; share = lambda d: np.interp(d, seen, wide) / (hi(d) - lo(d))      # 땋은 머리에 가리는 몫까지 셈한, 사진의 폭에 대한 그물의 폭
    # 귀 뒤로 넘어가 사진에서 비스듬히 눌린 끝은, 무늬가 거울처럼 같은 자리에서 뒤집어 잇는다
    flat = lambda d, k: (lambda r, g: sample(im, ox + np.sin(g) * r, oy - np.cos(g) * r))(lo(d) + c["inset"] + (hi(d) - lo(d) - 2 * c["inset"]) * k, np.radians(d)); turn = {}; fine = np.arange(0, c["reach"], .1); K = np.linspace(.12, .88, 40)[:, None]
    for z in (1, -1): g = flat(z * fine[None] + 0 * K, K + 0 * fine[None]) @ [.3, .59, .11]; g = nd.gaussian_filter(g - nd.uniform_filter1d(g, 81, axis=1), 1.5); w = 70; at = np.arange(int(c["turn"][0] * 10), int(c["turn"][1] * 10)); cc = [(lambda a, b: (a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum()))(g[:, i - w:i][:, ::-1], g[:, i:i + w]) for i in at]; turn[z] = at[int(np.argmax(cc))] / 10; print("머리띠: %s쪽은 %.1f도에서 뒤집는다 (거울의 닮음 %.2f)" % ("왼" if z > 0 else "오른", turn[z], max(cc)))
    bright = np.array([np.median(flat(np.full(40, d), K[:, 0]) @ [.3, .59, .11]) for d in A]); bright = nd.gaussian_filter1d(bright, 8); even = lambda d: (np.median(bright[np.abs(A) < 30]) / np.interp(d, A, bright)) ** c["even"]
    H = np.asarray(Image.open(os.path.join(work, "hair.png")).convert("RGBA")).astype(np.float32) / 255; n = H.shape[0]
    q0 = np.array([.02, .05, .11, .37, .63, .89, .95, .98]); w0 = np.array([0, 0, .08, .36, .64, .92, 1, 1])
    for i in range(2 * m):
        u1, v1 = UV[i, -1, -1] * n; u0 = u1 - (UV[i, 0, -1, 0] - UV[i, 0, nu // 2, 0]) * n * (nu - 1) / (nu - 1 - nu // 2); v0 = UV[i, 0, -1, 1] * n; cell = (v1 - v0) / (q0[-1] - q0[0]); x = np.arange(int(np.floor(u0)) - 3, int(np.ceil(u1)) + 4); y = np.arange(int(np.ceil(v0 - q0[0] * cell)), int(np.floor(v1 + (1 - q0[-1]) * cell)) + 1); X, Y = np.meshgrid(x + .5, y + .5)
        s = np.clip((X - u0) / (u1 - u0), 0, 1) * (nu - 1); k = np.interp((Y - v0) / cell + q0[0], q0, w0); row = np.interp(k, w0[1:7], np.arange(1, 7)); pt = np.stack([nd.map_coordinates(P[i, ..., b], [row, s], order=1) for b in (0, 1)], -1); d = ang(pt); f = np.where(d > 0, turn[1], turn[-1]); d = np.where(np.abs(d) > f, np.sign(d) * (2 * f - np.abs(d)), d)
        t = (flat(d, np.minimum(k * share(d), 1)) * even(d)[..., None]).clip(0, 1); q_ = (Y - v0) / cell + q0[0]; e_ = np.clip(np.maximum(.055 - q_, q_ - .95) / .012, 0, 1)[..., None]; t = t * (1 - e_) + np.median(t[(k > 0) & (k < .07)], 0) * .62 * e_; H[y[0]:y[-1] + 1, x[0]:x[-1] + 1, :3] = t; H[y[0]:y[-1] + 1, x[0]:x[-1] + 1, 3] = 1
    Image.fromarray((H * 255 + .5).astype("u1")).save(os.path.join(work, "hair.png"))


def around(cfg, v, t, n, j, w, loop):
    """깃의 가장자리(loop)를 따라 옷의 겉면 위에 얇은 띠의 그물을 두른다. 뼈의 몫은 바로 밑의 천에서 읽어서 함께 움직인다."""
    c = cfg["ribbon"]["collar"]; x0, y0, bw, bh = cfg["atlas"]["cloth"]["ribbon"]; tw, th = cfg["atlas"]["cloth"]["size"]; d0, d1 = c["at"]
    q = np.concatenate([loop, loop[:1]]); l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]; strip, wide = collar(cfg); one = strip.shape[1] / wide * (d1 - d0); k = 2 * max(round(l[-1] / one / 2), 1); seg = c.get("seg", 12); N = k * seg; s = np.arange(4000) / 4000 * l[-1]; q = np.stack([np.interp(s, l, q[:, i]) for i in range(3)], 1); q = nd.gaussian_filter1d(q, 60, axis=0, mode="wrap")
    s = np.arange(N) / N; q = np.stack([np.interp(s * 4000, np.arange(4001), np.r_[q[:, i], q[0, i]]) for i in range(3)], 1); tan = np.roll(q, -1, 0) - np.roll(q, 1, 0); tan /= np.linalg.norm(tan, axis=1, keepdims=True)
    tri = v[t]; near = np.abs(tri.mean(1) - q.mean(0)).max(1) < .16; f = np.flatnonzero(near)
    def onto(p):
        a, b, e = tri[f, 0], tri[f, 1] - tri[f, 0], tri[f, 2] - tri[f, 0]; out = []
        for x in p:
            o = np.argsort(((tri[f].mean(1) - x) ** 2).sum(1))[:60]; A, B, E = a[o], b[o], e[o]; g = x - A; bb, be, ee = (B * B).sum(1), (B * E).sum(1), (E * E).sum(1); gb, ge = (g * B).sum(1), (g * E).sum(1); D = bb * ee - be * be + 1e-18; m1 = (ee * gb - be * ge) / D; m2 = (bb * ge - be * gb) / D
            m1, m2 = np.clip(m1, 0, 1), np.clip(m2, 0, 1); z = np.maximum(m1 + m2, 1); m1, m2 = m1 / z, m2 / z; y = A + B * m1[:, None] + E * m2[:, None]; i = ((y - x) ** 2).sum(1).argmin(); out.append((f[o[i]], 1 - m1[i] - m2[i], m1[i], m2[i]))
        i = np.array([z[0] for z in out], int); b = np.array([z[1:] for z in out]); return (tri[i] * b[..., None]).sum(1), (n[t[i]] * b[..., None]).sum(1), i, b
    ev = c.get("even", 2.5); soft_ = lambda x, r=1.0: nd.gaussian_filter1d(x, ev * r, axis=0, mode="wrap"); p, nn, _, _ = onto(q); nn = soft_(nn, 1.6); nn -= (nn * tan).sum(1, keepdims=True) * tan; nn /= np.linalg.norm(nn, axis=1, keepdims=True); inw = np.cross(nn, tan); inw *= np.sign(((np.array([0, 0, q[:, 2].mean() - .2]) - q) * inw).sum(1, keepdims=True).mean() + 1e-9); P, Nn, J, W = [], [], [], []; rows = ((d0, -.0004), (d0 + .0002, c["lift"]), ((d0 + d1) / 2, c["lift"] * 1.25), (d1 - .0002, c["lift"]), (d1, -.0004))
    for d, h in rows:
        y, m, i, b = onto(q + inw * d); m = soft_(m, 1.2); m /= np.linalg.norm(m, axis=1, keepdims=True); y1 = soft_(y); up = ((y - y1) * m).sum(1); up = nd.gaussian_filter1d(nd.maximum_filter1d(up, 3, mode="wrap"), 1, mode="wrap"); up = np.maximum(up, ((y - y1) * m).sum(1)); P.append(y1 + m * (up + h)[:, None]); Nn.append(m); B = np.zeros((N, 12)); ji = j[t[i]].reshape(N, 12); wi = (w[t[i]] * b[..., None]).reshape(N, 12); jo, wo = np.zeros((N, 4), j.dtype), np.zeros((N, 4), w.dtype)
        for r in range(N): u, z = np.unique(ji[r], return_inverse=True); z = np.bincount(z.ravel(), wi[r]); o = np.argsort(-z)[:4]; jo[r, :len(o)] = u[o]; wo[r, :len(o)] = z[o]
        J.append(jo); W.append(wo / wo.sum(1, keepdims=True))
    fold = lambda a: np.where(np.mod(a, 2) > 1, 2 - np.mod(a, 2), np.mod(a, 2)); m = 1.0; vv = []; g = lambda a: np.concatenate([a, a[:1]]); R = N + 1; v_ = [.0, .02, .5, .98, 1]
    for r in range(5): vv.append(np.stack([np.full(R, (x0 + m + v_[r] * (bw - 2 * m)) / tw), (y0 + m + fold(np.arange(R) / seg) * (bh - 2 * m)) / th], 1))
    P, Nn, J, W = (np.concatenate([g(a) for a in x]) for x in (P, Nn, J, W)); i = np.arange(N); T = np.concatenate([np.concatenate([np.stack([r * R + i, r * R + i + 1, (r + 1) * R + i], 1), np.stack([(r + 1) * R + i, r * R + i + 1, (r + 1) * R + i + 1], 1)]) for r in range(4)])
    z = P[T]; k2 = (np.cross(z[:, 1] - z[:, 0], z[:, 2] - z[:, 0]) * Nn[T].mean(1)).sum(1); T = T[:, ::-1] if np.median(k2) < 0 else T; print("깃의 금띠: 둘레 %.0f mm, 무늬 %d벌, 삼각형 %d" % (l[-1] * 1e3, k, len(T))); return P, Nn, np.concatenate(vv), J, W, T


def stamp(cfg, a, nm):
    """편 금띠를 옷의 텍스처(색, 거칠기, 법선)에 놓는다. a: 0~255."""
    c = cfg["ribbon"]["collar"]; x0, y0, w, h = cfg["atlas"]["cloth"]["ribbon"]; t = collar(cfg)[0]; z = np.stack([nd.zoom(t[..., i], (w / t.shape[0], h / t.shape[1]), order=1) for i in range(3)], -1).transpose(1, 0, 2).clip(0, 1); a = a.astype(np.float32)
    if nm == "cloth":
        l = z ** 2.2; g = l @ [.2126, .7152, .0722]; m = g.mean(); l = (g[..., None] + (l - g[..., None]) * c["tone"][1]) * ((g / m) ** (c["tone"][2] - 1))[..., None] * c["tone"][0]; z = l.clip(0, 1) ** (1 / 2.2); a[y0:y0 + h, x0:x0 + w, :3] = z * 255
    elif nm == "cloth-orm": a[y0:y0 + h, x0:x0 + w, :3] = np.array([255, c.get("rough", .62) * 255, 0])
    else:
        g = nd.gaussian_filter(z @ [.3, .59, .11], .7); gy, gx = np.gradient(g); k = c.get("relief", 5); q = np.stack([-gx * k, -gy * k, np.ones_like(g)], -1); q /= np.linalg.norm(q, axis=-1, keepdims=True); a[y0:y0 + h, x0:x0 + w, :3] = (q * .5 + .5) * 255
    return (a + .5).clip(0, 255).astype("u1")


if __name__ == "__main__":
    import conf
    head(conf.load(sys.argv[1]), sys.argv[2])
