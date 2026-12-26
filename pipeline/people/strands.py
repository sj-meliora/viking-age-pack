#!/usr/bin/env python3
"""흘러내린 머리를 몸에 맞게 늘어뜨리고, 매끈한 윤곽을 가는 머리카락 다발로 푼다.

stand.py가 부른다(설정의 join.hair). 머리의 폴더에 있는 머리카락은 도는 영상에 맞춘 것이라 이 몸의 어깨를 모른다. 그래서
1. 앞쪽의 줄이 어깨 앞으로 넘어오지 않게, 높이마다 정한 자리보다 뒤로 민다(옆모습의 그림에서 읽은 머리의 앞선).
2. 겉면에 가려진 안쪽 면은 겉면보다 위에서 끝낸다. 옆에서 뭉툭한 끝이 보이지 않는다.
3. 겉면을 따라 내려오는 가는 다발을 얹는다. 다발은 물결치면서 겉면에서 조금씩 떨어지고, 끝이 저마다 다른 높이에서 가늘어진다.
   색은 그 자리의 머리카락의 텍스처를 그대로 읽는다.
다발은 fall의 정점과 삼각형의 뒤에 붙이고, 원래의 격자의 정점 수를 fall.grid에 적는다.
"""
import numpy as np
from scipy import ndimage as nd


def drape(hz, o):
    v = hz["fall.v"].astype(float); n = len(v) // 2; uv = hz["fall.uv"]; nu = len(np.unique(uv[:n, 0])); G = [v[:n].reshape(-1, nu, 3).copy(), v[n:].reshape(-1, nu, 3).copy()]
    zz, yy = np.array(o["front"])[::-1].T; y0 = np.interp(G[0][..., 2], zz, yy); s = o["soft"]
    for i, g in enumerate(G):
        b = np.interp(g[..., 2], zz, yy) + (0 if i == 0 else 0.004); b = np.where(g[..., 2] > zz[-1], -1, b); d = (b - g[..., 1]) / s; g[..., 1] += np.where(b > -.9, s * np.logaddexp(0, d), 0) * np.clip((zz[-1] - g[..., 2]) / .03, 0, 1)
    if "flare" in o:                                         # 어깨 위에서 옆으로 퍼지는 폭
        for g in G:
            k = np.interp(g[..., 2], *np.array(o["flare"])[::-1].T)
            if "flare_from" in o:                            # 땋은 머리에 붙은 윗단은 그대로 두고 아래로 가면서 바꾼다. 윗단까지 좁히면 땋은 머리와의 사이가 벌어져 배경이 비친다
                d = np.cumsum(np.r_[np.zeros((1, g.shape[1])), np.linalg.norm(np.diff(g, axis=0), axis=2)], 0); w = np.clip((d - o["flare_from"][0]) / o["flare_from"][1], 0, 1); k = 1 + (k - 1) * w * w * (3 - 2 * w)
            g[..., 0] *= k
    z = G[1][..., 2]; t, k = o["inner"]; G[1][..., 2] = np.where(z < t, t + (z - t) * k, z)
    from scipy.spatial import cKDTree
    N = outward(G[0]).reshape(-1, 3); A, B = G[0].reshape(-1, 3), G[1].reshape(-1, 3); w = np.clip((t + .06 - B[:, 2]) / .03, 0, 1)      # 줄인 안쪽 면이 겉면을 뚫지 않게 안으로 민다
    for _ in range(3): d, i = cKDTree(A).query(B, k=6); q = ((B[:, None] - A[i]) * N[i]).sum(2).max(1); B = B - N[i[:, 0]] * (np.clip(q + o.get("under", .004), 0, .03) * w)[:, None]
    G[1] = B.reshape(G[1].shape)
    hz["fall.v"] = np.concatenate([g.reshape(-1, 3) for g in G]).astype(hz["fall.v"].dtype); return G[0], uv[:n].reshape(-1, nu, 2)


def outward(G):
    """겉면의 격자의 바깥쪽 법선."""
    N = np.cross(np.gradient(G, axis=1), np.gradient(G, axis=0)); N /= np.linalg.norm(N, axis=2, keepdims=True) + 1e-12; return N * (np.sign((N * (G - np.array([0, .03, 0]) * [0, 1, 0])).sum(2).mean()) or 1)


def tufts(G, U, o, seed=5):
    """겉면의 격자를 따라 내려오는 다발. 위쪽은 겉면에 붙고 아래로 갈수록 떨어진다."""
    rng = np.random.default_rng(seed); nr, nc = G.shape[:2]; N = outward(G)
    V, T, Q = [], [], []; n = 0; m = o["points"]; at = lambda A, r, c: np.stack([nd.map_coordinates(A[..., i], [r, c], order=1, mode="nearest") for i in range(A.shape[2])], 1)
    Gc = np.gradient(G, axis=1); quiet = o.get("quiet")
    side = rng.random(o["count"]) < o["edge"]; col = np.where(side, np.where(rng.random(o["count"]) < .5, rng.random(o["count"]) ** 1.5 * nc * .16, nc - 1 - rng.random(o["count"]) ** 1.5 * nc * .16), rng.random(o["count"]) * (nc - 1))
    for c in col:
        mid = np.clip((min(c, nc - 1 - c) / nc - .12) / .15, 0, 1); r0 = (rng.uniform(*o["from"]) * (1 - mid) + rng.uniform(*o["from_back"]) * mid) * nr; r1 = min(nr - 1, r0 + rng.uniform(*o["length"]) * nr); r = np.linspace(r0, r1, m); s = np.linspace(0, 1, m); drift = np.cumsum(rng.normal(0, .35, m)); drift -= drift[0]; cc = np.clip(c + drift, 0, nc - 1); p = at(G, r, cc); nn = at(N, r, cc); nn /= np.linalg.norm(nn, axis=1, keepdims=True); d = np.gradient(p, axis=0); d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-9; sd = np.cross(d, nn); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        ph = rng.uniform(0, 6.3); wl = rng.uniform(*o["wave"]); a = o["amp"] * rng.uniform(.6, 1.3); lift = o["lift"][0] + o["lift"][1] * (1 - .55 * mid) * rng.uniform(.3, 1.2) * s ** 1.6; env = np.clip(s / .25, 0, 1)
        if quiet: q = np.clip((quiet[1] - p[:, 2]) / (quiet[1] - quiet[0]), 0, 1); env = env * q; lift = o["lift"][0] + (lift - o["lift"][0]) * q      # 귀 둘레에서는 겉면에 붙는다
        wave = a * env * np.sin(2 * np.pi * L / wl + ph); gc = at(Gc, r, cc); per = (gc * sd).sum(1); per = np.where(np.abs(per) < 2e-4, np.copysign(2e-4, per + 1e-12), per)      # 한 칸이 옆으로 가는 거리(m)
        p = p + nn * (lift + a * .5 * env * np.sin(2 * np.pi * L / wl + ph + 1.3))[:, None] + sd * wave[:, None]; over = max(0, rng.uniform(*o["over"])) * np.clip((s - .7) / .3, 0, 1) ** 1.5; p[:, 2] -= over
        w = o["width"] * rng.uniform(.6, 1.3) * np.clip(s / .15, .25, 1) * np.clip((1 - s) / .35, .06, 1) ** .7; d = np.gradient(p, axis=0); d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-9; sd = np.cross(d, nn); sd /= np.linalg.norm(sd, axis=1, keepdims=True) + 1e-9
        rg = p + nn * w[:, None] * .45; A = np.stack([p - sd * w[:, None], rg, p + sd * w[:, None]], 1); V.append(A.reshape(-1, 3)); rr = np.minimum(r, o["clear"] * nr); Q.append(np.stack([at(U, rr, np.clip(cc + (wave + k * w) / per, 0, nc - 1)) for k in (-1, 0, 1)], 1).reshape(-1, 2).clip(0, 1))      # 다발이 놓인 바로 그 자리의 색을 읽는다. 겉면에 붙은 동안에는 보이지 않고 윤곽에서만 드러난다
        for i in range(m - 1):
            for j in (0, 1): e = n + i * 3 + j; T += [(e, e + 1, e + 3), (e + 1, e + 4, e + 3)]
        n += 3 * m
    V, T, Q = np.concatenate(V), np.array(T), np.concatenate(Q); f = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); g = V[T].mean(1) - np.array([0, .03, 0]); g[:, 2] = 0
    if (f * g).sum() < 0: T = T[:, ::-1]
    return V, T, Q


def follow(hz, before):
    """목 옆의 앞면(front)의 바깥 가장자리를, 뒤로 밀린 흘러내린 머리에 다시 붙인다."""
    from scipy.spatial import cKDTree
    n = len(before); F = hz["front.v"].astype(float); A = F.reshape(-1, 10, 3); D = hz["fall.v"][:n].astype(float) - before; t = cKDTree(before); d, i = t.query(A[:, [0, -1]].reshape(-1, 3), k=4); d, i = d.reshape(-1, 2, 4), i.reshape(-1, 2, 4); e = int(np.median(d[:, 1, 0]) < np.median(d[:, 0, 0])); w = 1 / (d[:, e] + 1e-4); w /= w.sum(1, keepdims=True); m = (D[i[:, e]] * w[..., None]).sum(1)
    m = nd.gaussian_filter1d(m.reshape(2, -1, 3), 1.0, axis=1, mode="nearest").reshape(-1, 3); k = np.linspace(0, 1, 10) if e else np.linspace(1, 0, 10); A += m[:, None] * k[None, :, None]; hz["front.v"] = A.reshape(-1, 3).astype(hz["front.v"].dtype); print("목 옆의 머리를 흘러내린 머리에 붙임: 가장 많이 옮긴 폭 %.1f mm" % (np.linalg.norm(m, axis=1).max() * 1e3))


def loosen(hz, o):
    before = hz["fall.v"].astype(float).copy(); G, U = drape(hz, o)
    if "front.v" in hz: follow(hz, before)
    n = len(hz["fall.v"]); V, T, Q = tufts(G, U, o["tufts"]); hz["fall.grid"] = np.array(n)
    hz["fall.v"] = np.concatenate([hz["fall.v"], V.astype(hz["fall.v"].dtype)]); hz["fall.t"] = np.concatenate([hz["fall.t"], (T + n).astype(hz["fall.t"].dtype)]); hz["fall.uv"] = np.concatenate([hz["fall.uv"], Q.astype(hz["fall.uv"].dtype)]); hz["fall.inner"] = np.concatenate([hz["fall.inner"], np.zeros(len(V), hz["fall.inner"].dtype)])
    print("머리카락의 다발 %d개, 삼각형 %d개" % (o["tufts"]["count"], len(T))); return T + n, Q
