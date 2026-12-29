"""해변의 일하는 곳(선착장, 배, 덕장, 통, 함지, 훈제막)을 Blender 스크립트로 만들어 GLB 하나로 내보낸다. (#21)

쓰는 법:
    python3 pipeline/structures/beach.py <out_dir>

만드는 것 (<out_dir>):
- beach.glb: 물체마다 메시 하나. 재질은 이름만 적고 게임(yard.gd)이 입힌다. wood, turf, grass, stone, field는 마당의 물체와 같고,
  fish(말린 대구, 함지에 담긴 것은 cod)만 새 그림이다. 배의 타르와 밧줄, 노의 빛깔은 꼭짓점 색에 담아 wood로 그린다.
  이름이 _refl로 끝나는 것은 물에 비치는 그림에만 쓰는 메시로, 물 밑을 뺐다.
- beach.json: 크기, 삼각형 수, 길을 막는 선. level이 있으면 땅이 아니라 물의 높이(0)에서 잰 자리에 놓는다.
- fish.png: 말린 대구의 겉면. 여기서 코드로 그린다. (출처: 이 저장소, 다른 사람의 자료 없음)

좌표는 yard.py와 같다: x 오른쪽, 앞이 -y, z 위. 모양의 기준은 references/work-fishing.jpg다. (Claude가 정한 결정)
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "terrain"))
import fjord as F  # noqa: E402
import longhouse as lh  # noqa: E402
import rope as rope_wrap  # noqa: E402
import yard as Y  # noqa: E402
from yard import Part, box, fieldstone, g, lerp, log, poly, quad, rnd  # noqa: E402

JX, JY = F.JETTY[0]  # 선착장이 뭍에서 시작하는 자리 (지도의 좌표)
JL = math.dist(*F.JETTY)
BOAT = F.BOAT  # 배의 가운데와 돌린 각도 (지도의 좌표). farm_layout.py도 같은 값을 읽는다


def hemp(k):
    """바랜 삼밧줄의 색: fresh 재질의 누런 칠을 덜어 낸다."""
    return (k * 0.70, k * 0.78, k * 0.96, 1)


def rope(part, a, b, sag, r=0.014, n=8):
    """두 점 사이에 늘어진 밧줄."""
    a, b = Vector(a), Vector(b)
    P = [a.lerp(b, i / n) - Vector((0, 0, sag * 4 * (i / n) * (1 - i / n))) for i in range(n + 1)]
    for i in range(n):
        log(part, P[i], P[i + 1], r, r, hemp(rnd(0.60, 0.72)), sides=4, segs=1, caps=(False, False), twist=0.4)


def coil(part, c, r, turns, th=0.016, col=0.68):
    """감아 둔 밧줄이나 기둥에 두른 매듭. 줄 무늬는 그림이다 (rope.py). part에 "rope"의 Part를 넣는다."""
    k0, old = Vector(c), Part("fresh")  # 뒤에 만드는 것의 난수가 바뀌지 않게, 줄을 한 바퀴씩 만들던 난수를 그대로 쓴다
    _strands(old, c, r, turns, th, col)
    if turns < 4:
        rope_wrap.sleeve(part, k0 - Vector((0, 0, th)), r - th * 0.8, turns * th * 2.1, th=th * 1.7)
    else:
        rope_wrap.heap(part, k0, r + th * 0.7, 0.027 * 4 + th * 1.4, th * (1.6 * ((turns - 1) // 5) + 1.8))


def _strands(part, c, r, turns, th, col):
    n, c = 10, Vector(c)
    for k in range(turns):
        rr, z = r - (0.0 if turns < 4 else 0.027 * (k % 5)), th * (1.7 * k if turns < 4 else 1.6 * (k // 5) + 1)
        P = [c + Vector((rr * math.cos(math.tau * i / n), rr * math.sin(math.tau * i / n), z)) for i in range(n + 1)]
        for i in range(n):
            log(part, P[i], P[i + 1], th, th, hemp(col * rnd(0.88, 1.06)), sides=4, segs=1, caps=(False, False), twist=0.4)


# ---------------------------------------------------------------- 선착장

def deck_z(s):
    """선착장의 바닥 높이. s는 뭍 쪽 끝에서 잰 거리. 자갈밭에서 완만하게 올라가 물 위에서 평평하다."""
    p = F.JETTY_DECK
    for (a, za), (b, zb) in zip(p[:-1], p[1:]):
        if s <= b:
            return lerp(za, zb, max(0.0, (s - a) / (b - a)))
    return p[-1][1]


def plank(part, c, dx, dy, t, k, warm):
    """모서리를 깎은 널. 윗면은 가운데와 어두운 두 모서리의 세 줄이다. 아랫면은 물 위에서 보이지 않아 뺀다."""
    n = dx.cross(dy).normalized()
    L, w, e = dx.length, dy.length, 0.020
    y = dy.normalized()
    uo, vo = rnd(0, 1), rnd(0, 1)
    row = [(-w, t - 0.012, 0.42), (-w + e, t, 1.0), (w - e, t, 1.0), (w, t - 0.012, 0.42)]
    P_ = lambda sx, yy, z: c + dx * sx + y * yy + n * z
    for (y0, z0, k0), (y1, z1, k1) in zip(row[:-1], row[1:]):
        quad(part, [P_(-1, y0, z0), P_(1, y0, z0), P_(1, y1, z1), P_(-1, y1, z1)], [(uo + (y0 + w) / 2, vo), (uo + (y0 + w) / 2, vo + L / 2), (uo + (y1 + w) / 2, vo + L / 2), (uo + (y1 + w) / 2, vo)],
             [g(k * k0, warm)] * 2 + [g(k * k1, warm)] * 2)
    for sy in (-1, 1):
        a, b = P_(-sy, sy * w, -t), P_(sy, sy * w, -t)
        quad(part, [b, a, a + n * (2 * t - 0.012), b + n * (2 * t - 0.012)], [(uo, vo), (uo, vo + L / 2), (uo + 0.02, vo + L / 2), (uo + 0.02, vo)], [g(k * 0.30, warm)] * 4)
    for sx in (-1, 1):  # 마구리
        a, b = P_(sx, -sx * w, -t), P_(sx, sx * w, -t)
        quad(part, [a, b, b + n * 2 * t, a + n * 2 * t], [(uo, vo), (uo + w, vo), (uo + w, vo + 0.02), (uo, vo + 0.02)], [g(k * 0.62, warm)] * 4)


def jetty():
    wood, stone, fresh, hemp_p = Part("wood"), Part("field"), Part("fresh"), Part("rope")
    HW, T = 1.0, 0.024
    bed = lambda s, x: float(F.ground(np.array(JX + x), np.array(JY - s)))
    # 널: 폭과 길이, 바랜 정도가 다르고 발에 밟히는 가운데가 닳았다
    s = 0.0
    while s < JL + 0.42:
        w = rnd(0.15, 0.25)
        k, warm = rnd(0.66, 0.98), rnd(0.93, 0.99)
        m = s + w / 2
        yaw = rnd(-0.014, 0.014)
        up = Vector((0, 0, deck_z(m) - T + rnd(-0.006, 0.003)))
        d = Vector((math.cos(yaw), math.sin(yaw), rnd(-0.004, 0.004)))
        q = Vector((-math.sin(yaw), math.cos(yaw), -(deck_z(m + 0.05) - deck_z(m - 0.05)) / 0.1))
        c, hx = Vector((rnd(-0.04, 0.04), -m, 0)) + up, HW + rnd(-0.05, 0.07)
        # 널 사이를 비우면 멀리서 검은 틈이 화소보다 가늘어져 점선처럼 깜박인다. 그래서 널을 맞대고, 모서리를 깎아 어둡게 칠한다
        plank(wood, c, d * hx, q * (w / 2 + 0.001), T, k, warm)
        s += w
    END = s
    # 널을 받치는 긴 통나무 셋과, 말뚝 사이의 가로대
    for x in (-0.80, 0.02, 0.78):
        for a, b in ((0.05, 4.8), (4.7, 9.0), (8.9, END - 0.05)):
            log(wood, (x + rnd(-0.03, 0.03), -a, deck_z(a) - 0.145), (x + rnd(-0.03, 0.03), -b, deck_z(b) - 0.145), rnd(0.085, 0.10), rnd(0.08, 0.095), g(rnd(0.42, 0.55)), sides=7, segs=2)
    PILES = [1.55, 4.35, 7.15, 9.95, END - 0.16]
    for i, s in enumerate(PILES):
        z = deck_z(s) - 0.30
        for dy in (-0.13, 0.13):
            log(wood, (-1.22, -s + dy, z), (1.22, -s + dy, z + rnd(-0.03, 0.03)), 0.062, 0.055, g(rnd(0.40, 0.5)), sides=6, segs=1)
        for sx in (-1, 1):
            x = sx * 1.045
            zb = bed(s, x) - 0.35
            zt = deck_z(s) + rnd(0.42, 0.80)
            # 물에 잠긴 곳은 젖고 물때가 끼어 검고, 위는 볕에 바랬다
            wet = lambda t, a=zb, b=zt: g(lerp(0.16, 0.30, min(1, max(0, lerp(a, b, t) + 0.6) / 0.6)) if lerp(a, b, t) < 0.05 else lerp(0.34, 0.92, min(1, (lerp(a, b, t) - 0.05) / 0.45)))
            log(wood, (x + rnd(-0.05, 0.05), -s + rnd(-0.03, 0.03), zb), (x + rnd(-0.02, 0.02), -s, zt), 0.115, 0.098, wet, sides=9, segs=7, bow=0.012)
            if i in (2, 4) and sx > 0:
                coil(hemp_p, (x, -s, deck_z(s) + 0.20), 0.118, 3)
    # 뭍 쪽 끝을 누르는 큰 돌
    for x, s, r in ((-1.32, 0.9, 0.34), (-1.42, 1.75, 0.24), (1.36, 0.75, 0.27), (1.45, 1.6, 0.38), (1.30, 2.45, 0.22), (-1.30, 2.6, 0.27)):
        z = max(bed(s, x), -0.25)
        a = rnd(0, 3)
        fieldstone(stone, Vector((x, -s, z + r * 0.22)), Vector((math.cos(a), math.sin(a), 0.1)) * r, Vector((-math.sin(a), math.cos(a), 0.05)) * r * 0.8, Vector((0, 0, r * 0.62)), rnd(0.5, 0.62))
    # 배를 묶은 밧줄 둘. 배의 자리는 BOAT
    bx, by = BOAT[0] - JX, BOAT[1] - JY
    for sy, s in ((-1, PILES[4]), (1, PILES[2])):
        L = STEM_Y + 0.02
        tip = (bx + math.sin(BOAT[2]) * L * -sy, by + math.cos(BOAT[2]) * L * sy, 0.92)
        rope(fresh, (1.10, -s, deck_z(s) + 0.23), tip, 0.20)
    # 널 위에 감아 둔 밧줄과 들통
    coil(hemp_p, (-0.62, -(JL - 1.4), deck_z(JL)), 0.19, 10)
    Y.bucket(wood, (-0.60, -(JL - 2.3), deck_z(JL)), 0.17, 0.27)
    walls = []
    for sx in (-1, 1):  # 뭍 가까이에서 널의 옆으로 오르내리지 못하게 막는다. 물 위는 걸을 수 있는 범위의 테두리가 막는다
        walls.append([sx * 1.02, -0.45, sx * 1.02, -3.3])
    return [wood, stone, fresh, hemp_p], dict(walls=walls, r=0.04, level=True, height=round(deck_z(JL), 2))


# ---------------------------------------------------------------- 배

STEM_Y = 3.0


def boat():
    """널을 겹쳐 댄 작은 노 젓는 배(길이 6 m, 폭 1.6 m). z 0이 물의 높이다. 앞뒤가 모두 뾰족하고 솟았다.
    바닥에 깐 널이 물보다 6 cm 높아서, 배 안으로 물이 비쳐 보이지 않는다."""
    tar, wood, fresh = Part("tar"), Part("wood"), Part("fresh")
    NS, NT = 5, 18  # 널의 수(한쪽), 길이의 칸
    B = lambda t: 0.80 * max(0.0, 1 - abs(t) ** 2.3) ** 0.80
    S_ = lambda t: 0.40 + 0.50 * abs(t) ** 2.6
    K = lambda t: -0.24 + 0.10 * abs(t) ** 4

    def hull(u, t, off=0.0):
        """u: 용골 0 → 뱃전 1. t: -1(이물, 앞) → 1(고물)."""
        a = u * math.pi / 2
        x = B(t) * (math.sin(a) ** 0.92) + 0.028
        z = K(t) + (S_(t) - K(t)) * (0.42 * u + 0.58 * u ** 2.3)
        y = t * lerp(2.32, STEM_Y, max(0.0, (z + 0.24) / 1.14) ** 0.62)
        return Vector((x + off, y, z))

    ts = [math.copysign(abs(i / NT * 2 - 1) ** 0.86, i / NT * 2 - 1) for i in range(NT + 1)]
    us = [0.0, 0.24, 0.45, 0.65, 0.83, 1.0]
    lit = lambda z: lerp(0.40, 1.0, min(1, max(0, (z + 0.02) / 0.22)))  # 물에 닿는 곳은 젖어 어둡다
    for sx in (-1, 1):
        M = lambda p: Vector((sx * p.x, p.y, p.z))

        def strip(part, A, C, va, vc, ca, cc, out, under=None):
            """길이를 따라 이어진 두 줄 A, C 사이의 띠."""
            ia, ic = [part.v(M(p)) for p in A], [part.v(M(p)) for p in C]
            L = [0.0]
            for i in range(NT):
                L.append(L[-1] + (A[i + 1] - A[i]).length)
            for i in range(NT):
                ids = [ia[i], ia[i + 1], ic[i + 1], ic[i]]
                uv = [(va, L[i] / 4), (va, L[i + 1] / 4), (vc, L[i + 1] / 4), (vc, L[i] / 4)]
                cs = [ca(A[i]), ca(A[i + 1]), cc(C[i + 1]), cc(C[i])]
                n = (A[i + 1] - A[i]).cross(C[i + 1] - A[i]) + (C[i + 1] - A[i]).cross(C[i] - A[i])
                m = (A[i] + A[i + 1] + C[i] + C[i + 1]) / 4
                # 바깥은 배 안의 한 점에서 멀어지는 쪽이다. x만 보고 정하면 앞뒤 끝과 겹친 널의 아래 모서리에서 면이 뒤집혀 틈으로 안이 비친다
                to = under or Vector((m.x, m.y * 0.35, m.z - 0.45)) * out
                flip = n.dot(to) < 0
                if sx < 0:
                    flip = not flip
                if flip:
                    ids, uv, cs = ids[::-1], uv[::-1], cs[::-1]
                part.face(ids, uv, cs)

        for k in range(NS):
            q, vo = rnd(0.72, 0.98), rnd(0, 1)
            lap = 0.030
            lo = [hull(us[k], t, lap if k else 0.0) - Vector((0, 0, 0.022 if k else 0)) for t in ts]
            hi = [hull(us[k + 1], t) for t in ts]
            um = lerp(us[k], us[k + 1], 0.80)  # 널의 위쪽 끝은 위 널의 그늘에 들어 어둡다. 그래야 겹친 줄이 멀리서도 읽힌다
            mid = [lo[i].lerp(hull(um, t, lap * 0.3 if k else 0.0), 1.0) for i, t in enumerate(ts)]
            top = 0.20 if k < NS - 1 else 0.90
            strip(tar, lo, mid, vo, vo + 0.07, lambda p, q=q: g(q * 1.15 * lit(p.z)), lambda p, q=q: g(q * 0.85 * lit(p.z)), 1)
            strip(tar, mid, hi, vo + 0.07, vo + 0.10, lambda p, q=q: g(q * 0.85 * lit(p.z)), lambda p, q=q: g(q * top * lit(p.z)), 1)
            if k:  # 겹친 널의 아래 모서리
                inn = [hull(us[k], t) - Vector((0, 0, 0.016)) for t in ts]
                strip(tar, inn, lo, vo, vo + 0.012, lambda p: g(0.16), lambda p, q=q: g(q * 0.42 * lit(p.z)), 1, Vector((0.3, 0, -1)))
            i0, i1 = [hull(us[k], t, -0.022) for t in ts], [hull(us[k + 1], t, -0.022) for t in ts]
            # 겉널과 속널 사이의 어두운 막: 겹친 틈과 이물, 고물의 옆으로 배 안이 비치지 않게 한다
            strip(tar, [p - Vector((0, 0, 0.03)) for p in [hull(us[k], t, -0.010) for t in ts]], [hull(us[k + 1], t, -0.010) for t in ts], vo, vo + 0.1, lambda p: g(0.10), lambda p: g(0.10), 1)
            if us[k + 1] > 0.4:
                strip(tar, i0, i1, vo + 0.3, vo + 0.40, lambda p, q=q: g(q * 0.55), lambda p, q=q: g(q * 0.78), -1)
        # 뱃전의 테
        rail = [hull(1.0, t, 0.012) + Vector((0, 0, 0.004)) for t in ts]
        for i in range(NT):
            log(tar, M(rail[i]), M(rail[i + 1]), 0.026, 0.026, g(0.92), sides=5, segs=1, caps=(False, False), twist=0.3)
        # 늑재: 안쪽을 따라 휜 각재
        for t in (-0.62, -0.32, 0.0, 0.32, 0.62):
            P = [M(hull(u, t, -0.045)) for u in (0.45, 0.62, 0.80, 0.985)]
            for a, b in zip(P[:-1], P[1:]):
                log(tar, a, b, 0.028, 0.026, g(0.70), sides=4, segs=1, caps=(False, False), twist=0.78)
        # 노걸이
        for t in (-0.30, 0.22):
            p = M(hull(1.0, t, 0.0))
            box(tar, p + Vector((0, 0, 0.055)), (0.022, 0, 0), (0, 0.14, 0), (0, 0, 0.032), g(0.86), grain=1)
            # 노를 받는 턱은 노의 이물 쪽에 선다: 노를 당기면 물이 노를 앞으로 민다 (#61)
            box(tar, p + Vector((0, -0.10, 0.125)), (0.020, 0, 0), (0, 0.028, -0.012), (0, 0, 0.055), g(0.80), grain=2)
    # 용골과 이물, 고물: 휘어 올라간 각재. 뱃전보다 20 cm 솟았다
    for sg in (-1, 1):
        P = [Vector((0, 0, -0.27))] + [Vector((0, sg * lerp(2.32, STEM_Y, max(0.0, (z + 0.24) / 1.14) ** 0.62) * 1.012, z)) for z in (-0.20, -0.06, 0.16, 0.42, 0.70, 0.92, 1.10)]
        P[-1].y += sg * -0.015
        for i, (a, b) in enumerate(zip(P[:-1], P[1:])):
            d = (b - a) / 2
            n = Vector((0, d.z, -d.y)).normalized()
            box(tar, (a + b) / 2, (0.034, 0, 0), n * (0.050 if i else 0.04), d * 1.03, g(0.80 * lit(b.z - 0.05)), grain=2)
    # 바닥에 깐 널 (물보다 6 cm 높다)
    zf = 0.06

    def half_at(t):
        lo, hi = 0.0, 1.0
        for _ in range(24):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if hull(m, t).z < zf else (lo, m)
        return hull(lo, t).x - 0.004, hull(lo, t).y

    row = [half_at(t) for t in ts]
    nb = 7
    for j in range(nb):
        k = rnd(0.55, 0.80)
        for i in range(NT):
            (w0, y0), (w1, y1) = row[i], row[i + 1]
            a, b = -1 + 2 * j / nb + 0.012, -1 + 2 * (j + 1) / nb - 0.012
            quad(wood, [(a * w0, y0, zf), (b * w0, y0, zf), (b * w1, y1, zf), (a * w1, y1, zf)],
                 [(j * 0.13, y0 / 4), (j * 0.13 + 0.1, y0 / 4), (j * 0.13 + 0.1, y1 / 4), (j * 0.13, y1 / 4)], [g(k)] * 4)
    poly(wood, [(w * s, y, zf - 0.008) for s, seq in ((1, row), (-1, row[::-1])) for w, y in seq], (0, 0, 1), g(0.10))
    # 앉는 널 셋
    for t in (-0.46, 0.06, 0.55):
        p = hull(0.84, t, -0.03)
        box(wood, (0, p.y, p.z), (p.x, 0, 0), (0, 0.105, 0), (0, 0, 0.016), g(rnd(0.78, 0.95)), grain=0)
    # 그물과 물고기를 담는 들통, 물 퍼내는 바가지
    Y.bucket(wood, (0.25, -0.52, zf), 0.16, 0.25)  # 노 젓는 사람의 등 뒤. 앞에 두면 다리와 겹친다
    hemp_p = Part("rope")
    coil(hemp_p, (0.05, -1.55, zf + 0.02), 0.17, 10)
    # 게임이 읽는 자리 (게임의 좌표: x 오른쪽, y 위, z 이물 쪽). 노가 닿는 곳, 앉는 널의 위, 바닥, 얹어 둔 노의 두 끝 (#61)
    xyz = lambda p: [round(p.x, 3), round(p.z, 3), round(-p.y, 3)]
    locks = [xyz(hull(1.0, t, 0.0) + Vector((0, -0.045, 0.114))) for t in (-0.30, 0.22)]
    seats = [xyz(Vector((0, p.y, p.z + 0.016))) for p in (hull(0.84, t, -0.03) for t in (-0.46, 0.06, 0.55))]
    lay = [[[-0.30, 0.335, -1.55], [-0.12, 0.385, 1.40]], [[-0.07, 0.335, -1.45], [-0.15, 0.385, 1.50]]]
    return [tar, wood, fresh, hemp_p], dict(walls=[], level=True, bob=True, height=1.1, locks=locks, seats=seats, floor=zf, lay=lay)


OAR = dict(grip=0.70, out=2.25)  # 뱃전에 닿는 곳에서 손잡이의 끝까지, 날의 끝까지 (m)


def oar():
    """노 하나. 원점은 뱃전에 닿는 곳이고, 날은 +x 쪽, 날의 넓은 면은 z 쪽으로 선다. 날은 북유럽의 배처럼 좁고 길다. (Claude가 정한 결정)"""
    fresh = Part("fresh")
    #        x      폭     두께
    prof = [(-0.70, 0.015, 0.015), (-0.685, 0.0185, 0.0185), (-0.52, 0.0175, 0.0175), (-0.44, 0.022, 0.022), (0.0, 0.025, 0.025), (0.60, 0.024, 0.024),
            (1.35, 0.021, 0.021), (1.52, 0.030, 0.018), (1.70, 0.047, 0.013), (2.02, 0.055, 0.010), (2.18, 0.052, 0.008), (2.25, 0.036, 0.006)]
    n = 8
    rings = [[fresh.v((x, t * math.sin(math.tau * k / n), w * math.cos(math.tau * k / n))) for k in range(n)] for x, w, t in prof]
    # 쥐는 곳은 손때로 짙고, 뱃전에 닿는 곳은 닳아 밝다
    tone = lambda x: g(0.40 if x < -0.45 else 0.62 if abs(x) < 0.05 else 0.52)
    for (x0, w0, _), (x1, w1, _), a, b in zip(prof[:-1], prof[1:], rings[:-1], rings[1:]):
        for k in range(n):
            q = (k + 1) % n
            u0, u1 = 0.31 + 0.022 * k, 0.31 + 0.022 * (k + 1)
            fresh.face([a[q], a[k], b[k], b[q]], [(u1, x0 / 4), (u0, x0 / 4), (u0, x1 / 4), (u1, x1 / 4)], [tone(x0), tone(x0), tone(x1), tone(x1)])
    fresh.face(rings[0], [(0.5, 0.5)] * n, [g(0.60)] * n)
    fresh.face(rings[-1][::-1], [(0.5, 0.5)] * n, [g(0.60)] * n)
    return [fresh], dict(walls=[], **OAR)


# ---------------------------------------------------------------- 덕장과 말린 대구

def fish(part, top, yaw, L, lean):
    """꼬리를 위로 매단 말린 대구 하나. 머리를 떼고 말려서 몸이 조금 뒤틀렸다."""
    top = Vector(top)
    prof = [(0.0, 0.066, 0.004), (0.085, 0.030, 0.009), (0.13, 0.020, 0.012), (0.34, 0.044, 0.024), (0.66, 0.070, 0.030), (0.90, 0.066, 0.028), (1.0, 0.040, 0.012)]
    v0 = rnd(0, 1) < 0.5
    tw, rows, nr = rnd(-0.35, 0.35), [], []
    for s, w, t in prof:
        a = yaw + tw * s
        ex, ey = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
        c = top + Vector((lean[0] * s * s, lean[1] * s * s, -s)) * L
        k = L / 0.62
        rows.append([part.v(c + ex * w * k), part.v(c + ey * t * k), part.v(c - ex * w * k), part.v(c - ey * t * k)])
        nr.append([(ex * 0.6 + ey * 0.4).normalized(), ey, (-ex * 0.6 - ey * 0.4).normalized(), -ey])
    q = rnd(0.72, 1.0)
    for i in range(len(prof) - 1):
        for j in range(4):
            j2 = (j + 1) % 4
            ids = [rows[i][j], rows[i + 1][j], rows[i + 1][j2], rows[i][j2]]
            # 앞면(0→1→2)은 살, 뒷면(2→3→0)은 껍질
            ua, ub = ((0.0, 0.25), (0.25, 0.5), (0.5, 0.75), (0.75, 1.0))[(j + 2) % 4 if v0 else j]
            uv = [(ua, 1 - prof[i][0]), (ua, 1 - prof[i + 1][0]), (ub, 1 - prof[i + 1][0]), (ub, 1 - prof[i][0])]
            part.face(ids, uv, [g(q)] * 4, normals=[nr[i][j], nr[i + 1][j], nr[i + 1][j2], nr[i][j2]])
    # 지느러미: 등에 셋, 배에 둘. 마르면서 꼬리 쪽으로 누웠다
    side = 1 if v0 else -1
    for sd, s0, s1, h in ((side, 0.17, 0.34, 0.034), (side, 0.38, 0.58, 0.040), (side, 0.66, 0.82, 0.044), (-side, 0.20, 0.36, 0.030), (-side, 0.42, 0.60, 0.034)):
        at = lambda s: next(lerp(wa, wb, (s - sa) / (sb - sa)) for (sa, wa, _), (sb, wb, _) in zip(prof[:-1], prof[1:]) if sa <= s <= sb)
        pt = []
        for s, ext in ((s0, 0.0), (s1, 0.0), (s0 + (s1 - s0) * 0.25, h)):
            a = yaw + tw * s
            ex = Vector((math.cos(a), math.sin(a), 0))
            pt.append(top + Vector((lean[0] * s * s, lean[1] * s * s, -s)) * L + ex * sd * (at(s) - 0.006 + ext) * (L / 0.62))
        nn = (pt[1] - pt[0]).cross(pt[2] - pt[0]).normalized()
        for rev in (0, 1):
            ids = [part.v(p_ + nn * (0.0015 if not rev else -0.0015)) for p_ in pt]
            uv = [(0.75, 1 - s0), (0.75, 1 - s1), (0.78, 1 - s0)]
            part.face(ids[::-1] if rev else ids, uv[::-1] if rev else uv, [g(q * 0.72)] * 3, normals=[-nn if rev else nn] * 3)


def rack(empty=0.0):
    """X자로 엮은 다리 둘에 장대를 걸친 덕장(길이 4 m). 꼬리끼리 묶은 대구를 장대에 두 마리씩 걸친다."""
    wood, fresh, fp = Part("wood"), Part("fresh"), Part("fish")
    hl, H = 1.72, 1.92
    for sx in (-1, 1):
        x = sx * hl
        for sy, dx in ((-1, -0.05), (1, 0.05)):
            foot, cross = Vector((x + dx + sx * rnd(0.0, 0.08), sy * rnd(0.72, 0.84), -0.12)), Vector((x + dx, 0, H - 0.075))
            d = (cross - foot).normalized()
            log(wood, foot, cross + d * rnd(0.30, 0.46), 0.052, 0.040, lambda t: g(lerp(0.45, 0.92, min(1, t * 3))), sides=7, segs=2, bow=0.02)
        for k in range(3):  # 엮은 밧줄
            log(fresh, (x - 0.10, 0.052 - 0.02 * k, H - 0.12 + 0.03 * k), (x + 0.10, -0.045 + 0.02 * k, H - 0.03 + 0.02 * k), 0.018, 0.018, g(0.6), sides=5, segs=1)
    pole = lambda x: H - 0.030 * (1 - (x / hl) ** 2)
    log(wood, (-hl - 0.32, 0, H), (hl + 0.36, 0, H), 0.050, 0.042, g(0.88), sides=8, segs=3)
    x, gaps = -hl + 0.24, []
    while x < hl - 0.2:
        if rnd(0, 1) < empty:
            gaps.append([round(x, 3), round(pole(x) + 0.02, 3)])  # 빈 자리: 게임이 낚아 온 물고기를 건다 (#62)
        else:
            log(fresh, (x - 0.010, 0, pole(x)), (x + 0.012, 0, pole(x)), 0.060, 0.060, g(0.55), sides=6, segs=1, caps=(False, False))
            for sy in (-1, 1):
                L = rnd(0.50, 0.74)
                fish(fp, (x + rnd(-0.012, 0.012), sy * 0.066, pole(x) + 0.02), rnd(-0.45, 0.45), L, (rnd(-0.03, 0.03), sy * rnd(0.02, 0.07)))
        x += rnd(0.135, 0.185)
    return [wood, fresh, fp], dict(walls=[[-hl, 0, hl, 0]], r=0.34, height=2.3, gaps=gaps)


# ---------------------------------------------------------------- 통과 함지

def staves(part, c, axis, r, h, bulge, n=14, lid=True, k=1.0, inner=0.0):
    """널을 이어 테를 두른 통. axis는 통이 선 방향. inner가 0보다 크면 뚜껑 없이 그 깊이까지 비었다."""
    c, z = Vector(c), Vector(axis).normalized()
    x = z.orthogonal().normalized()
    y = z.cross(x)
    R = lambda t: r * (1 + bulge * (1 - (2 * t - 1) ** 2))
    P = lambda a, t, rr: c + z * (h * t) + (x * math.cos(a) + y * math.sin(a)) * rr
    lv = [0.0, 0.25, 0.5, 0.75, 1.0]
    for i in range(n):
        a0, a1 = math.tau * i / n, math.tau * (i + 1) / n
        q, uo = k * rnd(0.72, 1.0), rnd(0, 1)
        for t0, t1 in zip(lv[:-1], lv[1:]):
            quad(part, [P(a0, t0, R(t0)), P(a1, t0, R(t0)), P(a1, t1, R(t1)), P(a0, t1, R(t1))],
                 [(uo, h * t0 / 4), (uo + 0.06, h * t0 / 4), (uo + 0.06, h * t1 / 4), (uo, h * t1 / 4)], [g(q * lerp(0.70, 1.0, t0))] * 2 + [g(q * lerp(0.70, 1.0, t1))] * 2)
        ri = r - 0.022
        quad(part, [P(a0, 1, R(1)), P(a1, 1, R(1)), P(a1, 1, ri), P(a0, 1, ri)], [(uo, 0), (uo + 0.06, 0), (uo + 0.06, 0.01), (uo, 0.01)], [g(q)] * 4)
        dep = inner if inner > 0 else 0.05
        quad(part, [P(a1, 1 - dep / h, ri), P(a0, 1 - dep / h, ri), P(a0, 1, ri), P(a1, 1, ri)], [(uo, 0), (uo + 0.06, 0), (uo + 0.06, dep / 4), (uo, dep / 4)], [g(q * 0.35)] * 2 + [g(q * 0.7)] * 2)
        for t0 in (0.10, 0.27, 0.73, 0.90) if h > 0.5 else (0.18, 0.72):  # 버들로 엮은 테
            t1 = t0 + 0.045 / h * 0.8
            rr = max(R(t0), R(t1)) + 0.010
            quad(part, [P(a0, t0, rr), P(a1, t0, rr), P(a1, t1, rr), P(a0, t1, rr)], [(0.1, i / n), (0.1, (i + 1) / n), (0.13, (i + 1) / n), (0.13, i / n)], [g(0.36 * k)] * 4)
            quad(part, [P(a0, t1, rr), P(a1, t1, rr), P(a1, t1, rr - 0.012), P(a0, t1, rr - 0.012)], [(0, 0)] * 4, [g(0.42 * k)] * 4)
    t = 1 - (inner if inner > 0 else 0.05) / h
    nb = 4
    for j in range(nb):  # 뚜껑이나 바닥의 널
        a, b = -1 + 2 * j / nb, -1 + 2 * (j + 1) / nb
        ri = r - 0.022
        ca, cb = math.sqrt(max(0, 1 - a * a)), math.sqrt(max(0, 1 - b * b))
        m = c + z * (h * t)
        q = [m + x * (a * ri) - y * (ca * ri), m + x * (b * ri) - y * (cb * ri), m + x * (b * ri) + y * (cb * ri), m + x * (a * ri) + y * (ca * ri)]
        quad(part, q, [(j * 0.2, -ca * ri / 4), (j * 0.2 + 0.1, -cb * ri / 4), (j * 0.2 + 0.1, cb * ri / 4), (j * 0.2, ca * ri / 4)], [g(k * rnd(0.6, 0.85) * (0.5 if inner > 0 else 1))] * 4)


def barrels():
    wood, fresh = Part("wood"), Part("fresh")
    at = [(-0.52, 0.10, 0.30, 0.86), (0.18, 0.42, 0.27, 0.76)]
    for x, y, r, h in at:
        staves(wood, (x, y, -0.02), (rnd(-0.02, 0.02), rnd(-0.02, 0.02), 1), r, h, 0.13)
    # 누운 통과 굄돌
    staves(wood, (0.35, -0.42, 0.315), (0.92, -0.38, 0.0), 0.27, 0.78, 0.13)
    box(wood, (0.56, -0.80, 0.035), Vector((0.92, -0.38, 0)).normalized() * 0.16, Vector((0.38, 0.92, 0)).normalized() * 0.05, (0, 0, 0.045), g(0.6), grain=0)
    hemp_p = Part("rope")
    coil(hemp_p, (-0.38, -0.62, 0.0), 0.25, 15, th=0.018)
    return [wood, fresh, hemp_p], dict(walls=[[-0.52, 0.10, 0.18, 0.42], [0.40, -0.44, 1.0, -0.69]], r=0.36, height=0.9)


def tubs():
    """덕장 옆의 함지 둘: 큰 함지에 손질할 대구가 담겼다."""
    wood, fp = Part("wood"), Part("cod")  # cod: 바람에 흔들리지 않는 대구
    staves(wood, (0, 0, -0.02), (0, 0, 1), 0.38, 0.42, 0.0, n=16, inner=0.15)
    staves(wood, (0.72, 0.20, -0.02), (0, 0, 1), 0.27, 0.32, 0.0, n=13, inner=0.20)
    for i in range(7):
        a = rnd(0, math.tau)
        c = Vector((math.cos(a) * rnd(0.02, 0.10), math.sin(a) * rnd(0.02, 0.10), 0.29 + 0.022 * i))
        L = rnd(0.50, 0.60)
        k = len(fp.V)
        fish(fp, (0, 0, L / 2), 0.0, L, (0, 0))
        b = rnd(0, math.tau)
        for q in range(k, len(fp.V)):  # 세운 것을 눕힌다
            x, y, z = fp.V[q]
            fp.V[q] = (c.x + z * math.cos(b) - x * math.sin(b), c.y + z * math.sin(b) + x * math.cos(b), c.z + y + 0.05 * abs(z / L) ** 2)
        for f in [f for f in fp.N if fp.F[f][0][0] >= k]:
            fp.N[f] = [Vector((-n.x * math.sin(b), n.x * math.cos(b), n.y)) for n in fp.N[f]]
    return [wood, fp], dict(walls=[[0, 0, 0.72, 0.20]], r=0.36, height=0.45)


def fish_tex(path):
    """말린 대구의 겉면 (256 × 256). 왼쪽 반은 갈라 편 살, 오른쪽 반은 껍질이다. 위가 꼬리다."""
    n = 256
    r = np.random.default_rng(2101)
    N = lambda sy, sx: (lambda a: (a - a.min()) / (a.max() - a.min()))(ndimage.gaussian_filter(r.normal(size=(n, n)), (sy, sx), mode="wrap"))
    v, u = np.mgrid[0:n, 0:n] / n
    big, fine, run = N(14, 9), N(2.0, 1.2), N(9, 1.6)
    flesh = np.array([0.76, 0.67, 0.52]) * (0.72 + 0.34 * big + 0.16 * (run - 0.5) + 0.10 * (fine - 0.5))[..., None]
    f = u * 2  # 살의 가로 자리 0~1: 가운데에 등뼈를 뺀 골과, 비스듬한 갈비 자국
    groove = np.exp(-((f - 0.5) / 0.07) ** 2)
    ribs = 0.5 + 0.5 * np.sin((v * 34 + np.abs(f - 0.5) * 9) * 2 * np.pi)
    flesh *= (1 - 0.42 * groove * (v > 0.12))[..., None]
    flesh *= (1 - 0.10 * ribs * np.clip((v - 0.3) * 5, 0, 1) * np.clip((0.85 - v) * 8, 0, 1))[..., None]
    flesh = flesh * (1 - 0.25 * (big > 0.62)[..., None]) + np.array([0.52, 0.38, 0.25]) * 0.25 * (big > 0.62)[..., None]
    s = u * 2 - 1  # 껍질: 가운데(등)가 어둡고 옆이 은빛
    back = np.exp(-((s - 0.5) / 0.26) ** 2)
    skin = np.array([0.66, 0.63, 0.55]) * (0.82 + 0.28 * fine)[..., None]
    skin = skin * (1 - 0.55 * back)[..., None] + np.array([0.27, 0.26, 0.20]) * 0.55 * back[..., None]
    spots = ndimage.gaussian_filter((r.random((n, n)) > 0.985).astype(float), 1.6)
    skin *= (1 - 0.35 * np.clip(spots / 0.05, 0, 1) * np.clip(back * 2, 0, 1))[..., None]
    col = np.where((u < 0.5)[..., None], flesh, skin)
    tail = np.clip((0.12 - v) / 0.05, 0, 1)[..., None]  # 꼬리지느러미: 어둡고 살이 줄줄이 갈라졌다
    ray = (0.75 + 0.25 * np.sin(u * 2 * np.pi * 26))[..., None]
    col = col * (1 - tail) + np.array([0.36, 0.31, 0.23]) * ray * tail
    Image.fromarray((np.clip(col, 0, 1) * 255).round().astype(np.uint8)).save(path)


BUILD = {"jetty": jetty, "boat": boat, "rack1": lambda: rack(0.04), "rack2": lambda: rack(0.10), "rack3": lambda: rack(0.45),
         "barrels": barrels, "tubs": tubs, "smokehouse": lambda: Y.storehouse(smoke=True), "oar": oar}
REFLECT = {"jetty": -0.02, "boat": -0.03}  # 물에 비치는 그림에 넣을 것: 이 높이보다 아래의 면은 뺀다


def above(p, z):
    """물 밑의 면을 뺀 복사본."""
    q = Part(p.name, p.mat)
    q.V = list(p.V)
    for i, f in enumerate(p.F):
        if max(p.V[j][2] for j in f[0]) > z + 0.05:
            q.F.append(f)
            if i in p.N:
                q.N[len(q.F) - 1] = p.N[i]
    q.V = [(x, y, max(h, z)) for x, y, h in q.V]
    return q


# 재질을 하나로: 배의 타르와 밧줄, 새 나무의 빛깔을 꼭짓점 색에 곱해서 모두 wood로 그린다. 재질마다 그리기 호출이 따로 들어서,
# 처음에는 해변의 물체가 처음 화면에서 40번을 더 불렀다. 값은 선형 색이다 (Claude가 정한 결정)
lin = lambda c: tuple(((x + 0.055) / 1.055) ** 2.4 for x in c)
TINT = {"tar": lin((0.60, 0.49, 0.42)), "fresh": lin((1.30, 1.16, 0.92)), "iron": lin((0.62, 0.66, 0.72))}


def merge_wood(parts):
    """tar와 fresh를 wood에 합친다."""
    out = [p for p in parts if p.mat not in TINT]
    wood = next((p for p in out if p.mat == "wood"), None)
    if wood is None:
        wood = Part("wood")
        out.insert(0, wood)
    for p in parts:
        if p.mat not in TINT:
            continue
        t, n, m = TINT[p.mat], len(wood.V), len(wood.F)
        wood.V += p.V
        for i, (idx, uv, col) in enumerate(p.F):
            wood.F.append((tuple(q + n for q in idx), uv, [tuple(min(1.0, c[k] * t[k]) for k in range(3)) + (1,) for c in col]))
            if i in p.N:
                wood.N[m + i] = p.N[i]
    return out


def export(out, stem, build, seed, reflect=(), mats_used=("wood", "turf", "grass", "stone", "field", "fish", "cod", "hay", "rope")):
    """물체마다 메시 하나로 <stem>.glb와 <stem>.json을 쓴다. 수련장(training.py)도 함께 쓴다."""
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = {}
    for m in mats_used:
        mm = mats[m] = bpy.data.materials.new(m)
        mm.use_nodes = True
        vc = mm.node_tree.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = "Col"
        mm.node_tree.links.new(vc.outputs["Color"], mm.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    info = {}

    def emit(name, parts):
        bpy.ops.object.select_all(action="DESELECT")
        obs = [lh.to_object(p, mats[p.mat]) for p in parts if p.F]
        for o in obs[:]:
            if o.data.materials[0].name.startswith("grass"):
                o.name = o.data.name = name + "_grass"
                obs.remove(o)
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        if len(obs) > 1:
            bpy.ops.object.join()
        obs[0].name = obs[0].data.name = name

    for i, (name, fn) in enumerate(build.items()):
        lh.R.seed(seed + i)
        parts, d = fn()
        d["tris"] = {p.name: sum(len(f[0]) - 2 for f in p.F) for p in parts}
        d["tris"]["all"] = sum(d["tris"].values())
        parts = merge_wood(parts)
        emit(name, parts)
        if name in reflect:
            rp = [above(p, reflect[name]) for p in parts if p.mat == "wood"]
            d["tris"]["refl"] = sum(len(f[0]) - 2 for p in rp for f in p.F)
            emit(name + "_refl", rp)
        info[name] = d
    bpy.ops.object.select_all(action="SELECT")
    path = os.path.join(out, stem + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                              export_vertex_color="ACTIVE", export_normals=True, export_tangents=False)
    info["glb_kb"] = round(os.path.getsize(path) / 1e3, 1)
    json.dump(info, open(os.path.join(out, stem + ".json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v["tris"] if isinstance(v, dict) else v for k, v in info.items()}))


def main(out):
    export(out, "beach", BUILD, 2100, REFLECT)
    fish_tex(os.path.join(out, "fish.png"))


if __name__ == "__main__":
    main(sys.argv[1])
