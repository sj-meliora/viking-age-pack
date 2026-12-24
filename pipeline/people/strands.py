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
        for g in G: g[..., 0] *= np.interp(g[..., 2], *np.array(o["flare"])[::-1].T)
    z = G[1][..., 2]; t, k = o["inner"]; G[1][..., 2] = np.where(z < t, t + (z - t) * k, z)
    hz["fall.v"] = np.concatenate([g.reshape(-1, 3) for g in G]).astype(hz["fall.v"].dtype); return G[0], uv[:n].reshape(-1, nu, 2)


def tufts(G, U, o, seed=5):
    """겉면의 격자를 따라 내려오는 다발. 위쪽은 겉면에 붙고 아래로 갈수록 떨어진다."""
    rng = np.random.default_rng(seed); nr, nc = G.shape[:2]; N = np.cross(np.gradient(G, axis=1), np.gradient(G, axis=0)); N /= np.linalg.norm(N, axis=2, keepdims=True) + 1e-12; c0 = G.reshape(-1, 3).mean(0); N *= np.sign((N * (G - [0, .03, 0] * np.ones(3) * [0, 1, 0])).sum(2).mean()) or 1
    V, T, Q = [], [], []; n = 0; m = o["points"]; at = lambda A, r, c: np.stack([nd.map_coordinates(A[..., i], [r, c], order=1, mode="nearest") for i in range(A.shape[2])], 1)
    side = rng.random(o["count"]) < o["edge"]; col = np.where(side, np.where(rng.random(o["count"]) < .5, rng.random(o["count"]) ** 1.5 * nc * .16, nc - 1 - rng.random(o["count"]) ** 1.5 * nc * .16), rng.random(o["count"]) * (nc - 1))
    for c in col:
        mid = np.clip((min(c, nc - 1 - c) / nc - .12) / .15, 0, 1); r0 = (rng.uniform(*o["from"]) * (1 - mid) + rng.uniform(*o["from_back"]) * mid) * nr; r1 = min(nr - 1, r0 + rng.uniform(*o["length"]) * nr); r = np.linspace(r0, r1, m); s = np.linspace(0, 1, m); drift = np.cumsum(rng.normal(0, .35, m)); drift -= drift[0]; cc = np.clip(c + drift, 0, nc - 1); p = at(G, r, cc); nn = at(N, r, cc); nn /= np.linalg.norm(nn, axis=1, keepdims=True); d = np.gradient(p, axis=0); d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-9; sd = np.cross(d, nn); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        ph = rng.uniform(0, 6.3); wl = rng.uniform(*o["wave"]); a = o["amp"] * rng.uniform(.6, 1.3); lift = o["lift"][0] + o["lift"][1] * (1 - .55 * mid) * rng.uniform(.3, 1.2) * s ** 1.6; env = np.clip(s / .25, 0, 1)
        p = p + nn * (lift + a * .5 * env * np.sin(2 * np.pi * L / wl + ph + 1.3))[:, None] + sd * (a * env * np.sin(2 * np.pi * L / wl + ph))[:, None]; over = max(0, rng.uniform(*o["over"])) * np.clip((s - .7) / .3, 0, 1) ** 1.5; p[:, 2] -= over
        w = o["width"] * rng.uniform(.6, 1.3) * np.clip(s / .15, .25, 1) * np.clip((1 - s) / .35, .06, 1) ** .7; d = np.gradient(p, axis=0); d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-9; sd = np.cross(d, nn); sd /= np.linalg.norm(sd, axis=1, keepdims=True) + 1e-9
        rg = p + nn * w[:, None] * .45; A = np.stack([p - sd * w[:, None], rg, p + sd * w[:, None]], 1); V.append(A.reshape(-1, 3)); u = at(U, np.minimum(r, o["clear"] * nr), cc); du = o["width"] / .5 * .5; Q.append(np.stack([u - [du, 0], u, u + [du, 0]], 1).reshape(-1, 2).clip(0, 1))
        for i in range(m - 1):
            for j in (0, 1): e = n + i * 3 + j; T += [(e, e + 1, e + 3), (e + 1, e + 4, e + 3)]
        n += 3 * m
    V, T, Q = np.concatenate(V), np.array(T), np.concatenate(Q); f = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); g = V[T].mean(1) - np.array([0, .03, 0]); g[:, 2] = 0
    if (f * g).sum() < 0: T = T[:, ::-1]
    return V, T, Q


def loosen(hz, o):
    G, U = drape(hz, o); n = len(hz["fall.v"]); V, T, Q = tufts(G, U, o["tufts"]); hz["fall.grid"] = np.array(n)
    hz["fall.v"] = np.concatenate([hz["fall.v"], V.astype(hz["fall.v"].dtype)]); hz["fall.t"] = np.concatenate([hz["fall.t"], (T + n).astype(hz["fall.t"].dtype)]); hz["fall.uv"] = np.concatenate([hz["fall.uv"], Q.astype(hz["fall.uv"].dtype)]); hz["fall.inner"] = np.concatenate([hz["fall.inner"], np.zeros(len(V), hz["fall.inner"].dtype)])
    print("머리카락의 다발 %d개, 삼각형 %d개" % (o["tufts"]["count"], len(T))); return T + n, Q
