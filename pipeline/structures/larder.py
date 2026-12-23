"""식료품 창고(stabbur)의 안: 안벽, 마루, 천장, 저장한 것들, 천장에 건 고기를 만든다. (#20)

yard.py가 창고의 바깥을 만들면서 부른다. 따로 돌리면 고기와 자루의 그림(larder.png)만 만든다:
    python3 pipeline/structures/larder.py <out_dir>        # pipeline/results/farm

크기 (Claude가 정한 결정): 다섯 식구가 한 해에 먹는 곡식을 570 kg으로 잡으면(game/design/README.md) 0.9 m³쯤이다. 곡식 궤 둘
(하나에 0.7 m³)과 통 일곱, 치즈와 버터를 두는 선반이 들어가고, 가운데로 사람이 다니게 폭 4.8 m, 깊이 6.4 m로 잡았다.
천장에 거는 것은 계절마다 다르다. 돼지는 늦가을에 잡아 소금에 절이고 훈제하므로, 겨울에는 뒷다리 열과 앞다리 여섯, 옆구리 살이 걸리고,
늦여름에는 지난해의 뒷다리 둘과 말린 약초, 양파가 걸린다.
"""
import math
import os
import sys

import bpy  # noqa: F401  (mathutils를 쓰려면 먼저 불러온다)
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import longhouse as lh  # noqa: E402
from longhouse import Part, log, mul, rnd  # noqa: E402

# 그림(larder.png)의 칸: 가로 4, 세로 2
CELL = {"skin": (0, 0), "lean": (1, 0), "side": (2, 0), "rind": (3, 0), "sack": (0, 1), "grain": (1, 1), "onion": (2, 1), "herb": (3, 1)}


def uvc(cell, u, v):
    """칸 안의 (u, v)를 그림의 좌표로 옮긴다. 가장자리 3 %는 비워서 옆 칸이 번지지 않게 한다. v는 위가 0이다."""
    cx, cy = CELL[cell]
    m = 0.03
    u, v = m + (1 - 2 * m) * min(1, max(0, u)), m + (1 - 2 * m) * min(1, max(0, v))
    return ((cx + u) / 4, 1 - (cy + v) / 2)


def texture(path, n=512):
    """고기, 치즈, 자루, 곡식, 양파, 약초의 겉면. 다른 그림이나 사진은 쓰지 않는다."""
    from PIL import Image
    from scipy import ndimage
    r = np.random.default_rng(3107)
    w, h = n // 4, n // 2
    v, u = np.mgrid[0:h, 0:w]
    u, v = u / w, v / h

    def N(sy, sx):
        a = ndimage.gaussian_filter(r.normal(size=(h, w)), (sy, sx), mode="wrap")
        return np.clip(0.5 + a / a.std() * 0.22, 0, 1)

    mix = lambda a, b, t: np.asarray(a) * (1 - t[..., None]) + np.asarray(b) * t[..., None]
    out = {}
    # 훈제한 껍질: 누런 갈색에 그을음과 소금이 얼룩진다. 발목 쪽(위)이 더 검다
    c = mix((0.52, 0.34, 0.19), (0.30, 0.17, 0.09), N(14, 10))
    c = mix(c, (0.66, 0.52, 0.35), np.clip(N(5, 4) - 0.62, 0, 1) * 1.5)
    c = mix(c, (0.15, 0.095, 0.06), np.clip(0.75 * (1 - v / 0.34), 0, 0.7) * (0.6 + 0.6 * N(9, 6)))
    out["skin"] = c * (0.90 + 0.2 * N(1.2, 1.2))[..., None]
    # 마른 살: 검붉은 살에 힘살의 결과 흰 기름, 가장자리는 누런 기름
    c = mix((0.27, 0.105, 0.075), (0.39, 0.165, 0.115), N(20, 5))
    c = mix(c, (0.66, 0.49, 0.35), np.clip((N(10, 2.2) - 0.68) * 4, 0, 1) * 0.6)
    edge = np.clip(1 - np.minimum(np.minimum(u, 1 - u) / 0.13, np.minimum(v, 1 - v) / 0.09), 0, 1)
    c = mix(c, (0.80, 0.64, 0.42), np.clip(edge * 1.6 + (N(8, 6) - 0.5) * 0.5, 0, 1))
    out["lean"] = c * (0.92 + 0.16 * N(1.4, 1.0))[..., None]
    # 옆구리 살: 살과 기름이 가로로 층을 이룬다
    band = np.sin((u * 5.2 + (N(26, 9) - 0.5) * 1.3) * 2 * np.pi) * 0.5 + 0.5
    c = mix((0.38, 0.155, 0.105), (0.74, 0.61, 0.43), np.clip((band - 0.42) * 5, 0, 1))
    out["side"] = mix(c, (0.40, 0.23, 0.11), np.clip(0.25 + (N(14, 9) - 0.5) * 1.2, 0, 0.6)) * (0.92 + 0.16 * N(1.3, 1.3))[..., None]
    # 치즈의 껍질
    c = mix((0.66, 0.54, 0.35), (0.50, 0.38, 0.22), N(9, 9))
    out["rind"] = mix(c, (0.44, 0.33, 0.20), np.clip((N(3, 3) - 0.66) * 3, 0, 1) * 0.7)
    # 삼베 자루: 가는 올과 세로로 진 주름. 올을 굵고 또렷하게 그리면 버들로 엮은 병처럼 보인다
    warp = 0.5 + 0.5 * np.sin(u * w * 2 * np.pi / 2.67)
    weft = 0.5 + 0.5 * np.sin(v * h * 2 * np.pi / 2.67)
    fold = np.clip(0.5 + (N(40, 4) - 0.5) * 1.6, 0, 1)
    c = mix((0.50, 0.44, 0.34), (0.37, 0.32, 0.245), N(16, 12))
    out["sack"] = c * (0.74 + 0.32 * fold + 0.05 * warp + 0.05 * weft)[..., None]
    # 낟알
    s = ndimage.gaussian_filter(r.normal(size=(h, w)), (1.1, 2.0), mode="wrap")
    s = np.clip(0.5 + s / s.std() * 0.28, 0, 1)
    out["grain"] = mix((0.40, 0.29, 0.14), (0.80, 0.65, 0.37), s)
    # 양파의 껍질: 세로 줄
    line = 0.5 + 0.5 * np.sin((u * 13 + (N(20, 3) - 0.5)) * 2 * np.pi)
    c = mix((0.55, 0.34, 0.17), (0.40, 0.21, 0.10), line * 0.7)
    out["onion"] = mix(c, (0.82, 0.62, 0.34), np.clip((N(12, 4) - 0.6) * 2.5, 0, 1) * 0.6)
    # 말린 약초: 줄기와 잎이 아래로 뻗은 결
    f = ndimage.gaussian_filter(r.normal(size=(h, w)), (12, 1.0), mode="wrap")
    f = np.clip(0.5 + f / f.std() * 0.3, 0, 1)
    c = mix((0.15, 0.17, 0.09), (0.45, 0.46, 0.27), f)
    out["herb"] = mix(c, (0.52, 0.40, 0.42), np.clip((N(3, 2.5) - 0.70) * 4, 0, 1) * np.clip((v - 0.55) * 4, 0, 1))
    img = np.zeros((n, n, 3))
    for k, (cx, cy) in CELL.items():
        img[cy * h:(cy + 1) * h, cx * w:(cx + 1) * w] = np.clip(out[k], 0, 1)
    Image.fromarray((img * 255).round().astype(np.uint8)).save(path)


# ---------------------------------------------------------------- 저장한 것들

def lathe(part, rings, cell, col, face=None, sides=9, caps=(True, True), vspan=(0.0, 1.0)):
    """고리(가운데, 가로축 반지름 벡터, 세로축 반지름 벡터)를 이은 둥근 몸. face(t, a)가 참이면 살이 드러난 면(lean)이다."""
    n = len(rings)
    ids, nr, prev = [], [], None
    for i, (c, ex, ey) in enumerate(rings):
        c, ex, ey = Vector(c), Vector(ex), Vector(ey)
        c1, c0 = Vector(rings[min(i + 1, n - 1)][0]), Vector(rings[max(i - 1, 0)][0])
        r1, r0 = Vector(rings[min(i + 1, n - 1)][1]).length, Vector(rings[max(i - 1, 0)][1]).length
        ax = (c1 - c0)
        slope = (r1 - r0) / max(ax.length, 1e-6)
        ax.normalize()
        row, rn = [], []
        for k in range(sides):
            a = math.tau * k / sides
            d = ex * math.cos(a) + ey * math.sin(a)
            row.append(part.v(c + d))
            nn = ex.normalized() * (math.cos(a) / max(ex.length, 1e-4)) + ey.normalized() * (math.sin(a) / max(ey.length, 1e-4))
            rn.append((nn.normalized() - ax * slope).normalized())
        ids.append(row)
        nr.append(rn)
    flip = Vector(rings[0][1]).cross(Vector(rings[0][2])).dot(Vector(rings[-1][0]) - Vector(rings[0][0])) < 0
    for i in range(n - 1):
        t0, t1 = i / (n - 1), (i + 1) / (n - 1)
        for k in range(sides):
            j = (k + 1) % sides
            q = [ids[i][k], ids[i][j], ids[i + 1][j], ids[i + 1][k]]
            m = [nr[i][k], nr[i][j], nr[i + 1][j], nr[i + 1][k]]
            am = math.tau * (k + 0.5) / sides
            lean = face is not None and face((t0 + t1) / 2, am)
            if lean:
                U = lambda kk: (math.sin(math.tau * kk / sides - math.pi / 2 - 0.0) * 0.5 + 0.5)
                uv = [uvc("lean", 0.5 + 0.5 * math.cos(math.tau * kk / sides), tt) for kk, tt in ((k, t0), (k + 1, t0), (k + 1, t1), (k, t1))]
            else:
                V = lambda t: vspan[0] + (vspan[1] - vspan[0]) * t
                uv = [uvc(cell, kk / sides, V(tt)) for kk, tt in ((k, t0), (k + 1, t0), (k + 1, t1), (k, t1))]
            if flip:
                q, m, uv = q[::-1], m[::-1], uv[::-1]
            part.face(q, uv, [col] * 4, normals=m)
    for e, i in ((0, 0), (1, n - 1)):
        if not caps[e]:
            continue
        c = Vector(rings[i][0])
        ax = (Vector(rings[-1][0]) - Vector(rings[0][0])).normalized() * (1 if e else -1)
        cc = part.v(c + ax * 0.004)
        for k in range(sides):
            j = (k + 1) % sides
            q = [ids[i][k], ids[i][j], cc]
            p = [Vector(part.V[x]) for x in q]
            if (p[1] - p[0]).cross(p[2] - p[0]).dot(ax) < 0:
                q = q[::-1]
            ang = {ids[i][k]: math.tau * k / sides, ids[i][j]: math.tau * j / sides}
            uv = [uvc(cell, 0.5 + 0.45 * math.cos(ang[x]), 0.5 + 0.45 * math.sin(ang[x])) if x in ang else uvc(cell, 0.5, 0.5) for x in q]
            part.face(q, uv, [mul(col, 0.9)] * 3, normals=[ax] * 3)


def gray(k):
    return (k, k, k, 1.0)


def ham(part, cord, hook, yaw, L=0.62, k=1.0, fat=1.0):
    """발목으로 매단 돼지 뒷다리. 위에서부터 발굽 자리, 가는 발목, 정강이, 넓적다리이고, 안쪽에는 말라 검붉은 살이 드러난다."""
    hook = Vector(hook)
    drop = rnd(0.07, 0.16)
    top = hook - Vector((0, 0, drop))
    ex, ey = Vector((math.cos(yaw), math.sin(yaw), 0)), Vector((-math.sin(yaw), math.cos(yaw), 0))
    prof = [(0.0, 0.020, 0.020), (0.05, 0.034, 0.030), (0.13, 0.030, 0.027), (0.24, 0.036, 0.032), (0.38, 0.058, 0.048), (0.53, 0.095, 0.070),
            (0.68, 0.124, 0.088), (0.82, 0.130, 0.090), (0.92, 0.108, 0.074), (1.0, 0.054, 0.036)]
    lean = Vector((rnd(-0.04, 0.04), rnd(-0.04, 0.04), 0))
    rings = []
    for t, a, b in prof:
        # 정강이와 넓적다리가 한쪽으로 조금 휜다
        c = top + ex * (0.050 * math.sin(math.pi * min(1.0, t * 1.15)) - 0.02 * t) * (L / 0.62) + lean * t * t - Vector((0, 0, t * L))
        s = L / 0.62 * fat
        rings.append((c, ex * a * s, ey * b * s))
    lathe(part, rings, "skin", gray(k), face=lambda t, a: t > 0.46 and abs(math.atan2(math.sin(a - math.pi / 2), math.cos(a - math.pi / 2))) < 1.15, sides=9)
    log(cord, hook + Vector((0, 0, 0.02)), top - Vector((0, 0, L * 0.09)), 0.007, 0.007, (0.42, 0.38, 0.30, 1), sides=3, segs=1, caps=(False, False))
    for z in (0.085, 0.115):  # 발목에 감은 끈
        c = Vector(rings[2][0]) + Vector((0, 0, (0.13 - z) * L))
        log(cord, c + Vector((0, 0, 0.008)), c - Vector((0, 0, 0.008)), 0.036 * L / 0.62, 0.036 * L / 0.62, (0.40, 0.36, 0.28, 1), sides=7, segs=1, caps=(False, False))


def flitch(part, cord, hook, yaw, k=1.0):
    """옆구리 살 한 판: 납작하고 네모나며 조금 휘었다."""
    hook = Vector(hook)
    ex, ey = Vector((math.cos(yaw), math.sin(yaw), 0)), Vector((-math.sin(yaw), math.cos(yaw), 0))
    W, H, T = rnd(0.13, 0.155), rnd(0.52, 0.62), 0.021
    top = hook - Vector((0, 0, rnd(0.10, 0.16)))
    n = 4
    rows = {s: [] for s in (-1, 1)}
    for s in (-1, 1):
        for i in range(n + 1):
            t = i / n
            c = top - Vector((0, 0, t * H)) + ey * (0.035 * math.sin(math.pi * t) + s * T)
            ww = W * (0.80 + 0.20 * math.sin(math.pi * min(1, 0.25 + t)))
            rows[s].append([part.v(c - ex * ww), part.v(c + ey * 0.012), part.v(c + ex * ww)])
    for s in (-1, 1):
        cell = "side" if s > 0 else "skin"
        for i in range(n):
            for j in range(2):
                q = [rows[s][i][j], rows[s][i][j + 1], rows[s][i + 1][j + 1], rows[s][i + 1][j]]
                uv = [uvc(cell, (j + a) / 2, (i + b) / n) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
                p = [Vector(part.V[x]) for x in q]
                if (p[1] - p[0]).cross(p[2] - p[0]).dot(ey * s) < 0:
                    q, uv = q[::-1], uv[::-1]
                part.face(q, uv, [gray(k)] * 4)
    for i in range(n):  # 옆모서리
        for e, sx in ((0, -1), (2, 1)):
            q = [rows[-1][i][e], rows[1][i][e], rows[1][i + 1][e], rows[-1][i + 1][e]]
            uv = [uvc("lean", a, b) for a, b in ((0.0, i / n), (0.12, i / n), (0.12, (i + 1) / n), (0.0, (i + 1) / n))]
            p = [Vector(part.V[x]) for x in q]
            if (p[1] - p[0]).cross(p[2] - p[0]).dot(ex * sx) < 0:
                q, uv = q[::-1], uv[::-1]
            part.face(q, uv, [gray(k)] * 4)
    for i, sz in ((0, 1), (n, -1)):
        for j in range(2):
            q = [rows[-1][i][j], rows[-1][i][j + 1], rows[1][i][j + 1], rows[1][i][j]]
            p = [Vector(part.V[x]) for x in q]
            uv = [uvc("lean", a, 0.03) for a in (0.0, 0.3, 0.3, 0.0)]
            if (p[1] - p[0]).cross(p[2] - p[0]).z * sz < 0:
                q, uv = q[::-1], uv[::-1]
            part.face(q, uv, [gray(k * 0.8)] * 4)
    for sx in (-0.6, 0.6):
        log(cord, hook + Vector((0, 0, 0.02)), top + ex * W * sx * 0.8 - Vector((0, 0, 0.02)), 0.006, 0.006, (0.42, 0.38, 0.30, 1), sides=3, segs=1, caps=(False, False))


def braid(part, cord, hook, L=0.62):
    """엮어서 매단 양파."""
    hook = Vector(hook)
    log(cord, hook + Vector((0, 0, 0.02)), hook - Vector((0, 0, L)), 0.012, 0.010, (0.46, 0.41, 0.27, 1), sides=4, segs=1, caps=(False, False))
    n = 9
    for i in range(n):
        a = i * 2.3 + rnd(-0.3, 0.3)
        r = rnd(0.036, 0.046)
        c = hook + Vector((math.cos(a) * 0.042, math.sin(a) * 0.042, -L * (0.22 + 0.78 * i / (n - 1))))
        x, y = Vector((1, 0, 0)), Vector((0, 1, 0))
        lathe(part, [(c + Vector((0, 0, z * r)), x * q * r, y * q * r) for z, q in ((1.35, 0.12), (0.75, 0.62), (0.0, 1.0), (-0.72, 0.60))], "onion", gray(rnd(0.85, 1.1)), sides=6, caps=(False, True))


def herbs(part, cord, hook):
    """거꾸로 매단 약초 다발."""
    hook = Vector(hook)
    L, a = rnd(0.36, 0.48), rnd(0, math.tau)
    x, y = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
    lathe(part, [(hook - Vector((0, 0, 0.05 + z * L)), x * r, y * r * 0.8) for z, r in ((0.0, 0.020), (0.14, 0.017), (0.45, 0.050), (0.80, 0.092), (1.0, 0.060))], "herb", gray(rnd(0.9, 1.15)), sides=7, caps=(False, True))
    log(cord, hook + Vector((0, 0, 0.02)), hook - Vector((0, 0, 0.08 + 0.1 * L)), 0.006, 0.006, (0.42, 0.38, 0.30, 1), sides=3, segs=1, caps=(False, False))


def cheese(part, c, r, h, k):
    c = Vector(c)
    x, y = Vector((1, 0, 0)), Vector((0, 1, 0))
    lathe(part, [(c + Vector((0, 0, z * h)), x * q * r, y * q * r) for z, q in ((0.0, 0.93), (0.22, 1.0), (0.78, 1.0), (1.0, 0.93))], "rind", gray(k), sides=11, caps=(False, True))


def sack(part, cord, c, yaw, s=1.0, tilt=0.0):
    """곡식 자루: 아래가 퍼지고 목을 끈으로 묶었다."""
    c = Vector(c)
    x, y = Vector((math.cos(yaw), math.sin(yaw), 0)), Vector((-math.sin(yaw), math.cos(yaw), 0))
    lean = y * tilt
    rings = []
    ph = rnd(0, math.tau)
    # 낟알이 아래로 처져서 밑이 불룩하고, 어깨는 넓게 접혔다가 목으로 모인다. 묶은 자리 위로 자루의 입이 벌어진다
    for z, r, sq in ((0.0, 0.225, 0.80), (0.05, 0.285, 0.82), (0.17, 0.305, 0.80), (0.33, 0.285, 0.74), (0.47, 0.245, 0.68), (0.56, 0.175, 0.66), (0.605, 0.085, 0.85), (0.635, 0.070, 0.9), (0.70, 0.125, 0.55), (0.735, 0.140, 0.45)):
        w = 1 + 0.06 * math.sin(z * 17 + ph)
        sag = x * (0.05 * z * math.sin(ph)) + y * (0.03 * z * math.cos(ph))
        rings.append((c + Vector((0, 0, z * s)) + lean * z + sag, x * r * s * w, y * r * sq * s / w))
    lathe(part, rings, "sack", gray(rnd(0.86, 1.02)), sides=11, caps=(False, True))
    p = c + Vector((0, 0, 0.62 * s)) + lean * 0.62 + x * (0.031 * math.sin(ph)) + y * (0.0186 * math.cos(ph))
    log(cord, p + Vector((0, 0, 0.014)), p - Vector((0, 0, 0.014)), 0.080 * s, 0.080 * s, (0.36, 0.31, 0.22, 1), sides=7, segs=1, caps=(False, False))


def bin_(Y, wood, food, x0, x1, y0, y1, z0, h, lid):
    """널로 짠 곡식 궤. lid가 참이면 뚜껑을 덮고, 아니면 뚜껑을 벽에 기대 열어서 낟알이 보인다. 벽(-x) 쪽이 뒤다."""
    g = Y.g
    n = 4
    for i in range(n):  # 앞면(+x)의 널
        a, b = z0 + 0.05 + (h - 0.05) * i / n, z0 + 0.05 + (h - 0.05) * (i + 1) / n
        Y.box(wood, (x1, (y0 + y1) / 2, (a + b) / 2), (0.018, 0, 0), (0, (y1 - y0) / 2, 0), (0, 0, (b - a) / 2 - 0.003), g(rnd(0.66, 0.86), 1.03), grain=1)
        for y in (y0, y1):
            Y.box(wood, ((x0 + x1) / 2, y, (a + b) / 2), ((x1 - x0) / 2, 0, 0), (0, 0.018, 0), (0, 0, (b - a) / 2 - 0.003), g(rnd(0.62, 0.82), 1.03), grain=0)
    for y in (y0, y1):
        Y.box(wood, (x1 + 0.012, y, z0 + h / 2), (0.034, 0, 0), (0, 0.034, 0), (0, 0, h / 2 + 0.015), g(rnd(0.55, 0.7)))
    c = ((x0 + x1) / 2, (y0 + y1) / 2)
    if lid:
        for i in range(3):
            a, b = x0 + (x1 + 0.06 - x0) * i / 3, x0 + (x1 + 0.06 - x0) * (i + 1) / 3
            Y.box(wood, ((a + b) / 2, c[1], z0 + h + 0.03 + rnd(-0.003, 0.003)), ((b - a) / 2 - 0.003, 0, 0), (0, (y1 - y0) / 2 + 0.05, 0), (0, 0, 0.016), g(rnd(0.72, 0.95), 1.03), grain=1)
    else:
        lv = z0 + h * 0.80
        m = 5
        P = [[(x0 + 0.02 + (x1 - x0 - 0.04) * i / m, y0 + 0.02 + (y1 - y0 - 0.04) * j / m) for j in range(m + 1)] for i in range(m + 1)]
        ids = [[food.v((x, y, lv + 0.07 * math.exp(-((x - c[0]) ** 2 + (y - c[1]) ** 2) / 0.09) + rnd(-0.008, 0.008))) for x, y in row] for row in P]
        for i in range(m):
            for j in range(m):
                food.face([ids[i][j], ids[i + 1][j], ids[i + 1][j + 1], ids[i][j + 1]], [uvc("grain", a / m, b / m) for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))],
                          [gray(0.62 if q in ((0, 0), (m, 0), (0, m), (m, m)) or q[0] in (0, m) or q[1] in (0, m) else 0.98) for q in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))])
        L = x1 - x0 + 0.06
        up = Vector((0.16, 0, 1)).normalized()
        for i in range(3):  # 열어서 벽에 기댄 뚜껑
            a = (i + 0.5) / 3 * L
            Y.box(wood, Vector((x0 + 0.02, c[1], z0 + h + 0.02)) + Vector((-up.x, 0, up.z)) * a * 0.0 + Vector((0.02, 0, a)), (0.016, 0, 0), (0, (y1 - y0) / 2 + 0.05, 0), (0, 0, L / 6 - 0.003), g(rnd(0.62, 0.8), 1.03), grain=1)


# ---------------------------------------------------------------- 창고의 안

def interior(Y, S):
    """창고의 안. Y는 yard.py의 모듈, S는 치수다. 돌려주는 것: {부분의 이름: Part 목록}과 길을 막는 선."""
    from beach import staves  # beach.py는 yard.py를 불러오므로 여기서 불러온다
    g = Y.g
    hw, hd, FL, EV, under, DW, DT = (S[k] for k in ("hw", "hd", "floor", "eave", "under", "dw", "dt"))
    wood, food = Part("in_wood", "wood"), Part("in_food", "larder")
    ix, iy = hw - 0.03, hd - 0.03  # 안쪽 벽면
    # 마루: 세로로 깐 널. 가운데는 밟혀서 밝고, 벽 쪽은 먼지가 앉아 어둡다
    n = 17
    for i in range(n):
        a, b = -ix + 2 * ix * i / n, -ix + 2 * ix * (i + 1) / n
        k = rnd(0.62, 0.80) * (1.0 - 0.30 * min(1, abs((a + b) / 2) / ix) ** 2)
        uo, vo = rnd(0, 1), rnd(0, 1)
        for j in range(3):
            y0, y1 = -hd - 0.03 + (iy + hd + 0.03) * j / 3, -hd - 0.03 + (iy + hd + 0.03) * (j + 1) / 3
            Y.quad(wood, [(a, y0, FL), (b, y0, FL), (b, y1, FL), (a, y1, FL)], [(uo, vo + y0 / 4), (uo + (b - a) / 2, vo + y0 / 4), (uo + (b - a) / 2, vo + y1 / 4), (uo, vo + y1 / 4)], [g(k)] * 4)
        if i:  # 널 사이의 틈
            Y.quad(wood, [(a - 0.004, -iy, FL + 0.001), (a + 0.004, -iy, FL + 0.001), (a + 0.004, iy, FL + 0.001), (a - 0.004, iy, FL + 0.001)], [(0, 0), (0.01, 0), (0.01, 1), (0, 1)], [g(0.12)] * 4)

    # 안벽: 세로 널. 널마다 두 칸으로 나눠 바닥 가까이와 지붕 밑을 어둡게 한다
    def inner(o, d, L, top, gap=None):
        o, d = Vector(o), Vector(d)
        nn = Vector((-d.y, d.x, 0))  # 방 안쪽
        a = 0.0
        while a < L - 0.01:
            b = min(L, a + rnd(0.19, 0.30))
            if L - b < 0.12:
                b = L
            z0 = FL
            if gap and gap[0] - 0.01 < (a + b) / 2 < gap[1] + 0.01:
                a = b
                continue
            q, uo, vo, j = rnd(0.62, 0.86), rnd(0, 1), rnd(0, 1), rnd(-0.004, 0.006)
            za, zb = top(a), top(b)
            m0, m1 = z0 + 0.55, z0 + 1.6
            rows = [(z0, z0, 0.55), (m0, m0, 0.95), (min(m1, za), min(m1, zb), 0.90), (za, zb, 0.52)]
            for (a0, b0, k0), (a1, b1, k1) in zip(rows[:-1], rows[1:]):
                p = [o + d * a + nn * j + Vector((0, 0, a0)), o + d * b + nn * j + Vector((0, 0, b0)), o + d * b + nn * j + Vector((0, 0, b1)), o + d * a + nn * j + Vector((0, 0, a1))]
                uv = [(uo, vo + a0 / 4), (uo + (b - a) / 2, vo + b0 / 4), (uo + (b - a) / 2, vo + b1 / 4), (uo, vo + a1 / 4)]
                cs = [g(q * k0)] * 2 + [g(q * k1)] * 2
                if (p[1] - p[0]).cross(p[2] - p[0]).dot(nn) < 0:
                    p, uv, cs = p[::-1], uv[::-1], cs[::-1]
                Y.quad(wood, p, uv, cs)
            p = [o + d * (a - 0.004) + nn * 0.007 + Vector((0, 0, z0)), o + d * (a + 0.004) + nn * 0.007 + Vector((0, 0, z0)), o + d * (a + 0.004) + nn * 0.007 + Vector((0, 0, za)), o + d * (a - 0.004) + nn * 0.007 + Vector((0, 0, za))]
            if (p[1] - p[0]).cross(p[2] - p[0]).dot(nn) < 0:
                p = p[::-1]
            Y.quad(wood, p, [(0, 0), (0.01, 0), (0.01, 1), (0, 1)], [g(0.12)] * 4)
            a = b

    tg = lambda x: under(x) - 0.02
    inner((-ix, -iy, 0), (1, 0, 0), ix - DW / 2, lambda a: tg(-ix + a))
    inner((DW / 2, -iy, 0), (1, 0, 0), ix - DW / 2, lambda a: tg(DW / 2 + a))
    inner((ix, iy, 0), (-1, 0, 0), 2 * ix, lambda a: tg(ix - a))
    inner((ix, -iy, 0), (0, 1, 0), 2 * iy, lambda a: tg(ix))
    inner((-ix, iy, 0), (0, -1, 0), 2 * iy, lambda a: tg(ix))
    m = 6
    for i in range(m):  # 문 위의 널
        a, b = -DW / 2 + DW * i / m, -DW / 2 + DW * (i + 1) / m
        q = rnd(0.5, 0.66)
        Y.quad(wood, [(b, -iy, DT), (a, -iy, DT), (a, -iy, tg(a)), (b, -iy, tg(b))], [(b / 2, DT / 4), (a / 2, DT / 4), (a / 2, tg(a) / 4), (b / 2, tg(b) / 4)], [g(q)] * 2 + [g(q * 0.6)] * 2)
    for sx in (-1, 1):  # 문설주의 안쪽 옆면
        p = [(sx * DW / 2, -iy, FL), (sx * DW / 2, -hd - 0.04, FL), (sx * DW / 2, -hd - 0.04, DT), (sx * DW / 2, -iy, DT)]
        if sx > 0:
            p = p[::-1]
        if (Vector(p[1]) - Vector(p[0])).cross(Vector(p[2]) - Vector(p[0])).x * sx > 0:
            p = p[::-1]
        Y.quad(wood, p, [(0, 0), (0.05, 0), (0.05, 0.5), (0, 0.5)], [g(0.6)] * 4)
    # 천장: 지붕널의 아랫면과 서까래
    for s in (-1, 1):
        nb = 22
        for i in range(nb):
            a, b = -iy + 2 * iy * i / nb, -iy + 2 * iy * (i + 1) / nb
            uo, vo, k = rnd(0, 1), rnd(0, 1), rnd(0.40, 0.56)
            q = [(0, a, under(0) - 0.03), (0, b, under(0) - 0.03), (s * ix, b, under(ix) - 0.03), (s * ix, a, under(ix) - 0.03)]
            uv = [(uo, vo), (uo + (b - a) / 2, vo), (uo + (b - a) / 2, vo + 0.78), (uo, vo + 0.78)]
            if s < 0:
                q, uv = q[::-1], uv[::-1]
            Y.quad(wood, q, uv, [g(k * 0.8)] * 2 + [g(k)] * 2 if s > 0 else [g(k)] * 2 + [g(k * 0.8)] * 2)
        for y in (-2.55, -1.28, 0.0, 1.28, 2.55):
            log(wood, (s * (ix + 0.02), y, under(ix) - 0.09), (0.0, y, under(0) - 0.11), 0.060, 0.050, g(rnd(0.55, 0.68)), sides=6, segs=1, caps=(False, False))
    # 가로보 넷과, 그 위에 얹어 고기를 거는 장대
    TB = EV + 0.10
    for y in (-2.55, -0.85, 0.85, 2.55):
        log(wood, (-ix, y, TB), (ix, y, TB), 0.085, 0.080, g(rnd(0.60, 0.72)), sides=8, segs=2, bow=0.02, caps=(False, False))
    POLES = [(-1.80, TB + 0.11), (-1.42, TB + 0.11), (1.42, TB + 0.11), (1.80, TB + 0.11), (-0.42, TB + 0.95), (0.42, TB + 0.95)]
    for x, z in POLES:
        log(wood, (x, -iy, z), (x + rnd(-0.02, 0.02), iy, z), 0.028, 0.024, g(rnd(0.72, 0.9), 1.03), sides=6, segs=2, bow=0.015, caps=(False, False))
    for y in (-1.28, 1.28):  # 높은 장대를 받치는 이음보
        log(wood, (-1.05, y, TB + 0.88), (1.05, y, TB + 0.88), 0.055, 0.050, g(0.62), sides=6, segs=1, caps=(False, False))

    # 왼쪽 벽: 곡식 궤 둘(하나는 열려 있다)과 통 둘
    bx0, bx1 = -ix + 0.03, -ix + 0.80
    bin_(Y, wood, food, bx0, bx1, -2.35, -0.95, FL, 0.92, lid=False)
    bin_(Y, wood, food, bx0, bx1, -0.80, 0.60, FL, 0.92, lid=True)
    for y, r, h in ((1.05, 0.29, 0.84), (1.72, 0.28, 0.80), (2.36, 0.27, 0.78)):
        staves(wood, (-ix + 0.38 + rnd(-0.02, 0.03), y, FL), (rnd(-0.01, 0.01), rnd(-0.01, 0.01), 1), r, h, 0.13, k=0.86)
    # 오른쪽 벽: 선반 둘. 아래에는 통과 함지, 위에는 치즈와 버터 함지
    sx0, sx1, sy0, sy1 = ix - 0.52, ix - 0.02, -2.45, 1.05
    for z in (FL + 0.98, FL + 1.42):
        for i in range(2):
            a, b = sx0 + (sx1 - sx0) * i / 2, sx0 + (sx1 - sx0) * (i + 1) / 2
            Y.box(wood, ((a + b) / 2, (sy0 + sy1) / 2, z), ((b - a) / 2 - 0.004, 0, 0), (0, (sy1 - sy0) / 2, 0), (0, 0, 0.018), g(rnd(0.78, 0.95), 1.03), grain=1)
    for y in (sy0 + 0.06, (sy0 + sy1) / 2, sy1 - 0.06):
        for x in (sx0 + 0.03, sx1 - 0.02):
            Y.box(wood, (x, y, FL + 0.77), (0.028, 0, 0), (0, 0.035, 0), (0, 0, 0.77), g(rnd(0.62, 0.76)))
    for y, r, h in ((-2.02, 0.26, 0.74), (-1.36, 0.27, 0.76), (-0.05, 0.26, 0.72)):
        staves(wood, (ix - 0.33, y, FL), (0, 0, 1), r, h, 0.12, k=0.82)
    staves(wood, (ix - 0.34, 0.62, FL), (0, 0, 1), 0.25, 0.42, 0.0, n=12, inner=0.12, k=0.9)
    for z, items in ((FL + 1.0, ((-2.18, 0.150), (-1.82, 0.140), (-1.45, 0.155), (-1.05, 0.0), (-0.30, 0.0), (0.12, 0.145), (0.50, 0.135))),
                     (FL + 1.44, ((-2.10, 0.0), (-1.62, 0.140), (-1.25, 0.130), (-0.50, 0.145), (-0.12, 0.135), (0.34, 0.0), (0.74, 0.0)))):
        for y, r in items:
            x = (sx0 + sx1) / 2 + rnd(-0.03, 0.05)
            if r:
                cheese(food, (x, y, z - 0.004), r, rnd(0.075, 0.10), rnd(0.82, 1.02))
                if rnd(0, 1) < 0.45:
                    cheese(food, (x + rnd(-0.015, 0.015), y + rnd(-0.015, 0.015), z + 0.088), r * 0.92, 0.075, rnd(0.82, 1.02))
            else:
                staves(wood, (x, y, z), (0, 0, 1), rnd(0.10, 0.125), rnd(0.15, 0.21), 0.0, n=9, k=0.95)
    # 뒤벽: 곡식 자루 다섯
    for x, y, yw, s, t in ((-0.95, iy - 0.30, 0.2, 1.0, 0.10), (-0.38, iy - 0.28, -0.3, 0.94, 0.12), (0.22, iy - 0.30, 0.1, 1.04, 0.10), (0.80, iy - 0.29, 0.5, 0.96, 0.10), (-0.10, iy - 0.72, 0.9, 0.90, 0.0)):
        sack(food, wood, (x, y, FL), yw, s, t)
    # 뒤 오른쪽 귀: 큰 통 하나와 누인 것
    staves(wood, (ix - 0.42, 1.62, FL), (0, 0, 1), 0.31, 0.88, 0.12, k=0.84)
    staves(wood, (ix - 0.40, 2.42, FL), (0, 0, 1), 0.29, 0.82, 0.12, k=0.8)

    # ---- 계절마다 다른 것
    pole = dict(enumerate(POLES))
    H = lambda i, y: (pole[i][0], y, pole[i][1] - 0.02)
    out = {"in": [wood, food]}
    win = Part("winter_food", "larder"), Part("winter_cord", "wood")
    hams = [(1, -2.10), (1, -1.55), (1, -0.45), (1, 0.12), (1, 1.35), (2, -1.95), (2, -1.40), (2, -0.30), (2, 0.25), (2, 1.40)]
    for i, y in hams:
        ham(*win, H(i, y + rnd(-0.04, 0.04)), (0.0 if i == 1 else math.pi) + math.pi / 2 * 0 + rnd(-0.6, 0.6), L=rnd(0.60, 0.68), k=rnd(0.86, 1.06), fat=rnd(0.95, 1.06))
    for i, y in ((0, -1.85), (0, -0.15), (0, 1.55), (3, -1.70), (3, 0.0), (3, 1.75)):
        ham(*win, H(i, y), rnd(0, math.tau), L=rnd(0.46, 0.52), k=rnd(0.80, 1.0), fat=0.92)
    for i, y in ((4, -1.9), (4, -0.7), (5, -1.3), (5, 0.4), (4, 1.0), (5, 2.0)):
        flitch(*win, H(i, y), math.pi / 2 + rnd(-0.3, 0.3), k=rnd(0.88, 1.05))
    for i, y in ((1, 0.70), (2, 0.78)):
        braid(*win, H(i, y))
    out["winter"] = list(win)
    lh.R.seed(3109)
    su = Part("summer_food", "larder"), Part("summer_cord", "wood")
    for i, y in ((1, -0.42), (2, 0.24)):
        ham(*su, H(i, y), (0.0 if i == 1 else math.pi) + rnd(-0.5, 0.5), L=0.63, k=0.92, fat=0.95)
    for i, y in ((1, -1.75), (1, -1.5), (2, -1.62), (2, -1.35), (1, 1.42), (2, 1.30), (4, -0.9), (5, -0.4)):
        herbs(*su, H(i, y))
    for i, y in ((1, 0.42), (2, -0.42), (1, 0.70)):
        braid(*su, H(i, y))
    flitch(*su, H(5, 0.9), math.pi / 2, k=0.95)
    out["summer"] = list(su)
    # 사람이 지나지 못하는 것: 왼쪽의 궤와 통, 오른쪽의 선반과 통, 뒤의 자루
    block = [[-ix + 0.40, -2.35, -ix + 0.40, iy - 0.30, 0.42], [ix - 0.33, -2.45, ix - 0.33, iy - 0.30, 0.36], [-1.0, iy - 0.40, 1.0, iy - 0.40, 0.42]]
    return out, block


if __name__ == "__main__":
    os.makedirs(sys.argv[1], exist_ok=True)
    texture(os.path.join(sys.argv[1], "larder.png"))
