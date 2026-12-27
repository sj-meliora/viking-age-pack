"""레이드 배(긴 배)의 선체, 갑판, 돛대, 방패를 Blender 스크립트로 만들어 GLB 하나로 내보낸다. (#64)

쓰는 법:
    python3 pipeline/structures/raidship.py <out_dir>

만드는 것 (<out_dir>):
- raidship.glb: ship(선체, 갑판, 궤짝, 돛대), shields(뱃전에 거는 방패), ship_oar(노 하나), ship_refl(물에 비치는 그림에만 쓰는 메시).
  재질은 beach.py와 같이 이름만 적고 게임이 입힌다.
- raidship.json: 삼각형 수와, 게임이 읽는 자리(노 구멍, 앉는 궤짝, 돛대, 키, 물선의 반길이와 반폭).

좌표는 beach.py와 같다: x 오른쪽, 이물이 -y, z 위, z 0이 물의 높이.

크기 (Claude가 정한 결정): 845년은 오세베르그 배(834년에 묻힘)와 고크스타드 배(9세기 말) 사이다. 길이, 폭, 노의 수, 돛은 오세베르그 배의
값(21.6 × 5.1 m, 노 15쌍, 돛대 9~10 m, 돛 90 m²쯤)을 따르고, 옆은 바다로 나가는 고크스타드 배처럼 높인다(가운데에서 물 위로 1.0 m).
출처와 자료마다 다른 값은 wiki/world/raid-ship.md에 있다. 치수는 자료의 숫자만 읽었고, 모양은 여기서 식으로 만든다.
"""
import json
import math
import os
import sys

import bpy  # noqa: F401  (mathutils는 bpy를 불러들인 뒤에 쓸 수 있다)
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import beach as B  # noqa: E402
from yard import Part, box, g, lerp, log, poly, quad, rnd  # noqa: E402

HALF = 2.50  # 뱃전의 반폭
DRAFT, SIDE = 0.80, 1.00  # 가운데의 잠긴 깊이, 물 위로 나온 옆의 높이
END = 10.55  # 가운데에서 이물의 끝까지
TOP = 3.55  # 이물과 고물이 곧게 서는 높이. 그 위는 안으로 말린다
NS, NT = 13, 28  # 널의 수(한쪽), 길이의 칸
PAIRS, ROOM = 15, 0.96  # 노의 쌍, 노 사이의 거리
DECK = 0.10  # 갑판이 물보다 높은 정도. 배 안으로 물이 비쳐 보이지 않게 한다
MAST_Y, MAST = -0.35, 10.0
# 키잡이: 게임은 낚싯배의 키를 잡은 자세를 그대로 옮겨 쓴다. 낚싯배에서 잰 앉는 자리와 키의 축, 바닥 (beach.py, sailing.gd의 좌표를 이 스크립트의 좌표로)
BOAT_SEAT, BOAT_SHAFT, BOAT_FLOOR = Vector((0, 1.515, 0.331)), Vector((-0.655, 1.75, 0.76)), 0.06
HELM_T, AFT = 0.80, 0.98  # 키를 거는 자리, 고물의 높은 갑판. 뱃전이 높아서 바닥을 높여야 손이 키에 닿는다


def stem_y(z):
    """이물과 고물의 옆모습: 높이 z에서 가운데로부터의 거리."""
    k = max(0.0, min(1.0, (z + DRAFT) / (DRAFT + TOP)))
    return lerp(6.4, END, math.sqrt(1 - (1 - k) ** 2.2) ** 1.15)  # 용골에서 둥글게 휘어 올라가, 위에서는 곧게 선다


def hull(u, t, off=0.0):
    """u: 용골 0 → 뱃전 1. t: -1(이물, 앞) → 1(고물)."""
    e = abs(t)
    half = HALF * max(0.0, 1 - e ** 2.25) ** 0.78
    sheer = SIDE + 1.10 * e ** 2.4
    keel = -DRAFT + 0.22 * e ** 5
    a = u * math.pi / 2
    x = half * math.sin(a) ** lerp(0.95, 1.7, e ** 2) + 0.05  # 끝으로 갈수록 V자로 날카로워진다
    z = keel + (sheer - keel) * (0.40 * u + 0.60 * u ** 2.2)
    return Vector((x + off, t * stem_y(z), z))


def wet(z):
    return lerp(0.42, 1.0, min(1, max(0, (z + 0.04) / 0.30)))  # 물에 닿는 곳은 젖어 어둡다


def planking(part, ts, us):
    """겹쳐 댄 널. 널마다 빛깔이 조금 다르고, 위 널의 그늘과 아래 모서리를 넣는다."""
    for sx in (-1, 1):
        M = lambda p: Vector((sx * p.x, p.y, p.z))

        def strip(A, C, va, vc, ca, cc, out):
            ia, ic = [part.v(M(p)) for p in A], [part.v(M(p)) for p in C]
            L = [0.0]
            for i in range(NT):
                L.append(L[-1] + (A[i + 1] - A[i]).length)
            for i in range(NT):
                ids = [ia[i], ia[i + 1], ic[i + 1], ic[i]]
                uv = [(va, L[i] / 4), (va, L[i + 1] / 4), (vc, L[i + 1] / 4), (vc, L[i] / 4)]
                cs = [ca(A[i]), ca(A[i + 1]), cc(C[i + 1]), cc(C[i])]
                n = (A[i + 1] - A[i]).cross(C[i] - A[i])
                flip = (n.x > 0) != (out > 0)  # 오른쪽(+x)에서 셈한 바깥
                if sx < 0:
                    flip = not flip
                if flip:
                    ids, uv, cs = ids[::-1], uv[::-1], cs[::-1]
                part.face(ids, uv, cs)

        lap = 0.034
        for k in range(NS):
            q, vo = rnd(0.74, 0.98), rnd(0, 1)
            if hull(us[k + 1], 0).z < -0.30 and hull(us[k + 1], 0.9).z < -0.30:
                continue  # 물 밑 깊은 곳은 보이지 않는다
            lo = [hull(us[k], t, lap if k else 0.0) - Vector((0, 0, 0.020 if k else 0)) for t in ts]
            hi = [hull(us[k + 1], t) for t in ts]
            mid = [hull(lerp(us[k], us[k + 1], 0.80), t, lap * 0.3 if k else 0.0) for t in ts]
            top = 0.24 if k < NS - 1 else 0.90
            strip(lo, mid, vo, vo + 0.09, lambda p: g(q * 1.15 * wet(p.z)), lambda p: g(q * 0.88 * wet(p.z)), 1)
            strip(mid, hi, vo + 0.09, vo + 0.12, lambda p: g(q * 0.88 * wet(p.z)), lambda p: g(q * top * wet(p.z)), 1)
            if k:
                inn = [hull(us[k], t) - Vector((0, 0, 0.014)) for t in ts]
                strip(inn, lo, vo, vo + 0.012, lambda p: g(0.16), lambda p: g(q * 0.42 * wet(p.z)), 1)
            if hi[NT // 2].z > DECK - 0.05 or hi[1].z > DECK:
                i0, i1 = [hull(us[k], t, -0.028) for t in ts], [hull(us[k + 1], t, -0.028) for t in ts]
                strip(i0, i1, vo + 0.3, vo + 0.42, lambda p: g(q * 0.50), lambda p: g(q * 0.76), -1)
        rail = [hull(1.0, t, 0.010) + Vector((0, 0, 0.006)) for t in ts]
        for a, b in zip(rail[:-1], rail[1:]):
            log(part, M(a), M(b), 0.040, 0.040, g(0.90), sides=5, segs=1, caps=(False, False), twist=0.3)


def bar(part, P, W, H, col):
    """굽은 각재: 점 P를 잇는 네모 단면. W는 x 쪽 반폭, H는 굽은 면 안의 반두께. 점들은 x가 0인 면에 있다."""
    rings, L = [], 0.0
    for i, p in enumerate(P):
        d = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        n = Vector((0, d.z, -d.y))
        L += (p - P[i - 1]).length if i else 0
        rings.append(([part.v(p + Vector((sx * W[i], 0, 0)) + n * sn * H[i]) for sx, sn in ((-1, -1), (1, -1), (1, 1), (-1, 1))], L, col(p, i)))
    for (a, la, ca), (b, lb, cb) in zip(rings[:-1], rings[1:]):
        for k in range(4):
            q = (k + 1) % 4
            u0 = 0.1 + 0.21 * k
            part.face([a[k], a[q], b[q], b[k]], [(u0, la / 4), (u0 + 0.06, la / 4), (u0 + 0.06, lb / 4), (u0, lb / 4)], [ca, ca, cb, cb])
    for (r, _, c), rev in ((rings[0], True), (rings[-1], False)):
        ids = r[::-1] if rev else r
        part.face(ids, [(0.5, 0.5)] * 4, [c] * 4)


def stems(part):
    """용골과, 이물과 고물의 휘어 올라간 기둥. 끝은 안으로 말린 소용돌이다(오세베르그 배의 뱀 머리)."""
    bar(part, [Vector((0, y, -DRAFT - 0.05)) for y in (-6.4, -3.0, 0, 3.0, 6.4)], [0.07] * 5, [0.09] * 5, lambda p, i: g(0.35))
    for sg in (-1, 1):
        zs = [-DRAFT - 0.05, -0.74, -0.62, -0.42, -0.15, 0.20, 0.60, 1.05, 1.55, 2.05, 2.55, 3.05]
        P = [Vector((0, stem_y(z) * 1.004, z)) for z in zs]
        P[0].y = 6.4
        r0, turns, n = 0.50, 1.55, 34
        c = Vector((0, END * 1.004 - r0, TOP))
        for i in range(n + 1):
            a = math.tau * turns * i / n
            r = r0 * (1 - 0.80 * i / n)
            P.append(c + Vector((0, r * math.cos(a), r * math.sin(a))))
        m = len(P)
        k = [min(1.0, i / 11) for i in range(m)]
        W = [lerp(0.075, 0.055, k[i]) if i < 12 else lerp(0.055, 0.030, (i - 12) / (m - 13)) for i in range(m)]
        H = [lerp(0.12, 0.085, k[i]) if i < 12 else lerp(0.085, 0.032, (i - 12) / (m - 13)) for i in range(m)]
        bar(part, [Vector((0, sg * p.y, p.z)) for p in P], W, H, lambda p, i: g(0.82 * wet(p.z)))


def half_at(t, z):
    """배 안쪽 바닥의 반폭: 높이 z에서 널까지, 그리고 그 자리의 y."""
    lo, hi = 0.0, 1.0
    for _ in range(24):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if hull(m, t).z < z else (lo, m)
    return hull(lo, t).x - 0.02, hull(lo, t).y


def helm_at():
    """키의 축: 오른쪽 뱃전(이물이 -y라서 -x 쪽) 바깥, 높은 갑판에서 낚싯배와 같은 높이."""
    p = hull(0.93, HELM_T)
    return Vector((-(p.x + 0.15), p.y, AFT + BOAT_SHAFT.z - BOAT_FLOOR))


def deck(wood, ts):
    """배를 가로질러 깐 갑판 널."""
    row = [half_at(t, DECK) for t in ts]
    at = lambda y: next((lerp(a[0], b[0], (y - a[1]) / (b[1] - a[1])) for a, b in zip(row[:-1], row[1:]) if a[1] <= y <= b[1]), 0.0)
    y, end = row[0][1] + 0.05, row[-1][1] - 0.05
    while y < end:
        w = rnd(0.20, 0.30)
        y1, k, v = min(end, y + w), rnd(0.50, 0.80), rnd(0, 1)
        a, b = at(y + 0.012), at(y1)
        if a > 0.05 or b > 0.05:
            quad(wood, [(-a, y + 0.012, DECK), (a, y + 0.012, DECK), (b, y1, DECK), (-b, y1, DECK)],
                 [(v, 0), (v, a / 2), (v + 0.13, b / 2), (v + 0.13, 0)], [g(k)] * 4)
        y = y1
    poly(wood, [(w * s, y, DECK - 0.012) for s, seq in ((1, row), (-1, row[::-1])) for w, y in seq], (0, 0, 1), g(0.10))
    return at


def ports():
    """노 구멍의 가운데 (오른쪽). 갑판보다 45 cm 높다."""
    out = []
    for i in range(PAIRS):
        y = (i - (PAIRS - 1) / 2) * ROOM
        t = y / stem_y(0.55)
        lo, hi = 0.0, 1.0
        for _ in range(24):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if hull(m, t).z < DECK + 0.47 + 0.10 * abs(t) ** 2 else (lo, m)
        out.append((lo, t))
    return out


def ship():
    tar, wood, ropes = Part("tar"), Part("wood"), Part("rope")
    ts = [math.copysign(abs(i / NT * 2 - 1) ** 0.90, i / NT * 2 - 1) for i in range(NT + 1)]
    us = [0.0, 0.13, 0.25, 0.36, 0.46, 0.55, 0.625, 0.695, 0.76, 0.82, 0.88, 0.94, 1.0]
    us = us[:1] + us[1:]
    global NS
    NS = len(us) - 1
    planking(tar, ts, us)
    stems(tar)
    at = deck(wood, ts)
    locks, seats = [], []
    for i, (u, t) in enumerate(ports()):
        for sx in (1, -1):
            p, q = hull(u, t), hull(min(1, u + 0.05), t)
            n = Vector((0, 1, 0)).cross((q - p).normalized())
            n = n if n.x > 0 else -n
            c = Vector((sx * p.x, p.y, p.z))
            n = Vector((sx * n.x, n.y, n.z))
            up = Vector((0, 1, 0)).cross(n).normalized()
            for s, k in ((0.040, 1), (-0.034, -1)):  # 구멍: 바깥과 안쪽에 붙인 어두운 원
                m = 8
                ring = [tar.v(c + n * s + Vector((0, 1, 0)) * 0.075 * math.cos(math.tau * j / m) + up * 0.075 * math.sin(math.tau * j / m)) for j in range(m)]
                a, b, d = (Vector(tar.V[ring[j]]) for j in (0, 1, 2))
                ids = ring if (b - a).cross(d - a).dot(n * k) > 0 else ring[::-1]
                tar.face(ids, [(0.5, 0.5)] * m, [g(0.06)] * m)
            if sx > 0:
                locks.append(c)
        # 궤짝: 노를 당기면 몸이 이물 쪽으로 눕는다. 앉는 사람은 고물을 본다
        y = hull(u, t).y - 0.50
        w = at(y) - 0.42
        if w > 0.45 and y < helm_at().y - 2.5:  # 맨 뒤의 한 쌍은 높은 갑판에 오르는 디딤 자리다
            seats.append(Vector((w, y, DECK + 0.36)))
            for sx in (1, -1):
                k = rnd(0.62, 0.92)
                box(wood, (sx * w, y, DECK + 0.17), (0.30, 0, 0), (0, 0.17, 0), (0, 0, 0.17), g(k), grain=0)
                box(wood, (sx * w, y, DECK + 0.35), (0.315, 0, 0), (0, 0.185, 0), (0, 0, 0.018), g(k * 1.12), grain=0)
    # 뱃전 안쪽의 늑재
    for i in range(-9, 10):
        t = i * ROOM / stem_y(0.6)
        if abs(t) > 0.93:
            continue
        for sx in (1, -1):
            P = [Vector((sx * p.x, p.y, p.z)) for p in (hull(u, t, -0.055) for u in (0.70, 0.80, 0.90, 0.985))]
            for a, b in zip(P[:-1], P[1:]):
                log(tar, a, b, 0.040, 0.036, g(0.66), sides=4, segs=1, caps=(False, False), twist=0.78)
    # 돛대를 받치는 큰 토막과 돛대
    box(wood, (0, MAST_Y, DECK + 0.13), (0.20, 0, 0), (0, 1.55, 0), (0, 0, 0.13), g(0.72), grain=1)
    box(wood, (0, MAST_Y, DECK + 0.28), (0.15, 0, 0), (0, 0.95, 0), (0, 0, 0.07), g(0.80), grain=1)
    log(wood, (0, MAST_Y, DECK), (0, MAST_Y, MAST), 0.135, 0.075, g(0.74), sides=9, segs=4)
    # 고물의 높은 갑판과 키잡이의 궤짝
    shaft = helm_at()
    d = shaft - BOAT_SHAFT
    y0 = shaft.y - 1.55
    rows = [half_at(t, AFT) for t in ts]
    rows = [(w, y) for w, y in rows if y > y0]
    wid = lambda y: next((lerp(a[0], b[0], (y - a[1]) / (b[1] - a[1])) for a, b in zip(rows[:-1], rows[1:]) if a[1] <= y <= b[1]), rows[0][0] if y < rows[0][1] else 0.0)
    y = y0
    while y < rows[-1][1] - 0.1:
        y1, k, v = y + rnd(0.20, 0.28), rnd(0.52, 0.80), rnd(0, 1)
        a, b = wid(y + 0.012), wid(min(y1, rows[-1][1]))
        quad(wood, [(-a, y + 0.012, AFT), (a, y + 0.012, AFT), (b, y1, AFT), (-b, y1, AFT)], [(v, 0), (v, a / 2), (v + 0.13, b / 2), (v + 0.13, 0)], [g(k)] * 4)
        y = y1
    a = wid(y0)
    under = [(a, y0 + 0.02)] + [(w - 0.02, y) for w, y in rows]
    poly(wood, [(w * s, y, AFT - 0.012) for s, seq in ((1, under), (-1, under[::-1])) for w, y in seq], (0, 0, 1), g(0.10))
    n = 13
    for i in range(n):  # 높은 갑판의 앞을 막은 널
        x0, x1 = -a + 2 * a * i / n + 0.006, -a + 2 * a * (i + 1) / n - 0.006
        z0 = DECK
        while z0 < AFT - 0.1 and half_at(y0 / stem_y(z0), z0)[0] < max(abs(x0), abs(x1)) + 0.02:
            z0 += 0.02  # 배가 아래로 좁아지므로, 옆의 널은 뱃전에 닿는 높이에서 끝난다
        box(wood, ((x0 + x1) / 2, y0, (z0 + AFT) / 2), ((x1 - x0) / 2, 0, 0), (0, 0.016, 0), (0, 0, (AFT - z0) / 2), g(rnd(0.50, 0.74)), grain=2)
    box(wood, (0, y0 - 0.45, DECK + 0.22), (0.42, 0, 0), (0, 0.20, 0), (0, 0, 0.22), g(0.66), grain=0)  # 오르는 디딤
    c, h = BOAT_SEAT + d, BOAT_SEAT.z - BOAT_FLOOR
    box(wood, (c.x, c.y, AFT + h / 2 - 0.018), (0.29, 0, 0), (0, 0.17, 0), (0, 0, h / 2 - 0.018), g(0.80), grain=0)
    box(wood, (c.x, c.y, AFT + h - 0.018), (0.305, 0, 0), (0, 0.185, 0), (0, 0, 0.018), g(0.92), grain=0)
    p = hull(0.93, HELM_T)
    box(tar, Vector((-(p.x + 0.045), p.y + 0.02, p.z)), (0.07, 0, 0), (0, 0.09, 0), (0, 0, 0.09), g(0.55), grain=1)
    B.coil(ropes, (0.0, -6.9, DECK + 0.02), 0.28, 10)
    B.coil(ropes, (0.5, 7.4, AFT + 0.02), 0.24, 10)
    xyz = lambda p: [round(p.x, 3), round(p.z, 3), round(-p.y, 3)]
    wl = [hull(u / 60, 0) for u in range(61)]
    beam = min(wl, key=lambda q: abs(q.z)).x
    return [tar, wood, ropes], dict(level=True, bob=True, locks=[xyz(c) for c in locks], seats=[xyz(c) for c in seats], floor=DECK,
                                    mast=xyz(Vector((0, MAST_Y, MAST))), shaft=xyz(shaft), shift=xyz(d), aft=AFT, water=[round(stem_y(0.0), 3), round(beam, 3)],
                                    size=[round(2 * END, 2), round(2 * HALF, 2)])


def rudder():
    """키: 뱃전에 건 큰 노. 원점은 도는 축이고 게임이 돌린다. 손잡이는 게임이 만든다."""
    tar = Part("tar")
    top = helm_at().z
    log(tar, (0, 0.0, 0.10), (0, 0.0, 0.35 - top), 0.050, 0.075, g(0.80), sides=8, segs=2)
    out = [(-0.10, 0.45), (0.11, 0.45), (0.30, -0.35), (0.34, -1.05), (0.10, -1.28), (-0.08, -1.05), (-0.12, -0.35)]
    pt = lambda s, y, z: Vector((s, y, z - top))
    for s_ in (1, -1):
        poly(tar, [pt(s_ * 0.03, y, z) for y, z in out], (s_, 0, 0), g(0.62))
    for (y0, z0), (y1, z1) in zip(out, out[1:] + out[:1]):
        poly(tar, [pt(-0.03, y0, z0), pt(0.03, y0, z0), pt(0.03, y1, z1), pt(-0.03, y1, z1)], (0, (y0 + y1) / 2 - 0.08, (z0 + z1) / 2 + 0.4), g(0.50))
    return [tar], {}


def shields():
    """뱃전 바깥에 거는 둥근 방패. 노랑과 검정을 번갈아 건다. 노를 저을 때에는 거는지 분명하지 않아서 따로 내보낸다."""
    wood, iron = Part("wood"), Part("iron")
    R_, n = 0.45, 18
    for i, (_, t) in enumerate(ports()):
        for sx in (1, -1):
            a, b = hull(0.90, t, 0.085), hull(1.0, t, 0.085)
            up = Vector((sx * (b.x - a.x), b.y - a.y, b.z - a.z)).normalized()
            c = Vector((sx * b.x, b.y, b.z)) - up * 0.16
            d0, d1 = hull(0.95, t - 0.02), hull(0.95, t + 0.02)  # 뱃전을 따라 눕힌다. 곧게 두면 이물과 고물 쪽에서 널을 뚫는다
            al = Vector((sx * (d1.x - d0.x), d1.y - d0.y, d1.z - d0.z))
            al = (al - up * al.dot(up)).normalized()
            nn = up.cross(al).normalized()
            nn = nn if nn.x * sx > 0 else -nn
            col = (0.78, 0.50, 0.10, 1) if i % 2 else (0.055, 0.052, 0.050, 1)
            pt = lambda r, k, d: c + (al * math.cos(math.tau * k / n) + up * math.sin(math.tau * k / n)) * r + nn * d
            for d, s in ((0.014, 1), (-0.012, -1)):
                poly(wood, [pt(R_, k, d) for k in range(n)], nn * s, col if s > 0 else g(0.5))
            for k in range(n):  # 테
                q = (k + 1) % n
                poly(wood, [pt(R_, k, -0.012), pt(R_, q, -0.012), pt(R_, q, 0.014), pt(R_, k, 0.014)], pt(1, k + 0.5, 0) - c, g(0.40))
            for r0, r1, d0, d1 in ((0.095, 0.070, 0.014, 0.050), (0.070, 0.030, 0.050, 0.075), (0.030, 0.0, 0.075, 0.080)):  # 손잡이를 덮는 쇠
                for k in range(0, n, 2):
                    P = [pt(r0, k, d0), pt(r0, k + 2, d0)] + ([pt(r1, k + 2, d1), pt(r1, k, d1)] if r1 else [pt(0, 0, d1)])
                    poly(iron, P, nn + (pt(1, k + 1, 0) - c) * 0.6, g(0.55))
    return [wood, iron], {}


def ship_oar():
    """긴 배의 노 하나. 원점은 노 구멍이고 날은 +x 쪽이다. 고크스타드 배의 노(5.3~5.85 m)에 맞춘다."""
    fresh = Part("fresh")
    prof = [(-1.05, 0.018, 0.018), (-1.03, 0.022, 0.022), (-0.80, 0.021, 0.021), (-0.70, 0.032, 0.032), (0.0, 0.038, 0.038), (1.60, 0.034, 0.034),
            (3.35, 0.028, 0.028), (3.60, 0.045, 0.022), (3.90, 0.068, 0.016), (4.30, 0.075, 0.012), (4.42, 0.060, 0.008)]
    n = 7
    rings = [[fresh.v((x, t * math.sin(math.tau * k / n), w * math.cos(math.tau * k / n))) for k in range(n)] for x, w, t in prof]
    tone = lambda x: g(0.40 if x < -0.65 else 0.62 if abs(x) < 0.05 else 0.52)
    for (x0, *_), (x1, *_), a, b in zip(prof[:-1], prof[1:], rings[:-1], rings[1:]):
        for k in range(n):
            q = (k + 1) % n
            u0, u1 = 0.31 + 0.022 * k, 0.31 + 0.022 * (k + 1)
            fresh.face([a[k], a[q], b[q], b[k]], [(u0, x0 / 4), (u1, x0 / 4), (u1, x1 / 4), (u0, x1 / 4)], [tone(x0), tone(x0), tone(x1), tone(x1)])
    fresh.face(rings[0][::-1], [(0.5, 0.5)] * n, [g(0.6)] * n)
    fresh.face(rings[-1], [(0.5, 0.5)] * n, [g(0.5)] * n)
    return [fresh], {}


BUILD = {"ship": ship, "rudder": rudder, "shields": shields, "ship_oar": ship_oar}

if __name__ == "__main__":
    B.export(sys.argv[1], "raidship", BUILD, seed=845, reflect={"ship": -0.03}, mats_used=("wood", "rope"))
    p = os.path.join(sys.argv[1], "raidship.json")
    d = json.load(open(p))
    print(d["ship"]["size"], d["ship"]["water"], d["glb_kb"], "kB")
