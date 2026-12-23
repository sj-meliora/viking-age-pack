"""마당 둘레의 우물, 장작더미, 창고, 돼지우리의 움막과 여물통을 만든다. (#20)

쓰는 법:
    python3 pipeline/structures/yard.py <out_dir>        # pipeline/results/farm

만드는 것 (<out_dir>):
- yard.glb: 물체마다 메시 하나(well, woodpile, storehouse, sty, trough)와 창고 지붕의 풀(storehouse_grass). 재질은 이름(wood, turf, grass, stone, hay)만 적어 두고,
  게임이 롱하우스와 건초의 재질을 입힌다. 그래서 텍스처가 늘지 않는다.
- yard.json: 크기, 삼각형 수, 길을 막는 선(물체의 좌표).

물체의 앞은 -y다. 원점은 땅에 닿는 자리의 가운데다. 놓는 자리는 farm_layout.py가 정한다.
모양 (Claude가 정한 결정): 기준은 references/의 농장 그림들이다. 창고는 노르웨이의 곳간(stabbur)처럼 쥐가 오르지 못하게 짧은 기둥과
넓적한 돌 위에 띄운다. 다섯 식구의 한 해 식량이 들어가는 크기이고, 안은 larder.py가 만든다. 움막은 널을 가로로 댄 낮은 비가림이다.
"""
import json
import math
import os
import random
import sys

import bpy
from mathutils import Vector, noise as mnoise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import longhouse as lh  # noqa: E402
from longhouse import Part, log, mul, rnd, rock  # noqa: E402

WT = (2.0, 4.0)


def g(k, warm=1.0):
    return (k * 1.03 * warm, k, k * 0.95 / warm, 1.0)


def box(part, c, ax, ay, az, col, grain=None, skip=(), **kw):
    """longhouse.py의 상자. 세 축이 왼손 좌표계이면 면이 안쪽을 보므로, ax를 뒤집어 맞춘다."""
    ax, ay, az = Vector(ax), Vector(ay), Vector(az)
    if ax.cross(ay).dot(az) < 0:
        ax = -ax
        skip = tuple({"-x": "+x", "+x": "-x"}.get(k, k) for k in skip)
    lh.box(part, c, ax, ay, az, col, grain=grain, skip=skip, **kw)


def poly(part, pts, out, col, uv=(2.0, 4.0)):
    """out 쪽을 보는 평평한 면."""
    pts = [Vector(p) for p in pts]
    n = sum((pts[i].cross(pts[(i + 1) % len(pts)]) for i in range(len(pts))), Vector())
    if n.dot(Vector(out)) < 0:
        pts = pts[::-1]
    part.face([part.v(p) for p in pts], [((p.x + p.y) / uv[0], p.z / uv[1]) for p in pts], [col] * len(pts))


def lerp(a, b, t):
    return a + (b - a) * t


def damp(z):
    """땅에 가까울수록 젖어 어둡다."""
    return 0.58 + 0.42 * min(1.0, max(0.0, z / 0.7))


def quad(part, pts, uvs, cols, nrm=None):
    part.face([part.v(p) for p in pts], uvs, cols, None if nrm is None else [nrm] * len(pts))


def vplank(part, o, d, out, a0, a1, zb, zt, thick, col, shade):
    """세로 널 하나: 벽의 선 o + d*a를 따라 a0~a1을 덮는다. zt(a)는 윗변의 높이다. 바깥 면과 옆모서리, 아랫변만 만든다."""
    o, d, out = Vector(o), Vector(d), Vector(out)
    uo, vo = rnd(0, 1), rnd(0, 1)
    P = lambda a, z, k: o + d * a + out * k + Vector((0, 0, z))
    z0, z1 = zt(a0), zt(a1)
    mid = lerp(zb, min(z0, z1), 0.28)
    rows = [(zb, zb), (mid, mid), (z0, z1)]
    sg = 1 if d.cross(Vector((0, 0, 1))).dot(out) > 0 else -1
    F = lambda ids, uv, c: part.face(ids if sg > 0 else ids[::-1], uv if sg > 0 else uv[::-1], c if sg > 0 else c[::-1])
    f = [[part.v(P(a0, r[0], thick)), part.v(P(a1, r[1], thick))] for r in rows]
    b = [[part.v(P(a0, r[0], 0)), part.v(P(a1, r[1], 0))] for r in rows]
    w = (a1 - a0) / WT[0]
    for i in range(2):
        zz = [rows[i][0], rows[i][1], rows[i + 1][1], rows[i + 1][0]]
        cs = [mul(col, shade(z)) for z in zz]
        F([f[i][0], f[i][1], f[i + 1][1], f[i + 1][0]], [(uo, vo + zz[0] / WT[1]), (uo + w, vo + zz[1] / WT[1]), (uo + w, vo + zz[2] / WT[1]), (uo, vo + zz[3] / WT[1])], cs)
    for s in (0, 1):
        ids = [b[0][s], f[0][s], f[2][s], b[2][s]]
        cs = [mul(col, 0.7 * shade(z)) for z in (rows[0][s], rows[0][s], rows[2][s], rows[2][s])]
        uv = [(uo, vo), (uo + 0.02, vo), (uo + 0.02, vo + 0.5), (uo, vo + 0.5)]
        if s:
            ids, uv, cs = ids[::-1], uv[::-1], cs[::-1]
        F(ids, uv, cs)


def wall(part, o, d, out, L, zb, zt, thick, shade, w=(0.18, 0.29), skip=None):
    a = 0.0
    while a < L - 0.02:
        b = min(L, a + rnd(*w))
        if L - b < 0.10:
            b = L
        if not (skip and skip[0] < (a + b) / 2 < skip[1]):
            j = rnd(-0.008, 0.014)
            vplank(part, o, d, out, a + 0.006, b - 0.006, zb + rnd(-0.03, 0.03), zt, thick + j, g(rnd(0.80, 1.12), rnd(0.97, 1.03)), shade)
        a = b


def card(part, p0, p1, p2, p3, nrm, ct, root=0.6):
    """풀 다발의 카드 (longhouse.py의 card와 같다)."""
    var = lh.R.randrange(4)
    u0, u1 = var / 4 + 0.004, (var + 1) / 4 - 0.004
    pts = [Vector(p) for p in (p0, p1, p2, p3)]
    gn = (pts[1] - pts[0]).cross(pts[3] - pts[0]).normalized()
    uvs = [(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)]
    cols = [(root * ct, root * ct, root * ct * 0.95, 1)] * 2 + [(ct, ct, ct, 1)] * 2
    for rev in (False, True):
        ids = [part.v(q + gn * (-0.002 if rev else 0.002)) for q in pts]
        part.face(ids[::-1] if rev else ids, uvs[::-1] if rev else uvs, cols[::-1] if rev else cols, normals=[Vector(nrm).normalized()] * 4)


# ---------------------------------------------------------------- 창고

LEAF = math.radians(16)  # 열린 문짝이 앞벽과 이루는 각


def storehouse(smoke=False):
    """띄운 곳간. smoke이면 같은 짜임의 작은 훈제막(#21)이다: 땅에 놓은 토대, 낮은 처마, 박공 꼭대기의 연기 구멍, 그을린 널."""
    W, D, PITCH = 4.8, 6.4, math.radians(40)
    FLOOR, EAVE = 0.46, 2.70
    OX, OF, OB, TH = 0.46, 0.95, 0.38, 0.24  # 처마, 앞과 뒤의 박공에서 나온 지붕, 뗏장의 두께
    DW, DH = 1.15, 2.0  # 문의 폭과 높이. 키 1.85 m의 주인공과 뒤따르는 카메라가 지나간다
    if smoke:
        W, D, PITCH, FLOOR, EAVE, OF = 3.8, 4.0, math.radians(43), 0.14, 2.0, 0.5
        DW, DH = 0.95, 1.72
    T, cp, sp = math.tan(PITCH), math.cos(PITCH), math.sin(PITCH)
    wood, turf, grass, stone = Part("wood"), Part("turf"), Part("grass"), Part("stone")
    hw, hd = W / 2, D / 2
    under = lambda x: EAVE + 0.10 + (hw - abs(x)) * T  # 지붕널의 아랫면
    # 기둥 여덟: 땅에 박은 짧은 기둥, 쥐를 막는 넓적한 돌
    k = 0
    for x in () if smoke else (-hw + 0.12, hw - 0.12):
        for y in (-hd + 0.15, -hd / 3, hd / 3, hd - 0.15):
            log(wood, (x, y, -0.40), (x + rnd(-0.02, 0.02), y, FLOOR - 0.22), 0.15, 0.125, lambda t: g(0.42 + 0.25 * t), sides=7, segs=1)
            rock(stone, (x, y, FLOOR - 0.185), 0.29, 0.27, 0.045, g(rnd(0.8, 0.95)), sides=7, seed=70 + k)
            k += 1
    if smoke:  # 네 귀의 주춧돌
        for x in (-hw, hw):
            for y in (-hd, hd):
                rock(stone, (x, y, 0.02), 0.30, 0.27, 0.12, g(rnd(0.75, 0.9)), sides=7, seed=90 + k)
                k += 1
    for x in (-hw + 0.10, hw - 0.10):
        log(wood, (x, -hd - (0.15 if smoke else 0.30), FLOOR - 0.06), (x, hd + 0.22, FLOOR - 0.06), 0.105, 0.095, g(0.62), sides=7, segs=2)
    for y in (-hd + 0.10, hd - 0.10):
        log(wood, (-hw - 0.22, y, FLOOR - 0.02), (hw + 0.22, y, FLOOR - 0.02), 0.10, 0.09, g(0.66), sides=7, segs=1)
    if not smoke:
        zu = FLOOR - 0.10
        poly(wood, [(-hw, -hd, zu), (-hw, hd, zu), (hw, hd, zu), (hw, -hd, zu)], (0, 0, -1), g(0.22))
    # 벽: 세로 널. 처마 밑은 그늘지고 아래는 비가 튀어 어둡다
    sh = lambda z: (0.70 + 0.30 * min(1, (z - 0.5) / 0.7)) * (1.0 if z < EAVE - 0.45 else 0.80)
    if smoke:  # 처마 밑과 박공의 위쪽은 연기에 그을려 검다
        sh = lambda z: (0.62 + 0.28 * min(1, z / 0.7)) * (1.0 - 0.62 * min(1, max(0, (z - 1.1) / 1.3)))
    HOLE = under(0) - 0.42  # 훈제막의 박공 꼭대기에 낸 연기 구멍
    cut = (lambda z: min(z, HOLE)) if smoke else (lambda z: z)
    gz = lambda o: (lambda a: cut(under(-hw + a if o > 0 else hw - a) - 0.02))
    wall(wood, (-hw, -hd, 0), (1, 0, 0), (0, -1, 0), W, FLOOR, gz(1), 0.035, sh, skip=(hw - DW / 2 - 0.02, hw + DW / 2 + 0.02))
    wall(wood, (hw, hd, 0), (-1, 0, 0), (0, 1, 0), W, FLOOR, gz(-1), 0.035, sh)
    wall(wood, (hw, -hd, 0), (0, 1, 0), (1, 0, 0), D, FLOOR, lambda a: EAVE + 0.12, 0.035, sh)
    wall(wood, (-hw, hd, 0), (0, -1, 0), (-1, 0, 0), D, FLOOR, lambda a: EAVE + 0.12, 0.035, sh)
    q = 0.015
    for s in (-1, 1) if smoke else ():  # 문을 닫아 둔 훈제막: 널 사이로 보이는 어두운 안
        poly(wood, [(-hw, s * (hd - q), FLOOR), (hw, s * (hd - q), FLOOR), (hw, s * (hd - q), under(hw)), (0, s * (hd - q), under(0)), (-hw, s * (hd - q), under(hw))], (0, s, 0), g(0.12))
        poly(wood, [(s * (hw - q), -hd, FLOOR), (s * (hw - q), hd, FLOOR), (s * (hw - q), hd, under(hw)), (s * (hw - q), -hd, under(hw))], (s, 0, 0), g(0.12))
    for x in (-hw, hw):
        for y in (-hd, hd):
            box(wood, (x, y, (FLOOR + EAVE) / 2 + 0.04), (0.075, 0, 0), (0, 0.075, 0), (0, 0, (EAVE - FLOOR) / 2 + 0.06), g(rnd(0.75, 0.9)), skip=("-z", "+z"))
    # 문: 널 넷을 안으로 들이고 가로대 둘로 묶었다. 문틀과 문 위의 널
    DT = FLOOR + DH
    if smoke:
        o, u = Vector((-DW / 2, -hd + 0.02, 0)), Vector((1, 0, 0))
    else:  # 식료품 창고의 문은 바깥으로 활짝 열어, 앞벽에 비스듬히 기대 두었다. 돌쩌귀는 오른쪽 문설주다
        o, u = Vector((DW / 2 + 0.10, -hd - 0.11, 0)), Vector((math.cos(LEAF), -math.sin(LEAF), 0))
    nv = Vector((-u.y, u.x, 0))
    sk = ("+y", "-z", "+z") if smoke else ()
    for i in range(4 if smoke else 5):
        b = DW / (4 if smoke else 5)
        box(wood, o + u * b * (i + 0.5) + Vector((0, 0, (FLOOR + DT) / 2)), u * (b / 2 - 0.004), nv * 0.02, (0, 0, (DT - FLOOR) / 2 - (0 if smoke else 0.02)), g(rnd(0.62, 0.78), 1.04), skip=sk)
    for z in (FLOOR + 0.35, DT - 0.35):
        box(wood, o + u * (DW / 2) - nv * 0.032 + Vector((0, 0, z)), u * (DW / 2 - 0.05), nv * 0.016, (0, 0, 0.055), g(0.72), grain=0, skip=("+y",) if smoke else ())
    for sx in (-1, 1):
        box(wood, (sx * (DW / 2 + 0.05), -hd - 0.03, (FLOOR + DT) / 2), (0.06, 0, 0), (0, 0.045, 0), (0, 0, (DT - FLOOR) / 2 + 0.04), g(0.92), skip=("+y",))
    box(wood, (0, -hd - 0.035, DT + 0.07), (DW / 2 + 0.17, 0, 0), (0, 0.05, 0), (0, 0, 0.075), g(0.95), grain=0, skip=("+y",))
    top = under(0) - 0.05
    n = 4
    for i in range(n):  # 문 위를 막는 널
        x0, x1 = -DW / 2 - 0.02 + (DW + 0.04) * i / n, -DW / 2 - 0.02 + (DW + 0.04) * (i + 1) / n
        vplank(wood, (0, -hd, 0), (1, 0, 0), (0, -1, 0), x0, x1, DT + 0.10, lambda q: cut(under(q) - 0.02), 0.03 + rnd(-0.006, 0.01), g(rnd(0.8, 1.05)), sh)
    # 문 앞의 디딤: 넓적한 돌 둘
    if smoke:
        rock(stone, (0.02, -hd - 0.42, 0.0), 0.50, 0.28, 0.08, g(0.9), sides=8, seed=81)
    else:
        rock(stone, (0.0, -hd - 0.40, 0.10), 0.78, 0.31, 0.21, g(0.9), sides=9, seed=81)
        rock(stone, (-0.05, -hd - 0.88, -0.02), 0.72, 0.31, 0.16, g(0.85), sides=8, seed=82)
    # 지붕널의 아랫면과 서까래 끝, 용마루와 처마의 통나무
    ye0, ye1, xe = -hd - OF, hd + OB, hw + OX
    for s in (-1, 1):
        nb = 14 if smoke else 22  # 처마 밑에서 올려다보이는 지붕널: 비탈을 따라 놓인 널마다 밝기가 다르다
        for i in range(nb):
            a, b = lerp(ye0, ye1, i / nb), lerp(ye0, ye1, (i + 1) / nb)
            uo, vo = rnd(0, 1), rnd(0, 1)
            q = [(0, a, under(0)), (0, b, under(0)), (s * xe, b, under(xe)), (s * xe, a, under(xe))]
            uv = [(uo, vo), (uo + (b - a) / 2, vo), (uo + (b - a) / 2, vo + xe / cp / 4), (uo, vo + xe / cp / 4)]
            if s < 0:
                q, uv = q[::-1], uv[::-1]
            quad(wood, q, uv, [g(rnd(0.42, 0.58))] * 4)  # 아래를 보는 면. (처음에는 위를 봐서, 처마 밑으로 뒤의 산이 비쳤다)
        log(wood, (s * (hw - 0.02), ye0 + 0.12, EAVE + 0.02), (s * (hw - 0.02), ye1 - 0.08, EAVE + 0.02), 0.09, 0.08, g(0.68), sides=6, segs=1)
        log(wood, (s * (xe + 0.0), ye0 - 0.04, under(xe) + 0.09), (s * (xe + 0.0), ye1 + 0.04, under(xe) + 0.09), 0.065, 0.06, g(0.66), sides=6, segs=3, bow=0.015)
    log(wood, (0, ye0 + 0.10, under(0) - 0.13), (0, ye1 - 0.06, under(0) - 0.13), 0.095, 0.085, g(0.68), sides=7, segs=1)
    # 뗏장
    thick = TH / cp

    def tz(x, y):
        z = under(x) + thick + 0.05 * mnoise.noise(Vector((x * 0.9 + 9, y * 0.9, 5.5))) + 0.035 * mnoise.noise(Vector((x * 2.4, y * 2.4 + 4, 2.2)))
        return z - max(0.0, 0.45 - abs(x)) * T * 0.5 - 0.04 * (1 - (2 * y / D) ** 2)

    xs, NY = [-xe, -xe * 0.62, -xe * 0.28, 0.0, xe * 0.28, xe * 0.62, xe], 8
    ys = [lerp(ye0 + 0.04, ye1 - 0.04, i / NY) for i in range(NY + 1)]
    grid = [[turf.v((x, y, tz(x, y))) for x in xs] for y in ys]

    def tc(x, y, k=1.0):
        q = mnoise.noise(Vector((x * 0.6 + 3, y * 0.6, 8.1)))
        k *= 0.92 + 0.14 * q
        return (k * (1 + 0.06 * q), k, k * (1 - 0.1 * q), 1)

    tuv = lambda x, y: (y / 4, x / cp / 4)
    for i in range(NY):
        for j in range(len(xs) - 1):
            c = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
            turf.face([grid[a][b] for a, b in c], [tuv(xs[b], ys[a]) for a, b in c], [tc(xs[b], ys[a]) for a, b in c])
        for s, j in ((-1, 0), (1, len(xs) - 1)):  # 처마 끝에서 둥글게 내려온 단면
            p = [(xs[j], ys[i]), (xs[j], ys[i + 1])]
            r0 = [grid[i][j], grid[i + 1][j]]
            r1 = [turf.v((s * (xe + 0.05), y, lerp(tz(xe, y), under(xe) + 0.12, 0.45))) for _, y in p]
            r2 = [turf.v((s * (xe - 0.01), y, under(xe) + 0.10)) for _, y in p]
            for a, b, k0, k1 in ((r0, r1, 0.85, 0.62), (r1, r2, 0.62, 0.40)):
                ids, cs = [a[0], a[1], b[1], b[0]], [tc(xe, p[0][1], k0), tc(xe, p[1][1], k0), tc(xe, p[1][1], k1), tc(xe, p[0][1], k1)]
                uv = [(p[0][1] / 4, 0.8), (p[1][1] / 4, 0.8), (p[1][1] / 4, 0.86), (p[0][1] / 4, 0.86)]
                if s < 0:
                    ids, uv, cs = ids[::-1], uv[::-1], cs[::-1]
                turf.face(ids[::-1], uv[::-1], cs[::-1])
    for i, s in ((0, -1), (NY, 1)):  # 박공 쪽의 단면
        for j in range(len(xs) - 1):
            a, b = xs[j], xs[j + 1]
            q = [turf.v((a, ys[i], under(a) - 0.01)), turf.v((b, ys[i], under(b) - 0.01)), grid[i][j + 1], grid[i][j]]
            uv = [(a / 4, 0), (b / 4, 0), (b / 4, 0.08), (a / 4, 0.08)]
            turf.face(q if s < 0 else q[::-1], uv if s < 0 else uv[::-1], [(0.42, 0.38, 0.33, 1)] * 4)
    # 바람막이 널: 박공마다 둘이 용마루에서 엇갈린다
    ln = (xe + 0.10) / cp
    for y, s in ((ye0 - 0.005, -1), (ye1 + 0.005, 1)):
        for k, sx in enumerate((-1, 1)):
            d = Vector((-sx * cp, 0, sp))
            nn = Vector((sx * sp, 0, cp))
            c0 = Vector((sx * (xe + 0.10), y + s * (0.022 + 0.04 * k), under(xe + 0.10) + 0.10))
            L = ln + 0.42
            box(wood, c0 + d * (L / 2), d * (L / 2), Vector((0, 0.02, 0)), nn * 0.135, g(rnd(0.82, 0.98)), grain=0)
    # 풀: 비탈의 다발, 용마루의 선 풀, 처마에 늘어진 풀
    for _ in range(30 if smoke else 48):
        x, y = rnd(-xe + 0.15, xe - 0.25), rnd(ye0 + 0.35, ye1 - 0.35)
        s = 1 if x >= 0 else -1
        if abs(x) < 0.25:
            continue
        ex = Vector((rnd(-0.08, 0.08), 1, 0)) * rnd(0.32, 0.5)
        b = Vector((x, y, tz(x, y) - 0.04))
        t = b + Vector((s * cp, 0, -sp)) * rnd(0.25, 0.5) + Vector((s * sp, 0, cp)) * rnd(0.07, 0.16)
        card(grass, b - ex, b + ex, t + ex, t - ex, (s * 0.45, 0, 1), rnd(0.9, 1.0), root=0.9)
    y = ye0 + 0.35
    while y < ye1 - 0.3:
        a, h, w = rnd(0, math.pi), rnd(0.28, 0.5), rnd(0.5, 0.75)
        for q in range(2):
            ex = Vector((math.cos(a + q * math.pi / 2), math.sin(a + q * math.pi / 2), 0)) * (w / 2)
            b = Vector((rnd(-0.08, 0.08), y, tz(0, y) - 0.05))
            t = b + Vector((rnd(-0.1, 0.1), rnd(-0.08, 0.08), h))
            card(grass, b - ex, b + ex, t + ex, t - ex, (0, 0, 1), rnd(0.85, 1.0))
        y += rnd(0.5, 0.75)
    for s in (-1, 1):
        y = ye0 + 0.3
        while y < ye1 - 0.25:
            w, h, o = rnd(0.55, 0.8), rnd(0.12, 0.24), rnd(0.10, 0.18)
            z = tz(xe, y) + 0.02
            x = s * (xe + 0.03)
            card(grass, (x, y - w / 2, z), (x, y + w / 2, z), (x + s * o, y + w / 2, z - h), (x + s * o, y - w / 2, z - h), (s * 0.6, 0, 1), rnd(0.8, 0.95), root=0.75)
            y += rnd(0.42, 0.6)
    r = [hw + 0.10, hd + 0.10]
    walls = [[r[0], -r[1], r[0], r[1]], [r[0], r[1], -r[0], r[1]], [-r[0], r[1], -r[0], -r[1]]]
    d = dict(height=round(tz(0, 0), 2), roof=dict(half=[hw, hd], over=[OX, max(OF, OB)], eave=round(EAVE + 0.10, 3), slope=round(T, 4), thick=round(thick, 3), floor=0.0 if smoke else FLOOR))
    if smoke:
        return [wood, turf, grass, stone], dict(d, walls=[[-r[0], -r[1], r[0], -r[1]]] + walls, smoke=[0, round(-hd - 0.12, 3), round(HOLE + 0.12, 3)])
    # 식료품 창고: 열린 문으로 들어간다. 앞벽은 문의 양쪽으로 나누고, 열린 문짝과 디딤돌의 옆을 막는다
    import larder
    inside, block = larder.interior(sys.modules[__name__], dict(hw=hw, hd=hd, floor=FLOOR, eave=EAVE, under=under, dw=DW, dt=DT))
    dg = DW / 2 + 0.06
    o = Vector((DW / 2 + 0.10, -hd - 0.11, 0))
    e = o + u * DW
    walls += [[-hw, -hd, -dg, -hd], [dg, -hd, hw, -hd], [round(o.x + 0.08, 3), round(o.y - 0.05, 3), round(e.x, 3), round(e.y, 3)],
              [-0.80, -hd - 0.12, -0.80, -hd - 0.98], [0.80, -hd - 0.35, 0.80, -hd - 0.98]]
    room = dict(inner=[round(hw - 0.03, 3), round(hd - 0.03, 3)], floor=FLOOR, door=[round(DW / 2, 3), round(DT, 3)], block=[[round(q, 3) for q in b] for b in block],
                # 디딤돌을 오르는 높이: 문 앞 1.25 m에서부터의 거리와 땅에서의 높이
                steps=dict(half=0.74, run=1.25, prof=[[0.0, 0.0], [0.22, 0.13], [0.55, 0.16], [0.72, 0.30], [1.05, 0.33], [1.22, FLOOR]]))
    return [wood, turf, grass, stone], dict(d, walls=[[round(q, 3) for q in w] for w in walls], room=room, parts=inside)


# ---------------------------------------------------------------- 돼지우리의 움막

def hboards(part, a, b, out, z0, ztop, thick=0.03):
    """가로로 댄 널. 널 사이가 조금 벌어진다. ztop(t)는 a에서 b로 가며 바뀌는 윗변의 높이다."""
    a, b, out = Vector(a), Vector(b), Vector(out)
    d = b - a
    z = z0
    while True:
        h = rnd(0.17, 0.25)
        t0, t1 = (0.0, 1.0)
        if z + h > max(ztop(0), ztop(1)):
            break
        lo, hi = ztop(0) >= z + h, ztop(1) >= z + h
        if not (lo and hi):  # 지붕의 비탈에 잘리는 널은 높은 쪽만 덮는다
            cut = (z + h - ztop(0)) / (ztop(1) - ztop(0))
            t0, t1 = (0.0, cut) if lo else (cut, 1.0)
        e = rnd(0.02, 0.09)
        L = d.length
        p0, p1 = a + d * t0 - d.normalized() * e * (t0 == 0), a + d * t1 + d.normalized() * e * (t1 == 1)
        c = (p0 + p1) / 2 + out * (thick / 2) + Vector((0, 0, z + h / 2))
        s = (p1 - p0) / 2 + Vector((0, 0, rnd(-0.012, 0.012)))
        if L * (t1 - t0) > 0.25:
            k = rnd(0.70, 1.0) * damp(z + h / 2)
            box(part, c, s, out * (thick / 2), Vector((0, 0, h / 2 - rnd(0.004, 0.012))), g(k, rnd(0.97, 1.03)), grain=0)
        z += h


def sty():
    W, D, HF, HB = 4.2, 2.3, 1.78, 1.28
    wood, hay_ = Part("wood"), Part("hay")
    hw, hd = W / 2, D / 2
    zr = lambda y: lerp(HF, HB, (y + hd) / D)  # 지붕을 받치는 들보의 윗면
    for x in (-hw, 0.05, hw):
        for y in (-hd, hd):
            log(wood, (x + rnd(-0.03, 0.03), y, -0.25), (x, y, zr(y) - 0.02), 0.085, 0.068, lambda t: g(0.42 + 0.38 * t), sides=7, segs=2, bow=0.02)
    for y in (-hd, hd):
        log(wood, (-hw - 0.32, y, zr(y) + 0.03), (hw + 0.32, y + rnd(-0.03, 0.03), zr(y) + 0.03), 0.08, 0.068, g(0.7), sides=7, segs=2, bow=0.02)
    hboards(wood, (hw, hd + 0.06, 0), (-hw, hd + 0.06, 0), (0, 1, 0), 0.05, lambda t: zr(hd))
    hboards(wood, (-hw - 0.06, hd, 0), (-hw - 0.06, -hd, 0), (-1, 0, 0), 0.05, lambda t: lerp(zr(hd), zr(-hd), t))
    hboards(wood, (hw + 0.06, -hd, 0), (hw + 0.06, hd, 0), (1, 0, 0), 0.05, lambda t: lerp(zr(-hd), zr(hd), t))
    # 앞의 한 칸은 허리까지만 막았다
    hboards(wood, (-hw, -hd - 0.06, 0), (-0.1, -hd - 0.06, 0), (0, -1, 0), 0.05, lambda t: 0.72)
    # 지붕: 비탈을 따라 깐 두꺼운 널. 이음매는 위에 덧댄 널이 덮는다
    sl = Vector((0, D, HB - HF)).normalized()
    nn = Vector((1, 0, 0)).cross(sl)
    c0 = Vector((0, 0, (HF + HB) / 2 + 0.115))
    x, i = -hw - 0.30, 0
    while x < hw + 0.28:
        w = rnd(0.21, 0.30)
        lift = 0.030 if i % 2 else 0.0
        L = (D + 0.95) / 2 + rnd(-0.05, 0.07)
        box(wood, c0 + Vector((x + w / 2, 0, 0)) + sl * rnd(-0.04, 0.04) + nn * lift, Vector((w / 2 + (0.02 if lift else -0.004), 0, 0)), sl * L, nn * 0.016,
            g(rnd(0.78, 1.12), rnd(0.97, 1.03)), grain=1)
        x += w
        i += 1
    for y in (-hd * 0.62, hd * 0.62):  # 널이 날리지 않게 누른 통나무
        z = c0.z + sl.z / sl.y * y + 0.10
        log(wood, (-hw - 0.36, y, z), (hw + 0.36, y + rnd(-0.05, 0.05), z), 0.05, 0.042, g(0.72), sides=6, segs=2, bow=0.02)
    # 잠자리의 짚
    for cx, cy, rx, ry, rz, s in ((0.95, 0.25, 0.95, 0.70, 0.17, 5), (-0.85, 0.35, 1.0, 0.62, 0.13, 6), (0.1, -0.55, 0.8, 0.5, 0.07, 7)):
        rock(hay_, (cx, cy, 0.0), rx, ry, rz, (0.62, 0.60, 0.56, 1), sides=9, seed=s)
    r = [hw + 0.12, hd + 0.12]
    walls = [[r[0], r[1], -r[0], r[1]], [-r[0], r[1], -r[0], -r[1]], [r[0], -r[1], r[0], r[1]], [-r[0], -r[1], 0.05, -r[1]]]
    return [wood, hay_], dict(walls=walls, height=round(HF + 0.2, 2))


def trough():
    """통나무를 파낸 여물통. 안에 여물이 반쯤 차 있다."""
    wood, hay_ = Part("wood"), Part("hay")
    L, hy = 0.75, 0.19
    for s in (-1, 1):
        box(wood, (0, s * hy, 0.24), (L, 0, 0), (0, 0.028, 0.004 * s), (0, s * 0.045, 0.13), g(0.78), grain=0)
        box(wood, (s * (L - 0.03), 0, 0.23), (0.03, 0, 0), (0, hy, 0), (0, 0, 0.115), g(0.70), grain=1)
        box(wood, (s * (L - 0.28), 0, 0.06), (0.05, 0, 0), (0, 0.24, 0), (0, 0, 0.07), g(0.52), grain=1)
    box(wood, (0, 0, 0.13), (L, 0, 0), (0, hy, 0), (0, 0, 0.02), g(0.5), grain=0)
    quad(hay_, [(-L + 0.06, -hy, 0.27), (L - 0.06, -hy, 0.26), (L - 0.06, hy, 0.27), (-L + 0.06, hy, 0.28)], [(0, 0), (1.4, 0), (1.4, 0.4), (0, 0.4)], [(0.55, 0.5, 0.42, 1)] * 4)
    return [wood, hay_], dict(walls=[[-L, 0, L, 0]], r=0.24, height=0.37)


# ---------------------------------------------------------------- 우물

def fieldstone(part, c, t, o, u, k):
    """밭에서 주운 둥그스름한 돌 하나. t, o, u는 옆, 바깥, 위로 잰 반폭의 벡터다. 네모난 상자로 쌓으면 벽돌처럼 보인다."""
    if t.cross(o).dot(u) < 0:
        t = -t  # 왼손 좌표계이면 면이 안쪽을 본다
    n = 7
    rows = []
    for v, s in ((-0.92, 0.55), (-0.38, 0.98), (0.40, 0.96), (0.94, 0.52)):
        ring = []
        for i in range(n):
            a = math.tau * (i + 0.25) / n
            q = 0.90 + 0.13 * math.cos(4 * a)  # 모서리가 둥근 네모
            e = rnd(0.93, 1.07)
            ring.append(part.v(c + t * (math.cos(a) * s / q * 0.92 * e) + o * (math.sin(a) * s / q * 0.92 * e) + u * (v + rnd(-0.07, 0.07))))
        rows.append(ring)
    col = lambda z: g(k * (0.80 + 0.20 * z))
    for r in range(3):
        for i in range(n):
            j = (i + 1) % n
            part.face([rows[r][i], rows[r][j], rows[r + 1][j], rows[r + 1][i]], [(0, 0)] * 4, [col(r / 3)] * 2 + [col((r + 1) / 3)] * 2)
    part.face(rows[3], [(0, 0)] * n, [col(1)] * n)


def well():
    wood, stone, dark = Part("wood"), Part("field"), Part("stone")
    R0, n = 0.72, 10
    for c in range(4):
        z = 0.10 + 0.19 * c
        for i in range(n):
            a = math.tau * (i + 0.5 * (c % 2) + rnd(-0.12, 0.12)) / n
            p = Vector((math.cos(a), math.sin(a), 0)) * (R0 + rnd(-0.025, 0.025) - 0.012 * c)
            # 돌 하나: 둘레를 따라 놓인 상자. 모서리마다 조금씩 어긋난다
            t, o = Vector((-math.sin(a), math.cos(a), rnd(-0.06, 0.06))), Vector((math.cos(a), math.sin(a), rnd(-0.08, 0.08)))
            k = rnd(0.80, 1.30) * (0.66 + 0.34 * min(1, z / 0.45))
            s = 0.5 * math.tau * R0 / n
            fieldstone(stone, p + Vector((0, 0, z + rnd(-0.012, 0.012))), t * (s * rnd(0.98, 1.16)), o * rnd(0.14, 0.18), Vector((rnd(-0.012, 0.012), rnd(-0.012, 0.012), rnd(0.105, 0.122))), 0.62 * k)
    # 돌 사이로 속이 비치지 않게 막는 어두운 통과, 그 안의 물
    for i in range(n):
        a0, a1 = math.tau * i / n, math.tau * (i + 1) / n
        for r, top, k, inw in ((0.74, 0.70, 0.18, False), (0.575, 0.74, 0.34, True)):
            q = [(r * math.cos(a0), r * math.sin(a0), 0.0), (r * math.cos(a1), r * math.sin(a1), 0.0), (r * math.cos(a1), r * math.sin(a1), top), (r * math.cos(a0), r * math.sin(a0), top)]
            c = [g(k * 0.25)] * 2 + [g(k)] * 2
            quad(dark, q[::-1] if inw else q, [(0, 0), (0.4, 0), (0.4, 0.5), (0, 0.5)], c[::-1] if inw else c)
    pts = [(0.58 * math.cos(math.tau * i / n), 0.58 * math.sin(math.tau * i / n), 0.20) for i in range(n)]
    dark.face([dark.v(p) for p in pts], [(0.5, 0.5)] * n, [(0.010, 0.014, 0.018, 1)] * n)
    # 갈라진 기둥 둘과 두레박을 감는 통나무
    for s in (-1, 1):
        x = s * 0.98
        log(wood, (x + rnd(-0.03, 0.03), 0, -0.3), (x, 0, 1.50), 0.075, 0.060, lambda t: g(0.45 + 0.42 * t), sides=7, segs=2, bow=0.02)
        for sy in (-1, 1):
            log(wood, (x, 0, 1.44), (x, sy * 0.13, 1.74), 0.045, 0.034, g(0.85), sides=5, segs=1)
    log(wood, (-1.16, 0, 1.58), (1.24, 0, 1.58), 0.070, 0.060, g(0.86), sides=8, segs=1)
    log(wood, (1.18, -0.01, 1.58), (1.18, -0.30, 1.50), 0.024, 0.022, g(0.9), sides=5, segs=1)  # 손잡이
    log(wood, (1.16, -0.28, 1.51), (1.40, -0.29, 1.51), 0.022, 0.022, g(0.95), sides=5, segs=1)
    rope = (1.05, 0.92, 0.66, 1)
    log(wood, (-0.13, 0, 1.58), (0.13, 0, 1.58), 0.094, 0.094, rope, sides=8, segs=1, tex=(0.3, 0.3))  # 감긴 밧줄
    log(wood, (0.02, -0.085, 1.56), (0.02, -0.09, 1.13), 0.011, 0.011, rope, sides=4, segs=1, caps=(False, False))
    bucket(wood, (0.02, -0.09, 0.80), 0.135, 0.24)
    bucket(wood, (-1.05, -0.55, 0.0), 0.16, 0.28)
    return [wood, stone, dark], dict(walls=[[0, 0, 0, 0]], r=0.90, height=1.75)


def bucket(part, c, r, h):
    """널을 이어 테를 두른 두레박."""
    c, n = Vector(c), 10
    P = lambda a, rr, z: c + Vector((rr * math.cos(a), rr * math.sin(a), z))
    for i in range(n):
        a0, a1 = math.tau * i / n, math.tau * (i + 1) / n
        k = rnd(0.72, 1.02)
        cs = [g(k * 0.75)] * 2 + [g(k)] * 2
        uv = [(i / n, 0), ((i + 1) / n * 1.0, 0), ((i + 1) / n * 1.0, h / 4), (i / n, h / 4)]
        quad(part, [P(a0, r * 0.88, 0), P(a1, r * 0.88, 0), P(a1, r, h), P(a0, r, h)], uv, cs)
        quad(part, [P(a1, r * 0.80, 0.03), P(a0, r * 0.80, 0.03), P(a0, r * 0.90, h), P(a1, r * 0.90, h)], uv, [g(k * 0.25)] * 2 + [g(k * 0.8)] * 2)
        quad(part, [P(a0, r, h), P(a1, r, h), P(a1, r * 0.90, h), P(a0, r * 0.90, h)], uv, [g(k * 1.2)] * 4)
        for z in (h * 0.22, h * 0.72):
            rr = r * (0.88 + 0.12 * z / h) + 0.006
            quad(part, [P(a0, rr, z), P(a1, rr, z), P(a1, rr, z + 0.022), P(a0, rr, z + 0.022)], uv, [g(0.55, 1.12)] * 4)
    part.face([part.v(P(math.tau * i / n, r * 0.80, 0.03)) for i in range(n)], [(0.5, 0.5)] * n, [g(0.2)] * n)
    pr = None
    for i in range(7):  # 손잡이의 밧줄
        a = math.pi * i / 6
        q = c + Vector((r * math.cos(a), 0, h + 0.10 * math.sin(a)))
        if pr is not None:
            log(part, pr, q, 0.008, 0.008, (1.0, 0.88, 0.64, 1), sides=3, segs=1, caps=(False, False))
        pr = q


# ---------------------------------------------------------------- 장작더미

def woodpile():
    """쪼갠 장작을 두 말뚝 사이에 쌓았다. 앞에서 보이는 마구리만 하나하나 만들고, 속은 어두운 판으로 막는다.
    길이는 롱하우스의 동쪽 박공을 받치는 두 버팀목 사이에 들어가는 만큼이다. 버팀목 앞에 놓으면 그 사이의 좁은 틈에 몸이 낀다."""
    wood, fresh = Part("wood"), Part("fresh")  # fresh: 갓 쪼갠 면. 비바람에 바랜 널의 잿빛이 아니라 누런 속살이다
    r = lh.R
    L, DEP, ROWS, RH = 2.16, 0.48, 9, 0.122
    hl = L / 2
    top_z = []

    def billet(cx, cz, w, h, y0, deep, k, lying=False):
        kind = r.random()
        if kind < 0.42:  # 넷으로 쪼갠 조각: 둥근 등과 두 쪼갠 면
            f = r.choice((-1, 1))
            pts = [(-0.5 * f, -0.48), (0.48 * f, -0.46), (0.40 * f, 0.10), (0.05 * f, 0.44), (-0.44 * f, 0.50)]
        elif kind < 0.78:  # 반으로 쪼갠 조각
            u = r.choice((-1, 1))
            pts = [(-0.5, -0.42 * u), (0.5, -0.42 * u), (0.40, 0.12 * u), (0.0, 0.46 * u), (-0.40, 0.12 * u)]
        else:
            pts = [(0.5 * math.cos(math.tau * i / 6 + 0.4), 0.5 * math.sin(math.tau * i / 6 + 0.4)) for i in range(6)]
        area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
        if area < 0:
            pts = pts[::-1]
        pts = [(cx + x * w * r.uniform(0.94, 1.04), cz + z * h * r.uniform(0.94, 1.04)) for x, z in pts]
        warm = r.uniform(1.10, 1.28)
        face = (0.80 * k * warm, 0.80 * k, 0.80 * k / warm * 1.1, 1)
        ids = [fresh.v((x, y0, z)) for x, z in pts]
        uo, vo = r.random(), r.random()
        fresh.face(ids, [(uo + x * 0.5, vo + z * 0.25) for x, z in pts], [face] * len(pts))
        if deep > 0:
            bark = r.random() < 0.5
            for i in range(len(pts)):
                j = (i + 1) % len(pts)
                c = g(k * (0.55 if bark else 0.95), 1.10)
                a, b = pts[i], pts[j]
                quad(wood, [(a[0], y0 + deep, a[1]), (b[0], y0 + deep, b[1]), (b[0], y0, b[1]), (a[0], y0, a[1])],
                     [(uo, vo + deep / 4), (uo + 0.06, vo + deep / 4), (uo + 0.06, vo), (uo, vo)], [mul(c, 0.6)] * 2 + [c] * 2)

    for row in range(ROWS):
        z = 0.10 + RH * row
        x = -hl + r.uniform(0.0, 0.05)
        last = row == ROWS - 1
        while x < hl - 0.05:
            w = r.uniform(0.105, 0.175)
            if last and r.random() < 0.22:  # 맨 윗줄은 군데군데 비었다
                x += w
                continue
            y0 = -DEP / 2 - r.uniform(0.0, 0.07)
            k = r.uniform(0.70, 1.05) * (0.62 + 0.38 * min(1, z / 0.4))
            edge = x < -hl + 0.12 or x > hl - 0.24
            top2 = row >= ROWS - 2
            deep = (DEP + 0.05) if (top2 or edge) else (0.08 if y0 < -DEP / 2 - 0.035 else 0)
            billet(x + w / 2, z + r.uniform(-0.008, 0.008), w * 0.97, RH * 1.02, y0, deep, k)
            x += w
        top_z.append(z)
    zt = 0.10 + RH * (ROWS - 2) + 0.02
    box(wood, (0, 0.02, zt / 2), (hl - 0.03, 0, 0), (0, DEP / 2 - 0.02, 0), (0, 0, zt / 2), g(0.10), skip=("-z",))
    for s in (-1, 1):
        log(wood, (s * (hl + 0.05), -0.10, -0.25), (s * (hl + 0.09), -0.10, 1.38), 0.052, 0.042, g(0.8), sides=6, segs=1)
        log(wood, (s * (hl + 0.05), 0.16, -0.25), (s * (hl + 0.08), 0.16, 1.30), 0.048, 0.040, g(0.72), sides=6, segs=1)
    for y in (-0.14, 0.14):
        log(wood, (-hl, y, 0.03), (hl, y, 0.03), 0.045, 0.040, g(0.45), sides=5, segs=1)
    # 모탕과 둘레에 흩어진 조각
    log(wood, (0.45, -2.15, -0.05), (0.46, -2.15, 0.44), 0.25, 0.235, g(0.72, 1.05), sides=10, segs=1)
    for i, (x, y, a) in enumerate(((-0.15, -1.95, 0.5), (0.0, -2.42, 2.0), (1.0, -2.35, 1.1), (0.92, -1.82, 2.7), (-0.55, -1.55, 0.1))):
        d = Vector((math.cos(a), math.sin(a), 0)) * 0.21
        c = Vector((x, y, 0.045))
        k = r.uniform(0.85, 1.05)
        p, q = c - d, c + d
        s = Vector((-math.sin(a), math.cos(a), 0)) * 0.065
        up = Vector((0, 0, 0.105))
        A, B = [p - s, p + s, p + up * 0.9], [q - s, q + s, q + up * 0.9]
        cb = g(0.82 * k, 1.03)
        for f in ([A[1], B[1], B[2], A[2]], [B[0], A[0], A[2], B[2]], A, B):
            m = sum(f, Vector()) / len(f)
            if len(f) == 3:
                poly(fresh, f, m - (c + Vector((0, 0, 0.01))), mul(cb, 1.15))
                continue
            uv = [((v - m).dot((f[3] - f[0]).normalized()) / 2 + 0.3 * i, (v - m).dot(d.normalized()) / 4 + 0.2 * i) for v in f]  # 결은 길이를 따른다
            if (f[1] - f[0]).cross(f[2] - f[0]).dot(m - (c + Vector((0, 0, 0.01)))) < 0:
                f, uv = f[::-1], uv[::-1]
            quad(fresh, f, uv, [mul(cb, 1.0)] * 4)
    return [wood, fresh], dict(walls=[[-hl - 0.06, -0.12, hl + 0.06, -0.12]], r=0.26, height=1.3, block=[0.45, -2.15, 0.24])


BUILD = {"well": well, "woodpile": woodpile, "storehouse": storehouse, "sty": sty, "trough": trough}


def main(out):
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = {}
    for m in ("wood", "fresh", "turf", "grass", "stone", "field", "hay", "larder"):
        mm = mats[m] = bpy.data.materials.new(m)
        mm.use_nodes = True
        vc = mm.node_tree.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = "Col"
        mm.node_tree.links.new(vc.outputs["Color"], mm.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    info = {}
    for i, (name, fn) in enumerate(BUILD.items()):
        lh.R.seed(2000 + i)
        parts, d = fn()
        d["tris"] = {p.name: sum(len(f[0]) - 2 for f in p.F) for p in parts}
        d["tris"]["all"] = sum(d["tris"].values())
        for key, ps in d.pop("parts", {}).items():  # 창고의 안(in)과 계절마다 다른 것(summer, winter)은 메시를 따로 둔다
            d["tris"]["room_" + key] = sum(len(f[0]) - 2 for p in ps for f in p.F)
            bpy.ops.object.select_all(action="DESELECT")
            obs = [lh.to_object(p, mats[p.mat]) for p in ps]
            for o in obs:
                o.select_set(True)
            bpy.context.view_layer.objects.active = obs[0]
            bpy.ops.object.join()
            obs[0].name = obs[0].data.name = name + "_" + key
        bpy.ops.object.select_all(action="DESELECT")
        obs = [lh.to_object(p, mats[p.mat]) for p in parts]
        for o in obs[:]:
            if o.data.materials[0].name.startswith("grass"):  # 풀 카드는 그림자를 드리우지 않게 따로 둔다
                o.name = o.data.name = name + "_grass"
                obs.remove(o)
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        if len(obs) > 1:
            bpy.ops.object.join()
        obs[0].name = obs[0].data.name = name
        info[name] = d
    bpy.ops.object.select_all(action="SELECT")
    path = os.path.join(out, "yard.glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                              export_vertex_color="ACTIVE", export_normals=True, export_tangents=False)
    info["glb_kb"] = round(os.path.getsize(path) / 1e3, 1)
    json.dump(info, open(os.path.join(out, "yard.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v["tris"] if isinstance(v, dict) else v for k, v in info.items()}))


if __name__ == "__main__":
    main(sys.argv[1])
