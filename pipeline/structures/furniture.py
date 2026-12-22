"""롱하우스 안에 두는 가구와 전리품을 Blender 스크립트로 만들어 하나씩 GLB로 내보낸다.

쓰는 법:
    python3 pipeline/structures/furniture.py <out_dir> [이름,이름,...]

만드는 것 (<out_dir>):
- <이름>.glb: 물체 하나. 1 = 1 m, 위가 +Y, 쓰는 쪽(사람이 다가가는 쪽)이 +Z다. 원점은 바닥에 닿는 면의 가운데다.
  벽에 거는 것(전리품 거치대)은 원점이 벽면 위의 바닥 높이에 있고, 벽에서 +Z 쪽으로 나온다.
  거치대에 거는 것(방패, 검)은 원점이 거는 점이다.
- furniture.blend: 모든 물체를 한 줄로 늘어놓은 Blender 파일 (그림을 굽는 데 쓴다).
- furniture.json: 물체마다 삼각형 수, 크기, 게임이 쓰는 충돌 상자, 쓰는 자리, 눕는 자리(침대), 앉는 자리(긴 의자),
  그릇을 놓는 자리(식탁), 거치대의 거는 점.
- tex/: furniture_tex.py가 그린 텍스처.

물체 (Claude가 정한 결정, pipeline/structures/README.md에 이유를 적었다):
- bed-double: 부부 침대. 2.2 × 1.55 m. 머리 쪽 기둥 끝을 짐승 머리 모양으로 깎았다. 짚 매트리스(리넨 자루), 베개 둘,
  꼭두서니 빛 양모 담요, 발치의 양털 가죽.
- bed-children: 아이 셋이 함께 자는 침대. 1.8 × 1.4 m. 부부 침대보다 낮고, 기둥 끝이 둥근 꼭지다. 베개 셋,
  대청 빛(잿빛 파랑) 양모 담요, 양털 가죽.
- table: 가대(trestle) 식탁. 2.0 × 0.8 m, 높이 0.74 m. 판자 세 장을 A자 다리 두 벌에 얹었다. 가족 다섯이 마주 앉는다.
- bench: 긴 의자. 2.0 × 0.32 m, 높이 0.45 m. 두꺼운 판자를 V자로 파낸 판자 다리에 얹었다 (참고 그림 work-training.jpg).
  식탁의 양쪽에 하나씩 둔다.
- loot-rack: 벽에 다는 전리품 거치대. 판자 다섯 장의 뒤판과 나무 못. 방패 하나, 검 하나, 양옆의 빈 못 둘을 건다.
- shield: 둥근 방패. 지름 0.84 m. 붉은색과 크림색의 소용돌이(참고 그림), 쇠 꼭지, 가죽 테두리.
- sword: 검. 길이 0.92 m. 홈이 있는 날, 쇠 날밑과 손잡이 끝, 가죽을 감은 손잡이.
삼각형은 묶음의 소품 예산(300~1,500) 안에 둔다.
"""
import json
import math
import os
import random
import sys
import zlib

import bpy
from mathutils import Vector, noise as mnoise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import furniture_tex  # noqa: E402
import longhouse as lh  # noqa: E402  (Part, box, log, plate, to_object, material을 다시 쓴다)
from longhouse import Part, box, log, plate, mul  # noqa: E402

R = random.Random(5)
lh.R.seed(5)


def rnd(a, b):
    return R.uniform(a, b)


def tint(base=1.0, var=0.06):
    b = base * (1 + rnd(-var, var))
    return (b, b, b, 1.0)


WOOD_TEX = (1.0, 2.0)  # oak 텍스처 한 장 = 1 m × 2 m
WHITE = (1.0, 1.0, 1.0, 1.0)


def grid_surface(part, nu, nv, pos, uvf, col=WHITE, flip=False):
    """(i/nu, j/nv) -> 위치인 함수 pos로 격자 면을 만든다. uvf는 같은 인자로 uv를 준다."""
    ids = [[part.v(pos(i / nu, j / nv)) for i in range(nu + 1)] for j in range(nv + 1)]
    for j in range(nv):
        for i in range(nu):
            q = [ids[j][i], ids[j][i + 1], ids[j + 1][i + 1], ids[j + 1][i]]
            uv = [uvf(i / nu, j / nv), uvf((i + 1) / nu, j / nv), uvf((i + 1) / nu, (j + 1) / nv), uvf(i / nu, (j + 1) / nv)]
            c = col(i / nu, j / nv) if callable(col) else col
            if flip:
                q, uv = q[::-1], uv[::-1]
            part.face(q, uv, [c] * 4)
    return ids


def cushion(part, cx, cy, z0, lx, ly, hz, nu=8, nv=4, bulge=0.4, lump=0.012, seed=0, tex=0.5, col=WHITE, round_=0.6):
    """속을 채운 자루(매트리스, 베개). 바닥은 z0, 윗면은 가운데가 부푼다. 옆면은 둥글게 처진다.
    바닥면은 만들지 않는다(보이지 않는다)."""
    def top(u, v):
        x = cx + (u - 0.5) * lx
        y = cy + (v - 0.5) * ly
        e = min(u, 1 - u, v, 1 - v) * 2  # 가장자리 0, 가운데 1
        k = (1 - (1 - min(1.0, e * 2.2)) ** 2)
        z = z0 + hz * (round_ + (1 - round_) * k) + hz * bulge * k * 0.3
        z += lump * mnoise.noise(Vector((x * 6 + seed, y * 6, seed * 0.3)))
        # 가장자리는 안으로 조금 말려 들어간다
        sx = (u - 0.5) * 2
        sy = (v - 0.5) * 2
        x -= sx * 0.02 * (1 - k) * lx
        y -= sy * 0.02 * (1 - k) * ly
        return (x, y, z)
    ids = grid_surface(part, nu, nv, top, lambda u, v: (u * lx / tex, v * ly / tex), col)
    # 옆면: 윗면의 가장자리 고리에서 바닥까지
    ring = [ids[0][i] for i in range(nu + 1)] + [ids[j][nu] for j in range(1, nv + 1)] + \
           [ids[nv][i] for i in range(nu - 1, -1, -1)] + [ids[j][0] for j in range(nv - 1, 0, -1)]
    dist = 0.0
    prev = None
    for k in range(len(ring)):
        a = ring[k]
        b = ring[(k + 1) % len(ring)]
        pa, pb = Vector(part.V[a]), Vector(part.V[b])
        la = part.v((pa.x + (pa.x - cx) * 0.03 / max(lx, 1e-6), pa.y + (pa.y - cy) * 0.03 / max(ly, 1e-6), z0))
        lb = part.v((pb.x + (pb.x - cx) * 0.03 / max(lx, 1e-6), pb.y + (pb.y - cy) * 0.03 / max(ly, 1e-6), z0))
        seg = (pb - pa).length
        part.face([la, lb, b, a], [(dist / tex, 0), ((dist + seg) / tex, 0), ((dist + seg) / tex, hz / tex), (dist / tex, hz / tex)],
                  [mul(col, 0.8)] * 2 + [col] * 2 if not callable(col) else [WHITE] * 4)
        dist += seg
    return top


# ---------------------------------------------------------------- 침대

# 침대의 크기 (Claude가 정한 결정): 사람의 치수로 정한다. 주인공의 키는 1.85 m(머리카락과 신발까지 1.89 m)다.
# - 부부 침대: 매트리스가 2.03 × 1.38 m. 키 1.85 m의 어른이 베개를 베고 누워도 발끝이 발판에 닿지 않고(키 + 0.15 m 남짓),
#   어른 둘이 0.69 m씩 나눠 눕는다(요즘 더블 침대 1.35~1.4 m와 비슷하다).
# - 아이 침대: 아이 셋이 함께 자는 침대. 매트리스가 1.63 × 1.23 m. 키 1.5 m(열두 살 안팎)까지 눕고, 셋이 0.41 m씩 나눈다.
#   바이킹 시대에는 아이들이 한 잠자리에서 함께 잤다고 보고, 셋을 한 침대에 눕혔다.
BEDS = {
    "double": dict(L=2.2, W=1.55, head_top=1.02, foot_top=0.66, side=((0.12, 0.31), (0.31, 0.50)),
                   head_rows=((0.12, 0.34), (0.34, 0.60), (0.60, 0.86)), foot_rows=((0.12, 0.34), (0.34, 0.56)),
                   base_z=0.20, mat_h=0.20, heads=True, pillows=2, pillow_len=0.36, wool="wool", sleepers=2),
    "children": dict(L=1.8, W=1.4, head_top=0.80, foot_top=0.56, side=((0.10, 0.27), (0.27, 0.44)),
                     head_rows=((0.10, 0.30), (0.30, 0.52), (0.52, 0.70)), foot_rows=((0.10, 0.30), (0.30, 0.48)),
                     base_z=0.16, mat_h=0.18, heads=False, pillows=3, pillow_len=0.30, wool="wool_kids", sleepers=3),
}


def bed(kind="double"):
    """상자 침대. Blender 좌표: x가 길이(머리는 +x), y가 폭(쓰는 쪽은 -y, 게임의 +Z), z가 위.
    kind = "double"(부부 침대: 머리 기둥 끝에 짐승 머리, 꼭두서니 빛 담요) 또는 "children"(아이 셋의 침대: 낮고,
    기둥 끝이 둥근 꼭지, 대청 빛 담요)."""
    B = BEDS[kind]
    L, W = B["L"], B["W"]
    pre = "bed_double" if kind == "double" else "bed_children"
    wood = Part(f"{pre}_wood", "oak")
    cloth = Part(f"{pre}_linen", "linen")
    wool = Part(f"{pre}_wool", B["wool"])
    fur = Part(f"{pre}_fleece", "fleece")
    hl, hw = L / 2, W / 2
    post = 0.045  # 기둥의 반폭
    side_top = B["side"][-1][1]
    # 네 기둥: 머리 쪽은 높고 발 쪽은 낮다
    for sx, top in ((1, B["head_top"]), (-1, B["foot_top"])):
        for sy in (-1, 1):
            c = (sx * (hl - post), sy * (hw - post), top / 2)
            box(wood, c, (post, 0, 0), (0, post, 0), (0, 0, top / 2), tint(0.95), grain=2, tex=WOOD_TEX)
            # 기둥 머리: 뭉툭한 꼭대기
            box(wood, (c[0], c[1], top + 0.02), (post * 0.8, 0, 0), (0, post * 0.8, 0), (0, 0, 0.02), tint(1.0), grain=2, tex=WOOD_TEX)
            if not B["heads"]:
                # 아이 침대: 기둥 끝에 둥근 꼭지
                log(wood, (c[0], c[1], top + 0.04), (c[0], c[1], top + 0.07), 0.026, 0.034, tint(1.0), sides=6, segs=1, tex=WOOD_TEX)
                log(wood, (c[0], c[1], top + 0.07), (c[0], c[1], top + 0.11), 0.034, 0.012, tint(1.0), sides=6, segs=1, tex=WOOD_TEX)
    if B["heads"]:
        # 머리 쪽 기둥의 짐승 머리: 안쪽(침대 쪽)을 보고 목을 굽힌다. 목, 머리, 주둥이의 세 토막.
        for sy in (-1, 1):
            x0, y0 = hl - post, sy * (hw - post)
            z = B["head_top"] + 0.02
            log(wood, (x0, y0, z), (x0 - 0.05, y0, z + 0.12), 0.040, 0.034, tint(1.0), sides=6, segs=1, tex=WOOD_TEX)
            log(wood, (x0 - 0.05, y0, z + 0.12), (x0 - 0.15, y0, z + 0.14), 0.036, 0.026, tint(1.0), sides=6, segs=1, tex=WOOD_TEX)
            log(wood, (x0 - 0.15, y0, z + 0.14), (x0 - 0.23, y0, z + 0.11), 0.024, 0.014, tint(1.0), sides=5, segs=1, tex=WOOD_TEX)
            # 귀
            log(wood, (x0 - 0.06, y0, z + 0.15), (x0 - 0.03, y0 + 0.012 * sy, z + 0.21), 0.012, 0.004, tint(1.0), sides=4, segs=1, tex=WOOD_TEX)
        # 머리판 위의 가로대: 짐승 머리 사이를 잇는다
        box(wood, (hl - post, 0, 0.90), (0.03, 0, 0), (0, hw - post, 0), (0, 0, 0.03), tint(1.0), grain=1, tex=WOOD_TEX)
    # 옆판 (긴 쪽), 머리판, 발판: 바닥에서 띄운 두꺼운 판자
    t = 0.028
    for sy in (-1, 1):
        for z0, z1 in B["side"]:
            box(wood, (0, sy * (hw - post), (z0 + z1) / 2), (hl - 2 * post, 0, 0), (0, t, 0), (0, 0, (z1 - z0) / 2 - 0.004),
                tint(0.95), grain=0, tex=WOOD_TEX)
    for sx, rows in ((1, B["head_rows"]), (-1, B["foot_rows"])):
        for z0, z1 in rows:
            box(wood, (sx * (hl - post), 0, (z0 + z1) / 2), (t, 0, 0), (0, hw - 2 * post, 0), (0, 0, (z1 - z0) / 2 - 0.004),
                tint(0.95), grain=1, tex=WOOD_TEX)
    # 바닥판 (매트리스 밑): 보이지 않는 곳이라 한 장
    base_z = B["base_z"]
    box(wood, (0, 0, base_z), (hl - 2 * post, 0, 0), (0, hw - 2 * post, 0), (0, 0, 0.012), tint(0.8), grain=0, tex=WOOD_TEX,
        skip=("-z",))
    # 짚 매트리스: 틀 안을 채우고 옆판보다 조금 낮다
    mx0, mx1 = -hl + post + t + 0.01, hl - post - t - 0.01
    my = hw - post - t - 0.01
    mz0 = base_z + 0.012
    mtop = cushion(cloth, (mx0 + mx1) / 2, 0, mz0, mx1 - mx0, 2 * my, B["mat_h"], nu=11, nv=7, lump=0.014, seed=1,
                   col=tint(1.0, 0.0))
    mat_top = mz0 + B["mat_h"] * 1.05
    # 베개: 머리 쪽에 눕는 사람마다 하나
    npil = B["pillows"]
    plen = B["pillow_len"]
    pw = (2 * my - 0.06) / npil
    for k in range(npil):
        py = -my + 0.03 + pw * (k + 0.5)
        cushion(cloth, mx1 - plen / 2 - 0.04, py, mat_top - 0.03, plen, pw - 0.05, 0.11 if kind == "double" else 0.09,
                nu=6, nv=4, lump=0.01, seed=7 + k, bulge=0.8, col=tint(1.05, 0.0), round_=0.3)
    # 담요: 발 쪽에서 베개 앞까지 매트리스 위에 덮고, 머리 쪽 끝을 한 번 접었다. 옆은 틀 안으로 처진다.
    bx0, bx1 = mx0 - 0.005, mx1 - plen - 0.08
    by = my + 0.005

    def blanket(u, v, z_add=0.0):
        x = bx0 + (bx1 - bx0) * u
        y = -by + 2 * by * v
        # 매트리스의 윗면(같은 x, y)을 따르고, 두께와 주름만큼 띄운다
        mu = min(max((x - mx0) / (mx1 - mx0), 0.0), 1.0)
        mv = min(max(v, 0.0), 1.0)
        z = mtop(mu, mv)[2] + 0.028 + z_add
        e = min(v, 1 - v) * 2
        k = 1 - (1 - min(1.0, e * 3.0)) ** 2
        z += 0.010 * (0.5 + 0.5 * mnoise.noise(Vector((x * 4.0, y * 4.0, 2.0)))) * k  # 주름 (위로만)
        z += 0.008 * (0.5 + 0.5 * math.sin(x * 9.0 + y * 3.0)) * k
        return (x, y, z)

    nbv = 10 if kind == "double" else 9
    grid_surface(wool, 12, nbv, blanket, lambda u, v: (v * 2 * by, 0.90 - (1 - u) * (bx1 - bx0)))
    # 접은 끝: 담요의 머리 쪽 끝을 뒤로 한 번 접어 둥근 테를 만든다
    nseg = nbv
    ring_prev = None
    # 반 바퀴를 말아 올린 뒤 담요 위에 12 cm를 겹쳐 눕힌다. 그래야 말린 관의 안쪽이 보이지 않는다.
    for k in range(5):
        a = math.pi * min(k, 3) / 3
        pts = []
        for j in range(nseg + 1):
            v = j / nseg
            x, y, z = blanket(1.0, v)
            r = 0.022
            if k < 4:
                pts.append(wool.v((x + r * math.sin(a), y, z + r - r * math.cos(a))))
            else:
                x2, y2, z2 = blanket(1.0 - 0.12 / (bx1 - bx0), v)
                pts.append(wool.v((x2, y2, z2 + 2 * r - 0.004)))
        if ring_prev:
            for j in range(nseg):
                wool.face([ring_prev[j], ring_prev[j + 1], pts[j + 1], pts[j]],
                          [(j / nseg * 2 * by, 0.90 + 0.02 * (k - 1)), ((j + 1) / nseg * 2 * by, 0.90 + 0.02 * (k - 1)),
                           ((j + 1) / nseg * 2 * by, 0.90 + 0.02 * k), (j / nseg * 2 * by, 0.90 + 0.02 * k)], [WHITE] * 4)
        ring_prev = pts
    # 담요의 발 쪽 끝은 발판 안으로 늘어뜨린다
    pts0 = [wool.v(blanket(0.0, j / nseg)) for j in range(nseg + 1)]
    pts1 = [wool.v((blanket(0.0, j / nseg)[0] - 0.012, blanket(0.0, j / nseg)[1], mz0 + 0.048)) for j in range(nseg + 1)]
    for j in range(nseg):
        wool.face([pts1[j], pts0[j], pts0[j + 1], pts1[j + 1]],
                  [(j / nseg * 2 * by, 0.90 - (bx1 - bx0) - 0.06), (j / nseg * 2 * by, 0.90 - (bx1 - bx0)),
                   ((j + 1) / nseg * 2 * by, 0.90 - (bx1 - bx0)), ((j + 1) / nseg * 2 * by, 0.90 - (bx1 - bx0) - 0.06)],
                  [mul(WHITE, 0.7)] + [WHITE] * 2 + [mul(WHITE, 0.7)])  # 발 쪽(-x)을 본다
    # 양털 가죽: 발치에 비스듬히 펼쳐 둔다. 짐승 가죽 모양의 울퉁불퉁한 윤곽.
    cx, cy, rot = bx0 + 0.42, 0.02 if kind == "double" else -0.05, math.radians(12 if kind == "double" else -8)
    outline = []
    n = 18
    for k in range(n):
        a = math.tau * k / n
        rx, ry = 0.36, 0.30
        # 네 다리 자리가 조금 나온다
        leg = 0.18 * max(0.0, math.cos(2 * (a - math.pi / 4))) ** 8 + 0.18 * max(0.0, math.cos(2 * (a + math.pi / 4))) ** 8
        rr = 1 + leg + 0.08 * math.sin(5 * a + 1.3)
        outline.append((rx * rr * math.cos(a), ry * rr * math.sin(a)))

    # 담요 위를 따르는 동심 고리로 짠다. 가운데는 털이 두툼하고 가장자리로 갈수록 얇아진다.
    def under(x, y):
        u = (x - bx0) / (bx1 - bx0)
        v = (y + by) / (2 * by)
        if 0 <= v <= 1:
            return blanket(min(max(u, 0), 1), v)[2]
        return side_top
    fracs = [0.0, 0.25, 0.5, 0.7, 0.85, 0.95, 1.0]
    rings = []
    for f in fracs:
        thick = 0.006 + 0.030 * (1 - f ** 5)
        row = []
        for k, (ox, oy) in enumerate(outline if f > 0 else outline[:1]):
            lx_, ly_ = ox * f, oy * f
            x = cx + lx_ * math.cos(rot) - ly_ * math.sin(rot)
            y = cy + lx_ * math.sin(rot) + ly_ * math.cos(rot)
            tuft = 0.008 * mnoise.noise(Vector((x * 14.0, y * 14.0, 5.0))) * (1 - f ** 3)
            row.append(fur.v((x, y, under(x, y) + thick + tuft)))
        rings.append(row)

    def fuv(k, f):
        ox, oy = outline[k % n]
        return (0.5 + ox * f, 0.5 + oy * f)
    shade = lambda f: mul(WHITE, 1.0 - 0.15 * f ** 3)
    for k in range(n):
        j = (k + 1) % n
        fur.face([rings[0][0], rings[1][k], rings[1][j]], [(0.5, 0.5), fuv(k, fracs[1]), fuv(j, fracs[1])],
                 [WHITE, shade(fracs[1]), shade(fracs[1])])
    for r in range(1, len(fracs) - 1):
        f0, f1 = fracs[r], fracs[r + 1]
        for k in range(n):
            j = (k + 1) % n
            fur.face([rings[r][k], rings[r + 1][k], rings[r + 1][j], rings[r][j]],
                     [fuv(k, f0), fuv(k, f1), fuv(j, f1), fuv(j, f0)], [shade(f0), shade(f1), shade(f1), shade(f0)])
    # 가죽의 가장자리: 바깥 고리에서 담요까지 내려 붙인다
    for k in range(n):
        j = (k + 1) % n
        a, b = Vector(fur.V[rings[-1][k]]), Vector(fur.V[rings[-1][j]])
        a2 = fur.v((a.x, a.y, under(a.x, a.y) - 0.004))
        b2 = fur.v((b.x, b.y, under(b.x, b.y) - 0.004))
        fur.face([a2, b2, rings[-1][j], rings[-1][k]], [fuv(k, 1.02), fuv(j, 1.02), fuv(j, 1.0), fuv(k, 1.0)],
                 [mul(WHITE, 0.6)] * 2 + [shade(1.0)] * 2)
    # 눕는 자리: 베개 위의 머리 자리. 게임 좌표 (x, 높이, z)이고, 발은 -x 쪽이다. 0번이 쓰는 쪽(+Z)에 가깝다.
    ns = B["sleepers"]
    sleep = []
    for k in range(ns):
        py = -my + 0.03 + pw * (k + 0.5)
        sleep.append({"head": [round(mx1 - plen / 2 - 0.04, 3), round(mat_top + 0.06, 3), round(-py, 3) + 0.0], "feet": [-1, 0, 0]})
    sleep.sort(key=lambda s: -s["head"][2])
    info = {
        "size": [L, W, round(B["head_top"] + (0.23 if B["heads"] else 0.11), 2)],
        "kind": kind,
        # 매트리스 (눕는 면)의 크기: 길이, 폭
        "mattress": [round(mx1 - mx0, 3), round(2 * my, 3)],
        # 게임의 충돌 상자: 원점 기준의 (x, z) 반폭 (게임 좌표, z는 쓰는 쪽)
        "collide": {"c": [0.0, 0.0], "h": [hl, hw]},
        "use": {"pos": [0.0, hw + 0.45], "yaw": 180, "note": "침대 옆에 서서 침대를 본다"},
        "sleep": sleep,
    }
    return [wood, cloth, wool, fur], info


def tilted_box(part, p0, p1, hx, hn, col, grain=2, tex=WOOD_TEX, side=(1, 0, 0)):
    """p0에서 p1까지 기운 각목. hx는 side 방향의 반폭, hn은 그와 수직인 반폭."""
    p0, p1 = Vector(p0), Vector(p1)
    az = (p1 - p0) / 2
    ax = Vector(side).normalized() * hx
    ay = az.cross(ax).normalized() * hn
    box(part, (p0 + p1) / 2, ax, ay, az, col, grain=grain, tex=tex)


# ---------------------------------------------------------------- 식탁

# 식탁의 크기 (Claude가 정한 결정): 가족 다섯(어른 둘, 아이 셋)이 마주 앉는다. 한쪽에 어른 셋(0.6 m씩)이 앉는 2.0 m로 하고,
# 마주 앉은 두 사람의 그릇이 겹치지 않게 폭을 0.8 m로 했다. 벽 쪽 긴 의자에 아이 셋, 통로 쪽 긴 의자에 어른 둘이 앉는다.
TABLE = (2.0, 0.8, 0.74)
BENCH = (2.0, 0.32, 0.45)
SEAT_X = (-0.65, 0.0, 0.65)


def table():
    """가대 식탁. Blender 좌표: x가 길이, y가 폭(쓰는 쪽은 -y), z가 위. 판자 세 장을 A자 다리 두 벌에 얹었다."""
    L, W, H = TABLE
    wood = Part("table_wood", "oak")
    tt = 0.04  # 상판 두께
    # 상판: 판자 세 장. 길이와 끝이 조금씩 다르다
    bw = W / 3
    for k in range(3):
        y = -W / 2 + bw * (k + 0.5)
        dx = rnd(-0.015, 0.015)
        box(wood, (dx, y, H - tt / 2), (L / 2 + rnd(-0.01, 0.01), 0, 0), (0, bw / 2 - 0.003, 0), (0, 0, tt / 2), tint(1.0),
            grain=0, tex=WOOD_TEX)
    # 가대 두 벌: 상판 밑의 가로대, 벌어진 다리 둘, 아래 가로대
    tx = L / 2 - 0.28  # 가대의 자리: 끝에서 0.28 m 안쪽
    for sx in (-1, 1):
        x = sx * tx
        zb = H - tt  # 가로대의 윗면
        box(wood, (x, 0, zb - 0.025), (0.03, 0, 0), (0, W / 2 - 0.03, 0), (0, 0, 0.025), tint(0.95), grain=1, tex=WOOD_TEX)
        for sy in (-1, 1):
            tilted_box(wood, (x, sy * (W / 2 - 0.08), 0.0), (x, sy * 0.16, zb - 0.05), 0.028, 0.022, tint(0.95))
        box(wood, (x, 0, 0.26), (0.022, 0, 0), (0, W / 2 - 0.13, 0), (0, 0, 0.03), tint(0.95), grain=1, tex=WOOD_TEX)
    # 두 가대를 잇는 긴 버팀대: 가로대를 꿰뚫고 나와 쐐기로 죈다
    box(wood, (0, 0, 0.26), (tx + 0.09, 0, 0), (0, 0.022, 0), (0, 0, 0.026), tint(0.9), grain=0, tex=WOOD_TEX)
    for sx in (-1, 1):
        box(wood, (sx * (tx + 0.06), 0, 0.26), (0.012, 0, 0), (0, 0.034, 0), (0, 0, 0.045), tint(1.05), grain=2, tex=WOOD_TEX)
    # 그릇을 놓는 자리: 쓰는 쪽(+Z)과 뒤쪽(-Z)에 셋씩. 게임 좌표 (x, 높이, z)다.
    places = [[x, H, round(sz * (W / 2 - 0.17), 3)] for sz in (1, -1) for x in SEAT_X]
    info = {
        "size": [L, W, H],
        "collide": {"c": [0.0, 0.0], "h": [L / 2, W / 2]},
        # 식탁의 양쪽에는 긴 의자가 놓이므로, 긴 의자(폭 0.32 m)의 뒤에 선다
        "use": {"pos": [0.0, W / 2 + 0.75], "yaw": 180, "note": "식탁 앞(긴 의자의 뒤)에 서서 식탁을 본다"},
        "places": places,
    }
    return [wood], info


# ---------------------------------------------------------------- 긴 의자

def bench():
    """긴 의자. 두꺼운 판자를 V자로 파낸 판자 다리 둘에 얹었다. 다리는 바깥으로 조금 벌어진다."""
    L, D, H = BENCH
    wood = Part("bench_wood", "oak")
    st = 0.06
    box(wood, (0, 0, H - st / 2), (L / 2, 0, 0), (0, D / 2, 0), (0, 0, st / 2), tint(1.0), grain=0, tex=WOOD_TEX)
    a = math.radians(8)
    th = 0.045
    hd = D / 2 - 0.02
    top = (H - st) / math.cos(a)
    # 다리의 윤곽 (s: 결을 따라 위로, n: 폭). 아래를 V자로 파내어 발이 둘이다
    outline = [(0, -hd), (top, -hd + 0.015), (top, hd - 0.015), (0, hd), (0, 0.05), (0.10, 0.0), (0, -0.05)]
    for sx in (-1, 1):
        x0 = sx * (L / 2 - 0.22)
        su = Vector((-sx * math.sin(a), 0, math.cos(a)))
        sn = Vector((0, 1, 0))
        out = su.cross(sn).normalized()
        origin = Vector((x0 + sx * 0.03, 0, 0)) - out * (th / 2)
        plate(wood, outline, origin, su, sn, out, th, tint(0.95), tex=WOOD_TEX)
        # 다리가 앉는 판을 꿰뚫고 나온 촉
        box(wood, (x0 - sx * 0.02, 0, H + 0.004), (0.024, 0, 0), (0, 0.04, 0), (0, 0, 0.006), tint(1.1), grain=1, tex=WOOD_TEX,
            skip=("-z",))
    info = {
        "size": [L, D, H],
        "collide": {"c": [0.0, 0.0], "h": [L / 2, D / 2]},
        # 앉은 사람은 쓰는 쪽(+Z, 식탁 쪽)을 본다. 쓰는 쪽에는 식탁이 있으므로, 뒤(-Z)에 서서 다리를 넘겨 앉는다.
        "use": {"pos": [0.0, -(D / 2 + 0.35)], "yaw": 0, "note": "긴 의자의 뒤에 서서 다리를 넘겨 앉는다"},
        # 뒤가 벽에 붙어 있으면 양 끝에서 다가간다
        "use_ends": [[-(L / 2 + 0.35), 0.0], [L / 2 + 0.35, 0.0]],
        # 앉는 자리 셋: 엉덩이가 닿는 점(게임 좌표 x, 높이, z). 앉은 사람은 쓰는 쪽(+Z)을 본다.
        "seats": [[x, H, 0.0] for x in SEAT_X],
    }
    return [wood], info


# ---------------------------------------------------------------- 전리품 거치대

RACK_W = 1.6
RACK_SHIELD = (0.0, 1.55)  # (x, 높이): 방패의 가운데
RACK_SWORD = (-0.30, 1.037)  # 검의 날밑 가운데


def loot_rack():
    """벽에 거는 전리품 거치대. Blender 좌표: x가 폭, 벽면이 y = 0이고 거치대는 -y(게임의 +Z)로 나온다. z가 위.
    세로 판자 다섯 장의 뒤판을 가로 띠장 둘로 묶고, 나무 못을 박았다. 원점은 벽면 위의 바닥 높이다."""
    wood = Part("rack_wood", "oak")
    bt = 0.025  # 뒤판 두께
    n = 5
    pw = RACK_W / n
    z0 = 0.80
    # 윗변은 가운데가 높은 낮은 박공 모양으로 비스듬히 자른다
    ztop = lambda x: 2.22 - 0.16 * abs(x) / (RACK_W / 2)
    for k in range(n):
        xa = -RACK_W / 2 + pw * k + 0.004
        xb = xa + pw - 0.008
        dz = rnd(-0.008, 0.008)
        # 윤곽 (s: 위로, n: x)
        outline = [(0.0, xa), (ztop(xa) - z0 + dz, xa), (ztop(xb) - z0 + dz, xb), (0.0, xb)]
        plate(wood, outline, (0, -bt, z0), Vector((0, 0, 1)), Vector((1, 0, 0)), Vector((0, 1, 0)), bt, tint(0.92), tex=WOOD_TEX)
    # 띠장: 앞에 가로로 둘
    for zc in (0.88, 1.99):
        box(wood, (0, -bt - 0.012, zc), (RACK_W / 2 + 0.03, 0, 0), (0, 0.012, 0), (0, 0, 0.04), tint(0.85), grain=0,
            tex=WOOD_TEX, skip=("+y",))
    # 못: 짧은 나무 못. 앞으로 조금 들려 있다
    def peg(x, z, Ln=0.075):
        log(wood, (x, -bt, z), (x, -bt - Ln, z + 0.012), 0.011, 0.010, tint(1.1), sides=5, segs=1, tex=WOOD_TEX, caps=(False, True))
    sx, sz = RACK_SWORD
    peg(sx + 0.12, sz - 0.037, 0.08)
    peg(sx + 0.60, sz - 0.037, 0.08)
    peg(RACK_SHIELD[0], RACK_SHIELD[1] + 0.08, 0.05)  # 방패 손잡이를 거는 못 (방패에 가려진다)
    for x in (-0.62, 0.62):
        peg(x, 1.80)
    # 게임 좌표 (x, 높이, 벽에서 나온 거리)
    mounts = {
        "shield": {"pos": [RACK_SHIELD[0], RACK_SHIELD[1], 0.065], "item": "shield"},
        "sword": {"pos": [RACK_SWORD[0], RACK_SWORD[1], 0.058], "item": "sword"},
        "spare-left": {"pos": [-0.62, 1.83, 0.07], "item": None, "note": "다음 전리품 (투구, 도끼, 뿔잔)"},
        "spare-right": {"pos": [0.62, 1.83, 0.07], "item": None, "note": "다음 전리품"},
    }
    info = {
        "size": [RACK_W, 0.1, 2.22],
        "wall": True,
        "collide": {"c": [0.0, 0.07], "h": [RACK_W / 2, 0.07]},
        "use": {"pos": [0.0, 0.95], "yaw": 180, "note": "거치대 앞에 서서 전리품을 본다"},
        "mounts": mounts,
    }
    return [wood], info


# ---------------------------------------------------------------- 방패

def shield():
    """둥근 방패. 지름 0.84 m. Blender 좌표: 앞면이 -y(게임의 +Z), 원판은 x-z 평면이다.
    원점은 뒷면의 가운데(거치대의 못에 거는 점)다."""
    R0 = 0.42
    t = 0.01
    face = Part("shield_board", "shield")
    rim = Part("shield_rim", "leather")
    iron = Part("shield_iron", "iron")
    sides = 32
    boss_r, flange_r = 0.075, 0.092

    def fuv(x, z):  # 앞면: 아틀라스의 왼쪽 절반, 1 m = 반 장
        return (0.25 + x * 0.5, 0.5 + z)

    def buv(x, z):  # 뒷면: 오른쪽 절반, 좌우를 뒤집어 판자의 이음매를 맞춘다
        return (0.75 - x * 0.5, 0.5 + z)

    ring = lambda r, y: [(r * math.cos(math.tau * k / sides), y, r * math.sin(math.tau * k / sides)) for k in range(sides)]
    # 앞면: 쇠 꼭지 둘레에서 가장자리까지 고리 두 개 (살짝 볼록하다)
    radii = [flange_r - 0.004, 0.24, R0 - 0.012]
    rings = [[face.v((x, y - 0.002 * (1 - r / R0), z)) for (x, y, z) in ring(r, -t)] for r in radii]
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(sides):
            j = (k + 1) % sides
            ids = [a[k], b[k], b[j], a[j]]  # 앞(-y)을 본다
            P = [face.V[i] for i in ids]
            face.face(ids, [fuv(p[0], p[2]) for p in P], [WHITE] * 4)
    # 뒷면: 가운데의 손 구멍은 손잡이에 가려지므로 막는다
    bc = face.v((0, 0, 0))
    bring = [face.v(p) for p in ring(R0 - 0.012, 0.0)]
    for k in range(sides):
        j = (k + 1) % sides
        P = [face.V[i] for i in (bc, bring[j], bring[k])]
        face.face([bc, bring[j], bring[k]], [buv(p[0], p[2]) for p in P], [mul(WHITE, 0.95)] * 3)
    # 가죽 테두리: 앞면과 뒷면을 1.5 cm 덮고 가장자리를 감싼다
    prof = [(R0 - 0.016, -t - 0.0025), (R0 - 0.002, -t - 0.002), (R0 + 0.003, -t * 0.5), (R0 - 0.002, 0.002), (R0 - 0.016, 0.0025)]
    rr = [[rim.v((r * math.cos(math.tau * k / sides), y, r * math.sin(math.tau * k / sides))) for k in range(sides)] for r, y in prof]
    circ = math.tau * R0
    for m in range(len(prof) - 1):
        for k in range(sides):
            j = (k + 1) % sides
            u0, u1 = circ * k / sides / 0.25, circ * (k + 1) / sides / 0.25
            rim.face([rr[m][k], rr[m + 1][k], rr[m + 1][j], rr[m][j]], [(u0, m * 0.03), (u0, (m + 1) * 0.03), (u1, (m + 1) * 0.03), (u1, m * 0.03)],
                     [WHITE] * 4)  # 바깥을 본다
    # 쇠 꼭지: 테(flange), 둥근 지붕
    bs = 16
    def bring_(r, y):
        return [iron.v((r * math.cos(math.tau * k / bs), y, r * math.sin(math.tau * k / bs))) for k in range(bs)]
    prof_b = [(flange_r, -t - 0.001), (flange_r - 0.002, -t - 0.006), (boss_r, -t - 0.007)]
    for k in range(1, 5):
        a = math.pi / 2 * k / 5
        prof_b.append((boss_r * math.cos(a), -t - 0.007 - 0.055 * math.sin(a)))
    rings_b = [bring_(r, y) for r, y in prof_b]
    top = iron.v((0, -t - 0.064, 0))
    for m in range(len(rings_b) - 1):
        for k in range(bs):
            j = (k + 1) % bs
            ids = [rings_b[m][k], rings_b[m][j], rings_b[m + 1][j], rings_b[m + 1][k]]
            iron.face(ids, [(iron.V[i][0] / 0.25 + 0.5, iron.V[i][2] / 0.25 + 0.5) for i in ids], [WHITE] * 4)
    for k in range(bs):
        j = (k + 1) % bs
        ids = [rings_b[-1][k], rings_b[-1][j], top]
        iron.face(ids, [(iron.V[i][0] / 0.25 + 0.5, iron.V[i][2] / 0.25 + 0.5) for i in ids], [mul(WHITE, 1.1)] * 3)
    # 꼭지를 박은 징 넷
    for k in range(4):
        a = math.tau * k / 4 + math.pi / 4
        x, z = (flange_r - 0.008) * math.cos(a), (flange_r - 0.008) * math.sin(a)
        box(iron, (x, -t - 0.0045, z), (0.005, 0, 0), (0, 0.0025, 0), (0, 0, 0.005), WHITE, tex=(0.25, 0.25), skip=("+y",))
    # 뒷면의 손잡이: 가로로 걸친 나무 막대 (판자와 같은 아틀라스의 뒷면)
    wood = Part("shield_grip", "oak")
    box(wood, (0, 0.016, 0), (0.20, 0, 0), (0, 0.014, 0), (0, 0, 0.024), tint(0.9), grain=0, tex=WOOD_TEX, skip=("-y",))
    info = {"size": [2 * R0, 0.08, 2 * R0], "hang": "뒷면의 가운데"}
    return [face, rim, iron, wood], info


# ---------------------------------------------------------------- 검

def sword():
    """검. 길이 0.92 m. Blender 좌표: 날은 +x로 뻗고, 날의 넓은 면이 -y(게임의 +Z)를 본다. 원점은 날밑의 가운데다."""
    steel = Part("sword_blade", "steel")
    iron = Part("sword_iron", "iron")
    grip = Part("sword_grip", "leather")
    BL = 0.76
    # 날: 여섯 모의 단면(양쪽 날, 앞뒤의 넓은 면). 끝으로 가며 좁아지고 끝에서 모인다.
    stations = [(0.0, 0.028), (0.25, 0.026), (0.5, 0.024), (0.68, 0.021), (0.73, 0.012)]
    t = 0.0035

    def section(x, w):
        return [(x, 0.0, w), (x, -t, 0.45 * w), (x, -t, -0.45 * w), (x, 0.0, -w), (x, t, -0.45 * w), (x, t, 0.45 * w)]
    rings = [[steel.v(p) for p in section(x, w)] for x, w in stations]
    W0 = stations[0][1]

    def uv(i, x):
        z = steel.V[i][2]
        return (0.5 + z / (2 * W0), 1.0 - x / BL)
    for m in range(len(stations) - 1):
        xa, xb = stations[m][0], stations[m + 1][0]
        for k in range(6):
            j = (k + 1) % 6
            ids = [rings[m][k], rings[m][j], rings[m + 1][j], rings[m + 1][k]]
            steel.face(ids, [uv(ids[0], xa), uv(ids[1], xa), uv(ids[2], xb), uv(ids[3], xb)], [WHITE] * 4)
    tip = steel.v((BL, 0, 0))
    for k in range(6):
        j = (k + 1) % 6
        ids = [rings[-1][k], rings[-1][j], tip]
        steel.face(ids, [uv(ids[0], 0.73), uv(ids[1], 0.73), (0.5, 0.0)], [WHITE] * 3)
    # 날밑: 쇠 막대
    box(iron, (-0.011, 0, 0), (0.011, 0, 0), (0, 0.016, 0), (0, 0, 0.092), WHITE, grain=2, tex=(0.25, 0.25))
    # 손잡이: 가죽을 감았다
    log(grip, (-0.022, 0, 0), (-0.112, 0, 0), 0.0155, 0.0165, mul(WHITE, 0.7), sides=6, segs=3, tex=(0.25, 0.25), caps=(False, False))
    # 손잡이 끝(pommel): 아래 막대와 세 갈래로 둥근 머리
    box(iron, (-0.12, 0, 0), (0.009, 0, 0), (0, 0.017, 0), (0, 0, 0.042), WHITE, grain=2, tex=(0.25, 0.25))
    log(iron, (-0.143, 0, -0.036), (-0.143, 0, 0.036), 0.017, 0.017, WHITE, sides=8, segs=2, bow=0.006, tex=(0.25, 0.25),
        twist=math.pi)
    info = {"size": [0.92, 0.04, 0.19], "hang": "날밑의 가운데"}
    return [steel, iron, grip], info


OBJECTS = {"bed-double": lambda: bed("double"), "bed-children": lambda: bed("children"), "table": table, "bench": bench,
           "loot-rack": loot_rack, "shield": shield, "sword": sword}

MATS = {
    # 이름: (색, 노멀, 거칠기, 반사, 금속성)
    "oak": ("oak-color.jpg", "oak-normal.png", 0.72, 0.3, 0.0),
    "linen": ("linen-color.jpg", "linen-normal.jpg", 0.95, 0.15, 0.0),
    "wool": ("wool-color.jpg", "wool-normal.jpg", 0.97, 0.12, 0.0),
    "wool_kids": ("wool-kids-color.jpg", "wool-normal.jpg", 0.97, 0.12, 0.0),
    "fleece": ("fleece-color.jpg", "fleece-normal.jpg", 0.98, 0.1, 0.0),
    "iron": ("iron-color.jpg", "iron-normal.jpg", 0.62, 0.5, 0.45),
    "steel": ("blade-color.jpg", "blade-normal.jpg", 0.32, 0.5, 1.0),
    "leather": ("leather-color.jpg", "leather-normal.jpg", 0.7, 0.3, 0.0),
    "shield": ("shield-color.jpg", "shield-normal.jpg", 0.75, 0.3, 0.0),
}


def make_materials(tex_dir):
    out = {}
    for name, (c, n, rough, spec, metal) in MATS.items():
        m = lh.material(name, tex_dir, c, n, rough=rough, spec=spec)
        m.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = metal
        out[name] = m
    return out


def export_one(name, obs, out):
    bpy.ops.object.select_all(action="DESELECT")
    for ob in obs:
        ob.select_set(True)
    path = os.path.join(out, f"{name}.glb")
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
        export_image_format="AUTO", export_vertex_color="ACTIVE", export_normals=True, export_tangents=False,
    )
    return path


def main(out, names):
    os.makedirs(out, exist_ok=True)
    tex_dir = os.path.join(out, "tex")
    furniture_tex.make_all(tex_dir)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = make_materials(tex_dir)
    info = {}
    xoff = 0.0
    for name in names:
        # 물체마다 난수의 씨를 이름으로 정한다. 물체를 더하거나 순서를 바꿔도 다른 물체의 모양이 바뀌지 않는다.
        seed = zlib.crc32(name.encode())
        R.seed(seed)
        lh.R.seed(seed)
        parts, meta = OBJECTS[name]()
        obs = []
        tris = {}
        for p in parts:
            if not p.F:
                continue
            ob = lh.to_object(p, mats[p.mat])
            obs.append(ob)
            tris[p.name] = sum(len(f[0]) - 2 for f in p.F)
        root = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(root)
        for ob in obs:
            ob.parent = root
        glb = export_one(name, obs + [root], out)
        # .blend에서는 한 줄로 늘어놓는다
        root.location.x = xoff
        xoff += meta["size"][0] + 0.8
        xs = [v[0] for p in parts for v in p.V]
        ys = [v[1] for p in parts for v in p.V]
        zs = [v[2] for p in parts for v in p.V]
        meta.update({"tris": tris, "tris_total": sum(tris.values()),
                     "bbox": [[round(min(xs), 3), round(min(ys), 3), round(min(zs), 3)], [round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)]],
                     "glb_mb": round(os.path.getsize(glb) / 1e6, 2)})
        info[name] = meta
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "furniture.blend"))
    path = os.path.join(out, "furniture.json")
    old = json.load(open(path)) if os.path.exists(path) else {}
    old.update(info)
    old = {k: old[k] for k in OBJECTS if k in old}  # OBJECTS의 순서로 적고, 없앤 물체(예전의 한 사람 침대)는 지운다
    with open(path, "w") as f:
        json.dump(old, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: (v["tris_total"], v["glb_mb"]) for k, v in info.items()}, ensure_ascii=False))


if __name__ == "__main__":
    out = sys.argv[1]
    names = sys.argv[2].split(",") if len(sys.argv) > 2 else list(OBJECTS)
    main(out, names)
