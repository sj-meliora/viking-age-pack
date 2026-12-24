"""얼굴과 머리카락이 스스로 드리우는 그늘을 정점마다 미리 셈한다.

게임의 그림자 지도로는 살에 잔 얼룩이 생기고, 때마다 값을 맞추면 낮과 저녁이 번갈아 나빠졌다. 그래서 얼굴은 그림자 지도를 읽지
않고, 어느 쪽에서 오는 빛이 가려지는지를 원뿔 하나(열린 쪽의 방향과 벌어진 각도)로 적어 둔다. 게임(skin.gdshader, hair.gdshader)은
해의 방향이 원뿔 안에 드는지만 보므로 잡음이 없고, 코와 턱 밑의 그늘이 부드럽게 진다. (Claude가 정한 결정, #55)

적는 곳: GLB의 정점 색. RGB는 열린 쪽의 방향, A는 벌어진 각도의 코사인(둘 다 -1~1을 0~255로).
"""
from multiprocessing import Pool

import numpy as np

import raster as R

NDIR, SIZE, HALF = 128, 400, 0.26


def sphere(n):
    i = np.arange(n) + 0.5
    z = 1 - 2 * i / n; r = np.sqrt(1 - z * z); a = np.pi * (1 + 5 ** 0.5) * i
    return np.stack([r * np.cos(a), r * np.sin(a), z], 1)


def one(a):
    d, V, T, P, c, HALF, SIZE, tol = a
    u = np.cross(d, [0, 0, 1.0] if abs(d[2]) < 0.9 else [1.0, 0, 0]); u /= np.linalg.norm(u); w = np.cross(d, u); k = SIZE / (2 * HALF)
    f = lambda q: np.stack([((q - c) @ u + HALF) * k, ((q - c) @ w + HALF) * k, -(q - c) @ d], 1)      # 해에 가까울수록 작다
    _, _, zb = R.raster(f(V), T, SIZE, SIZE); q = f(P)
    ix = np.round(q[:, :2]).astype(int); ok = ((ix >= 0) & (ix < SIZE)).all(1); r = np.ones(len(P), bool)
    r[ok] = q[ok, 2] <= zb[ix[ok, 1], ix[ok, 0]] + tol
    return r


def cones(V, T, P, N, centre, off=0.0022):
    """V, T: 가리는 면. P, N: 셈할 정점과 법선. 돌려주는 것: 열린 쪽(길이 1)과 벌어진 각도의 코사인, 열린 몫."""
    D = sphere(NDIR); m = (np.abs(V[T] - centre).max(2).min(1) < 0.36); T = T[m]
    with Pool(4) as p:
        vis = np.array(p.map(one, [(d, V, T, P + N * off, centre, HALF, SIZE, 0.0016) for d in D], chunksize=8))         # (방향, 정점)
    vis &= (D @ N.T) > -0.05
    b = vis.T.astype(float) @ D; l = np.linalg.norm(b, axis=1)
    b = np.where(l[:, None] > 1e-6, b / (l[:, None] + 1e-9), N)
    c = b @ D.T; up = (N @ D.T) > 0.0; g = np.linspace(-0.2, 0.95, 47); e = np.empty((len(g), len(P)))
    for i, q in enumerate(g):
        s = np.clip((c - q) / 0.3 + 0.5, 0, 1); e[i] = (((s - vis.T) ** 2) * up).sum(1) / up.sum(1)
    k = e.argmin(0)
    return b, g[k], vis.mean(0) / 0.5, np.sqrt(e.min(0))
