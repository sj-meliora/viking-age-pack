"""텃밭의 채소(양배추, 콩, 파)와 풀밭의 건초더미를 만든다. (#19)

쓰는 법:
    python3 pipeline/structures/garden.py <out_dir> [--preview]

만드는 것 (<out_dir>):
- veg.png: 채소의 그림(RGBA). 가로로 여섯 칸이다: 양배추 잎 둘, 콩 둘, 파 둘.
- hay_col.png, hay_nrm.png: 마른 풀의 그림 (위아래와 좌우가 이어진다). hay_card.png: 삐져나온 풀 다발(RGBA).
- garden.glb: 메시 여섯(cabbage_a, cabbage_b, bean_a, onion_a, haystack_a, haystack_b). 재질은 게임이 입힌다. 꼭짓점 색은 그늘이다.
- garden.json: 크기와 삼각형 수. 놓는 자리는 farm_layout.py가 farm.json에 적는다.

모양 (Claude가 정한 결정): 색과 크기의 기준은 references/farm-summer.jpg의 텃밭과 건초더미다. 양배추는 속이 덜 찬 넓은 잎의
포기(지름 50 cm쯤), 콩은 곧게 선 70 cm의 줄기, 파는 대롱 같은 잎 여럿이다. 건초더미는 장대에 풀을 둥글게 쌓아 빗물이 흐르게
빗어 내린 것으로, 높이 2.3 m, 지름 2.2 m다.
"""
import json
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import longhouse as lh  # noqa: E402
import textures as tx  # noqa: E402
import wattle  # noqa: E402
from crops import finish  # noqa: E402
from longhouse import Part  # noqa: E402

SS = 3
CELL = (256, 512)  # 채소의 그림 한 칸의 화소
CELLS = 6


# ---------------------------------------------------------------- 그림

def canvas():
    W, H = CELL[0] * SS, CELL[1] * SS
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im), W, H


def rgba(c, k=1.0):
    return tuple(int(max(0, min(255, v * k))) for v in c) + (255,)


def cabbage_leaf(seed):
    """넓은 잎 한 장: 흰 가운데 잎맥, 옆 잎맥, 물결치는 가장자리. 잎맥 사이가 부풀어 밝고 어두운 얼룩이 진다."""
    rng = np.random.default_rng(seed)
    im, d, W, H = canvas()
    t = np.linspace(0, 1, 90)
    half = 0.47 * np.sin(np.pi * np.clip(t, 0, 1) ** 1.12) ** 0.55  # 잎의 반폭 (칸의 폭에 대한 비)
    half = np.where(t < 0.16, np.interp(t, [0, 0.10, 0.16], [0.035, 0.05, half[14]]), half)
    side = {}
    for s in (-1, 1):
        ph = rng.uniform(0, 6.28, 3)
        w = 1 + 0.055 * np.sin(t * 34 + ph[0]) + 0.045 * np.sin(t * 61 + ph[1]) + 0.05 * np.sin(t * 13 + ph[2])
        side[s] = [(W * (0.5 + s * h * k), H * (0.985 - 0.965 * v)) for h, k, v in zip(half, np.where(t > 0.18, w, 1), t)]
    d.polygon(side[-1] + side[1][::-1], fill=rgba((104, 134, 102)))
    mask = np.asarray(im)[..., 3] > 0
    # 얼룩: 잎맥 사이의 부푼 살과 큰 얼룩
    n = tx.tnoise(rng, H // SS, W // SS, (22, 11), 3)
    b = tx.tnoise(rng, H // SS, W // SS, (4, 2), 2)
    nz = lambda a: (a - a.mean()) / (a.std() + 1e-6)
    k = np.clip(1 + 0.085 * nz(n) + 0.035 * nz(b), 0.7, 1.3)
    yy = np.linspace(1, 0, H // SS)[:, None]
    k = k * (0.80 + 0.30 * yy)  # 밑동은 어둡다
    k = np.kron(k, np.ones((SS, SS)))
    a = np.asarray(im).astype(float)
    warm = np.kron(np.clip(0.5 + 0.22 * nz(b), 0, 1), np.ones((SS, SS)))[..., None]
    col = np.array([106, 138, 110.0]) * (1 - warm) + np.array([128, 152, 108.0]) * warm
    a[..., :3] = np.where(mask[..., None], np.clip(col * k[..., None], 0, 255), 0)
    im = Image.fromarray(a.astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(im)
    vein = (190, 204, 172)
    xm = lambda v: W * (0.5 + 0.012 * math.sin(v * 5 + seed))
    for i in range(60):  # 가운데 잎맥
        v0, v1 = i / 60 * 0.95, (i + 1) / 60 * 0.95
        d.line([(xm(v0), H * (0.985 - 0.965 * v0)), (xm(v1), H * (0.985 - 0.965 * v1))], fill=rgba(vein, 1.05 - 0.2 * v0),
               width=max(2, int(W * 0.052 * (1 - v0) ** 1.2 + 2)))
    for j in range(8):  # 옆 잎맥
        v = 0.14 + 0.09 * j + rng.uniform(-0.012, 0.012)
        for s in (-1, 1):
            L = np.interp(min(v + 0.12, 1), t, half) * 0.86
            p = [(xm(v) + s * W * L * u, H * (0.985 - 0.965 * (v + 0.15 * u ** 0.8 - 0.03 * u ** 3))) for u in np.linspace(0, 1, 12)]
            for q in range(11):
                d.line([p[q], p[q + 1]], fill=rgba(vein, 0.92 - 0.26 * q / 11), width=max(1, int(W * 0.013 * (1 - q / 12) + 1)))
            for u in (0.35, 0.6):  # 갈라진 잔 잎맥
                q = p[int(u * 11)]
                d.line([q, (q[0] + s * W * 0.07, q[1] + H * 0.018)], fill=rgba(vein, 0.72), width=max(1, int(W * 0.005)))
    a = np.asarray(im).copy()
    a[..., 3] = np.where(mask, a[..., 3], 0)
    im = Image.fromarray(a, "RGBA")
    d = ImageDraw.Draw(im)
    for _ in range(5):  # 벌레 먹은 구멍
        v, s = rng.uniform(0.35, 0.9), rng.choice([-1, 1])
        x = W * (0.5 + s * np.interp(v, t, half) * rng.uniform(0.45, 0.95))
        r = W * rng.uniform(0.008, 0.022)
        d.ellipse([x - r, H * (0.985 - 0.965 * v) - r * 1.4, x + r, H * (0.985 - 0.965 * v) + r * 1.4], fill=(0, 0, 0, 0))
    return finish(im)


def leaflet(d, p, ang, L, wd, c, k):
    """작은 잎 하나: 뾰족한 달걀꼴과 옅은 잎맥."""
    u = np.array([math.cos(ang), -math.sin(ang)])
    n = np.array([-u[1], u[0]])
    pts = []
    for s in (1, -1):
        r = np.linspace(0, 1, 9) if s == 1 else np.linspace(1, 0, 9)
        pts += [tuple(p + u * L * t + n * s * wd * math.sin(math.pi * t ** 0.8) ** 0.8) for t in r]
    d.polygon(pts, fill=rgba(c, k))
    half = [tuple(p)] + [tuple(p + u * L * t + n * wd * math.sin(math.pi * t ** 0.8) ** 0.8) for t in np.linspace(0, 1, 9)]
    d.polygon(half, fill=rgba(c, k * 0.86))
    d.line([tuple(p), tuple(p + u * L * 0.92)], fill=rgba((168, 178, 128), k), width=max(1, int(L * 0.045)))


def bean(seed):
    """콩(누에콩): 곧은 줄기 네댓과 마주난 잎, 잎겨드랑이의 꼬투리. 칸은 폭 0.42 m, 높이 0.84 m다."""
    rng = np.random.default_rng(seed)
    im, d, W, H = canvas()
    m = H / 0.84
    n = 5
    for j, i in enumerate(rng.permutation(n)):
        sh = 0.62 + 0.44 * j / (n - 1)
        x0 = W * (0.32 + 0.36 * (i + rng.uniform(0.2, 0.8)) / n)
        h = rng.uniform(0.62, 0.76) * m
        lean = (x0 / W - 0.5) * 0.30 * m + rng.normal(0, 0.02) * m
        at = lambda t: np.array([x0 + lean * t ** 1.5, H - h * t])
        for q in range(16):
            d.line([tuple(at(q / 16)), tuple(at((q + 1) / 16))], fill=rgba((118, 128, 82), sh * (0.5 + 0.5 * q / 16)), width=int(0.009 * m * (1 - 0.4 * q / 16)))
        lv = np.arange(0.10, 1.0, 0.085)
        for v in lv:
            sd = 1 if int(v / 0.085) % 2 else -1
            k = sh * (0.50 + 0.55 * v) * rng.uniform(0.88, 1.12)
            p = at(v)
            if 0.18 < v < 0.75 and rng.random() < 0.55:  # 꼬투리
                e = p + np.array([-sd * 0.012 * m, 0])
                for q in range(6):
                    c = e + np.array([-sd * 0.006 * q, 0.012 * q - 0.02]) * m
                    r = 0.0075 * m
                    d.ellipse([c[0] - r, c[1] - r * 1.3, c[0] + r, c[1] + r * 1.3], fill=rgba((134, 146, 84), k * 1.05))
            a0 = math.pi / 2 - sd * rng.uniform(0.75, 1.35)
            for g in range(rng.integers(3, 6)):  # 깃꼴로 마주난 잎
                base = p + np.array([math.cos(a0), -math.sin(a0)]) * 0.022 * m * g
                aa = a0 + (0.75 if g % 2 else -0.75) * rng.uniform(0.6, 1.2) * (0.3 if g >= 3 else 1)
                leaflet(d, base, aa, rng.uniform(0.050, 0.074) * m, rng.uniform(0.013, 0.018) * m, (104, 124, 72), k * rng.uniform(0.86, 1.16))
        for _ in range(4):  # 줄기 끝의 어린 잎
            leaflet(d, at(0.99), math.pi / 2 + rng.uniform(-0.9, 0.9), 0.045 * m, 0.012 * m, (128, 144, 82), sh * 1.08)
    return finish(im)


def onion(seed):
    """파: 밑동에서 부채처럼 벌어진 대롱 잎. 몇은 꺾이고 끝이 마른다. 칸은 폭 0.24 m, 높이 0.48 m다."""
    rng = np.random.default_rng(seed)
    im, d, W, H = canvas()
    m = H / 0.48
    n = 13
    for j, i in enumerate(rng.permutation(n)):
        sh = 0.60 + 0.46 * j / (n - 1)
        x0 = W * (0.42 + 0.16 * i / (n - 1))
        a = (i / (n - 1) - 0.5) * 0.95 + rng.normal(0, 0.10)
        h = rng.uniform(0.32, 0.44) * m
        bend = rng.uniform(0.0, 0.5) * np.sign(a or 1)
        kink = rng.uniform(0.55, 0.8) if rng.random() < 0.3 else 2.0
        p, ang = np.array([x0, float(H)]), a * 0.35
        for q in range(26):
            t = q / 26
            ang += (a * 0.65 + bend * t * 2.2) / 26 + (0.55 * np.sign(a) if t > kink and t < kink + 0.12 else 0)
            e = p + np.array([math.sin(ang), -math.cos(ang)]) * h / 26
            w = 0.0105 * m * (0.75 + 0.6 * math.sin(math.pi * min(t * 1.1, 1))) * (1 - max(0, t - 0.55) / 0.5)
            dry = max(0.0, (t - 0.86) / 0.14)
            c = np.array([112, 134, 88]) * (1 - dry) + np.array([178, 158, 98]) * dry
            if t < 0.12:
                c = np.array([176, 178, 140])
            d.line([tuple(p), tuple(e)], fill=rgba(c, sh * (0.62 + 0.42 * t)), width=max(2, int(w)))
            d.line([tuple(p + [-w * 0.2, 0]), tuple(e + [-w * 0.2, 0])], fill=rgba(c, sh * (0.72 + 0.46 * t)), width=max(1, int(w * 0.35)))
            p = e
    return finish(im)


def hay(out):
    """마른 풀: 아래로 빗어 내린 가는 줄기들. 한 장이 가로 1 m, 세로 1 m를 덮는다."""
    rng = np.random.default_rng(191)
    N, S = 1024, 2
    M = N * S
    im = Image.new("RGB", (M, M), (52, 40, 23))
    d = ImageDraw.Draw(im)
    pal = [(170, 134, 84), (152, 120, 74), (184, 150, 100), (138, 110, 68), (128, 112, 66), (198, 166, 116)]
    clump = tx.tnoise(rng, 64, 64, (3, 9), 2)  # 다발마다의 밝기 (다발은 세로로 길다)
    clump = (clump - clump.min()) / (clump.max() - clump.min())
    n = 6500
    for i in range(n):
        x, y = rng.uniform(0, M, 2)
        k = (0.30 + 0.80 * (i / n) ** 1.1) * (0.62 + 0.62 * clump[int(y / M * 64) % 64, int(x / M * 64) % 64])
        a = rng.normal(math.pi / 2, 0.24) if rng.random() < 0.86 else rng.uniform(0, math.pi)
        L = rng.uniform(0.10, 0.30) * M
        c = rng.normal(0, 0.5) / L
        pts = [np.array([x, y])]
        for q in range(7):
            a += c * L / 7
            pts.append(pts[-1] + np.array([math.cos(a), math.sin(a)]) * L / 7)
        col = tuple(int(min(255, v * k * rng.uniform(0.9, 1.1))) for v in pal[rng.integers(len(pal))])
        w = int(rng.integers(4, 11))
        for ox in (-M, 0, M):
            for oy in (-M, 0, M):
                q = [(p[0] + ox, p[1] + oy) for p in pts]
                if max(p[0] for p in q) > 0 and min(p[0] for p in q) < M and max(p[1] for p in q) > 0 and min(p[1] for p in q) < M:
                    d.line(q, fill=col, width=w, joint="curve")
    N = 512  # 게임에서 가장 가까이 볼 때에도 충분한 크기
    a = np.asarray(im.resize((N, N), Image.LANCZOS)).astype(float)
    Image.fromarray(a.astype(np.uint8)).save(os.path.join(out, "hay_col.png"), optimize=True)
    nm = tx.normal_from_height(a.mean(-1) / 255, 3.0)
    nm = nm if nm.dtype == np.uint8 else (np.clip(nm, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(nm).save(os.path.join(out, "hay_nrm.png"), optimize=True)
    # 삐져나온 다발: 위에서 나와 아래로 늘어진 줄기들
    W, H = 512 * SS, 256 * SS
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i in range(120):
        k = 0.34 + 0.72 * i / 120
        x, a = rng.uniform(0.03, 0.97) * W, math.pi / 2 + rng.normal(0, 0.20)
        L, c = rng.uniform(0.45, 0.98) * H, rng.normal(0, 0.45)
        p = np.array([x, -4.0])
        col = pal[rng.integers(len(pal))]
        for q in range(9):
            a += c / 9
            e = p + np.array([math.cos(a), math.sin(a)]) * L / 9
            d.line([tuple(p), tuple(e)], fill=rgba(col, k), width=max(2, int((1 - q / 11) * 3.4 * SS)))
            p = e
    Image.fromarray((finish(im) * 255).round().astype(np.uint8), "RGBA").save(os.path.join(out, "hay_card.png"), optimize=True)


# ---------------------------------------------------------------- 메시

def cell_uv(c, u, v):
    """칸 c에서의 자리. 이웃한 칸의 색이 밉맵에서 새지 않게 가장자리를 조금 안으로 들인다."""
    return ((c + 0.02 + 0.96 * u) / CELLS, 0.004 + 0.992 * v)


def cabbage(name, seed):
    """바깥 잎은 눕고 속잎은 선다. 잎 하나가 네모 여섯이고, 가운데가 접힌 그릇꼴이다."""
    rng = random.Random(seed)
    p = Part(name, "veg")
    rings = [(5, 0.27, 0.20, 0.09, 0.62), (5, 0.23, 0.62, 0.10, 0.82), (4, 0.17, 1.08, 0.10, 1.0)]  # 잎 수, 길이, 선 각도, 밑동 높이, 밝기
    for ri, (n, L, el, z0, tone) in enumerate(rings):
        for i in range(n):
            az = math.tau * (i + ri * 0.5 + rng.uniform(-0.18, 0.18)) / n
            Lk, e0 = L * rng.uniform(0.86, 1.14), el + rng.uniform(-0.14, 0.14)
            c = rng.choice((0, 1))
            f = Vector((math.cos(az), math.sin(az), 0))
            s = Vector((-math.sin(az), math.cos(az), 0))
            wid = Lk * rng.uniform(0.80, 0.98)
            tl = tone * rng.uniform(0.88, 1.10)
            droop = (0.95, 0.75, 0.35)[ri] * rng.uniform(0.7, 1.2)
            q, a, rows = f * 0.018 + Vector((0, 0, z0)), e0 + 0.45, []
            for k in range(4):
                t = k / 3
                up = Vector((0, 0, 1)) * math.cos(a) - f * math.sin(a)  # 잎의 윗면이 보는 쪽
                hw = wid / 2
                cup = hw * (0.30, 0.42, 0.34, 0.10)[k]
                row = []
                for sgn, h in ((-1, 1), (0, 0), (1, 1)):
                    pos = q + s * (sgn * hw) + up * (cup * h + (rng.uniform(-0.012, 0.012) if h else 0))
                    nn = (up - s * sgn * 0.55).normalized()
                    kk = tl * (0.42 + 0.58 * min(1, t * 1.5)) * (1.0 if h else 0.93)
                    row.append((p.v(pos), nn, cell_uv(c, 0.5 + sgn * 0.5, t), (kk, kk, kk, 1)))
                rows.append(row)
                a -= droop / 3
                q = q + (f * math.cos(a) + Vector((0, 0, 1)) * math.sin(a)) * Lk / 3
            for k in range(3):
                for j in range(2):
                    v = [rows[k][j], rows[k + 1][j], rows[k + 1][j + 1], rows[k][j + 1]]
                    p.face([x[0] for x in v], [x[2] for x in v], [x[3] for x in v], [x[1] for x in v])
    return p


def cards(name, cells, w, h, n, seed, spread):
    """엇갈려 선 판 n장. 위로 갈수록 바깥으로 벌어진다."""
    rng = random.Random(seed)
    p = Part(name, "veg")
    for i in range(n):
        az = math.pi * (i + rng.uniform(-0.15, 0.15)) / n
        s, f = Vector((math.cos(az), math.sin(az), 0)), Vector((-math.sin(az), math.cos(az), 0))
        c = cells[i % len(cells)]
        off, lean = rng.uniform(-0.03, 0.03) * w / 0.42, spread * (1 if i % 2 else -1)
        flip = rng.random() < 0.5
        rows = []
        for t in (0.0, 0.5, 1.0):
            q = f * (off + lean * t * t) + Vector((0, 0, h * t - 0.01))
            k = 0.40 + 0.60 * min(1.0, t * 1.4)
            rows.append([(p.v(q + s * (sg * w / 2)), cell_uv(c, (0.5 + sg * 0.5) if not flip else (0.5 - sg * 0.5), t), k) for sg in (-1, 1)])
        for k in range(2):
            v = [rows[k][0], rows[k][1], rows[k + 1][1], rows[k + 1][0]]
            nn = (Vector((0, 0, 0.75)) - f * 0.6).normalized()
            p.face([x[0] for x in v], [x[1] for x in v], [(x[2],) * 3 + (1,) for x in v], [nn] * 4)
    return p


def haystack(name, seed):
    """장대에 쌓은 건초. 몸통은 울퉁불퉁한 돌림꼴이고, 겉에 늘어진 다발(그림)을 비늘처럼 덮어 윤곽을 흐트러뜨린다."""
    rng = random.Random(seed)
    nr = np.random.default_rng(seed)
    body, fr, pole = Part(name, "hay"), Part(name + "_card", "hay_card"), Part(name + "_pole", "withy")
    prof = [(-0.12, 1.12), (0.10, 1.15), (0.42, 1.12), (0.80, 1.02), (1.18, 0.86), (1.52, 0.67), (1.82, 0.47), (2.06, 0.28), (2.24, 0.11)]
    SEG = 16
    ph = nr.uniform(0, 6.28, 6)
    lean = (rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05))

    def rad(z, r, a):
        k = 1 + 0.055 * math.sin(2 * a + ph[0]) + 0.045 * math.sin(3 * a + ph[1] + z * 1.3) + 0.035 * math.sin(5 * a + ph[2] - z * 2.1)
        return r * k + 0.03 * math.sin(7 * a + ph[3] + z * 4.0) * min(1, r)

    def pt(z, r, a, o=0.0):
        rr = rad(z, r, a) + o
        return Vector((rr * math.cos(a) + lean[0] * z, rr * math.sin(a) + lean[1] * z, z + 0.04 * math.sin(3 * a + ph[4]) * (1 if 0 < z < 2 else 0)))

    def slope_n(z, a):
        zs, rs = [q[0] for q in prof], [q[1] for q in prof]
        dr = (np.interp(z + 0.12, zs, rs) - np.interp(z - 0.12, zs, rs)) / 0.24
        return Vector((math.cos(a), math.sin(a), -dr)).normalized()

    grid = [[body.v(pt(z, r, math.tau * i / SEG)) for i in range(SEG)] for z, r in prof]
    arc = [0.0]
    for (z0, r0), (z1, r1) in zip(prof, prof[1:]):
        arc.append(arc[-1] + math.hypot(z1 - z0, r1 - r0))
    shade = lambda z: 0.50 + 0.50 * min(1.0, max(0.0, z / 0.55))
    for k in range(len(prof) - 1):
        for i in range(SEG):
            j = (i + 1) % SEG
            a0, a1 = math.tau * i / SEG, math.tau * (i + 1) / SEG
            q = [(k, i, a0), (k, j, a1), (k + 1, j, a1), (k + 1, i, a0)]
            # 그림은 둘레를 여섯 번 감는다. 위로 갈수록 폭이 줄어드는 만큼 줄기가 모여 보인다
            uv = [((i + (1 if n in (1, 2) else 0)) / SEG * 6, arc[kk]) for n, (kk, _, _) in enumerate(q)]
            col = [(shade(prof[kk][0]),) * 3 + (1,) for kk, _, _ in q]
            body.face([grid[kk][ii] for kk, ii, _ in q], uv, col, [slope_n(prof[kk][0], a) for kk, _, a in q])
    zs, rs = [q[0] for q in prof], [q[1] for q in prof]
    for row, (z, n, L) in enumerate([(0.34, 11, 0.42), (0.86, 11, 0.44), (1.34, 9, 0.44), (1.74, 7, 0.42), (2.10, 5, 0.40), (2.27, 3, 0.34)]):
        for i in range(n):
            a = math.tau * (i + 0.5 * (row % 2) + rng.uniform(-0.25, 0.25)) / n
            zt = min(2.27, z + rng.uniform(-0.09, 0.09))
            zb = zt - L * rng.uniform(0.85, 1.15) * (0.80 if row < 3 else 0.68)
            wd = 0.46 * rng.uniform(0.85, 1.15) * (1 if row < 4 else 0.62)
            rt, rb = np.interp(zt, zs, rs), np.interp(max(zb, -0.1), zs, rs)
            s = Vector((-math.sin(a), math.cos(a), 0))
            top, bot = pt(zt, rt, a, -0.03), pt(max(zb, 0.0), rb, a, rng.uniform(0.05, 0.19))
            nn = slope_n(zt, a)
            t = rng.uniform(0.86, 1.14)
            v = [fr.v(bot - s * wd / 2), fr.v(bot + s * wd / 2), fr.v(top + s * wd / 2), fr.v(top - s * wd / 2)]
            u0, u1 = (0.01, 0.99) if rng.random() < 0.5 else (0.99, 0.01)
            fr.face(v, [(u0, 0.01), (u1, 0.01), (u1, 0.985), (u0, 0.985)],
                    [(shade(zb) * t,) * 3 + (1,)] * 2 + [(shade(zt) * t,) * 3 + (1,)] * 2, [nn] * 4)
    for i in range(5):  # 꼭대기에서 장대를 따라 묶여 삐죽 솟은 끝
        a = math.tau * (i + rng.uniform(-0.2, 0.2)) / 5
        f, s = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
        o = Vector((lean[0] * 2.2, lean[1] * 2.2, 2.14))
        lo, hi = o + f * 0.05, o + f * rng.uniform(0.14, 0.24) + Vector((0, 0, rng.uniform(0.24, 0.36)))
        v = [fr.v(hi - s * 0.15), fr.v(hi + s * 0.15), fr.v(lo + s * 0.09), fr.v(lo - s * 0.09)]
        fr.face(v, [(0.1, 0.01), (0.6, 0.01), (0.6, 0.985), (0.1, 0.985)], [(1.0,) * 3 + (1,)] * 4, [(f + Vector((0, 0, 0.6))).normalized()] * 4)
    wattle.post(pole, lean[0] * 2.3, 2.05, 2.72, 0.034, 0.95, rng, sides=5, lean=0.02)
    return [(body, "hay"), (fr, "hay_card"), (pole, "withy")]


def main(out, preview=False):
    os.makedirs(out, exist_ok=True)
    sheet = np.concatenate([cabbage_leaf(3), cabbage_leaf(4), bean(5), bean(6), onion(7), onion(8)], 1)
    Image.fromarray((sheet * 255).round().astype(np.uint8), "RGBA").save(os.path.join(out, "veg.png"), optimize=True)
    hay(out)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = {}
    for m in ("veg", "hay", "hay_card", "withy"):
        mm = mats[m] = bpy.data.materials.new(m)
        mm.use_nodes = True
        vc = mm.node_tree.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = "Col"
        mm.node_tree.links.new(vc.outputs["Color"], mm.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    info = {"tris": {}, "haystack": {"radius": 1.15, "height": 2.3}, "cells": CELLS}
    groups = {"cabbage_a": [(cabbage("cabbage_a", 21), "veg")], "cabbage_b": [(cabbage("cabbage_b", 22), "veg")],
              "bean_a": [(cards("bean_a", (2, 3), 0.42, 0.84, 4, 31, 0.07), "veg")],
              "onion_a": [(cards("onion_a", (4, 5), 0.24, 0.48, 3, 32, 0.03), "veg")],
              "haystack_a": haystack("haystack_a", 41), "haystack_b": haystack("haystack_b", 42)}
    for name, parts in groups.items():
        info["tris"][name] = sum(len(f[0]) - 2 for p, _ in parts for f in p.F)
        bpy.ops.object.select_all(action="DESELECT")
        obs = [lh.to_object(p, mats[m]) for p, m in parts]
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        if len(obs) > 1:
            bpy.ops.object.join()
        obs[0].name = obs[0].data.name = name
    bpy.ops.object.select_all(action="SELECT")
    path = os.path.join(out, "garden.glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                              export_vertex_color="ACTIVE", export_normals=True, export_tangents=False)
    info["glb_kb"] = round(os.path.getsize(path) / 1e3, 1)
    info["png_kb"] = {f: os.path.getsize(os.path.join(out, f)) // 1000 for f in ("veg.png", "hay_col.png", "hay_nrm.png", "hay_card.png")}
    json.dump(info, open(os.path.join(out, "garden.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(info, ensure_ascii=False))
    if preview:
        render_preview(out, mats)


def render_preview(out, mats):
    """싼 확인: 그림을 입혀 한 장으로 굽는다."""
    for m, f, al in (("veg", "veg.png", True), ("hay", "hay_col.png", False), ("hay_card", "hay_card.png", True)):
        nt = mats[m].node_tree
        b = nt.nodes["Principled BSDF"]
        im = nt.nodes.new("ShaderNodeTexImage")
        im.image = bpy.data.images.load(os.path.join(out, f))
        vc = [n for n in nt.nodes if n.type == "VERTEX_COLOR"][0]
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"
        mx.inputs["Factor"].default_value = 1
        nt.links.new(im.outputs["Color"], mx.inputs[6])
        nt.links.new(vc.outputs["Color"], mx.inputs[7])
        nt.links.new(mx.outputs[2], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = 0.95
        b.inputs["Specular IOR Level"].default_value = 0.1
        if al:
            gt = nt.nodes.new("ShaderNodeMath")
            gt.operation = "GREATER_THAN"
            gt.inputs[1].default_value = 0.42
            nt.links.new(im.outputs["Alpha"], gt.inputs[0])
            nt.links.new(gt.outputs[0], b.inputs["Alpha"])
    sc = bpy.context.scene
    O = {o.name: o for o in bpy.data.objects}
    rng = random.Random(1)

    def put(n, x, y, s=1.0):
        c = O[n].copy()
        sc.collection.objects.link(c)
        c.location, c.scale, c.rotation_euler = (x, y, 0), (s,) * 3, (0, 0, rng.uniform(0, 6.28))

    for o in O.values():
        o.hide_render = True
    for i in range(6):
        for r in range(2):
            put("cabbage_" + rng.choice("ab"), i * 0.5, r * 0.7, rng.uniform(0.85, 1.15))
    for i in range(9):
        put("bean_a", i * 0.33, 1.4, rng.uniform(0.85, 1.1))
    for i in range(18):
        put("onion_a", i * 0.16, -0.6, rng.uniform(0.85, 1.15))
    put("haystack_a", 5.2, 2.2)
    put("haystack_b", 8.0, 3.2)
    for o in sc.collection.objects:
        if o.name not in O:
            o.hide_render = False
    bpy.ops.mesh.primitive_plane_add(size=60)
    g = bpy.data.materials.new("g")
    g.use_nodes = True
    g.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.07, 0.05, 0.03, 1)
    bpy.context.object.data.materials.append(g)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.data.angle, sun.rotation_euler = 3.5, 0.05, (0.8, 0.2, 0.6)
    sc.collection.objects.link(sun)
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.5, 0.62, 0.8, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.8
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 20
    sc.cycles.use_denoising = False
    sc.render.threads_mode, sc.render.threads = "FIXED", 2
    sc.render.resolution_x, sc.render.resolution_y = 1000, 560
    for n, loc, at, lens in (("veg", (1.1, -2.9, 1.55), (1.25, 0.5, 0.2), 32), ("hay", (4.4, -4.6, 1.7), (6.4, 2.6, 1.0), 34)):
        cam.location = loc
        cam.rotation_euler = (Vector(at) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = lens
        sc.render.filepath = os.path.join(out, f"preview_{n}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main(sys.argv[1], "--preview" in sys.argv)
