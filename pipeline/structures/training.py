"""검술과 활을 연습하는 수련장의 물체를 Blender 스크립트로 만든다. (#22)

쓰는 법:
    python3 pipeline/structures/training.py <out_dir>        # pipeline/results/farm

만드는 것 (<out_dir>):
- training.glb: 물체마다 메시 하나. butt(짚을 감은 과녁), axe_log(도끼를 던지는 통나무 토막), pell(검술 말뚝), pell_small(아이의 말뚝),
  bench(목검과 도끼를 놓은 걸상), chop(장작 패는 받침).
- training.json: 크기, 삼각형 수, 길을 막는 선, 기대 놓은 방패의 자리.

재질은 wood, hay, rope 셋이고, 게임(yard.gd)이 롱하우스와 건초더미의 재질, 감긴 밧줄의 그림(rope.py)을 입힌다.
모양의 기준은 references/work-training.jpg다. 아이 셋이 있는 집이라 말뚝을 어른과 아이의 키로 둘 두었다. (Claude가 정한 결정)
좌표는 yard.py와 같다: x 오른쪽, 앞이 -y, z 위.
"""
import math
import os
import sys

import bpy  # noqa: F401  (mathutils는 bpy를 먼저 불러야 찾는다)
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import beach as B  # noqa: E402
import longhouse as lh  # noqa: E402
import rope as rope_wrap  # noqa: E402
from yard import Part, box, g, lerp, log, poly, quad, rnd  # noqa: E402

Z = Vector((0, 0, 1))


def disc(part, c, n, r, k_of, rings, sides, uv):
    """n 쪽을 보는 둥근 면. k_of(반지름의 비, 각)이 색, uv(반지름, 각)이 텍스처의 자리다."""
    c, n = Vector(c), Vector(n).normalized()
    x = (n.cross(Z) if abs(n.z) < 0.95 else n.cross(Vector((0, 1, 0)))).normalized()
    y = n.cross(x)
    P = lambda t, a: c + (x * math.cos(a) + y * math.sin(a)) * (r * t)
    if x.cross(y).dot(n) < 0:
        y = -y
    for j in range(rings):
        t0, t1 = j / rings, (j + 1) / rings
        for i in range(sides):
            a0, a1 = math.tau * i / sides, math.tau * (i + 1) / sides
            q = [(t0, a0), (t1, a0), (t1, a1), (t0, a1)] if j else [(t0, a0), (t1, a0), (t1, a1)]
            quad(part, [P(t, a) for t, a in q], [uv(t * r, a) for t, a in q], [k_of(t, a) for t, a in q])


def axe(wood, iron, p, handle, edge, L=0.62, k=1.0, big=1.0):
    """p는 도끼날의 자루 구멍. handle은 자루가 뻗는 쪽, edge는 날이 보는 쪽."""
    p, h, e = Vector(p), Vector(handle).normalized(), Vector(edge).normalized()
    e = (e - h * e.dot(h)).normalized()
    s = h.cross(e)
    log(wood, p - h * 0.045, p + h * L, 0.017, 0.015, g(0.62 * k, 1.05), sides=5, segs=1)
    pts = [(-0.035, -0.022), (-0.035, 0.026), (0.045, 0.030), (0.120, 0.085), (0.145, 0.015), (0.128, -0.062), (0.050, -0.018)]
    P = lambda a, b, w: p + (e * a + h * b + s * w) * big
    w = lambda a: 0.018 * (1 - max(0.0, a) / 0.16)  # 날로 갈수록 얇다
    col = lambda a: g(0.62 + 0.85 * max(0.0, a - 0.09) / 0.055, 0.98)  # 갈아 둔 날은 밝다
    for sg in (-1, 1):
        poly(iron, [P(a, b, sg * w(a)) for a, b in pts], s * sg, g(0.62, 0.98))
        q = [P(a, b, sg * (w(a) + 0.0015)) for a, b in (pts[3], pts[4], pts[5], (0.104, -0.045), (0.118, 0.012), (0.098, 0.062))]
        poly(iron, q, s * sg, col(0.145))
    for i in range(len(pts)):
        (a0, b0), (a1, b1) = pts[i], pts[(i + 1) % len(pts)]
        m = Vector((e * ((a0 + a1) / 2 - 0.05) + h * ((b0 + b1) / 2)))
        poly(iron, [P(a0, b0, -w(a0)), P(a1, b1, -w(a1)), P(a1, b1, w(a1)), P(a0, b0, w(a0))], m, col((a0 + a1) / 2))


def cuts(part, at, n, count, half, spread, k):
    """칼과 도끼가 남긴 자국: 겉면에서 4 mm 뜬 얇은 쐐기꼴."""
    for _ in range(count):
        c, nn = at()
        t = nn.cross(Z).normalized()
        a = rnd(-spread, spread)
        d = (t * math.cos(a) + Z * math.sin(a)) * half * rnd(0.6, 1.15)
        w = nn.cross(d).normalized() * rnd(0.006, 0.012)
        c = c + nn * 0.004
        poly(part, [c - d, c - w, c + d, c + w], nn, g(k * rnd(0.85, 1.1)))


def butt():
    """짚으로 꼰 줄을 감아 만든 과녁을 세 다리 틀에 기대 세운다."""
    wood, hay, fresh = Part("wood"), Part("hay"), Part("fresh")
    r, th, tilt = 0.58, 0.15, math.radians(11)
    n = Vector((0, -math.cos(tilt), math.sin(tilt)))  # 과녁이 보는 쪽
    c = Vector((0, -0.10, 1.12))
    x, u = Vector((1, 0, 0)), Vector((0, math.sin(tilt), math.cos(tilt)))
    P = lambda rr, a, d: c + (x * math.cos(a) + u * math.sin(a)) * rr + n * d
    N, COILS = 28, 7
    w = r / COILS
    for j in range(COILS):  # 줄 하나: 안쪽 골, 등, 바깥 골. 골은 어둡다
        k = rnd(0.92, 1.05)
        prof = [(j * w, 0.0, 0.42), (j * w + w * 0.28, 0.021, 0.92), (j * w + w * 0.72, 0.021, 0.98), ((j + 1) * w, 0.0, 0.42)]
        for (r0, d0, k0), (r1, d1, k1) in zip(prof[:-1], prof[1:]):
            for i in range(N):
                a0, a1 = math.tau * i / N, math.tau * (i + 1) / N
                v0, v1 = (j * w + 0.1) * a0 * 0.9, (j * w + 0.1) * a1 * 0.9
                wob = lambda a: 1 + 0.05 * math.sin(a * 9 + j * 1.7)
                q = [P(r0, a0, d0), P(r1, a0, d1), P(r1, a1, d1), P(r0, a1, d0)]
                uv = [(j * 0.17, v0), (j * 0.17 + 0.05, v0), (j * 0.17 + 0.05, v1), (j * 0.17, v1)]
                cc = [g(k * k0 * wob(a0)), g(k * k1 * wob(a0)), g(k * k1 * wob(a1)), g(k * k0 * wob(a1))]
                if r0 < 1e-6:
                    q, uv, cc = q[:3], uv[:3], cc[:3]
                if (q[1] - q[0]).cross(q[2] - q[0]).dot(n) < 0:
                    q, uv, cc = q[::-1], uv[::-1], cc[::-1]
                quad(hay, q, uv, cc)
    for i in range(N):  # 옆면과 뒷면
        a0, a1 = math.tau * i / N, math.tau * (i + 1) / N
        for d0, d1, k0, k1 in ((0.0, -th / 2, 0.55, 0.85), (-th / 2, -th, 0.85, 0.50)):
            rr0, rr1 = r + (0.02 if d0 else 0), r + (0.02 if d1 > -th else 0)
            q = [P(rr0, a0, d0), P(rr0, a1, d0), P(rr1, a1, d1), P(rr1, a0, d1)]
            uv = [(0.3 + d0, a0), (0.3 + d0, a1), (0.3 + d1, a1), (0.3 + d1, a0)]
            cc = [g(k0)] * 2 + [g(k1)] * 2
            if (q[1] - q[0]).cross(q[2] - q[0]).dot(P(1, (a0 + a1) / 2, 0) - c) < 0:
                q, uv, cc = q[::-1], uv[::-1], cc[::-1]
            quad(hay, q, uv, cc)
    disc(hay, c - n * th, -n, r, lambda t, a: g(0.6), 1, N, lambda rr, a: (rr * math.cos(a) * 0.8, rr * math.sin(a) * 0.8))
    # 틀: 앞다리 둘은 위에서 만나고, 뒷다리가 받친다. 과녁은 가로대에 얹힌다
    top = Vector((0, 0.30, 1.98))
    for s in (-1, 1):
        a = Vector((s * 0.62, -0.02, -0.08))
        log(wood, a, a.lerp(top, 1.05) + Vector((s * 0.02, 0, 0)), 0.040, 0.030, g(0.80), sides=6, segs=2, bow=0.012)
        q = a.lerp(top, 0.27)
        log(fresh, q + Vector((-s * 0.02, -0.02, 0)), q + Vector((-s * 0.02, -0.26, -0.02)), 0.020, 0.017, g(0.60), sides=5, segs=1)
    log(wood, (0.02, 1.12, -0.08), top + Vector((0.0, -0.03, 0.06)), 0.040, 0.032, g(0.72), sides=6, segs=2, bow=0.015)
    log(wood, (-0.60, 0.05, 0.47), (0.60, 0.04, 0.49), 0.030, 0.026, g(0.74), sides=6, segs=1)
    hemp = Part("rope")
    B.coil(hemp, top + Vector((0, -0.02, -0.06)), 0.055, 2, th=0.011)
    # 꽂힌 화살 셋
    for rr, a, yaw, lift in ((0.09, 0.7, 0.05, 0.03), (0.21, 2.9, -0.08, 0.06), (0.33, 5.2, 0.03, 0.01)):
        p = P(rr, a, -0.03)
        d = Vector((yaw, -1, lift + 0.05)).normalized()
        e = p + d * 0.70
        log(fresh, p, e, 0.0065, 0.0065, g(0.72), sides=4, segs=1, caps=(False, True))
        for up in (Z, d.cross(Z).normalized(), -d.cross(Z).normalized() * 0.6 - Z * 0.5):  # 깃
            up = (up - d * up.dot(d)).normalized() * 0.032
            q = [e - d * 0.15, e - d * 0.03, e - d * 0.015 + up, e - d * 0.12 + up]
            for f in (q, q[::-1]):
                quad(hay, f, [(0.1, 0), (0.1, 0.03), (0.11, 0.03), (0.11, 0)], [(1, 1, 1, 1)] * 4)
    return [wood, hay, fresh], dict(walls=[[-0.60, 0.0, 0.60, 0.0], [0.0, 0.0, 0.0, 1.0]], r=0.14, height=1.9)


def axe_log():
    """굵은 기둥에 통나무 토막을 달아 도끼를 던지는 과녁으로 쓴다."""
    wood, fresh, iron = Part("wood"), Part("fresh"), Part("iron")
    log(wood, (0, 0.10, -0.2), (0.02, 0.12, 2.16), 0.185, 0.165, lambda t: g(lerp(0.52, 0.86, min(1, t * 2.2))), sides=11, segs=4, bow=0.02)
    r, d0, d1 = 0.43, -0.42, -0.08
    c = Vector((0, d0, 1.42))
    N = 18
    lump = [1 + 0.045 * math.sin(2 * math.tau * i / N + 0.7) + 0.025 * math.sin(5 * math.tau * i / N) for i in range(N)]
    P = lambda t, i, y: Vector((math.cos(math.tau * i / N) * r * t * lump[i % N], y, 1.42 + math.sin(math.tau * i / N) * r * t * lump[i % N]))
    rings = [0.0, 0.10, 0.26, 0.44, 0.60, 0.76, 0.90, 1.0]
    tone = [0.70, 0.88, 0.74, 0.90, 0.76, 0.88, 0.66, 0.40]  # 나이테: 밝고 어두운 띠가 번갈아 든다
    for j in range(len(rings) - 1):
        for i in range(N):
            q = [P(rings[j], i, d0), P(rings[j], i + 1, d0), P(rings[j + 1], i + 1, d0), P(rings[j + 1], i, d0)]
            cc = [g(tone[j] * 0.92)] * 2 + [g(tone[j + 1] * 0.92)] * 2
            uv = [(p.x / 2 + 0.31, p.z / 4 + 0.2) for p in q]
            if j == 0:
                q, uv, cc = q[1:], uv[1:], cc[1:]
            if (q[1] - q[0]).cross(q[2] - q[0]).y > 0:
                q, uv, cc = q[::-1], uv[::-1], cc[::-1]
            quad(fresh, q, uv, cc)
    for i in range(N):  # 껍질과 뒷면
        bark = g(rnd(0.36, 0.52))
        q = [P(1, i, d0), P(1, i, d1), P(1, i + 1, d1), P(1, i + 1, d0)]
        if (q[1] - q[0]).cross(q[2] - q[0]).dot(q[0] + q[2] - 2 * Vector((0, (d0 + d1) / 2, 1.42))) < 0:
            q = q[::-1]
        quad(wood, q, [(0.1 * i, 0), (0.1 * i, 0.09), (0.1 * i + 0.07, 0.09), (0.1 * i + 0.07, 0)], [bark] * 4)
    poly(wood, [P(1, i, d1) for i in range(N)], (0, 1, 0), g(0.45))
    # 가운데에서 갈라진 금과 도끼 자국
    for a, L in ((1.9, 0.30), (4.4, 0.36), (0.2, 0.22)):
        t = Vector((math.cos(a), 0, math.sin(a)))
        s = Vector((-math.sin(a), 0, math.cos(a))) * 0.007
        o = c + Vector((0, -0.004, 0))
        poly(fresh, [o - s * 0.4, o + t * L * 0.5 - s, o + t * L, o + t * L * 0.5 + s], (0, -1, 0), g(0.16))

    def face():
        a, t = rnd(0, math.tau), 0.32 * math.sqrt(rnd(0, 1))
        return c + Vector((math.cos(a) * t, 0, math.sin(a) * t)), Vector((0, -1, 0))
    cuts(fresh, face, None, 9, 0.055, 1.2, 0.26)
    # 받침: 토막 밑의 까치발
    box(wood, (0, -0.18, 0.93), (0.05, 0, 0), (0, 0.17, 0), (0, 0, 0.035), g(0.62))
    for px, pz, a in ((0.10, 0.07, 0.30), (-0.17, -0.10, -0.18)):  # 꽂힌 도끼 둘. 날의 끝이 나무에 박힌다
        axe(wood, iron, c + Vector((px, -0.15, pz)), Vector((a, -0.42, -1)), Vector((0.05, 1, -0.42)), big=1.35)
    return [wood, fresh, iron], dict(walls=[[-0.30, -0.22, 0.30, -0.22]], r=0.24, height=2.1)


def _pell(h, r, z0, z1):
    wood, fresh = Part("wood"), Part("fresh")
    log(wood, (0, 0, -0.25), (0.015, 0.01, h), r, r * 0.92, lambda t: g(lerp(0.46, 0.88, min(1, t * 2.0))), sides=10, segs=4, bow=0.012)
    k = 0
    z = z0
    while z < z1:  # 아래의 칼자국이 전과 같은 자리에 나게 난수를 쓴다
        B._strands(Part("fresh"), (0.008, 0.005, z), r + 0.012, 1, 0.0125, 0.62)
        z += 0.0235
        k += 1

    # 손상을 막으려고 감은 삼줄. 줄을 하나씩 만들면 멀리서 일렁여서, 무늬를 그림에 둔 띠로 감싼다 (rope.py)
    hemp = Part("rope")
    rope_wrap.sleeve(hemp, (0.008, 0.005, z0 - 0.0125), r * 0.965, z - z0, th=0.026)

    def side():
        a, zz = rnd(-2.6, -0.5), (rnd(z1 + 0.05, h - 0.08) if rnd(0, 1) < 0.55 else rnd(z0 - 0.32, z0 - 0.04))
        n = Vector((math.cos(a), math.sin(a), 0))
        return Vector((0.008, 0.005, zz)) + n * (r * 0.985), n
    cuts(fresh, side, None, 22, r * 0.36, 0.9, 0.62)
    return [wood, fresh, hemp], dict(walls=[], r=0.12, height=h, block=[0.0, 0.0, r + 0.08])


def pell():
    return _pell(1.72, 0.115, 1.02, 1.30)


def pell_small():
    return _pell(1.24, 0.085, 0.72, 0.92)


def sword(part, p, d, up, L=0.62):
    """나무를 깎은 연습용 검. p는 손잡이의 끝, d는 날의 쪽, up은 눕힌 면의 위."""
    p, d, up = Vector(p), Vector(d).normalized(), Vector(up).normalized()
    s = d.cross(up)
    c = g(rnd(0.52, 0.64), 1.02)
    box(part, p + d * 0.09, d * 0.09, s * 0.013, up * 0.011, B.lh.mul(c, 0.8))
    box(part, p + d * 0.19, d * 0.014, s * 0.065, up * 0.014, B.lh.mul(c, 0.9))
    box(part, p + d * (0.20 + L / 2), d * (L / 2), s * 0.021, up * 0.008, c)


def bench():
    """반으로 켠 통나무 걸상. 목검 둘과 손도끼 하나가 놓여 있다."""
    wood, fresh, iron = Part("wood"), Part("fresh"), Part("iron")
    L, h = 1.5, 0.46
    for i, y in enumerate((-0.085, 0.085)):
        box(wood, (rnd(-0.01, 0.01), y, h - 0.025), (L / 2, 0, 0), (0, 0.083, 0), (0, 0, 0.025), g(rnd(0.82, 0.96)))
    for s in (-1, 1):
        for y in (-1, 1):
            log(wood, (s * (L / 2 - 0.20), y * 0.07, h - 0.05), (s * (L / 2 - 0.11), y * 0.20, -0.04), 0.030, 0.026, g(0.66), sides=6, segs=1)
    sword(fresh, (-0.62, -0.06, h + 0.013), (1, 0.10, 0), (0, 0, 1))
    sword(fresh, (0.50, 0.10, h + 0.013), (-1, -0.02, 0), (0, 0, 1), L=0.52)
    axe(wood, iron, (0.60, -0.05, h + 0.020), (0.12, 1, 0.02), (1, -0.12, 0), L=0.44, big=1.15)  # 자루는 뒤로 뻗는다. 앞으로 뻗으면 기대 놓은 방패를 뚫는다
    # 걸상의 앞에 기대 놓은 방패 둘. 메시는 전리품 거치대의 방패(furniture.py)를 게임이 함께 쓴다: [이름, x, 높이, 앞으로 나온 거리, 뒤로 기운 각도, 돌린 각도]
    props = [["shield", -0.34, 0.385, 0.25, 22.0, 14.0], ["shield", 0.42, 0.385, 0.27, 24.0, -130.0]]
    return [wood, fresh, iron], dict(walls=[[-0.62, -0.10, 0.62, -0.10]], r=0.28, height=0.5, props=props)


def chop():
    """장작을 패는 받침: 굵은 그루터기에 도끼가 꽂혀 있다."""
    wood, fresh, iron = Part("wood"), Part("fresh"), Part("iron")
    log(wood, (0, 0, -0.06), (0.01, 0, 0.50), 0.31, 0.285, lambda t: g(lerp(0.40, 0.66, t)), sides=13, segs=2, caps=(False, False))
    disc(fresh, (0.01, 0, 0.50), (0, 0, 1), 0.285, lambda t, a: g((0.62, 0.80, 0.66, 0.78, 0.60, 0.38)[round(t * 5)]), 5, 13, lambda rr, a: (0.2 + rr * math.cos(a) / 2, rr * math.sin(a) / 4))

    def top():
        a, t = rnd(0, math.tau), rnd(0.02, 0.2)
        return Vector((0.01 + math.cos(a) * t, math.sin(a) * t, 0.50)), Vector((0.02, -0.02, 1)).normalized()
    cuts(fresh, top, None, 7, 0.05, 1.5, 0.28)
    axe(wood, iron, (0.05, 0.02, 0.655), (-0.80, -0.25, 0.42), (0.10, 0.05, -1), L=0.70, big=1.4)
    for i, (x, y, a) in enumerate(((0.52, -0.22, 0.4), (-0.48, 0.30, 1.9), (0.40, 0.42, 2.6))):  # 쪼갠 조각
        d = Vector((math.cos(a), math.sin(a), 0)) * 0.17
        s = Vector((-math.sin(a), math.cos(a), 0)) * 0.05
        c = Vector((x, y, 0.035))
        box(fresh, c, d, s, (0, 0, 0.04), g(rnd(0.58, 0.72)))
    return [wood, fresh, iron], dict(walls=[], r=0.2, height=0.6, block=[0.0, 0.0, 0.32])


BUILD = {"butt": butt, "axe_log": axe_log, "pell": pell, "pell_small": pell_small, "bench": bench, "chop": chop}

if __name__ == "__main__":
    B.export(sys.argv[1], "training", BUILD, 2200)
