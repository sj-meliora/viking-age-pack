"""무술 훈련에서 손에 쥐는 물건을 Blender 스크립트로 만든다. (#68)

쓰는 법:
    python3 pipeline/structures/gear.py <out_dir>        # pipeline/results/farm

만드는 것 (<out_dir>): gear.glb와 gear.json. 목검(sword), 손도끼(axe), 화살(arrow), 허리에 차는 화살통(quiver).
활은 당기는 만큼 휘어야 해서 게임이 식으로 만든다(game/godot/scripts/training.gd). 방패는 전리품 거치대의 것(furniture.py)을 함께 쓴다.

원점은 쥐는 자리의 가운데다. 게임의 좌표로 자루는 +Y로 뻗고 날은 +Z를 본다. 화살은 +Z로 날아가고, 원점은 오늬(시위에 거는 끝)다.
(Blender로는 자루가 +z, 날이 -y다.) 크기와 모양은 Claude가 정한 결정이다.
"""
import math
import os
import sys

import bpy  # noqa: F401
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import beach as B  # noqa: E402
from training import axe as axe_head  # noqa: E402
from yard import Part, box, g, log, poly, quad, rnd  # noqa: E402

V = Vector


def sword():
    """나무를 깎은 연습용 검. 온 길이 0.93 m, 쥔 자리에서 끝까지 0.80 m."""
    wood = Part("fresh"); c = g(1.12, 1.03)
    st = [(0.075, 0.026, 0.0095), (0.35, 0.025, 0.0090), (0.62, 0.022, 0.0080), (0.75, 0.017, 0.0065), (0.795, 0.006, 0.0040)]  # (높이, 날의 반폭, 반두께)
    ring = lambda z, w, t: [V((0, -w, z)), V((t, -w * 0.45, z)), V((t, w * 0.45, z)), V((0, w, z)), V((-t, w * 0.45, z)), V((-t, -w * 0.45, z))]
    R = [ring(*s) for s in st]; edge = [1.12, 0.95, 1.12, 1.12, 0.95, 1.12]
    for a, b, sa in zip(R[:-1], R[1:], st):
        for i in range(6):
            j = (i + 1) % 6; q = [a[i], a[j], b[j], b[i]]; m = (a[i] + a[j]) / 2; poly(wood, q, V((m.x, m.y, 0)) if abs(m.x) + abs(m.y) > 0 else V((1, 0, 0)), g(1.12 * edge[i] * rnd(0.96, 1.04), 1.03))
    poly(wood, R[-1], (0, 0, 1), c)
    for z, y, k in ((0.52, -0.021, 0.42), (0.58, -0.020, 0.36), (0.63, -0.019, 0.45), (0.47, 0.022, 0.42)):   # 말뚝을 친 자국
        s = 1 if y > 0 else -1
        for x in (-1, 1): poly(wood, [V((x * 0.0062, y - s * 0.010, z - 0.008)), V((x * 0.0040, y + s * 0.004, z - 0.003)), V((x * 0.0040, y + s * 0.004, z + 0.004)), V((x * 0.0062, y - s * 0.010, z + 0.007))], (x, s * 0.5, 0), g(k * 1.4))
    box(wood, (0, 0, 0.066), (0.013, 0, 0), (0, 0.068, 0), (0, 0, 0.010), g(0.92, 1.02))
    log(wood, (0, 0, -0.058), (0, 0, 0.058), 0.0150, 0.0145, g(0.50, 1.0), sides=8, segs=2)
    for i in range(9):   # 손잡이에 감은 가죽끈
        z = -0.050 + i * 0.0125; log(wood, (0, 0, z), (0, 0, z + 0.0095), 0.0172, 0.0172, g(0.30 * rnd(0.9, 1.1), 0.9), sides=8, segs=1)
    box(wood, (0, 0, -0.072), (0.014, 0, 0), (0, 0.030, 0), (0, 0, 0.014), g(0.92, 1.02)); return [wood], dict(walls=[], length=0.80)


def axe():
    """한 손 도끼. 자루 0.56 m, 쥔 자리에서 날까지 0.335 m."""
    wood, iron = Part("wood"), Part("steel"); axe_head(wood, iron, (0, 0, 0.335), (0.0, 0.03, -1), (0, -1, 0), L=0.45, big=1.0, k=1.15); return [wood, iron], dict(walls=[], length=0.38)


def arrow():
    """화살 0.74 m. 오늬가 원점이고 촉이 -y(게임의 +Z)를 본다."""
    fresh, hay, iron = Part("fresh"), Part("hay"), Part("steel"); L = 0.70
    log(fresh, (0, 0.004, 0), (0, -L, 0), 0.0045, 0.0045, g(0.78), sides=5, segs=1)
    for a in (math.pi / 2, math.pi / 2 + math.tau / 3, math.pi / 2 - math.tau / 3):
        u = V((math.cos(a), 0, math.sin(a))) * 0.022; q = [V((0, -0.030, 0)), V((0, -0.150, 0)), V((0, -0.128, 0)) + u * 0.55, V((0, -0.040, 0)) + u]
        for f in (q, q[::-1]): quad(hay, f, [(0.1, 0), (0.1, 0.03), (0.11, 0.03), (0.11, 0)], [g(1.0)] * 4)
    for k in range(4):   # 촉: 납작한 마름모
        a = math.tau * k / 4; b = a + math.tau / 4; P = lambda t: V((math.cos(t) * 0.0035, -L - 0.020, math.sin(t) * 0.0105)); tip, base = V((0, -L - 0.055, 0)), V((0, -L + 0.004, 0)); m = P(a) + P(b) - 2 * V((0, -L - 0.02, 0))
        poly(iron, [P(a), P(b), tip], m, g(0.95, 0.98)); poly(iron, [P(a), P(b), base], m, g(0.60, 0.98))
    return [fresh, hay, iron], dict(walls=[], length=0.755)


def quiver():
    """허리에 차는 가죽 화살통과 화살 다섯. 원점은 입의 가운데이고 통은 아래로 뻗는다."""
    wood, fresh, hay = Part("wood"), Part("fresh"), Part("hay"); H = 0.46
    log(wood, (0, 0, -H), (0, 0, 0), 0.040, 0.052, lambda t: g(0.34 + 0.10 * t, 0.94), sides=10, segs=3, caps=(True, False))
    for z, r in ((-0.012, 0.055), (-H * 0.55, 0.049), (-H + 0.02, 0.043)): log(wood, (0, 0, z - 0.011), (0, 0, z + 0.011), r, r, g(0.22, 0.9), sides=10, segs=1, caps=(False, False))
    poly(wood, [V((math.cos(math.tau * i / 10), math.sin(math.tau * i / 10), 0)) * 0.050 + V((0, 0, -0.04)) for i in range(10)], (0, 0, 1), g(0.10))
    for i in range(5):
        a = math.tau * i / 5 + 0.4; p = V((math.cos(a) * 0.024, math.sin(a) * 0.024, -0.05)); d = V((math.cos(a) * 0.07, math.sin(a) * 0.07, 1)).normalized(); e = p + d * rnd(0.26, 0.30)
        log(fresh, p, e, 0.0045, 0.0045, g(0.76), sides=5, segs=1)
        for k in range(3):
            b = a + math.tau * k / 3; u = V((math.cos(b), math.sin(b), 0)); u = (u - d * u.dot(d)).normalized() * 0.022; q = [e - d * 0.030, e - d * 0.150, e - d * 0.128 + u * 0.55, e - d * 0.040 + u]
            for f in (q, q[::-1]): quad(hay, f, [(0.1, 0), (0.1, 0.03), (0.11, 0.03), (0.11, 0)], [g(1.0)] * 4)
    return [wood, fresh, hay], dict(walls=[])


if __name__ == "__main__":
    B.export(sys.argv[1], "gear", {"sword": sword, "axe": axe, "arrow": arrow, "quiver": quiver}, 6800, mats_used=("wood", "hay", "steel"))
