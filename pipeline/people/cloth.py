#!/usr/bin/env python3
"""몸에 드레스 두 겹(속의 긴 드레스, 겉의 어깨끈 드레스)과 브로치, 신발을 입힌다. T 자세에서 만든다.

실행: python3 pipeline/people/cloth.py <설정.json> <출력 폴더>      (fit.py 다음)

방법
1. 속 드레스의 윗부분(어깨, 가슴 위, 소매): 몸의 겉면을 부풀린 뒤, 옷 입은 앞모습의 윤곽에 맞춰 휜다(fit.py와 같은 풀이).
   목둘레와 소맷부리, 겉 드레스에 가리는 아래쪽은 매끈한 선으로 자른다.
2. 겉 드레스와 속 드레스의 치마: 높이마다 몸의 단면을 볼록하게 감싼 고리를, 앞모습의 폭과 옆모습의 두께에 맞춰 늘인다.
   골반 아래는 모서리가 둥근 네모에 가까운 고리로 바꾸고, 그림처럼 앞뒤 판의 모서리에 주름을 하나씩 둔다.
3. 어깨끈: 속 드레스의 겉면을 어깨끈의 자리에서 자른 선을 따라 띠를 놓는다. 브로치: 띠와 드레스가 만나는 자리의 볼록한 타원.
4. 신발: 발을 길이 방향의 단면마다 볼록하게 감싸 발가락 사이를 없애고, 두께만큼 키워서 매끈한 겉면을 뽑는다.

결과: cloth.npz (<부위>.v, .t, .uv(모서리마다, 0~1), .w(정점마다 몸의 뼈에 대한 가중치), .n(보는 방향을 정하는 법선))
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import ConvexHull, cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import conf  # noqa: E402
from stand import recede  # noqa: E402
import fit as FT  # noqa: E402
import measure as MS  # noqa: E402
import pose  # noqa: E402
import raster as R  # noqa: E402

ARM = ("clavicle", "shoulder", "upperarm", "lowerarm", "wrist", "metacarpal", "finger")


def clip(V, T, A, g):
    """g < 0인 쪽을 잘라 낸다. A: 정점마다의 값(가중치 등). 잘린 자리에 새 정점을 넣는다."""
    V, A = list(V), list(A)
    cache, out = {}, []
    def cut(a, b):
        k = (min(a, b), max(a, b))
        if k not in cache:
            t = g[a] / (g[a] - g[b])
            V.append(V[a] * (1 - t) + V[b] * t); A.append(A[a] * (1 - t) + A[b] * t)
            cache[k] = len(V) - 1
        return cache[k]
    for t in T:
        s = g[t] >= 0
        if s.all():
            out.append(tuple(t))
        elif s.any():
            t = np.roll(t, -int(np.flatnonzero(s & ~np.roll(s, 1))[0]))      # 남는 쪽의 첫 정점부터
            if s.sum() == 1:
                out.append((t[0], cut(t[0], t[1]), cut(t[0], t[2])))
            else:
                p, q = cut(t[1], t[2]), cut(t[0], t[2])
                out += [(t[0], t[1], p), (t[0], p, q)]
    V, A, out = np.array(V), np.array(A), np.array(out)
    u, inv = np.unique(out, return_inverse=True)
    return V[u], inv.reshape(-1, 3), A[u]


def refine(V, T, W, near, rounds=2):
    """near(V)가 참인 삼각형의 변을 반으로 나눈다. 둘레의 삼각형도 함께 나눠서 틈이 생기지 않는다."""
    for _ in range(rounds):
        k = near(V)[T].any(1); e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); cut = np.unique(np.concatenate([e[:len(T)][k], e[len(T):2 * len(T)][k], e[2 * len(T):][k]]), axis=0); n = len(V); ix = {tuple(a): n + i for i, a in enumerate(cut)}
        V = np.concatenate([V, V[cut].mean(1)]); W = np.concatenate([W, W[cut].mean(1)]); out = []
        for a, b, c in T:
            m = [ix.get((min(p, q), max(p, q))) for p, q in ((a, b), (b, c), (c, a))]; g = [i for i in range(3) if m[i] is not None]
            if not g: out.append((a, b, c)); continue
            if len(g) == 3: out += [(a, m[0], m[2]), (m[0], b, m[1]), (m[2], m[1], c), (m[0], m[1], m[2])]; continue
            r = g[0] if len(g) == 1 else [i for i in range(3) if m[i] is None][0]; p = [a, b, c]; p = p[r:] + p[:r]; q = m[r:] + m[:r]
            out += [(p[0], q[0], p[2]), (q[0], p[1], p[2])] if len(g) == 1 else [(q[1], p[2], q[2]), (p[0], p[1], q[1]), (p[0], q[1], q[2])]
        T = np.array(out)
    return V, T, W


def chest(P, mask, h, o):
    """가슴 가운데의 앞선을 옆모습의 윤곽에 맞춘다. 가운데에서 가장 많이 옮기고 옆으로 갈수록 덜 옮긴다."""
    H_, W_ = mask.shape; s = R.SPAN * H_ / h; zz = np.arange(o["z"][0], o["z"][1] + 1e-6, .005); row = lambda z: int(round(R.TOP * H_ + (h - z) * s)); want = np.array([(np.flatnonzero(mask[row(z)])[0] - W_ / 2) / s for z in zz]); mid = (np.abs(P[:, 0]) < .02) & (P[:, 1] < 0); a = P[mid]; a = a[np.argsort(a[:, 2])]; have = nd.gaussian_filter1d(np.interp(zz, a[:, 2], a[:, 1]), 1); d = nd.gaussian_filter1d(want + o["ease"] - have, 1.5, mode="nearest"); w = np.clip((o["half"][1] - np.abs(P[:, 0])) / (o["half"][1] - o["half"][0]), 0, 1); w = w * w * (3 - 2 * w)
    k = np.interp(P[:, 2], zz, d, left=0, right=0) * np.clip((P[:, 2] - zz[0]) / .015, 0, 1) * w * np.clip(-P[:, 1] / .03, 0, 1); print("가슴의 앞선: 옮긴 값 %s mm" % (d[::3] * 1e3).round(1).tolist()); return P + k[:, None] * [0, 1, 0]


def crest(P, o):
    """목 옆에서 어깨까지의 윗선을 앞모습의 그림의 높이로 내린다. 천을 매끈하게 펴면서 목과 어깨 사이의 오목한 곳이 떠오른 것을 되돌린다."""
    at = np.array(o["at"]); P = P.copy(); x = np.abs(P[:, 0]); g = np.linspace(at[0, 0], at[-1, 0], 24); low = P[:, 2] < o["top"]; top = nd.gaussian_filter1d(np.array([P[(np.abs(x - a) < .009) & low, 2].max() for a in g]), 1.5, mode="nearest"); k = np.clip((np.interp(g, *at.T) - o["base"]) / (top - o["base"]), .3, 1)
    w = np.clip((x - at[0, 0] + .012) / .012, 0, 1) * np.clip((at[-1, 0] + .015 - x) / .015, 0, 1); f = 1 + (np.interp(x, g, k) - 1) * w; P[:, 2] = np.where((P[:, 2] > o["base"]) & low, o["base"] + (P[:, 2] - o["base"]) * f, P[:, 2]); print("어깨의 윗선: %s -> %s mm" % ((top[::5] * 1e3).round().tolist(), (np.interp(g, *at.T)[::5] * 1e3).round().tolist())); return P


def boundary(T):
    """가장자리의 고리들 (정점 번호의 차례)."""
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    s = set(map(tuple, e.tolist()))
    nx = {a: b for a, b in s if (b, a) not in s}
    loops = []
    while nx:
        a = next(iter(nx)); l = [a]
        while l[-1] in nx:
            b = nx.pop(l[-1])
            if b == l[0]:
                break
            l.append(b)
        loops.append(l)
    return loops


def table(tb, z, k):
    a = np.array(tb, float)
    o = np.argsort(a[:, 0])
    return np.interp(z, a[o, 0], a[o, k])


def section(V, T, z):
    """높이 z의 평면과 만나는 점들 (x, y)."""
    d = V[:, 2] - z
    out = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        i, j = T[:, a], T[:, b]
        m = d[i] * d[j] < 0
        t = (d[i] / (d[i] - d[j] + 1e-12))[m][:, None]
        out.append(V[i[m]][:, :2] * (1 - t) + V[j[m]][:, :2] * t)
    return np.concatenate(out)


def radial(P, c, th):
    """볼록 껍질을 중심 c에서 각도 th로 잰 반지름."""
    h = P[ConvexHull(P).vertices] - c
    a, b = h, np.roll(h, -1, 0)
    d = np.stack([np.sin(th), -np.cos(th)], 1)               # th 0은 앞(-y), 왼쪽(+x)으로 돈다
    r = np.zeros(len(th))
    for p, q in zip(a, b):
        e = q - p
        den = d[:, 0] * e[1] - d[:, 1] * e[0]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (p[0] * e[1] - p[1] * e[0]) / den
            s = (p[0] * d[:, 1] - p[1] * d[:, 0]) / den
        ok = (np.abs(den) > 1e-12) & (t > 0) & (s >= -1e-6) & (s <= 1 + 1e-6)
        r = np.where(ok, np.maximum(r, t), r)
    return r


def rings(V, T, D, th, zs, body_from, shrink=0.0):
    """높이마다의 고리 (행: 높이, 열: 각도). D: 치수표 [z, 반폭, 앞 y, 뒤 y]."""
    out = np.zeros((len(zs), len(th), 3))
    # 몸의 단면의 모양: 높이마다 크기를 1로 맞추고 위아래로 고르게 한다. 천은 가슴 아래의 오목한 곳을 건너뛴다
    zz = np.arange(body_from[0], max(zs[0], body_from[0]) + 0.011, 0.01)
    sh = []
    for z in zz:
        q = section(V, T, z)
        q = np.concatenate([q, q * [-1, 1]]); q = q[np.abs(q[:, 0]) < D["side_limit"]]
        c = np.array([0, (q[:, 1].min() + q[:, 1].max()) / 2])
        q = (q - c) / [np.abs(q[:, 0]).max(), np.ptp(q[:, 1]) / 2]
        sh.append(radial(q, np.zeros(2), th))
    sh = nd.gaussian_filter1d(np.array(sh), D.get("even", 5.0), axis=0, mode="nearest")
    for i, z in enumerate(zs):
        W, F, B = (table(D["size"], z, k) for k in (1, 2, 3))
        W, F, B = W - shrink, F + shrink, B - shrink
        yc = (F + B) / 2 if z < body_from[0] else np.interp(z, body_from, [(F + B) / 2, 0.0])
        # 둥근 네모
        n = np.interp(z, *D["square"])
        cx, cy = np.sin(th), -np.cos(th)
        dy = np.where(cy < 0, yc - F, B - yc)
        r2 = (np.abs(cx / W) ** n + np.abs(cy / dy) ** n) ** (-1 / n)
        P2 = np.stack([cx * r2, cy * r2 + yc], 1)
        # 그림의 주름: 앞뒤 판의 모서리에서 솟았다가 바로 바깥에서 꺼진다
        f = np.interp(z, *D["fold"]["amp"])
        for s in (1, -1):
            for a in D["fold"]["at"]:
                x = np.degrees(np.angle(np.exp(1j * (s * th - np.radians(a)))))
                k = np.exp(-(x / 13) ** 2) - 1.15 * np.exp(-((x - np.sign(90 - a) * 17) / 9) ** 2)
                P2 += np.stack([cx, cy], 1) * (f * k)[:, None]
        k = np.interp(z, body_from, [0, 1])
        if k > 0:
            r1 = np.array([np.interp(z, zz, sh[:, j]) for j in range(len(th))])
            m = D.get("plain", 0.35)                          # 둥근 네모를 조금 섞어 몸의 굴곡을 덜어 낸다
            r1 = r1 * (1 - m) + (np.abs(cx) ** 2.2 + np.abs(cy) ** 2.2) ** (-1 / 2.2) * m
            P1 = np.stack([cx * r1, cy * r1], 1)
            P1 /= np.where(cy[:, None] < 0, [np.abs(P1[:, 0]).max(), -P1[:, 1].min()], [np.abs(P1[:, 0]).max(), P1[:, 1].max()])
            yc = (F + B) / 2
            P1 = np.stack([P1[:, 0] * W, np.where(cy < 0, yc + P1[:, 1] * (yc - F), yc + P1[:, 1] * (B - yc))], 1)
            P2 = P2 * (1 - k) + P1 * k
        out[i, :, :2], out[i, :, 2] = P2, z
    return out


def grid(P, close=True):
    """고리의 격자를 삼각형으로. 이음매의 열은 겹쳐 두 번 넣어 무늬 좌표가 이어지게 한다."""
    n, m = P.shape[:2]
    if close:
        P = np.concatenate([P, P[:, :1]], 1); m += 1
    i, j = np.meshgrid(np.arange(n - 1), np.arange(m - 1), indexing="ij")
    a = (i * m + j).ravel()
    T = np.concatenate([np.stack([a, a + m, a + 1], 1), np.stack([a + 1, a + m, a + m + 1], 1)])
    u, v = np.meshgrid(np.linspace(0, 1, m), np.linspace(0, 1, n))
    if close:                                                 # 세로는 높이에 비례한다
        v = (P[..., 2].max() - P[..., 2]) / np.ptp(P[..., 2])
    return P.reshape(-1, 3), T, np.stack([u.ravel(), v.ravel()], 1)


def upper(tp, V, cfg, cc, masks):
    """속 드레스의 윗부분."""
    c = cc["shift"]
    F = FT.Fitter(tp, V, cfg["height"])
    N = R.vnormals(V, F.T)
    F.V0 = V + N * c["ease"]
    # 겨드랑이와 가슴의 굴곡을 천이 가로지른다: 넓게 다듬되 몸 안으로 들어가지 않는다
    D = np.maximum(np.asarray(F.A.sum(1)).ravel(), 1)[:, None]
    P = F.V0.copy()
    for _ in range(c["relax"]):
        P = P + 0.5 * (F.A @ P / D - P)
        d = ((P - V) * N).sum(1)
        P += N * np.maximum(c["ease"] * 0.7 - d, 0)[:, None]
    F.V0 = F.V = P
    con = {}
    p, n = FT.contour(masks["front"], masks["front"].shape[0], cfg["height"])
    ax = np.abs(p[:, 0])
    q = c.get("outline", {"x": [0.125, 0.615], "z": 1.18, "side": [0.18, 1.22], "chest": [1.27, 1.352], "skip": 0.12})      # 윤곽을 맞추는 범위(m)
    k = (ax > q["x"][0]) & (ax < q["x"][1]) & (p[:, 1] > q["z"]) & ~((ax < q["side"][0]) & (p[:, 1] < q["side"][1]))
    con["front"] = (p[k], n[k])
    p, n = FT.contour(masks["left"], masks["left"].shape[0], cfg["height"])
    k = (p[:, 0] < 0) & (p[:, 1] > q["chest"][0]) & (p[:, 1] < q["chest"][1])
    con["left"] = (p[k], n[k])
    arm = np.asarray(sum(tp.w[:, i] for i, b in enumerate(tp.bones) if b.startswith(("wrist", "meta", "finger")))) > 0.4
    skip = {"front": arm | (np.abs(P[:, 0]) < q["skip"]), "left": (np.abs(P[:, 0]) > 0.02)}
    for it in range(c["iterations"]):
        lam = c["smooth"][0] * (c["smooth"][1] / c["smooth"][0]) ** (it / (c["iterations"] - 1))
        rows, msg = [], []
        for v in ("front", "left"):
            r, res = FT.silhouette_rows(F, v, *con[v], skip[v], maxd=0.06, near=0.004, face=0.5)
            rows.append(r); msg.append("%s %d점 중앙 %.1f mm" % (v, len(res), np.median(res) * 1e3))
        F.V = F.V0 + F.solve(rows, lam)
    print("속 드레스의 윗부분:", " | ".join(msg))
    P = F.V
    # 소매의 두께: 높이가 늘어난 만큼 앞뒤로도 늘린다
    x = np.abs(P[:, 0])
    for sd in (1, -1):
        m = (P[:, 0] * sd > 0.19)
        b = np.clip(((P[:, 0] * sd) - 0.16) / 0.02, 0, 40)
        bins = np.arange(0, 30)
        zc, yc, k = np.zeros(30), np.zeros(30), np.ones(30)
        for q in bins:
            e = m & (np.abs(b - q) < 1.2) & ~arm
            if e.sum() < 6:
                continue
            zc[q], yc[q] = (P[e, 2].max() + P[e, 2].min()) / 2, (P[e, 1].max() + P[e, 1].min()) / 2
            k[q] = np.clip(np.ptp(P[e, 2]) / (np.ptp(P[e, 1]) + 1e-9) * c["round"], 1, 1.6)
        good = zc > 0
        kk = np.interp(b, bins[good], nd.gaussian_filter1d(k[good], 2)); yy = np.interp(b, bins[good], yc[good])
        w = np.clip(((P[:, 0] * sd) - 0.17) / 0.06, 0, 1) * m
        P[:, 1] += (P[:, 1] - yy) * (kk - 1) * w
    # 몸 안으로 들어간 곳을 밀어낸다
    d = ((P - V) * N).sum(1)
    P += N * np.maximum(0.003 - d, 0)[:, None]
    P = F.symm(P - V) + V
    # 자르기: 목둘레, 소맷부리, 아래
    P0, T, W = P, F.T, tp.w.astype(float)
    if "back" in c: P0 = P = P + np.clip((P[:, 1:2] - 0.02) / 0.05, 0, 1) * np.clip((0.2 - np.abs(P[:, :1])) / 0.05, 0, 1) * [0, c["back"], 0]
    if "front" in c: P0 = P = chest(P, masks["left"], cfg["height"], c["front"])
    rd = cfg.get("join", {}).get("body", {}).get("round")
    if rd: P0 = P = recede(P, rd, 0.004)
    if "crest" in c: P0 = P = crest(P, c["crest"])
    nk = np.array(c["neck"], float)                          # [방위각(앞 0, 옆 90, 뒤 180), 높이]
    az = np.degrees(np.arctan2(np.abs(P[:, 0]), -(P[:, 1] - c["neck_y"])))
    if "neck_x" in c and c["neck_x"].get("curve"):           # 점과 점 사이를 곧은 선이 아니라 매끈한 곡선으로 잇는다
        from scipy.interpolate import PchipInterpolator
        at = {k: PchipInterpolator(*np.array(c["neck_x"][k], float).T, extrapolate=False) for k in ("front", "back")}; bent = lambda k, x: at[k](np.clip(x, *at[k].x[[0, -1]]))
    else: bent = lambda k, x: np.interp(x, *np.array(c["neck_x"][k]).T)
    line = lambda V: np.where(V[:, 1] < c["neck_y"], bent("front", np.abs(V[:, 0])), bent("back", np.abs(V[:, 0]))) if "neck_x" in c else np.interp(np.degrees(np.arctan2(np.abs(V[:, 0]), -(V[:, 1] - c["neck_y"]))), nk[:, 0], nk[:, 1])      # 깃의 높이: 방위각이나, 앞과 뒤의 가로 자리로 적는다
    if c.get("fine"):                                         # 깃의 선이 큰 삼각형에서 꺾이지 않게, 선에 가까운 곳을 잘게 나눈다
        edge_ = lambda V: (np.abs(V[:, 0]) < 0.13) & (np.abs(line(V) - V[:, 2]) < 0.03)
        P0, T, W = refine(P0, T, W, edge_, c["fine"])
    P, T, W = clip(P0, T, W, np.where(np.abs(P0[:, 0]) < 0.16, line(P0) - P0[:, 2], 1))
    P, T, W = clip(P, T, W, c["cuff"] - np.abs(P[:, 0]))
    # 겉 드레스의 윗단에서 조금 아래까지만 남긴다
    tz = np.array(cc["dress"]["top"], float)
    az = np.degrees(np.arctan2(np.abs(P[:, 0]), -(P[:, 1] + 0.01)))
    P, T, W = clip(P, T, W, np.where(np.abs(P[:, 0]) < 0.19, P[:, 2] - np.interp(az, tz[:, 0], tz[:, 1]) + c["under"], 1))
    l = largest(T)
    T = T[l]; u, inv = np.unique(T, return_inverse=True)
    return P[u], inv.reshape(-1, 3), W[u]


def largest(T):
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components as cc
    n = T.max() + 1
    A = sp.coo_matrix((np.ones(len(T) * 2), (np.r_[T[:, 0], T[:, 1]], np.r_[T[:, 1], T[:, 2]])), (n, n))
    _, l = cc(A, False)
    k = np.bincount(l[T[:, 0]]).argmax()
    return l[T[:, 0]] == k


def body_weights(tp, V, P, no=()):
    """가장 가까운 몸의 정점들의 가중치."""
    ok = np.ones(len(tp.bones), bool)
    for i, b in enumerate(tp.bones):
        if b.startswith(no):
            ok[i] = False
    use = tp.body[tp.w[tp.body][:, ok].sum(1) > 0.9]
    d, i = cKDTree(V[use]).query(P, k=6)
    k = 1 / (d + 0.01) ** 2
    w = (tp.w[use][i] * k[..., None]).sum(1) * ok
    return w / w.sum(1, keepdims=True)


def ribbon(V, T, x0, half, lo_front, lo_back, lift, rows):
    """겉면을 x = 상수의 평면으로 자른 선(앞에서 어깨를 넘어 뒤로)을 따라 놓는 띠."""
    out = []
    for x in np.linspace(x0 - half, x0 + half, 4):
        d = V[:, 0] - x
        P = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            i, j = T[:, a], T[:, b]
            m = d[i] * d[j] < 0
            t = (d[i] / (d[i] - d[j]))[m][:, None]
            P.append(V[i[m]] * (1 - t) + V[j[m]] * t)
        P = np.unique(np.concatenate(P).round(6), axis=0)
        c = np.array([P[:, 1].mean(), 1.20])
        a = np.arctan2(P[:, 1] - c[0], P[:, 2] - c[1]); o = np.argsort(a)
        P, a = P[o], a[o]
        # 볼록하게: 천의 띠는 오목한 곳을 건너뛴다
        q = np.stack([P[:, 1], P[:, 2]], 1)
        h = np.sort(ConvexHull(q).vertices)
        q = q[h]
        n = np.stack([np.gradient(q[:, 1]), -np.gradient(q[:, 0])], 1) * -1
        n /= np.linalg.norm(n, axis=1)[:, None]
        q = q + n * lift
        l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
        t = np.linspace(0, l[-1], 400)
        y, z = np.interp(t, l, q[:, 0]), np.interp(t, l, q[:, 1])
        top = np.argmax(z)
        i0 = np.flatnonzero(z[:top] < lo_front)[-1] if (z[:top] < lo_front).any() else 0
        i1 = top + (np.flatnonzero(z[top:] < lo_back)[0] if (z[top:] < lo_back).any() else len(z) - top - 1)
        k = np.linspace(i0, i1, rows)
        out.append(np.stack([np.full(rows, x), np.interp(k, np.arange(400), y), np.interp(k, np.arange(400), z)], 1))
    G = np.stack(out, 1)                                      # (rows, 4, 3)
    return G


def shoe(tp, V, cc):
    """왼발(+x)의 신발. 발의 방향으로 자른 단면을 볼록하게 감싼다."""
    from skimage.measure import marching_cubes
    c = cc["shoe"]
    foot = np.asarray(sum(tp.w[:, i] for i, b in enumerate(tp.bones) if b.endswith(".L") and b.startswith(("foot", "toe")))) > 0.3
    p = V[(V[:, 0] > 0.02) & (V[:, 2] < c["top"] + 0.05)]
    f = V[foot & (V[:, 2] < 0.10)]
    heel, tip = f[np.argmax(f[:, 1])], f[np.argmin(f[:, 1])]
    a = np.array([tip[0] - heel[0], tip[1] - heel[1]]); a /= np.linalg.norm(a)
    ang = np.arctan2(a[0], -a[1])
    M = np.array([[np.cos(ang), np.sin(ang), 0], [-np.sin(ang), np.cos(ang), 0], [0, 0, 1]])   # 발끝이 -y를 향하게 돌린다
    o = np.array([p[:, 0].mean(), 0, 0])
    q = (p - o) @ M.T; Tq = (V - o) @ M.T
    h = 0.0025
    lo, hi = q.min(0) - 0.03, q.max(0) + 0.03
    lo[2], hi[2] = -0.02, c["top"] + 0.03
    n = np.ceil((hi - lo) / h).astype(int)
    gx, gy, gz = (lo[i] + h * np.arange(n[i]) for i in range(3))
    solid = np.zeros(n, bool)
    t = tp.tris[(tp.tri_group == 0) & (V[tp.tris].mean(1)[:, 0] > 0.02) & (V[tp.tris].mean(1)[:, 2] < c["top"] + 0.05)]
    from matplotlib.path import Path
    def slab(P2, A, B):
        g = Path(P2[ConvexHull(P2).vertices])
        a, b = np.meshgrid(A, B, indexing="ij")
        return g.contains_points(np.stack([a.ravel(), b.ravel()], 1)).reshape(a.shape)
    low = c["instep"]
    for j, y in enumerate(gy):                                # 발등과 발가락: 앞뒤로 자른 단면
        s = section(Tq[:, [0, 2, 1]], t, y)
        s = s[s[:, 1] < low]
        if len(s) > 5:
            solid[:, j] |= slab(s, gx, gz)
    for k, z in enumerate(gz):                                # 발목: 높이로 자른 단면
        if z < low - 0.03 or z > hi[2]:
            continue
        s = section(Tq, t, z)
        if len(s) > 5:
            solid[:, :, k] |= slab(s, gx, gy)
    side = np.concatenate([section(Tq[:, [1, 2, 0]], t, x) for x in gx[(gx > f_mid(q, tip, heel, M, o) - 0.03) & (gx < f_mid(q, tip, heel, M, o) + 0.03)]])
    side = side[side[:, 1] < c["ankle"]]                      # 발목 앞에서 발끝까지 곧은 선으로 잇는다. 가죽은 발등의 오목한 곳을 건너뛴다
    prof = slab(side, gy, gz)
    foot2 = solid.any(2)                                      # 위에서 본 발의 모양 안에서만
    wide = nd.distance_transform_edt(foot2) * h
    for k, z in enumerate(gz):
        if z < c["ankle"]:
            top = np.clip((z - 0.03) / 0.06, 0, 1) * 0.020    # 위로 갈수록 좁아진다
            solid[:, :, k] |= prof[None, :, k] & (wide > top)
    sd = nd.distance_transform_edt(solid) - nd.distance_transform_edt(~solid)
    shaft = np.clip((gz - 0.07) / 0.05, 0, 1)[None, None] * c["shaft"]
    sd = sd * h + c["thick"] + shaft
    toe = np.clip((gy.min() + 0.03 + 0.055 - gy) / 0.055, 0, 1)
    sd = sd + toe[None, :, None] * c["toe"]
    sd = nd.gaussian_filter(sd, (3.0, 3.2, 2.4))
    sd = np.minimum(sd, gz[None, None])                       # 바닥은 평평하다
    sd = nd.gaussian_filter(sd, 0.6)
    v, t, _, _ = marching_cubes(sd, 0.0004, spacing=(h, h, h))
    v = v + lo
    t = t[:, ::-1]
    cen = v[t]
    vol = np.einsum("ij,ij->i", np.cross(cen[:, 0], cen[:, 1]), cen[:, 2]).sum()
    if vol < 0:
        t = t[:, ::-1]
    v = v @ M + o
    return v, t


def tuck(P, H, th, top):
    """속 드레스의 정점이 겉 드레스의 안쪽 3.5 mm에 있게 한다. 윗단 위로는 갈수록 풀어 준다."""
    P = P.copy()
    m = H.shape[1]
    c = np.array([0.0, (H[:, :, 1].max() + H[:, :, 1].min()) / 2])
    a = np.mod(np.arctan2(P[:, 0], -(P[:, 1] - c[1])), 2 * np.pi)
    ang = np.mod(np.arctan2(H[..., 0], -(H[..., 1] - c[1])), 2 * np.pi)
    rad = np.hypot(H[..., 0], H[..., 1] - c[1])
    for i in np.flatnonzero((np.abs(P[:, 0]) < 0.185) & (P[:, 2] < 1.33)):
        # 이 정점의 방향에서 가까운 두 열
        d = np.abs(np.angle(np.exp(1j * (ang[0] - a[i])))); j = np.argsort(d)[:2]
        w = d[j[::-1]] / (d[j].sum() + 1e-9)
        t = float((top[j] * w).sum())
        r = sum(np.interp(min(P[i, 2], t), H[::-1, q, 2], rad[::-1, q]) * k for q, k in zip(j, w))
        lim = r - 0.0035 + max(P[i, 2] - t, 0) * 1.6
        q = P[i, :2] - c; n = np.linalg.norm(q)
        if n > lim:
            P[i, :2] = c + q * lim / n
    return P


def f_mid(q, tip, heel, M, o):
    """신발의 가운데 선의 x (발의 방향으로 돌린 좌표)."""
    return float((((tip + heel) / 2 - o) @ M.T)[0])


def cuffs(P, T, W, cu, deep=(0.66, 0.03)):
    """소맷부리의 안쪽: 가장자리에서 안으로 접혀 들어가 팔을 감싸는 고리."""
    v, t, w, n = [], [], [], 0
    for l in boundary(T):
        q = P[l]
        if np.abs(np.abs(q[:, 0]) - cu).max() > 0.004:
            continue
        c = q.mean(0) if deep[0] > 0.6 else (q.max(0) + q.min(0)) / 2; s = np.sign(c[0]); m = len(l)
        a = (q if deep[0] > 0.6 else c + (q - c) * 0.94) + [-s * 0.004, 0, 0]; b = c + (q - c) * deep[0] - [s * deep[1], 0, 0]
        v += [q, c + (a - c) * [1, 0.94, 0.94], b]; w += [W[l]] * 3
        for i in range(m):
            j = (i + 1) % m
            for k in (0, 1):
                a0, b0 = n + k * m, n + (k + 1) * m
                t += [(a0 + j, a0 + i, b0 + i), (a0 + j, b0 + i, b0 + j)]
        n += 3 * m
    return np.concatenate(v), np.array(t), np.concatenate(w)


def decimate(v, t, n, W=None):
    """Blender의 줄이기로 삼각형 n개 가까이로 줄인다."""
    import bpy
    me = bpy.data.meshes.new("m"); me.from_pydata(v.tolist(), [], t.tolist())
    ob = bpy.data.objects.new("m", me); bpy.context.scene.collection.objects.link(ob)
    md = ob.modifiers.new("d", "DECIMATE"); md.ratio = n / len(t); md.use_collapse_triangulate = True
    e = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    v2 = np.array([x.co[:] for x in e.vertices]); t2 = np.array([f.vertices[:] for f in e.polygons])
    bpy.data.objects.remove(ob)
    return v2, t2


def main():
    cfg = conf.load(sys.argv[1]); out = sys.argv[2]
    cc = cfg["cloth"]
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
    V = np.load(os.path.join(out, "body_t.npz"))["v"]
    T = tp.tris[tp.tri_group == 0]
    masks = {}
    for v in ("front", "left"):
        m = MS.silhouette(os.path.join(ROOT, cc["images"][v]), (0.32, 0.44) if v == "front" else None)
        if v == "front":
            s = MS.signed(m); m = (s + s[:, ::-1]) / 2 > 0
        masks[v] = m
    S = {}
    def put(name, v, t, uv, w):
        S[name + ".v"], S[name + ".t"], S[name + ".uv"], S[name + ".w"] = v, t, uv, w.astype("f4")
        print("%-8s 정점 %5d 삼각형 %5d" % (name, len(v), len(t)))
    # ---- 속 드레스의 윗부분
    P, TT, W = upper(tp, V, cfg, cc, masks)
    put("shift", P, TT, None_uv(TT), W)
    q = cuffs(P, TT, W, cc["shift"]["cuff"], *([cc["shift"]["cuff_in"]] if "cuff_in" in cc["shift"] else []))
    put("cuffs", q[0], q[1], None_uv(q[1]), q[2])
    # ---- 겉 드레스
    D = cc["dress"]
    arm = np.asarray(sum(tp.w[:, i] for i, b in enumerate(tp.bones) if b.startswith(ARM[2:]))) > 0.35
    torso = T[~arm[T].any(1)]
    m = D["columns"]
    th = np.arange(m) / m * 2 * np.pi + np.pi                 # 이음매는 뒤의 가운데
    zs = np.array(D["rows"], float)
    G = rings(V, torso, D, th, zs, D["body_from"])
    tz = np.array(D["top"], float)
    a = np.abs(np.degrees(np.angle(np.exp(1j * th))))
    top = np.interp(a, tz[:, 0], tz[:, 1])
    H = np.zeros((len(zs), m, 3))
    for j in range(m):                                        # 열마다 윗단까지로 높이를 다시 나눈다
        k = zs[-1] + (zs - zs[-1]) * (top[j] - zs[-1]) / (zs[0] - zs[-1])
        o = np.argsort(zs)
        H[:, j] = np.stack([np.interp(k, zs[o], G[o, j, q]) for q in range(3)], 1)
    rd = cfg.get("join", {}).get("body", {}).get("round")
    if rd: H = recede(H.reshape(-1, 3), rd, 0.0).reshape(H.shape)
    # 겉 드레스의 모양은 그림에서 읽었으니 그대로 두고, 그 밑의 속 드레스를 안으로 넣는다
    P = tuck(P, H, th, top)
    S["shift.v"] = P
    v, t, uv = grid(H)
    put("dress", v, t, uv[t], body_weights(tp, V, v, ARM[2:]))
    # ---- 속 드레스의 치마
    U = cc["under"]
    G = rings(V, torso, {**D, **U}, th, np.array(U["rows"], float), D["body_from"], 0.0)
    v, t, uv = grid(G)
    put("under", v, t, uv[t], body_weights(tp, V, v, ARM[2:]))
    # ---- 어깨끈
    K = cc["strap"]
    for sd, s in (("l", 1), ("r", -1)):
        G = ribbon(P, TT, s * K["x"], K["half"], K["front"], K["back"], K["lift"], K["rows"])
        if s < 0:
            G = G[:, ::-1]
        if "back_wide" in K:                                  # 등 쪽의 끈은 더 넓다
            k = np.clip((G[:, :1, 1] - K["back_wide"][0]) / 0.06, 0, 1); G[..., 0] = s * K["x"] + (G[..., 0] - s * K["x"]) * (1 + (K["back_wide"][1] - 1) * k)
        v, t, uv = grid(G, close=False)
        nn = R.vnormals(v, t)
        if (nn[:, 2] * (v[:, 2] - 1.3)).sum() < 0:
            t = t[:, ::-1]
        put("strap_" + sd, v, t, uv[t], body_weights(tp, V, v, ARM[2:]))
    # ---- 브로치
    B = cc["brooch"]
    dv, dt = S["dress.v"], S["dress.t"]
    allv = np.concatenate([dv, S["strap_l.v"], S["strap_r.v"]])
    for sd, s in (("l", 1), ("r", -1)):
        c = np.array([s * B["at"][0], 0, B["at"][1]])
        near = allv[(np.hypot(allv[:, 0] - c[0], allv[:, 2] - c[2]) < 0.045) & (allv[:, 1] < 0)]
        A = np.c_[near[:, 0] - c[0], near[:, 2] - c[2], np.ones(len(near))]
        k = np.linalg.lstsq(A, near[:, 1], rcond=None)[0]     # 그 자리의 겉면에 맞춘 평면 y = ax + bz + c
        k[0] *= B.get("turn", 0.6)
        lift = (A @ k - near[:, 1]).max()
        n = np.array([k[0], -1, k[1]]); n /= np.linalg.norm(n)
        ex = np.array([1, k[0], 0]); ex /= np.linalg.norm(ex); ez = np.cross(ex, n) * 1.0
        if ez[2] < 0:
            ez = -ez
        c[1] = k[2] - lift * B.get("out", 0.55)
        nr, ns_ = 5, 18
        r = np.array([0, 0.42, 0.72, 0.92, 1.0]); hgt = np.array([1.0, 0.86, 0.55, 0.24, -0.12]) * B["height"]
        ph = np.arange(ns_) / ns_ * 2 * np.pi
        v = [c + n * hgt[0]]; uv = [(0.5, 0.5)]
        for i in range(1, nr):
            for f in ph:
                v.append(c + ex * np.cos(f) * r[i] * B["size"][0] + ez * np.sin(f) * r[i] * B["size"][1] + n * hgt[i])
                uv.append((0.5 + 0.5 * r[i] * np.cos(f), 0.5 - 0.5 * r[i] * np.sin(f)))
        t = [(0, 1 + (j + 1) % ns_, 1 + j) for j in range(ns_)]
        for i in range(nr - 2):
            a0, b0 = 1 + i * ns_, 1 + (i + 1) * ns_
            for j in range(ns_):
                j2 = (j + 1) % ns_
                t += [(a0 + j, a0 + j2, b0 + j), (a0 + j2, b0 + j2, b0 + j)]
        v, t, uv = np.array(v), np.array(t), np.array(uv)
        if (R.vnormals(v, t)[0] * n).sum() < 0:
            t = t[:, ::-1]
        w = np.repeat(body_weights(tp, V, c[None], ARM[1:]), len(v), 0)
        put("brooch_" + sd, v, t, uv[t], w)
    # ---- 브로치 사이의 구슬 줄과 은화
    if "beads" in cc:
        E = cc["beads"]; px = R.SPAN * 1728 / cfg["height"]; cam = cc["camera"]; tr = cKDTree(dv[dv[:, 1] < 0][:, [0, 2]]); dd = dv[dv[:, 1] < 0]; v, t, n = [], [], 0
        for kind, row in [("bead", q) for r in E["rows"] for q in r] + [("coin", q) for q in E["coins"]]:
            x, z, r = (row[0] - 1152) / px, cfg["height"] - (row[1] - R.TOP * 1728) / px, row[2] / px; y = -0.14
            for _ in range(3):                                # 그림의 원근을 풀어 천의 겉면 위에 놓는다
                f = cam["distance"] / (cam["distance"] + y); X, Z = x, cam["height"] + (z - cam["height"]) / f
                d, i = tr.query([X, Z], 4); k = 1 / (d + 0.004); y = (dd[i, 1] * k).sum() / k.sum() - (r * 0.8 if kind == "bead" else 0.0035 + E.get("coin_lift", 0.0))
            c = np.array([X, y, Z]); m = 6 if kind == "bead" else 12; a = np.arange(m) / m * 2 * np.pi
            if kind == "bead":
                g = [c + [0, -r, 0]] + [c + [r * np.sin(p) * np.cos(b), -r * np.cos(p), r * np.sin(p) * np.sin(b)] for p in (0.9, 1.75) for b in a] + [c + [0, r * 0.8, 0]]
                q = [(0, 1 + i, 1 + (i + 1) % m) for i in range(m)] + [w for i in range(m) for w in ((1 + i, 1 + m + i, 1 + (i + 1) % m), (1 + (i + 1) % m, 1 + m + i, 1 + m + (i + 1) % m))] + [(1 + 2 * m, 1 + m + (i + 1) % m, 1 + m + i) for i in range(m)]
            else:
                g = [c + [0, -0.0012, 0]] + [c + [r * np.cos(b), -0.0008, r * np.sin(b)] for b in a] + [c + [r * np.cos(b), 0.0014, r * np.sin(b)] for b in a]
                q = [(0, 1 + i, 1 + (i + 1) % m) for i in range(m)] + [w for i in range(m) for w in ((1 + i, 1 + m + i, 1 + (i + 1) % m), (1 + (i + 1) % m, 1 + m + i, 1 + m + (i + 1) % m))]
            v += g; t += [tuple(w + n for w in b) for b in q]; n += len(g)
        v, t = np.array(v), np.array(t); c = v[t[0]].mean(0); t = t[:, ::-1] if R.vnormals(v, t)[0][1] > 0 else t
        d, i = cKDTree(S["dress.v"]).query(v, 3); k = 1 / (d + 0.004); k /= k.sum(1, keepdims=True); put("beads", v, t, None_uv(t), (S["dress.w"][i] * k[..., None]).sum(1))
    # ---- 신발
    v, t = shoe(tp, V, cc)
    v, t = decimate(v, t, cc["shoe"]["triangles"])
    t = t[(v[t][:, :, 2] < cc["shoe"]["top"]).any(1)]
    lw = [i for i, b in enumerate(tp.bones) if b.endswith(".L")]
    w = body_weights(tp, V, v)
    if "move" in cc["shoe"]: v = v * cc["shoe"].get("scale", [1, 1, 1]) + cc["shoe"]["move"]      # 그림의 신발의 자리와 크기로
    put("shoe_l", v, t, None_uv(t), w)
    mir = [tp.bones.index(b[:-2] + (".R" if b.endswith(".L") else ".L")) if b.endswith((".L", ".R")) else i for i, b in enumerate(tp.bones)]
    put("shoe_r", v * [-1, 1, 1], t[:, ::-1], None_uv(t), w[:, mir])
    np.savez(os.path.join(out, "cloth.npz"), **S)


def None_uv(t):
    return np.zeros((len(t), 3, 2))


if __name__ == "__main__":
    main()
